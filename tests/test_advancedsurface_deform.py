# -*- coding: utf-8 -*-
"""Déformations : glisser le long d'une courbe, déplacement progressif, déformations globales (torsion, effilement, flexion, étirement)."""
from __future__ import annotations

import math
import sys
import uuid
from pathlib import Path

import numpy as np
import pytest

App = pytest.importorskip("FreeCAD")
Part = pytest.importorskip("Part")

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _as_paths import prefer_repo_modules  # noqa: E402

prefer_repo_modules(REPO_ROOT)

import DeformOps as DO  # noqa: E402
from advanced_surface_core import deform as DF  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASDef_%s" % uuid.uuid4().hex[:8])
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


def _report(obj):
    return next(d.data for d in load_diagnostics(obj).items if d.code == "AS_DEFORM_REPORT")


def _line_curve(a, b):
    c = Part.BSplineCurve()
    c.interpolate([V(*a), V(*[(x + y) / 2 for x, y in zip(a, b)]), V(*b)])
    return c.toShape()


# ------------------------------------------------------------------------- core fields
def test_twist_taper_stretch_and_bend_move_the_end_of_a_bar_as_expected():
    bar = np.array([[10.0, 0.0, 100.0]])
    o, z = (0, 0, 0), (0, 0, 1)
    assert DF.twist(bar, o, z, 0, 100, 90)[0] == pytest.approx([0.0, 10.0, 100.0], abs=1e-9)
    assert DF.taper(bar, o, z, 0, 100, 0.5)[0] == pytest.approx([5.0, 0.0, 100.0], abs=1e-9)
    assert DF.stretch(bar, o, z, 0, 50, 2.0)[0] == pytest.approx([10.0, 0.0, 150.0], abs=1e-9)
    axis = np.array([[0.0, 0.0, 100.0], [0.0, 0.0, -20.0], [0.0, 0.0, 150.0]])
    radius = 100.0 / math.radians(90.0)
    bent = DF.bend(axis, o, z, 0, 100, 90, (1, 0, 0))
    assert bent[0] == pytest.approx([radius, 0.0, radius], abs=1e-6)                   # the axis becomes a quarter of circle
    assert bent[1] == pytest.approx([0.0, 0.0, -20.0]) and bent[2] == pytest.approx([radius + 50.0, 0.0, radius], abs=1e-6)
    assert DF.bend(axis[:1], o, z, 0, 100, -90, (1, 0, 0))[0] == pytest.approx([-radius, 0.0, radius], abs=1e-6)
    with pytest.raises(ValueError):
        DF.bend(axis, o, z, 0, 100, 30, (0, 0, 1))                                      # bend direction along the axis


def test_soft_move_has_full_effect_at_the_centre_and_none_beyond_the_radius():
    pts = np.array([[0.0, 0.0, 0.0], [10.0, 0.0, 0.0], [20.0, 0.0, 0.0], [50.0, 0.0, 0.0]])
    out = DF.soft_move(pts, (0, 0, 0), (0, 0, 8), 20.0)
    assert out[0, 2] == pytest.approx(8.0) and 0.0 < out[1, 2] < 8.0 and out[2, 2] == pytest.approx(0.0) and out[3, 2] == 0.0


