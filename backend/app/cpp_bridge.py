from __future__ import annotations

"""
Optional pybind11 bridge for the C++20 graph engine (`engine_cpp`).

When `gridfault_cpp` is compiled and importable (e.g., via Docker or a local CMake build),
localisation/scoring kernels can route through C++. Otherwise the pure-Python reference
engine runs with identical output contracts.
"""

from typing import Optional

try:
    import gridfault_cpp  # type: ignore[import-not-found]
except ImportError:
    gridfault_cpp = None


def active_engine_name() -> str:
    return "cpp20-pybind11" if gridfault_cpp is not None else "python-ref"


def get_cpp_module() -> Optional[object]:
    return gridfault_cpp
