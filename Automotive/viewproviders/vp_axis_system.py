# -*- coding: utf-8 -*-
"""ViewProvider Python pour l'objet AxisSystem ISO 4130.

Séparé de ``features/obj_axis_system.py`` conformément à CLAUDE.md.
"""

from __future__ import annotations


class ViewProviderAxisSystem:
    """Rendu visuel du système d'axes ISO 4130."""

    def __init__(self, vobj):
        vobj.Proxy = self
        vobj.LineWidth = 2.5
        vobj.Transparency = 90

    def getIcon(self):
        import Automotive
        return Automotive.getIcon("axis_system.svg")

    def attach(self, vobj):
        self.Object = vobj.Object

    def getDisplayModes(self, vobj):
        return ["Wireframe", "Shaded", "Flat Lines"]

    def getDefaultDisplayMode(self):
        return "Wireframe"

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        pass
