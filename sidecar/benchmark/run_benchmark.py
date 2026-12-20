"""Recognition & accuracy benchmark for the scan engine.

Runs a directory of screenshots through ScanEngine and reports:

* recognition rate   — how many screenshots `auto` correctly identifies, with a
  diagnostic for misses (does it align at all when told the map?).
* location accuracy  — top-1 loot correctness against ground-truth labels.
* confidence         — the status mix (candidate/review/ambiguous/unknown) for
  correct vs incorrect predictions, i.e. are wrong answers at least flagged?
* speed              — average scan time.

Modes
-----
  # 1. bootstrap a labels file from the engine's own predictions, then correct it by hand:
  python run_benchmark.py <shots_dir> --template labels.json

  # 2. score against ground-truth labels:
  python run_benchmark.py <shots_dir> --labels labels.json

  # 3. no labels — just report recognition + predictions:
  python run_benchmark.py <shots_dir>

Screenshots are found recursively. The expected map per shot comes from the
labels file when present, otherwise from the parent folder name
(dc / new_york / brooklyn / central_park), otherwise only `auto` recognition is
reported. See README.md for the labels schema.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))  # make the `engine` package importable
from engine import ScanEngine  # noqa: E402

FOLDER_CITY = {
    "dc": "dc", "new_york": "ny", "brooklyn": "bk", "central_park": "cp",
    "ny": "ny", "bk": "bk", "cp": "cp",
}
IMG_EXT = {".jpg", ".jpeg", ".png", ".webp"}


def slug(s) -> str:
    return re.sub("[^a-z0-9]", "", unicodedata.normalize("NFKD", str(s).lower()))


def discover(root: Path) -> list[tuple[Path, str | None]]:
    shots = []
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.suffix.lower() in IMG_EXT:
            shots.append((p, FOLDER_CITY.get(p.parent.name)))
    return shots


def predictions(results: dict) -> dict:
    """{location_name: {marker,item_id,name,status,score}} plus a marker index."""
    by_name, by_marker = {}, {}
    for marker, r in results.items():
        top = (r.get("top") or [{}])[0]
        entry = {
            "marker": marker,
            "item_id": top.get("item_id"),
            "name": top.get("name"),
            "status": r.get("status"),
            "score": r.get("score"),
        }
        by_name[r.get("location") or marker] = entry
        by_marker[marker] = entry
    return {"by_name": by_name, "by_marker": by_marker}


def scan_shot(engine: ScanEngine, path: Path, forced: str | None) -> dict:
    data = path.read_bytes()
    try:
        res = engine.scan("auto", data)
        return {"recognized": True, "map": res["map"],
                "elapsedMs": res["elapsedMs"], "preds": predictions(res["results"])}
    except Exception as exc:  # noqa: BLE001
        rec = {"recognized": False, "error": f"{type(exc).__name__}: {exc}"}
        if forced:  # diagnostic: is it a detection problem or a hard alignment failure?
            try:
                res = engine.scan(forced, data)
                rec.update(forcedOk=True, map=forced, preds=predictions(res["results"]))
            except Exception as exc2:  # noqa: BLE001
                rec.update(forcedOk=False, forcedError=f"{type(exc2).__name__}: {exc2}")
        return rec


def lookup(preds: dict, key: str):
    return preds["by_name"].get(key) or preds["by_marker"].get(key)


def correct(expected, pred) -> bool:
    """True if the top-1 prediction matches the expected item (by id or name)."""
    if not pred:
        return False
    want = slug(expected)
    return want == slug(pred.get("item_id")) or want == slug(pred.get("name"))


# --------------------------------------------------------------------------
# modes
# --------------------------------------------------------------------------


def run_template(engine, root, shots, out: Path):
    doc = {"screenshots": {}}
    for path, folder_city in shots:
        rec = scan_shot(engine, path, folder_city)
        rel = path.relative_to(root).as_posix()
        preds = rec.get("preds", {}).get("by_name", {})
        doc["screenshots"][rel] = {
            "map": rec.get("map") or folder_city,
            "recognized": rec["recognized"],
            "locations": {name: p["item_id"] for name, p in preds.items()},
        }
        flag = "" if rec["recognized"] else "  [NOT RECOGNISED]"
        print(f"{rel}: {rec.get('map','-')}{flag}")
    out.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nWrote template to {out} — correct the item ids, then run with --labels.")


def run_report(engine, root, shots):
    recognised = 0
    for path, folder_city in shots:
        rec = scan_shot(engine, path, folder_city)
        rel = path.relative_to(root).as_posix()
        if rec["recognized"]:
            recognised += 1
            preds = rec["preds"]["by_name"]
            print(f"\n{rel}  ->  {rec['map']}  ({rec['elapsedMs']}ms)")
            for name, p in preds.items():
                print(f"    {name:<34} {p['status']:<10} {p['score']:.3f}  {p['name']}")
        else:
            extra = ""
            if "forcedOk" in rec:
                extra = " (aligns when forced)" if rec["forcedOk"] else " (fails even when forced)"
            print(f"\n{rel}  ->  NOT RECOGNISED{extra}: {rec['error']}")
    print(f"\nRecognised {recognised}/{len(shots)} screenshots.")


def run_score(engine, root, labels: dict):
    shots = labels.get("screenshots", {})
    reco_ok = reco_total = 0
    loc_correct = loc_total = 0
    per_map: dict[str, list[int]] = {}
    status_correct: dict[str, int] = {}
    status_wrong: dict[str, int] = {}
    elapsed: list[int] = []
    reco_failures: list[str] = []
    mismatches: list[tuple] = []

    for rel, spec in shots.items():
        path = root / rel
        if not path.exists():
            print(f"WARN missing screenshot: {rel}")
            continue
        expected_map = spec.get("map")
        rec = scan_shot(engine, path, expected_map)

        reco_total += 1
        got_map = rec.get("map")
        recognised = rec["recognized"] and (not expected_map or got_map == expected_map)
        if recognised:
            reco_ok += 1
            elapsed.append(rec.get("elapsedMs", 0))
        else:
            note = rec.get("error", f"map={got_map} expected={expected_map}")
            if rec.get("forcedOk"):
                note += " (aligns when forced -> detection issue)"
            elif rec.get("forcedOk") is False:
                note += " (fails even when forced -> alignment issue)"
            reco_failures.append(f"{rel}: {note}")

        preds = rec.get("preds")
        if not preds:
            continue  # cannot score locations without a successful scan
        pm = per_map.setdefault(got_map or expected_map or "?", [0, 0])
        for key, want in (spec.get("locations") or {}).items():
            pred = lookup(preds, key)
            ok = correct(want, pred)
            loc_total += 1
            pm[1] += 1
            if ok:
                loc_correct += 1
                pm[0] += 1
                status_correct[pred["status"]] = status_correct.get(pred["status"], 0) + 1
            else:
                st = pred["status"] if pred else "missing"
                status_wrong[st] = status_wrong.get(st, 0) + 1
                mismatches.append((rel, key, want,
                                   (pred or {}).get("item_id"), (pred or {}).get("score"), st))

    def pct(a, b):
        return f"{(100 * a / b):.1f}%" if b else "n/a"

    print("=" * 66)
    print(f"Recognition:   {reco_ok}/{reco_total}  ({pct(reco_ok, reco_total)})")
    print(f"Location top-1: {loc_correct}/{loc_total}  ({pct(loc_correct, loc_total)})")
    if elapsed:
        print(f"Avg scan time: {sum(elapsed) / len(elapsed):.0f} ms")
    print("\nPer-map top-1 accuracy:")
    for m, (c, t) in sorted(per_map.items()):
        print(f"  {m:<4} {c}/{t}  ({pct(c, t)})")
    print("\nStatus of CORRECT predictions:  ", dict(sorted(status_correct.items())))
    print("Status of WRONG predictions:    ", dict(sorted(status_wrong.items())))
    if reco_failures:
        print(f"\nRecognition failures ({len(reco_failures)}):")
        for f in reco_failures:
            print("  " + f)
    if mismatches:
        print(f"\nLoot mismatches ({len(mismatches)}):")
        print(f"  {'screenshot':<28} {'location':<24} {'expected':<22} {'predicted':<22} score  status")
        for rel, loc, want, got, score, st in mismatches:
            s = f"{score:.3f}" if isinstance(score, (int, float)) else "-"
            print(f"  {rel:<28} {loc:<24} {slug(want):<22} {str(got):<22} {s:<6} {st}")
    print("=" * 66)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("shots", type=Path, help="directory of screenshots (searched recursively)")
    ap.add_argument("--labels", type=Path, help="ground-truth labels JSON to score against")
    ap.add_argument("--template", type=Path, help="write a labels template from engine predictions")
    args = ap.parse_args()

    if not args.shots.is_dir():
        ap.error(f"not a directory: {args.shots}")

    print("Loading scan engine…")
    engine = ScanEngine()

    if args.labels:
        labels = json.loads(args.labels.read_text(encoding="utf-8"))
        run_score(engine, args.shots, labels)
    elif args.template:
        run_template(engine, args.shots, discover(args.shots), args.template)
    else:
        run_report(engine, args.shots, discover(args.shots))


if __name__ == "__main__":
    main()
