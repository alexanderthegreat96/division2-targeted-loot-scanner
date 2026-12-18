"""Derive the Washington D.C. map layout from positions.json.

This is authoring/UI logic, not runtime scanning: the runtime builds D.C.
locations directly in :func:`engine.profiles.load_dc`. This generator exists to
emit the richer layout (with label offsets and marker grouping) consumed by the
interactive map-review pages in the external authoring repo.
"""

from ..catalog import read_json
from ..paths import DATA

# Per-marker label offsets (UI only — the leader line still ends at the
# original V18 centre). Markers not listed fall back to (45, -42).
LABEL_OFFSETS = {
    1: (-81, 0), 2: (-55, -50), 3: (62, -28), 4: (-72, -7), 5: (-66, -36),
    6: (50, -42), 7: (-80, 8), 8: (78, -22), 9: (-36, 61), 10: (-70, -25),
    11: (-75, 0), 12: (-52, -44), 13: (-73, 12), 14: (-74, -7), 17: (42, -41),
    19: (42, 41), 20: (-45, -28), 21: (-53, 0), 22: (-32, 49), 25: (-32, -49),
    26: (-10, 63), 27: (-40, 41), 30: (-33, -50), 31: (49, 46), 32: (-47, 32),
    33: (53, -9), 34: (-54, -17), 35: (-50, 28), 36: (-55, -19), 39: (-52, -25),
    40: (53, 16), 41: (-56, -15), 42: (17, 55), 43: (47, 35), 44: (48, -32),
    47: (-55, -12), 48: (-55, -6), 49: (-57, -32), 50: (57, -32), 51: (48, 33),
}


def dc_profile() -> dict:
    """Return the D.C. map layout in the same schema as the city profiles."""
    positions = read_json(DATA / "positions.json")
    profile = {
        "id": "dc",
        "name": "Washington, D.C.",
        "dimensions": [2048, 1152],
        "viewBox": [145, 123, 1760, 954],
        "missions": [],
        "districts": [],
        "fixed": True,
    }
    for row in positions:
        x, y = row["x"], row["y"]
        dx, dy = LABEL_OFFSETS.get(row["id"], (45, -42))
        group = "missions" if row["area_role"] == "activity" else "districts"
        profile[group].append(
            {
                "marker": str(row["id"]),
                "name": row["location"],
                "area": row["area"],
                "center": [x, y],
                "label": [x + dx, y + dy],
            }
        )
    return profile
