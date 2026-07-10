# -*- coding: utf-8 -*-
"""ViewProvider pour AutomotiveConstructionLine."""
from __future__ import annotations

import FreeCAD


class ViewProviderConstructionLine:
    """Représentation visuelle d'une ligne de construction."""

    def __init__(self, vobj):
        vobj.Proxy = self
        self._setup_view(vobj)

    def _setup_view(self, vobj):
        try:
            vobj.LineColor  = (0.0, 0.6, 0.0)   # vert construction
            vobj.LineWidth  = 2.0
            vobj.PointColor = (0.0, 0.6, 0.0)
            vobj.PointSize  = 4.0
        except Exception:
            pass

    def getIcon(self):
        import Automotive
        return Automotive.getIcon("construction_line.svg")

    def attach(self, vobj):
        self.Object = vobj.Object

    def getDisplayModes(self, vobj):
        return ["Flat Lines", "Wireframe"]

    def getDefaultDisplayMode(self):
        return "Flat Lines"

    def onChanged(self, vobj, prop):
        pass

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        pass
