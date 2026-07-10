# -*- coding: utf-8 -*-
"""ViewProvider Python pour l'objet Wheel ETRTO.

Séparé de ``features/obj_wheel.py`` conformément à CLAUDE.md.
"""

from __future__ import annotations


class ViewProviderWheel:
    """Rendu visuel d'une roue Automotive."""

    def __init__(self, vobj):
        vobj.Proxy = self
        vobj.ShapeColor = (0.15, 0.15, 0.15)
        vobj.Transparency = 20

    def getIcon(self):
        import Automotive
        return Automotive.getIcon("wheel.svg")

    def attach(self, vobj):
        self.Object = vobj.Object

    def getDisplayModes(self, vobj):
        return ["Shaded", "Wireframe", "Flat Lines"]

    def getDefaultDisplayMode(self):
        return "Shaded"

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        pass
