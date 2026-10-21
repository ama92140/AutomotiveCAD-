# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Sweep Surface (3 familles, 11 modes)

Familles et sous-types :
  EXPLICITE
    Standard          — profil + spine, repère de Frenet
    Direction         — profil + spine + direction d'extraction fixe (frenet=False)
    Surface Ref       — profil + spine + surface de référence [C++ BRepOffsetAPI::SetMode(face)]
    Deux guides       — profil + guide1 + guide2 [C++ BRepOffsetAPI::Add(guide)]

  RÉGLÉ (générateur = segment de droite, pas de profil explicite)
    Deux limites      — guide1 + [guide2] + L1 + L2 ; surface réglée
    Direction dépouille — guide1 + direction + angle + L1 + L2
    Surface Ref       — guide1 + surface ref + angle [C++]
    Surface Tangente  — guide1 + surface tangente [C++]

  CIRCULAIRE (générateur = arc de cercle)
    Rayon             — spine + rayon → tube/pipe
    Deux courbes      — guide1 + guide2 + rayon → arc variable
    Trois courbes     — guide1 + guide2 (milieu arc) + guide3 → arc défini par 3 pts

Modes C++ marqués → renvoient shape vide + PrintWarning (à implémenter via
  BRepOffsetAPI_MakePipeShell::SetMode(face|gp_Ax2) et ::Add(guide)).

Algorithmes Python implémentés :
  Explicite/Standard  → Wire.makePipeShell(profiles, frenet=True)
  Explicite/Direction → Wire.makePipeShell(profiles, frenet=False)  [approx fixed frame]
  Réglé/Deux limites  → Part.makeRuledSurface(w1,w2) OU profil ligne + makePipeShell
  Réglé/Dépouille     → profil ligne orienté dans direction + makePipeShell(frenet=False)
  Circulaire/Rayon    → profil cercle + makePipeShell(frenet=True)
  Circulaire/2 guides → échantillonnage + arcs P1-mid-P2 + Part.makeLoft
  Circulaire/3 guides → échantillonnage + Part.Arc(P1,P2,P3) + Part.makeLoft
"""

import math
import traceback
import os

import FreeCAD as App
import FreeCADGui as Gui

try:                                                     # dialogue flottant (voir FloatingDialog) ; repli : panneau Tâches
    from FloatingDialog import show as show_dialog
except Exception:                                        # pragma: no cover - Qt indisponible
    def show_dialog(panel):
        return Gui.Control.showDialog(panel)
import Part

import numpy as np

from advanced_surface_core.canonical import detect_canonical
from advanced_surface_core.diagnostic import AsInputError, AsInternalError
from advanced_surface_core.frames import apply_twist, rotation_minimizing_frames
from advanced_surface_core.results import ensure_result_properties
from advanced_surface_core.tolerance import default_tolerance
from advanced_surface_services.common import execute_with_build

ICON_PATH = os.path.join(
    App.getResourceDir(),
    "Mod", "AdvancedSurface", "Gui", "Resources", "icons",
    "AdvancedSurface_Workbench.svg",
)

# ---------------------------------------------------------------------------
# Catalogue des modes
# ---------------------------------------------------------------------------

SWEEP_MODES = [
    "Explicite — Standard",
    "Explicite — Direction d'extraction",
    "Explicite — Surface de référence",
    "Explicite — Deux courbes guides",
    "Explicite — Transport parallèle",
    "Réglé — Deux limites",
    "Réglé — Direction de dépouille",
    "Réglé — Surface de référence",
    "Réglé — Surface de tangence",
    "Circulaire — Rayon",
    "Circulaire — Deux courbes guides",
    "Circulaire — Trois courbes guides",
]

# Tous les modes sont maintenant implémentés en Python pur
_MODES_NEED_CPP = frozenset()

_TRANSITION_MAP = {"Transformed": 0, "RightCorner": 1, "RoundedCorner": 2}

# ---------------------------------------------------------------------------
# Helpers géométriques
# ---------------------------------------------------------------------------

def _wire_from_linksub(linksub):
    """Retourne un Part.Wire depuis un PropertyLinkSub ou PropertyLinkSubList."""
    if linksub is None:
        raise ValueError("Référence vide.")
    if isinstance(linksub, (tuple, list)) and len(linksub) >= 1 and hasattr(linksub[0], "Shape"):
        obj, subs = linksub[0], linksub[1]
        names = [subs] if isinstance(subs, str) else list(subs or [])
        # Filtre les subnames vides : une sélection « objet entier » est
        # stockée (obj, ['']) par PropertyLinkSub sous FreeCAD 1.1 —
        # sans filtre, getElement('') fait échouer Sweep/Blend.
        names = [n for n in names if n]
        shape = obj.Shape
        if not names:
            return _first_wire(shape)
        sub_shapes = [shape.getElement(n) for n in names]
        combined = sub_shapes[0] if len(sub_shapes) == 1 else Part.Compound(sub_shapes)
        return _first_wire(combined)
    if hasattr(linksub, "Shape"):
        return _first_wire(linksub.Shape)
    raise ValueError(f"Référence non supportée : {type(linksub)}")


def _first_wire(shape):
    """Extrait un Wire depuis un shape quelconque."""
    if shape is None or shape.isNull():
        raise ValueError("Shape vide.")
    if shape.ShapeType == "Wire":
        return shape
    if shape.ShapeType == "Edge":
        return Part.Wire([shape])
    if getattr(shape, "Wires", None):
        return shape.Wires[0]
    if getattr(shape, "Edges", None):
        try:
            return Part.Wire(shape.Edges)
        except Exception:
            raise ValueError(f"Edges non connexes ({len(shape.Edges)} edges).")
    raise ValueError(f"Impossible d'extraire un Wire depuis {shape.ShapeType}.")


def _sample_wire(wire, n):
    """Retourne n App.Vector répartis le long du wire (par longueur d'arc)."""
    pts = wire.discretize(Number=n)
    # discretize peut retourner des tuples (x,y,z) ou des App.Vector selon la version
    result = []
    for p in pts:
        if hasattr(p, "x"):
            result.append(App.Vector(p.x, p.y, p.z))
        else:
            result.append(App.Vector(p[0], p[1], p[2]))
    return result


def _spine_start_tangent(wire):
    """Retourne (start_point, tangent_vector) au début du wire."""
    edge = wire.Edges[0]
    t0 = edge.FirstParameter
    pv = edge.valueAt(t0)
    tgv = edge.tangentAt(t0)
    # Accès par composantes pour éviter les problèmes d'unpacking de FreeCAD.Vector
    start_pt = App.Vector(pv.x, pv.y, pv.z)
    tangent  = App.Vector(tgv.x, tgv.y, tgv.z).normalize()
    return start_pt, tangent


def _perp_to(v, fallback=None):
    """Retourne un vecteur unitaire perpendiculaire à v."""
    refs = [App.Vector(0, 0, 1), App.Vector(1, 0, 0), App.Vector(0, 1, 0)]
    if fallback is not None:
        refs.insert(0, fallback)
    for ref in refs:
        perp = v.cross(ref)
        if perp.Length > 1e-6:
            return perp.normalize()
    return App.Vector(0, 1, 0)  # fallback ultime


def _sample_wire_with_tangents(wire, n):
    """Retourne (pts[n], tangents[n]) échantillonnés uniformément le long du wire, extrémités comprises.

    Tangentes par différences centrées ; aux extrémités d'une courbe ouverte, différences décentrées ;
    pour une courbe fermée, le premier et le dernier point coïncident et leur tangente est la différence
    centrée à travers la jointure (la surface générée se referme donc sur elle-même).
    """
    n = max(int(n), 3)
    raw = wire.discretize(Number=n)
    pts = [App.Vector(p.x, p.y, p.z) if hasattr(p, "x") else App.Vector(p[0], p[1], p[2])
           for p in raw]
    closed = wire.isClosed()
    tangents = []
    for i in range(n):
        if closed and i in (0, n - 1):
            dp = pts[1] - pts[n - 2]
        else:
            dp = pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]
        tangents.append(dp.normalize() if dp.Length > 1e-9 else App.Vector(0, 0, 1))
    return pts, tangents


