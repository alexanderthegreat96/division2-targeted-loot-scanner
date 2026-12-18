"""Filesystem locations used across the engine.

Everything the runtime scanner needs lives inside this package under ``data``;
the only external dependency is the icon asset library, which is vendored next
to the package under ``sidecar/assets``.
"""

from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
DATA = PACKAGE / "data"
ASSETS = PACKAGE.parent / "assets" / "division2"
