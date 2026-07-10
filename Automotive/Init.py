# -*- coding: utf-8 -*-
"""Automotive module bootstrap (non-GUI)."""

import FreeCAD as App

try:
    import Automotive
    Automotive.registerTypes()
    App.Console.PrintMessage("[Automotive] Init.py loaded\n")
except Exception as exc:
    App.Console.PrintError(f"[Automotive] Init.py failed: {exc}\n")