def _shape_from_linksub(linksub):
    """Retourne un Part.Shape (Face/Shell/Solid) depuis un PropertyLinkSub."""
    if linksub is None:
        raise ValueError("Référence vide.")
    if isinstance(linksub, (tuple, list)) and len(linksub) >= 1 and hasattr(linksub[0], "Shape"):
        obj, subs = linksub[0], linksub[1]
        names = [subs] if isinstance(subs, str) else list(subs or [])
        names = [n for n in names if n]  # ignorer les subnames vides
        shape = obj.Shape
        if not names:
            return shape
        sub_shapes = [shape.getElement(n) for n in names]
        return sub_shapes[0] if len(sub_shapes) == 1 else Part.Compound(sub_shapes)
    if hasattr(linksub, "Shape"):
        return linksub.Shape
    raise ValueError(f"Référence non supportée : {type(linksub)}")


def _exact_normal_at_closest(faces, pv):
    """Normale exacte au point le plus proche (projection OCC) ; None si l'API échoue."""
    best = None
    for face in faces:
        try:
            dist, pairs, _info = face.distToShape(Part.Vertex(pv))
            if best is None or dist < best[0]:
                best = (dist, face, pairs[0][0])
        except Exception:
            continue
    if best is None:
        return None
    _dist, face, closest = best
    try:
        u, v = face.Surface.parameter(closest)
        n = face.normalAt(u, v)
        return n.normalize() if n.Length > 1e-9 else None
    except Exception:
        return None


def _surface_normal_at_closest(ref_shape, point):
    """Retourne la normale unitaire de ref_shape au point le plus proche de `point`.

    Utilise uniquement face.ParameterRange / face.valueAt / face.normalAt
    (pas de distToShape ni Surface.parameter pour éviter les incompatibilités d'API).
    """
    pv = App.Vector(point)

    faces = ref_shape.Faces if ref_shape.ShapeType != "Face" else [ref_shape]
    if not faces:
        return None

    exact = _exact_normal_at_closest(faces, pv)
    if exact is not None:
        return exact

    best_dist = None
    best_face = None
    best_u = best_v = 0.0
    STEPS = 12

    for face in faces:
        try:
            ur = face.ParameterRange  # (umin, umax, vmin, vmax)
            du = (ur[1] - ur[0]) / STEPS
            dv = (ur[3] - ur[2]) / STEPS
            for iu in range(STEPS + 1):
                for iv in range(STEPS + 1):
                    u_t = ur[0] + iu * du
                    v_t = ur[2] + iv * dv
                    try:
                        p_t = face.valueAt(u_t, v_t)
                        # valueAt peut retourner un Vector ou un tuple selon la version
                        if hasattr(p_t, "x"):
                            px, py, pz = p_t.x, p_t.y, p_t.z
                        else:
                            px, py, pz = float(p_t[0]), float(p_t[1]), float(p_t[2])
                        d = ((px - pv.x) ** 2 + (py - pv.y) ** 2 + (pz - pv.z) ** 2) ** 0.5
                        if best_dist is None or d < best_dist:
                            best_dist = d
                            best_face = face
                            best_u, best_v = u_t, v_t
                    except Exception:
                        pass
        except Exception:
            pass

    if best_face is None:
        return None

    try:
        n = best_face.normalAt(best_u, best_v)
        if n.Length > 1e-9:
            return n.normalize()
    except Exception:
        pass

    return None


def _build_frame_matrix(origin, tangent, up):
    """Matrice 4×4 : col0=B=T×N, col1=N(up), col2=T(tangent), col3=origin."""
    T = App.Vector(tangent).normalize()
    U = App.Vector(up)
    dot = T.dot(U)
    U = U - T * dot
    if U.Length < 1e-9:
        U = _perp_to(T)
    else:
        U = U.normalize()
    B = T.cross(U)
    m = App.Matrix()
    m.A11 = B.x; m.A12 = U.x; m.A13 = T.x; m.A14 = origin.x
    m.A21 = B.y; m.A22 = U.y; m.A23 = T.y; m.A24 = origin.y
    m.A31 = B.z; m.A32 = U.z; m.A33 = T.z; m.A34 = origin.z
    m.A41 = 0;   m.A42 = 0;   m.A43 = 0;   m.A44 = 1
    return m


# ---------------------------------------------------------------------------
# Constructeurs de profil
# ---------------------------------------------------------------------------

def _make_line_profile(start_pt, tangent, L1, L2, direction=None):
    """Profil = segment de droite centré sur start_pt.

    Si direction est None, la perpendiculaire à tangent est calculée.
    L1 = extension côté "+" ; L2 = extension côté "-".
    """
    if direction is not None:
        d = App.Vector(*direction) if not isinstance(direction, App.Vector) else direction
        if d.Length < 1e-9:
            d = _perp_to(tangent)
        else:
            d = d.normalize()
    else:
        d = _perp_to(tangent)

    P1 = start_pt - d * L2
    P2 = start_pt + d * L1
    seg = Part.LineSegment(App.Vector(P1), App.Vector(P2))
    return Part.Wire([seg.toShape()])


def _make_circle_profile(start_pt, tangent, radius):
    """Profil = cercle complet perpendiculaire à tangent au start_pt.

    Part.makeCircle(radius, center, normal) retourne directement un Part.Edge
    valide pour makePipeShell, contrairement à Part.Circle(...).toShape()
    qui peut produire une géométrie non fermée ou non reconnue comme Edge.
    """
    normal = tangent.normalize()
    edge = Part.makeCircle(radius, App.Vector(start_pt), App.Vector(normal))
    return Part.Wire([edge])


# ---------------------------------------------------------------------------
# Arc utilities (pour sweeps circulaires)
# ---------------------------------------------------------------------------

def _arc_from_three_pts(P1, P2, P3):
    """Part.Edge arc de P1 à P3 passant par P2.
    Retourne None si les 3 points sont colinéaires.
    """
    try:
        arc = Part.Arc(App.Vector(P1), App.Vector(P2), App.Vector(P3))
        return arc.toShape()
    except Exception:
        return None


def _arc_two_pts_radius(P1, P3, radius, prev_center=None, up_hint=None):
    """Arc de P1 à P3 avec rayon donné.

    Calcule le centre (2 solutions) et choisit le plus cohérent avec
    prev_center (pour continuité entre tranches successives).

    Retourne (Part.Edge, center_App.Vector) ou (None, None).
    """
    P1v = App.Vector(P1)
    P3v = App.Vector(P3)
    mid = (P1v + P3v) * 0.5
    chord = P3v - P1v
    chord_len = chord.Length

    if chord_len < 1e-9:
        return None, None

    # Assure que le rayon est suffisant
    half_chord = chord_len * 0.5
    if radius < half_chord - 1e-6:
        radius = half_chord + 1e-4  # clampage

    chord_dir = chord.normalize()
    perp = _perp_to(chord_dir, up_hint)

    h = math.sqrt(max(0.0, radius * radius - half_chord * half_chord))

    C1 = mid + perp * h
    C2 = mid - perp * h

    if prev_center is not None:
        center = C1 if (C1 - prev_center).Length <= (C2 - prev_center).Length else C2
    else:
        center = C1

    # Point intermédiaire sur l'arc (entre P1 et P3 côté centre)
    mid_dir = (mid - center)
    if mid_dir.Length < 1e-9:
        mid_dir = perp
    arc_mid = center + mid_dir.normalize() * radius

    edge = _arc_from_three_pts(P1v, arc_mid, P3v)
    return edge, center


# ---------------------------------------------------------------------------
# Exécuteurs par mode
# ---------------------------------------------------------------------------