def test_frames_do_not_twist_along_a_planar_curve_and_the_flow_keeps_distances():
    ref = np.array([[x, 0.0, 0.0] for x in np.linspace(0, 100, 300)])
    radius = 100.0 / (math.pi / 2)
    tgt = np.array([[radius * math.sin(a), radius - radius * math.cos(a), 0.0] for a in np.linspace(0, math.pi / 2, 300)])
    t, n, b = DF.rotation_minimising_frames(tgt)
    assert np.allclose(np.abs(n[:, 2]), 1.0, atol=1e-6)                                  # the normal stays along z on a planar curve
    flow = DF.FlowMap(ref, tgt)
    q = flow(np.array([[50.0, 2.0, 0.0], [50.0, 0.0, 7.0], [120.0, 0.0, 0.0]]))
    assert np.linalg.norm(q[0] - [0.0, radius, 0.0]) == pytest.approx(radius - 2.0, abs=1e-3)       # 2 mm to the left = 2 mm inward
    assert q[1][2] == pytest.approx(7.0, abs=1e-6)
    assert np.linalg.norm(q[2] - [radius, radius, 0.0]) == pytest.approx(20.0, abs=0.1)                      # beyond the end: straight on
    unstretched = DF.FlowMap(ref, tgt[::4], stretch=False)
    assert unstretched(np.array([[60.0, 0.0, 0.0]])).shape == (1, 3)


# ------------------------------------------------------------------------- features
def test_flow_a_plate_onto_an_arc(doc):
    plate = _feat(doc, "Plate", Part.makePlane(100, 10, V(0, -5, 0), V(0, 0, 1)))
    radius = 100.0 / (math.pi / 2)
    ref = _feat(doc, "Ref", Part.makeLine(V(0, 0, 0), V(100, 0, 0)))
    arc = _feat(doc, "Arc", Part.Arc(V(0, 0, 0), V(radius * math.sin(math.pi / 4), radius - radius * math.cos(math.pi / 4), 0),
                                     V(radius, radius, 0)).toShape())
    f = DO.make_flow_object(doc)
    f.Elements, f.ReferenceCurve, f.TargetCurve = [(plate, ["Face1"])], (ref, ["Edge1"]), (arc, ["Edge1"])
    f.Density = 30
    doc.recompute()
    assert f.OperationSuccess, _codes(f)
    face = f.Shape.Faces[0]
    centre = V(0.0, radius, 0.0)
    near = Part.Vertex(centre).distToShape(face)
    assert near[0] == pytest.approx(radius - 5.0, abs=0.3)                             # the inner edge of the plate is 5 mm inside the arc
    assert _report(f)["approximation"] < 0.5


def test_flow_validation_and_curves_without_faces(doc):
    ref = _feat(doc, "Ref", Part.makeLine(V(0, 0, 0), V(100, 0, 0)))
    tgt = _feat(doc, "Tgt", _line_curve((0, 0, 0), (0, 100, 0)))
    wire = _feat(doc, "Wire", Part.makeLine(V(10, 5, 0), V(90, 5, 0)))
    f = DO.make_flow_object(doc)
    f.Elements, f.ReferenceCurve, f.TargetCurve = [(wire, ["Edge1"])], (ref, ["Edge1"]), (tgt, ["Edge1"])
    doc.recompute()
    assert f.OperationSuccess, _codes(f)
    edge = f.Shape.Edges[0]
    assert edge.valueAt(edge.FirstParameter) == pytest.approx(V(-5.0, 10.0, 0.0), abs=0.05)                  # 5 mm to the left of the reference
    g = DO.make_flow_object(doc, "G")
    doc.recompute()
    assert not g.OperationSuccess
    f.Density = 2
    doc.recompute()
    assert not f.OperationSuccess and "AS_INPUT_INVALID" in _codes(f)


def test_soft_move_a_plane_keeps_its_edges_and_raises_its_middle(doc):
    plane = _feat(doc, "P", Part.makePlane(100, 100, V(-50, -50, 0), V(0, 0, 1)))
    s = DO.make_soft_move_object(doc)
    s.Elements = [(plane, ["Face1"])]
    s.Center, s.Target, s.Distance, s.Density = V(0, 0, 0), V(0, 0, 6), 40.0, 20
    doc.recompute()
    assert s.OperationSuccess, _codes(s)
    face = s.Shape.Faces[0]
    u0, u1, v0, v1 = face.ParameterRange
    top = max(face.valueAt(u, v).z for u in np.linspace(u0, u1, 21) for v in np.linspace(v0, v1, 21))
    assert 5.0 < top <= 6.0 + 1e-6
    assert face.valueAt(u0, v0).z == pytest.approx(0.0, abs=1e-9) and face.valueAt(u1, 0.5 * (v0 + v1)).z == pytest.approx(0.0, abs=1e-9)
    s.Distance = 0.0
    doc.recompute()
    assert not s.OperationSuccess and "AS_INPUT_INVALID" in _codes(s)
    s.Distance, s.Target = 40.0, V(0, 0, 0)
    doc.recompute()
    assert not s.OperationSuccess and "AS_INPUT_INVALID" in _codes(s)


