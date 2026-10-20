# -*- coding: utf-8 -*-
"""Make AdvancedSurface tests import *this* checkout.

Importing FreeCAD runs the user Mod directory, which may expose another copy of the
workbench (e.g. a junction to a sibling checkout) and import its ``advanced_surface_*``
modules first. These helpers drop such modules and put this repository first on
``sys.path`` so test results do not depend on collection order.
"""
from __future__ import annotations

import sys
from pathlib import Path

_PREFIXES = ("advanced_surface_",)
_FEATURE_MODULES = {
    "AdvancedSurfaceFeatures", "BlendSurfaceFeature", "FillFeature", "OffsetSurfaceFeature",
    "SweepFeature", "ThroughCurvesFeature", "WireframeFeatures", "WireframeCurves", "WireframeOps", "HybridOps", "HybridTopo", "GuidedLoft", "RibbonFillet", "DevelopOps", "AnalysisOps", "GsoOps", "FeatureCatalog", "GenericPanel", "PropertySchema", "ReflectLine", "FloatingDialog", "ViewProviders", "CurveOps", "LawOps", "RepeatOps", "ExtractOps", "TransformOps",
}


def prefer_repo_modules(repo_root: Path) -> None:
    root = repo_root.resolve()
    adv = str(root / "AdvancedSurface")
    for extra in (adv, str(root)):
        if extra in sys.path:
            sys.path.remove(extra)
        sys.path.insert(0, extra)
    for name, mod in list(sys.modules.items()):
        if not (name.startswith(_PREFIXES) or name in _FEATURE_MODULES):
            continue
        origin = getattr(mod, "__file__", None) or ""
        if origin:
            try:
                Path(origin).resolve().relative_to(root)
                continue                                   # already from this checkout
            except ValueError:
                pass
        sys.modules.pop(name, None)
