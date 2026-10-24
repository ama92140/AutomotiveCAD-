# -*- coding: utf-8 -*-
"""Écart de points à des surfaces : statistiques, écarts signés, maillage, nuage de points."""
from __future__ import annotations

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

import ColorMapView as CMV  # noqa: E402
import DeviationOps as DO  # noqa: E402
from advanced_surface_core import colormap as CM  # noqa: E402
from advanced_surface_core import deviation as DV  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASDev_%s" % uuid.uuid4().hex[:8])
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
    return next(d.data for d in load_diagnostics(obj).items if d.code == "AS_DEVIATION_REPORT")


def _plane(doc):
    return _feat(doc, "P", Part.makePlane(100, 100))                                 # z = 0, normal +z


def _points(doc, zs):
    shapes = [Part.Vertex(V(10.0 + 7.0 * i, 20.0 + 3.0 * i, z)) for i, z in enumerate(zs)]
    return _feat(doc, "Pts", Part.Compound(shapes))


# ------------------------------------------------------------------------- core
def test_statistics_of_known_deviations():
    s = DV.statistics([0.0, 0.1, 0.2, 0.3, 1.0], 0.15, 0.5)
    assert s["count"] == 5 and s["mean"] == pytest.approx(0.32) and s["median"] == pytest.approx(0.2) and s["max"] == 1.0
    assert s["good"] == pytest.approx(0.4) and s["bad"] == pytest.approx(0.2)
    assert DV.statistics([np.nan], 0.1, 0.5) == {"count": 0}
    signed = DV.statistics([-0.4, 0.4], 0.1, 0.3)
    assert signed["mean"] == pytest.approx(0.0) and signed["max_abs"] == pytest.approx(0.4) and signed["bad"] == 1.0


def test_nearest_points_and_signed_distance():
    targets = np.array([[0.0, 0.0, 0.0], [10.0, 0.0, 0.0]])
    d, i = DV.nearest(np.array([[1.0, 0.0, 0.0], [9.0, 1.0, 0.0]]), targets)
    assert list(i) == [0, 1] and d == pytest.approx([1.0, math_sqrt2()])
    points = np.array([[0.0, 0.0, 2.0], [0.0, 0.0, -3.0]])
    closest = np.zeros((2, 3))
    normals = np.array([[0.0, 0.0, 1.0]] * 2)
    assert list(DV.signed_distance(points, closest, normals, np.array([2.0, 3.0]))) == [2.0, -3.0]


def math_sqrt2():
    return float(np.sqrt(2.0))


# ------------------------------------------------------------------------- feature
def test_deviation_of_vertices_to_a_plane_is_exact_and_signed_on_request(doc):
    plane, pts = _plane(doc), _points(doc, [0.0, 0.2, -0.3, 0.6])
    d = DO.make_point_deviation_object(doc)
    d.Points, d.Surfaces = [(pts, [""])], [(plane, ["Face1"])]
    doc.recompute()
    assert d.OperationSuccess, _codes(d)
    r = _report(d)
    assert r["method"] == "exact" and r["count"] == 4 and r["max"] == pytest.approx(0.6) and r["mean"] == pytest.approx(0.275)
    assert r["good"] == pytest.approx(0.25) and r["bad"] == pytest.approx(0.25)                   # 0.0 good ; 0.6 bad (>= 0.5)
    assert len(d.Shape.childShapes()) == 4 and list(d.DeviationValues) == pytest.approx([0.0, 0.2, 0.3, 0.6])
    d.Signed = True
    doc.recompute()
    assert list(d.DeviationValues) == pytest.approx([0.0, 0.2, -0.3, 0.6]) and _report(d)["min"] == pytest.approx(-0.3)


def test_ignore_distance_indicators_and_validation(doc):
    plane, pts = _plane(doc), _points(doc, [0.1, 0.2, 5.0, 0.4])
    d = DO.make_point_deviation_object(doc)
    d.Points, d.Surfaces = [(pts, [""])], [(plane, ["Face1"])]
    d.Ignore, d.Indicators = 1.0, True
    doc.recompute()
    assert d.OperationSuccess and _report(d)["count"] == 3 and _report(d)["ignored"] == 1
    assert len([c for c in d.Shape.childShapes() if c.ShapeType == "Vertex"]) == 3 and len(d.Shape.Edges) == 3                             # one indicator per point off the plane
    d.Ignore = 0.01
    doc.recompute()
    assert not d.OperationSuccess and "AS_INPUT_INVALID" in _codes(d)
    d.Ignore, d.Bad = 0.0, 0.05                                                                   # bad must exceed good
    doc.recompute()
    assert not d.OperationSuccess and "AS_INPUT_INVALID" in _codes(d)
    empty = DO.make_point_deviation_object(doc, "E")
    doc.recompute()
    assert not empty.OperationSuccess


