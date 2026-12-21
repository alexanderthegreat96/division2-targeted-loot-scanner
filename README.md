# Division2 - Targeted Loot Extractor

Scan _Tom Clancy's The Division 2_ full-map screenshots and get the **Targeted
Loot** available at every location — automatically recognising which map the
screenshot is from — then store that loot per day as JSON you can serve over an
API.

Upload a screenshot of the in-game map (with Target Loot shown). The system
recognises the area (Washington D.C., New York, Brooklyn, or Central Park),
reads the loot icon at each mission and district, and records it under that
day's file so you always have the latest targeted loot on hand — complete with
the loot icon images.

---

## Preview Web UI

![admin-ui](admin.png)

## Preview Targeted Loot Web UI

![targeted-loot-ui](loot.png)

## Preview API Output

The example below predates the confidence changes. New scans put uncertain
matches under `suggestion` and leave `loot` empty. Check `status` when reading
older files, where `loot` can contain an unconfirmed guess.

An archived `GET /api/loot` response — one day's targeted loot across all four
maps (D.C., New York, Brooklyn, Central Park), each location keyed by its
in-game name:

<details>
<summary><b><code>GET /api/loot</code></b> — full response (click to expand)</summary>

```json
{
  "date": "2026-12-18",
  "updated": "2026-12-18T20:19:44.740871454Z",
  "maps": {
    "bk": {
      "map": "bk",
      "name": "Brooklyn",
      "scannedAt": "2026-12-18T20:17:25.319995857Z",
      "imageHash": "74a167d5eeefe3c34f9da80e25c0f2bcb6b30963b74f7665ea5eb93a2e833259",
      "locations": {
        "Army Terminal": {
          "marker": "7",
          "status": "candidate",
          "loot": "Eclipse Protocol",
          "itemId": "eclipseprotocol",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/eclipseprotocol.png",
          "score": 0.9084
        },
        "Bridge Park Pier": {
          "marker": "3",
          "status": "candidate",
          "loot": "Edelweiss GpZ",
          "itemId": "edelweissgpz",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/edelweissgpz.png",
          "score": 0.9065
        },
        "Brooklyn Heights": {
          "marker": "B",
          "status": "candidate",
          "loot": "Zwiadowka Sp. z o.o.",
          "itemId": "zwiadowkaspzoo",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/zwiadowkaspzoo.png",
          "score": 0.892
        },
        "CERA Clinic": {
          "marker": "2",
          "status": "candidate",
          "loot": "Negotiator’s Dilemma",
          "itemId": "negotiatorsdilemma",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/negotiatorsdilemma.png",
          "score": 0.9421
        },
        "Clark Street": {
          "marker": "4",
          "status": "candidate",
          "loot": "Habsburg Guard",
          "itemId": "habsburgguard",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/habsburgguard.png",
          "score": 0.9355
        },
        "DUMBO": {
          "marker": "A",
          "status": "candidate",
          "loot": "Brazos de Arcabuz",
          "itemId": "brazosdearcabuz",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/brazosdearcabuz.png",
          "score": 0.8645
        },
        "DUMBO Skate Park": {
          "marker": "1",
          "status": "candidate",
          "loot": "Core Strength",
          "itemId": "corestrength",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/corestrength.png",
          "score": 0.9588
        },
        "H5 Refinery": {
          "marker": "5",
          "status": "candidate",
          "loot": "Aces & Eights",
          "itemId": "aceseights",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/aceseights.png",
          "score": 0.9646
        },
        "The Art Museum": {
          "marker": "6",
          "status": "candidate",
          "loot": "Providence Defense",
          "itemId": "providencedefense",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/providencedefense.png",
          "score": 0.9474
        }
      }
    },
    "cp": {
      "map": "cp",
      "name": "Central Park",
      "scannedAt": "2026-12-18T20:16:26.059924059Z",
      "imageHash": "525fb338f0408e92dcf30d3ce1fe94a55622ca2c74c3fe6cfef0529351011cd7",
      "locations": {
        "Central Park": {
          "marker": "4",
          "status": "candidate",
          "loot": "Gila Guard",
          "itemId": "gilaguard",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/gilaguard.png",
          "score": 0.9085
        },
        "Dakota District": {
          "marker": "A",
          "status": "candidate",
          "loot": "Richter & Kaiser GmbH",
          "itemId": "richterkaisergmbh",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/richterkaisergmbh.png",
          "score": 0.9777
        },
        "Lincoln Center": {
          "marker": "6",
          "status": "candidate",
          "loot": "Shotguns",
          "itemId": "shotgun",
          "group": "weapons",
          "asset": "/assets/division2/weapons/shotgun.png",
          "score": 0.9728
        },
        "Lincoln Square": {
          "marker": "B",
          "status": "candidate",
          "loot": "Measured Assembly",
          "itemId": "measuredassembly",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/measuredassembly.png",
          "score": 0.9656
        },
        "Matthew May College of Criminal Justice": {
          "marker": "3",
          "status": "candidate",
          "loot": "Shiny Monkey Gear",
          "itemId": "shinymonkeygear",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/shinymonkeygear.png",
          "score": 0.817
        },
        "Natural History Museum of New York": {
          "marker": "5",
          "status": "candidate",
          "loot": "Badger Tuff",
          "itemId": "badgertuff",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/badgertuff.png",
          "score": 0.9584
        },
        "One Columbus Circle": {
          "marker": "7",
          "status": "candidate",
          "loot": "Brazos de Arcabuz",
          "itemId": "brazosdearcabuz",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/brazosdearcabuz.png",
          "score": 0.9167
        },
        "The Apthorp": {
          "marker": "1",
          "status": "candidate",
          "loot": "Masks",
          "itemId": "mask",
          "group": "gear",
          "asset": "/assets/division2/gear/mask.png",
          "score": 0.9673
        },
        "The Majestic": {
          "marker": "2",
          "status": "candidate",
          "loot": "Empress International",
          "itemId": "empressinternational",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/empressinternational.png",
          "score": 0.8836
        }
      }
    },
    "dc": {
      "map": "dc",
      "name": "Washington, D.C.",
      "scannedAt": "2026-12-18T20:19:44.740871454Z",
      "imageHash": "daacc774a620a8f9b79845481d785827747dcbe9224172f98158014ab96e6f64",
      "locations": {
        "Air & Space Museum": {
          "marker": "35",
          "status": "candidate",
          "loot": "Cavalier",
          "itemId": "cavalier",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/cavalier.png",
          "score": 0.9039
        },
        "American History Museum": {
          "marker": "34",
          "status": "candidate",
          "loot": "Ortiz: Reficere",
          "itemId": "ortizreficere",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/ortizreficere.png",
          "score": 0.8984
        },
        "Bank Headquarters": {
          "marker": "19",
          "status": "unknown",
          "loot": "Edelweiss GpZ",
          "itemId": "edelweissgpz",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/edelweissgpz.png",
          "score": 0.6632
        },
        "Camp White Oak": {
          "marker": "43",
          "status": "unknown",
          "loot": "Tip of the Spear",
          "itemId": "tipofthespear",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/tipofthespear.png",
          "score": 0.6075
        },
        "Capitol Building": {
          "marker": "36",
          "status": "candidate",
          "loot": "Hotshot",
          "itemId": "hotshot",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/hotshot.png",
          "score": 0.887
        },
        "Coney Island Amusement Park": {
          "marker": "42",
          "status": "unknown",
          "loot": "Richter & Kaiser GmbH",
          "itemId": "richterkaisergmbh",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/richterkaisergmbh.png",
          "score": 0.7318
        },
        "Coney Island Ballpark": {
          "marker": "41",
          "status": "unknown",
          "loot": "Core Exercise",
          "itemId": "coreexercise",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/coreexercise.png",
          "score": 0.6077
        },
        "Constitution Hall": {
          "marker": "5",
          "status": "candidate",
          "loot": "Unit Alloys",
          "itemId": "unitalloys",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/unitalloys.png",
          "score": 0.9092
        },
        "DARPA Research Labs": {
          "marker": "49",
          "status": "candidate",
          "loot": "Chest Pieces",
          "itemId": "chest",
          "group": "gear",
          "asset": "/assets/division2/gear/chest.png",
          "score": 0.8814
        },
        "DCD Headquarters": {
          "marker": "22",
          "status": "unknown",
          "loot": "Ortiz: Exuro",
          "itemId": "ortizexuro",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/ortizexuro.png",
          "score": 0.6137
        },
        "Dark Zone East": {
          "marker": "10",
          "status": "unknown",
          "loot": "Urban Lookout",
          "itemId": "urbanlookout",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/urbanlookout.png",
          "score": 0.6354
        },
        "Dark Zone South": {
          "marker": "13",
          "status": "candidate",
          "loot": "Light Machine Guns",
          "itemId": "lmg",
          "group": "weapons",
          "asset": "/assets/division2/weapons/lmg.png",
          "score": 0.921
        },
        "Dark Zone West": {
          "marker": "1",
          "status": "ambiguous",
          "loot": "Ember Engine",
          "itemId": "emberengine",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/emberengine.png",
          "score": 0.8037
        },
        "District Union Arena": {
          "marker": "27",
          "status": "candidate",
          "loot": "Wyvern Wear",
          "itemId": "wyvernwear",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/wyvernwear.png",
          "score": 0.9273
        },
        "Downtown East": {
          "marker": "7",
          "status": "candidate",
          "loot": "Holsters",
          "itemId": "holster",
          "group": "gear",
          "asset": "/assets/division2/gear/holster.png",
          "score": 0.9193
        },
        "Downtown West": {
          "marker": "4",
          "status": "candidate",
          "loot": "Kneepads",
          "itemId": "kneepads",
          "group": "gear",
          "asset": "/assets/division2/gear/kneepads.png",
          "score": 0.8554
        },
        "East Mall": {
          "marker": "12",
          "status": "candidate",
          "loot": "Legatus S.p.A.",
          "itemId": "legatusspa",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/legatusspa.png",
          "score": 0.8542
        },
        "Federal Emergency Bunker": {
          "marker": "17",
          "status": "candidate",
          "loot": "Royal Works",
          "itemId": "royalworks",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/royalworks.png",
          "score": 0.8314
        },
        "Federal Triangle": {
          "marker": "8",
          "status": "candidate",
          "loot": "Hard Wired",
          "itemId": "hardwired",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/hardwired.png",
          "score": 0.9671
        },
        "Foggy Bottom": {
          "marker": "3",
          "status": "candidate",
          "loot": "Habsburg Guard",
          "itemId": "habsburgguard",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/habsburgguard.png",
          "score": 0.8037
        },
        "Grand Washington Hotel": {
          "marker": "26",
          "status": "unknown",
          "loot": "Negotiator’s Dilemma",
          "itemId": "negotiatorsdilemma",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/negotiatorsdilemma.png",
          "score": 0.7352
        },
        "Jefferson Plaza": {
          "marker": "39",
          "status": "candidate",
          "loot": "Golan Gear Ltd.",
          "itemId": "golangearltd",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/golangearltd.png",
          "score": 0.9015
        },
        "Jefferson Trade Center": {
          "marker": "30",
          "status": "candidate",
          "loot": "Petrov Defense Group",
          "itemId": "petrovdefensegroup",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/petrovdefensegroup.png",
          "score": 0.8493
        },
        "Judiciary Square": {
          "marker": "9",
          "status": "candidate",
          "loot": "Gloves",
          "itemId": "gloves",
          "group": "gear",
          "asset": "/assets/division2/gear/gloves.png",
          "score": 0.8742
        },
        "Lincoln Memorial": {
          "marker": "32",
          "status": "candidate",
          "loot": "Foundry Bulwark",
          "itemId": "foundrybulwark",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/foundrybulwark.png",
          "score": 0.8088
        },
        "Manning National Zoo": {
          "marker": "44",
          "status": "unknown",
          "loot": "Grupo Sombra S.A.",
          "itemId": "gruposombrasa",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/gruposombrasa.png",
          "score": 0.654
        },
        "Potomac Event Center": {
          "marker": "20",
          "status": "review",
          "loot": "Rigger",
          "itemId": "rigger",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/rigger.png",
          "score": 0.7685
        },
        "Roosevelt Island": {
          "marker": "21",
          "status": "ambiguous",
          "loot": "Ember Engine",
          "itemId": "emberengine",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/emberengine.png",
          "score": 0.7975
        },
        "Southwest": {
          "marker": "14",
          "status": "candidate",
          "loot": "Walker, Harris & Co.",
          "itemId": "walkerharrisco",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/walkerharrisco.png",
          "score": 0.8352
        },
        "Space Administration HQ": {
          "marker": "40",
          "status": "unknown",
          "loot": "Lengmo",
          "itemId": "lengmo",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/lengmo.png",
          "score": 0.6158
        },
        "Tens Nightclub: Zodiac": {
          "marker": "25",
          "status": "review",
          "loot": "Assault Rifles",
          "itemId": "ar",
          "group": "weapons",
          "asset": "/assets/division2/weapons/ar.png",
          "score": 0.8642
        },
        "The Pentagon": {
          "marker": "50",
          "status": "candidate",
          "loot": "Skill Mods",
          "itemId": "skillmod",
          "group": "gear",
          "asset": "/assets/division2/gear/skillmod.png",
          "score": 0.8151
        },
        "The Pentagon: The Director": {
          "marker": "51",
          "status": "unknown",
          "loot": "Backpacks",
          "itemId": "backpack",
          "group": "gear",
          "asset": "/assets/division2/gear/backpack.png",
          "score": 0.7298
        },
        "Tidal Basin": {
          "marker": "31",
          "status": "candidate",
          "loot": "Refactor",
          "itemId": "refactor",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/refactor.png",
          "score": 0.8732
        },
        "United Ironworks: General Anderson": {
          "marker": "47",
          "status": "candidate",
          "loot": "Measured Assembly",
          "itemId": "measuredassembly",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/measuredassembly.png",
          "score": 0.7928
        },
        "ViewPoint Museum": {
          "marker": "33",
          "status": "unknown",
          "loot": "Kneepads",
          "itemId": "kneepads",
          "group": "gear",
          "asset": "/assets/division2/gear/kneepads.png",
          "score": 0.6526
        },
        "Washington National Airport: Bobby Guzmán": {
          "marker": "48",
          "status": "unknown",
          "loot": "Umbra Initiative",
          "itemId": "umbrainitiative",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/umbrainitiative.png",
          "score": 0.6888
        },
        "West End": {
          "marker": "2",
          "status": "candidate",
          "loot": "Overlord Armaments",
          "itemId": "overlordarmaments",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/overlordarmaments.png",
          "score": 0.7528
        },
        "West Potomac Park": {
          "marker": "11",
          "status": "candidate",
          "loot": "Alps Summit Armament",
          "itemId": "alpssummitarmaments",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/alpssummitarmaments.png",
          "score": 0.8166
        },
        "White House": {
          "marker": "6",
          "status": "candidate",
          "loot": "Heartbreaker",
          "itemId": "heartbreaker",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/heartbreaker.png",
          "score": 0.9497
        }
      }
    },
    "ny": {
      "map": "ny",
      "name": "New York",
      "scannedAt": "2026-12-18T20:17:06.86614941Z",
      "imageHash": "ce3150564b7c1c07cbd36c04bc91629516fe5687123f75b5b48f175d88a32215",
      "locations": {
        "Battery Park": {
          "marker": "C",
          "status": "candidate",
          "loot": "Belstone Armory",
          "itemId": "belstonearmory",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/belstonearmory.png",
          "score": 0.9063
        },
        "Civic Center": {
          "marker": "A",
          "status": "candidate",
          "loot": "Striker’s Battlegear",
          "itemId": "strikersbattlegear",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/strikersbattlegear.png",
          "score": 0.9203
        },
        "Financial District": {
          "marker": "D",
          "status": "candidate",
          "loot": "Petrov Defense Group",
          "itemId": "petrovdefensegroup",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/petrovdefensegroup.png",
          "score": 0.9474
        },
        "Liberty Island": {
          "marker": "5",
          "status": "ambiguous",
          "loot": "Ember Engine",
          "itemId": "emberengine",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/emberengine.png",
          "score": 0.9851
        },
        "Pathway Park": {
          "marker": "3",
          "status": "candidate",
          "loot": "Tipping Scales",
          "itemId": "tippingscales",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/tippingscales.png",
          "score": 0.8809
        },
        "Stranded Tanker": {
          "marker": "2",
          "status": "candidate",
          "loot": "Wyvern Wear",
          "itemId": "wyvernwear",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/wyvernwear.png",
          "score": 0.9605
        },
        "The Tombs": {
          "marker": "1",
          "status": "candidate",
          "loot": "Overlord Armaments",
          "itemId": "overlordarmaments",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/overlordarmaments.png",
          "score": 0.8704
        },
        "Two Bridges": {
          "marker": "B",
          "status": "candidate",
          "loot": "Holsters",
          "itemId": "holster",
          "group": "gear",
          "asset": "/assets/division2/gear/holster.png",
          "score": 0.8937
        },
        "Wall Street": {
          "marker": "4",
          "status": "candidate",
          "loot": "Edelweiss GpZ",
          "itemId": "edelweissgpz",
          "group": "brandsets",
          "asset": "/assets/division2/brandsets/edelweissgpz.png",
          "score": 0.9196
        }
      }
    }
  }
}
```

