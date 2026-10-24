# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Raccord d'arête (NX « Match Edge »)

Modifie une surface B-spline pour que l'un de ses bords s'accorde à une cible (arête, face ou courbe) en continuité
G0 (position), G1 (plan tangent) ou G2 (courbure normale transversale). Seules les rangées de pôles voisines du bord changent :

  G0 : la rangée de pôles du bord est réajustée (moindres carrés) sur la courbe cible ; avec « correspondance exacte »
       des nœuds sont insérés dans le sens du bord jusqu'à l'écart cible ;
  G1 : la 2e rangée est ramenée dans le plan tangent de la cible (direction transversale sortante) ;
  G2 : la 3e rangée est résolue pour que la courbure normale transversale soit celle de la cible (même plan tangent).

Le résultat annonce les écarts réellement obtenus (G0 en mm, G1 en degrés, G2 en 1/mm) : le raccord G1/G2 est exact aux
pôles et approché entre eux (exact sur une cible plane ou cylindrique de même sens).
"""

import math

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from advanced_surface_core.tolerance import default_tolerance
from WireframeFeatures import _is_unset, _journal, _prop, _v
from WireframeCurves import _proxy
from HybridOps import _shape

TARGET_TYPES = ["Arête", "Face", "Courbe"]
LEVELS = ["G0", "G1", "G2"]
FLOW = ["Aucun", "Perpendiculaire", "Iso U", "Iso V"]
LOCKS = ["Aucun", "G0", "G1", "G2"]
_EXACT_TOL = 1e-3


def _fc(a):
    return App.Vector(float(a[0]), float(a[1]), float(a[2]))


# ---------------------------------------------------------------------------
# B-spline helpers
# ---------------------------------------------------------------------------

def _basis_curves(degree, knots, mults, count, first=None):
    """Scalar curves (x component) whose value is the basis function N_k of the given knot vector (k < ``first`` if given)."""
    curves = []
    for k in range(count if first is None else min(first, count)):
        poles = [App.Vector(1.0 if j == k else 0.0, 0, 0) for j in range(count)]
        c = Part.BSplineCurve()
        c.buildFromPolesMultsKnots(poles, list(mults), list(knots), False, degree)
        curves.append(c)
    return curves


def _end_coefficients(degree, knots, mults, count):
    """c1[k], c2[k] : first and second derivative at the start of the curve with pole k, as linear forms in the poles."""
    curves = _basis_curves(degree, knots, mults, count, first=4)
    t0 = knots[0]
    c0 = np.array([c.value(t0).x for c in curves])
    c1 = np.array([c.getD1(t0)[1].x for c in curves])
    c2 = np.array([c.getD2(t0)[2].x for c in curves])
    return c0, c1, c2


def _greville(degree, knots, mults, count):
    flat = []
    for k, m in zip(knots, mults):
        flat.extend([k] * m)
    return np.array([sum(flat[i + 1:i + degree + 1]) / degree for i in range(count)])


class _Oriented:
    """The surface seen with the edited boundary as the row ``j = 0`` (``i`` runs along the edge, ``j`` away from it)."""

    def __init__(self, surf, code):
        self.code = code                       # 'v0', 'v1', 'u0', 'u1'
        poles = np.array([[[p.x, p.y, p.z] for p in row] for row in surf.getPoles()])
        uk, um, vk, vm = list(surf.getUKnots()), list(surf.getUMultiplicities()), list(surf.getVKnots()), list(surf.getVMultiplicities())
        ud, vd = surf.UDegree, surf.VDegree
        if code in ("u0", "u1"):               # cross direction is U
            poles = poles.transpose(1, 0, 2)
            (self.ak, self.am, self.ad), (self.ck, self.cm, self.cd) = (vk, vm, vd), (uk, um, ud)
        else:
            (self.ak, self.am, self.ad), (self.ck, self.cm, self.cd) = (uk, um, ud), (vk, vm, vd)
        self.reversed = code in ("v1", "u1")
        if self.reversed:
            poles = poles[:, ::-1, :]
            lo, hi = self.ck[0], self.ck[-1]
            self.ck = [lo + hi - k for k in reversed(self.ck)]
            self.cm = list(reversed(self.cm))
        self.P = poles.copy()

    def to_surface(self, surf):
        """Write the oriented poles back into a copy of ``surf``."""
        P = self.P[:, ::-1, :] if self.reversed else self.P
        if self.code in ("u0", "u1"):
            P = P.transpose(1, 0, 2)
        out = surf.copy() if hasattr(surf, "copy") else surf
        for i in range(P.shape[0]):
            for j in range(P.shape[1]):
                out.setPole(i + 1, j + 1, _fc(P[i, j]))
        return out


def _edge_code(surf, edit_edge):
    """Which of the four parametric boundaries the edited edge lies on."""
    u0, u1, v0, v1 = surf.bounds()
    mid = Part.Vertex(edit_edge.valueAt(0.5 * (edit_edge.FirstParameter + edit_edge.LastParameter)))
    best = None
    for code, iso in (("v0", surf.vIso(v0)), ("v1", surf.vIso(v1)), ("u0", surf.uIso(u0)), ("u1", surf.uIso(u1))):
        dist = mid.distToShape(iso.toShape())[0]
        if best is None or dist < best[0]:
            best = (dist, code)
    if best[0] > 1e-3 * max(1.0, edit_edge.Length):
        raise AsInputError("AS_INPUT_INVALID", "Raccord d'arête : l'arête choisie n'est pas un bord de la surface.",
                           location="MatchEdge", data={"field": "EditEdge"})
    return best[1]


# ---------------------------------------------------------------------------
# Target
# ---------------------------------------------------------------------------

class _Target:
    """Target edge (curve to meet) and, when known, the face it belongs to (tangent plane, curvature).

    ``edit_point`` is a point of the edited edge : when the target edge is not a boundary of its face (a seam, or an interior
    curve) the outward side is the side where the edited surface lies."""

    def __init__(self, edge, face, edit_point=None):
        self.edge, self.face = edge, face
        self.surf = face.Surface if face is not None else None
        self._sign = None
        self._edit_point = edit_point

    def closest(self, point):
        dist, pairs, _info = Part.Vertex(_fc(point)).distToShape(self.edge)
        return _v(pairs[0][1])

    def _tangent_normal(self, q):
        u, v = self.surf.parameter(q)
        n = _v(self.surf.normal(u, v))
        try:
            t = _v(self.edge.tangentAt(self.edge.Curve.parameter(q)))
        except Exception:
            return None
        norm = np.linalg.norm(t)
        return None if norm < 1e-12 else (t / norm, n, u, v)

    def _outward_sign(self):
        """+1 when ``tangent x normal`` points away from the target face, -1 otherwise (decided once, at the edge middle)."""
        if self._sign is not None:
            return self._sign
        mid = self.edge.valueAt(0.5 * (self.edge.FirstParameter + self.edge.LastParameter))
        tn = self._tangent_normal(mid)
        self._sign = 1.0
        if tn is None:
            return self._sign
        t, n, _u, _v_ = tn
        d0 = np.cross(t, n)
        boundary = any(e.isSame(self.edge) and not e.isSeam(self.face) for e in self.face.Edges)
        if boundary:
            diag = max(self.face.BoundBox.DiagonalLength, 1e-6)
            u, v = self.surf.parameter(mid + _fc(d0) * (0.01 * diag))
            u0, u1, v0, v1 = self.face.ParameterRange
            eps = 1e-9 * max(1.0, abs(u1 - u0), abs(v1 - v0))
            inside = u0 - eps <= u <= u1 + eps and v0 - eps <= v <= v1 + eps
            self._sign = -1.0 if inside else 1.0
        elif self._edit_point is not None:
            self._sign = 1.0 if float(np.dot(d0, np.asarray(self._edit_point, float) - _v(mid))) >= 0.0 else -1.0
        return self._sign

    def frame(self, point, hint=None):
        """(n, d, kappa) at the target point nearest to ``point`` : surface normal, outward transverse direction, and the signed
        normal curvature along that direction. None without a face."""
        if self.surf is None:
            return None
        q = _fc(self.closest(point))
        tn = self._tangent_normal(q)
        if tn is None:
            return None
        t, n, u, v = tn
        d = np.cross(t, n) * self._outward_sign()
        norm = np.linalg.norm(d)
        if norm < 1e-12:
            return None
        d /= norm
        try:
            kmax, kmin = self.surf.curvature(u, v, "Max"), self.surf.curvature(u, v, "Min")
            dmax, _dmin = self.surf.curvatureDirections(u, v)
            cos2 = float(np.dot(d, _v(dmax))) ** 2 / max(float(np.dot(_v(dmax), _v(dmax))), 1e-30)
            kappa = kmax * cos2 + kmin * (1.0 - cos2)
        except Exception:
            kappa = 0.0
        return n, d, kappa


# ---------------------------------------------------------------------------
# Matching
# ---------------------------------------------------------------------------

def _fit_row(o, target, spec, count):
    """Row 0 of the poles refitted on the target curve (least squares on samples, end poles weighted)."""
    n = o.P.shape[0]
    a, b = o.ak[0], o.ak[-1]
    samples = np.linspace(a, b, max(60, 6 * n))
    basis = _basis_curves(o.ad, o.ak, o.am, n)
    N = np.array([[c.value(float(s)).x for c in basis] for s in samples])
    current = N @ o.P[:, 0, :]
    if spec["end_to_end"]:
        edge = target.edge
        total = edge.Length
        pts = []
        first = _fc(current[0])
        start = edge.valueAt(edge.FirstParameter)
        flip = (first - start).Length > (first - edge.valueAt(edge.LastParameter)).Length
        for s in np.linspace(0.0, 1.0, len(samples)):
            length = (1.0 - s if flip else s) * total
            pts.append(_v(edge.valueAt(edge.getParameterByLength(length))))
        T = np.array(pts)
    else:
        T = np.array([target.closest(p) for p in current])
    w = np.ones(len(samples))
    w[0] = w[-1] = 100.0
    X, *_ = np.linalg.lstsq(N * w[:, None], T * w[:, None], rcond=None)
    deviation = float(np.max(np.linalg.norm(N @ X - T, axis=1)))
    return X, deviation


def _match(surf, edit_edge, target, spec):
    """(new surface, report) after matching the boundary of ``surf`` that carries ``edit_edge``."""
    code = _edge_code(surf, edit_edge)
    level = LEVELS.index(spec["level"])
    work = surf.copy() if hasattr(surf, "copy") else surf
    for round_ in range(5):
        o = _Oriented(work, code)
        n_across = o.P.shape[1]
        if level >= 1 and n_across < 3 or level >= 2 and n_across < 4:
            raise AsInputError("AS_INPUT_INVALID", "Raccord d'arête : la surface a trop peu de rangées de pôles pour %s." % spec["level"],
                               location="MatchEdge")
        X, dev = _fit_row(o, target, spec, n_across)
        if dev <= _EXACT_TOL or not spec["exact"] or round_ == 4:
            break
        # exact : refine the knots along the edge where the fit is worst, then start again from the refined surface
        a, b = o.ak[0], o.ak[-1]
        spans = sorted(set(o.ak))
        gaps = sorted(zip(np.diff(spans), spans[:-1]), reverse=True)[:max(1, len(spans) // 2)]
        for width, left in gaps:
            mid = float(left + 0.5 * width)
            (work.insertUKnot if code in ("v0", "v1") else work.insertVKnot)(mid, 1, 1e-9)
    o.P[:, 0, :] = X
    greville = _greville(o.ad, o.ak, o.am, o.P.shape[0])
    row0 = o.P[:, 0, :]
    basis = _basis_curves(o.ad, o.ak, o.am, o.P.shape[0])
    boundary = lambda s: np.array([c.value(float(s)).x for c in basis]) @ row0                   # noqa: E731
    c0, c1, c2 = _end_coefficients(o.cd, o.ck, o.cm, o.P.shape[1])
    warned = None
    if level >= 1:
        if target.surf is None:
            warned = "G1/G2 demandé sans face cible : seule la position (G0) est raccordée."
        else:
            for i in range(o.P.shape[0]):
                p0 = row0[i]
                frame = target.frame(p0, o.P[i, 1] if o.P.shape[1] > 1 else p0)
                if frame is None:
                    continue
                nvec, dvec, kappa = frame
                w = o.P[i, 1] - o.P[i, 0] if False else o.P[i, 1] - p0
                length = max(float(np.linalg.norm(w)), 1e-6)
                w = w - nvec * float(np.dot(w, nvec))                                           # into the tangent plane
                if float(np.dot(w, dvec)) <= 0.0:                                               # leave the target, not enter it
                    w = w - 2.0 * dvec * float(np.dot(w, dvec))
                if np.linalg.norm(w) < 1e-9:
                    w = dvec * length
                w *= length / max(float(np.linalg.norm(w)), 1e-12)
                p1 = p0 + w
                o.P[i, 1] = p1
                if level >= 2:
                    sv = c1[1] * (p1 - p0)                       # S_v at the boundary (poles 0 and 1 only, clamped knots)
                    svv_now = c0[0] * 0 + c2[0] * p0 + c2[1] * p1 + c2[2] * o.P[i, 2]
                    tangential = svv_now - nvec * float(np.dot(svv_now, nvec))
                    wanted = tangential + nvec * (kappa * float(np.dot(sv, sv)))
                    if abs(c2[2]) > 1e-12:
                        o.P[i, 2] = (wanted - c2[0] * p0 - c2[1] * p1) / c2[2]
    new = o.to_surface(work)
    report = _report(new, o, code, target, spec, boundary_fn=None, warned=warned)
    return new, report


def _report(surf, o, code, target, spec, boundary_fn, warned):
    """Measured deviations along the matched boundary."""
    u0, u1, v0, v1 = surf.bounds()
    iso = {"v0": surf.vIso(v0), "v1": surf.vIso(v1), "u0": surf.uIso(u0), "u1": surf.uIso(u1)}[code]
    first, last = iso.FirstParameter, iso.LastParameter
    g0 = g1 = g2 = 0.0
    for t in np.linspace(first, last, 41):
        p = iso.value(float(t))
        q = _fc(target.closest(_v(p)))
        g0 = max(g0, (p - q).Length)
        if spec["level"] != "G0" and target.surf is not None:
            fr = target.frame(_v(p), _v(p))
            if fr is not None:
                nvec, dvec, kappa = fr
                u, v = surf.parameter(p)
                ns = _v(surf.normal(u, v))
                g1 = max(g1, math.degrees(math.acos(min(1.0, abs(float(np.dot(ns, nvec)))))))
                try:
                    kmax, kmin = surf.curvature(u, v, "Max"), surf.curvature(u, v, "Min")
                    dmax, _ = surf.curvatureDirections(u, v)
                    cos2 = float(np.dot(dvec, _v(dmax))) ** 2 / max(float(np.dot(_v(dmax), _v(dmax))), 1e-30)
                    ke = kmax * cos2 + kmin * (1 - cos2)
                    g2 = max(g2, abs(abs(ke) - abs(kappa)))
                except Exception:
                    pass
    return {"g0": g0, "g1": g1, "g2": g2, "warned": warned}


# ---------------------------------------------------------------------------
# Feature
# ---------------------------------------------------------------------------

def _read(obj):
    if _is_unset(getattr(obj, "EditEdge", None)):
        raise AsInputError("AS_INPUT_MISSING", "Arête à modifier non définie.", location="MatchEdge", data={"field": "EditEdge"})
    if _is_unset(getattr(obj, "Target", None)):
        raise AsInputError("AS_INPUT_MISSING", "Cible non définie.", location="MatchEdge", data={"field": "Target"})
    edge = _shape(obj, "EditEdge")
    if edge.ShapeType != "Edge":
        raise AsInputError("AS_INPUT_INVALID", "Arête à modifier : une arête d'une face est attendue.", location="MatchEdge",
                           data={"field": "EditEdge"})
    ref = obj.EditEdge
    parent = ref[0].Shape
    faces = parent.ancestorsOfType(edge, Part.Face) if parent.Faces else []
    if not faces:
        raise AsInputError("AS_INPUT_INVALID", "Arête à modifier : elle doit appartenir à une face.", location="MatchEdge",
                           data={"field": "EditEdge"})
    kind = str(obj.TargetType)
    tshape = _shape(obj, "Target")
    tface = None
    if kind == "Courbe":
        if not tshape.Edges:
            raise AsInputError("AS_INPUT_INVALID", "Cible : une courbe est attendue.", location="MatchEdge", data={"field": "Target"})
        tedge = tshape.Edges[0] if len(tshape.Edges) == 1 else Part.Wire(tshape.Edges)
        tedge = tedge if tedge.ShapeType == "Edge" else tshape.Edges[0]
    elif kind == "Face":
        if not tshape.Faces:
            raise AsInputError("AS_INPUT_INVALID", "Cible : une face est attendue.", location="MatchEdge", data={"field": "Target"})
        tface = tshape.Faces[0]
        mid = Part.Vertex(edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter)))
        tedge = min(tface.Edges, key=lambda e: mid.distToShape(e)[0])
    else:                                                               # edge of a face
        if tshape.ShapeType != "Edge":
            raise AsInputError("AS_INPUT_INVALID", "Cible : une arête est attendue.", location="MatchEdge", data={"field": "Target"})
        tedge = tshape
        tparent = obj.Target[0].Shape
        owners = tparent.ancestorsOfType(tshape, Part.Face) if tparent.Faces else []
        tface = owners[0] if owners else None
    if tface is not None and tface.isSame(faces[0]):
        raise AsInputError("AS_INPUT_INVALID", "La cible est la face à modifier.", location="MatchEdge", data={"field": "Target"})
    unapplied = []
    for name, label in (("FlowStart", "Contrôle du flux (début)"), ("FlowEnd", "Contrôle du flux (fin)"), ("OppositeLock", "Verrouillage du côté opposé")):
        if str(getattr(obj, name, "Aucun")) != "Aucun":
            unapplied.append(label)
    edit_mid = _v(edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter)))
    return {"face": faces[0], "edge": edge, "target": _Target(tedge, tface, edit_mid),
            "level": str(obj.Level), "exact": bool(obj.Exact), "end_to_end": bool(obj.EndToEnd), "unapplied": unapplied}


def _compute(spec, topdata):
    face = spec["face"]
    nurbs = face.toNurbs().Faces[0]
    surf = nurbs.Surface
    if surf.isUPeriodic() or surf.isVPeriodic():
        raise AsInputError("AS_UNSUPPORTED_SUPPORT", "Raccord d'arête : les surfaces périodiques ne sont pas gérées.", location="MatchEdge")
    new, report = _match(surf, spec["edge"], spec["target"], spec)
    for label in spec["unapplied"]:
        topdata.diagnostics.warning("AS_OPTION_NOT_APPLIED", location="MatchEdge",
                                    message_fr="Raccord d'arête : « %s » n'est pas appliqué par ce calcul." % label)
    if report["warned"]:
        topdata.diagnostics.warning("AS_OPTION_NOT_APPLIED", location="MatchEdge", message_fr="Raccord d'arête : " + report["warned"])
    u0, u1, v0, v1 = nurbs.ParameterRange
    result = new.toShape(u0, u1, v0, v1)
    topdata.diagnostics.info("AS_MATCH_REPORT", location="MatchEdge", data=report,
                             message_fr="Raccord d'arête %s : écart G0 %.3g mm, angle G1 %.3g°, écart de courbure G2 %.3g /mm."
                                        % (spec["level"], report["g0"], report["g1"], report["g2"]))
    _journal(topdata, result, "face")
    return result


MatchEdgeProxy = _proxy("AdvancedMatchEdge", "MatchEdge", ("Face", "Shell"), _read, _compute)


def make_match_edge_object(doc, name="AdvancedMatchEdge"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSub", "EditEdge", "Arête de la surface à modifier")
    _prop(obj, "App::PropertyEnumeration", "TargetType", "Type de cible")
    obj.TargetType = TARGET_TYPES
    obj.TargetType = TARGET_TYPES[0]
    _prop(obj, "App::PropertyLinkSub", "Target", "Arête, face ou courbe à rejoindre")
    _prop(obj, "App::PropertyEnumeration", "Level", "Continuité")
    obj.Level = LEVELS
    obj.Level = "G1"
    _prop(obj, "App::PropertyBool", "Exact", "Correspondance exacte (insertion de nœuds)")
    _prop(obj, "App::PropertyBool", "EndToEnd", "Bout à bout (correspondance par abscisse curviligne)")
    for pname, text in (("FlowStart", "Contrôle du flux au début"), ("FlowEnd", "Contrôle du flux à la fin")):
        _prop(obj, "App::PropertyEnumeration", pname, text)
        setattr(obj, pname, FLOW)
        setattr(obj, pname, FLOW[0])
    _prop(obj, "App::PropertyEnumeration", "OppositeLock", "Verrouillage du côté opposé")
    obj.OppositeLock = LOCKS
    obj.OppositeLock = LOCKS[0]
    obj.Exact = obj.EndToEnd = False
    ensure_result_properties(obj)
    MatchEdgeProxy(obj)
    obj.Document.recompute()
    return obj
