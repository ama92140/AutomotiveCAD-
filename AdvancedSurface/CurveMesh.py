# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Surface par maillage de courbes (NX « Through Curve Mesh »)

Deux familles de courbes (primaires et transversales) qui se coupent forment un maillage ; la surface passe par toutes les
courbes. Construction : surface de Gordon S = S_P + S_C - S_PC où S_P interpole les courbes primaires, S_C les transversales
et S_PC les points d'intersection. Les courbes sont recalées pour que leurs intersections tombent aux mêmes paramètres
(correspondance monotone par morceaux), puis la grille évaluée est approchée par une B-spline.

Les continuités tangente et courbure aux quatre côtés (contraintes sur des faces) ne sont pas appliquées : seule la position (G0)
est imposée, et l'avertissement ``AS_OPTION_NOT_APPLIED`` le signale.
"""

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from WireframeFeatures import _journal, _prop
from WireframeCurves import _proxy
from HybridOps import _shapes

CONTINUITY = ["G0 (Position)", "G1 (Tangence)", "G2 (Courbure)"]
_SAMPLES = 1500
_GRID = 41


def _fc(a):
    return App.Vector(float(a[0]), float(a[1]), float(a[2]))


class _Curve:
    """A curve sampled by arc length ; ``s`` in [0, 1] is the normalized arc length."""

    def __init__(self, shape, name):
        edges = shape.Edges
        if not edges:
            raise AsInputError("AS_INPUT_INVALID", "%s : une courbe est attendue." % name, location="CurveMesh", data={"field": name})
        wire = shape if shape.ShapeType == "Wire" else (Part.Wire(edges) if len(edges) == 1 else Part.Wire(Part.__sortEdges__(edges)))
        self.shape = wire
        self.pts = np.array([[p.x, p.y, p.z] for p in wire.discretize(_SAMPLES)])
        seg = np.linalg.norm(np.diff(self.pts, axis=0), axis=1)
        self.s = np.concatenate([[0.0], np.cumsum(seg)])
        self.length = float(self.s[-1])
        self.s /= self.length

    def at(self, s):
        s = np.asarray(s, float)
        return np.stack([np.interp(s, self.s, self.pts[:, k]) for k in range(3)], axis=-1)

    def locate(self, point):
        """Normalized arc length of the sample nearest to ``point``, refined on the neighbouring segments."""
        d = np.linalg.norm(self.pts - np.asarray(point, float), axis=1)
        k = int(np.argmin(d))
        best = (d[k], float(self.s[k]))
        for a, b in ((max(k - 1, 0), k), (k, min(k + 1, len(self.pts) - 1))):
            if a == b:
                continue
            v = self.pts[b] - self.pts[a]
            t = float(np.clip(np.dot(np.asarray(point) - self.pts[a], v) / max(float(np.dot(v, v)), 1e-30), 0.0, 1.0))
            dist = float(np.linalg.norm(self.pts[a] + t * v - point))
            if dist < best[0]:
                best = (dist, float(self.s[a] + t * (self.s[b] - self.s[a])))
        return best[1]

    def reversed(self):
        out = object.__new__(_Curve)
        out.shape, out.length = self.shape, self.length
        out.pts = self.pts[::-1].copy()
        out.s = 1.0 - self.s[::-1]
        return out


def _pchip(x, y):
    """Monotone piecewise-cubic interpolation (Fritsch-Carlson) through increasing ``x`` : returns a function of arrays."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    h, delta = np.diff(x), np.diff(y) / np.diff(x)
    m = np.zeros(len(x))
    if len(x) == 2:
        m[:] = delta[0]
    else:
        for k in range(1, len(x) - 1):
            if delta[k - 1] * delta[k] > 0:
                w1, w2 = 2 * h[k] + h[k - 1], h[k] + 2 * h[k - 1]
                m[k] = (w1 + w2) / (w1 / delta[k - 1] + w2 / delta[k])
        m[0], m[-1] = delta[0], delta[-1]

    def f(t):
        t = np.clip(np.asarray(t, float), x[0], x[-1])
        k = np.clip(np.searchsorted(x, t, side="right") - 1, 0, len(x) - 2)
        u = (t - x[k]) / h[k]
        h00, h10, h01, h11 = 2 * u**3 - 3 * u**2 + 1, u**3 - 2 * u**2 + u, -2 * u**3 + 3 * u**2, u**3 - u**2
        return h00 * y[k] + h10 * h[k] * m[k] + h01 * y[k + 1] + h11 * h[k] * m[k + 1]
    return f


