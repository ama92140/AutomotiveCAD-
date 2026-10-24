# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Affichage des cartes de couleur sur les faces analysées (courbure en fausses couleurs, zébra / environnement)

Les features d'analyse produisent comme résultat une copie des faces analysées ; ce fournisseur de vue dessine par-dessus un
maillage fin (calculé à partir de la forme du résultat) avec :
  * « courbure » : une couleur par sommet (nuancier bleu -> rouge borné par les valeurs « bleu » et « rouge ») ;
  * « zebra »    : une texture de bandes (ou une image d'environnement choisie) plaquée par la carte d'environnement sphérique de
                   Coin3D (SoTextureCoordinateEnvironment), donc recalculée par la carte graphique à chaque mouvement de caméra.
Le calcul numérique est dans advanced_surface_core.colormap ; le maillage et les normales / courbures exactes sont obtenus ici par
face (tessellate, puis Surface.parameter, normalAt, curvature). Rien n'est dessiné hors interface graphique.
"""

import os

import numpy as np

import FreeCAD as App

from advanced_surface_core import colormap as CM

_ICON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Gui", "Resources", "icons", "AdvancedSurface_Workbench.svg")
PRECISIONS = {"Rapide": 150.0, "Normale": 300.0, "Fine": 700.0}            # diagonale de la boîte englobante / déflexion
EXACT_VERTEX_CAP = 15000                                                    # au-delà, normales estimées sur le maillage
_CACHE = {}


def deflection_for(faces, precision):
    """Linear deflection of the display mesh: bounding box diagonal / PRECISIONS[precision]."""
    box = App.BoundBox()
    for f in faces:
        box.add(f.BoundBox)
    diag = max(box.DiagonalLength, 1e-6)
    return diag / PRECISIONS.get(precision, PRECISIONS["Normale"])


def _mesh_normals(points, tris):
    """Area-weighted vertex normals of a triangle mesh."""
    a, b, c = points[tris[:, 0]], points[tris[:, 1]], points[tris[:, 2]]
    fn = np.cross(b - a, c - a)
    n = np.zeros_like(points)
    for k in range(3):
        np.add.at(n, tris[:, k], fn)
    length = np.linalg.norm(n, axis=1)
    length[length < 1e-300] = 1.0
    return n / length[:, None]


def _sample_face(face, deflection, with_curvature):
    verts, facets = face.tessellate(deflection)
    if not verts or not facets:
        return None
    points = np.array([[v.x, v.y, v.z] for v in verts], float)
    tris = np.array(facets, dtype=np.int64)
    normals = _mesh_normals(points, tris)
    kmax = np.full(len(points), np.nan)                   # NaN = curvature undefined (pole, failure) : grey, excluded from statistics
    kmin = np.full(len(points), np.nan)
    exact = np.zeros(len(points), bool)
    if len(points) <= EXACT_VERTEX_CAP:
        surf = face.Surface
        for i, v in enumerate(verts):
            try:
                u, w = surf.parameter(v)
            except Exception:
                continue
            try:
                n = face.normalAt(u, w)
                normals[i] = (n.x, n.y, n.z)
                exact[i] = True
            except Exception:
                pass
            if with_curvature:
                try:
                    kmax[i] = surf.curvature(u, w, "Max")
                    kmin[i] = surf.curvature(u, w, "Min")
                except Exception:
                    pass
    if not exact.all():                                   # estimated normals must point like the exact ones
        ref = np.where(exact)[0]
        if len(ref):
            est = _mesh_normals(points, tris)
            sign = np.sign(np.sum(est[ref] * normals[ref]))
            if sign < 0:
                normals[~exact] = -normals[~exact]
    return points, normals, kmax, kmin, tris


def sample_faces(faces, deflection, with_curvature):
    """dict(points (n,3), normals (n,3), kmax (n,), kmin (n,), tris (m,3), faces (face index of each vertex))."""
    key = (tuple(f.hashCode() for f in faces), round(deflection, 9), bool(with_curvature))
    if key in _CACHE:
        return _CACHE[key]
    pts, nrm, kmax, kmin, tris, owner, offset = [], [], [], [], [], [], 0
    for index, face in enumerate(faces):
        try:
            part = _sample_face(face, deflection, with_curvature)
        except Exception:
            part = None
        if part is None:
            continue
        p, n, a, b, t = part
        pts.append(p), nrm.append(n), kmax.append(a), kmin.append(b), tris.append(t + offset)
        owner.append(np.full(len(p), index))
        offset += len(p)
    if not pts:
        out = None
    else:
        out = {"points": np.vstack(pts), "normals": np.vstack(nrm), "kmax": np.concatenate(kmax), "kmin": np.concatenate(kmin),
               "tris": np.vstack(tris), "faces": np.concatenate(owner)}
    if len(_CACHE) >= 6:
        _CACHE.pop(next(iter(_CACHE)))
    _CACHE[key] = out
    return out


def curvature_field(sample, mode, auto, blue, red):
    """(values, blue, red) of a curvature map of ``sample`` (the interval is automatic when ``auto``)."""
    values = CM.curvature_scalar(sample["kmax"], sample["kmin"], mode)
    if auto:
        blue, red = CM.auto_range(values, mode)
    return values, blue, red


# ---------------------------------------------------------------------------------------------------------------------
# Coin3D scene
# ---------------------------------------------------------------------------------------------------------------------

def _coin():
    from pivy import coin
    return coin


def _mesh_nodes(coin, sample, with_normals):
    group = coin.SoSeparator()
    pick = coin.SoPickStyle()
    pick.style = coin.SoPickStyle.UNPICKABLE                    # the original shape stays selectable, not the overlay
    group.addChild(pick)
    light = coin.SoLightModel()
    light.model = coin.SoLightModel.BASE_COLOR
    group.addChild(light)
    hints = coin.SoShapeHints()
    hints.vertexOrdering = coin.SoShapeHints.UNKNOWN_ORDERING
    hints.shapeType = coin.SoShapeHints.UNKNOWN_SHAPE_TYPE
    group.addChild(hints)
    coords = coin.SoCoordinate3()
    pts = sample["points"].astype(np.float32)
    coords.point.setValues(0, len(pts), pts.tolist())
    group.addChild(coords)
    if with_normals:
        normal = coin.SoNormal()
        nrm = sample["normals"].astype(np.float32)
        normal.vector.setValues(0, len(nrm), nrm.tolist())
        group.addChild(normal)
        binding = coin.SoNormalBinding()
        binding.value = coin.SoNormalBinding.PER_VERTEX_INDEXED
        group.addChild(binding)
    return group, coords


def _face_set(coin, sample):
    tris = sample["tris"]
    index = np.empty((len(tris), 4), dtype=np.int32)
    index[:, :3] = tris
    index[:, 3] = -1
    face_set = coin.SoIndexedFaceSet()
    face_set.coordIndex.setValues(0, index.size, index.ravel().tolist())
    return face_set


def scene_with_colors(sample, rgb):
    """Overlay root with one colour per vertex (``rgb`` is (n, 3) in [0, 1])."""
    coin = _coin()
    group, _coords = _mesh_nodes(coin, sample, with_normals=False)
    material = coin.SoMaterial()
    cols = np.asarray(rgb, np.float32)
    material.diffuseColor.setValues(0, len(cols), cols.tolist())
    group.addChild(material)
    binding = coin.SoMaterialBinding()
    binding.value = coin.SoMaterialBinding.PER_VERTEX_INDEXED
    group.addChild(binding)
    group.addChild(_face_set(coin, sample))
    return group


def scene_with_environment(sample, image):
    """Overlay root with an environment-mapped texture (``image`` is (h, w) or (h, w, 3) uint8, a sphere map)."""
    coin = _coin()
    group, _coords = _mesh_nodes(coin, sample, with_normals=True)
    text = CM.inventor_texture(image)                           # SoInput does not copy the buffer: ``text`` must outlive readAll
    reader = coin.SoInput()
    reader.setBuffer(text)
    holder = coin.SoDB.readAll(reader)
    del reader
    if holder is None or holder.getNumChildren() < 1:
        raise RuntimeError("texture d'environnement illisible")
    group.addChild(holder.getChild(0))
    group.addChild(coin.SoTextureCoordinateEnvironment())
    group.addChild(_face_set(coin, sample))
    return group


def load_environment_image(path, size=512):
    """(size, size, 3) uint8 sphere-map image from a picture file (None if it cannot be read)."""
    try:
        try:
            from PySide import QtGui
        except ImportError:
            from PySide6 import QtGui
        img = QtGui.QImage(path)
        if img.isNull():
            return None
        img = img.convertToFormat(QtGui.QImage.Format_RGB888).scaled(size, size)
        buf = img.constBits()
        arr = np.frombuffer(buf, np.uint8, size * img.bytesPerLine()).reshape(size, img.bytesPerLine())[:, :size * 3]
        return np.flipud(arr.reshape(size, size, 3)).copy()                  # OpenGL row 0 = bottom
    except Exception:
        return None


# ---------------------------------------------------------------------------------------------------------------------
# View provider
# ---------------------------------------------------------------------------------------------------------------------

def _build_overlay(obj):
    """Overlay root for ``obj`` according to the kind of colour map of its proxy ('curvature' or 'zebra'), None if nothing to draw."""
    kind = getattr(getattr(obj, "Proxy", None), "colormap", None)
    if kind is None or obj.Shape.isNull() or not obj.Shape.Faces:
        return None
    faces = obj.Shape.Faces
    sample = sample_faces(faces, deflection_for(faces, str(obj.Precision)), with_curvature=(kind == "curvature"))
    if sample is None:
        return None
    if kind == "curvature":
        values, blue, red = curvature_field(sample, str(obj.Mode), bool(obj.AutoRange), float(obj.BlueValue), float(obj.RedValue))
        return scene_with_colors(sample, CM.ramp(values, blue, red))
    image = None
    if str(obj.Mode) == "Environnement" and str(obj.ImageFile):
        image = load_environment_image(str(obj.ImageFile))
    if image is None:
        image = CM.stripe_sphere_map(512, float(obj.Angle), float(obj.StripeWidth), float(obj.DarkShare) / 100.0)
    return scene_with_environment(sample, image)


def _view_object(obj):
    """ViewObject de ``obj`` ou None : l'accès lève une FreeCADError (pas un AttributeError) tant que la vue n'existe pas."""
    try:
        return obj.ViewObject
    except Exception:
        return None


class ColorMapViewProvider:
    def __init__(self, vobj):
        vobj.Proxy = self
        self.Object = getattr(vobj, "Object", None)
        self._overlay = None
        self._style(vobj)

    def _style(self, vobj):
        for prop, value in (("DisplayMode", "Wireframe"), ("LineColor", (0.15, 0.15, 0.15)), ("LineWidth", 1.0)):
            try:
                setattr(vobj, prop, value)
            except Exception:
                pass

    def attach(self, vobj):
        self.Object = vobj.Object
        self._vobj = vobj
        self._overlay = None
        self._rebuild()

    def getIcon(self):
        return _ICON

    def getDisplayModes(self, vobj):
        return ["Flat Lines", "Wireframe", "Points"]

    def getDefaultDisplayMode(self):
        return "Wireframe"

    def updateData(self, obj, prop):
        if prop == "Shape":
            self._rebuild()

    def onChanged(self, vobj, prop):
        pass

    def _rebuild(self):
        try:
            vobj = getattr(self, "_vobj", None) or _view_object(self.Object)
            if vobj is None:
                return
            root = vobj.RootNode
            if self._overlay is not None:
                root.removeChild(self._overlay)
                self._overlay = None
            overlay = _build_overlay(self.Object)
            if overlay is not None:
                root.addChild(overlay)
                self._overlay = overlay
        except Exception as exc:                          # the display must never break the recompute
            App.Console.PrintWarning("[AdvancedSurface] Carte de couleur : %s\n" % exc)

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None


def attach_color_map_view(obj):
    """Associe le fournisseur de carte de couleur à ``obj`` quand il est affiché (sans effet hors interface graphique)."""
    vobj = _view_object(obj)
    if vobj is None:
        return False
    try:
        if isinstance(getattr(vobj, "Proxy", None), ColorMapViewProvider):
            return True
        ColorMapViewProvider(vobj)
        vobj.Proxy._vobj = vobj
        vobj.Proxy._rebuild()
        return True
    except Exception as exc:
        App.Console.PrintWarning("[AdvancedSurface] Carte de couleur : %s\n" % exc)
        return False
