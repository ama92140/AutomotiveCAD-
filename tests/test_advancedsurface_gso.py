# -*- coding: utf-8 -*-
"""Features GSO (P6) : Junction, Bump, Wrap, Morph, Seat Diabolo."""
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

import GsoOps as GO  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASGso_%s" % uuid.uuid4().hex[:8])
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def _feat(doc, name, shape):
    o = doc.addObject("Part::Feature", name)
    o.Shape = shape
    return o


def _codes(obj):
    return [d.code for d in load_diagnostics(obj).items]


def _poly_face(pts):
    return Part.Face(Part.makePolygon([V(*p) for p in pts] + [V(*pts[0])]))


# ------------------------------------------------------------------------- Junction
def _skew_lines(doc):
    a = _feat(doc, "A", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    b = _feat(doc, "B", Part.makeLine(V(0, 10, 0), V(10, 10, 10)))
    return a, b


def test_junction_without_coupling_is_the_natural_ruled_surface(doc):
    a, b = _skew_lines(doc)
    j = GO.make_junction_object(doc)
    j.Curve1, j.Curve2 = (a, ["Edge1"]), (b, ["Edge1"])
    doc.recompute()
    assert j.OperationSuccess, [d.message_fr for d in load_diagnostics(j).items]
    assert j.Shape.distToShape(Part.Vertex(V(2.0, 5.0, 1.0)))[0] < 1e-2        # ruling (2,0,0)-(2,10,2)
    assert j.Shape.distToShape(Part.Vertex(V(5.0, 5.0, 4.0)))[0] > 0.5


def test_junction_coupling_changes_the_correspondence(doc):
    a, b = _skew_lines(doc)
    j = GO.make_junction_object(doc)
    j.Curve1, j.Curve2 = (a, ["Edge1"]), (b, ["Edge1"])
    j.CouplingPoints1, j.CouplingPoints2 = [V(2, 0, 0)], [V(8, 10, 8)]
    doc.recompute()
    assert j.OperationSuccess
    assert j.Shape.distToShape(Part.Vertex(V(5.0, 5.0, 4.0)))[0] < 1e-2          # midpoint of the coupled ruling
    assert "AS_JUNCTION_BUILT" in _codes(j)


def test_junction_inconsistent_coupling_and_counts(doc):
    a, b = _skew_lines(doc)
    j = GO.make_junction_object(doc)
    j.Curve1, j.Curve2 = (a, ["Edge1"]), (b, ["Edge1"])
    j.CouplingPoints1, j.CouplingPoints2 = [V(2, 0, 0), V(6, 0, 0)], [V(8, 10, 8), V(3, 10, 3)]
    doc.recompute()
    assert not j.OperationSuccess and "AS_COUPLING_INCONSISTENT" in _codes(j)
    k = GO.make_junction_object(doc, "K")
    k.Curve1, k.Curve2, k.CouplingPoints1 = (a, ["Edge1"]), (b, ["Edge1"]), [V(2, 0, 0)]
    doc.recompute()
    assert not k.OperationSuccess and "AS_INPUT_INVALID" in _codes(k)


def test_junction_g1_needs_a_support(doc):
    a, b = _skew_lines(doc)
    j = GO.make_junction_object(doc)
    j.Curve1, j.Curve2, j.Continuity1 = (a, ["Edge1"]), (b, ["Edge1"]), "G1"
    doc.recompute()
    assert not j.OperationSuccess and "AS_INPUT_MISSING" in _codes(j)


# ------------------------------------------------------------------------- Bump
def _flat(doc, size=40.0):
    return _feat(doc, "Flat", _poly_face([(0, 0, 0), (size, 0, 0), (size, size, 0), (0, size, 0)]))


def test_bump_raises_the_zone_only(doc):
    flat = _flat(doc)
    zone = _feat(doc, "Zone", Part.Wire([Part.makeCircle(10.0, V(20, 20, 0))]))
    b = GO.make_bump_object(doc)
    b.Face1, b.Curve1, b.Height = (flat, ["Face1"]), (zone, ["Edge1"]), 3.0
    doc.recompute()
    assert b.OperationSuccess, [d.message_fr for d in load_diagnostics(b).items]
    top = b.Shape.BoundBox.ZMax
    assert abs(top - 3.0) < 0.1
    assert b.Shape.distToShape(Part.Vertex(V(3, 3, 0)))[0] < 1e-6               # untouched far from the zone
    assert b.Shape.distToShape(Part.Vertex(V(20, 20, top)))[0] < 0.1
    # continuity with the surroundings: height just inside the boundary is ~0
    assert b.Shape.distToShape(Part.Vertex(V(29.5, 20, 0)))[0] < 0.02


def test_bump_negative_height_makes_a_dent(doc):
    flat = _flat(doc)
    zone = _feat(doc, "Zone", Part.Wire([Part.makeCircle(8.0, V(20, 20, 0))]))
    b = GO.make_bump_object(doc)
    b.Face1, b.Curve1, b.Height = (flat, ["Face1"]), (zone, ["Edge1"]), -2.0
    doc.recompute()
    assert b.OperationSuccess and abs(b.Shape.BoundBox.ZMin + 2.0) < 0.1


def test_bump_zone_must_be_closed_and_planar(doc):
    flat = _flat(doc)
    arc = _feat(doc, "Arc", Part.Wire([Part.makeCircle(5.0, V(20, 20, 0), V(0, 0, 1), 0, 180)]))
    b = GO.make_bump_object(doc)
    b.Face1, b.Curve1 = (flat, ["Face1"]), (arc, ["Edge1"])
    doc.recompute()
    assert not b.OperationSuccess and "AS_CONTOUR_OPEN" in _codes(b)
    helix = _feat(doc, "Hx", Part.makePolygon([V(10, 10, 0), V(30, 10, 5), V(30, 30, 0), V(10, 30, 8), V(10, 10, 0)]))
    c = GO.make_bump_object(doc, "C")
    c.Face1, c.Curve1 = (flat, ["Face1"]), (helix, [""])
    doc.recompute()
    assert not c.OperationSuccess and "AS_UNSUPPORTED_SUPPORT" in _codes(c)


# ------------------------------------------------------------------------- Wrap
def _cyl_patch(R=10.0, angle=90.0, height=10.0):
    cyl = Part.makeCylinder(R, height, V(0, 0, 0), V(0, 0, 1), angle)
    return [f for f in cyl.Faces if type(f.Surface).__name__ == "Cylinder"][0]


def test_wrap_a_line_onto_a_cylinder_gives_an_arc(doc):
    ref = _feat(doc, "Ref", _poly_face([(0, 0, 0), (10, 0, 0), (10, 10, 0), (0, 10, 0)]))
    tgt = _feat(doc, "Tgt", _cyl_patch())
    line = _feat(doc, "L", Part.makeLine(V(0, 5, 0), V(10, 5, 0)))
    w = GO.make_wrap_object(doc)
    w.Element1, w.RefSurface, w.TargetSurface = (line, ["Edge1"]), (ref, ["Face1"]), (tgt, ["Face1"])
    doc.recompute()
    assert w.OperationSuccess, [d.message_fr for d in load_diagnostics(w).items]
    e = w.Shape.Edges[0]
    for u in (e.FirstParameter, 0.5 * (e.FirstParameter + e.LastParameter), e.LastParameter):
        p = e.valueAt(u)
        assert abs(math.hypot(p.x, p.y) - 10.0) < 1e-3 and abs(p.z - 5.0) < 1e-3
    assert abs(e.Length - 10.0 * math.pi / 2.0) < 0.05                            # arc length of the 90 degree patch


def test_wrap_keeps_the_height_above_the_surface(doc):
    ref = _feat(doc, "Ref", _poly_face([(0, 0, 0), (10, 0, 0), (10, 10, 0), (0, 10, 0)]))
    tgt = _feat(doc, "Tgt", _cyl_patch())
    line = _feat(doc, "L", Part.makeLine(V(0, 5, 2), V(10, 5, 2)))
    w = GO.make_wrap_object(doc)
    w.Element1, w.RefSurface, w.TargetSurface = (line, ["Edge1"]), (ref, ["Face1"]), (tgt, ["Face1"])
    doc.recompute()
    radii = {round(math.hypot(v.Point.x, v.Point.y), 3) for v in w.Shape.Vertexes}
    assert w.OperationSuccess and len(radii) == 1 and abs(abs(list(radii)[0] - 10.0) - 2.0) < 1e-3


def test_wrap_a_face_onto_a_cylinder(doc):
    ref = _feat(doc, "Ref", _poly_face([(0, 0, 0), (10, 0, 0), (10, 10, 0), (0, 10, 0)]))
    tgt = _feat(doc, "Tgt", _cyl_patch())
    patch = _feat(doc, "P", _poly_face([(2, 2, 0), (8, 2, 0), (8, 8, 0), (2, 8, 0)]))
    w = GO.make_wrap_object(doc)
    w.Element1, w.RefSurface, w.TargetSurface, w.Grid = (patch, ["Face1"]), (ref, ["Face1"]), (tgt, ["Face1"]), 12
    doc.recompute()
    assert w.OperationSuccess and w.Shape.Faces
    p = w.Shape.Faces[0].valueAt(*[0.5 * (a + b) for a, b in zip(w.Shape.Faces[0].ParameterRange[::2], w.Shape.Faces[0].ParameterRange[1::2])])
    assert abs(math.hypot(p.x, p.y) - 10.0) < 1e-3


def test_wrap_missing_inputs(doc):
    w = GO.make_wrap_object(doc)
    doc.recompute()
    assert not w.OperationSuccess and "AS_INPUT_MISSING" in _codes(w)


# ------------------------------------------------------------------------- Morph
def _controls():
    return [V(0, 0, 0), V(20, 0, 0), V(0, 20, 0), V(0, 0, 20), V(10, 0, 0)]


def test_morph_moves_the_curve_through_the_targets(doc):
    line = _feat(doc, "L", Part.makeLine(V(0, 0, 0), V(20, 0, 0)))
    m = GO.make_morph_object(doc)
    src = _controls()
    dst = [V(0, 0, 0), V(20, 0, 0), V(0, 20, 0), V(0, 0, 20), V(10, 0, 4)]           # pull the middle up by 4
    m.Line1, m.Sources, m.Targets = (line, ["Edge1"]), src, dst
    doc.recompute()
    assert m.OperationSuccess, [d.message_fr for d in load_diagnostics(m).items]
    assert m.Shape.distToShape(Part.Vertex(V(10, 0, 4)))[0] < 1e-3
    assert m.Shape.distToShape(Part.Vertex(V(0, 0, 0)))[0] < 1e-3 and m.Shape.distToShape(Part.Vertex(V(20, 0, 0)))[0] < 1e-3


def test_morph_translation_moves_everything(doc):
    line = _feat(doc, "L", Part.makeLine(V(0, 0, 0), V(20, 0, 0)))
    m = GO.make_morph_object(doc)
    shift = V(1, 2, 3)
    m.Line1, m.Sources, m.Targets = (line, ["Edge1"]), _controls(), [p + shift for p in _controls()]
    doc.recompute()
    assert m.OperationSuccess
    assert m.Shape.distToShape(Part.Vertex(V(11, 2, 3)))[0] < 1e-3


def test_morph_a_face(doc):
    face = _feat(doc, "F", _poly_face([(0, 0, 0), (20, 0, 0), (20, 20, 0), (0, 20, 0)]))
    m = GO.make_morph_object(doc)
    src = [V(0, 0, 0), V(20, 0, 0), V(0, 20, 0), V(0, 0, 20), V(10, 10, 0)]
    dst = [V(0, 0, 0), V(20, 0, 0), V(0, 20, 0), V(0, 0, 20), V(10, 10, 5)]
    m.Line1, m.Sources, m.Targets, m.Grid = (face, ["Face1"]), src, dst, 16
    doc.recompute()
    assert m.OperationSuccess and m.Shape.distToShape(Part.Vertex(V(10, 10, 5)))[0] < 0.05


def test_morph_input_validation(doc):
    line = _feat(doc, "L", Part.makeLine(V(0, 0, 0), V(20, 0, 0)))
    m = GO.make_morph_object(doc)
    m.Line1, m.Sources, m.Targets = (line, ["Edge1"]), _controls(), _controls()[:3]
    doc.recompute()
    assert not m.OperationSuccess and "AS_INPUT_INVALID" in _codes(m)
    n = GO.make_morph_object(doc, "N")
    n.Line1, n.Sources, n.Targets = (line, ["Edge1"]), _controls()[:3], _controls()[:3]
    doc.recompute()
    assert not n.OperationSuccess and "AS_INPUT_MISSING" in _codes(n)
    box = _feat(doc, "Box", Part.makeBox(1, 1, 1))
    s = GO.make_morph_object(doc, "S")
    s.Line1, s.Sources, s.Targets = (box, []), _controls(), _controls()
    doc.recompute()
    assert not s.OperationSuccess and "AS_UNSUPPORTED_SUPPORT" in _codes(s)


# ------------------------------------------------------------------------- Seat diabolo
def _frustum_area(r0, length, draft):
    r1 = r0 + length * math.tan(math.radians(draft))
    return math.pi * (r0 + r1) * math.hypot(length, r1 - r0)


def test_seat_walls_flare_away_from_the_joint(doc):
    c = _feat(doc, "J", Part.Wire([Part.makeCircle(10.0)]))
    s = GO.make_seat_diabolo_object(doc)
    s.Curve1, s.Draft, s.LengthUp, s.LengthDown = (c, ["Edge1"]), 10.0, 10.0, 6.0
    doc.recompute()
    assert s.OperationSuccess, [d.message_fr for d in load_diagnostics(s).items]
    expected = _frustum_area(10.0, 10.0, 10.0) + _frustum_area(10.0, 6.0, 10.0)
    assert abs(s.Shape.Area - expected) / expected < 1e-3
    bb = s.Shape.BoundBox
    assert abs(bb.ZMax - 10.0) < 1e-6 and abs(bb.ZMin + 6.0) < 1e-6
    assert bb.XMax > 11.5                                                           # wider at the top than the joint


def test_negative_draft_narrows(doc):
    c = _feat(doc, "J", Part.Wire([Part.makeCircle(10.0)]))
    s = GO.make_seat_diabolo_object(doc)
    s.Curve1, s.Draft, s.LengthUp, s.LengthDown = (c, ["Edge1"]), -10.0, 8.0, 0.0
    doc.recompute()
    assert s.OperationSuccess
    assert abs(s.Shape.Area - _frustum_area(10.0, 8.0, -10.0)) / s.Shape.Area < 1e-3


def test_seat_wall_is_trimmed_by_a_base_surface(doc):
    c = _feat(doc, "J", Part.Wire([Part.makeCircle(10.0)]))
    base = _feat(doc, "Base", Part.makePlane(100, 100, V(-50, -50, 6), V(0, 0, 1)))
    s = GO.make_seat_diabolo_object(doc)
    s.Curve1, s.BaseUp, s.Draft, s.LengthUp, s.LengthDown = (c, ["Edge1"]), (base, ["Face1"]), 10.0, 10.0, 0.0
    doc.recompute()
    assert s.OperationSuccess, [d.message_fr for d in load_diagnostics(s).items]
    assert abs(s.Shape.BoundBox.ZMax - 6.0) < 1e-3
    assert abs(s.Shape.Area - _frustum_area(10.0, 6.0, 10.0)) / s.Shape.Area < 5e-3


def test_seat_input_validation(doc):
    arc = _feat(doc, "Arc", Part.Wire([Part.makeCircle(10.0, V(0, 0, 0), V(0, 0, 1), 0, 180)]))
    s = GO.make_seat_diabolo_object(doc)
    s.Curve1 = (arc, ["Edge1"])
    doc.recompute()
    assert not s.OperationSuccess and "AS_CONTOUR_OPEN" in _codes(s)
    c = _feat(doc, "J", Part.Wire([Part.makeCircle(10.0)]))
    t = GO.make_seat_diabolo_object(doc, "T")
    t.Curve1, t.PullDirection = (c, ["Edge1"]), V(1, 0, 0)                           # joint not perpendicular to the pull
    doc.recompute()
    assert not t.OperationSuccess and "AS_UNSUPPORTED_SUPPORT" in _codes(t)
    u = GO.make_seat_diabolo_object(doc, "U")
    u.Curve1, u.Draft = (c, ["Edge1"]), 85.0
    doc.recompute()
    assert not u.OperationSuccess and "AS_INPUT_INVALID" in _codes(u)
