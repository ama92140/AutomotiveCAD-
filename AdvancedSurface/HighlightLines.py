# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Lignes de brillance (NX « Highlight Lines »)

Reflet d'une famille de lignes lumineuses parallèles sur des faces, vues dans une direction donnée. Pour un rayon de vue de
direction D, la direction réfléchie en un point de normale n est R = D - 2 (D.n) n. Les lumières sont à l'infini et parallèles à la
direction L ; la ligne lumineuse k est vue sous l'élévation theta_k : le point de la surface est sur sa ligne de brillance quand
R.m = sin(theta_k), avec m = L x D normalisé (perpendiculaire à la lumière et à la vue). Les lignes de brillance sont donc les
courbes de niveau de la fonction R.m sur chaque face, extraites par « marching squares » dans le plan paramétrique puis
ramenées en 3D. Une ligne qui se brise ou se pince révèle un défaut de continuité (tangence ou courbure) de la surface.
"""

import math

import numpy as np

import FreeCAD as App
import Part

from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.results import ensure_result_properties
from WireframeFeatures import _journal, _prop, _v
from WireframeCurves import _proxy
from HybridOps import _shapes


def _fc(a):
    return App.Vector(float(a[0]), float(a[1]), float(a[2]))


def _field(face, grid, view, m):
    """(u values, v values, R.m on the grid with NaN outside the face)."""
    u0, u1, v0, v1 = face.ParameterRange
    us, vs = np.linspace(u0, u1, grid), np.linspace(v0, v1, grid)
    g = np.full((grid, grid), np.nan)
    for i, u in enumerate(us):
        for j, v in enumerate(vs):
            try:
                if not face.isPartOfDomain(float(u), float(v)):
                    continue
                n = _v(face.normalAt(float(u), float(v)))
            except Exception:
                continue
            r = view - 2.0 * float(np.dot(view, n)) * n
            g[i, j] = float(np.dot(r, m))
    return us, vs, g


def _contours(us, vs, g, level):
    """Polylines (lists of (u, v)) of the iso-level ``level`` of the grid ``g`` (marching squares, edge-keyed chaining)."""
    pts, links = {}, {}

    def cross(a, b, ka, kb, key, pa, pb):
        if (ka > level) != (kb > level):
            t = (level - ka) / (kb - ka)
            pts[key] = (pa[0] + t * (pb[0] - pa[0]), pa[1] + t * (pb[1] - pa[1]))
            return key
        return None

    n, m = g.shape
    for i in range(n - 1):
        for j in range(m - 1):
            c = [g[i, j], g[i + 1, j], g[i + 1, j + 1], g[i, j + 1]]
            if any(np.isnan(x) for x in c):
                continue
            pa, pb, pc, pd = (us[i], vs[j]), (us[i + 1], vs[j]), (us[i + 1], vs[j + 1]), (us[i], vs[j + 1])
            keys = [cross(0, 0, c[0], c[1], ("h", i, j), pa, pb), cross(0, 0, c[1], c[2], ("v", i + 1, j), pb, pc),
                    cross(0, 0, c[3], c[2], ("h", i, j + 1), pd, pc), cross(0, 0, c[0], c[3], ("v", i, j), pa, pd)]
            hit = [k for k in keys if k is not None]
            if len(hit) == 2:
                links.setdefault(hit[0], []).append(hit[1])
                links.setdefault(hit[1], []).append(hit[0])
            elif len(hit) == 4:                                            # saddle : pair the crossings by the centre value
                centre = 0.25 * sum(c)
                pairs = ((keys[0], keys[1]), (keys[2], keys[3])) if (centre > level) == (c[0] > level) else \
                    ((keys[0], keys[3]), (keys[1], keys[2]))
                for a, b in pairs:
                    links.setdefault(a, []).append(b)
                    links.setdefault(b, []).append(a)
    seen, chains = set(), []
    ends = [k for k, v in links.items() if len(v) == 1]
    for start in ends + [k for k in links if k not in ends]:
        if start in seen:
            continue
        chain, cur, prev = [start], start, None
        seen.add(start)
        while True:
            nxt = [x for x in links[cur] if x != prev and (x not in seen or x == start)]
            if not nxt:
                break
            prev, cur = cur, nxt[0]
            if cur == start:
                chain.append(cur)
                break
            seen.add(cur)
            chain.append(cur)
        chains.append([pts[k] for k in chain])
    return chains


def _read(obj):
    faces = []
    for shape in _shapes(obj, "Elements"):
        faces.extend(shape.Faces)
    if not faces:
        raise AsInputError("AS_INPUT_MISSING", "Lignes de brillance : choisissez au moins une face.", location="Analysis",
                           data={"field": "Elements"})
    light, view = _v(obj.Direction), _v(obj.Direction2)
    if np.linalg.norm(light) < 1e-9 or np.linalg.norm(view) < 1e-9:
        raise AsInputError("AS_INPUT_INVALID", "Lignes de brillance : direction nulle.", location="Analysis", data={"field": "Direction"})
    light, view = light / np.linalg.norm(light), view / np.linalg.norm(view)
    m = np.cross(light, view)
    if np.linalg.norm(m) < 1e-6:
        raise AsInputError("AS_INPUT_INVALID", "Lignes de brillance : la direction des lumières est parallèle à la direction de vue.",
                           location="Analysis", data={"field": "Direction2"})
    count, spacing, offset, grid = int(obj.Count), float(obj.Spacing), float(obj.Offset), int(obj.Grid)
    if count < 1 or count > 200 or spacing <= 0.0 or not 10 <= grid <= 400:
        raise AsInputError("AS_INPUT_INVALID", "Lignes de brillance : nombre de lignes (1 à 200), espacement > 0 et grille 10 à 400 attendus.",
                           location="Analysis", data={"field": "Count"})
    levels = [offset + (k - 0.5 * (count - 1)) * spacing for k in range(count)]
    if max(abs(a) for a in levels) >= 90.0:
        raise AsInputError("AS_INPUT_INVALID", "Lignes de brillance : les élévations doivent rester dans ]-90°, 90°[.",
                           location="Analysis", data={"field": "Spacing"})
    return {"faces": faces, "view": view, "m": m / np.linalg.norm(m), "levels": levels, "grid": grid}


def _compute(spec, topdata):
    wires = []
    per_face = []
    for face in spec["faces"]:
        us, vs, g = _field(face, spec["grid"], spec["view"], spec["m"])
        found = 0
        for theta in spec["levels"]:
            for chain in _contours(us, vs, g, math.sin(math.radians(theta))):
                if len(chain) < 2:
                    continue
                points = [face.valueAt(float(u), float(v)) for u, v in chain]
                if all((p - points[0]).Length < 1e-9 for p in points[1:]):
                    continue
                wires.append(Part.makePolygon(points))
                found += 1
        per_face.append(found)
    if not wires:
        raise AsInputError("AS_NO_INTERSECTION", "Lignes de brillance : aucune ligne n'est visible sur ces faces avec ces réglages "
                           "(changez la direction de vue, le décalage ou l'espacement).", location="Analysis")
    result = Part.Compound(wires)
    topdata.diagnostics.info("AS_HIGHLIGHT_REPORT", location="Analysis", data={"lines": len(wires), "per_face": per_face},
                             message_fr="Lignes de brillance : %d ligne(s) sur %d face(s)." % (len(wires), len(spec["faces"])))
    _journal(topdata, result, "edge")
    return result


HighlightProxy = _proxy("AdvancedHighlightLines", "HighlightLines", ("Compound",), _read, _compute)


def make_highlight_lines_object(doc, name="AdvancedHighlightLines"):
    if doc is None:
        return None
    obj = doc.addObject("Part::FeaturePython", name)
    _prop(obj, "App::PropertyLinkSubList", "Elements", "Faces à analyser")
    _prop(obj, "App::PropertyVector", "Direction", "Direction des lignes lumineuses")
    _prop(obj, "App::PropertyVector", "Direction2", "Direction de vue (du point de vue vers la surface)")
    _prop(obj, "App::PropertyInteger", "Count", "Nombre de lignes lumineuses")
    _prop(obj, "App::PropertyFloat", "Spacing", "Espacement angulaire des lignes (degrés)")
    _prop(obj, "App::PropertyFloat", "Offset", "Décalage de l'ensemble des lignes (degrés)")
    _prop(obj, "App::PropertyInteger", "Grid", "Points de calcul par direction paramétrique de chaque face")
    obj.Direction, obj.Direction2 = App.Vector(1, 0, 0), App.Vector(0, 1, 0)
    obj.Count, obj.Spacing, obj.Offset, obj.Grid = 11, 4.0, 0.0, 90
    ensure_result_properties(obj)
    HighlightProxy(obj)
    obj.Document.recompute()
    return obj
