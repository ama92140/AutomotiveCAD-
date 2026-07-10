# -*- coding: utf-8 -*-
"""cmd_suspension_xz.py — Commande "Tracer suspension XZ"."""

import FreeCAD
import FreeCADGui


class CmdSuspensionXZ:

    def GetResources(self):
        import Automotive
        return {
            "Pixmap":   Automotive.getIcon("axis_system.svg"),
            "MenuText": "Tracer suspension XZ…",
            "ToolTip":  "Saisie / chargement Excel TDS et tracé de la suspension en vue XZ",
            "Accel":    "V, X",
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        from ui.panels.suspension_xz_panel import open_dialog
        open_dialog()
