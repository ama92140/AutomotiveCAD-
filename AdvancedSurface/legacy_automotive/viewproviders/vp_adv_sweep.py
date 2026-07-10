# -*- coding: utf-8 -*-
"""ViewProvider Python pour AutomotiveAdvSweep."""
from __future__ import annotations

import FreeCAD


class ViewProviderAdvSweep:

    def __init__(self, vobj):
        vobj.Proxy = self
        self._setup(vobj)

    def _setup(self, vobj):
        try:
            vobj.ShapeColor   = (0.2, 0.6, 0.9)
            vobj.Transparency = 30
            vobj.LineWidth    = 1.5
            vobj.LineColor    = (0.1, 0.4, 0.7)
        except Exception:
            pass

    def getIcon(self):
        import Automotive
        return Automotive.getIcon("menu_voiture.svg")

    def attach(self, vobj):
        self.Object = vobj.Object

    def getDisplayModes(self, vobj):
        return ["Shaded", "Wireframe", "Flat Lines"]

    def getDefaultDisplayMode(self):
        return "Shaded"

    def onChanged(self, vobj, prop):
        pass

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        pass