def test_global_deformations_of_a_bar(doc):
    bar = _feat(doc, "Bar", Part.makeLine(V(10, 0, 0), V(10, 0, 100)))
    g = DO.make_global_deform_object(doc)
    g.Elements = [(bar, ["Edge1"])]
    g.Mode, g.Angle, g.RangeEnd, g.Density = "Torsion", 90.0, 100.0, 40
    doc.recompute()
    assert g.OperationSuccess, _codes(g)
    edge = g.Shape.Edges[0]
    end = edge.valueAt(edge.LastParameter)
    assert end == pytest.approx(V(0.0, 10.0, 100.0), abs=0.01) and _report(g)["approximation"] < 0.3
    g.Mode, g.Factor = "Effilement", 0.5
    doc.recompute()
    end = g.Shape.Edges[0].valueAt(g.Shape.Edges[0].LastParameter)
    assert g.OperationSuccess and end == pytest.approx(V(5.0, 0.0, 100.0), abs=0.01)
    g.Mode, g.Factor, g.RangeEnd = "Étirement", 2.0, 50.0
    doc.recompute()
    end = g.Shape.Edges[0].valueAt(g.Shape.Edges[0].LastParameter)
    assert g.OperationSuccess and end.z == pytest.approx(150.0, abs=0.01)
    g.Mode, g.Angle, g.RangeEnd, g.BendDirection = "Flexion", 90.0, 100.0, V(1, 0, 0)
    g.AxisOrigin = V(10, 0, 0)
    doc.recompute()
    assert g.OperationSuccess, _codes(g)
    radius = 100.0 / math.radians(90.0)
    end = g.Shape.Edges[0].valueAt(g.Shape.Edges[0].LastParameter)
    assert end == pytest.approx(V(10.0 + radius, 0.0, radius), abs=0.05)
    g.RangeEnd = -5.0
    doc.recompute()
    assert not g.OperationSuccess and "AS_INPUT_INVALID" in _codes(g)


def test_global_bend_of_a_plate_follows_the_arc_and_reports_its_approximation(doc):
    plate = _feat(doc, "Plate", Part.makePlane(20, 100, V(-10, 0, 0), V(0, -1, 0), V(1, 0, 0)))                # x in [-10, 10], z in [0, 100]
    b = DO.make_global_deform_object(doc)
    b.Elements = [(plate, ["Face1"])]
    b.Mode, b.Angle, b.RangeStart, b.RangeEnd, b.BendDirection, b.Density = "Flexion", 90.0, 0.0, 100.0, V(1, 0, 0), 30
    doc.recompute()
    assert b.OperationSuccess, _codes(b)
    face = b.Shape.Faces[0]
    radius = 100.0 / math.radians(90.0)
    centre = V(radius, 0.0, 0.0)
    # every point of the plate keeps its distance (radius - x) from the centre of the bend
    u0, u1, v0, v1 = face.ParameterRange
    distances = [(face.valueAt(u, v) - centre).Length for u in np.linspace(u0, u1, 9) for v in np.linspace(v0, v1, 9)]
    assert min(distances) == pytest.approx(radius - 10.0, abs=0.2) and max(distances) == pytest.approx(radius + 10.0, abs=0.2)
    assert _report(b)["approximation"] < 0.5
