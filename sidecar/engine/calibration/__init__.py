"""Offline authoring helpers — NOT imported by the runtime engine.

The runtime scanner (``engine``) only ever *reads* the pre-built data files in
``engine/data`` (the reference SIFT descriptors and map layouts). This package
holds the offline logic used to *produce* some of that data. It is kept
strictly separate so the import graph of the running sidecar stays small and
free of calibration-only dependencies.

See ``README.md`` in this directory for the full data-provenance picture.
"""
