"""Division 2 targeted-loot scan engine.

Public surface:
    ScanEngine  — load once, then call .scan(city, image_bytes).

Cities: 'auto', 'dc', 'ny', 'bk', 'cp'.
"""

from .engine import ScanEngine

__all__ = ["ScanEngine"]
