"""Map definitions — the single place that knows how each map differs.

Every map reduces to the same thing: a list of :class:`Location` points in the
canonical 2048x1152 view, each tagged with how to sample and mask it. The two
historical sources are unified here:

* Washington D.C. comes from ``positions.json`` (already in view coordinates)
  and produces rich result rows plus two special behaviours — a fixed
  countdown-bar exclusion and a soft weighting for the adjacent Pentagon
  missions.
* New York / Brooklyn / Central Park come from ``<city>.json`` (in 2560x1440
  screenshot coordinates, scaled by 0.8) and produce compact rows.

Once built, a :class:`Location` is self-describing, so the scorer needs no
per-map branches.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .alignment import AlignmentConfig
from .catalog import read_json
from .paths import DATA

# Maps whose reference alignment descriptors ship as <stem>.npz / json profile.
CITY_PROFILES = {"ny": "new-york", "bk": "brooklyn", "cp": "central-park"}
DEFAULT_UNITS = {"missions": 32, "districts": 90}

ACTIVITY = "activity"
AREA_LOOT = "area_loot"


@dataclass
class Location:
    """One scannable point and everything needed to score it."""

    marker: str
    x: float
    y: float
    role: str  # ACTIVITY or AREA_LOOT
    unit: int  # icon size driving patch extraction and the mask grid step
    suppress_cyan: bool  # suppress cyan mission markers in the green channel
    name: str | None = None  # human-readable place name (e.g. "Civic Center")
    faded: bool = False  # semi-transparent D.C. area icons
    soft_weight: np.ndarray | None = None  # 1600-vec, Pentagon neighbour weighting
    lock_weight: np.ndarray | None = None  # neighbouring activities on the 48x48 mask grid
    soft_labels: list[str] = field(default_factory=list)
    extra: dict = field(default_factory=dict)  # splatted into rich (D.C.) rows

    @property
    def step(self) -> float:
        """Map pixels per patch pixel for the area mask grid."""
        return self.unit / 36


class MapProfile:
    """A map's locations, masking obstacles, and alignment configuration."""

    def __init__(
        self,
        city: str,
        name: str,
        locations: list[Location],
        alignment: AlignmentConfig,
        *,
        obstacles: list[tuple[float, float, str]],
        obstacle_radius: float,
        obstacle_prefilter: float | None,
        countdown: bool,
        rich_rows: bool,
        sort_kind: str,
    ):
        self.city = city
        self.name = name
        self.locations = locations
        self.alignment = alignment
        self.obstacles = obstacles
        self.obstacle_radius = obstacle_radius
        self.obstacle_prefilter = obstacle_prefilter
        self.countdown = countdown
        self.rich_rows = rich_rows
        self.sort_kind = sort_kind

    def area_mask(self, loc: Location):
        """Boolean 48x48 weight for an area-loot patch, plus the masked labels.

        Overlapping activity markers and (in D.C.) the countdown bar are cut
        out so a mission icon intruding on a district patch cannot be matched
        as that district's loot.
        """
        yy, xx = np.mgrid[:48, :48].astype("f") - 23.5
        sx = xx * loc.step + loc.x
        sy = yy * loc.step + loc.y
        weight = np.ones((48, 48), dtype=bool)
        masked: list[str] = []
        if self.countdown:
            keep = ~((sx >= 750) & (sx <= 1298) & (sy >= 972) & (sy < 1016))
            if not keep.all():
                weight &= keep
                masked.append("Countdown")
        r2 = self.obstacle_radius**2
        for ox, oy, label in self.obstacles:
            if self.obstacle_prefilter is not None and (
                max(abs(ox - loc.x), abs(oy - loc.y)) >= self.obstacle_prefilter
            ):
                continue
            keep = (sx - ox) ** 2 + (sy - oy) ** 2 >= r2
            if not keep.all():
                weight &= keep
                masked.append(label)
        return weight, masked

    def build_row(self, loc: Location, top: list, masked: list, decision: dict) -> dict:
        # Rich (D.C.) rows already carry the place name as `location` via extra.
        if self.rich_rows:
            return dict(**loc.extra, top=top, masked=masked, **decision)
        return dict(location=loc.name, top=top, masked=masked, **decision)


# --------------------------------------------------------------------------
# Loaders
# --------------------------------------------------------------------------


def _location_type(p: dict) -> str:
    if p["category"] == "dark_zones":
        return "dark_zone"
    if p["area_role"] == "area_loot":
        return "district"
    if ":" in p["location"]:
        return "manhunt"
    if p["id"] in {41, 42, 43, 44, 49, 50}:
        return "offsite"
    if p["id"] in {21, 27, 31, 36}:
        return "stronghold"
    return "mission"