def _execute_ruled_tangent_surface(obj):
    """Réglé — Surface de tangence : surface réglée tangente à RefSurface le long de Guide1.

    D = T × N  (direction dans le plan tangent de RefSurface, perp à T).
    Profil = segment [P, P + D * L].
    """
    guide1_ref   = getattr(obj, "Guide1", None)
    ref_surf_ref = getattr(obj, "RefSurface", None)
    L            = float(getattr(obj, "Length1", 20.0))
    n_samples    = int(getattr(obj, "NSamples", 30))
    solid        = bool(getattr(obj, "Solid", False))

    if not guide1_ref or (isinstance(guide1_ref, (tuple, list)) and not guide1_ref[0]):
        App.Console.PrintWarning("[AdvancedSurface] Réglé Tangente : Guide1 non défini.\n")
        obj.Shape = Part.Shape(); return
    if not ref_surf_ref or (isinstance(ref_surf_ref, (tuple, list)) and not ref_surf_ref[0]):
        App.Console.PrintWarning("[AdvancedSurface] Réglé Tangente : RefSurface non défini.\n")
        obj.Shape = Part.Shape(); return

    try:
        w1        = _wire_from_linksub(guide1_ref)
        ref_shape = _shape_from_linksub(ref_surf_ref)
    except Exception as exc:
        App.Console.PrintError(f"[AdvancedSurface] Réglé Tangente résolution : {exc}\n")
        obj.Shape = Part.Shape(); return

    try:
        pts, tangents = _sample_wire_with_tangents(w1, n_samples)
        profiles = []
        prev_D = None
        for P, T in zip(pts, tangents):
            N = _surface_normal_at_closest(ref_shape, P)
            if N is None:
                D = _perp_to(T)
            else:
                D = T.cross(N)
                D = D.normalize() if D.Length > 1e-9 else _perp_to(T)
            # Assurer la cohérence de direction entre tranches consécutives
            if prev_D is not None and D.dot(prev_D) < 0:
                D = App.Vector(-D.x, -D.y, -D.z)
            prev_D = D
            seg = Part.LineSegment(App.Vector(P), App.Vector(P + D * L))
            profiles.append(Part.Wire([seg.toShape()]))

        if len(profiles) < 2:
            raise RuntimeError("Moins de 2 profils valides.")
        # ruled=True : transitions linéaires entre sections (adapté aux surfaces réglées)
        result = Part.makeLoft(profiles, solid, True, False)
        if result is None or result.isNull():
            raise RuntimeError("makeLoft → shape nulle.")
        obj.Shape = result
        App.Console.PrintMessage(
            f"[AdvancedSurface] Réglé Surface Tangente OK ({len(profiles)} tranches).\n"
        )
    except Exception:
        App.Console.PrintError(
            f"[AdvancedSurface] Réglé Surface Tangente échec :\n{traceback.format_exc()}\n"
        )
        obj.Shape = Part.Shape()


def _execute_ruled_ref_surface(obj):
    """Réglé — Surface de référence : réglé faisant DraftAngle avec RefSurface le long de Guide1.

    D = rotate(T × N, axe=T, angle=DraftAngle).
    Angle 0° = tangent à la surface (identique à Surface de tangence).
    """
    guide1_ref   = getattr(obj, "Guide1", None)
    ref_surf_ref = getattr(obj, "RefSurface", None)
    angle_deg    = float(getattr(obj, "DraftAngle", 0.0))
    L            = float(getattr(obj, "Length1", 20.0))
    n_samples    = int(getattr(obj, "NSamples", 30))
    solid        = bool(getattr(obj, "Solid", False))

    if not guide1_ref or (isinstance(guide1_ref, (tuple, list)) and not guide1_ref[0]):
        App.Console.PrintWarning("[AdvancedSurface] Réglé Ref : Guide1 non défini.\n")
        obj.Shape = Part.Shape(); return
    if not ref_surf_ref or (isinstance(ref_surf_ref, (tuple, list)) and not ref_surf_ref[0]):
        App.Console.PrintWarning("[AdvancedSurface] Réglé Ref : RefSurface non défini.\n")
        obj.Shape = Part.Shape(); return

    try:
        w1        = _wire_from_linksub(guide1_ref)
        ref_shape = _shape_from_linksub(ref_surf_ref)
    except Exception as exc:
        App.Console.PrintError(f"[AdvancedSurface] Réglé Ref résolution : {exc}\n")
        obj.Shape = Part.Shape(); return

    try:
        pts, tangents = _sample_wire_with_tangents(w1, n_samples)
        profiles = []
        prev_D = None
        for P, T in zip(pts, tangents):
            N = _surface_normal_at_closest(ref_shape, P)
            if N is None:
                D = _perp_to(T)
            else:
                D = T.cross(N)
                D = D.normalize() if D.Length > 1e-9 else _perp_to(T)
            if abs(angle_deg) > 1e-6:
                rot = App.Rotation(App.Vector(T), angle_deg)
                D = rot.multVec(D).normalize()
            # Assurer la cohérence de direction entre tranches consécutives
            if prev_D is not None and D.dot(prev_D) < 0:
                D = App.Vector(-D.x, -D.y, -D.z)
            prev_D = D
            seg = Part.LineSegment(App.Vector(P), App.Vector(P + D * L))
            profiles.append(Part.Wire([seg.toShape()]))

        if len(profiles) < 2:
            raise RuntimeError("Moins de 2 profils valides.")
        # ruled=True : transitions linéaires entre sections (adapté aux surfaces réglées)
        result = Part.makeLoft(profiles, solid, True, False)
        if result is None or result.isNull():
            raise RuntimeError("makeLoft → shape nulle.")
        obj.Shape = result
        App.Console.PrintMessage(
            f"[AdvancedSurface] Réglé Surface Référence OK ({len(profiles)} tranches).\n"
        )
    except Exception:
        App.Console.PrintError(
            f"[AdvancedSurface] Réglé Surface Référence échec :\n{traceback.format_exc()}\n"
        )
        obj.Shape = Part.Shape()


def _execute_explicit_ref_surface(obj):
    """Explicite — Surface de référence : profil sweepé avec le frame aligné sur RefSurface.

    À chaque point de la spine, le frame (T, N_surface, B=T×N) est reconstruit
    depuis la normale à RefSurface, puis le profil est transformé de son frame
    initial vers le frame courant.
    """
    spine_ref    = getattr(obj, "Guide1", None)
    profile_ref  = getattr(obj, "Profile", None)
    ref_surf_ref = getattr(obj, "RefSurface", None)
    solid        = bool(getattr(obj, "Solid", False))
    n_samples    = int(getattr(obj, "NSamples", 30))

    for name, ref in [("Guide1", spine_ref), ("Profile", profile_ref), ("RefSurface", ref_surf_ref)]:
        if not ref or (isinstance(ref, (tuple, list)) and not ref[0]):
            App.Console.PrintWarning(
                f"[AdvancedSurface] Explicite Surface Ref : {name} non défini.\n"
            )
            obj.Shape = Part.Shape(); return

    try:
        spine     = _wire_from_linksub(spine_ref)
        profile   = _wire_from_linksub(profile_ref)
        ref_shape = _shape_from_linksub(ref_surf_ref)
    except Exception as exc:
        App.Console.PrintError(f"[AdvancedSurface] Explicite Surface Ref résolution : {exc}\n")
        obj.Shape = Part.Shape(); return

    try:
        pts, tangents = _sample_wire_with_tangents(spine, n_samples)

        N0 = _surface_normal_at_closest(ref_shape, pts[0]) or _perp_to(tangents[0])
        m0 = _build_frame_matrix(pts[0], tangents[0], N0)

        profiles = []
        for P, T in zip(pts, tangents):
            Ni = _surface_normal_at_closest(ref_shape, P) or _perp_to(T)
            mi = _build_frame_matrix(P, T, Ni)
            transform = mi * m0.inverse()
            try:
                profiles.append(profile.transformGeometry(transform))
            except Exception:
                continue

        if len(profiles) < 2:
            raise RuntimeError("Moins de 2 profils valides.")
        result = Part.makeLoft(profiles, solid, False, False)
        if result is None or result.isNull():
            raise RuntimeError("makeLoft → shape nulle.")
        obj.Shape = result
        App.Console.PrintMessage(
            f"[AdvancedSurface] Explicite Surface Référence OK ({len(profiles)} tranches).\n"
        )
    except Exception:
        App.Console.PrintError(
            f"[AdvancedSurface] Explicite Surface Référence échec :\n{traceback.format_exc()}\n"
        )
        obj.Shape = Part.Shape()


