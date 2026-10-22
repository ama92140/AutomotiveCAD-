# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Filets (P4) : filet ruban face-face (bille roulante) et filet d'arêtes

  FaceFillet : ruban de rayon constant entre deux faces. La spine est la branche du système implicite
               ``S1 + r n1 = S2 + r n2`` (comme les « nuplets » CATIA), tracée par le marcheur d'implicites ;
               chaque station donne deux points de contact et un arc de cercle ; les arcs sont lissés par un loft.
  EdgeFillet : filet d'arêtes d'un volume, rayon constant ou variable linéairement (OpenCASCADE).

Le ruban est livré seul (comme le ruban CATIA avant relimitation) ; les supports ne sont pas découpés.
"""

import math

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core import ribbon as R
from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from advanced_surface_core.tolerance import default_tolerance
from WireframeFeatures import _is_unset, _journal, _prop, _v
from WireframeCurves import _proxy
from HybridOps import _ANY, _shape

_GUESS_GRID = 7
_REFINE_BEST = 8


def _fc(a):
    return App.Vector(float(a[0]), float(a[1]), float(a[2]))


def _face(obj, name):
    shape = _shape(obj, name)
    if not shape.Faces:
        raise AsInputError("AS_INPUT_INVALID", "%s : une face est attendue." % name, location="Fillet", data={"field": name})
    return shape.Faces[0]


class _FaceSurface:
    """Callable view of a face: point and (orientation-aware) unit normal at (u, v)."""

    def __init__(self, face):
        self.face = face
        self.surface = face.Surface
        self.range = face.ParameterRange

    def point(self, u, v):
        p = self.surface.value(float(u), float(v))
        return np.array([p.x, p.y, p.z])

    def normal(self, u, v):
        n = self.face.normalAt(float(u), float(v))
        return np.array([n.x, n.y, n.z])

    def closest_uv(self, point):
        return self.surface.parameter(_fc(point))


def _guesses(f1, f2, radius, sign1):
    """Starting points (u1, v1, u2, v2): centres offset from face 1, projected on face 2, ranked by |d - r|."""
    u0, u1, v0, v1 = f1.range
    cands = []
    for u in np.linspace(u0, u1, _GUESS_GRID + 2)[1:-1]:
        for v in np.linspace(v0, v1, _GUESS_GRID + 2)[1:-1]:
            c = f1.point(u, v) + sign1 * radius * f1.normal(u, v)
            try:
                dist = f2.face.distToShape(Part.Vertex(_fc(c)))
                q = dist[1][0][0]
                uv = f2.closest_uv(np.array([q.x, q.y, q.z]))
            except Exception:
                continue
            cands.append((abs(dist[0] - radius), [u, v, uv[0], uv[1]]))
    cands.sort(key=lambda c: c[0])
    return [g for _, g in cands[:_REFINE_BEST]]


def _read_face_fillet(obj):
    remove = _FaceSurface(_face(obj, "RemoveFace")) if hasattr(obj, "RemoveFace") else None
    radius = float(obj.Radius) if hasattr(obj, "Radius") else 1.0
    chord = None
    if str(getattr(obj, "RadiusMode", "Rayon")) == "Corde":
        chord, radius = float(obj.Chord), float(obj.Chord)
    if radius <= default_tolerance().resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "Rayon de filet invalide (%g)." % radius, location="Fillet",
                           data={"field": "Chord" if chord else "Radius"})
    count = int(obj.Sections)
    if count < 3:
        raise AsInputError("AS_INPUT_INVALID", "Au moins 3 sections sont nécessaires.", location="Fillet", data={"field": "Sections"})
    return {"f1": _FaceSurface(_face(obj, "Face1")), "f2": _FaceSurface(_face(obj, "Face2")), "radius": radius,
            "sign1": -1.0 if bool(obj.Flip1) else 1.0, "sign2": -1.0 if bool(obj.Flip2) else 1.0,
            "help": _v(obj.HelpPoint) if bool(obj.UseHelpPoint) else None, "count": count, "chord": chord,
            "trim1": bool(getattr(obj, "TrimSupport1", False)), "trim2": bool(getattr(obj, "TrimSupport2", False)),
            "assemble": bool(getattr(obj, "Assemble", True)), "remove": remove, "unapplied": _unapplied(obj)}


def _build_ribbon(spec, r):
    """Spine and sections of the rolling-ball ribbon of radius ``r``."""
    f1, f2 = spec["f1"], spec["f2"]
    F = R.rolling_ball_system(f1.point, f1.normal, f2.point, f2.normal, r, spec["sign1"], spec["sign2"])
    lo = np.array([f1.range[0], f1.range[2], f2.range[0], f2.range[2]])
    hi = np.array([f1.range[1], f1.range[3], f2.range[1], f2.range[3]])
    centre = lambda x: f1.point(x[0], x[1]) + spec["sign1"] * r * f1.normal(x[0], x[1])           # noqa: E731
    x0 = R.pick_start(F, _guesses(f1, f2, r, spec["sign1"]), lo, hi, centre, help_point=spec["help"])
    if x0 is None:
        raise AsInputError("AS_RIBBON_NO_SOLUTION",
                           "Aucune bille de rayon %.4g mm ne touche les deux faces du côté choisi "
                           "(inverser un côté ou changer le rayon)." % r, location="Fillet", data={"radius": r})
    branch = R.trace_ribbon(F, x0, lo, hi)
    if len(branch) < 3:
        raise AsInputError("AS_RIBBON_DEGENERATE", "La spine du filet est trop courte (%d points)." % len(branch),
                           location="Fillet", data={"points": len(branch)})
    try:
        secs = R.sections(branch.points, f1.point, f2.point, f1.normal, f2.normal, r, spec["sign1"], spec["count"])
    except ValueError as exc:
        raise AsInputError("AS_RIBBON_DEGENERATE", "Section de filet dégénérée (%s)." % exc, location="Fillet") from exc
    return branch, secs


def _mean_arc_angle(secs):
    """Mean opening angle of the ribbon arcs (angle between the centre-to-contact vectors)."""
    angles = []
    for p1, _m, p2, c in secs:
        a, b = np.asarray(p1) - np.asarray(c), np.asarray(p2) - np.asarray(c)
        cos = float(a @ b) / ((np.linalg.norm(a) * np.linalg.norm(b)) or 1.0)
        angles.append(math.acos(max(-1.0, min(1.0, cos))))
    return sum(angles) / len(angles)


def _chord_radius(spec):
    """Constant-radius ribbon whose mean chord equals ``spec['chord']`` (fixed point on r = c / (2 sin(theta / 2)))."""
    chord, r = spec["chord"], spec["chord"]
    for _ in range(6):
        _branch, secs = _build_ribbon(spec, r)
        s = math.sin(0.5 * _mean_arc_angle(secs))
        if s < 1e-6:
            raise AsInputError("AS_RIBBON_DEGENERATE", "Corde impossible : les deux faces sont tangentes.", location="Fillet")
        nxt = chord / (2.0 * s)
        if abs(nxt - r) < 1e-7 * max(1.0, r):
            return nxt
        r = nxt
    return r


def _tritangent_radius(spec):
    """Radius of the ball tangent to both supports and to the removed face (secant on dist(centre, removed face) - r)."""
    f1, f2, rem = spec["f1"], spec["f2"], spec["remove"]
    gap = f1.face.distToShape(f2.face)[0]
    if gap <= default_tolerance().resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "Congé tritangent : les deux faces à utiliser se touchent.", location="Fillet")

    def g(r):
        _branch, secs = _build_ribbon(spec, r)
        mid = secs[len(secs) // 2]
        return rem.face.distToShape(Part.Vertex(_fc(mid[3])))[0] - r

    r0, r1 = 0.5 * gap, 0.6 * gap
    g0, g1 = g(r0), g(r1)
    for _ in range(14):
        if abs(g1) < 1e-7 * gap:
            return r1
        if abs(g1 - g0) < 1e-15:
            break
        r0, g0, r1 = r1, g1, max(1e-6, r1 - g1 * (r1 - r0) / (g1 - g0))
        g1 = g(r1)
    if abs(g1) > 1e-4 * gap:
        raise AsInputError("AS_RIBBON_NO_SOLUTION", "Aucune bille ne touche à la fois les deux faces et la face à retirer.",
                           location="Fillet")
    return r1


def _parallel_planes(spec):
    """True when both supports are parallel planes (the rolling-ball system is singular there)."""
    s1, s2 = spec["f1"].surface, spec["f2"].surface
    if not (isinstance(s1, Part.Plane) and isinstance(s2, Part.Plane)):
        return False
    return abs(abs(s1.Axis.dot(s2.Axis)) - 1.0) < 1e-9


def _tritangent_parallel(spec, count):
    """Half-turn ribbon between two parallel planes closed by the removed face: centres on the mid-plane."""
    f1, f2, rem = spec["f1"], spec["f2"], spec["remove"]
    n = f1.surface.Axis
    p1, p2 = f1.surface.Position, f2.surface.Position
    d = (p2 - p1).dot(n)
    if abs(d) <= default_tolerance().resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "Congé tritangent : les deux faces à utiliser sont confondues.", location="Fillet")
    r = 0.5 * abs(d)
    mid_point = p1 + n * (0.5 * d)
    mid_plane = Part.Plane(mid_point, n)
    # the removed face sets the spine: mid-plane meets the removed face offset towards the supports by r
    pts = []
    for e in rem.face.Edges:
        a, b = e.valueAt(e.FirstParameter), e.valueAt(e.LastParameter)
        if abs((a - mid_point).dot(n)) > r + 1e-6 and abs((b - mid_point).dot(n)) > r + 1e-6:
            continue
        pts += [a, b]
    if not pts:
        raise AsInputError("AS_RIBBON_NO_SOLUTION", "La face à retirer ne rejoint pas les deux faces à utiliser.", location="Fillet")
    axis = None
    for e in rem.face.Edges:                                                   # spine direction: removed-face edge parallel to the supports
        a, b = e.valueAt(e.FirstParameter), e.valueAt(e.LastParameter)
        v = b - a
        if v.Length > 1e-9 and abs(v.dot(n)) < 1e-9 * v.Length:
            axis = v * (1.0 / v.Length)
            break
    if axis is None:
        raise AsInputError("AS_RIBBON_DEGENERATE", "Congé tritangent : direction de la spine indéterminée.", location="Fillet")
    # centre line: on the mid-plane, at distance r from the removed face (inside the supports)
    nr = rem.normal(*rem.closest_uv(np.array([pts[0].x, pts[0].y, pts[0].z])))
    nr_v = App.Vector(float(nr[0]), float(nr[1]), float(nr[2]))
    if (f1.face.CenterOfMass - pts[0]).dot(nr_v) < 0:                         # make it point towards the supports
        nr_v = nr_v * -1.0
    base = pts[0] + nr_v * r
    base = base - n * ((base - mid_point).dot(n))                             # project on the mid-plane
    ts = [(q - base).dot(axis) for q in pts]
    lo, hi = min(ts), max(ts)
    wires = []
    for i in range(count):
        c = base + axis * (lo + (hi - lo) * i / (count - 1))
        side = n * r
        tip = c - nr_v * r
        wires.append(Part.Wire([Part.Arc(c - side, tip, c + side).toShape()]))
    return r, wires


def _contact_edge(ribbon, points):
    """Side edge of the ribbon that runs along the contact points ``points`` (the one nearest to them)."""
    probe = [Part.Vertex(_fc(points[i])) for i in (0, len(points) // 2, len(points) - 1)]
    edge = min(ribbon.Edges, key=lambda e: sum(v.distToShape(e)[0] for v in probe))
    if not edge.isClosed() and (edge.valueAt(edge.FirstParameter) - edge.valueAt(edge.LastParameter)).Length < 1e-6:
        edge = Part.Edge(edge.Curve, edge.FirstParameter, edge.LastParameter)      # a loop must be one closed edge to cut a face
    return edge


def _on_face(face, point):
    """Point of ``face`` nearest to ``point``."""
    return Part.Vertex(point).distToShape(face)[1][0][1]


def _bridge(face, a, b):
    """Edge from ``a`` to ``b`` lying on ``face`` (a straight segment when the face is flat there)."""
    pts = [a + (b - a) * (i / 6.0) for i in range(7)]
    on = [a] + [_on_face(face, p) for p in pts[1:-1]] + [b]
    if max((p - q).Length for p, q in zip(pts, on)) < 1e-6:
        return Part.makeLine(a, b)
    curve = Part.BSplineCurve()
    curve.interpolate(on)
    return curve.toShape()


def _strip_pieces(support, other_support, contact, mine):
    """Pieces of ``support`` cut along the closed strip between the contact curve and the support intersection.

    Used when the contact curve ends inside the support (the other support is narrower), where the curve alone cannot cut."""
    from HybridOps import _pieces
    inter = support.face.section(other_support.face)
    if not inter.Edges:
        return None, None
    corner = []
    for p in mine:
        q = Part.Vertex(_fc(p)).distToShape(inter)[1][0][1]
        if not corner or (q - corner[-1]).Length > 1e-6:
            corner.append(q)
    if len(corner) < 2:
        return None, None
    curve = Part.BSplineCurve()
    curve.interpolate(corner)
    ends = (contact.valueAt(contact.FirstParameter), contact.valueAt(contact.LastParameter))
    first = _fc(mine[0])
    start, finish = (ends[0], ends[1]) if (ends[0] - first).Length <= (ends[1] - first).Length else (ends[1], ends[0])
    edges = [contact, _bridge(support.face, start, corner[0]), curve.toShape(), _bridge(support.face, finish, corner[-1])]
    wire = Part.Wire(Part.__sortEdges__(edges))
    if not wire.isClosed():
        return None, None
    mid = len(mine) // 2
    inside = (_fc(mine[mid]) + corner[min(mid, len(corner) - 1)]) * 0.5
    return _pieces(support.face, wire), Part.Vertex(inside)


def _trimmed_support(support, ribbon, mine, other, tol, other_support=None):
    """Support face without the strip between its contact curve and the other support (None if it cannot be cut)."""
    from HybridOps import _pieces
    contact = _contact_edge(ribbon, mine)
    pieces = _pieces(support.face, contact)
    probe = None
    if len(pieces) < 2 and other_support is not None:               # the curve stops inside the face: cut round the strip
        pieces, probe = _strip_pieces(support, other_support, contact, mine)
    if not pieces or len(pieces) < 2:
        return None
    if probe is None:
        mid = len(mine) // 2
        p, chord = np.asarray(mine[mid]), np.asarray(other[mid]) - np.asarray(mine[mid])
        n = support.normal(*support.closest_uv(p))
        toward = chord - float(chord @ n) * n                      # in the support plane, towards the other support
        if np.linalg.norm(toward) <= tol:
            return None
        probe = Part.Vertex(_fc(p + 0.5 * toward))
    drop = min(pieces, key=lambda piece: probe.distToShape(piece)[0])
    return [piece for piece in pieces if piece is not drop]


def _trimmed_assembly(spec, ribbon, secs, topdata):
    """Ribbon plus the supports cut along its contact curves (CATIA « Découpe et assemblage »)."""
    from HybridOps import _assemble
    tol = default_tolerance().resolution_length
    first = [np.asarray(s[0]) for s in secs]
    second = [np.asarray(s[2]) for s in secs]
    parts = [ribbon]
    for support, flag, mine, other, counterpart in ((spec["f1"], spec["trim1"], first, second, spec["f2"]),
                                                    (spec["f2"], spec["trim2"], second, first, spec["f1"])):
        if not flag:
            continue
        kept = _trimmed_support(support, ribbon, mine, other, tol, counterpart)
        if kept is None:
            raise AsInputError("AS_RESULT_INVALID", "la courbe de contact ne découpe pas le support", location="Fillet")
        parts.extend(kept)
    if not spec["assemble"]:
        return Part.Compound(parts)
    return _assemble(parts, 5e-3)


def _compute_face_fillet(spec, topdata):
    f1, f2 = spec["f1"], spec["f2"]
    branch = secs = None
    if spec.get("remove") is not None and _parallel_planes(spec):
        r, wires = _tritangent_parallel(spec, spec["count"])
        result = Part.makeLoft(wires, False, False, False)
        closed = False
    else:
        if spec.get("remove") is not None:
            r = _tritangent_radius(spec)
        else:
            r = _chord_radius(spec) if spec.get("chord") else spec["radius"]
        branch, secs = _build_ribbon(spec, r)
        wires = [Part.Wire([Part.Arc(_fc(p1), _fc(m), _fc(p2)).toShape()]) for p1, m, p2, _c in secs]
        result = Part.makeLoft(wires, False, False, bool(branch.closed))
        closed = bool(branch.closed)
    if result.isNull():
        raise AsInputError("AS_RESULT_INVALID", "Filet : surface vide.", location="Fillet")
    for label in spec.get("unapplied", ()):
        topdata.diagnostics.warning("AS_OPTION_NOT_APPLIED", location="Fillet",
                                    message_fr="Congé : « %s » n'est pas appliqué par ce calcul." % label)
    if spec.get("trim1") or spec.get("trim2"):
        try:
            if secs is None:
                raise AsInputError("AS_RESULT_INVALID", "non disponible pour ce type de congé", location="Fillet")
            trimmed = _trimmed_assembly(spec, result, secs, topdata)
            if trimmed is None or trimmed.isNull() or not trimmed.Faces:
                raise AsInputError("AS_RESULT_INVALID", "assemblage vide", location="Fillet")
            result = trimmed
        except Exception as exc:                                       # the ribbon alone is still a valid fillet
            topdata.diagnostics.warning("AS_OPTION_NOT_APPLIED", location="Fillet",
                                        message_fr="Congé : découpe des supports impossible (%s) : ruban seul." % exc)
    npts = len(branch) if branch is not None else len(wires)
    topdata.diagnostics.info("AS_RIBBON_BUILT", location="Fillet", data={"points": npts, "closed": closed},
                             message_fr="Filet ruban : %d points de spine, %d sections." % (npts, len(wires)))
    _journal(topdata, result, "face")
    return result


END_MODES = ["Lisse", "Droite", "Maximum", "Minimum"]
SELECTION_MODES = ["Tangence", "Minimum", "Intersection", "Arêtes"]


def _common_options(obj):
    """Options communes des boîtes de congé CATIA : extrémités, paramètre conique, découpe des rubans, assemblage."""
    _prop(obj, "App::PropertyEnumeration", "Ends", "Extrémités")
    obj.Ends = END_MODES
    obj.Ends = END_MODES[0]
    _prop(obj, "App::PropertyBool", "UseConic", "Paramètre de ratio conique")
    _prop(obj, "App::PropertyFloat", "ConicRatio", "Valeur du ratio conique")
    _prop(obj, "App::PropertyBool", "TrimRibbons", "Découpe des rubans")
    _prop(obj, "App::PropertyBool", "Assemble", "Assemblage")
    obj.UseConic = obj.TrimRibbons = False
    obj.ConicRatio, obj.Assemble = 0.5, True


def _unapplied(obj):
    """Options affichées mais sans effet sur ce calcul, à signaler."""
    out = []
    if str(getattr(obj, "Ends", "Lisse")) != "Lisse":
        out.append("Extrémités « %s »" % obj.Ends)
    if bool(getattr(obj, "UseConic", False)):
        out.append("Paramètre de ratio conique")
    if bool(getattr(obj, "TrimRibbons", False)):
        out.append("Découpe des rubans")
    if str(getattr(obj, "Variation", "Linéaire")) == "Cubique":
        out.append("Variation cubique (le rayon varie linéairement)")
    return out


def _read_edge_fillet(obj):
    if _is_unset(obj.Line1):
        raise AsInputError("AS_INPUT_MISSING", "Line1 non défini.", location="Fillet", data={"field": "Line1"})
    solid = obj.Line1[0].Shape
    if not solid.Solids:
        raise AsInputError("AS_INPUT_INVALID", "Filet d'arêtes : un volume est attendu.", location="Fillet", data={"field": "Line1"})
    ref = obj.Line1
    names = [s for s in (ref[1] if isinstance(ref[1], (list, tuple)) else [ref[1]]) if s]
    edges = [solid.getElement(n) for n in names if n.startswith("Edge")] if names else list(solid.Edges)
    if not edges:
        raise AsInputError("AS_INPUT_MISSING", "Aucune arête à arrondir.", location="Fillet", data={"field": "Line1"})
    r1 = float(obj.Radius)
    r2 = float(obj.EndRadius) if float(getattr(obj, "EndRadius", 0.0)) > 0 else r1
    for name, value in (("Radius", r1), ("EndRadius", r2)):
        if value <= default_tolerance().resolution_length:
            raise AsInputError("AS_INPUT_INVALID", "%s invalide (%g)." % (name, value), location="Fillet", data={"field": name})
    if str(getattr(obj, "SelectionMode", "Tangence")) == "Tangence" and names:        # propagate along tangent continuity
        from WireframeOps import propagate_edges
        picked, seen = [], []
        for e in edges:
            for p in propagate_edges(e, list(solid.Edges), 0.5):
                if not any(p.isSame(q) for q in seen):
                    seen.append(p)
                    picked.append(p)
        edges = picked
    if str(getattr(obj, "RadiusMode", "Rayon")) == "Corde":                  # constant chord: radius from the dihedral turn
        items = [(e, _chord_to_radius(r1, solid, e), _chord_to_radius(r1, solid, e)) for e in edges]
    elif hasattr(obj, "Points"):                                           # variable radius: values imposed at vertices
        anchors = _anchors(obj)
        items = [(e, _radius_at(anchors, e.valueAt(e.FirstParameter), r1), _radius_at(anchors, e.valueAt(e.LastParameter), r1))
                 for e in edges]
    else:
        items = [(e, r1, r2) for e in edges]
    return {"solid": solid, "items": items, "unapplied": _unapplied(obj)}


def _chord_to_radius(chord, solid, edge):
    """Radius of the rolling ball whose arc chord is ``chord`` along ``edge`` (turn angle taken at the edge middle)."""
    mid = edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))
    faces = solid.ancestorsOfType(edge, Part.Face)
    if len(faces) < 2:
        raise AsInputError("AS_INPUT_INVALID", "Congé à corde : l'arête doit séparer deux faces.", location="Fillet")
    normals = [f.normalAt(*f.Surface.parameter(mid)) for f in faces[:2]]
    turn = math.acos(max(-1.0, min(1.0, normals[0].dot(normals[1]))))
    if math.sin(0.5 * turn) < 1e-6:
        raise AsInputError("AS_INPUT_INVALID", "Congé à corde : les deux faces sont tangentes le long de l'arête.", location="Fillet")
    return chord / (2.0 * math.sin(0.5 * turn))


def _anchors(obj):
    """(point, radius) pairs of the variable-radius fillet."""
    refs, values = list(obj.Points or []), [float(v) for v in obj.Values]
    out = []
    for (target, subs), value in zip(refs, values):
        names = [s for s in (subs if isinstance(subs, (list, tuple)) else [subs]) if s]
        v = target.Shape.getElement(names[0]) if names else target.Shape
        if not v.Vertexes:
            raise AsInputError("AS_INPUT_INVALID", "Congé de rayon variable : un sommet est attendu pour chaque valeur.",
                               location="Fillet", data={"field": "Points"})
        if value <= default_tolerance().resolution_length:
            raise AsInputError("AS_INPUT_INVALID", "Rayon invalide (%g)." % value, location="Fillet", data={"field": "Values"})
        out.append((v.Vertexes[0].Point, value))
    return out


def _radius_at(anchors, point, default):
    """Inverse-distance-squared weighting of the imposed radii at ``point``; ``default`` without any."""
    if not anchors:
        return default
    num = den = 0.0
    for p, value in anchors:
        d2 = (p - point).Length ** 2
        if d2 < 1e-12:
            return value
        num, den = num + value / d2, den + 1.0 / d2
    return num / den


def _relocate(shape, edge):
    """Edge of ``shape`` carrying the middle of ``edge`` (the shape changed after a previous fillet group)."""
    mid = Part.Vertex(edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter)))
    best = min(shape.Edges, key=lambda e: mid.distToShape(e)[0])
    if mid.distToShape(best)[0] > 1e-4:
        raise AsInputError("AS_RESULT_INVALID", "Congé : une arête a disparu après un premier congé.", location="Fillet")
    return best


def _apply_fillets(solid, items):
    """Fillets with one radius pair per edge: edges sharing a pair are filleted together, groups one after the other."""
    groups = {}
    for edge, a, b in items:
        groups.setdefault((round(a, 9), round(b, 9)), []).append(edge)
    shape = solid
    for n, ((a, b), edges) in enumerate(groups.items()):
        if n:
            edges = [_relocate(shape, e) for e in edges]
        shape = shape.makeFillet(a, edges) if abs(a - b) < 1e-12 else shape.makeFillet(a, b, edges)
    return shape


def _compute_edge_fillet(spec, topdata):
    try:
        result = _apply_fillets(spec["solid"], spec["items"])
    except Part.OCCError as exc:
        raise AsInputError("AS_RESULT_INVALID",
                           "Filet impossible (%s) : rayon trop grand pour la géométrie ?" % exc, location="Fillet",
                           data={"radius": spec["items"][0][1]}) from exc
    if not result.isValid() or not result.Solids or result.Volume <= 0.0:
        raise AsInputError("AS_RESULT_INVALID",
                           "Filet d'arêtes : résultat invalide (rayon %.4g mm trop grand pour la géométrie ?)." % spec["items"][0][1],
                           location="Fillet", data={"radius": spec["items"][0][1]})
    for label in spec.get("unapplied", ()):
        topdata.diagnostics.warning("AS_OPTION_NOT_APPLIED", location="Fillet",
                                    message_fr="Congé : « %s » n'est pas appliqué par ce calcul." % label)
    _journal(topdata, result, "face")
    return result


ShapeFilletProxy = _proxy("AdvancedShapeFillet", "ShapeFillet", ("Face", "Shell", "Compound"), _read_face_fillet, _compute_face_fillet)
FaceFilletProxy = _proxy("AdvancedFaceFillet", "FaceFillet", ("Face", "Shell", "Compound"), _read_face_fillet, _compute_face_fillet)
EdgeFilletProxy = _proxy("AdvancedEdgeFillet", "EdgeFillet", ("Solid", "Compound", "CompSolid"), _read_edge_fillet, _compute_edge_fillet)


def make_face_fillet_object(doc, name="AdvancedFaceFillet"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Face1", "Première face de support")
    _prop(obj, "App::PropertyLinkSub", "Face2", "Seconde face de support")
    _prop(obj, "App::PropertyFloat", "Radius", "Rayon du filet (mm)")
    _prop(obj, "App::PropertyBool", "Flip1", "Bille du côté opposé à la normale de la face 1")
    _prop(obj, "App::PropertyBool", "Flip2", "Bille du côté opposé à la normale de la face 2")
    _prop(obj, "App::PropertyBool", "UseHelpPoint", "Choisir la solution la plus proche du point d'aide")
    _prop(obj, "App::PropertyVector", "HelpPoint", "Point d'aide (départage les solutions)")
    _prop(obj, "App::PropertyInteger", "Sections", "Nombre de sections du ruban")
    obj.Radius, obj.Flip1, obj.Flip2, obj.UseHelpPoint, obj.Sections = 5.0, False, False, False, 40
    _common_options(obj)
    ensure_result_properties(obj)
    FaceFilletProxy(obj)
    obj.Document.recompute()
    return obj


def make_edge_fillet_object(doc, name="AdvancedEdgeFillet"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Line1", "Volume et arêtes (sans arête : toutes)")
    _prop(obj, "App::PropertyFloat", "Radius", "Rayon (mm), ou rayon de départ")
    _prop(obj, "App::PropertyFloat", "EndRadius", "Rayon d'arrivée (mm, 0 = rayon constant)")
    obj.Radius, obj.EndRadius = 2.0, 0.0
    _common_options(obj)
    _prop(obj, "App::PropertyEnumeration", "SelectionMode", "Mode de sélection")
    obj.SelectionMode = SELECTION_MODES
    obj.SelectionMode = SELECTION_MODES[0]
    ensure_result_properties(obj)
    EdgeFilletProxy(obj)
    obj.Document.recompute()
    return obj


def make_shape_fillet_object(doc, name="AdvancedShapeFillet"):
    """Congé de raccordement bitangent : rayon ou corde, supports 1 et 2, découpe et assemblage."""
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Face1", "Support 1")
    _prop(obj, "App::PropertyLinkSub", "Face2", "Support 2")
    _prop(obj, "App::PropertyEnumeration", "RadiusMode", "Rayon ou longueur de corde")
    obj.RadiusMode = ["Rayon", "Corde"]
    obj.RadiusMode = "Rayon"
    _prop(obj, "App::PropertyFloat", "Radius", "Rayon du congé (mm)")
    _prop(obj, "App::PropertyFloat", "Chord", "Longueur de corde (mm)")
    _prop(obj, "App::PropertyBool", "Flip1", "Bille du côté opposé à la normale du support 1")
    _prop(obj, "App::PropertyBool", "Flip2", "Bille du côté opposé à la normale du support 2")
    _prop(obj, "App::PropertyBool", "UseHelpPoint", "Choisir la solution la plus proche du point d'aide")
    _prop(obj, "App::PropertyVector", "HelpPoint", "Point d'aide (départage les solutions)")
    _prop(obj, "App::PropertyInteger", "Sections", "Nombre de sections du ruban")
    _prop(obj, "App::PropertyBool", "TrimSupport1", "Découpe et assemblage du support 1")
    _prop(obj, "App::PropertyBool", "TrimSupport2", "Découpe et assemblage du support 2")
    obj.Radius, obj.Chord, obj.Flip1, obj.Flip2, obj.UseHelpPoint, obj.Sections = 5.0, 5.0, False, False, False, 40
    obj.TrimSupport1 = obj.TrimSupport2 = True
    _common_options(obj)
    ensure_result_properties(obj)
    ShapeFilletProxy(obj)
    obj.Document.recompute()
    return obj


def _edge_fillet_base(doc, name):
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Line1", "Volume et arêtes (sans arête : toutes)")
    _prop(obj, "App::PropertyFloat", "Radius", "Rayon (mm)")
    obj.Radius = 2.0
    _common_options(obj)
    _prop(obj, "App::PropertyEnumeration", "SelectionMode", "Mode de sélection")
    obj.SelectionMode = SELECTION_MODES
    obj.SelectionMode = SELECTION_MODES[0]
    return obj


def make_variable_fillet_object(doc, name="AdvancedVariableFillet"):
    """Congé de rayon variable : rayons imposés en des sommets, répartis par pondération inverse des distances."""
    if doc is None:
        return None
    obj = _edge_fillet_base(doc, name)
    _prop(obj, "App::PropertyLinkSubList", "Points", "Sommets où le rayon est imposé")
    _prop(obj, "App::PropertyFloatList", "Values", "Rayon à chaque sommet (mm)")
    _prop(obj, "App::PropertyEnumeration", "Variation", "Variation du rayon")
    obj.Variation = ["Cubique", "Linéaire"]
    obj.Variation = "Cubique"
    obj.Points, obj.Values = [], []
    ensure_result_properties(obj)
    EdgeFilletProxy(obj)
    obj.Document.recompute()
    return obj


def make_chord_fillet_object(doc, name="AdvancedChordFillet"):
    """Congé à longueur de corde constante : le rayon suit l'angle dièdre de chaque arête."""
    if doc is None:
        return None
    obj = _edge_fillet_base(doc, name)
    _prop(obj, "App::PropertyEnumeration", "RadiusMode", "Rayon ou longueur de corde")
    obj.RadiusMode = ["Rayon", "Corde"]
    obj.RadiusMode = "Corde"
    ensure_result_properties(obj)
    EdgeFilletProxy(obj)
    obj.Document.recompute()
    return obj


def make_tritangent_fillet_object(doc, name="AdvancedTritangentFillet"):
    """Congé tritangent : la bille touche les deux faces à utiliser et la face à retirer (son rayon en découle)."""
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "Face1", "Première face à utiliser")
    _prop(obj, "App::PropertyLinkSub", "Face2", "Seconde face à utiliser")
    _prop(obj, "App::PropertyLinkSub", "RemoveFace", "Face à retirer")
    _prop(obj, "App::PropertyBool", "Flip1", "Bille du côté opposé à la normale de la face 1")
    _prop(obj, "App::PropertyBool", "Flip2", "Bille du côté opposé à la normale de la face 2")
    _prop(obj, "App::PropertyBool", "UseHelpPoint", "Choisir la solution la plus proche du point d'aide")
    _prop(obj, "App::PropertyVector", "HelpPoint", "Point d'aide (départage les solutions)")
    _prop(obj, "App::PropertyInteger", "Sections", "Nombre de sections du ruban")
    obj.Flip1, obj.Flip2, obj.UseHelpPoint, obj.Sections = False, False, False, 40
    _common_options(obj)
    ensure_result_properties(obj)
    ShapeFilletProxy(obj)
    obj.Document.recompute()
    return obj