def _pentagon_weight(pos: dict, neighbors: list[dict], side: int):
    """Soft weight grid that fades out adjacent Pentagon missions (D.C. only)."""
    yy, xx = np.mgrid[:side, :side].astype("f") - (side - 1) / 2
    w = np.ones_like(yy)
    for p in neighbors:
        d = np.hypot(xx - (p["x"] - pos["x"]), yy - (p["y"] - pos["y"]))
        w *= np.clip((d - 13) / 5, 0, 1)
    return w


def load_dc() -> MapProfile:
    positions = read_json(DATA / "positions.json")
    excluded = read_json(DATA / "excluded.json")
    activities = [p for p in positions if p["area_role"] == ACTIVITY]

    locations: list[Location] = []
    for p in positions:
        area = p["area_role"] == AREA_LOOT
        soft_weight, lock_weight, soft_labels = None, None, []
        if not area:
            neighbors = [
                q
                for q in activities
                if 0 < (q["x"] - p["x"]) ** 2 + (q["y"] - p["y"]) ** 2 < 34**2
            ]
            if neighbors:
                soft_weight = _pentagon_weight(p, neighbors, 40).ravel()
                lock_weight = _pentagon_weight(p, neighbors, 48)
                soft_labels = [q["location"] for q in neighbors]
        locations.append(
            Location(
                marker=str(p["id"]),
                x=p["x"],
                y=p["y"],
                role=p["area_role"],
                unit=90 if area else 36,
                suppress_cyan=False,
                name=p["location"],
                faded=area,
                soft_weight=soft_weight,
                lock_weight=lock_weight,
                soft_labels=soft_labels,
                extra={**p, "location_type": _location_type(p)},
            )
        )

    obstacles = [(p["x"], p["y"], p["location"]) for p in activities]
    obstacles += [(e["x"], e["y"], e["location"]) for e in excluded]
    alignment = AlignmentConfig(
        ref_npz=DATA / "landmarks.npz",
        # Keep D.C.'s original plain landmarks as the primary path; fall back to
        # a local_contrast pass only when a (very dim) shot won't otherwise align.
        light_fallback=True,
        failure_message=(
            "Could not align the D.C. map. Check the zoom level and make sure "
            "the whole map is visible."
        ),
    )
    return MapProfile(
        "dc", "Washington, D.C.", locations, alignment,
        obstacles=obstacles, obstacle_radius=20, obstacle_prefilter=80,
        countdown=True, rich_rows=True, sort_kind="stable",
    )


def load_city(city: str) -> MapProfile:
    stem = CITY_PROFILES[city]
    profile = read_json(DATA / f"{stem}.json")
    units = profile.get("units", DEFAULT_UNITS)

    def scaled(center):
        return round(center[0] * 0.8), round(center[1] * 0.8)

    locations: list[Location] = []
    obstacles: list[tuple[float, float, str]] = []
    for loc in profile["missions"]:
        x, y = scaled(loc["center"])
        obstacles.append((x, y, loc["marker"]))
        # Missions prefer their catalogued name, then the suggested label; some
        # (New York) have neither, so fall back to a readable "Mission N".
        name = loc.get("name") or loc.get("suggested") or f"Mission {loc['marker']}"
        locations.append(
            Location(
                marker=loc["marker"], x=x, y=y, role=ACTIVITY,
                unit=units["missions"], suppress_cyan=True, name=name,
            )
        )
    for loc in profile["districts"]:
        x, y = scaled(loc["center"])
        locations.append(
            Location(
                marker=loc["marker"], x=x, y=y, role=AREA_LOOT,
                unit=units["districts"],
                # New York districts keep the plain green channel.
                suppress_cyan=(city != "ny"),
                name=loc.get("name") or f"District {loc['marker']}",
            )
        )

    alignment = AlignmentConfig(
        ref_npz=DATA / f"{stem}.npz",
        normalize_light=True,
        scales=(1.0, 1.3, 1.6, 0.75, 0.55),
        use_color_mask=True,
        failure_message=(
            f"Could not align {profile['name']}. Check the selected map, crop and zoom."
        ),
    )
    return MapProfile(
        city, profile["name"], locations, alignment,
        obstacles=obstacles, obstacle_radius=units["missions"] * 0.625,
        obstacle_prefilter=None, countdown=False, rich_rows=False,
        sort_kind="quicksort",
    )


def load_all() -> dict[str, MapProfile]:
    return {"dc": load_dc(), **{c: load_city(c) for c in CITY_PROFILES}}
