# -*- coding: utf-8 -*-
"""GUI bootstrap for the ColumnAI workbench."""

from __future__ import annotations

import os
import sys

import FreeCAD as App
import FreeCADGui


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


WORKBENCH_DIR = _ensure_workbench_dir_on_syspath()
import ColumnAI


class ColumnAIWorkbench(FreeCADGui.Workbench):
    MenuText = "Column AI"
    ToolTip = "Workbench IA pour colonne de direction"
    Icon = os.path.join(WORKBENCH_DIR, "Resources", "icons", "column_ai.svg")

    def Initialize(self):
        FreeCADGui.addCommand("GenerateColumn", ColumnAI.GenerateColumnCmd())
        FreeCADGui.addCommand("OptimizeColumn", ColumnAI.OptimizeColumnCmd())
        self.appendToolbar("Column AI Tools", ["GenerateColumn", "OptimizeColumn"])

    def Activated(self):
        pass

    def Deactivated(self):
        pass


FreeCADGui.addWorkbench(ColumnAIWorkbench())
