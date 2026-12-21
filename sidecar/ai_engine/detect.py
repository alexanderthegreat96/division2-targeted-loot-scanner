"""ONNX inference for the loot-marker detector (CPU, onnxruntime).

The implementation now lives in the sidecar as the single production source
(``engine.localize``); this re-export keeps the research scripts importing
``from detect import Detector`` working.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # sidecar/
from engine.localize import Detector  # noqa: E402,F401
