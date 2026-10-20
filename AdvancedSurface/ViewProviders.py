# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Fournisseur de vue des résultats de courbes et de points

Reprend la méthode de l'ancien point de construction, qui s'affichait correctement : un fournisseur de vue Python dont le
mode d'affichage par défaut est « Points » pour un résultat réduit à des sommets (dans la vue Part, des sommets isolés ne
sont dessinés que dans ce mode), avec taille et couleur lisibles ; « Flat Lines » sinon. Aucun effet hors interface graphique.
"""

import os

import FreeCAD as App

_ICON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Gui", "Resources", "icons", "AdvancedSurface_Workbench.svg")


def _set(vobj, prop, value):
    try:                                           # une propriété refusée n'empêche pas les autres
        setattr(vobj, prop, value)
    except Exception:
        pass


def _vertices_only(obj):
    try:
        shape = obj.Shape
        return (not shape.isNull()) and bool(shape.Vertexes) and not shape.Edges
    except Exception:
        return False


class ViewProviderResult:
    def __init__(self, vobj):
        vobj.Proxy = self
        self.Object = getattr(vobj, "Object", None)
        self._style(vobj)

    def _style(self, vobj):
        _set(vobj, "PointColor", (1.0, 0.8, 0.0))              # la taille des points ne change que pour un résultat de sommets

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        return _ICON

    def getDisplayModes(self, vobj):
        return ["Flat Lines", "Points"]

    def getDefaultDisplayMode(self):
        return "Points" if self.Object is not None and _vertices_only(self.Object) else "Flat Lines"

    def updateData(self, obj, prop):
        """Quand la forme change (sommets <-> courbes), le mode d'affichage suit."""
        if prop != "Shape":
            return
        vobj = getattr(obj, "ViewObject", None)
        if vobj is None:
            return
        try:
            shape = obj.Shape
            curves_only = (not shape.isNull()) and bool(shape.Edges) and not shape.Faces
        except Exception:
            curves_only = False
        vertices = _vertices_only(obj)
        wanted = "Points" if vertices else "Flat Lines"
        # les extrémités d'une courbe sont aussi dessinées comme des points : grosses, elles cachent une courbe courte
        _set(vobj, "PointSize", 8.0 if vertices else 2.0)
        try:
            if vobj.DisplayMode != wanted:
                vobj.DisplayMode = wanted
        except Exception:
            pass
        if curves_only:                                 # courbes : traits lisibles, sans toucher aux faces
            _set(vobj, "LineColor", (1.0, 0.8, 0.0))
            _set(vobj, "LineWidth", 2.0)

    def onChanged(self, vobj, prop):
        pass

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None


def attach_result_view(obj):
    """Associe le fournisseur de vue à ``obj`` s'il est affiché et n'en a pas encore (sans effet hors interface graphique)."""
    vobj = getattr(obj, "ViewObject", None)
    if vobj is None or getattr(vobj, "Proxy", None) is not None:
        return False
    try:
        ViewProviderResult(vobj)
        return True
    except Exception as exc:                                       # l'affichage ne doit jamais empêcher la création
        App.Console.PrintWarning("[AdvancedSurface] Fournisseur de vue : %s\n" % exc)
        return False
