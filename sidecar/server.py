"""Division 2 targeted-loot scan sidecar.

A small FastAPI service wrapping the scan engine. Screenshots are posted as raw
image bytes; the engine recognises which map they belong to and returns the
targeted loot for every location, including the icon asset URLs.

The model stays here because the engine depends on OpenCV/numpy/PIL, which the
Go API cannot load; the API calls this service over HTTP on the internal
network.

Contract
--------
POST /scan/{city}   city in auto|dc|ny|bk|cp; body = raw image bytes
                    -> 200 scan result
                    -> 400 unknown map
                    -> 413 image too large / empty
                    -> 422 could not scan (unrecognised / off-zoom image)
                    -> 503 engine not loaded
GET  /health        -> 200 when the engine is loaded, 503 otherwise
GET  /              -> service description
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

# The scan engine lives alongside this file as the `engine` package.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from engine import ScanEngine  # noqa: E402
from engine.images import MAX_BYTES  # noqa: E402

CITIES = ("auto", "dc", "ny", "bk", "cp")

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s - %(levelname)s - div2-sidecar: %(message)s",
)
log = logging.getLogger("div2-sidecar")


class _State:
    """Holds the loaded engine and the reason it failed, if it did."""

    engine: Optional[ScanEngine] = None
    error: Optional[str] = None


state = _State()


def load_engine() -> None:
    """Load the scan engine once at startup.

    A failure is recorded rather than raised: the service still starts and
    answers /health with the reason, which is easier to diagnose than a
    container that exits on boot. The Go API treats an unhealthy sidecar as
    "cannot scan", never as a silent success.
    """
    try:
        t = time.perf_counter()
        state.engine = ScanEngine()
        state.error = None
        log.info("scan engine loaded in %dms", (time.perf_counter() - t) * 1000)
    except Exception as exc:  # noqa: BLE001 - reported through /health
        state.engine = None
        state.error = f"{type(exc).__name__}: {exc}"
        log.error("failed to load scan engine: %s", state.error)


@asynccontextmanager
async def lifespan(_: FastAPI):
    load_engine()
    yield


app = FastAPI(
    title="Division 2 Targeted Loot Scanner",
    description=(
        "Recognises a Division 2 full-map screenshot and returns the targeted "
        "loot for every location, with icon asset URLs."
    ),
    version="19.0",
    lifespan=lifespan,
)


@app.get("/health")
def health() -> JSONResponse:
    """Report whether the engine is loaded (503 until it is)."""
    if state.engine is None:
        return JSONResponse(
            {"status": False, "error": state.error or "engine not loaded"},
            status_code=503,
        )
    return JSONResponse({"status": True, "maps": list(CITIES)})


@app.get("/")
def index() -> dict:
    """Describe the service."""
    return {
        "status": True,
        "service": "Division 2 Targeted Loot Scanner",
        "endpoints": ["/scan/{city}", "/health", "/docs"],
    }


@app.post("/scan/{city}")
async def scan(city: str, request: Request) -> JSONResponse:
    """Scan one screenshot. 'auto' detects the map; a city id forces it."""
    if state.engine is None:
        return JSONResponse(
            {"error": state.error or "engine not loaded"}, status_code=503
        )
    if city not in CITIES:
        return JSONResponse({"error": f"unknown map: {city}"}, status_code=400)

    data = await request.body()
    if not 0 < len(data) <= MAX_BYTES:
        return JSONResponse(
            {"error": "image too large or empty (max 24 MiB)"}, status_code=413
        )

    try:
        result = state.engine.scan(city, data)
        log.info(
            "scan/%s -> map=%s elapsed=%dms",
            city, result.get("map"), result.get("elapsedMs"),
        )
        return JSONResponse(result)
    except ValueError as exc:
        log.warning("scan/%s rejected: %s", city, exc)
        return JSONResponse({"error": str(exc)}, status_code=422)
    except Exception:
        log.exception("scan/%s failed", city)
        return JSONResponse({"error": "internal error"}, status_code=500)


if __name__ == "__main__":
    import uvicorn

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8820)
    args = parser.parse_args()
    uvicorn.run(app, host=args.host, port=args.port, workers=1)
