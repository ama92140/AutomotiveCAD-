# -*- coding: utf-8 -*-
"""Automotive workbench core helpers (Python-only bootstrap)."""

from __future__ import annotations

import os
import FreeCAD

AUTOMOTIVE_VERSION = "0.1.0"
AUTOMOTIVE_PROTOCOL_VERSION = 1
AUTOMOTIVE_ROOT = os.path.dirname(__file__)


def _candidate_resource_dirs():
    candidates = []
    try:
        fc_mod = os.path.join(FreeCAD.getResourceDir(), "Mod", "Automotive")
        candidates.append(os.path.join(fc_mod, "ui", "resources"))
        candidates.append(os.path.join(fc_mod, "ui", "Resources"))
        candidates.append(os.path.join(fc_mod, "Resources"))
    except Exception:
        pass
    candidates.append(os.path.join(AUTOMOTIVE_ROOT, "ui", "resources"))
    candidates.append(os.path.join(AUTOMOTIVE_ROOT, "ui", "Resources"))
    candidates.append(os.path.join(AUTOMOTIVE_ROOT, "Resources"))
    candidates.append(os.path.join(AUTOMOTIVE_ROOT, "resources"))
    return candidates


def get_resource_dir():
    for path in _candidate_resource_dirs():
        if os.path.isdir(path):
            return path
    return os.path.join(AUTOMOTIVE_ROOT, "ui", "resources")


def get_icons_dir():
    for base in _candidate_resource_dirs():
        icons = os.path.join(base, "icons")
        if os.path.isdir(icons):
            return icons
    return os.path.join(AUTOMOTIVE_ROOT, "ui", "resources", "icons")


AUTOMOTIVE_RESOURCES = get_resource_dir()
AUTOMOTIVE_ICONS = get_icons_dir()


def registerTypes():
    """Import FeaturePython object modules once so they are available at runtime."""
    from features import obj_axis_system         # noqa: F401
    from features import obj_vehicle             # noqa: F401
    from features import obj_wheel               # noqa: F401
    from features import obj_construction_point  # noqa: F401
    from features import obj_construction_line   # noqa: F401
    from features import obj_vehicle_context     # noqa: F401
    from features import obj_vehicle_references  # noqa: F401
    from features import vehicle_ergonomics       # noqa: F401
    import viewproviders  # noqa: F401  — force l'enregistrement des VP
    FreeCAD.Console.PrintLog("[Automotive] Python types registered\n")


def getVersion():
    return AUTOMOTIVE_VERSION


def getProtocolVersion():
    return AUTOMOTIVE_PROTOCOL_VERSION


def getActiveVehicle():
    doc = FreeCAD.ActiveDocument
    if not doc:
        return None
    for obj in doc.Objects:
        if getattr(obj, "AutomotiveType", None) == "Vehicle":
            return obj
    return None


def getIcon(name: str):
    path = os.path.join(get_icons_dir(), name)
    if os.path.exists(path):
        return path
    fallback = os.path.join(get_icons_dir(), "menu_voiture.svg")
    if os.path.exists(fallback):
        return fallback
    return ":/icons/Part_3D_object.svg"


FreeCAD.Console.PrintLog(f"[Automotive] Module loaded — v{AUTOMOTIVE_VERSION}\n")
