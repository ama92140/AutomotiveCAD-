# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Surface par courbes (NX « Through Curves » et styles de « Surface par sections » de Rhino)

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

from advanced_surface_core import nurbs_fit as NF
from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from WireframeFeatures import _is_unset, _journal, _prop, _v
from WireframeCurves import _proxy
from HybridOps import _shape, _shapes

ALIGNMENTS = ["Paramètre", "Longueur d'arc", "Par points", "Distance", "Angle", "Courbe de spine", "Par segments"]
_IMPLEMENTED = list(ALIGNMENTS)
CONTINUITY = ["G0 (Position)", "G1 (Tangence)", "G2 (Courbure)"]
PATCH_TYPES = ["Multiple", "Unique", "Suivre les chaînes"]
CONSTRUCTIONS = ["Normale", "Points de spline", "Simple", "Sections droites"]
BODY_TYPES = ["Surface", "Solide"]
REBUILD = ["Aucun", "Manuel", "Automatique"]
_SAMPLES = 80
_DENSE = 800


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


def _tangents(pts, closed=False):
    t = (np.roll(pts, -1, axis=0) - np.roll(pts, 1, axis=0)) if closed else np.gradient(pts, axis=0)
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


def _resample_monotone(pts, scalar, count, what):
    """Points of the polyline ``pts`` at ``count`` equal steps of the monotone ``scalar`` (reversed if it decreases)."""
    if scalar[-1] < scalar[0]:
        pts, scalar = pts[::-1], scalar[::-1]
    span = float(scalar[-1] - scalar[0])
    if span <= 1e-12 or np.any(np.diff(scalar) < -1e-9 * span):
        raise AsInputError("AS_INPUT_INVALID", "Alignement « %s » : la section n'est pas monotone selon ce vecteur ou cet axe." % what,
                           location="Sections", data={"field": "Alignment"})
    strict = np.maximum.accumulate(scalar) + np.arange(len(scalar)) * 1e-12 * span
    targets = np.linspace(scalar[0], scalar[-1], count)
    return np.stack([np.interp(targets, strict, pts[:, k]) for k in range(3)], axis=1)


def _arc_positions(pts):
    s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    return s


def _piecewise(pts, cuts, per_piece):
    """Samples of the polyline ``pts`` : each piece between consecutive arc-length ``cuts`` gets ``per_piece`` equal steps."""
    s = _arc_positions(pts)
    out = []
    for a, b in zip(cuts[:-1], cuts[1:]):
        out.append(np.linspace(a, b, per_piece + 1)[:-1])
    targets = np.concatenate(out + [[cuts[-1]]])
    return np.stack([np.interp(targets, s, pts[:, k]) for k in range(3)], axis=1)


