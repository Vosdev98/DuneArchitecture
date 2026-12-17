"""Finds features by their entrypoint file. There is no list to maintain."""

import importlib
import pkgutil

import features
from core.feature import Feature


def load_features() -> dict[str, Feature]:
    """Import every features/<name>/entrypoint.py and return its feature by name."""
    found: dict[str, Feature] = {}
    for module in pkgutil.iter_modules(features.__path__):
        path = f"{features.__name__}.{module.name}.entrypoint"
        feature = getattr(importlib.import_module(path), "feature", None)
        if not isinstance(feature, Feature):
            raise TypeError(f"{path} must export `feature`, a core.feature.Feature")
        if feature.name in found:
            raise ValueError(f"two features are named {feature.name!r}")
        found[feature.name] = feature
    return found
