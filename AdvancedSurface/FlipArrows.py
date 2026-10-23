# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Flèches de sens dans la vue 3D

Comme CATIA, une flèche rouge est dessinée sur chaque support d'un congé : elle indique le côté où se trouve la bille.
Un clic sur la flèche inverse ce côté. Chaque flèche est un objet Part temporaire du document (nom ``AS_FlipArrow<n>``) : le
clic passe donc par la sélection ordinaire de FreeCAD, que le panneau observe déjà. Les flèches sont supprimées à la fermeture
du panneau.
"""

import FreeCAD as App

#: type de commande -> (champ face, champ d'inversion) pour chaque support fléché
ARROW_FIELDS = {
    "ShapeFillet": (("Face1", "Flip1"), ("Face2", "Flip2")),
    "FaceFillet": (("Face1", "Flip1"), ("Face2", "Flip2")),
    "TritangentFillet": (("Face1", "Flip1"), ("Face2", "Flip2")),
    "Blend": (("Curve1", "Reverse1"), ("Curve2", "Reverse2")),                 # départ du raccord sur chaque courbe
}

PREFIX = "AS_FlipArrow"


def arrow_data(obj, face_prop, flip_prop):
    """(point, direction unitaire, longueur) de la flèche d'un support ; None tant que la face n'est pas choisie."""
    if face_prop.startswith("Curve"):                                  # blend surface: arrow at the middle of the curve
        from BlendSurfaceFeature import departure_arrow
        found = departure_arrow(obj, int(face_prop[-1]))
        return None if found is None else (found[0], found[1], found[2])
    from RibbonFillet import _face
    try:
        face = _face(obj, face_prop)
    except Exception:
        return None
    u0, u1, v0, v1 = face.ParameterRange
    u, v = 0.5 * (u0 + u1), 0.5 * (v0 + v1)
    point, normal = face.valueAt(u, v), face.normalAt(u, v)
    if bool(getattr(obj, flip_prop, False)):
        normal = normal * -1.0
    length = max(1e-3, 0.18 * face.BoundBox.DiagonalLength)
    return point, normal, length


def arrow_shape(point, direction, length):
    """Flèche pleine (fût cylindrique et pointe conique) partant de ``point`` selon ``direction``."""
    import Part
    d = App.Vector(direction)
    d.normalize()
    shaft = Part.makeCylinder(0.03 * length, 0.7 * length, App.Vector(point), d)
    head = Part.makeCone(0.09 * length, 0.0, 0.3 * length, App.Vector(point) + d * (0.7 * length), d)
    return Part.Compound([shaft, head])


class FlipArrows:
    """Flèches de sens d'un panneau ; ``panel.toggle_flip(champ)`` est appelé au clic sur l'une d'elles."""

    def __init__(self, panel):
        self.panel = panel
        self.fields = ARROW_FIELDS.get(panel.entry.kind, ())
        self.names = []

    @property
    def active(self):
        return bool(self.names)

    def _document(self):
        return getattr(self.panel.obj, "Document", None)

    def refresh(self):
        """Redessine les flèches (support choisi ou sens modifié)."""
        self.clear()
        doc = self._document()
        if doc is None or not self.fields:
            return
        for index, (face_prop, flip_prop) in enumerate(self.fields):
            data = arrow_data(self.panel.obj, face_prop, flip_prop)
            if data is None:
                continue
            try:
                arrow = doc.addObject("Part::Feature", "%s%d" % (PREFIX, index))
                arrow.Shape = arrow_shape(*data)
                arrow.Label = "Sens %d" % (index + 1)
                view = getattr(arrow, "ViewObject", None)
                if view is not None:
                    view.ShapeColor = (0.9, 0.05, 0.05)
                    view.LineColor = (0.9, 0.05, 0.05)
                    view.ShowInTree = False
                self.names.append(arrow.Name)
            except Exception as exc:
                App.Console.PrintWarning("[AdvancedSurface] Flèches de sens : %s\n" % exc)

    def clear(self):
        doc = self._document()
        for name in self.names:
            try:
                if doc is not None and doc.getObject(name) is not None:
                    doc.removeObject(name)
            except Exception:
                pass
        self.names = []

    def index_of(self, object_name):
        """Numéro du champ fléché dont ``object_name`` est la flèche ; None si ce n'est pas une de nos flèches."""
        for name in self.names:
            if name == object_name:
                return int(name[len(PREFIX):len(PREFIX) + 1])
        return None

    def handle_pick(self, object_name):
        """Clic sur un objet de la vue : True si c'était une flèche (le sens du support correspondant est alors inversé)."""
        index = self.index_of(object_name)
        if index is None or index >= len(self.fields):
            return False
        self._later(lambda name=self.fields[index][1]: self.panel.toggle_flip(name))
        return True

    @staticmethod
    def _later(call):
        """Exécute ``call`` après l'événement de sélection en cours (la flèche cliquée est supprimée et recréée)."""
        try:
            try:
                from PySide import QtCore
            except ImportError:
                from PySide6 import QtCore
            if QtCore.QCoreApplication.instance() is None:             # no event loop (tests, console)
                call()
                return
            QtCore.QTimer.singleShot(0, call)
        except Exception:
            call()