def _execute_explicit_two_guides(obj):
    """Explicite — Deux courbes guides : profil sweepé avec le frame orienté vers Guide2.

    À chaque tranche i, l'"up" du frame = normalize(guide2[i] − guide1[i]),
    ce qui contraint l'orientation du profil pour que son axe Y pointe vers Guide2.
    """
    spine_ref   = getattr(obj, "Guide1", None)
    profile_ref = getattr(obj, "Profile", None)
    guide2_ref  = getattr(obj, "Guide2", None)
    solid       = bool(getattr(obj, "Solid", False))
    n_samples   = int(getattr(obj, "NSamples", 30))

    for name, ref in [("Guide1", spine_ref), ("Profile", profile_ref), ("Guide2", guide2_ref)]:
        if not ref or (isinstance(ref, (tuple, list)) and not ref[0]):
            App.Console.PrintWarning(
                f"[AdvancedSurface] Explicite 2 guides : {name} non défini.\n"
            )
            obj.Shape = Part.Shape(); return

    try:
        spine   = _wire_from_linksub(spine_ref)
        profile = _wire_from_linksub(profile_ref)
        guide2  = _wire_from_linksub(guide2_ref)
    except Exception as exc:
        App.Console.PrintError(f"[AdvancedSurface] Explicite 2 guides résolution : {exc}\n")
        obj.Shape = Part.Shape(); return

    try:
        pts1, tangents1 = _sample_wire_with_tangents(spine, n_samples)
        pts2            = _sample_wire(guide2, n_samples)

        up0 = pts2[0] - pts1[0]
        if up0.Length < 1e-9:
            up0 = _perp_to(tangents1[0])
        m0 = _build_frame_matrix(pts1[0], tangents1[0], up0)

        profiles = []
        for P1, T1, P2 in zip(pts1, tangents1, pts2):
            up_i = P2 - P1
            if up_i.Length < 1e-9:
                up_i = _perp_to(T1)
            mi = _build_frame_matrix(P1, T1, up_i)
            transform = mi * m0.inverse()
            try:
                profiles.append(profile.transformGeometry(transform))
            except Exception:
                continue

        if len(profiles) < 2:
            raise RuntimeError("Moins de 2 profils valides.")
        result = Part.makeLoft(profiles, solid, False, False)
        if result is None or result.isNull():
            raise RuntimeError("makeLoft → shape nulle.")
        obj.Shape = result
        App.Console.PrintMessage(
            f"[AdvancedSurface] Explicite 2 guides OK ({len(profiles)} tranches).\n"
        )
    except Exception:
        App.Console.PrintError(
            f"[AdvancedSurface] Explicite 2 guides échec :\n{traceback.format_exc()}\n"
        )
        obj.Shape = Part.Shape()


def _execute_ruled_median(obj):
    """Réglé — Limite et médiane : surface réglée entre la limite (Guide1) et son symétrique par rapport à la médiane (Guide2).
    Avec « seconde courbe comme courbe milieu » décochée, Guide2 est la seconde limite (surface réglée classique)."""
    try:
        n = max(int(getattr(obj, "NSamples", 30)), 4)
        g1, g2 = _wire_from_linksub(obj.Guide1), _wire_from_linksub(obj.Guide2)
        p1, p2 = _sample_wire(g1, n), _sample_wire(g2, n)
        if bool(getattr(obj, "MedianCurve", True)):
            far = [a * 2.0 - b for a, b in zip(p2, p1)]
        else:
            far = p2
        curves = []
        for pts in (p1, far):
            bs = Part.BSplineCurve()
            bs.interpolate([App.Vector(p) for p in pts])
            curves.append(bs.toShape())
        obj.Shape = Part.makeRuledSurface(curves[0], curves[1])
        App.Console.PrintMessage("[AdvancedSurface] Réglé limite et médiane OK.\n")
    except Exception:
        App.Console.PrintError("[AdvancedSurface] Réglé limite et médiane échec :\n" + traceback.format_exc() + "\n")
        obj.Shape = Part.Shape()


def _face_of(ref):
    target = ref[0]
    subs = [x for x in (ref[1] if isinstance(ref[1], (list, tuple)) else [ref[1]]) if x]
    shape = target.Shape.getElement(subs[0]) if subs else target.Shape
    return shape.Faces[0]


def _tangent_direction(face, point, guide_tangent, angle_deg):
    """Direction tangent to ``face`` at the guide point, perpendicular to the guide, turned by ``angle_deg`` about the guide."""
    import math
    u, v = face.Surface.parameter(point)
    n = face.normalAt(u, v)
    t = App.Vector(guide_tangent)
    t.normalize()
    d = n.cross(t)
    d.normalize()
    a = math.radians(angle_deg)
    return d * math.cos(a) + t.cross(d) * math.sin(a) + t * (t.dot(d)) * (1.0 - math.cos(a))


def _execute_conic_two_guides(obj):
    """Conique — Deux courbes guides : à chaque abscisse relative, un arc de conique entre les deux guides, tangent aux surfaces
    de tangence (tournées de l'angle choisi) et de paramètre ``ConicParam``."""
    import numpy as np
    from advanced_surface_core.wireframe import curves as K
    from WireframeCurves import _to_bspline
    n_samples = max(int(getattr(obj, "NSamples", 30)), 4)
    try:
        g1, g2 = _wire_from_linksub(obj.Guide1), _wire_from_linksub(obj.Guide2)
        f1, f2 = _face_of(obj.RefSurface), _face_of(obj.RefSurface2)
        pts1, tan1 = _sample_wire_with_tangents(g1, n_samples)
        pts2, tan2 = _sample_wire_with_tangents(g2, n_samples)
        sections = []
        for p1, t1, p2, t2 in zip(pts1, tan1, pts2, tan2):
            d1 = _tangent_direction(f1, p1, t1, float(obj.DraftAngle))
            d2 = _tangent_direction(f2, p2, t2, float(obj.Angle2))
            chord = p2 - p1
            if d1.dot(chord) < 0:
                d1 = d1 * -1.0
            if d2.dot(chord) < 0:
                d2 = d2 * -1.0
            arc, _kind = K.conic_from_tangents(np.array(p1), np.array(d1), np.array(p2), np.array(d2), float(obj.ConicParam))
            sections.append(_to_bspline(arc).toShape())
        obj.Shape = Part.makeLoft(sections, bool(getattr(obj, "Solid", False)), False, False)
        App.Console.PrintMessage("[AdvancedSurface] Conique 2 guides OK (%d tranches).\n" % len(sections))
    except Exception:
        App.Console.PrintError("[AdvancedSurface] Conique 2 guides échec :\n" + traceback.format_exc() + "\n")
        obj.Shape = Part.Shape()


def _execute_explicit(obj, frenet):
    """Modes Explicite/Standard et Explicite/Direction."""
    spine_ref = getattr(obj, "Guide1", None)
    profile_ref = getattr(obj, "Profile", None)
    solid = bool(getattr(obj, "Solid", False))
    transition = _TRANSITION_MAP.get(getattr(obj, "Transition", "Transformed"), 0)

    if not spine_ref or (isinstance(spine_ref, (tuple, list)) and not spine_ref[0]):
        App.Console.PrintWarning("[AdvancedSurface] Sweep : Guide1 (spine) non défini.\n")
        obj.Shape = Part.Shape()
        return
    if not profile_ref or (isinstance(profile_ref, (tuple, list)) and not profile_ref[0]):
        App.Console.PrintWarning("[AdvancedSurface] Sweep : Profile non défini.\n")
        obj.Shape = Part.Shape()
        return

    try:
        spine_wire   = _wire_from_linksub(spine_ref)
        profile_wire = _wire_from_linksub(profile_ref)
    except Exception as exc:
        App.Console.PrintError(f"[AdvancedSurface] Sweep : résolution référence : {exc}\n")
        obj.Shape = Part.Shape()
        return

    try:
        result = spine_wire.makePipeShell([profile_wire], solid, frenet, transition)
        if result is None or result.isNull():
            raise RuntimeError("makePipeShell → shape nulle.")
        obj.Shape = result
        App.Console.PrintMessage(
            f"[AdvancedSurface] Sweep Explicite ({'Frenet' if frenet else 'FixedDir'}) OK.\n"
        )
    except Exception:
        App.Console.PrintError(
            f"[AdvancedSurface] Sweep Explicite échec :\n{traceback.format_exc()}\n"
        )
        obj.Shape = Part.Shape()


