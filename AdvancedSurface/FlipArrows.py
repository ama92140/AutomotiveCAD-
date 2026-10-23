# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Flèches de sens dans la vue 3D

Comme CATIA, une flèche rouge est dessinée sur chaque support d'un congé : elle indique le côté où se trouve la bille.
Un clic sur la flèche inverse ce côté. Les flèches sont des nœuds Coin3D ajoutés à la scène de la vue active ; le clic est
détecté par un rappel d'événement et un tirage de rayon limité à ces nœuds. Sans vue 3D (tests, console), rien n'est dessiné.
"""

import FreeCAD as App

#: type de commande -> (champ face, champ d'inversion) pour chaque support fléché
ARROW_FIELDS = {
    "ShapeFillet": (("Face1", "Flip1"), ("Face2", "Flip2")),
    "FaceFillet": (("Face1", "Flip1"), ("Face2", "Flip2")),
    "TritangentFillet": (("Face1", "Flip1"), ("Face2", "Flip2")),
    "Blend": (("Curve1", "Reverse1"), ("Curve2", "Reverse2")),                 # départ du raccord sur chaque courbe
}

_NAME = "AsFlipArrow"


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


def _coin():
    try:
        from pivy import coin
        return coin
    except Exception:
        return None


def _active_view():
    try:
        import FreeCADGui as Gui
        return Gui.ActiveDocument.ActiveView
    except Exception:
        return None


class FlipArrows:
    """Flèches de sens d'un panneau de congé ; ``panel.toggle_flip(champ)`` est appelé au clic sur l'une d'elles."""

    def __init__(self, panel):
        self.panel = panel
        self.fields = ARROW_FIELDS.get(panel.entry.kind, ())
        self.root = None
        self._view = None
        self._callback = None

    @property
    def active(self):
        return self.root is not None

    def refresh(self):
        """Redessine les flèches (face choisie ou sens modifié)."""
        self.clear()
        coin, view = _coin(), _active_view()
        if coin is None or view is None or not self.fields:
            return
        try:
            root = coin.SoSeparator()
            count = 0
            for index, (face_prop, flip_prop) in enumerate(self.fields):
                data = arrow_data(self.panel.obj, face_prop, flip_prop)
                if data is not None:
                    root.addChild(self._arrow(coin, index, *data))
                    count += 1
            if not count:
                return
            view.getSceneGraph().addChild(root)
            self.root, self._view = root, view
        except Exception as exc:
            App.Console.PrintWarning("[AdvancedSurface] Flèches de sens : %s\n" % exc)
            self.clear()
            return
        try:                                                           # the arrows stay visible even if clicking is unavailable
            view.addEventCallbackPivy(coin.SoMouseButtonEvent.getClassTypeId(), self._on_event)
            self._callback = self._on_event
        except Exception as exc:
            App.Console.PrintWarning("[AdvancedSurface] Flèches de sens : clic indisponible (%s)\n" % exc)

    def clear(self):
        if self.root is None:
            return
        coin, view = _coin(), self._view
        if self._callback is not None:
            try:
                view.removeEventCallbackPivy(coin.SoMouseButtonEvent.getClassTypeId(), self._callback)
            except Exception:
                pass
        try:
            view.getSceneGraph().removeChild(self.root)
        except Exception:
            pass
        self.root = self._view = self._callback = None

    @staticmethod
    def _arrow(coin, index, point, direction, length):
        sep = coin.SoSeparator()
        sep.setName("%s%d" % (_NAME, index))
        light = coin.SoLightModel()
        light.model = coin.SoLightModel.BASE_COLOR                      # flat red, independent of the scene lighting
        sep.addChild(light)
        try:                                                           # drawn over the surfaces so it is never hidden
            depth = coin.SoDepthBuffer()
            depth.test = False
            sep.addChild(depth)
        except Exception:
            pass
        material = coin.SoMaterial()
        material.diffuseColor = (0.9, 0.05, 0.05)
        material.emissiveColor = (0.5, 0.0, 0.0)
        sep.addChild(material)
        transform = coin.SoTransform()
        transform.translation = (point.x, point.y, point.z)
        transform.rotation = coin.SbRotation(coin.SbVec3f(0, 1, 0), coin.SbVec3f(direction.x, direction.y, direction.z))
        sep.addChild(transform)
        shaft = coin.SoSeparator()
        move = coin.SoTranslation()
        move.translation = (0, 0.35 * length, 0)
        cylinder = coin.SoCylinder()
        cylinder.radius, cylinder.height = 0.03 * length, 0.7 * length
        for node in (move, cylinder):
            shaft.addChild(node)
        head = coin.SoSeparator()
        move2 = coin.SoTranslation()
        move2.translation = (0, 0.85 * length, 0)
        cone = coin.SoCone()
        cone.bottomRadius, cone.height = 0.09 * length, 0.3 * length
        for node in (move2, cone):
            head.addChild(node)
        sep.addChild(shaft)
        sep.addChild(head)
        return sep

    def _on_event(self, event_callback):
        coin = _coin()
        event = event_callback.getEvent()
        if not (coin.SoMouseButtonEvent.isButtonPressEvent(event, coin.SoMouseButtonEvent.BUTTON1) and self.root is not None):
            return
        try:
            action = coin.SoRayPickAction(self._view.getViewer().getSoRenderManager().getViewportRegion())
            action.setPoint(event.getPosition())
            action.setRadius(8.0)
            action.setPickAll(True)                                    # the arrow may sit behind the surface it marks
            action.apply(self._view.getSceneGraph())                   # whole scene: the ray needs the camera
            index = None
            picked = action.getPickedPointList()
            for i in range(picked.getLength()):
                index = self.picked_index(picked[i].getPath())
                if index is not None:
                    break
        except Exception as exc:
            App.Console.PrintWarning("[AdvancedSurface] Flèches de sens : détection du clic impossible (%s)\n" % exc)
            return
        if index is not None and index < len(self.fields):
            event_callback.setHandled()                                  # le clic n'ouvre pas aussi une sélection
            self._later(lambda name=self.fields[index][1]: self.panel.toggle_flip(name))

    @staticmethod
    def _later(call):
        """Runs ``call`` after the current Coin event, which must not remove its own callback."""
        try:
            try:
                from PySide import QtCore
            except ImportError:
                from PySide6 import QtCore
            QtCore.QTimer.singleShot(0, call)
        except Exception:
            call()

    @staticmethod
    def picked_index(path):
        """Numéro de la flèche touchée d'après le chemin de l'objet pointé (None si ce n'en est pas une)."""
        for i in range(path.getLength()):
            name = path.getNode(i).getName().getString()
            if name.startswith(_NAME):
                return int(name[len(_NAME):])
        return None
