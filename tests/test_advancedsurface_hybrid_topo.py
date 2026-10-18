# -*- coding: utf-8 -*-
"""Opérations hybrides P2 (Extrapolate, Untrim, Disassemble, Invert, Near) sous FreeCAD."""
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

import HybridTopo as T  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASTopo_%s" % uuid.uuid4().hex[:8])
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


# ------------------------------------------------------------------------- pure
def test_extend_curve_g1_line():
    import numpy as np
    r = T.extend_curve(np.zeros(3), np.array([1.0, 0, 0]), np.zeros(3), 4.0, "G1")
    assert r[0] == "line" and np.allclose(r[2], [4, 0, 0])


def test_extend_curve_g2_matches_circle():
    import numpy as np
    # circle radius 5 at (5,0,0) heading +y, curvature vector toward the centre (-x)
    r = T.extend_curve(np.array([5.0, 0, 0]), np.array([0, 1.0, 0]), np.array([-0.2, 0, 0]), 5 * math.pi / 2, "G2")
    assert r[0] == "arc"
    assert np.allclose(r[3], [0, 5, 0], atol=1e-9) and np.allclose(r[2], [5 * math.cos(math.pi / 4), 5 * math.sin(math.pi / 4), 0], atol=1e-9)


# ------------------------------------------------------------------------- Extrapolate
def test_extrapolate_curve_line_and_assemble(doc):
    c = _feat(doc, "L", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    e = T.make_extrapolate_object(doc)
    e.Line1, e.Length = (c, ["Edge1"]), 4.0
    doc.recompute()
    assert e.OperationSuccess and abs(e.Shape.Length - 4.0) < 1e-9
    assert (e.Shape.Vertexes[0].Point - V(10, 0, 0)).Length < 1e-9 or (e.Shape.Vertexes[-1].Point - V(10, 0, 0)).Length < 1e-9
    e.Assemble = True
    doc.recompute()
    assert abs(e.Shape.Length - 14.0) < 1e-9 and e.Shape.ShapeType == "Wire"


def test_extrapolate_arc_g2_stays_on_circle(doc):
    arc = _feat(doc, "A", Part.Arc(V(5, 0, 0), V(5 * math.cos(0.4), 5 * math.sin(0.4), 0),
                                   V(5 * math.cos(0.8), 5 * math.sin(0.8), 0)).toShape())
    e = T.make_extrapolate_object(doc)
    e.Line1, e.Length, e.Continuity = (arc, ["Edge1"]), 2.0, "G2"
    doc.recompute()
    assert e.OperationSuccess
    ed = e.Shape.Edges[0]
    for u in (ed.FirstParameter, (ed.FirstParameter + ed.LastParameter) / 2, ed.LastParameter):
        p = ed.valueAt(u)
        assert abs(math.hypot(p.x, p.y) - 5.0) < 1e-6


def test_extrapolate_cylinder_edge_keeps_cylinder(doc):
    cyl = _feat(doc, "Cyl", Part.makeCylinder(5.0, 10.0).Faces[0:1][0])
    top = [i + 1 for i, ed in enumerate(cyl.Shape.Edges) if abs(ed.CenterOfMass.z - 10.0) < 1e-6 and ed.Length > 1][0]
    e = T.make_extrapolate_object(doc)
    e.Line1, e.Length = (cyl, ["Edge%d" % top]), 4.0
    doc.recompute()
    assert e.OperationSuccess and e.Shape.Faces
    f = e.Shape.Faces[0]
    assert abs(f.BoundBox.ZMax - 14.0) < 1e-2
    for (u, v) in ((0.3, 0.5), (1.1, 0.9), (2.5, 0.1)):
        u0, u1, v0, v1 = f.ParameterRange
        p = f.valueAt(u0 + (u1 - u0) * (u / 3.0 if u > 1 else u), v0 + (v1 - v0) * v)
        assert abs(math.hypot(p.x, p.y) - 5.0) < 1e-3


def test_extrapolate_surface_g2_downgraded_error(doc):
    cyl = _feat(doc, "Cyl", Part.makeCylinder(5.0, 10.0).Faces[0])
    top = [i + 1 for i, ed in enumerate(cyl.Shape.Edges) if abs(ed.CenterOfMass.z - 10.0) < 1e-6 and ed.Length > 1][0]
    e = T.make_extrapolate_object(doc)
    e.Line1, e.Continuity = (cyl, ["Edge%d" % top]), "G2"
    doc.recompute()
    assert not e.OperationSuccess and "AS_CONTINUITY_DOWNGRADED" in _codes(e)


def test_extrapolate_bad_length(doc):
    c = _feat(doc, "L", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    e = T.make_extrapolate_object(doc)
    e.Line1, e.Length = (c, ["Edge1"]), 0.0
    doc.recompute()
    assert not e.OperationSuccess and "AS_INPUT_INVALID" in _codes(e)


# ------------------------------------------------------------------------- Untrim
def test_untrim_sphere_patch(doc):
    sph = Part.makeSphere(10.0, V(0, 0, 0), V(0, 0, 1), 0, 90, 360)             # northern hemisphere face
    f = [x for x in sph.Faces if type(x.Surface).__name__ == "Sphere"][0]
    o = _feat(doc, "F", f)
    u = T.make_untrim_object(doc)
    u.Line1 = (o, ["Face1"]) if len(o.Shape.Faces) == 1 else (o, ["Face1"])
    doc.recompute()
    assert u.OperationSuccess
    assert abs(u.Shape.Area - 4 * math.pi * 100.0) < 1.0


# ------------------------------------------------------------------------- Disassemble / Invert / Near
def test_disassemble_box_faces(doc):
    b = _feat(doc, "B", Part.makeBox(1, 2, 3))
    d = T.make_disassemble_object(doc)
    d.Elements = [(b, [""])]
    doc.recompute()
    assert d.OperationSuccess and len(d.Shape.Faces) == 6


def test_invert_edge_and_face(doc):
    ln = _feat(doc, "L", Part.makeLine(V(0, 0, 0), V(5, 0, 0)))
    i = T.make_invert_object(doc)
    i.Line1 = (ln, ["Edge1"])
    doc.recompute()
    e = i.Shape.Edges[0]
    assert e.Orientation != ln.Shape.Edges[0].Orientation
    f = _feat(doc, "F", Part.makePlane(4, 4))
    j = T.make_invert_object(doc, "J")
    j.Line1 = (f, ["Face1"])
    doc.recompute()
    n0 = f.Shape.Faces[0].normalAt(0.5, 0.5)
    n1 = j.Shape.Faces[0].normalAt(0.5, 0.5)
    assert n0.dot(n1) < -0.99


def test_near_picks_closest_face(doc):
    b = _feat(doc, "B", Part.makeBox(10, 10, 10))
    n = T.make_near_object(doc)
    n.Line1, n.Point1 = (b, [""]), V(20, 5, 5)
    doc.recompute()
    assert n.OperationSuccess and abs(n.Shape.Faces[0].CenterOfMass.x - 10.0) < 1e-9


def test_near_to_element(doc):
    b = _feat(doc, "B", Part.makeBox(10, 10, 10))
    r = _feat(doc, "R", Part.makeLine(V(5, 5, -5), V(5, 5, -2)))
    n = T.make_near_object(doc)
    n.Line1, n.Line2 = (b, [""]), (r, ["Edge1"])
    doc.recompute()
    assert n.OperationSuccess and abs(n.Shape.Faces[0].CenterOfMass.z) < 1e-9
