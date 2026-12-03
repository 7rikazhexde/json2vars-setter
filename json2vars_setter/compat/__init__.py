"""
OS-aware compatibility data: "is language version X installable on runner label Y?"

- :mod:`json2vars_setter.compat.runners` — runner label -> OS release / arch map
- :mod:`json2vars_setter.compat.query` — the query API used by the matrix
  generation pre-check and runtime OS resolution
"""

from json2vars_setter.compat.query import CompatibilityIndex, load_index

__all__ = ["CompatibilityIndex", "load_index"]
