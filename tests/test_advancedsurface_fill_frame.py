# -*- coding: utf-8 -*-
"""Fill dans le cadre de build GSD : validation typée, ordre du contour, journal."""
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

from FillFeature import apply_fill, make_fill_object, validate_and_sort_entries  # noqa: E402
from advanced_surface_core.config import CURRENT_ALGO_LEVEL  # noqa: E402
from advanced_surface_core.journal import Kind  # noqa: E402
from advanced_surface_core.persist import load_diagnostics, load_journal  # noqa: E402

pytestmark = pytest.mark.freecad


@pytest.fixture
def doc():
    doc = App.newDocument("ASFill_%s" % uuid.uuid4().hex[:8])
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def _line(doc, name, a, b):
    obj = doc.addObject("Part::Feature", name)
    obj.Shape = Part.makeLine(App.Vector(*a), App.Vector(*b))
    return obj


def _square_entries(doc):
    """4 lignes séparées formant un carré 10x10, orientées en chaîne."""
    pts = [(0, 0, 0), (10, 0, 0), (10, 10, 0), (0, 10, 0)]
    lines = [_line(doc, "S%d" % i, pts[i], pts[(i + 1) % 4]) for i in range(4)]
    return [{"obj": o, "edge": "Edge1", "face": "", "order": 0} for o in lines]


def _codes(obj):
    return [d.code for d in load_diagnostics(obj).items]


def test_closed_square_fills_and_records_frame(doc):
    fill = make_fill_object(doc)
    result, outcome = apply_fill(fill, _square_entries(doc))
    assert result.success and outcome.success
    assert fill.Shape.isValid() and len(fill.Shape.Faces) >= 1
    assert _codes(fill) == []
    assert fill.AsAlgoLevel == CURRENT_ALGO_LEVEL
    faces = [i for e in load_journal(fill).entries if e.role == "face" and e.kind is Kind.CREATED for i in e.outputs]
    assert len(faces) == len(fill.Shape.Faces)
    assert all(i.startswith(fill.Name + ":") for i in faces)


def test_scrambled_edge_order_is_sorted_into_a_chain(doc):
    entries = _square_entries(doc)
    scrambled = [entries[2], entries[0], entries[3], entries[1]]
    fill = make_fill_object(doc)
    result, _ = apply_fill(fill, scrambled)
    assert result.success
    assert "AS_CONTOUR_OPEN" not in _codes(fill)


def test_too_few_edges_is_a_typed_input_error(doc):
    fill = make_fill_object(doc)
    result, outcome = apply_fill(fill, _square_entries(doc)[:1])
    assert result.success is False
    assert [d.code for d in outcome.errors] == ["AS_INPUT_MISSING"]
    assert _codes(fill) == ["AS_INPUT_MISSING"]


def test_invalid_entry_is_rejected(doc):
    fill = make_fill_object(doc)
    entries = _square_entries(doc)
    entries[0]["edge"] = "Face1"
    result, outcome = apply_fill(fill, entries)
    assert result.success is False and outcome.errors[0].code == "AS_INPUT_INVALID"


def test_open_contour_is_reported(doc):
    fill = make_fill_object(doc)
    apply_fill(fill, _square_entries(doc)[:3])          # 3 sides of a square: open
    assert "AS_CONTOUR_OPEN" in _codes(fill)


def test_g1_without_tangency_face_is_downgraded_with_warning(doc):
    entries = _square_entries(doc)
    entries[0]["order"] = 1                              # G1 but no face
    fill = make_fill_object(doc)
    result, _ = apply_fill(fill, entries)
    assert "AS_CONTINUITY_DOWNGRADED" in _codes(fill)
    assert list(fill.BoundaryOrder)[0] == 0
    assert result.success