def test_deviation_of_a_mesh_cloud_uses_the_fine_mesh_beyond_the_exact_limit(doc):
    plane = _plane(doc)
    rng = np.random.default_rng(4)
    xy = rng.uniform(5, 95, (DO.EXACT_LIMIT + 500, 2))
    z = 0.05 * np.sin(xy[:, 0] / 7.0)
    cloud = _feat(doc, "Cloud", Part.Compound([Part.Vertex(V(float(x), float(y), float(h))) for (x, y), h in zip(xy, z)]))
    d = DO.make_point_deviation_object(doc)
    d.Points, d.Surfaces = [(cloud, [""])], [(plane, ["Face1"])]
    d.MaxPoints = 6000
    doc.recompute()
    assert d.OperationSuccess, _codes(d)
    r = _report(d)
    assert r["method"] == "mesh" and r["count"] == DO.EXACT_LIMIT + 500
    assert r["max"] == pytest.approx(0.05, abs=0.02) and r["good"] > 0.9
    d.MaxPoints = 1000
    doc.recompute()
    assert _report(d)["count"] <= 1000 and _report(d)["subsampled_from"] == DO.EXACT_LIMIT + 500


def test_deviation_from_a_mesh_object_and_curve_sampling(doc):
    Mesh = pytest.importorskip("Mesh")
    plane = _plane(doc)
    mesh = doc.addObject("Mesh::Feature", "M")
    mesh.Mesh = Mesh.Mesh([[(10, 10, 0.2), (20, 10, 0.2), (10, 20, 0.2)]])
    d = DO.make_point_deviation_object(doc)
    d.Points, d.Surfaces = [(mesh, [""])], [(plane, ["Face1"])]
    doc.recompute()
    assert d.OperationSuccess and _report(d)["count"] == 3 and _report(d)["max"] == pytest.approx(0.2)
    line = _feat(doc, "L", Part.makeLine(V(10, 10, 0.3), V(50, 10, 0.3)))
    e = DO.make_point_deviation_object(doc, "E2")
    e.Points, e.Surfaces = [(line, ["Edge1"])], [(plane, ["Face1"])]
    doc.recompute()
    assert e.OperationSuccess and _report(e)["count"] == 40 and _report(e)["max"] == pytest.approx(0.3)


def test_deviation_overlay_is_built_with_coin():
    coin = pytest.importorskip("pivy.coin")
    pts = [(0, 0, 0), (1, 0, 0), (2, 0, 0)]
    rgb = CM.ramp([0.0, 0.3, 0.9], 0.1, 0.5)
    group = CMV.scene_with_points(pts, rgb)
    kinds = [type(group.getChild(i)).__name__ for i in range(group.getNumChildren())]
    assert isinstance(group, coin.SoSeparator) and kinds[-1] == "SoPointSet" and "SoMaterial" in kinds


def test_closest_point_on_triangles_covers_the_face_the_edges_and_the_corners():
    a, b, c = (np.array([[0.0, 0.0, 0.0]]), np.array([[4.0, 0.0, 0.0]]), np.array([[0.0, 4.0, 0.0]]))
    cases = {(1.0, 1.0, 2.0): (1.0, 1.0, 0.0), (2.0, -3.0, 1.0): (2.0, 0.0, 0.0), (-1.0, -1.0, 0.0): (0.0, 0.0, 0.0),
             (5.0, 5.0, 0.0): (2.0, 2.0, 0.0), (-2.0, 1.0, 0.0): (0.0, 1.0, 0.0), (6.0, -1.0, 0.0): (4.0, 0.0, 0.0)}
    for p, expected in cases.items():
        assert DV.closest_on_triangles(np.array([p]), a, b, c)[0] == pytest.approx(expected)


def test_nearest_on_a_mesh_beats_the_nearest_vertex():
    vertices = np.array([[0.0, 0.0, 0.0], [10.0, 0.0, 0.0], [10.0, 10.0, 0.0], [0.0, 10.0, 0.0]])
    tris = np.array([[0, 1, 2], [0, 2, 3]])
    d, closest, tri = DV.nearest_on_mesh(np.array([[5.0, 4.0, 0.7]]), vertices, tris)
    assert d[0] == pytest.approx(0.7) and closest[0] == pytest.approx([5.0, 4.0, 0.0])
    assert DV.nearest(np.array([[5.0, 4.0, 0.7]]), vertices)[0][0] > 5.0                         # the nearest vertex is far away