def _execute_explicit_parallel(obj):
    """Explicite — Transport parallèle : repère à rotation minimale le long de la spine (sans torsion).

    Le repère de Frenet tourne autour de la tangente aux points d'inflexion ; le transport parallèle ne tourne
    que ce que la courbe impose. ``TwistAngle`` (degrés) répartit linéairement une torsion totale voulue.
    """
    n_samples = int(getattr(obj, "NSamples", 30))
    solid = bool(getattr(obj, "Solid", False))
    twist = float(getattr(obj, "TwistAngle", 0.0))
    try:
        spine = _wire_from_linksub(obj.Guide1)
        profile = _wire_from_linksub(obj.Profile)
        pts, tangents = _sample_wire_with_tangents(spine, n_samples)
        arr = lambda v: np.array([v.x, v.y, v.z], float)                        # noqa: E731
        frames = rotation_minimizing_frames([arr(p) for p in pts], [arr(t) for t in tangents])
        if abs(twist) > 0.0:
            frames = apply_twist(frames, [arr(p) for p in pts], twist)
        vec = lambda a: App.Vector(float(a[0]), float(a[1]), float(a[2]))      # noqa: E731
        m0 = _build_frame_matrix(pts[0], vec(frames[0][0]), vec(frames[0][1]))
        profiles = []
        for P, (T, N) in zip(pts, frames):
            mi = _build_frame_matrix(P, vec(T), vec(N))
            profiles.append(profile.transformGeometry(mi * m0.inverse()))
        if len(profiles) < 2:
            raise RuntimeError("Moins de 2 profils valides.")
        result = Part.makeLoft(profiles, solid, False, False)
        if result is None or result.isNull():
            raise RuntimeError("makeLoft → shape nulle.")
        obj.Shape = result
    except Exception:
        App.Console.PrintError(
            "[AdvancedSurface] Explicite transport parallèle échec : " + traceback.format_exc() + "\n"
        )
        obj.Shape = Part.Shape()


def _execute_ruled_two_limits(obj):
    """Réglé — Deux limites.

    Avec Guide2 : surface réglée entre Guide1 et Guide2 (L1, L2 ignorés).
    Sans Guide2  : profil ligne [-L2, +L1] le long de Guide1 (frenet=True).
    """
    guide1_ref = getattr(obj, "Guide1", None)
    guide2_ref = getattr(obj, "Guide2", None)
    L1 = float(getattr(obj, "Length1", 20.0))
    L2 = float(getattr(obj, "Length2", 0.0))
    solid = bool(getattr(obj, "Solid", False))

    if not guide1_ref or (isinstance(guide1_ref, (tuple, list)) and not guide1_ref[0]):
        App.Console.PrintWarning("[AdvancedSurface] Sweep Réglé : Guide1 non défini.\n")
        obj.Shape = Part.Shape()
        return

    try:
        w1 = _wire_from_linksub(guide1_ref)
    except Exception as exc:
        App.Console.PrintError(f"[AdvancedSurface] Sweep Réglé Guide1 : {exc}\n")
        obj.Shape = Part.Shape()
        return

    # --- Avec Guide2 → surface réglée directe ---
    if guide2_ref and not (isinstance(guide2_ref, (tuple, list)) and not guide2_ref[0]):
        try:
            w2 = _wire_from_linksub(guide2_ref)
            result = Part.makeRuledSurface(w1, w2)
            if result is None or result.isNull():
                raise RuntimeError("makeRuledSurface → shape nulle.")
            obj.Shape = result
            App.Console.PrintMessage("[AdvancedSurface] Sweep Réglé (2 guides) OK.\n")
            return
        except Exception:
            App.Console.PrintError(
                f"[AdvancedSurface] Sweep Réglé 2 guides échec :\n{traceback.format_exc()}\n"
            )
            obj.Shape = Part.Shape()
            return

    # --- Sans Guide2 → profil ligne + makePipeShell ---
    try:
        start_pt, tangent = _spine_start_tangent(w1)
        profile_wire = _make_line_profile(start_pt, tangent, L1, L2)
        result = w1.makePipeShell([profile_wire], solid, True, 0)
        if result is None or result.isNull():
            raise RuntimeError("makePipeShell ligne → shape nulle.")
        obj.Shape = result
        App.Console.PrintMessage("[AdvancedSurface] Sweep Réglé Deux Limites OK.\n")
    except Exception:
        App.Console.PrintError(
            f"[AdvancedSurface] Sweep Réglé Deux Limites échec :\n{traceback.format_exc()}\n"
        )
        obj.Shape = Part.Shape()


def _execute_ruled_draft_dir(obj):
    """Réglé — Direction de dépouille.

    Profil = segment [-L2, +L1] orienté selon DraftDirection,
    sweepé le long de Guide1 en repère fixe (frenet=False).
    DraftAngle appliqué comme rotation du vecteur autour de la tangente
    de Guide1 au point de départ.
    """
    guide1_ref = getattr(obj, "Guide1", None)
    direction  = getattr(obj, "DraftDirection", App.Vector(0, 0, 1))
    angle_deg  = float(getattr(obj, "DraftAngle", 0.0))
    L1 = float(getattr(obj, "Length1", 20.0))
    L2 = float(getattr(obj, "Length2", 0.0))
    solid = bool(getattr(obj, "Solid", False))
    transition = _TRANSITION_MAP.get(getattr(obj, "Transition", "Transformed"), 0)

    if not guide1_ref or (isinstance(guide1_ref, (tuple, list)) and not guide1_ref[0]):
        App.Console.PrintWarning("[AdvancedSurface] Sweep Dépouille : Guide1 non défini.\n")
        obj.Shape = Part.Shape()
        return

    try:
        w1 = _wire_from_linksub(guide1_ref)
        start_pt, tangent = _spine_start_tangent(w1)

        # Applique l'angle de dépouille : rotation de 'direction' autour de la tangente
        d = App.Vector(direction)
        if d.Length < 1e-9:
            d = App.Vector(0, 0, 1)
        d = d.normalize()

        if abs(angle_deg) > 1e-6:
            rot = App.Rotation(App.Vector(tangent), angle_deg)
            d = rot.multVec(d)

        profile_wire = _make_line_profile(start_pt, tangent, L1, L2, direction=d)
        # frenet=False = repère fixe → le profil garde son orientation globale
        result = w1.makePipeShell([profile_wire], solid, False, transition)
        if result is None or result.isNull():
            raise RuntimeError("makePipeShell dépouille → shape nulle.")
        obj.Shape = result
        App.Console.PrintMessage("[AdvancedSurface] Sweep Réglé Dépouille OK.\n")
    except Exception:
        App.Console.PrintError(
            f"[AdvancedSurface] Sweep Réglé Dépouille échec :\n{traceback.format_exc()}\n"
        )
        obj.Shape = Part.Shape()


def _execute_circular_radius(obj):
    """Circulaire — Rayon : tube/pipe de rayon constant le long de Guide1."""
    guide1_ref = getattr(obj, "Guide1", None)
    radius = float(getattr(obj, "Radius", 10.0))
    solid = bool(getattr(obj, "Solid", False))
    transition = _TRANSITION_MAP.get(getattr(obj, "Transition", "Transformed"), 0)

    if not guide1_ref or (isinstance(guide1_ref, (tuple, list)) and not guide1_ref[0]):
        App.Console.PrintWarning("[AdvancedSurface] Sweep Circulaire Rayon : Guide1 non défini.\n")
        obj.Shape = Part.Shape()
        return

    try:
        spine = _wire_from_linksub(guide1_ref)
        start_pt, tangent = _spine_start_tangent(spine)
        profile_wire = _make_circle_profile(start_pt, tangent, radius)
        # frenet=True : le cercle reste perpendiculaire à la tangente → tube
        result = spine.makePipeShell([profile_wire], solid, True, transition)
        if result is None or result.isNull():
            raise RuntimeError("makePipeShell cercle → shape nulle.")
        obj.Shape = result
        App.Console.PrintMessage(f"[AdvancedSurface] Sweep Circulaire Rayon={radius} OK.\n")
    except Exception:
        App.Console.PrintError(
            f"[AdvancedSurface] Sweep Circulaire Rayon échec :\n{traceback.format_exc()}\n"
        )
        obj.Shape = Part.Shape()


