# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Surface par courbes (NX « Through Curves »)

Surface lissée passant par une suite de sections (courbes ordonnées), avec continuité de position, tangente ou courbure
(G0, G1, G2) à la première et à la dernière section par rapport à une face de contrainte.

G0 seul : loft OpenCASCADE sur les sections rééchantillonnées (même paramétrage : paramètre ou longueur d'arc).
G1 / G2 : chaque courbe transversale (un échantillon de chaque section) est une B-spline qui passe par ses points de section et
dont la dérivée première (G1) et seconde (G2) aux extrémités est imposée par la face de contrainte : la dérivée première est
dans son plan tangent, dirigée hors de la face ; la composante normale de la dérivée seconde donne la courbure normale de la
face. Les courbes transversales partagent leurs nœuds : leurs pôles forment directement le réseau de la surface (interpolé
dans l'autre sens par une B-spline de même degré). La tangente et la courbure sont donc exactes aux échantillons ; le panneau
annonce les écarts mesurés entre échantillons.
"""

import math

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from WireframeFeatures import _is_unset, _journal, _prop, _v
from WireframeCurves import _proxy
from HybridOps import _shape, _shapes

ALIGNMENTS = ["Paramètre", "Longueur d'arc"]
CONTINUITY = ["G0 (Position)", "G1 (Tangence)", "G2 (Courbure)"]
_SAMPLES = 80


def _fc(a):
    return App.Vector(float(a[0]), float(a[1]), float(a[2]))


def _sample(shape, count, by_length):
    """``count`` points along a section : equal parameter steps (one edge) or equal arc-length steps."""
    edges = shape.Edges
    if not edges:
        raise AsInputError("AS_INPUT_INVALID", "Surface par courbes : une courbe est attendue pour chaque section.",
                           location="Sections", data={"field": "Sections"})
    if len(edges) == 1 and not by_length:
        e = edges[0]
        pts = [e.valueAt(t) for t in np.linspace(e.FirstParameter, e.LastParameter, count)]
        closed = e.isClosed()
    else:
        wire = shape if shape.ShapeType == "Wire" else Part.Wire(Part.__sortEdges__(edges))
        pts = wire.discretize(count)
        closed = wire.isClosed()
    return np.array([[p.x, p.y, p.z] for p in pts]), closed


def _curve_from(points, closed):
    curve = Part.BSplineCurve()
    if closed:
        curve.interpolate([_fc(p) for p in points[:-1]], PeriodicFlag=True)
    else:
        curve.interpolate([_fc(p) for p in points])
    return Part.Wire([curve.toShape()])


def _align_orientations(sections):
    """Reverse the sections that run against the first one (distance between end points)."""
    out = [sections[0]]
    for pts in sections[1:]:
        prev = out[-1]
        if np.linalg.norm(pts[0] - prev[0]) + np.linalg.norm(pts[-1] - prev[-1]) > \
                np.linalg.norm(pts[-1] - prev[0]) + np.linalg.norm(pts[0] - prev[-1]):
            pts = pts[::-1].copy()
        out.append(pts)
    return out


def _tangents(pts):
    t = np.gradient(pts, axis=0)
    n = np.linalg.norm(t, axis=1, keepdims=True)
    return t / np.maximum(n, 1e-12)


def _normal_curvature(surf, point, direction):
    u, v = surf.parameter(_fc(point))
    n = _v(surf.normal(u, v))
    try:
        kmax, kmin = surf.curvature(u, v, "Max"), surf.curvature(u, v, "Min")
        dmax, _ = surf.curvatureDirections(u, v)
        dm = _v(dmax)
        c2 = float(np.dot(direction, dm)) ** 2 / max(float(np.dot(dm, dm)), 1e-30)
        return n, kmax * c2 + kmin * (1.0 - c2)
    except Exception:
        return n, 0.0


def _measure(result_surf, face, pts, neighbour, level):
    """(max normal angle in degrees, max normal-curvature difference) of the result against the constraint face along ``pts``."""
    from BlendSurfaceFeature import _departure_dir
    support = face.Surface
    tang = _tangents(pts)
    g1 = g2 = 0.0
    for k in range(0, len(pts), max(1, len(pts) // 12)):
        p = pts[k]
        d = _v(_departure_dir(_fc(p), _fc(tang[k]), face, _fc(neighbour[k])))
        nr, kr = _normal_curvature(result_surf, p, d)
        ns, ks = _normal_curvature(support, p, d)
        g1 = max(g1, math.degrees(math.acos(min(1.0, abs(float(np.dot(nr, ns)))))))
        if level >= 2:
            g2 = max(g2, abs(abs(kr) - abs(ks)))
    return g1, g2


def _read(obj):
    shapes = _shapes(obj, "Sections")
    if len(shapes) < 2:
        raise AsInputError("AS_INPUT_MISSING", "Surface par courbes : au moins deux sections.", location="Sections",
                           data={"field": "Sections"})
    first, last = str(obj.FirstContinuity), str(obj.LastContinuity)
    if bool(obj.ApplyAll):
        last = first
    levels = (CONTINUITY.index(first), CONTINUITY.index(last))
    faces = []
    for level, name, label in ((levels[0], "FirstFace", "première"), (levels[1], "LastFace", "dernière")):
        face = None
        if level > 0:
            if _is_unset(getattr(obj, name, None)):
                raise AsInputError("AS_INPUT_MISSING", "Choisissez la face de contrainte de la %s section (continuité %s)." %
                                   (label, "G1" if level == 1 else "G2"), location="Sections", data={"field": name})
            shape = _shape(obj, name)
            if not shape.Faces:
                raise AsInputError("AS_INPUT_INVALID", "Face de contrainte : une face est attendue.", location="Sections",
                                   data={"field": name})
            face = shape.Faces[0]
        faces.append(face)
    by_length = str(obj.Alignment) == ALIGNMENTS[1]
    sections, closed = [], []
    for s in shapes:
        pts, c = _sample(s, _SAMPLES, by_length)
        sections.append(pts)
        closed.append(c)
    if len(set(closed)) > 1:
        raise AsInputError("AS_INPUT_INVALID", "Surface par courbes : les sections doivent être toutes ouvertes ou toutes fermées.",
                           location="Sections", data={"field": "Sections"})
    unapplied = ["Conserver la forme"] if bool(obj.PreserveShape) else []
    return {"sections": _align_orientations(sections), "closed": closed[0], "levels": levels, "faces": faces, "unapplied": unapplied}


def _constraint_rows(pts, neighbour, face, outward):
    """Per-sample constraints from the constraint face : (unit directions towards +t, face normals, normal curvatures).

    ``outward`` is +1 at the first section (the surface leaves the face towards +t) and -1 at the last one (towards -t, so the
    +t derivative points into the face)."""
    from BlendSurfaceFeature import _departure_dir
    tang = _tangents(pts)
    surf = face.Surface
    d1, nrm, kap = [], [], []
    for p, t, q in zip(pts, tang, neighbour):
        d = _v(_departure_dir(_fc(p), _fc(t), face, _fc(q)))
        u, v = surf.parameter(_fc(p))
        n = _v(surf.normal(u, v))
        d = d - n * float(np.dot(d, n))
        norm = np.linalg.norm(d)
        d = d / norm if norm > 1e-12 else d
        _n, k = _normal_curvature(surf, p, d)
        d1.append(outward * d)
        nrm.append(n)
        kap.append(k)
    return np.array(d1), np.array(nrm), np.array(kap)


def _v_knots(degree, params, c0, c1):
    """Clamped knot vector of the end-derivative interpolation (averaging), as (knots, multiplicities)."""
    ext = [params[0]] * (c0 + 1) + list(params[1:-1]) + [params[-1]] * (c1 + 1)
    n = len(ext)
    inner = [sum(ext[j:j + degree]) / degree for j in range(1, n - degree)]
    flat = [params[0]] * (degree + 1) + inner + [params[-1]] * (degree + 1)
    knots, mults = [], []
    for k in flat:
        if knots and abs(k - knots[-1]) < 1e-12:
            mults[-1] += 1
        else:
            knots.append(k)
            mults.append(1)
    return knots, mults


def _constrained_surface(spec):
    """Surface through the sections with G1/G2 end conditions imposed on every transverse curve (see the module doc)."""
    from MatchEdge import _basis_curves
    sections, levels, faces = spec["sections"], spec["levels"], spec["faces"]
    if spec["closed"]:
        raise AsInputError("AS_UNSUPPORTED_SUPPORT", "Surface par courbes : G1 et G2 ne sont pas gérées pour des sections fermées.",
                           location="Sections")
    m, K = len(sections), len(sections[0])
    stack = np.array(sections)                                              # (m, K, 3)
    chord = np.linalg.norm(np.diff(stack, axis=0), axis=2)                  # (m-1, K)
    t = np.concatenate([[0.0], np.cumsum(chord.mean(axis=1))])
    t /= t[-1]
    c0, c1 = levels
    N = m + c0 + c1
    degree = max(1, min(5, N - 1))
    knots, mults = _v_knots(degree, t, c0, c1)
    basis = _basis_curves(degree, knots, mults, N)
    rows, rhs_kind = [], []
    for ti in t:
        rows.append([c.value(float(ti)).x for c in basis])
        rhs_kind.append(("pt", None))

    def deriv(order, tt):
        return [c.getD1(float(tt))[1].x if order == 1 else c.getD2(float(tt))[2].x for c in basis]

    for order in range(1, c0 + 1):
        rows.append(deriv(order, t[0]))
        rhs_kind.append(("start", order))
    for order in range(1, c1 + 1):
        rows.append(deriv(order, t[-1]))
        rhs_kind.append(("end", order))
    A = np.array(rows)
    B = np.zeros((N, K, 3))
    B[:m] = stack
    scale0 = float(np.mean(chord[0])) / max(t[1] - t[0], 1e-9)
    scale1 = float(np.mean(chord[-1])) / max(t[-1] - t[-2], 1e-9)
    data = {}
    for side, level, support, pts, nb, outward, scale in ((0, c0, faces[0], sections[0], sections[1], 1.0, scale0),
                                                           (1, c1, faces[1], sections[-1], sections[-2], -1.0, scale1)):
        if level:
            data[side] = _constraint_rows(pts, nb, support, outward) + (scale,)
    for r, (kind, order) in enumerate(rhs_kind):
        if kind == "pt":
            continue
        d1, nrm, kap, scale = data[0 if kind == "start" else 1]
        first = scale * d1                                                     # S' = scale * d (unit direction, towards +t)
        if order == 1:
            B[r] = first
        else:                                                                  # S'' : normal part from the face curvature
            B[r] = (kap * np.sum(first * first, axis=1))[:, None] * nrm
    X = np.linalg.solve(A, B.reshape(N, -1)).reshape(N, K, 3)                  # poles of every transverse curve
    # across the samples : interpolate each pole row with the same parameters, which gives a common u knot vector
    along = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(stack.mean(axis=0), axis=0), axis=1))])
    along /= along[-1]
    curves = []
    for j in range(N):
        cu = Part.BSplineCurve()
        cu.interpolate([_fc(p) for p in X[j]], Parameters=[float(x) for x in along])
        curves.append(cu)
    uk, um, ud = curves[0].getKnots(), curves[0].getMultiplicities(), curves[0].Degree
    poles = [[curves[j].getPole(i + 1) for j in range(N)] for i in range(len(curves[0].getPoles()))]
    surf = Part.BSplineSurface()
    surf.buildFromPolesMultsKnots(poles, list(um), list(mults), list(uk), list(knots), False, False, ud, degree)
    return surf.toShape(), surf


def _compute(spec, topdata):
    sections, closed, levels, faces = spec["sections"], spec["closed"], spec["levels"], spec["faces"]
    surf = None
    if levels[0] > 0 or levels[1] > 0:
        face, surf = _constrained_surface(spec)
    else:
        wires = [_curve_from(r, closed) for r in sections]
        try:
            face = Part.makeLoft(wires, False, False, False)
        except Part.OCCError as exc:
            raise AsInputError("AS_RESULT_INVALID", "Surface par courbes : construction impossible (%s)." % exc, location="Sections") from exc
        if face.isNull() or not face.Faces:
            raise AsInputError("AS_RESULT_INVALID", "Surface par courbes : surface vide.", location="Sections")
    for label in spec["unapplied"]:
        topdata.diagnostics.warning("AS_OPTION_NOT_APPLIED", location="Sections",
                                    message_fr="Surface par courbes : « %s » n'est pas appliqué par ce calcul." % label)
    data = {}
    if surf is not None:
        for side, level, support, pts, nb in ((0, levels[0], faces[0], sections[0], sections[1]),
                                              (1, levels[1], faces[1], sections[-1], sections[-2])):
            if level > 0:
                g1, g2 = _measure(surf, support, pts, nb, level)
                data["first" if side == 0 else "last"] = {"g1": g1, "g2": g2}
    if data:
        text = "; ".join("%s section : %.3g°%s" % ("première" if k == "first" else "dernière", v["g1"],
                                                    ", écart de courbure %.3g /mm" % v["g2"] if v["g2"] else "") for k, v in data.items())
        topdata.diagnostics.info("AS_SECTIONS_REPORT", location="Sections", data=data,
                                 message_fr="Surface par courbes : angle au support (%s)." % text)
    _journal(topdata, face, "face")
    return face


SectionsProxy = _proxy("AdvancedSectionsSurface", "SectionsSurface", ("Face", "Shell", "Compound"), _read, _compute)


def make_sections_surface_object(doc, name="AdvancedSectionsSurface"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSubList", "Sections", "Courbes de section, dans l'ordre")
    _prop(obj, "App::PropertyBool", "ApplyAll", "Même continuité aux deux extrémités")
    for pname, text, face_name, face_text in (("FirstContinuity", "Continuité de la première section", "FirstFace", "Face de contrainte de la première section"),
                                              ("LastContinuity", "Continuité de la dernière section", "LastFace", "Face de contrainte de la dernière section")):
        _prop(obj, "App::PropertyEnumeration", pname, text)
        setattr(obj, pname, CONTINUITY)
        setattr(obj, pname, CONTINUITY[0])
        _prop(obj, "App::PropertyLinkSub", face_name, face_text)
    _prop(obj, "App::PropertyBool", "PreserveShape", "Conserver la forme")
    _prop(obj, "App::PropertyEnumeration", "Alignment", "Alignement des sections")
    obj.Alignment = ALIGNMENTS
    obj.Alignment = ALIGNMENTS[0]
    obj.ApplyAll = obj.PreserveShape = False
    ensure_result_properties(obj)
    SectionsProxy(obj)
    obj.Document.recompute()
    return obj
