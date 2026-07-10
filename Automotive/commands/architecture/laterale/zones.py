# -*- coding: utf-8 -*-
"""Commandes de zones pour l'Architecture Latérale.

Chaque entrée de ZONE_DEFS = (clé interne, identifiant FreeCAD, libellé menu).
Les commandes sont des squelettes prêts à recevoir leur logique métier.
"""

from __future__ import annotations
import FreeCAD

ZONE_DEFS = [
    ("Bavolet",       "Automotive_ArchLat_Bavolet",      "Bavolet"),
    ("PiedA_P1",      "Automotive_ArchLat_PiedA_P1",     "Pied A partie 1"),
    ("PiedB_P1",      "Automotive_ArchLat_PiedB_P1",     "Pied B partie 1"),
    ("Vitre",         "Automotive_ArchLat_Vitre",        "Vitre"),
    ("Devers",        "Automotive_ArchLat_Devers",       "Dévers"),
    ("ZoneHaute",     "Automotive_ArchLat_ZoneHaute",    "Zone haute"),
    ("PiedA_P2",      "Automotive_ArchLat_PiedA_P2",     "Pied A partie 2"),
    ("PiedB_P2",      "Automotive_ArchLat_PiedB_P2",     "Pied B partie 2"),
    ("Piedc",         "Automotive_ArchLat_Piedc",        "Piedc"),
    ("PorteAvant",    "Automotive_ArchLat_PorteAvant",   "Porte avant"),
    ("PorteArriere",  "Automotive_ArchLat_PorteArriere", "Porte Arrière"),
]


class _ZoneCommand:
    """Commande générique pour une zone d'Architecture Latérale."""

    def __init__(self, cmd_id: str, label: str) -> None:
        self._cmd_id = cmd_id
        self._label = label

    def GetResources(self):
        return {
            "MenuText": self._label,
            "ToolTip":  f"Architecture Latérale — {self._label}",
        }

    def IsActive(self):
        return True

    def Activated(self):
        FreeCAD.Console.PrintMessage(
            f"[ArchLat] Zone activée : {self._label}\n"
        )


def make_zone_commands() -> list[tuple[str, str, _ZoneCommand]]:
    """Retourne la liste (clé, cmd_id, instance commande) pour chaque zone."""
    return [
        (zone_key, cmd_id, _ZoneCommand(cmd_id, label))
        for zone_key, cmd_id, label in ZONE_DEFS
    ]