</details>

## Contents

- [How it works](#how-it-works)
- [Architecture](#architecture)
- [Quick start (Docker)](#quick-start-docker)
- [Local development](#local-development)
- [Configuration](#configuration)
- [API reference](#api-reference)
- [Daily loot storage format](#daily-loot-storage-format)
- [Maps & locations](#maps--locations)
- [The scan engine](#the-scan-engine)
- [Localisation: hybrid vs. classic SIFT](#localisation-hybrid-vs-classic-sift)
- [Adding loot items & icons](#adding-loot-items--icons)
- [Tuning recognition thresholds (rules.json)](#tuning-recognition-thresholds-rulesjson)
- [Project layout](#project-layout)
- [Make targets](#make-targets)
- [Tech stack](#tech-stack)

---

## How it works

1. You upload a full-map screenshot (any of the four maps, at the normal map
   zoom, with **Target Loot** enabled).
2. The **Go API** forwards the image to the **Python sidecar**.
3. The sidecar's **scan engine** recognises the map and warps it into a
   canonical frame — by default with a **learned localiser** (a YOLO marker
   detector + point-set registration), falling back to **classic SIFT** feature
   matching when the model is disabled. It then reads the loot icon at every
   mission and district by template-matching against the full Division 2 icon
   library. Either way, **loot identity is never learned** — it is a template
   match, so new loot is just a file-drop (see
   [Adding loot items & icons](#adding-loot-items--icons)).
4. Each location gets a verdict — `candidate` (confident), `review` (usable but
   flagged), `ambiguous` (near-identical icons), or `unknown` (too weak) — plus
   the loot name and its **icon asset URL**.
5. In save mode the API stores the result in `daily_loot_YYYY_MM_DD.json`, keyed by the
   human-readable location name, and serves it back via `GET /api/loot`.

Scanning each map once a day builds up a single file with that day's loot for
every area.

## Architecture

```
          ┌───────────────┐      ┌────────────────────┐      ┌──────────────────────────┐
Browser ─▶│  Go API :8080 │ ───▶ │ Python sidecar :8820│ ───▶ │ ScanEngine               │
          │               │ HTTP │  FastAPI / uvicorn  │      │ OpenCV · numpy · PIL     │
          │ • auth        │      │  POST /scan/{city}  │      │ • localise: hybrid│SIFT   │
          │ • /api/scan   │◀──── │  GET  /health       │◀──── │ • masked NCC match       │
          │ • /api/loot   │ JSON │  (503 until loaded) │      │ • per-map profiles       │
          │ • daily store │      └────────────────────┘      │ • onnxruntime (hybrid)   │
          │ • /assets/... │                                  └──────────────────────────┘
          │ • embedded UI │
          └───────────────┘
```

Two services:

- **`api`** (Go) — login/sessions, the scan endpoint, daily loot storage,
  serving the loot icon images, and an embedded web UI.
- **`sidecar`** (Python) — a FastAPI/uvicorn service wrapping the computer-vision
  engine. Internal to the stack; the API is its only caller. Its `/health` stays
  `503` until the models finish loading, so the API only talks to a scanner that
  is actually ready.

## Quick start (Docker)

Requires Docker with Compose v2.

```bash
# optional: set credentials (otherwise defaults to admin / changeme)
cp .env.example .env && $EDITOR .env

make up            # build + start the stack in the background
make logs          # follow logs
```

Open <http://localhost:8080>, log in, and drag a screenshot onto the page.

```bash
make down          # stop and remove containers (keeps data + images)
make docker-purge  # also delete built images and the stored-loot volume
```

The stored daily-loot JSON lives in the `loot-data` named volume; loot icon
images are served from the vendored asset library mounted read-only.

## Local development

Two processes: the Python sidecar and the Go API.

```bash
# 1. the scan sidecar (loads OpenCV models; needs the Python deps installed)
make sidecar-run          # uvicorn on 127.0.0.1:8820

# 2. the Go API (points DIV2_SIDECAR_ADDR at the local sidecar for you)
make run                  # http://localhost:8080
```

Python dependencies (for the sidecar) are in `sidecar/requirements.txt`:
`numpy`, `pillow`, `opencv-python-headless`, `resvg-py`, `fastapi`,
`uvicorn[standard]`, and `onnxruntime` (only needed for the learned localiser;
without it the engine falls back to SIFT). The Makefile's `PY` variable points
at the interpreter to use; override it for your environment:

```bash
make sidecar-run PY=python
```

Go tooling:

```bash
make build    # -> bin/div2-api
make test     # go test ./...
make check    # fmt + vet + test
```

## Configuration

Settings are read via [`envparser/v3`] from a `.env` file at the project root
(discovered via the `.project-root` marker), with **process-environment
overrides taking precedence** — so `docker-compose` `environment:`/`env_file:`
values win, and any key can be overridden for a single run. Missing keys fall
back to the defaults below, so the server always starts.

| Variable          | Default          | Description                                                                        |
| ----------------- | ---------------- | ---------------------------------------------------------------------------------- |
| `DIV2_HOST`       | `0.0.0.0`        | API bind host                                                                      |
| `DIV2_PORT`       | `8080`           | API bind port                                                                      |
| `DIV2_USERNAME`   | `admin`          | Login user                                                                         |
| `DIV2_PASSWORD`   | `changeme`       | Login (master) password                                                            |
| `DIV2_SECRET_KEY` | _(unset)_        | If set, `DIV2_PASSWORD` is read as an `ENC(...)` value and decrypted with this key |
| `DIV2_DATA_DIR`   | `data`           | Where `daily_loot_*.json` files are written                                        |
| `DIV2_ASSETS_DIR` | `sidecar/assets` | Root for `/assets/` icon serving                                                   |
| `HYBRID_MODEL`    | _(auto)_         | Sidecar-only. Path to the ONNX localiser. Unset → the shipped model is used if present (hybrid on). Set **empty** to force classic SIFT. See [below](#localisation-hybrid-vs-classic-sift). |

The scan sidecar's address is **stack-internal** and not a user-facing setting:
it defaults to the compose service name `sidecar:8820`. Override it only for
local dev via the `DIV2_SIDECAR_ADDR` environment variable (the `make run`
target does this automatically).

[`envparser/v3`]: https://pkg.go.dev/github.com/alexanderthegreat96/envparser/v3

## API reference

All responses are JSON. Scanning and loot endpoints require a session cookie
obtained from `/api/login`.

### `POST /api/login`

```json
{ "username": "admin", "password": "changeme" }
```

Sets an `HttpOnly` `session` cookie (24h). `401` on bad credentials.

### `POST /api/logout`

Clears the session.

### `POST /api/scan?map=<city>` _(auth)_

Body: raw image bytes (`Content-Type: application/octet-stream` or the image
type). `map` is one of `auto` (default), `dc`, `ny`, `bk`, `cp`. Up to 24 MiB.

Choose a scan mode in the UI or pass the optional `mode` query parameter.

- `save` (default) writes to the rotation at scan time. Use current screenshots only.
- `test` runs the same scanner without updating daily loot.
- `legacy` tests screenshots from before the December 17, 2026 update. The
  old E icon could mean Ember Engine or Field General. This mode flags it for
  review and never saves it. Current screenshots have distinct icons.

The API cannot infer a screenshot's age from its pixels. The response includes
`saved` and per-location warnings when applicable. A bad or unrecognised
image returns `422` with a message.

```json
{
  "map": "ny",
  "saved": true,
  "imageHash": "27d86e9…",
  "dimensions": [3840, 2160],
  "matrix": [
    [1, 0, 0],
    [0, 1, 0]
  ],
  "elapsedMs": 2532,
  "results": {
    "A": {
      "location": "Civic Center",
      "status": "candidate",
      "score": 0.955,
      "margin": 0.12,
      "top": [
        {
          "item_id": "corestrength",
          "name": "Core Strength",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/corestrength.png",
          "score": 0.955
        }
      ]
    }
  }
}
```

### `GET /api/loot[?map=<city>]` _(auth)_

Returns the newest day's stored loot (all maps), or just one map with `?map=`.
See the format below.

### `GET /api/health`

`200` if the sidecar is ready, `503` otherwise.

### `GET /assets/division2/<group>/<icon>.png`

The loot icon images referenced by `asset` URLs in results.

### `GET /`

The embedded web UI (login + drag-and-drop scanning + results table).

### `GET /loot-preview`

A read-only web page that renders the latest stored loot (`GET /api/loot`) as
per-map grids of cards — each with the loot icon, location name, loot name,
a status badge, and the match score. Requires a signed-in session.

## Daily loot storage format

Save mode writes each map to `<DIV2_DATA_DIR>/daily_loot_YYYY_MM_DD.json`.
The date is the start of the rotation at **08:00 UTC**. A scan at 07:59 UTC
belongs to the previous day. `scannedAt` and `updated` keep actual UTC times.
Re-scanning replaces that map within its rotation. Existing files are not
migrated. `GET /api/loot` still returns the newest file, which can be older
than the current rotation. Check its date before using the results.

Only a clean `candidate` populates the loot fields on new scans. For
`review`, `ambiguous` and `unknown`, the best match is a separate
`suggestion` with the same shape as an entry in the scan's `top` list.
The score measures similarity. The margin is the lead over the runner-up.

Within a map, `locations` is keyed by the **human-readable location name**
(the in-game `marker` is preserved inside each entry):

```json
{
  "date": "2026-12-18",
  "updated": "2026-12-18T20:02:48Z",
  "maps": {
    "ny": {
      "map": "ny",
      "name": "New York",
      "scannedAt": "2026-12-18T20:02:48Z",
      "imageHash": "27d86e9…",
      "locations": {
        "The Tombs": {
          "marker": "1",
          "status": "candidate",
          "loot": "Gear Mods",
          "itemId": "gearmod",
          "group": "gear",
          "asset": "/assets/division2/gear/gearmod.png",
          "score": 0.955
        },
        "Civic Center": {
          "marker": "A",
          "status": "candidate",
          "loot": "Core Strength",
          "itemId": "corestrength",
          "group": "gearsets",
          "asset": "/assets/division2/gearsets/corestrength.png",
          "score": 0.955
        }
      }
    }
  }
}
```

## Maps & locations

| Code | Map              | Missions | Districts             |
| ---- | ---------------- | -------- | --------------------- |
| `dc` | Washington, D.C. | 26       | 14 (incl. Dark Zones) |
| `ny` | New York         | 5        | 4                     |
| `bk` | Brooklyn         | 7        | 2                     |
| `cp` | Central Park     | 7        | 2                     |

Each location is named: D.C. and all districts use their real in-game names;
Brooklyn/Central Park missions use their catalogued/suggested names; New York
mission names (The Tombs, Stranded Tanker, Pathway Park, Wall Street, Liberty
Island) were mapped from in-game screenshots.

## The scan engine

The engine (`sidecar/engine/`) is self-contained — reference data and the icon
library ship with it. A scan is:

1. **Decode & validate** — single-frame 16:9, ≥1280×720, ≤24 MiB.
2. **Localise** — recognise the map and warp it into a 2048×1152 canonical view.
   Two interchangeable paths produce the same canonical view (see
   [Localisation: hybrid vs. classic SIFT](#localisation-hybrid-vs-classic-sift)):
   the **learned localiser** (default) or **classic SIFT** landmark matching.
   The original RGB view is used for loot scoring either way.
3. **Score** — each location's patch is template-matched (masked normalized
   cross-correlation) against the icon bank, scaled by local contrast, ranked,
   and turned into a verdict. A clear mission padlock is masked. A doubtful
   lock or one covering over 25% of the matched icon requires review.

The calibration and recognition rules were contributed by laurojillian
from ProtoTrack. A brand set normally needs 74% similarity and an 8-point
lead (a gear set 76%); a clear 12-point lead lets either qualify at 62%.
Weapons at 92% or higher need a 3-point lead. Faded D.C. area weapons can
qualify with 72% and a 10-point lead. These exceptions never override warnings.
The exact numbers live in `rules.json` — see
[Tuning recognition thresholds](#tuning-recognition-thresholds-rulesjson).

Run `python -m unittest discover -s tests` from `sidecar/` after installing
the Python dependencies. The tests use packaged data and synthetic icons.

> ⚠️ The engine is empirically calibrated. Its thresholds and reference
> descriptors are tuned together; changing the math can silently alter results.
> See `AGENTS.md` for the baseline-verification workflow before modifying it.

Reference descriptors (`*.npz`) are produced by an offline calibration process
documented in `sidecar/engine/calibration/README.md`.

## Localisation: hybrid vs. classic SIFT

"Localisation" is step 2 of a scan — recognising the map and warping it into the
canonical 2048×1152 view the scorer expects. There are two interchangeable
implementations; both feed the **same** scorer and return the **same** result
shape, so switching between them changes robustness, not the output format.

| | **Hybrid** (learned, default) | **Classic SIFT** |
| --- | --- | --- |
| How | YOLO marker detector → point-set registration fits the map layout → warp | SIFT features matched to reference landmarks → similarity transform → warp |
| Strength | Robust to dim / off-resolution / zoom; recognises shots SIFT rejects | No extra dependency; fully deterministic |
| Cost | `onnxruntime` (CPU) + an ~11 MB ONNX model | none beyond OpenCV |
| Loot identity | identical (template match — **not** learned) | identical |

**Switching approach.** The engine keys off the `HYBRID_MODEL` environment
variable:

- **Unset** → the shipped model at `sidecar/models/best.onnx` is used **if it
  exists** (hybrid is on by default — it recognises dim/off-resolution shots the
  SIFT path fails outright).
- **A path** → use that ONNX model instead.
- **Empty** (`HYBRID_MODEL=`) → force classic SIFT.

It always fails safe: a missing model or missing `onnxruntime` is logged and the
engine silently falls back to SIFT. In Docker the knob lives in `.env`
(`docker-compose.yml` passes `${HYBRID_MODEL-/app/models/best.onnx}` to the
sidecar, so an **empty** `.env` value disables it and an absent key defaults it
on). Locally, just export it:

```bash
HYBRID_MODEL=  make sidecar-run          # classic SIFT
make sidecar-run                         # hybrid (shipped model auto-detected)
```

The detector is trained offline; the model ships committed at
`sidecar/models/best.onnx`. The training/research code and the full pipeline
(build dataset → train on a GPU → export ONNX) live in **`sidecar/ai_engine/`**
— see [`sidecar/ai_engine/README.md`](sidecar/ai_engine/README.md). The
production localiser itself is `sidecar/engine/localize.py` (the `ai_engine`
scripts re-export it, so there is one source of truth).

## Adding loot items & icons

Loot identity is a **template match against the icon library**, so adding a new
item needs **no retraining of anything** — drop in an icon and register it.

1. **Add the icon file** under the right group directory:
   `sidecar/assets/division2/<group>/<id>.<ext>` where `<group>` is one of
   `brandsets`, `gearsets`, `gear`, `weapons`. Formats: `.png`, `.webp`, `.svg`.
   The filename stem is slugged (lowercased, non-alphanumerics stripped) into the
   item id — e.g. `Golan Gear Ltd.png` → `golangearltd`.
2. **Register it in the catalog** `sidecar/assets/division2/division2-assets.json`,
   under the matching group array:
   ```json
   { "id": "newbrand", "name": "New Brand", "icon": "/assets/division2/brandsets/newbrand.png" }
   ```
   The loader matches a file to an entry by its slugged stem, then by an alias,
   then by the `icon` path — so keep the filename, `id`, and `icon` consistent.
3. **(Optional) Pretty display name** — add `"newbrand": "New Brand"` to
   `sidecar/engine/data/labels.json` (keyed by id). Add a filename→id mapping to
   `aliases.json` if the on-disk name can't be slugged to the id.
4. **Restart the sidecar.** It rebuilds the template bank automatically; the
   per-icon work is content-addressed and cached in `sidecar/engine/data/.cache`,
   so only new/changed icons are recomputed.

Icon requirements (enforced at load, bad icons are reported not fatal): must have
contrast and either a real alpha silhouette or a luma one, be roughly square,
and ≤4096 px. Files whose stem ends `_4pc` / `_chest` / `_backpack` are skipped
on purpose (variant art). Near-identical icons are detected and listed in the
catalog's `similar` set — those can legitimately resolve as `ambiguous`.

There is nothing to do on the Go side: results reference the icon by its
`/assets/division2/...` URL, which the API serves directly. (Scanner *locations*
are a fixed per-map layout in `sidecar/engine/data/*.json`; adding or moving
locations is a calibration task, separate from adding loot.)

## Tuning recognition thresholds (rules.json)

How a raw match score becomes a verdict lives in
`sidecar/engine/data/rules.json` (shipped in the image; a restart/rebuild picks
up edits). It is keyed by loot **group**:

```json
{
  "brandsets": {"score": 0.74, "margin": 0.08, "clear": {"score": 0.62, "margin": 0.12}},
  "gearsets":  {"score": 0.76, "margin": 0.08, "clear": {"score": 0.62, "margin": 0.12}},
  "gear":      {"score": 0.80, "margin": 0.09},
  "weapons":   {"score": 0.86, "margin": 0.07, "strong_score": 0.92, "strong_margin": 0.03,
                "faded": {"score": 0.72, "margin": 0.10}}
}
```

- **`score`** — minimum similarity for a confident `candidate`.
- **`margin`** — minimum lead over the runner-up; below it the pick is flagged
  *"top scores are too close"*.
- **`clear`** — a *clear-leader* fallback: trust a lower `score` (e.g. 0.62) when
  the `margin` is decisive (e.g. 0.12). This is how a correct-but-faint read with
  a commanding lead still resolves.
- **`strong_score` / `strong_margin`** (weapons) — a very high score needs only a
  tiny lead.
- **`faded`** (weapons) — the faint D.C. area-weapon exception.

Verdicts are `candidate` (confident) · `review` (usable, flagged) · `ambiguous`
(near-identical alternatives) · `unknown` (too weak).

> ⚠️ These thresholds are **empirically calibrated** — validate any change
> against the sample screenshots before trusting it (see `AGENTS.md`). A useful
> property: easing a `clear` fallback can only *add* candidates, never break an
> existing one, whereas lowering `score`/`margin` can surface wrong confident
> answers. When tuning, measure exactly which locations a change flips (and check
> for regressions) rather than eyeballing one shot. The boundary cases are pinned
> in `sidecar/tests/test_engine.py` (`RulesTest`).

## Project layout

```
cmd/server/            Go API entry point
internal/
  config/              envparser/v3 settings (process-env-first)
  auth/                login, sessions
  scanner/             HTTP client to the sidecar
  loot/                daily loot storage (+ tests)
  api/                 HTTP handlers
web/                   embedded static web UI
sidecar/
  server.py            FastAPI/uvicorn app
  engine/              the scan engine (images, catalog, profiles,
                       alignment, kernels, scoring, engine)
    localize.py        learned localiser (detector + registration)
    data/              reference data (landmarks, layouts, thresholds, rules.json)
    calibration/       offline authoring helpers (not used at runtime)
  models/              shipped ONNX localiser (best.onnx)
  ai_engine/           localiser training/research (dataset, train, export)
  assets/division2/    vendored loot icon library (+ division2-assets.json)
Dockerfile.api         static Go build
Dockerfile.python      uvicorn sidecar
docker-compose.yml
Makefile
```

## Make targets

Run `make help` for the full list. Highlights:

| Target                               | What it does                                    |
| ------------------------------------ | ----------------------------------------------- |
| `make up` / `down` / `restart`       | Start / stop / restart the Docker stack         |
| `make logs` / `ps` / `console`       | Follow logs / status / shell into the api       |
| `make docker-scope`                  | Read-only: list what this compose project owns  |
| `make docker-clean` / `docker-purge` | Remove images (and, for purge, the loot volume) |
| `make run` / `sidecar-run`           | Run the API / sidecar locally                   |
| `make build` / `test` / `check`      | Build the binary / test / fmt+vet+test          |

## Tech stack

- **Go** 1.26 — HTTP API (stdlib `net/http`), `go:embed` web UI, session auth,
  JSON storage, static asset serving. Config via
  [`envparser/v3`](https://pkg.go.dev/github.com/alexanderthegreat96/envparser/v3).
- **Python 3.12** — FastAPI + uvicorn sidecar; OpenCV, numpy, Pillow, resvg-py
  for the computer-vision engine (masked NCC template matching). Localisation is
  either the learned path (`onnxruntime` CPU + a YOLO ONNX model) or classic SIFT.
- **Docker Compose** — two services on an internal network, healthchecks,
  persistent loot volume.
