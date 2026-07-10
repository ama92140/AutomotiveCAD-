# -*- coding: utf-8 -*-
"""Registre des commandes du workbench Architecture Latérale.

Même pattern qu'AutomotiveCommands.py :
- register_commands() enregistre toutes les commandes FreeCAD
- zone_commands()      retourne la liste ordonnée des identifiants
"""

from __future__ import annotations
import os
import sys
import traceback

import FreeCAD
import FreeCADGui

_BDIR = os.path.dirname(__file__)
_REGISTERED = False


def _ensure_root_on_syspath() -> None:
    if _BDIR not in sys.path:
        sys.path.insert(0, _BDIR)


def zone_commands() -> list[str]:
    """Liste ordonnée des commandes de zones (ordre menu)."""
    _ensure_root_on_syspath()
    from commands.architecture.laterale.zones import ZONE_DEFS
    return [cmd_id for _, cmd_id, _ in ZONE_DEFS]


def register_commands() -> None:
    global _REGISTERED
    if _REGISTERED:
        return

    _ensure_root_on_syspath()
    try:
        from commands.architecture.laterale.zones import make_zone_commands
        for _key, cmd_id, cmd_obj in make_zone_commands():
            FreeCADGui.addCommand(cmd_id, cmd_obj)
        FreeCAD.Console.PrintLog("[ArchLat] Commandes de zones enregistrées\n")
    except Exception:
        FreeCAD.Console.PrintError(
            "[ArchLat] ECHEC enregistrement zones:\n" + traceback.format_exc()
        )

    _REGISTERED = True
