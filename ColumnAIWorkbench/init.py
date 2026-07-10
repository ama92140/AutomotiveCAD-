# -*- coding: utf-8 -*-
"""Application bootstrap for the ColumnAI workbench."""

from __future__ import annotations

import os
import sys

import FreeCAD as App


WORKBENCH_NAME = "ColumnAIWorkbench"


def _candidate_workbench_dirs():
    candidates = []

    try:
        candidates.append(os.path.dirname(os.path.abspath(__file__)))  # noqa: F821
    except Exception:
        pass

    try:
        candidates.append(os.path.join(App.getResourceDir(), "Mod", WORKBENCH_NAME))
    except Exception:
        pass

    try:
        for entry in list(sys.path):
            if entry and os.path.basename(os.path.normpath(entry)) == WORKBENCH_NAME:
                candidates.append(entry)
    except Exception:
        pass

    result = []
    seen = set()
    for entry in candidates:
        if not entry:
            continue
        key = os.path.normcase(os.path.normpath(entry))
        if key not in seen:
            seen.add(key)
            result.append(entry)
    return result


def _ensure_workbench_dir_on_syspath():
    for candidate in _candidate_workbench_dirs():
        if os.path.isdir(candidate):
            if candidate not in sys.path:
                sys.path.insert(0, candidate)
            return candidate

    fallback = os.path.join(os.getcwd(), WORKBENCH_NAME)
    if os.path.isdir(fallback) and fallback not in sys.path:
        sys.path.insert(0, fallback)
        return fallback
    return fallback


def Initialize():
    _ensure_workbench_dir_on_syspath()
    import ColumnAI  # noqa: F401


def FreeCADStart():
    return None
