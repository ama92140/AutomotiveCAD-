# -*- coding: utf-8 -*-
"""ViewProvider pour AutomotiveConstructionPoint."""
from __future__ import annotations

import FreeCAD


class ViewProviderConstructionPoint:
    """Représentation visuelle d'un point de construction."""

    def __init__(self, vobj):
        vobj.Proxy = self
        self._setup_view(vobj)

    def _setup_view(self, vobj):
        try:
            vobj.PointColor  = (1.0, 0.8, 0.0)   # jaune construction
            vobj.PointSize   = 8.0
            vobj.LineColor   = (1.0, 0.8, 0.0)
            vobj.LineWidth   = 1.0
        except Exception:
            pass

    def getIcon(self):
        import Automotive
        return Automotive.getIcon("construction_point.svg")

    def attach(self, vobj):
        self.Object = vobj.Object

    def getDisplayModes(self, vobj):
        return ["Flat Lines", "Points"]

    def getDefaultDisplayMode(self):
        return "Points"

    def onChanged(self, vobj, prop):
        pass

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        pass