def _cardinal(nodes, x):
    """Weights ``W[a][k]`` of the cardinal functions of the natural cubic spline (linear for two nodes) through ``nodes``."""
    nodes, x = np.asarray(nodes, float), np.asarray(x, float)
    n = len(nodes)
    W = np.zeros((len(x), n))
    if n == 2:
        t = (x - nodes[0]) / (nodes[1] - nodes[0])
        W[:, 0], W[:, 1] = 1 - t, t
        return W
    h = np.diff(nodes)
    A = np.zeros((n, n))
    A[0, 0] = A[-1, -1] = 1.0
    for i in range(1, n - 1):
        A[i, i - 1], A[i, i], A[i, i + 1] = h[i - 1], 2 * (h[i - 1] + h[i]), h[i]
    for k in range(n):
        y = np.zeros(n)
        y[k] = 1.0
        rhs = np.zeros(n)
        rhs[1:-1] = 6 * ((y[2:] - y[1:-1]) / h[1:] - (y[1:-1] - y[:-2]) / h[:-1])
        M = np.linalg.solve(A, rhs)
        idx = np.clip(np.searchsorted(nodes, x, side="right") - 1, 0, n - 2)
        a, b = nodes[idx + 1] - x, x - nodes[idx]
        W[:, k] = (M[idx] * a**3 + M[idx + 1] * b**3) / (6 * h[idx]) + (y[idx] / h[idx] - M[idx] * h[idx] / 6) * a \
            + (y[idx + 1] / h[idx] - M[idx + 1] * h[idx] / 6) * b
    return W


def _intersections(prim, cross, tol):
    """Intersection points ``Q[i][j]`` and normalized positions ``s[i][j]`` (on prim i), ``t[i][j]`` (on cross j)."""
    m, n = len(prim), len(cross)
    Q, S, T = np.zeros((m, n, 3)), np.zeros((m, n)), np.zeros((m, n))
    for i, p in enumerate(prim):
        for j, c in enumerate(cross):
            dist, pairs, _info = p.shape.distToShape(c.shape)
            if dist > tol:
                raise AsInputError("AS_NO_INTERSECTION",
                                   "Maillage : la courbe primaire %d et la courbe transversale %d ne se coupent pas (écart %.3g mm, "
                                   "tolérance %.3g mm)." % (i + 1, j + 1, dist, tol), location="CurveMesh", data={"i": i, "j": j})
            a, b = np.array([pairs[0][0].x, pairs[0][0].y, pairs[0][0].z]), np.array([pairs[0][1].x, pairs[0][1].y, pairs[0][1].z])
            Q[i, j] = 0.5 * (a + b)
            S[i, j], T[i, j] = p.locate(Q[i, j]), c.locate(Q[i, j])
    return Q, S, T


def gordon_grid(prim, cross, tol):
    """Grid ``G[a][b]`` of the Gordon surface through the two families, and the (u, v) sample values."""
    m, n = len(prim), len(cross)
    Q, S, T = _intersections(prim, cross, tol)
    prim, cross = list(prim), list(cross)
    for i in range(m):                                   # orient every curve along the order of the others
        if S[i, 0] > S[i, -1]:
            prim[i], S[i] = prim[i].reversed(), 1.0 - S[i]
    for j in range(n):
        if T[0, j] > T[-1, j]:
            cross[j], T[:, j] = cross[j].reversed(), 1.0 - T[:, j]
    u, v = S.mean(axis=0), T.mean(axis=1)
    if np.any(np.diff(u) <= 1e-6) or np.any(np.diff(v) <= 1e-6):
        raise AsInputError("AS_INPUT_INVALID", "Maillage : l'ordre des courbes ne correspond pas à leurs intersections "
                           "(inversez ou réordonnez les courbes).", location="CurveMesh")
    uk = np.concatenate([[0.0], u, [1.0]])
    vk = np.concatenate([[0.0], v, [1.0]])
    keep_u = np.concatenate([[True], np.diff(uk) > 1e-9])
    keep_v = np.concatenate([[True], np.diff(vk) > 1e-9])
    ua = np.unique(np.concatenate([np.linspace(0, 1, _GRID), uk]))
    vb = np.unique(np.concatenate([np.linspace(0, 1, _GRID), vk]))
    P = np.zeros((m, len(ua), 3))
    for i in range(m):                                   # primary i re-timed so that its intersections sit at u
        sk = np.concatenate([[0.0], S[i], [1.0]])
        P[i] = prim[i].at(_pchip(uk[keep_u], sk[keep_u])(ua))
    C = np.zeros((n, len(vb), 3))
    for j in range(n):
        tk = np.concatenate([[0.0], T[:, j], [1.0]])
        C[j] = cross[j].at(_pchip(vk[keep_v], tk[keep_v])(vb))
    Wu, Wv = _cardinal(u, ua), _cardinal(v, vb)
    SP = np.einsum("bi,iac->abc", Wv, P)
    SC = np.einsum("aj,jbc->abc", Wu, C)
    SPC = np.einsum("aj,bi,ijc->abc", Wu, Wv, Q)
    return SP + SC - SPC, prim, cross


