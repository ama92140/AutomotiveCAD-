# -*- coding: utf-8 -*-
"""Analyses P5 : peigne, contrôle de raccord G0-G3, dépouille, distance, courbure."""
from __future__ import annotations

import math
import sys
import uuid
from pathlib import Path

import pytest

App = pytest.importorskip("FreeCAD")
Part = pytest.importorskip("Part")

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _as_paths import prefer_repo_modules  # noqa: E402

prefer_repo_modules(REPO_ROOT)

import AnalysisOps as AO  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASAna_%s" % uuid.uuid4().hex[:8])
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def _feat(doc, name, shape):
    o = doc.addObject("Part::Feature", name)
    o.Shape = shape
    return o


def _diag(obj, code):
    found = [d for d in load_diagnostics(obj).items if d.code == code]
    assert found, [d.code for d in load_diagnostics(obj).items]
    return found[0]


def _codes(obj):
    return [d.code for d in load_diagnostics(obj).items]


# ------------------------------------------------------------------------- comb
def test_comb_of_a_circle(doc):
    c = _feat(doc, "C", Part.Wire([Part.makeCircle(10.0)]))
    k = AO.make_comb_object(doc)
    k.Line1, k.Density, k.Scale = (c, ["Edge1"]), 40, 20.0
    doc.recompute()
    assert k.OperationSuccess
    d = _diag(k, "AS_COMB_REPORT").data
    assert abs(d["max_curvature"] - 0.1) < 1e-6 and abs(d["min_radius"] - 10.0) < 1e-4 and d["inflections"] == 0
    # 40 hairs of length 2 plus the envelope polygon
    hairs = [e for e in k.Shape.Edges if abs(e.Length - 2.0) < 1e-6]
    assert len(hairs) == 40


def test_comb_counts_inflections_of_an_s_curve(doc):
    bs = Part.BSplineCurve()
    bs.interpolate([V(0, 0, 0), V(10, 6, 0), V(20, 0, 0), V(30, -6, 0), V(40, 0, 0)])
    c = _feat(doc, "S", bs.toShape())
    k = AO.make_comb_object(doc)
    k.Line1, k.Density = (c, ["Edge1"]), 120
    doc.recompute()
    assert k.OperationSuccess and _diag(k, "AS_COMB_REPORT").data["inflections"] >= 1