def _execute_circular_two_guides(obj):
    """Circulaire — Deux courbes guides.

    À chaque tranche i : arc de cercle de P1[i] à P2[i] avec rayon donné.
    Le centre est choisi pour assurer la continuité entre tranches.
    N tranches → loft des arcs.
    """
    guide1_ref = getattr(obj, "Guide1", None)
    guide2_ref = getattr(obj, "Guide2", None)
    radius = float(getattr(obj, "Radius", 10.0))
    n_samples = int(getattr(obj, "NSamples", 30))
    solid = bool(getattr(obj, "Solid", False))

    missing = []
    if not guide1_ref or (isinstance(guide1_ref, (tuple, list)) and not guide1_ref[0]):
        missing.append("Guide1")
    if not guide2_ref or (isinstance(guide2_ref, (tuple, list)) and not guide2_ref[0]):
        missing.append("Guide2")
    if missing:
        App.Console.PrintWarning(
            f"[AdvancedSurface] Sweep Circulaire 2 guides : {', '.join(missing)} non défini(s).\n"
        )
        obj.Shape = Part.Shape()
        return

    try:
        w1 = _wire_from_linksub(guide1_ref)
        w2 = _wire_from_linksub(guide2_ref)

        pts1 = _sample_wire(w1, n_samples)
        pts2 = _sample_wire(w2, n_samples)

        # Direction de référence globale pour choisir le côté du centre
        # Utilise la normale au plan défini par les 3 premiers points
        up_hint = None
        if len(pts1) >= 2 and len(pts2) >= 1:
            chord0 = pts2[0] - pts1[0]
            spine_v = pts1[1] - pts1[0] if len(pts1) > 1 else App.Vector(0, 1, 0)
            cross = chord0.cross(spine_v)
            if cross.Length > 1e-6:
                up_hint = cross.normalize()

        profiles = []
        prev_center = None

        for P1, P3 in zip(pts1, pts2):
            edge, center = _arc_two_pts_radius(P1, P3, radius,
                                               prev_center=prev_center,
                                               up_hint=up_hint)
            if edge is None:
                App.Console.PrintWarning(
                    "[AdvancedSurface] Sweep Circ 2 guides : arc non calculable à une tranche.\n"
                )
                continue
            profiles.append(Part.Wire([edge]))
            prev_center = center

        if len(profiles) < 2:
            raise RuntimeError("Moins de 2 profils valides construits.")

        result = Part.makeLoft(profiles, solid, False, False)
        if result is None or result.isNull():
            raise RuntimeError("makeLoft → shape nulle.")
        obj.Shape = result
        App.Console.PrintMessage(
            f"[AdvancedSurface] Sweep Circulaire 2 guides ({len(profiles)} tranches) OK.\n"
        )
    except Exception:
        App.Console.PrintError(
            f"[AdvancedSurface] Sweep Circulaire 2 guides échec :\n{traceback.format_exc()}\n"
        )
        obj.Shape = Part.Shape()


def _execute_circular_three_guides(obj):
    """Circulaire — Trois courbes guides.

    À chaque tranche i : arc Part.Arc(P1[i], P2[i], P3[i]).
    P2 = courbe du milieu de l'arc (Guide2 = locus des points intermédiaires).
    N tranches → loft des arcs.
    """
    guide1_ref = getattr(obj, "Guide1", None)
    guide2_ref = getattr(obj, "Guide2", None)
    guide3_ref = getattr(obj, "Guide3", None)
    n_samples = int(getattr(obj, "NSamples", 30))
    solid = bool(getattr(obj, "Solid", False))

    missing = [n for n, r in [("Guide1", guide1_ref), ("Guide2", guide2_ref), ("Guide3", guide3_ref)]
               if not r or (isinstance(r, (tuple, list)) and not r[0])]
    if missing:
        App.Console.PrintWarning(
            f"[AdvancedSurface] Sweep Circ 3 guides : {', '.join(missing)} non défini(s).\n"
        )
        obj.Shape = Part.Shape()
        return

    try:
        w1 = _wire_from_linksub(guide1_ref)
        w2 = _wire_from_linksub(guide2_ref)
        w3 = _wire_from_linksub(guide3_ref)

        pts1 = _sample_wire(w1, n_samples)
        pts2 = _sample_wire(w2, n_samples)
        pts3 = _sample_wire(w3, n_samples)

        profiles = []
        skipped = 0
        for P1, P2, P3 in zip(pts1, pts2, pts3):
            edge = _arc_from_three_pts(P1, P2, P3)
            if edge is None:
                skipped += 1
                continue
            profiles.append(Part.Wire([edge]))

        if skipped:
            App.Console.PrintWarning(
                f"[AdvancedSurface] Sweep Circ 3 guides : {skipped} tranche(s) ignorée(s) "
                "(points colinéaires ou confondus).\n"
            )

        if len(profiles) < 2:
            raise RuntimeError("Moins de 2 profils valides construits.")

        result = Part.makeLoft(profiles, solid, False, False)
        if result is None or result.isNull():
            raise RuntimeError("makeLoft → shape nulle.")
        obj.Shape = result
        App.Console.PrintMessage(
            f"[AdvancedSurface] Sweep Circulaire 3 guides ({len(profiles)} tranches) OK.\n"
        )
    except Exception:
        App.Console.PrintError(
            f"[AdvancedSurface] Sweep Circulaire 3 guides échec :\n{traceback.format_exc()}\n"
        )
        obj.Shape = Part.Shape()


# ---------------------------------------------------------------------------
# Cadre de build GSD (validation typée par mode, journal, diagnostics)
# ---------------------------------------------------------------------------

SWEEP_EXPECTED_TYPES = ("Shell", "Solid", "Face", "Compound")

# Entrées obligatoires par mode : tuple de noms de propriétés de type lien.
_REQUIRED_LINKS = {
    "Explicite — Standard":               ("Guide1", "Profile"),
    "Explicite — Direction d'extraction": ("Guide1", "Profile"),
    "Explicite — Surface de référence":   ("Guide1", "Profile", "RefSurface"),
    "Explicite — Deux courbes guides":    ("Guide1", "Profile", "Guide2"),
    "Explicite — Transport parallèle":    ("Guide1", "Profile"),
    "Réglé — Deux limites":               ("Guide1",),
    "Réglé — Direction de dépouille":     ("Guide1",),
    "Réglé — Surface de référence":       ("Guide1", "RefSurface"),
    "Réglé — Surface de tangence":        ("Guide1", "RefSurface"),
    "Circulaire — Rayon":                 ("Guide1",),
    "Circulaire — Deux courbes guides":   ("Guide1", "Guide2"),
    "Circulaire — Trois courbes guides":  ("Guide1", "Guide2", "Guide3"),
}


#: entrées obligatoires des modes qui ne figurent que dans la boîte CATIA (pas dans la liste historique ``SWEEP_MODES``)
_EXTRA_REQUIRED = {"Réglé — Limite et médiane": ("Guide1", "Guide2"),
                   "Conique — Deux courbes guides": ("Guide1", "Guide2", "RefSurface", "RefSurface2")}


def _link_is_unset(ref):
    return not ref or (isinstance(ref, (tuple, list)) and not ref[0])


def _mode_functions(obj):
    return {
        "Explicite — Standard":               lambda: _execute_explicit(obj, frenet=True),
        "Explicite — Direction d'extraction": lambda: _execute_explicit(obj, frenet=False),
        "Explicite — Surface de référence":   lambda: _execute_explicit_ref_surface(obj),
        "Explicite — Deux courbes guides":    lambda: _execute_explicit_two_guides(obj),
        "Explicite — Transport parallèle":    lambda: _execute_explicit_parallel(obj),
        "Conique — Deux courbes guides":      lambda: _execute_conic_two_guides(obj),
        "Réglé — Limite et médiane":          lambda: _execute_ruled_median(obj),
        "Réglé — Deux limites":               lambda: _execute_ruled_two_limits(obj),
        "Réglé — Direction de dépouille":     lambda: _execute_ruled_draft_dir(obj),
        "Réglé — Surface de référence":       lambda: _execute_ruled_ref_surface(obj),
        "Réglé — Surface de tangence":        lambda: _execute_ruled_tangent_surface(obj),
        "Circulaire — Rayon":                 lambda: _execute_circular_radius(obj),
        "Circulaire — Deux courbes guides":   lambda: _execute_circular_two_guides(obj),
        "Circulaire — Trois courbes guides":  lambda: _execute_circular_three_guides(obj),
    }