def _by_points(shapes, obj):
    """Alignment marks : the chosen points split every section into the same number of pieces, sampled piece by piece."""
    marks = [vx.Point for sh in _shapes(obj, "AlignPoints") for vx in sh.Vertexes]
    if not marks:
        raise AsInputError("AS_INPUT_MISSING", "Alignement par points : choisissez au moins un point sur chaque section.",
                           location="Sections", data={"field": "AlignPoints"})
    dense = [_sample(s, _DENSE, True) for s in shapes]
    owners = [[] for _ in shapes]
    for p in marks:
        q = np.array([p.x, p.y, p.z])
        dist = [float(np.min(np.linalg.norm(pts - q, axis=1))) for pts, _c in dense]
        owners[int(np.argmin(dist))].append(q)
    counts = {len(o) for o in owners}
    if len(counts) != 1 or 0 in counts:
        raise AsInputError("AS_INPUT_INVALID", "Alignement par points : chaque section doit porter le même nombre de points (%s trouvés)."
                           % ", ".join(str(len(o)) for o in owners), location="Sections", data={"field": "AlignPoints"})
    out, closed = [], []
    for (pts, c), marked in zip(dense, owners):
        idx = sorted(int(np.argmin(np.linalg.norm(pts - q, axis=1))) for q in marked)
        if c:                                                              # a closed section starts at its first mark
            body = np.vstack([pts[idx[0]:-1], pts[:idx[0] + 1]])
            idx = [i - idx[0] for i in idx]
            pts = body
            cuts = list(_arc_positions(pts)[idx]) + [float(_arc_positions(pts)[-1])]
            cuts[0] = 0.0
        else:
            s = _arc_positions(pts)
            cuts = [0.0] + [float(s[i]) for i in idx] + [float(s[-1])]
        pieces = len(cuts) - 1
        out.append(_piecewise(pts, cuts, max(3, _SAMPLES // pieces)))
        closed.append(c)
    return out, closed


def _by_segments(shapes):
    """Segments alignment : the edges of the sections correspond one to one, every edge sampled with the same number of points."""
    chains = []
    for s in shapes:
        edges = s.Edges if len(s.Edges) == 1 else Part.Wire(Part.__sortEdges__(s.Edges)).OrderedEdges
        chains.append(list(edges))
    if len({len(c) for c in chains}) != 1:
        raise AsInputError("AS_INPUT_INVALID", "Alignement par segments : les sections n'ont pas le même nombre de segments (%s)."
                           % ", ".join(str(len(c)) for c in chains), location="Sections", data={"field": "Alignment"})
    per = max(3, _SAMPLES // len(chains[0]))
    out, closed = [], []
    for chain in chains:
        pts = []
        for e in chain:
            raw = [e.valueAt(t) for t in np.linspace(e.FirstParameter, e.LastParameter, per + 1)]
            seg = np.array([[p.x, p.y, p.z] for p in raw])
            if e.Orientation == "Reversed" and len(chain) > 1:
                seg = seg[::-1]
            pts.append(seg[:-1])
        last = chain[-1]
        end = last.valueAt(last.LastParameter if (last.Orientation != "Reversed" or len(chain) == 1) else last.FirstParameter)
        pts.append(np.array([[end.x, end.y, end.z]]))
        arr = np.vstack(pts)
        out.append(arr)
        closed.append(bool(np.linalg.norm(arr[0] - arr[-1]) < 1e-7))
    return out, closed


def _rotation_minimizing_frames(points, tangents, r0):
    """Reference vectors ``r_i`` perpendicular to the tangents, transported without twist (double reflection)."""
    r = [r0 - tangents[0] * float(np.dot(r0, tangents[0]))]
    r[0] /= np.linalg.norm(r[0])
    for i in range(len(points) - 1):
        v1 = points[i + 1] - points[i]
        c1 = float(np.dot(v1, v1))
        if c1 < 1e-18:
            r.append(r[-1])
            continue
        rl = r[-1] - (2.0 / c1) * float(np.dot(v1, r[-1])) * v1
        tl = tangents[i] - (2.0 / c1) * float(np.dot(v1, tangents[i])) * v1
        v2 = tangents[i + 1] - tl
        c2 = float(np.dot(v2, v2))
        nxt = rl - (2.0 / c2) * float(np.dot(v2, rl)) * v2 if c2 > 1e-18 else rl
        r.append(nxt / np.linalg.norm(nxt))
    return np.array(r)


def _angle_resample(pts, closed, centre, e1, e2, count, what):
    """Equal angular steps about the axis ; a closed section starts where its angle is 0 (the e1 direction)."""
    q = pts - centre
    phi = np.unwrap(np.arctan2(q @ e2, q @ e1))
    if phi[-1] < phi[0]:
        pts, phi = pts[::-1], np.unwrap(np.arctan2(q[::-1] @ e2, q[::-1] @ e1))
    if not closed:
        return _resample_monotone(pts, phi, count, what)
    ext_pts = np.vstack([pts[:-1], pts])
    ext_phi = np.concatenate([phi[:-1], phi + 2.0 * math.pi])
    start = 2.0 * math.pi * math.ceil(phi[0] / (2.0 * math.pi) - 1e-12)
    targets = start + np.linspace(0.0, 2.0 * math.pi, count)
    strict = np.maximum.accumulate(ext_phi) + np.arange(len(ext_phi)) * 1e-12
    return np.stack([np.interp(targets, strict, ext_pts[:, k]) for k in range(3)], axis=1)


def _by_spine(shapes, obj):
    """Spine alignment : every section is sampled at equal angles about the spine axis, from a reference direction carried
    along the spine without twist, so the lines from section to section follow the spine without winding."""
    spine = _shape(obj, "SpineCurve")
    if not spine.Edges:
        raise AsInputError("AS_INPUT_MISSING", "Alignement par spine : choisissez la courbe de spine.", location="Sections",
                           data={"field": "SpineCurve"})
    wire = spine if spine.ShapeType == "Wire" else Part.Wire(Part.__sortEdges__(spine.Edges))
    sp = np.array([[p.x, p.y, p.z] for p in wire.discretize(400)])
    tangents = _tangents(sp)
    dense = [_sample(s, _DENSE, True) for s in shapes]
    first = dense[0][0]
    j0 = int(np.argmin(np.linalg.norm(sp - first.mean(axis=0), axis=1)))
    r0 = first[0] - sp[j0]
    frames = _rotation_minimizing_frames(sp[j0:], tangents[j0:], r0) if j0 < len(sp) - 1 else np.array([r0])
    frames_all = np.zeros_like(sp)
    frames_all[j0:] = frames[:len(sp) - j0]
    back = _rotation_minimizing_frames(sp[:j0 + 1][::-1], tangents[:j0 + 1][::-1], r0)[::-1] if j0 > 0 else None
    if back is not None:
        frames_all[:j0 + 1] = back
    out, closed = [], []
    for pts, c in dense:
        j = int(np.argmin(np.linalg.norm(sp - pts.mean(axis=0), axis=1)))
        t = tangents[j]
        e1 = frames_all[j] - t * float(np.dot(frames_all[j], t))
        e1 /= np.linalg.norm(e1)
        e2 = np.cross(t, e1)
        out.append(_angle_resample(pts, c, sp[j], e1, e2, _SAMPLES, "Courbe de spine"))
        closed.append(c)
    return out, closed


def _aligned_sections(shapes, obj, mode):
    """(sections as (count, 3) arrays, closed) for the chosen alignment."""
    if mode == ALIGNMENTS[2]:
        return _by_points(shapes, obj)
    if mode == ALIGNMENTS[5]:
        return _by_spine(shapes, obj)
    if mode == ALIGNMENTS[6]:
        return _by_segments(shapes)
    if mode in (ALIGNMENTS[0], ALIGNMENTS[1]):
        pairs = [_sample(s, _SAMPLES, mode == ALIGNMENTS[1]) for s in shapes]
        return [p for p, _c in pairs], [c for _p, c in pairs]
    vec = _v(obj.Direction)
    if np.linalg.norm(vec) < 1e-9:
        raise AsInputError("AS_INPUT_INVALID", "Alignement « %s » : vecteur nul." % mode, location="Sections", data={"field": "Direction"})
    vec = vec / np.linalg.norm(vec)
    out, closed = [], []
    if mode == ALIGNMENTS[3]:                                      # equal steps of the distance along the vector
        for s in shapes:
            pts, c = _sample(s, _DENSE, True)
            out.append(_resample_monotone(pts, pts @ vec, _SAMPLES, mode))
            closed.append(c)
        return out, closed
    centre = _v(obj.Point1)                                       # Angle : equal steps of the polar angle round the axis
    e1 = np.cross(vec, [1.0, 0.0, 0.0] if abs(vec[0]) < 0.9 else [0.0, 1.0, 0.0])
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(vec, e1)
    for s in shapes:
        pts, c = _sample(s, _DENSE, True)
        q = pts - centre
        phi = np.unwrap(np.arctan2(q @ e2, q @ e1))
        out.append(_resample_monotone(pts, phi, _SAMPLES, mode))
        closed.append(c)
    return out, closed


def _plane_normal(pts):
    """Unit normal of the plane of a planar section (None when the section is not planar)."""
    c = pts - pts.mean(axis=0)
    _u, sing, vt = np.linalg.svd(c, full_matrices=False)
    if sing[0] < 1e-12 or sing[2] > 1e-5 * sing[0]:
        return None
    return vt[2]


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
    mode = str(obj.Alignment)
    sections, closed = _aligned_sections(shapes, obj, mode)
    if len(set(closed)) > 1:
        raise AsInputError("AS_INPUT_INVALID", "Surface par courbes : les sections doivent être toutes ouvertes ou toutes fermées.",
                           location="Sections", data={"field": "Sections"})
    sections = _align_orientations(sections)
    faces = list(faces)
    if bool(obj.NormalToEnds):                                    # planar end sections : leave them along their plane normal
        for side, (idx, nb) in enumerate(((0, 1), (-1, -2))):
            if levels[side] == 0:
                n = _plane_normal(sections[idx])
                if n is not None:
                    toward = sections[nb].mean(axis=0) - sections[idx].mean(axis=0)
                    levels = tuple(1 if k == side else l for k, l in enumerate(levels))
                    faces[side] = ("plane", n if float(np.dot(n, toward)) >= 0 else -n)
    unapplied = []
    construction, rebuild = str(obj.Construction), str(obj.Rebuild)
    if construction != CONSTRUCTIONS[0] and (max(levels) > 0 or bool(obj.PreserveShape) or bool(obj.ClosedV) or str(obj.PatchType) == PATCH_TYPES[1]):
        unapplied.append("Construction « %s » avec des contraintes G1/G2, « Conserver la forme », « Fermé en V » ou un patch unique" % construction)
        construction = CONSTRUCTIONS[0]
    if bool(obj.PreserveShape) and mode != ALIGNMENTS[0]:
        unapplied.append("Conserver la forme (seulement avec l'alignement Paramètre)")
    if str(obj.PatchType) == PATCH_TYPES[2]:
        unapplied.append("Type de patch « %s »" % PATCH_TYPES[2])
    tolerances = (float(obj.TolG0), float(obj.TolG1), float(obj.TolG2))
    if min(tolerances) <= 0.0:
        raise AsInputError("AS_INPUT_INVALID", "Tolérances : des valeurs positives sont attendues.", location="Sections",
                           data={"field": "TolG0"})
    degree = int(obj.Degree)
    if degree < 1 or degree > 24:
        raise AsInputError("AS_INPUT_INVALID", "Degré invalide (1 à 24).", location="Sections", data={"field": "Degree"})
    patch = str(obj.PatchType)
    if patch == PATCH_TYPES[1]:
        degree = len(shapes) - 1                                              # one patch through all the sections
    return {"sections": sections, "closed": closed[0], "levels": levels, "faces": faces, "unapplied": unapplied,
            "raw": [Part.Wire(Part.__sortEdges__(s.Edges)) if len(s.Edges) > 1 else Part.Wire(s.Edges) for s in shapes],
            "tolerances": tolerances, "preserve": bool(obj.PreserveShape) and mode == ALIGNMENTS[0], "degree": degree, "patch": patch,
            "closed_v": bool(obj.ClosedV) and patch != PATCH_TYPES[0], "solid": str(obj.BodyType) == BODY_TYPES[1],
            "construction": construction, "rebuild": rebuild, "rebuild_points": int(getattr(obj, "RebuildPoints", 12)),
            "original_poles": [_original_pole_count(s) for s in shapes]}


def _original_pole_count(shape):
    """Pole count of a section made of one curve (0 when it has several edges)."""
    try:
        return int(shape.Edges[0].Curve.toBSpline(shape.Edges[0].FirstParameter, shape.Edges[0].LastParameter).NbPoles) if len(shape.Edges) == 1 else 0
    except Exception:
        return 0


def _section_parameters(sections):
    """Parameters in [0, 1] of the sections across the surface (cumulated mean distance between consecutive sections)."""
    stack = np.array(sections)
    chord = np.linalg.norm(np.diff(stack, axis=0), axis=2)
    t = np.concatenate([[0.0], np.cumsum(chord.mean(axis=1))])
    return t / t[-1]


def _styled_surface(spec):
    """Rhino-style constructions from the aligned sections: « Points de spline » (loose : the poles of the sections are the poles of
    the surface, which only approaches the middle sections), « Sections droites » (straight : degree 1 between the sections) and
    « Simple » (the lightest surface within the position tolerance). Sections are first rebuilt to a common pole count, so their
    alignment is kept."""
    sections = [np.asarray(s) for s in spec["sections"]]
    mode = spec["construction"]
    m = len(sections)
    originals = [n for n in spec["original_poles"] if n > 0]
    n = spec["rebuild_points"] if spec["rebuild"] == REBUILD[1] and spec["rebuild_points"] >= 4 else (max(originals) if originals else 12)
    n = max(4, n)
    if mode == CONSTRUCTIONS[2]:                                                # simple : fewest poles within the tolerance
        n = max(NF.smallest_curve_fit(s, 3, 0.5 * spec["tolerances"][0], 120)[3] for s in sections)
    poles = np.array([NF.fit_curve(s, n, min(3, n - 1))[0] for s in sections])        # (m, n, 3)
    t = _section_parameters(sections)
    uk, um = NF.uniform_knots(n, min(3, n - 1))
    degree_v = 1 if mode == CONSTRUCTIONS[3] else min(max(1, spec["degree"]), 3, m - 1)
    if degree_v == 1:
        vk, vm = [float(x) for x in t], [2] + [1] * (m - 2) + [2]
    else:
        d, mm = NF.uniform_knots(m, degree_v)
        vk, vm = [float(x) for x in d], [int(x) for x in mm]
    surf = Part.BSplineSurface()
    surf.buildFromPolesMultsKnots([[_fc(poles[s, i]) for s in range(m)] for i in range(n)], [int(x) for x in um], vm, [float(x) for x in uk], vk,
                                  False, False, min(3, n - 1), degree_v)
    return surf.toShape(), surf


def _rebuild_result(face, mode, points, tol):
    """The surface of ``face`` refitted along the sections with ``points`` poles (manual) or the fewest within ``tol`` (automatic);
    returns (face, deviation, poles) or None when the result cannot be refitted."""
    surface = face.Faces[0].Surface if face.Faces else None
    if surface is None or not hasattr(surface, "NbUPoles") or surface.isUPeriodic() or surface.isVPeriodic():
        return None
    u0, u1, v0, v1 = face.Faces[0].ParameterRange
    nv, pv = surface.NbVPoles, surface.VDegree
    mu, mv = 90, max(4 * nv, 40)
    grid = np.array([[[surface.value(u, v).x, surface.value(u, v).y, surface.value(u, v).z] for v in np.linspace(v0, v1, mv)]
                     for u in np.linspace(u0, u1, mu)])
    params = (np.linspace(0.0, 1.0, mu), np.linspace(0.0, 1.0, mv))              # the surface parameters themselves : no mismatch floor
    if mode == REBUILD[1]:
        poles, _p, dev = NF.fit_surface(grid, max(points, 4), nv, 3, pv, params)
    else:
        low, high = 4, 80
        poles, _p, dev = NF.fit_surface(grid, high, nv, 3, pv, params)
        while high - low > 1:
            mid = (low + high) // 2
            trial = NF.fit_surface(grid, mid, nv, 3, pv, params)
            if trial[2] <= tol:
                high, poles, dev = mid, trial[0], trial[2]
            else:
                low = mid
    ku, mu_ = NF.uniform_knots(poles.shape[0], 3)
    vk, vm = [float(x) for x in surface.getVKnots()], [int(x) for x in surface.getVMultiplicities()]
    new = Part.BSplineSurface()
    new.buildFromPolesMultsKnots([[_fc(poles[i, j]) for j in range(nv)] for i in range(poles.shape[0])], [int(x) for x in mu_],
                                 vm, [float(x) for x in ku], vk, False, False, 3, pv)
    return new.toShape(), float(dev), poles.shape[0]


def _constraint_rows(pts, neighbour, face, outward):
    """Per-sample constraints from the constraint face : (unit directions towards +t, face normals, normal curvatures).

    ``outward`` is +1 at the first section (the surface leaves the face towards +t) and -1 at the last one (towards -t, so the
    +t derivative points into the face)."""
    if isinstance(face, tuple):                                                # planar end section : leave along its normal
        n = np.array(face[1], float)
        count = len(pts)
        return np.tile(outward * n, (count, 1)), np.zeros((count, 3)), np.zeros(count)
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
    closed = spec["closed"]
    if closed:                                                                # drop the duplicated closing sample
        sections = [sec[:-1] for sec in sections]
    m, K = len(sections), len(sections[0])
    stack = np.array(sections)                                              # (m, K, 3)
    chord = np.linalg.norm(np.diff(stack, axis=0), axis=2)                  # (m-1, K)
    t = np.concatenate([[0.0], np.cumsum(chord.mean(axis=1))])
    t /= t[-1]
    c0, c1 = levels
    N = m + c0 + c1
    degree = max(1, min(spec["degree"], N - 1))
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
    mean = stack.mean(axis=0)
    ring = np.vstack([mean, mean[:1]]) if closed else mean
    along = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(ring, axis=0), axis=1))])
    along /= along[-1]
    curves = []
    for j in range(N):
        cu = Part.BSplineCurve()
        if closed:
            cu.interpolate([_fc(p) for p in X[j]], PeriodicFlag=True, Parameters=[float(x) for x in along])
        else:
            cu.interpolate([_fc(p) for p in X[j]], Parameters=[float(x) for x in along])
        curves.append(cu)
    uk, um, ud = curves[0].getKnots(), curves[0].getMultiplicities(), curves[0].Degree
    poles = [[curves[j].getPole(i + 1) for j in range(N)] for i in range(len(curves[0].getPoles()))]
    surf = Part.BSplineSurface()
    surf.buildFromPolesMultsKnots(poles, list(um), list(mults), list(uk), list(knots), bool(closed), False, ud, degree)
    return surf.toShape(), surf