def test_comb_of_a_straight_line_is_the_line_itself(doc):
    c = _feat(doc, "L", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    k = AO.make_comb_object(doc)
    k.Line1 = (c, ["Edge1"])
    doc.recompute()
    assert k.OperationSuccess and _diag(k, "AS_COMB_REPORT").data["min_radius"] is None


def test_comb_bad_inputs(doc):
    k = AO.make_comb_object(doc)
    doc.recompute()
    assert not k.OperationSuccess and "AS_INPUT_MISSING" in _codes(k)
    c = _feat(doc, "L", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    j = AO.make_comb_object(doc, "J")
    j.Line1, j.Density = (c, ["Edge1"]), 2
    doc.recompute()
    assert not j.OperationSuccess and "AS_INPUT_INVALID" in _codes(j)


# ------------------------------------------------------------------------- connect checker
def _plane(x0, x1, y0=0.0, y1=10.0, z=0.0):
    return Part.Face(Part.makePolygon([V(x0, y0, z), V(x1, y0, z), V(x1, y1, z), V(x0, y1, z), V(x0, y0, z)]))


def _checker(doc, fa, fb, **kw):
    a, b = _feat(doc, "A", fa), _feat(doc, "B", fb)
    k = AO.make_connect_checker_object(doc)
    k.Face1, k.Face2 = (a, ["Face1"]), (b, ["Face1"])
    for n, v in kw.items():
        setattr(k, n, v)
    doc.recompute()
    return k


def test_two_coplanar_patches_are_g3(doc):
    k = _checker(doc, _plane(0, 10), _plane(10, 20), Required="G3")
    assert k.OperationSuccess
    d = _diag(k, "AS_CONNECT_REPORT").data
    assert d["achieved"] == "G3" and d["gap_max"] < 1e-6 and d["angle_max_deg"] < 1e-6


def test_plane_against_a_tangent_cylinder_is_g1_only(doc):
    R = 10.0
    cyl = Part.makeCylinder(R, 10.0, V(0, 0, R), V(0, 1, 0), 90.0)           # axis y through (0, *, R)
    face = [f for f in cyl.Faces if type(f.Surface).__name__ == "Cylinder"][0]
    # the patch spans angle 0..90 deg from +x: re-place it so that it leaves the plane z = 0 tangentially at x = 0
    face.rotate(V(0, 0, R), V(0, 1, 0), 90.0)
    plane = _plane(0, 10)
    k = _checker(doc, plane, face, Required="G1")
    assert k.OperationSuccess, [d.message_fr for d in load_diagnostics(k).items]
    d = _diag(k, "AS_CONNECT_REPORT").data
    assert d["achieved"] == "G1"
    assert abs(d["curvature_max"] - 1.0 / R) < 5e-3                         # the curvature jumps from 0 to 1/R


def test_unmet_requirement_is_a_warning_not_an_error(doc):
    R = 10.0
    cyl = Part.makeCylinder(R, 10.0, V(0, 0, R), V(0, 1, 0), 90.0)
    face = [f for f in cyl.Faces if type(f.Surface).__name__ == "Cylinder"][0]
    face.rotate(V(0, 0, R), V(0, 1, 0), 90.0)
    k = _checker(doc, _plane(0, 10), face, Required="G2")
    assert k.OperationSuccess
    assert "AS_CONTINUITY_NOT_MET" in _codes(k)
    assert _diag(k, "AS_CONTINUITY_NOT_MET").data["achieved"] == "G1"


def test_one_cylinder_cut_in_two_is_g3(doc):
    cyl = Part.makeCylinder(10.0, 10.0, V(0, 0, 0), V(0, 0, 1), 60.0)
    other = Part.makeCylinder(10.0, 10.0, V(0, 0, 0), V(0, 0, 1), 60.0)
    other.rotate(V(0, 0, 0), V(0, 0, 1), 60.0)
    fa = [f for f in cyl.Faces if type(f.Surface).__name__ == "Cylinder"][0]
    fb = [f for f in other.Faces if type(f.Surface).__name__ == "Cylinder"][0]
    k = _checker(doc, fa, fb, Required="G3")
    assert k.OperationSuccess, [d.message_fr for d in load_diagnostics(k).items]
    assert _diag(k, "AS_CONNECT_REPORT").data["achieved"] == "G3"


def test_creased_faces_are_g0(doc):
    wall = Part.Face(Part.makePolygon([V(10, 0, 0), V(10, 10, 0), V(10, 10, 10), V(10, 0, 10), V(10, 0, 0)]))
    k = _checker(doc, _plane(0, 10), wall, Required="G0")
    assert k.OperationSuccess
    d = _diag(k, "AS_CONNECT_REPORT").data
    assert d["achieved"] == "G0" and abs(d["angle_max_deg"] - 90.0) < 1e-6


def test_far_apart_faces_have_no_common_edge(doc):
    k = _checker(doc, _plane(0, 10), _plane(100, 110))
    assert not k.OperationSuccess and "AS_NO_COMMON_EDGE" in _codes(k)


def test_gap_makes_it_none(doc):
    k = _checker(doc, _plane(0, 10), _plane(10.3, 20), Required="G0")
    assert _diag(k, "AS_CONTINUITY_NOT_MET").data["achieved"] == "NONE"


# ------------------------------------------------------------------------- draft
def test_draft_of_a_tilted_wall_and_a_vertical_wall(doc):
    tilt = math.radians(5.0)
    wall5 = Part.Face(Part.makePolygon([V(0, 0, 0), V(0, 10, 0), V(10 * math.sin(tilt), 10, 10 * math.cos(tilt)),
                                        V(10 * math.sin(tilt), 0, 10 * math.cos(tilt)), V(0, 0, 0)]))
    n = wall5.normalAt(0.5, 0.5)
    if n.x > 0:
        wall5.reverse()                                   # outward normal towards -x
    vertical = Part.Face(Part.makePolygon([V(20, 0, 0), V(20, 10, 0), V(20, 10, 10), V(20, 0, 10), V(20, 0, 0)]))
    a, b = _feat(doc, "W5", wall5), _feat(doc, "W0", vertical)
    k = AO.make_draft_object(doc)
    k.Elements = [(a, ["Face1"]), (b, ["Face1"])]
    doc.recompute()
    assert k.OperationSuccess
    d = _diag(k, "AS_DRAFT_UNDER").data
    assert abs(d["under_fraction"] - 0.5) < 0.05                       # only the vertical wall is below 3 degrees
    assert d["under_draft_faces"] == [2]
    assert abs(abs(d["faces"][0]["min_deg"]) - 5.0) < 0.05


def test_draft_all_good_is_information(doc):
    top = _feat(doc, "T", Part.makePlane(10, 10, V(0, 0, 5), V(0, 0, 1)))
    k = AO.make_draft_object(doc)
    k.Elements = [(top, [""])]
    doc.recompute()
    assert k.OperationSuccess and "AS_DRAFT_REPORT" in _codes(k)


def test_draft_needs_a_direction_and_faces(doc):
    k = AO.make_draft_object(doc)
    doc.recompute()
    assert not k.OperationSuccess and "AS_INPUT_MISSING" in _codes(k)
    box = _feat(doc, "B", Part.makeBox(1, 1, 1))
    j = AO.make_draft_object(doc, "J")
    j.Elements, j.PullDirection = [(box, [""])], V(0, 0, 0)
    doc.recompute()
    assert not j.OperationSuccess and "AS_INPUT_INVALID" in _codes(j)


# ------------------------------------------------------------------------- distance
def test_distance_between_two_boxes(doc):
    a = _feat(doc, "A", Part.makeBox(10, 10, 10))
    b = _feat(doc, "B", Part.makeBox(10, 10, 10, V(15, 0, 0)))
    k = AO.make_distance_object(doc)
    k.Line1, k.Line2 = (a, []), (b, [])
    doc.recompute()
    assert k.OperationSuccess
    d = _diag(k, "AS_DISTANCE_REPORT").data
    assert abs(d["min"] - 5.0) < 1e-9
    assert abs(d["max"] - 15.0) < 1e-6          # the far face of A is 15 mm from B (same y,z extent)


def test_distance_one_sided_maximum_is_not_symmetric(doc):
    small = _feat(doc, "S", Part.makeBox(1, 1, 1))
    big = _feat(doc, "B", Part.makeBox(10, 10, 10))
    k = AO.make_distance_object(doc)
    k.Line1, k.Line2 = (small, []), (big, [])
    doc.recompute()
    assert _diag(k, "AS_DISTANCE_REPORT").data["max"] == pytest.approx(0.0, abs=1e-6)       # the small box is inside the big one


# ------------------------------------------------------------------------- curvature
def test_curvature_of_a_sphere_and_a_plane(doc):
    sph = Part.makeSphere(10.0)
    face = [f for f in sph.Faces if type(f.Surface).__name__ == "Sphere"][0]
    o = _feat(doc, "S", face)
    k = AO.make_curvature_object(doc)
    k.Elements = [(o, ["Face1"])]
    doc.recompute()
    assert k.OperationSuccess
    d = _diag(k, "AS_CURVATURE_REPORT").data
    assert abs(d["gauss_max"] - 0.01) < 1e-4 and d["developable_fraction"] == 0.0
    flat = _feat(doc, "P", _plane(0, 10))
    j = AO.make_curvature_object(doc, "J")
    j.Elements = [(flat, ["Face1"])]
    doc.recompute()
    assert _diag(j, "AS_CURVATURE_REPORT").data["developable_fraction"] == 1.0


def test_poles_and_knots_of_a_bspline_surface_and_a_curve(doc):
    pts = [[V(x, y, math.sin(x / 3.0) * 2.0) for y in range(0, 13, 4)] for x in range(0, 13, 3)]
    bs = Part.BSplineSurface()
    bs.interpolate(pts)
    face = _feat(doc, "S", bs.toShape())
    p = AO.make_poles_object(doc)
    p.Line1 = (face, ["Face1"])
    doc.recompute()
    assert p.OperationSuccess, [d.message_fr for d in load_diagnostics(p).items]
    n_poles = len(bs.getPoles()) * len(bs.getPoles()[0])
    assert len(p.Shape.Vertexes) >= n_poles and len(p.Shape.Edges) >= len(bs.getPoles()) + len(bs.getPoles()[0])
    p.ShowNet = p.ShowPoles = False
    p.ShowKnots = True
    doc.recompute()
    assert p.OperationSuccess and p.Shape.Edges and not [v for v in p.Shape.Vertexes if False]
    p.ShowKnots = False
    doc.recompute()
    assert not p.OperationSuccess and "AS_INPUT_INVALID" in [d.code for d in load_diagnostics(p).items]
    curve = _feat(doc, "C", Part.makeCircle(5.0))
    q = AO.make_poles_object(doc)
    q.Line1, q.ShowKnots = (curve, ["Edge1"]), True
    doc.recompute()
    assert q.OperationSuccess and len(q.Shape.Vertexes) > 4                              # poles of the NURBS circle + knots


def test_highlight_lines_on_a_sphere_satisfy_the_reflection_condition(doc):
    import HighlightLines as HL
    sph = _feat(doc, "S", Part.makeSphere(10.0))
    h = HL.make_highlight_lines_object(doc)
    h.Elements = [(sph, ["Face1"])]
    h.Direction, h.Direction2 = V(1, 0, 0), V(0, 1, 0)
    h.Count, h.Spacing, h.Offset, h.Grid = 7, 8.0, 0.0, 70
    doc.recompute()
    assert h.OperationSuccess, [d.message_fr for d in load_diagnostics(h).items]
    report = next(d.data for d in load_diagnostics(h).items if d.code == "AS_HIGHLIGHT_REPORT")
    assert report["lines"] >= 7
    m = V(0, 0, 1)                                                                     # light x view = X x Y
    levels = [math.sin(math.radians((k - 3) * 8.0)) for k in range(7)]
    for w in h.Shape.Wires[:20]:
        for p in w.discretize(5):
            n = App.Vector(p.x, p.y, p.z)
            n.normalize()
            r = V(0, 1, 0) - n * (2.0 * n.y)                                           # R = D - 2 (D.n) n
            assert min(abs(r.dot(m) - lv) for lv in levels) < 0.02
    h.Direction2 = V(1, 0, 0)                                                          # view parallel to the lights
    doc.recompute()
    assert not h.OperationSuccess and "AS_INPUT_INVALID" in [d.code for d in load_diagnostics(h).items]


def test_highlight_lines_need_visible_lines(doc):
    import HighlightLines as HL
    plane = _feat(doc, "P", Part.makePlane(10, 10))
    h = HL.make_highlight_lines_object(doc)
    h.Elements = [(plane, ["Face1"])]
    h.Direction2 = V(0, 0, -1)                                                         # a flat face reflects one single direction
    doc.recompute()
    assert not h.OperationSuccess and "AS_NO_INTERSECTION" in [d.code for d in load_diagnostics(h).items]
