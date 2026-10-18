# -*- coding: utf-8 -*-
"""Opérations hybrides P2 (Join, Split, Trim, Healing) sous FreeCAD."""
from __future__ import annotations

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

import HybridOps as H  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASHyb_%s" % uuid.uuid4().hex[:8])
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


def _line(doc, name, a, b):
    return _feat(doc, name, Part.makeLine(V(*a), V(*b)))




# ------------------------------------------------------------------------- Join
def test_join_curves_with_gap_and_reversed_edge(doc):
    a = _line(doc, "A", (0, 0, 0), (10, 0, 0))
    b = _line(doc, "B", (20, 5, 0), (10.0004, 0, 0))          # reversed + 0.4 µm gap
    c = _line(doc, "C", (20, 5, 0), (30, 5, 0))
    j = H.make_join_object(doc)
    j.Tolerance = 0.001
    j.Elements = [(a, [""]), (b, [""]), (c, [""])]
    doc.recompute()
    assert j.OperationSuccess and j.Shape.ShapeType == "Wire"
    assert len(j.Shape.Edges) == 3 and abs(j.Shape.Length - (10 + (10 ** 2 + 5 ** 2) ** 0.5 + 10)) < 1e-3
    assert not j.Shape.isClosed()


def test_join_gap_over_tolerance_is_error(doc):
    a = _line(doc, "A", (0, 0, 0), (10, 0, 0))
    b = _line(doc, "B", (10.5, 0, 0), (20, 0, 0))
    j = H.make_join_object(doc)
    j.Tolerance = 0.001
    j.Elements = [(a, [""]), (b, [""])]
    doc.recompute()
    assert not j.OperationSuccess and "AS_JOIN_DISCONNECTED" in _codes(j)


def test_join_closes_loop(doc):
    pts = [(0, 0, 0), (10, 0, 0), (10, 10, 0), (0, 10, 0)]
    segs = [_line(doc, "S%d" % i, pts[i], pts[(i + 1) % 4]) for i in range(4)]
    j = H.make_join_object(doc)
    j.Elements = [(s, [""]) for s in segs]
    doc.recompute()
    assert j.OperationSuccess and j.Shape.isClosed() and abs(j.Shape.Length - 40.0) < 1e-9


def test_join_tangency_check(doc):
    a = _line(doc, "A", (0, 0, 0), (10, 0, 0))
    b = _line(doc, "B", (10, 0, 0), (10, 10, 0))
    j = H.make_join_object(doc)
    j.Elements, j.CheckTangency = [(a, [""]), (b, [""])], True
    doc.recompute()
    assert not j.OperationSuccess and "AS_JOIN_NOT_TANGENT" in _codes(j)
    j.AngleTolerance = 95.0
    doc.recompute()
    assert j.OperationSuccess


def test_join_faces_sewing(doc):
    f1 = _feat(doc, "F1", Part.makePlane(10, 10))
    f2 = _feat(doc, "F2", Part.makePlane(10, 10, V(10, 0, 0)))
    j = H.make_join_object(doc)
    j.Elements = [(f1, [""]), (f2, [""])]
    doc.recompute()
    assert j.OperationSuccess and j.Shape.ShapeType == "Shell" and len(j.Shape.Faces) == 2


def test_join_faces_disconnected(doc):
    f1 = _feat(doc, "F1", Part.makePlane(10, 10))
    f2 = _feat(doc, "F2", Part.makePlane(10, 10, V(50, 0, 0)))
    j = H.make_join_object(doc)
    j.Elements = [(f1, [""]), (f2, [""])]
    doc.recompute()
    assert not j.OperationSuccess and "AS_JOIN_DISCONNECTED" in _codes(j)


def test_join_no_elements(doc):
    j = H.make_join_object(doc)
    doc.recompute()
    assert not j.OperationSuccess and "AS_INPUT_MISSING" in _codes(j)


# ------------------------------------------------------------------------- Split / Trim
def test_split_curve_keep_and_other_side(doc):
    a = _line(doc, "A", (0, 0, 0), (10, 0, 0))
    b = _line(doc, "B", (4, -5, 0), (4, 5, 0))
    s = H.make_split_object(doc)
    s.Line1, s.Line2, s.Point1 = (a, ["Edge1"]), (b, ["Edge1"]), V(1, 0, 0)
    doc.recompute()
    assert s.OperationSuccess and abs(s.Shape.Length - 4.0) < 1e-9
    s.OtherSide = True
    doc.recompute()
    assert abs(s.Shape.Length - 6.0) < 1e-9


def test_split_face_by_curve(doc):
    f = _feat(doc, "F", Part.makePlane(10, 10))
    cut = _line(doc, "C", (3, -1, 0), (3, 11, 0))
    s = H.make_split_object(doc)
    s.Line1, s.Line2, s.Point1 = (f, ["Face1"]), (cut, ["Edge1"]), V(8, 5, 0)
    doc.recompute()
    assert s.OperationSuccess and abs(s.Shape.Area - 70.0) < 1e-9


def test_split_without_intersection(doc):
    a = _line(doc, "A", (0, 0, 0), (10, 0, 0))
    b = _line(doc, "B", (0, 5, 0), (10, 5, 0))
    s = H.make_split_object(doc)
    s.Line1, s.Line2 = (a, ["Edge1"]), (b, ["Edge1"])
    doc.recompute()
    assert not s.OperationSuccess and "AS_NO_INTERSECTION" in _codes(s)


def test_trim_two_lines_corner(doc):
    a = _line(doc, "A", (0, 0, 0), (10, 0, 0))
    b = _line(doc, "B", (4, -5, 0), (4, 5, 0))
    t = H.make_trim_object(doc)
    t.Line1, t.Line2 = (a, ["Edge1"]), (b, ["Edge1"])
    t.Point1, t.Point2 = V(1, 0, 0), V(4, 3, 0)
    doc.recompute()
    assert t.OperationSuccess
    assert abs(t.Shape.Length - (4.0 + 5.0)) < 1e-9 and len(t.Shape.Edges) == 2


# ------------------------------------------------------------------------- Healing
def test_healing_valid_box(doc):
    box = _feat(doc, "B", Part.makeBox(10, 10, 10))
    h = H.make_healing_object(doc)
    h.Line1 = (box, [])
    doc.recompute()
    assert h.OperationSuccess and abs(h.Shape.Volume - 1000.0) < 1e-6
    assert "AS_HEALING_DONE" in _codes(h)


def test_healing_merges_split_faces(doc):
    f1, f2 = Part.makePlane(10, 10), Part.makePlane(10, 10, V(10, 0, 0))
    sh = Part.Shell([f1, f2])
    sh.sewShape(1e-6)
    o = _feat(doc, "Sh", sh)
    h = H.make_healing_object(doc)
    h.Line1, h.MergeFaces = (o, []), True
    doc.recompute()
    assert h.OperationSuccess and len(h.Shape.Faces) == 1
