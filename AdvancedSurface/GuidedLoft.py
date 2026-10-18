# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Loft guidé : surface de Gordon passant par les sections ET les guides.

``Part.makeLoft`` ne connaît pas les guides. Ici les courbes sont repérées par fractions d'abscisse
curviligne, les croisements section/guide donnent le réseau, la surface de Gordon
(``advanced_surface_core.gordon``) est échantillonnée sur une grille contenant tous les croisements puis
interpolée en B-spline bicubique C2 (passage exact par la grille).
"""

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.gordon import NetError, build_net, gordon_grid, refine
from advanced_surface_core.tolerance import default_tolerance


class CurveWalker:
    """A wire seen as a curve parametrised by arc-length fraction in [0, 1] (optionally reversed)."""

    def __init__(self, wire):
        self.wire = wire
        self.closed = wire.isClosed()
        self.flipped = False
        self.segments = []                               # (edge, reversed, length, start_distance)
        total = 0.0
        for e in wire.OrderedEdges:
            self.segments.append((e, e.Orientation == "Reversed", e.Length, total))
            total += e.Length
        if total <= 0.0:
            raise ValueError("courbe de longueur nulle")
        self.total = total

    def flip(self):
        self.flipped = not self.flipped

    def point(self, fraction):
        f = 1.0 - fraction if self.flipped else fraction
        d = min(max(f, 0.0), 1.0) * self.total
        for edge, rev, length, start in self.segments:
            if d <= start + length + 1e-12 or edge is self.segments[-1][0]:
                local = min(max(d - start, 0.0), length)
                if rev:
                    local = length - local
                return edge.valueAt(edge.getParameterByLength(local))
        raise AssertionError("unreachable")

    def points(self, fractions):
        return np.array([[p.x, p.y, p.z] for p in (self.point(float(f)) for f in fractions)])

    def fraction(self, p):
        """Arc-length fraction of the point of the curve closest to ``p``."""
        vertex = Part.Vertex(App.Vector(*map(float, p)))
        best = None
        for edge, rev, length, start in self.segments:
            d = edge.distToShape(vertex)[0]
            if best is None or d < best[0]:
                best = (d, edge, rev, length, start)
        _, edge, rev, length, start = best
        u = min(max(edge.Curve.parameter(App.Vector(*map(float, p))), edge.FirstParameter), edge.LastParameter)
        local = edge.Curve.length(edge.FirstParameter, u)
        if rev:
            local = length - local
        f = (start + local) / self.total
        return 1.0 - f if self.flipped else f


def _crossings(sections, guides, tol):
    m, n = len(sections), len(guides)
    sec_hits = np.zeros((m, n))
    gui_hits = np.zeros((n, m))
    for i, s in enumerate(sections):
        for j, g in enumerate(guides):
            dist, pairs, _ = s.wire.distToShape(g.wire)
            if dist > tol:
                raise AsInputError(
                    "AS_GUIDE_MISSES_SECTION",
                    "Le guide %d ne rencontre pas la section %d (écart %.4g mm, tolérance %.3g mm)."
                    % (j + 1, i + 1, dist, tol),
                    location="Loft", data={"guide": j, "section": i, "distance": dist})
            ps, pg = pairs[0]
            sec_hits[i, j] = s.fraction((ps.x, ps.y, ps.z))
            gui_hits[j, i] = g.fraction((pg.x, pg.y, pg.z))
    return sec_hits, gui_hits


def _correlation(values):
    x = np.arange(len(values), dtype=float)
    return float(np.dot(x - x.mean(), values - np.mean(values))) if len(values) > 1 else 0.0


def build_guided_loft(section_wires, guide_wires, diagnostics=None, samples=8):
    """Gordon surface through ``section_wires`` and ``guide_wires``; returns a ``Part.Face``."""
    tol = default_tolerance().resolution_length * 10.0
    sections = [CurveWalker(w) for w in section_wires]
    guides = [CurveWalker(w) for w in guide_wires]
    if len(sections) < 2:
        raise AsInputError("AS_SECTIONS_INSUFFICIENT", "Loft guidé : au moins 2 sections.", location="Loft",
                           data={"valid_sections": len(sections)})
    sec_hits, gui_hits = _crossings(sections, guides, tol)

    # guides run from the first to the last section the user gave
    if gui_hits[0, 0] > gui_hits[0, -1]:
        guides[0].flip()
        gui_hits[0] = 1.0 - gui_hits[0]
    order = np.argsort(gui_hits[0])
    sections = [sections[i] for i in order]
    sec_hits, gui_hits = sec_hits[order], gui_hits[:, order]
    flipped = []
    for j in range(1, len(guides)):
        if _correlation(gui_hits[j]) < 0:
            guides[j].flip()
            gui_hits[j] = 1.0 - gui_hits[j]
            flipped.append("guide %d" % (j + 1))
    # guides sorted around the first section; sections reversed when they meet the guides in the other sense
    gorder = np.argsort(sec_hits[0])
    guides = [guides[j] for j in gorder]
    sec_hits, gui_hits = sec_hits[:, gorder], gui_hits[gorder]
    for i in range(1, len(sections)):
        if len(guides) > 1 and _correlation(sec_hits[i]) < 0:
            sections[i].flip()
            sec_hits[i] = 1.0 - sec_hits[i]
            flipped.append("section %d" % (i + 1))
    if diagnostics is not None and flipped:
        diagnostics.info("AS_LOFT_COUPLED", location="Loft", data={"flipped": flipped},
                         message_fr="Loft guidé : sens inversé pour %s." % ", ".join(flipped))

    try:
        u_knots, v_knots, sec_nodes, gui_nodes = build_net(sec_hits, gui_hits)
    except NetError as exc:
        raise AsInputError("AS_GUIDE_ORDER_INCONSISTENT",
                           "Loft guidé : les guides coupent les sections dans des ordres incohérents (%s)." % exc,
                           location="Loft") from exc

    u_samples = refine(u_knots, samples)
    v_samples = refine(v_knots, samples, lo=0.0, hi=1.0)
    grid = gordon_grid(lambda i, f: sections[i].points(f), lambda j, f: guides[j].points(f),
                       u_knots, v_knots, sec_nodes, gui_nodes, u_samples, v_samples)
    rows = [[App.Vector(*map(float, q)) for q in row] for row in grid]
    surf = Part.BSplineSurface()
    surf.interpolate(rows)
    face = surf.toShape()
    if face.isNull():
        raise AsInputError("AS_RESULT_INVALID", "Loft guidé : surface vide.", location="Loft")
    if diagnostics is not None:
        diagnostics.info("AS_LOFT_GUIDES", location="Loft", data={"sections": len(sections), "guides": len(guides)},
                         message_fr="Loft guidé : %d sections, %d guides (surface de Gordon)." % (len(sections), len(guides)))
    return face
