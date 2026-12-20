# Benchmark harness

Measures the scan engine's **recognition rate** (does `auto` identify the map?)
and **per-location top-1 accuracy** (is the chosen loot correct?) against a set
of labelled screenshots. This is the correctness counterpart to the consistency
baseline used when refactoring the engine — use it to prove a change actually
improves detection/accuracy rather than merely leaving it unchanged.

## Usage

Run with the project's Python (the one that has the sidecar deps). From the repo
root, point it at a directory of screenshots:

```bash
# 1. Bootstrap a labels file from the engine's own predictions, then hand-correct it:
python sidecar/benchmark/run_benchmark.py <shots_dir> --template labels.json

# 2. Score against the (corrected) ground truth:
python sidecar/benchmark/run_benchmark.py <shots_dir> --labels labels.json

# 3. No labels — just dump recognition + predictions:
python sidecar/benchmark/run_benchmark.py <shots_dir>
```

Screenshots are found recursively. The expected map per shot is taken from the
labels file, or from the parent folder name (`dc`, `new_york`, `brooklyn`,
`central_park`), or ignored (only `auto` recognition is reported).

## Labels schema

Paths are relative to `<shots_dir>`. Each location maps to the **expected loot**,
given as either its item id (e.g. `corestrength`) or its display name
(`Core Strength`) — both are compared slug-insensitively. Location keys may be
the human-readable name (`The Tombs`) or the in-game marker (`1`). See
`labels.example.json`.

```json
{
  "screenshots": {
    "<relative/path.jpg>": {
      "map": "ny",
      "locations": { "The Tombs": "overlordarmaments", "Civic Center": "corestrength" }
    }
  }
}
```

## What the score report shows

- **Recognition** — correctly-identified maps / total. Misses include a
  diagnostic: *"aligns when forced"* (a detection/uniqueness problem) vs
  *"fails even when forced"* (a genuine alignment failure needing better
  calibration).
- **Location top-1** — overall and per-map accuracy.
- **Status of correct vs wrong predictions** — confidence calibration: ideally
  wrong answers are flagged `review`/`ambiguous`/`unknown`, not `candidate`.
- **Average scan time** and a **mismatch table** (expected vs predicted).

## Workflow for adopting an external improvement

1. Capture a report on the current engine over the labelled set (the baseline).
2. Land one change (e.g. padlock masking, new reference descriptors).
3. Re-run and compare: require **equal-or-better** recognition and accuracy, and
   no regression on the shots that already passed.