def _cap(face_or_shell, ends, topdata):
    """Close a sheet whose end sections are planar into a solid (Part.Solid) ; the sheet itself when this is not possible."""
    try:
        faces = list(face_or_shell.Faces)
        for wire in ends:
            faces.append(Part.Face(wire))
        shell = Part.Shell(faces)
        solid = Part.Solid(shell)
        if solid.isValid() and solid.Volume > 0:
            return solid
        solid.reverse()
        if solid.isValid() and solid.Volume > 0:
            return solid
    except Exception:
        pass
    topdata.diagnostics.warning("AS_OPTION_NOT_APPLIED", location="Sections",
                                message_fr="Surface par courbes : corps solide impossible (sections non planes) : surface seule.")
    return face_or_shell


def _compute(spec, topdata):
    sections, closed, levels, faces = spec["sections"], spec["closed"], spec["levels"], spec["faces"]
    surf = None
    if spec["construction"] != CONSTRUCTIONS[0]:                                # Rhino-style construction from the section poles
        face, surf = _styled_surface(spec)
    elif not spec["preserve"] and not spec["closed_v"]:                        # our own interpolation keeps the chosen alignment
        face, surf = _constrained_surface(spec)
    else:                                                                       # OpenCASCADE loft (may rotate the seams)
        wires = list(spec["raw"]) if spec["preserve"] else [_curve_from(r, closed) for r in sections]
        try:
            face = Part.makeLoft(wires, False, False, spec["closed_v"], max(1, spec["degree"]))
        except Part.OCCError as exc:
            raise AsInputError("AS_RESULT_INVALID", "Surface par courbes : construction impossible (%s)." % exc, location="Sections") from exc
        if face.isNull() or not face.Faces:
            raise AsInputError("AS_RESULT_INVALID", "Surface par courbes : surface vide.", location="Sections")
    if spec["rebuild"] != REBUILD[0] and spec["construction"] != CONSTRUCTIONS[2]:
        rebuilt = None if spec["solid"] else _rebuild_result(face, spec["rebuild"], spec["rebuild_points"], 0.5 * spec["tolerances"][0])
        if rebuilt is None:
            topdata.diagnostics.warning("AS_OPTION_NOT_APPLIED", location="Sections",
                                        message_fr="Surface par courbes : la reconstruction demande une surface non périodique et pas de corps solide.")
        else:
            face, fit_dev, poles_u = rebuilt
            surf = None
            topdata.diagnostics.info("AS_FIT_REPORT", location="Sections", data={"max_deviation": fit_dev, "poles": [poles_u]},
                                     message_fr="Surface par courbes : reconstruite avec %d points le long des sections, écart %.4g mm." % (poles_u, fit_dev))
    if spec["solid"] and closed and not spec["closed_v"]:
        face = _cap(face, [_curve_from(sections[0], True), _curve_from(sections[-1], True)], topdata)
    elif spec["solid"]:
        topdata.diagnostics.warning("AS_OPTION_NOT_APPLIED", location="Sections",
                                    message_fr="Surface par courbes : le corps solide demande des sections fermées et pas de fermeture en V.")
    for label in spec["unapplied"]:
        topdata.diagnostics.warning("AS_OPTION_NOT_APPLIED", location="Sections",
                                    message_fr="Surface par courbes : « %s » n'est pas appliqué par ce calcul." % label)
    data = {}
    if surf is not None:
        for side, level, support, pts, nb in ((0, levels[0], faces[0], sections[0], sections[1]),
                                              (1, levels[1], faces[1], sections[-1], sections[-2])):
            if level > 0 and not isinstance(support, tuple):
                g1, g2 = _measure(surf, support, pts, nb, level)
                data["first" if side == 0 else "last"] = {"g1": g1, "g2": g2}
    tol0, tol1, tol2 = spec["tolerances"]
    deviation = max((face.distToShape(Part.Vertex(p))[0] for w in spec["raw"] for p in w.discretize(15)), default=0.0)
    over = []
    if deviation > tol0:
        over.append("position %.3g mm > %.3g mm" % (deviation, tol0))
    for key, label in (("first", "première"), ("last", "dernière")):
        entry = data.get(key)
        if entry is None:
            continue
        if entry["g1"] > tol1:
            over.append("tangence %s section %.3g° > %.3g°" % (label, entry["g1"], tol1))
        if entry["g2"] and entry["g2"] > tol2:
            over.append("courbure %s section %.3g /mm > %.3g" % (label, entry["g2"], tol2))
    if over:
        topdata.diagnostics.warning("AS_TOLERANCE_EXCEEDED", location="Sections", data={"deviation": deviation},
                                    message_fr="Surface par courbes : tolérance dépassée (%s)." % "; ".join(over))
    if data:
        text = "; ".join("%s section : %.3g°%s" % ("première" if k == "first" else "dernière", v["g1"],
                                                    ", écart de courbure %.3g /mm" % v["g2"] if v["g2"] else "") for k, v in data.items())
        topdata.diagnostics.info("AS_SECTIONS_REPORT", location="Sections", data=data,
                                 message_fr="Surface par courbes : angle au support (%s)." % text)
    _journal(topdata, face, "face")
    return face


