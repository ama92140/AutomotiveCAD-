# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Surface par bords (Coons) et fusion de surfaces (Rhino « SurfaceParBords », « FusionnerSurf »)

Comparaison avec l'existant : le remplissage (Fill, BRepFill_Filling) fait une surface variationnelle sur un contour de N côtés avec
continuité G1/G2 mais n'interpole ses bords que dans une tolérance ; la surface par bords de Rhino est une surface de Coons (2, 3 ou 4
courbes) qui passe exactement par ses quatre côtés et reste très simple. Les deux sont complémentaires : cette commande est choisie pour
un contour à quatre côtés (ou trois, un côté dégénéré, ou deux, surface réglée) dont on veut les bords exacts.

  * Surface par bords : les côtés sont ordonnés en boucle et paramétrés par l'abscisse curviligne ; la surface de Coons
        S(u, v) = (1-v) C0(u) + v C1(u) + (1-u) D0(v) + u D1(v) - bilinéaire(coins)
    est échantillonnée puis ajustée par une B-spline (pôles imposés ou plus petit nombre dans la tolérance) ; les écarts aux quatre côtés
    sont rapportés.
  * Fusion : deux faces qui partagent un côté (dans la tolérance) sont échantillonnées de part et d'autre puis ajustées par une seule
    B-spline qui remplace la jointure par une surface lisse ; l'écart aux faces d'origine est rapporté.
