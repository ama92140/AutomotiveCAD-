# -*- coding: utf-8 -*-
"""Registre des commandes du workbench Architecture PDC (pédalier, colonnes, volant).

Même pattern qu'ArchLateraleCommands.py :
- register_commands() enregistre toutes les commandes FreeCAD
- pdc_commands()      retourne la liste ordonnée des identifiants (tous groupes)
- pdc_group_commands(groupe) retourne ceux d'un groupe (Pédalier, Colonnes, Volant)
"""

from __future__ import annotations
import os
import sys
import traceback

import FreeCAD
import FreeCADGui

_BDIR = os.path.dirname(__file__)
_REGISTERED = False

GROUPS = ("Projet", "Pédalier", "Colonnes", "Volant")


def _ensure_root_on_syspath() -> None:
    if _BDIR not in sys.path:
        sys.path.insert(0, _BDIR)


def pdc_commands() -> list[str]:
    """Liste ordonnée des commandes PDC (ordre menu)."""
    _ensure_root_on_syspath()
    from commands.architecture.pdc.commands import PDC_DEFS
    return [cmd_id for _group, cmd_id, _label, _tip, _action in PDC_DEFS]


def pdc_group_commands(group: str) -> list[str]:
    _ensure_root_on_syspath()
    from commands.architecture.pdc.commands import PDC_DEFS
    return [cmd_id for g, cmd_id, _label, _tip, _action in PDC_DEFS if g == group]


def register_commands() -> None:
    global _REGISTERED
    if _REGISTERED:
        return

    _ensure_root_on_syspath()
    try:
        from commands.architecture.pdc.commands import make_pdc_commands
        for _group, cmd_id, cmd_obj in make_pdc_commands():
            FreeCADGui.addCommand(cmd_id, cmd_obj)
        FreeCAD.Console.PrintLog("[ArchPDC] Commandes enregistrées\n")
    except Exception:
        FreeCAD.Console.PrintError(
            "[ArchPDC] ECHEC enregistrement commandes:\n" + traceback.format_exc()
        )

    _REGISTERED = True