SectionsProxy = _proxy("AdvancedSectionsSurface", "SectionsSurface", ("Face", "Shell", "Compound", "Solid"), _read, _compute)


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
    _prop(obj, "App::PropertyVector", "Direction", "Vecteur de l'alignement (Distance, Angle)")
    _prop(obj, "App::PropertyVector", "Point1", "Point de l'axe de l'alignement par angle")
    _prop(obj, "App::PropertyLinkSub", "SpineCurve", "Courbe de spine (alignement par spine)")
    _prop(obj, "App::PropertyLinkSubList", "AlignPoints", "Points repères sur les sections (alignement par points)")
    obj.Direction, obj.Point1 = App.Vector(0, 0, 1), App.Vector(0, 0, 0)
    for pname, text, choices in (("PatchType", "Type de patch", PATCH_TYPES), ("Construction", "Construction", CONSTRUCTIONS),
                                 ("BodyType", "Type de corps", BODY_TYPES), ("Rebuild", "Reconstruction des sections", REBUILD)):
        _prop(obj, "App::PropertyEnumeration", pname, text)
        setattr(obj, pname, choices)
        setattr(obj, pname, choices[0])
    _prop(obj, "App::PropertyInteger", "RebuildPoints", "Nombre de points le long des sections (reconstruction manuelle)")
    obj.RebuildPoints = 12
    _prop(obj, "App::PropertyBool", "ClosedV", "Fermé en V")
    _prop(obj, "App::PropertyBool", "NormalToEnds", "Normale aux sections d'extrémité")
    _prop(obj, "App::PropertyInteger", "Degree", "Degré dans la direction des sections")
    for pname, text, value in (("TolG0", "Tolérance de position G0 (mm)", 0.01), ("TolG1", "Tolérance de tangence G1 (degrés)", 0.5),
                               ("TolG2", "Tolérance de courbure G2", 0.5)):
        _prop(obj, "App::PropertyFloat", pname, text)
        setattr(obj, pname, value)
    obj.ClosedV = obj.NormalToEnds = False
    obj.Degree = 3
    obj.ApplyAll = obj.PreserveShape = False
    ensure_result_properties(obj)
    SectionsProxy(obj)
    obj.Document.recompute()
    return obj