def test_closure_check_uses_effective_end_of_a_reversed_last_edge(doc):
    """Regression: the old code compared first_s with itself when the last edge was
    reversed, so any reversed last edge made the contour look closed."""
    a = _line(doc, "A", (0, 0, 0), (10, 0, 0))
    b = _line(doc, "B", (10, 0, 0), (10, 10, 0))
    c = _line(doc, "C", (10, 10, 0), (0, 10, 0))
    d = _line(doc, "D", (0, 5, 0), (0, 10, 0))          # must be reversed; ends at (0,5), not at A's start
    entries = [{"obj": o, "edge": "Edge1", "face": "", "order": 0} for o in (a, b, c, d)]
    sorted_entries, is_closed, warning = validate_and_sort_entries(entries)
    assert sorted_entries[-1]["reversed"] is True
    assert is_closed is False and warning is None


def test_reversed_last_edge_that_does_close_the_loop_is_closed(doc):
    a = _line(doc, "A", (0, 0, 0), (10, 0, 0))
    b = _line(doc, "B", (10, 0, 0), (10, 10, 0))
    c = _line(doc, "C", (10, 10, 0), (0, 10, 0))
    d = _line(doc, "D", (0, 0, 0), (0, 10, 0))          # reversed, and its start is A's start
    entries = [{"obj": o, "edge": "Edge1", "face": "", "order": 0} for o in (a, b, c, d)]
    sorted_entries, is_closed, _ = validate_and_sort_entries(entries)
    assert sorted_entries[-1]["reversed"] is True and is_closed is True


def test_tangency_face_on_reversed_edge_warns_with_typed_diagnostic(doc):
    from advanced_surface_core.diagnostic import DiagnosticCollector
    a = _line(doc, "A", (0, 0, 0), (10, 0, 0))
    b = _line(doc, "B", (10, 10, 0), (10, 0, 0))        # reversed relative to the chain
    col = DiagnosticCollector()
    entries = [{"obj": a, "edge": "Edge1", "face": "", "order": 0},
               {"obj": b, "edge": "Edge1", "face": "Face1", "order": 1}]
    sorted_entries, _closed, _warn = validate_and_sort_entries(entries, diagnostics=col)
    assert sorted_entries[1]["reversed"] is True
    assert [d.code for d in col] == ["AS_TANGENCY_FACE_REVERSED"]


# ------------------------------------------------------------------------- inner constraints (P3)
def _raised_inner_curve(doc, z=4.0):
    obj = doc.addObject("Part::Feature", "Inner")
    obj.Shape = Part.makeCircle(2.0, App.Vector(5, 5, z))
    return obj


def test_inner_curve_is_followed_and_reported(doc):
    fill = make_fill_object(doc)
    inner = [{"obj": _raised_inner_curve(doc), "edge": "Edge1", "face": "", "order": 0}]
    result, outcome = apply_fill(fill, _square_entries(doc), inner=inner)
    assert result.success, [d.message_fr for d in outcome.errors]
    assert fill.Shape.BoundBox.ZMax > 3.5                              # pulled up to the inner circle
    codes = _codes(fill)
    assert "AS_INNER_DEVIATION" in codes or "AS_INNER_OFF_SURFACE" in codes


def test_inner_point_is_traversed(doc):
    pt = doc.addObject("Part::Feature", "Pt")
    pt.Shape = Part.Vertex(App.Vector(5, 5, 3))
    fill = make_fill_object(doc)
    result, _ = apply_fill(fill, _square_entries(doc), points=[(pt, "Vertex1")])
    assert result.success
    assert fill.Shape.distToShape(Part.Vertex(App.Vector(5, 5, 3)))[0] < 0.05


def test_inner_entry_must_be_an_edge(doc):
    fill = make_fill_object(doc)
    bad = [{"obj": _raised_inner_curve(doc), "edge": "Face1", "face": "", "order": 0}]
    result, outcome = apply_fill(fill, _square_entries(doc), inner=bad)
    assert result.success is False and outcome.errors[0].code == "AS_INPUT_INVALID"


def test_inner_point_must_be_a_vertex(doc):
    fill = make_fill_object(doc)
    result, outcome = apply_fill(fill, _square_entries(doc), points=[(_raised_inner_curve(doc), "Edge1")])
    assert result.success is False and outcome.errors[0].code == "AS_INPUT_INVALID"
