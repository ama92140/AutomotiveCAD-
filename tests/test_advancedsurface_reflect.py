# -*- coding: utf-8 -*-
"""Ligne de reflet sous FreeCAD."""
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

import ReflectLine as RLN  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector
R = 10.0


@pytest.fixture
def doc():
    doc = App.newDocument("ASRefl_%s" % uuid.uuid4().hex[:8])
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


def _sphere(doc):
    sph = Part.makeSphere(R)
    return _feat(doc, "S", [f for f in sph.Faces if type(f.Surface).__name__ == "Sphere"][0])


def _line(doc, support, **kw):
    r = RLN.make_reflect_line_object(doc)
    r.Face1 = (support, ["Face1"])
    for k, v in kw.items():
        setattr(r, k, v)
    doc.recompute()
    return r


def _points(shape, n=25):
    pts = []
    for e in shape.Edges:
        pts.extend(e.valueAt(e.FirstParameter + (e.LastParameter - e.FirstParameter) * k / (n - 1)) for k in range(n))
    return pts


def test_cylindrical_reflect_line_on_a_sphere_is_a_parallel(doc):
    r = _line(doc, _sphere(doc), Direction=V(0, 0, 1), Angle=60.0)
    assert r.OperationSuccess, [d.message_fr for d in load_diagnostics(r).items]
    pts = _points(r.Shape)
    assert all(abs(p.z - R * math.cos(math.radians(60.0))) < 1e-4 for p in pts)          # n.z = z / R = cos 60
    assert all(abs(p.Length - R) < 1e-4 for p in pts)                                     # on the sphere
    assert "AS_REFLECT_BUILT" in _codes(r)


def test_conical_silhouette_of_a_sphere(doc):
    r = _line(doc, _sphere(doc), SubType="Conique", Origin=V(0, 0, 2 * R), Angle=90.0)
    assert r.OperationSuccess
    assert all(abs(p.z - R / 2.0) < 1e-4 for p in _points(r.Shape))


def test_tangent_reference_gives_the_complementary_line(doc):
    s = _sphere(doc)
    a = _line(doc, s, Angle=60.0, AngleReference="Normal")
    b = _line(doc, s, Angle=30.0, AngleReference="Tangent")
    za = {round(p.z, 4) for p in _points(a.Shape, 5)}
    zb = {round(p.z, 4) for p in _points(b.Shape, 5)}
    assert za == zb


def test_a_family_of_lines(doc):
    r = _line(doc, _sphere(doc), Angle=30.0, Count=4, AngleStep=20.0)
    assert r.OperationSuccess and len(r.Shape.Edges) == 4
    heights = sorted(round(e.valueAt(e.FirstParameter).z, 3) for e in r.Shape.Edges)
    expected = sorted(round(R * math.cos(math.radians(a)), 3) for a in (30, 50, 70, 90))
    assert heights == expected


def test_two_lines_on_a_cylinder(doc):
    cyl = Part.makeCylinder(R, 20.0)
    face = [f for f in cyl.Faces if type(f.Surface).__name__ == "Cylinder"][0]
    r = _line(doc, _feat(doc, "C", face), Direction=V(1, 0, 0), Angle=60.0)
    assert r.OperationSuccess and len(r.Shape.Edges) == 2
    for e in r.Shape.Edges:
        assert abs(e.Length - 20.0) < 1e-3                                                # vertical generatrices


def test_reflect_line_is_cut_to_the_trimmed_face(doc):
    sph = Part.makeSphere(R, V(0, 0, 0), V(0, 0, 1), -90, 90, 180)                        # half sphere: y >= 0 side
    face = [f for f in sph.Faces if type(f.Surface).__name__ == "Sphere"][0]
    r = _line(doc, _feat(doc, "H", face), Angle=60.0)
    assert r.OperationSuccess
    assert all(p.y > -1e-3 for p in _points(r.Shape)) or all(p.x > -1e-3 for p in _points(r.Shape))
    full = _line(doc, _sphere(doc), Angle=60.0)
    assert r.Shape.Length < 0.75 * full.Shape.Length


def test_no_line_on_a_plane_for_a_different_angle(doc):
    plane = _feat(doc, "P", Part.makePlane(10, 10))
    r = _line(doc, plane, Direction=V(0, 0, 1), Angle=40.0)
    assert not r.OperationSuccess and "AS_NO_REFLECT_LINE" in _codes(r)


def test_input_validation(doc):
    r = RLN.make_reflect_line_object(doc)
    doc.recompute()
    assert not r.OperationSuccess and "AS_INPUT_MISSING" in _codes(r)
    s = _sphere(doc)
    bad = _line(doc, s, Direction=V(0, 0, 0))
    assert not bad.OperationSuccess and "AS_INPUT_INVALID" in _codes(bad)
    zero = _line(doc, s, Count=0)
    assert not zero.OperationSuccess and "AS_INPUT_INVALID" in _codes(zero)
