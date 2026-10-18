# -*- coding: utf-8 -*-
"""Unfold / Develop / Simplify (P4) sous FreeCAD."""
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

import DevelopOps as D  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASDev_%s" % uuid.uuid4().hex[:8])
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def _codes(obj):
    return [d.code for d in load_diagnostics(obj).items]


def _feat(doc, name, shape):
    o = doc.addObject("Part::Feature", name)
    o.Shape = shape
    return o


def _cyl_patch(doc, angle=120.0, radius=10.0, height=6.0):
    cyl = Part.makeCylinder(radius, height, V(0, 0, 0), V(0, 0, 1), angle)
    face = [f for f in cyl.Faces if type(f.Surface).__name__ == "Cylinder"][0]
    return _feat(doc, "Cyl", face)


def _first_face(feat):
    return (feat, ["Face1"])


def test_develop_cylinder_patch_is_a_rectangle(doc):
    c = _cyl_patch(doc)
    d = D.make_develop_object(doc)
    d.Line1 = _first_face(c)
    doc.recompute()
    assert d.OperationSuccess, [x.message_fr for x in load_diagnostics(d).items]
    arc = 10.0 * math.radians(120.0)
    assert abs(d.Shape.Area - arc * 6.0) / (arc * 6.0) < 0.01
    bb = d.Shape.BoundBox
    assert abs(bb.ZLength) < 1e-6                                   # planar
    assert "AS_UNFOLD_REPORT" in _codes(d)


def test_develop_cone_sector_area(doc):
    cone = Part.makeCone(10.0, 4.0, 12.0, V(0, 0, 0), V(0, 0, 1), 180.0)
    face = [f for f in cone.Faces if type(f.Surface).__name__ == "Cone"][0]
    c = _feat(doc, "Cone", face)
    d = D.make_develop_object(doc)
    d.Line1 = _first_face(c)
    doc.recompute()
    assert d.OperationSuccess, [x.message_fr for x in load_diagnostics(d).items]
    slant = math.hypot(6.0, 12.0)
    expected = math.pi * (10.0 + 4.0) * slant / 2.0                  # half a frustum
    assert abs(d.Shape.Area - expected) / expected < 0.02


def test_develop_rejects_a_sphere(doc):
    sph = Part.makeSphere(10.0, V(0, 0, 0), V(0, 0, 1), -30, 30, 90)
    face = [f for f in sph.Faces if type(f.Surface).__name__ == "Sphere"][0]
    c = _feat(doc, "Sph", face)
    d = D.make_develop_object(doc)
    d.Line1 = _first_face(c)
    doc.recompute()
    assert not d.OperationSuccess and "AS_DEVELOP_NOT_DEVELOPABLE" in _codes(d)


def test_unfold_a_sphere_patch_reports_distortion(doc):
    sph = Part.makeSphere(10.0, V(0, 0, 0), V(0, 0, 1), -30, 30, 90)
    face = [f for f in sph.Faces if type(f.Surface).__name__ == "Sphere"][0]
    c = _feat(doc, "Sph", face)
    u = D.make_unfold_object(doc)
    u.Line1 = _first_face(c)
    doc.recompute()
    assert u.OperationSuccess and u.Shape.Faces
    d = [x for x in load_diagnostics(u).items if x.code in ("AS_UNFOLD_REPORT", "AS_UNFOLD_DISTORTION")][0]
    assert d.data["max_area"] > 0.001
    assert abs(u.Shape.Area - face.Area) / face.Area < 0.05          # area is preserved on average


def test_unfold_placement_follows_origin_and_direction(doc):
    c = _cyl_patch(doc)
    u = D.make_unfold_object(doc)
    u.Line1, u.Origin, u.ReferenceDirection = _first_face(c), V(100, 50, 7), V(0, 1, 0)
    doc.recompute()
    assert u.OperationSuccess
    bb = u.Shape.BoundBox
    assert abs(bb.ZMin - 7.0) < 1e-6 and abs(bb.ZMax - 7.0) < 1e-6
    assert bb.XMin > 90.0 and bb.YMin > 40.0


def test_unfold_bad_inputs(doc):
    u = D.make_unfold_object(doc)
    doc.recompute()
    assert not u.OperationSuccess and "AS_INPUT_MISSING" in _codes(u)
    c = _cyl_patch(doc)
    v = D.make_unfold_object(doc, "U2")
    v.Line1, v.ReferenceDirection = _first_face(c), V(0, 0, 1)
    doc.recompute()
    assert not v.OperationSuccess and "AS_INPUT_INVALID" in _codes(v)


def test_simplify_merges_coplanar_faces_and_reports_deviation(doc):
    a = Part.makePlane(10, 10)
    b = Part.makePlane(10, 10, V(10, 0, 0))
    sh = Part.Shell([a, b])
    sh.sewShape(1e-6)
    o = _feat(doc, "Sh", sh)
    s = D.make_simplify_object(doc)
    s.Elements = [(o, [""])]
    doc.recompute()
    assert s.OperationSuccess and len(s.Shape.Faces) == 1 and abs(s.Shape.Area - 200.0) < 1e-9
    info = [x for x in load_diagnostics(s).items if x.code == "AS_SIMPLIFY_DONE"][0]
    assert info.data["faces_before"] == 2 and info.data["faces_after"] == 1 and info.data["deviation"] < 1e-6


def test_simplify_leaves_non_mergeable_faces(doc):
    box = _feat(doc, "Box", Part.makeBox(5, 5, 5))
    s = D.make_simplify_object(doc)
    s.Elements = [(box, [""])]
    doc.recompute()
    assert s.OperationSuccess and len(s.Shape.Faces) == 6