def _read(obj):
    prim, cross = _shapes(obj, "Primary"), _shapes(obj, "Cross")
    if len(prim) < 2 or len(cross) < 2:
        raise AsInputError("AS_INPUT_MISSING", "Maillage : au moins deux courbes primaires et deux courbes transversales.",
                           location="CurveMesh", data={"field": "Primary" if len(prim) < 2 else "Cross"})
    tol = float(obj.IntersectionTolerance)
    if tol <= 0:
        raise AsInputError("AS_INPUT_INVALID", "Tolérance d'intersection invalide.", location="CurveMesh",
                           data={"field": "IntersectionTolerance"})
    levels = {n: str(getattr(obj, n)) for n in ("FirstPrimary", "LastPrimary", "FirstCross", "LastCross")}
    if bool(obj.ApplyAll):
        levels = {n: levels["FirstPrimary"] for n in levels}
    unapplied = ["Continuité %s : %s" % (k, v) for k, v in levels.items() if not v.startswith("G0")]
    return {"prim": [_Curve(s, "Primary") for s in prim], "cross": [_Curve(s, "Cross") for s in cross], "tol": tol,
            "unapplied": unapplied}


def _compute(spec, topdata):
    grid, prim, cross = gordon_grid(spec["prim"], spec["cross"], spec["tol"])
    for label in spec["unapplied"]:
        topdata.diagnostics.warning("AS_OPTION_NOT_APPLIED", location="CurveMesh",
                                    message_fr="Maillage : « %s » n'est pas appliqué par ce calcul (position G0 seulement)." % label)
    diag = float(np.linalg.norm(grid.reshape(-1, 3).max(axis=0) - grid.reshape(-1, 3).min(axis=0)))
    bs = Part.BSplineSurface()
    bs.approximate(Points=[[_fc(p) for p in row] for row in grid], DegMin=3, DegMax=5, Continuity=2,
                   Tolerance=max(1e-3, 1e-4 * diag))
    result = bs.toShape()
    face = result
    worst = 0.0
    for c in list(prim) + list(cross):
        for s in np.linspace(0.0, 1.0, 15):
            worst = max(worst, face.distToShape(Part.Vertex(_fc(c.at(s))))[0])
    topdata.diagnostics.info("AS_MESH_REPORT", location="CurveMesh", data={"max_deviation": worst},
                             message_fr="Maillage : %d × %d courbes, écart maximal aux courbes %.3g mm." % (len(prim), len(cross), worst))
    _journal(topdata, result, "face")
    return result


CurveMeshProxy = _proxy("AdvancedCurveMesh", "CurveMesh", ("Face", "Shell"), _read, _compute)


def make_curve_mesh_object(doc, name="AdvancedCurveMesh"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSubList", "Primary", "Courbes primaires, dans l'ordre")
    _prop(obj, "App::PropertyLinkSubList", "Cross", "Courbes transversales, dans l'ordre")
    _prop(obj, "App::PropertyBool", "ApplyAll", "Appliquer la continuité aux quatre côtés")
    for pname, text in (("FirstPrimary", "Continuité de la première primaire"), ("LastPrimary", "Continuité de la dernière primaire"),
                        ("FirstCross", "Continuité de la première transversale"), ("LastCross", "Continuité de la dernière transversale")):
        _prop(obj, "App::PropertyEnumeration", pname, text)
        setattr(obj, pname, CONTINUITY)
        setattr(obj, pname, CONTINUITY[0])
    _prop(obj, "App::PropertyFloat", "IntersectionTolerance", "Tolérance d'intersection des courbes (mm)")
    obj.IntersectionTolerance, obj.ApplyAll = 0.01, False
    ensure_result_properties(obj)
    CurveMeshProxy(obj)
    obj.Document.recompute()
    return obj