"""

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core import nurbs_fit as NF
from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from HybridOps import _shapes
from NurbsStructureOps import _build_surface, _surface_deviation
from WireframeCurves import _proxy
from WireframeFeatures import _journal, _prop

SAMPLES = 61


def _vec(p):
    return np.array([p.x, p.y, p.z], float)


# ---------------------------------------------------------------------------
# Coons surface
# ---------------------------------------------------------------------------

def _edge_samples(edge, count=SAMPLES):
    """Points of an edge at uniform arc-length fractions, from its start to its end."""
    length = edge.Length
    out = []
    for s in np.linspace(0.0, 1.0, count):
        if s <= 0.0:
            p = edge.valueAt(edge.FirstParameter)
        elif s >= 1.0:
            p = edge.valueAt(edge.LastParameter)
        else:
            p = edge.valueAt(edge.getParameterByLength(float(s) * length))
        out.append(_vec(p))
    return np.array(out)


def order_boundary(edges, tol):
    """Arranges 2 to 4 edges as (C0, D1, C1, D0) point samples of the sides of a Coons patch: C0 from corner P0 to P1, D1 from P1 to
    P2, C1 from P3 to P2 and D0 from P0 to P3 (a missing fourth side is the point P0). Returns the samples and the oriented edges."""
    pool = list(edges)
    if len(pool) == 2:
        a, b = pool
        sa, sb = _edge_samples(a), _edge_samples(b)
        if np.linalg.norm(sa[0] - sb[0]) + np.linalg.norm(sa[-1] - sb[-1]) > np.linalg.norm(sa[0] - sb[-1]) + np.linalg.norm(sa[-1] - sb[0]):
            sb = sb[::-1]
        return sa, sb, [a, b]
    chain = [pool.pop(0)]
    samples = [_edge_samples(chain[0])]
    while pool:
        end = samples[-1][-1]
        best = None
        for k, e in enumerate(pool):
            s = _edge_samples(e)
            for flip in (False, True):
                t = s[::-1] if flip else s
                d = float(np.linalg.norm(t[0] - end))
                if best is None or d < best[0]:
                    best = (d, k, t)
        if best[0] > tol:
            raise AsInputError("AS_INPUT_INVALID", "Surface par bords : les courbes ne se suivent pas (jeu de %.3g mm > %.3g mm)." % (best[0], tol),
                               location="Edges", data={"field": "Curves"})
        chain.append(pool.pop(best[1]))
        samples.append(best[2])
    if float(np.linalg.norm(samples[-1][-1] - samples[0][0])) > tol:
        raise AsInputError("AS_INPUT_INVALID", "Surface par bords : le contour n'est pas fermé.", location="Edges", data={"field": "Curves"})
    return samples, chain


def coons_grid(c0, d1, c1, d0):
    """(m, m, 3) grid of the Coons patch of the four side samples (each (m, 3), c1 and d0 oriented like c0 and d1)."""
    m = len(c0)
    t = np.linspace(0.0, 1.0, m)
    u, v = t[:, None, None], t[None, :, None]
    p00, p10, p01, p11 = c0[0], c0[-1], d0[-1], d1[-1]
    ruled_u = (1 - v) * c0[:, None, :] + v * c1[:, None, :]
    ruled_v = (1 - u) * d0[None, :, :] + u * d1[None, :, :]
    bilinear = (1 - u) * (1 - v) * p00 + u * (1 - v) * p10 + (1 - u) * v * p01 + u * v * p11
    return ruled_u + ruled_v - bilinear


def _read_edges(obj):
    edges = []
    for shape in _shapes(obj, "Curves"):
        edges.extend(shape.Edges)
    if not 2 <= len(edges) <= 4:
        raise AsInputError("AS_INPUT_INVALID", "Surface par bords : 2, 3 ou 4 courbes sont attendues (%d choisies)." % len(edges), location="Edges",
                           data={"field": "Curves"})
    tol = float(obj.Tolerance)
    if tol <= 0.0:
        raise AsInputError("AS_INPUT_INVALID", "La tolérance doit être positive.", location="Edges", data={"field": "Tolerance"})
    return {"edges": edges, "tol": tol, "nu": int(obj.PointsU), "nv": int(obj.PointsV), "join": float(obj.JoinTolerance)}


def _compute_edges(spec, topdata):
    edges, tol = spec["edges"], spec["tol"]
    arranged = order_boundary(edges, spec["join"])
    if len(edges) == 2:
        c0, c1, _chain = arranged
        t = np.linspace(0.0, 1.0, SAMPLES)[None, :, None]
        grid = (1 - t) * c0[:, None, :] + t * c1[:, None, :]
        kind = "réglée (deux courbes)"
    else:
        samples, _chain = arranged
        if len(samples) == 3:
            c0, d1, c1 = samples[0], samples[1], samples[2][::-1]
            d0 = np.repeat(c0[:1], SAMPLES, axis=0)                               # the missing side collapses to the corner P0
            kind = "de Coons à trois côtés"
        else:
            c0, d1, c1, d0 = samples[0], samples[1], samples[2][::-1], samples[3][::-1]
            kind = "de Coons"
        grid = coons_grid(c0, d1, c1, d0)
    if spec["nu"] > 0 and spec["nv"] > 0:
        poles, _p, dev = NF.fit_surface(grid, max(spec["nu"], 4), max(spec["nv"], 4), 3, 3)
        nu, nv = poles.shape[:2]
    else:
        poles, _p, dev, nu, nv = NF.smallest_surface_fit(grid, 3, 3, 0.5 * tol, SAMPLES - 2)
    if len(edges) == 2:                                                           # a ruled surface is degree 1 across
        poles, _p, dev = NF.fit_surface(grid, max(nu, 4), 4, 3, 3)
        nu, nv = poles.shape[:2]
    surf = _build_surface(poles, 3, 3)
    result = surf.toShape()
    boundary = _boundary_deviation(result.Faces[0], edges)
    if boundary > tol:
        topdata.diagnostics.warning("AS_TOLERANCE_EXCEEDED", location="Edges", data={"deviation": boundary, "tolerance": tol},
                                    message_fr="Surface par bords : un bord s'écarte de sa courbe de %.4g mm (tolérance %.4g mm) ; "
                                               "augmentez le nombre de points." % (boundary, tol))
    topdata.diagnostics.info("AS_FIT_REPORT", location="Edges", data={"poles": [nu, nv], "degree": [3, 3], "max_deviation": float(dev),
                                                                     "boundary_deviation": boundary, "points": SAMPLES * SAMPLES,
                                                                     "rms": float(dev), "sides": len(edges)},
                             message_fr="Surface par bords %s : %d x %d pôles, écart à la surface de Coons %.4g mm, aux bords %.4g mm."
                                        % (kind, nu, nv, dev, boundary))
    _journal(topdata, result, "face")
    return result


def _boundary_deviation(face, edges):
    """Largest distance from the input edges to the border of ``face``."""
    border = Part.Compound(face.Edges)
    worst = 0.0
    for edge in edges:
        for p in _edge_samples(edge, 25):
            worst = max(worst, Part.Vertex(App.Vector(*p)).distToShape(border)[0])
    return worst


EdgeSurfaceProxy = _proxy("AdvancedEdgeSurface", "EdgeSurface", ("Face", "Shell", "Compound"), _read_edges, _compute_edges)


def make_edge_surface_object(doc, name="AdvancedEdgeSurface"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSubList", "Curves", "Deux à quatre courbes ou bords")
    _prop(obj, "App::PropertyFloat", "Tolerance", "Écart maximal aux courbes (mm)")
    _prop(obj, "App::PropertyFloat", "JoinTolerance", "Jeu maximal entre deux courbes consécutives (mm)")
    _prop(obj, "App::PropertyInteger", "PointsU", "Points de contrôle en U (0 = automatique)")
    _prop(obj, "App::PropertyInteger", "PointsV", "Points de contrôle en V (0 = automatique)")
    obj.Tolerance, obj.JoinTolerance, obj.PointsU, obj.PointsV = 0.01, 0.1, 0, 0
    ensure_result_properties(obj)
    EdgeSurfaceProxy(obj)
    obj.Document.recompute()
    return obj


# ---------------------------------------------------------------------------
# Merge two faces
# ---------------------------------------------------------------------------

SIDES = ("u0", "u1", "v0", "v1")


def _side_points(face, side, count=SAMPLES):
    u0, u1, v0, v1 = face.ParameterRange
    surf = face.Surface
    t = np.linspace(0.0, 1.0, count)
    if side == "u0":
        return np.array([_vec(surf.value(u0, v0 + s * (v1 - v0))) for s in t])
    if side == "u1":
        return np.array([_vec(surf.value(u1, v0 + s * (v1 - v0))) for s in t])
    if side == "v0":
        return np.array([_vec(surf.value(u0 + s * (u1 - u0), v0)) for s in t])
    return np.array([_vec(surf.value(u0 + s * (u1 - u0), v1)) for s in t])


def find_shared_sides(face_a, face_b, tol):
    """(side of A, side of B, reversed, distance) of the pair of parametric sides that coincide best (None if farther than ``tol``)."""
    best = None
    sides_b = {s: _side_points(face_b, s) for s in SIDES}
    for sa in SIDES:
        pa = _side_points(face_a, sa)
        for sb, pb in sides_b.items():
            for reverse in (False, True):
                q = pb[::-1] if reverse else pb
                d = float(np.max(np.linalg.norm(pa - q, axis=1)))
                if best is None or d < best[3]:
                    best = (sa, sb, reverse, d)
    return best if best is not None and best[3] <= tol else None


def _face_grid(face, m, nm):
    surf = face.Surface
    u0, u1, v0, v1 = face.ParameterRange
    us, vs = np.linspace(u0, u1, m), np.linspace(v0, v1, nm)
    return np.array([[_vec(surf.value(float(u), float(v))) for v in vs] for u in us])


def oriented_grid(face, side, m, nm, last):
    """Grid of ``face`` whose first axis crosses toward (``last`` True) or away from (False) the side ``side``."""
    grid = _face_grid(face, m, m)
    if side[0] == "v":
        grid = grid.transpose(1, 0, 2)
    ends_at_max = side.endswith("1")
    if ends_at_max != last:
        grid = grid[::-1]
    return grid


def _read_merge(obj):
    faces = []
    for shape in _shapes(obj, "Faces"):
        faces.extend(shape.Faces)
    if len(faces) != 2:
        raise AsInputError("AS_INPUT_INVALID", "Fusion : deux faces sont attendues (%d choisies)." % len(faces), location="Merge", data={"field": "Faces"})
    tol, fit = float(obj.Tolerance), float(obj.FitTolerance)
    if tol <= 0.0 or fit <= 0.0:
        raise AsInputError("AS_INPUT_INVALID", "Les tolérances doivent être positives.", location="Merge", data={"field": "Tolerance"})
    return {"faces": faces, "tol": tol, "fit": fit}


def _compute_merge(spec, topdata):
    a, b = spec["faces"]
    shared = find_shared_sides(a, b, spec["tol"])
    if shared is None:
        raise AsInputError("AS_NO_INTERSECTION", "Fusion : les deux faces ne partagent aucun côté paramétrique (jeu > %.3g mm)." % spec["tol"],
                           location="Merge", data={"field": "Faces"})
    sa, sb, _reverse, gap = shared
    m = SAMPLES
    ga, gb = oriented_grid(a, sa, m, m, True), oriented_grid(b, sb, m, m, False)
    if np.linalg.norm(ga[-1] - gb[0], axis=1).max() > np.linalg.norm(ga[-1] - gb[0][::-1], axis=1).max():
        gb = gb[:, ::-1]
    merged = np.concatenate([ga, gb[1:]], axis=0)
    poles, _p, dev, nu, nv = NF.smallest_surface_fit(merged, 3, 3, 0.8 * spec["fit"], 2 * m - 3)
    surf = _build_surface(poles, 3, 3)
    result = surf.toShape()
    deviation = max(_surface_deviation(a, surf, 16), _surface_deviation(b, surf, 16))
    if deviation > spec["fit"]:
        topdata.diagnostics.warning("AS_TOLERANCE_EXCEEDED", location="Merge", data={"deviation": deviation, "tolerance": spec["fit"]},
                                    message_fr="Fusion : la surface fusionnée s'écarte des faces de %.4g mm (tolérance %.4g mm)."
                                               % (deviation, spec["fit"]))
    topdata.diagnostics.info("AS_FIT_REPORT", location="Merge", data={"poles": [nu, nv], "degree": [3, 3], "max_deviation": deviation, "gap": gap,
                                                                     "sides": [sa, sb], "points": int(merged.shape[0] * merged.shape[1]),
                                                                     "rms": float(dev)},
                             message_fr="Fusion : côtés %s / %s (jeu %.4g mm), %d x %d pôles, écart aux faces d'origine %.4g mm."
                                        % (sa, sb, gap, nu, nv, deviation))
    _journal(topdata, result, "face")
    return result


MergeProxy = _proxy("AdvancedMergeSurfaces", "MergeSurfaces", ("Face", "Shell", "Compound"), _read_merge, _compute_merge)


def make_merge_surfaces_object(doc, name="AdvancedMergeSurfaces"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSubList", "Faces", "Les deux faces à fusionner")
    _prop(obj, "App::PropertyFloat", "Tolerance", "Jeu maximal entre les côtés partagés (mm)")
    _prop(obj, "App::PropertyFloat", "FitTolerance", "Écart maximal de la surface fusionnée aux faces (mm)")
    obj.Tolerance, obj.FitTolerance = 0.1, 0.01
    ensure_result_properties(obj)
    MergeProxy(obj)
    obj.Document.recompute()
    return obj