#: sous-types de la boîte CATIA « Définition de la surface de balayage » -> mode de calcul
CATIA_SUBTYPES = {
    "Explicite": {
        "Avec surface de référence": "Explicite — Surface de référence",
        "Avec deux courbes guides": "Explicite — Deux courbes guides",
        "Avec direction d'extraction": "Explicite — Direction d'extraction",
    },
    "Ligne": {
        "Deux limites": "Réglé — Deux limites",
        "Limite et médiane": "Réglé — Limite et médiane",
        "Avec surface de référence": "Réglé — Surface de référence",
        "Avec courbe de référence": "Réglé — Courbe de référence",
        "Avec surface de tangence": "Réglé — Surface de tangence",
        "Avec direction de dépouille": "Réglé — Direction de dépouille",
        "Avec deux surfaces de tangence": "Réglé — Deux surfaces de tangence",
    },
    "Cercle": {
        "Trois guides": "Circulaire — Trois courbes guides",
        "Deux guides et rayon": "Circulaire — Deux courbes guides",
        "Centre et deux angles": "Circulaire — Centre et deux angles",
        "Centre et rayon": "Circulaire — Rayon",
        "Deux guides et surface de tangence": "Circulaire — Deux guides et surface de tangence",
        "Une guide et surface de tangence": "Circulaire — Une guide et surface de tangence",
        "Courbe limite et surface de tangence": "Circulaire — Courbe limite et surface de tangence",
    },
    "Conique": {
        "Deux courbes guides": "Conique — Deux courbes guides",
        "Trois courbes guides": "Conique — Trois courbes guides",
        "Quatre courbes guides": "Conique — Quatre courbes guides",
        "Cinq courbes guides": "Conique — Cinq courbes guides",
    },
}
#: sous-types de la boîte CATIA dont le calcul n'existe pas encore (l'interface est là, le calcul refuse avec un message)
NOT_COMPUTED = ("Réglé — Courbe de référence", "Réglé — Deux surfaces de tangence",
                "Circulaire — Centre et deux angles", "Circulaire — Deux guides et surface de tangence",
                "Circulaire — Une guide et surface de tangence", "Circulaire — Courbe limite et surface de tangence", "Conique — Trois courbes guides",
                "Conique — Quatre courbes guides", "Conique — Cinq courbes guides")


def set_profile_type(obj, profile_type):
    """Change le type de profil et la liste des sous-types qui en dépend ; le premier sous-type devient le courant."""
    subs = list(CATIA_SUBTYPES[profile_type])
    obj.SubType = subs
    obj.SubType = subs[1] if profile_type == "Explicite" else subs[0]
PROFILE_TYPES = list(CATIA_SUBTYPES)


def resolve_mode(obj):
    """Mode de calcul : celui du sous-type CATIA quand l'objet en porte un, sinon ``SweepMode``."""
    sub = getattr(obj, "SubType", None)
    if sub is not None:
        mode = CATIA_SUBTYPES.get(str(getattr(obj, "ProfileType", "Explicite")), {}).get(str(sub))
        if mode:
            return mode
    return getattr(obj, "SweepMode", "Explicite — Standard")


def _read_sweep_inputs(obj):
    """Valide mode et entrées (AsInputError) avant de lancer le calcul."""
    tol = default_tolerance()
    mode = resolve_mode(obj)
    if mode in NOT_COMPUTED:
        raise AsInputError("AS_INPUT_INVALID", "Balayage « %s » : ce sous-type n'est pas encore calculé." % mode,
                           location="Sweep", data={"field": "SubType", "mode": mode})
    fn = _mode_functions(obj).get(mode)
    if fn is None:
        raise AsInputError("AS_INPUT_INVALID", "Mode de sweep inconnu : '%s'." % mode,
                           location="Sweep", data={"field": "SweepMode", "value": str(mode)})
    for name in _REQUIRED_LINKS.get(mode) or _EXTRA_REQUIRED.get(mode, ()):
        if _link_is_unset(getattr(obj, name, None)):
            raise AsInputError("AS_INPUT_MISSING", "%s non défini (mode « %s »)." % (name, mode),
                               location="Sweep", data={"field": name, "mode": mode})

    def positive(name, value):
        if not value > tol.resolution_length:
            raise AsInputError("AS_INPUT_INVALID",
                               "%s doit dépasser la résolution (%g mm) : valeur %g." % (name, tol.resolution_length, value),
                               location="Sweep", data={"field": name, "value": value, "mode": mode})

    if mode in ("Circulaire — Rayon", "Circulaire — Deux courbes guides"):
        positive("Radius", float(getattr(obj, "Radius", 10.0)))
    if mode in ("Réglé — Surface de référence", "Réglé — Surface de tangence"):
        positive("Length1", float(getattr(obj, "Length1", 20.0)))
    if mode == "Réglé — Direction de dépouille":
        direction = getattr(obj, "DraftDirection", App.Vector(0, 0, 1))
        if direction.Length <= tol.resolution_length:
            raise AsInputError("AS_INPUT_INVALID", "DraftDirection est un vecteur nul.",
                               location="Sweep", data={"field": "DraftDirection", "mode": mode})
    if mode == "Réglé — Deux limites" and _link_is_unset(getattr(obj, "Guide2", None)):
        if float(getattr(obj, "Length1", 20.0)) + float(getattr(obj, "Length2", 0.0)) <= tol.resolution_length:
            raise AsInputError("AS_INPUT_INVALID",
                               "Longueur du profil nulle (Length1 + Length2) sans Guide2.",
                               location="Sweep", data={"field": "Length1", "mode": mode})
    return {"obj": obj, "mode": mode, "fn": fn}


_FREEFORM_SURFACES = ("BSplineSurface", "BezierSurface", "SurfaceOfExtrusion", "SurfaceOfRevolution")


def _report_canonical_faces(shape, diagnostics, grid=6):
    """Tell (information) which free-form faces of the result are really analytic surfaces."""
    tol = default_tolerance().resolution_length * 0.1
    for index, face in enumerate(shape.Faces, 1):
        if type(face.Surface).__name__ not in _FREEFORM_SURFACES:
            continue
        try:
            u0, u1, v0, v1 = face.ParameterRange
            pts, nrm = [], []
            for i in range(grid):
                for j in range(grid):
                    u = u0 + (u1 - u0) * (0.1 + 0.8 * i / (grid - 1))
                    v = v0 + (v1 - v0) * (0.1 + 0.8 * j / (grid - 1))
                    p, n = face.valueAt(u, v), face.normalAt(u, v)
                    pts.append([p.x, p.y, p.z])
                    nrm.append([n.x, n.y, n.z])
            found = detect_canonical(pts, nrm, tol)
        except Exception:
            continue
        if found is not None:
            diagnostics.info("AS_CANONICAL_DETECTED", location="Sweep",
                             message_fr="Face %d : surface %s (écart %.2g mm)." % (index, found.kind, found.residual),
                             data={"face": index, "kind": found.kind, "residual": found.residual})


def _compute_sweep(spec, topdata):
    """Appelle le calcul du mode (qui renseigne obj.Shape), puis journalise le résultat."""
    obj, mode = spec["obj"], spec["mode"]
    spec["fn"]()
    shape = getattr(obj, "Shape", None)
    if shape is None or shape.isNull():
        raise AsInternalError(
            "GSMMODELINTERNAL_ERR_2800",
            "Sweep « %s » : aucune forme produite (détail dans la console)." % mode,
            location="Sweep", data={"mode": mode})
    if bool(getattr(obj, "CanonicalDetection", True)):
        _report_canonical_faces(shape, topdata.diagnostics)
    for label, active in (("Courbe de contrôle", not _link_is_unset(getattr(obj, "ControlCurve", None))),
                          ("Relimitant 1", not _link_is_unset(getattr(obj, "Relimit1", None))),
                          ("Relimitant 2", not _link_is_unset(getattr(obj, "Relimit2", None))),
                          ("Correction angulaire", bool(getattr(obj, "AngularCorrection", False))),
                          ("Déviation guide(s)", bool(getattr(obj, "GuideDeviation", False)))):
        if active:
            topdata.diagnostics.warning("AS_OPTION_NOT_APPLIED", location="Sweep",
                                        message_fr="Balayage : « %s » n'est pas appliqué par ce calcul." % label)
    op = topdata.journal.begin_op("Sweep")
    ids = topdata.journal.ids
    topdata.journal.report_creation(op, [ids.next(op, "face") for _ in shape.Faces], role="face")
    topdata.journal.report_creation(op, [ids.next(op, "edge") for _ in shape.Edges], role="edge")
    return shape


