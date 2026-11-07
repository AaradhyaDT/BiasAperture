"""BiasAperture: a diagnostic framework for demographic bias auditing.

The version below is the single runtime source of truth. ``pyproject.toml``
carries the same value for packaging, and ``test_version_consistency`` fails
the build if the two ever drift apart.
"""

from __future__ import annotations

__version__ = "1.0.0"

__all__ = ["__version__"]
