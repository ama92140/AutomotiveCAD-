# -*- coding: utf-8 -*-
"""Raccord d'arête (NX Match Edge) : G0, G1 et G2 sur cibles plane et cylindrique."""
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

import MatchEdge as ME  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASMatch_%s" % uuid.uuid4().hex[:8])
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def _feat(doc, name, shape):
    o = doc.addObject("Part::Feature", name)
    o.Shape = shape
    return o


def _report(obj):
    return next(d.data for d in load_diagnostics(obj).items if d.code == "AS_MATCH_REPORT")


def _patch(y0, z0, slope=0.4):
    """Patch over x 0..10, y0..y0+10 starting 1 mm off the target and leaving it with a slope : the edge to match is y = y0."""
    grid = [[V(2.5 * i, y0 + 2.5 * j, z0 + slope * 2.5 * j + 0.03 * (2.5 * j) ** 2 + 0.1 * math.sin(i)) for j in range(5)] for i in range(5)]
    surf = Part.BSplineSurface()
    surf.interpolate(grid)
    return surf.toShape()


def _edge_index(obj, y):
    return [i + 1 for i, e in enumerate(obj.Shape.Edges) if abs(e.BoundBox.YMin - y) < 1e-6 and abs(e.BoundBox.YMax - y) < 1e-6][0]


def _setup(doc, target_shape, target_edge_pick):
    plane = _feat(doc, "T", target_shape)
    patch = _feat(doc, "P", _patch(10.0, 1.0))
    m = ME.make_match_edge_object(doc)
    m.EditEdge = (patch, ["Edge%d" % _edge_index(patch, 10.0)])
    m.Target = (plane, target_edge_pick)
    return m, plane, patch


def test_g0_moves_the_boundary_onto_the_target_edge(doc):
    target = Part.makePlane(10, 10, V(0, 0, 0))
    plane = _feat(doc, "T", target)
    idx = [i + 1 for i, e in enumerate(plane.Shape.Edges) if abs(e.BoundBox.YMin - 10) < 1e-9 and abs(e.BoundBox.YMax - 10) < 1e-9][0]
    m, _p, _q = _setup(doc, target, ["Edge%d" % idx])
    m.Level = "G0"
    doc.recompute()
    assert m.OperationSuccess, [d.message_fr for d in load_diagnostics(m).items]
    rep = _report(m)
    assert rep["g0"] < 1e-3
    s = m.Shape.Faces[0].toNurbs().Faces[0].Surface
    assert abs(s.value(0.5, 0.0).z) < 1e-3 and abs(s.value(0.5, 0.0).y - 10.0) < 1e-3     # the boundary lies on the target edge
    bb = m.Shape.BoundBox
    assert bb.XMin < 1e-6 and abs(bb.XMax - 10.0) < 1e-6                                   # same extent as the original patch


def test_g1_makes_the_tangent_plane_that_of_the_target(doc):
    target = Part.makePlane(10, 10, V(0, 0, 0))
    plane = _feat(doc, "T", target)
    idx = [i + 1 for i, e in enumerate(plane.Shape.Edges) if abs(e.BoundBox.YMin - 10) < 1e-9 and abs(e.BoundBox.YMax - 10) < 1e-9][0]
    m, _p, _q = _setup(doc, target, ["Edge%d" % idx])
    m.Level = "G1"
    doc.recompute()
    assert m.OperationSuccess, [d.message_fr for d in load_diagnostics(m).items]
    rep = _report(m)
    assert rep["g0"] < 1e-3 and rep["g1"] < 0.5                                             # the plane target is flat, the patch leaves flat
    s = m.Shape.Faces[0].toNurbs().Faces[0].Surface
    for t in (0.0, 0.3, 0.7, 1.0):                                                          # independent check of the tangent plane
        n = s.normal(t, 0.0)
        assert abs(n.z) > math.cos(math.radians(0.5))


def test_g2_matches_the_normal_curvature_of_a_cylinder(doc):
    cyl = Part.makeCylinder(20.0, 10.0, V(0, 0, -20.0), V(1, 0, 0))
    face_index = [i + 1 for i, f in enumerate(cyl.Faces) if type(f.Surface).__name__ == "Cylinder"][0]
    cyl_obj = _feat(doc, "Cy", cyl)
    # the cylinder line at y = 10 would be off the patch : build the patch against the line y = 0, z = 0 of the cylinder instead
    patch = _feat(doc, "P", _patch(0.0, 0.5))
    m = ME.make_match_edge_object(doc)
    m.EditEdge = (patch, ["Edge%d" % _edge_index(patch, 0.0)])
    m.TargetType, m.Target = "Face", (cyl_obj, ["Face%d" % face_index])
    m.Level = "G2"
    doc.recompute()
    assert m.OperationSuccess, [d.message_fr for d in load_diagnostics(m).items]
    rep = _report(m)
    assert rep["g0"] < 0.01 and rep["g1"] < 1.0 and rep["g2"] < 0.005                         # curvature of the cylinder = 0.05
    s = m.Shape.Faces[0].toNurbs().Faces[0].Surface                                          # independent check of the curvature along y
    for t in (0.2, 0.5, 0.8):
        kmax, kmin = s.curvature(t, 0.0, "Max"), s.curvature(t, 0.0, "Min")
        dmax, _ = s.curvatureDirections(t, 0.0)
        c2 = (dmax.normalize().dot(App.Vector(0, 1, 0))) ** 2
        assert abs(abs(kmax * c2 + kmin * (1 - c2)) - 0.05) < 0.005


def test_validation(doc):
    m = ME.make_match_edge_object(doc)
    doc.recompute()
    assert not m.OperationSuccess and "AS_INPUT_MISSING" in [d.code for d in load_diagnostics(m).items]
    plane = _feat(doc, "T", Part.makePlane(10, 10))
    patch = _feat(doc, "P", _patch(10.0, 1.0))
    m.EditEdge = (patch, ["Edge1"])
    m.Target = (plane, ["Edge1"])
    m.FlowStart = "Iso U"
    doc.recompute()
    assert "AS_OPTION_NOT_APPLIED" in [d.code for d in load_diagnostics(m).items] or not m.OperationSuccess


def test_exact_inserts_knots_until_a_curved_target_is_met(doc):
    arc = _feat(doc, "Arc", Part.Edge(Part.Arc(V(0, 10, 0), V(5, 10, 3), V(10, 10, 0))))
    patch = _feat(doc, "P", _patch(10.0, 1.0))
    m = ME.make_match_edge_object(doc)
    m.EditEdge = (patch, ["Edge%d" % _edge_index(patch, 10.0)])
    m.TargetType, m.Target, m.Level = "Courbe", (arc, ["Edge1"]), "G0"
    doc.recompute()
    assert m.OperationSuccess, [d.message_fr for d in load_diagnostics(m).items]
    plain = _report(m)["g0"]
    m.Exact = True
    doc.recompute()
    exact = _report(m)["g0"]
    assert exact <= plain + 1e-12 and exact < 2e-3


def test_match_edge_panel(doc):
    import types
    import FeatureCatalog as FC
    entry = FC.BY_COMMAND["AdvancedSurface_MatchEdge"]
    assert entry.kind == "MatchEdge" and FC.nx_icon_for_command(entry.command) == "match_edge"