# ---------------------------------------------------------------------------
# Proxy FreeCAD
# ---------------------------------------------------------------------------

class SweepProxy:
    Type = "AdvancedSweep"

    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, obj):
        execute_with_build(obj, "Sweep", SWEEP_EXPECTED_TYPES, _read_sweep_inputs, _compute_sweep,
                           require_volume=bool(getattr(obj, "Solid", False)))

    def onChanged(self, obj, prop):
        pass

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        pass


# ---------------------------------------------------------------------------
# View provider
# ---------------------------------------------------------------------------

class ViewProviderSweep:
    def __init__(self, vobj):
        vobj.Proxy = self

    def getIcon(self):
        return ICON_PATH

    def attach(self, vobj):
        self.Object = vobj.Object

    def updateData(self, obj, prop):
        pass

    def onChanged(self, vobj, prop):
        pass

    def doubleClicked(self, vobj):
        if Gui.ActiveDocument:
            from TaskPanelSweep import TaskPanelSweep
            show_dialog(TaskPanelSweep(vobj.Object))
            return True
        return False

    def setEdit(self, vobj, mode):
        from TaskPanelSweep import TaskPanelSweep
        show_dialog(TaskPanelSweep(vobj.Object))
        return True

    def unsetEdit(self, vobj, mode):
        Gui.Control.closeDialog()
        return True

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        pass


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

def make_catia_sweep_object(doc, name="AdvancedSweepSurface"):
    """Balayage de l'interface CATIA : type de profil et sous-type, sur le même calcul que ``make_sweep_object``."""
    obj = make_sweep_object(doc, name)
    if obj is None:
        return None
    obj.addProperty("App::PropertyEnumeration", "ProfileType", "AdvancedSurface", "Type de profil")
    obj.ProfileType = PROFILE_TYPES
    obj.ProfileType = PROFILE_TYPES[0]
    subs = list(CATIA_SUBTYPES[PROFILE_TYPES[0]])
    obj.addProperty("App::PropertyEnumeration", "SubType", "AdvancedSurface", "Sous-type")
    obj.SubType = subs
    obj.SubType = subs[1]                                    # CATIA : « Avec deux courbes guides » est le défaut
    obj.addProperty("App::PropertyLinkSub", "RefSurface2", "AdvancedSurface", "Seconde surface de tangence")
    for name, kind, doc_str in (
            ("ControlCurve", "App::PropertyLinkSub", "Courbe de contrôle"), ("Relimit1", "App::PropertyLinkSub", "Relimitant 1"),
            ("Relimit2", "App::PropertyLinkSub", "Relimitant 2"), ("AngularCorrection", "App::PropertyBool", "Correction angulaire"),
            ("AngularCorrectionValue", "App::PropertyFloat", "Correction angulaire (degrés)"),
            ("GuideDeviation", "App::PropertyBool", "Déviation guide(s)"),
            ("GuideDeviationValue", "App::PropertyFloat", "Déviation guide(s) (mm)"),
            ("RemoveCuts", "App::PropertyBool", "Enlever les découpes de l'aperçu"),
            ("CutRetreat", "App::PropertyInteger", "Retrait (%)"), ("FillTwisted", "App::PropertyBool", "Remplir les zones vrillées"),
            ("C0AsTwisted", "App::PropertyBool", "Calculer les sommets C0 comme zones vrillées"),
            ("ConnectionStrategy", "App::PropertyEnumeration", "Stratégie de connexion"),
            ("CanonicalDetection", "App::PropertyBool", "Détection d'éléments canoniques"),
            ("MedianCurve", "App::PropertyBool", "Seconde courbe comme courbe milieu")):
        obj.addProperty(kind, name, "AdvancedSurface", doc_str)
    obj.ConnectionStrategy = ["Automatique", "Manuelle"]
    obj.ConnectionStrategy = "Automatique"
    obj.AngularCorrectionValue, obj.GuideDeviationValue, obj.CutRetreat = 0.5, 0.001, 2
    obj.AngularCorrection = obj.GuideDeviation = False
    obj.RemoveCuts = obj.FillTwisted = obj.C0AsTwisted = obj.MedianCurve = True
    obj.CanonicalDetection = False
    obj.addProperty("App::PropertyFloat", "ConicParam", "AdvancedSurface", "Paramètre de la conique ]0,1[")
    obj.ConicParam = 0.5
    for extra in ("Guide4", "Guide5"):
        obj.addProperty("App::PropertyLinkSub", extra, "AdvancedSurface", "Courbe guide supplémentaire")
    obj.addProperty("App::PropertyFloat", "Angle2", "AdvancedSurface", "Angle 2 (degrés)")
    obj.Angle2 = 45.0
    obj.DraftAngle = 0.0
    doc.recompute()
    return obj


def make_sweep_object(doc, name="AdvancedSweep"):
    """Crée l'objet AdvancedSweep avec toutes les propriétés nécessaires."""
    if doc is None:
        return None

    obj = doc.addObject("Part::FeaturePython", name)

    def _prop(ptype, pname, group, doc_str):
        obj.addProperty(ptype, pname, group, doc_str)

    G = "AdvancedSurface"

    # --- Mode ---
    _prop("App::PropertyEnumeration", "SweepMode", G, "Mode de sweep")
    obj.SweepMode = SWEEP_MODES
    obj.SweepMode = "Explicite — Standard"

    # --- Entrées géométriques ---
    _prop("App::PropertyLinkSub", "Guide1",   G, "Courbe guide principale / spine")
    _prop("App::PropertyLinkSub", "Guide2",   G, "Courbe guide secondaire (selon mode)")
    _prop("App::PropertyLinkSub", "Guide3",   G, "Troisième courbe guide (Circulaire 3 guides)")
    _prop("App::PropertyLinkSub", "Profile",  G, "Profil explicite (famille Explicite)")
    _prop("App::PropertyLinkSub", "RefSurface", G, "Surface de référence (modes C++)")

    # --- Paramètres dimensionnels ---
    _prop("App::PropertyFloat",  "Length1",    G, "Extension côté + (mm)")
    _prop("App::PropertyFloat",  "Length2",    G, "Extension côté - (mm)")
    _prop("App::PropertyFloat",  "DraftAngle", G, "Angle de dépouille (degrés)")
    _prop("App::PropertyVector", "DraftDirection", G, "Direction de dépouille / extraction")
    _prop("App::PropertyFloat",  "Radius",     G, "Rayon (sweep circulaire, mm)")
    _prop("App::PropertyInteger","NSamples",   G, "Nb de tranches (modes par échantillonnage)")
    _prop("App::PropertyFloat",  "TwistAngle", G, "Torsion totale répartie le long de la spine (degrés, transport parallèle)")

    # --- Options sweep ---
    _prop("App::PropertyBool",        "Frenet",    G, "Repère de Frenet (Explicite/Standard)")
    _prop("App::PropertyBool",        "Solid",     G, "Créer un solide")
    _prop("App::PropertyBool",        "ScaleProfile", G, "Mise à l'échelle auto du profil")
    _prop("App::PropertyEnumeration", "Transition", G, "Traitement des coins")

    # Valeurs par défaut
    obj.Length1        = 20.0
    obj.Length2        = 0.0
    obj.DraftAngle     = 0.0
    obj.DraftDirection = App.Vector(0, 0, 1)
    obj.Radius         = 10.0
    obj.NSamples       = 30
    obj.TwistAngle     = 0.0
    obj.Frenet         = True
    obj.Solid          = False
    obj.ScaleProfile   = False
    obj.Transition     = ["Transformed", "RightCorner", "RoundedCorner"]
    obj.Transition     = "Transformed"
    ensure_result_properties(obj)

    SweepProxy(obj)
    if obj.ViewObject is not None:  # headless (FreeCADCmd) : pas de ViewProvider
        ViewProviderSweep(obj.ViewObject)

    try:
        obj.ViewObject.ShapeColor = (0.6, 0.9, 0.75)
        obj.ViewObject.DisplayMode = "Flat Lines"
        obj.ViewObject.Visibility = True
    except Exception:
        pass

    doc.recompute()
    return obj
