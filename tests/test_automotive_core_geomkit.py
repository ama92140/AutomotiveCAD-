# -*- coding: utf-8 -*-
"""automotive_core.geomkit : contrôles de shapes et extraction de liens."""

from __future__ import annotations

import pytest

App = pytest.importorskip("FreeCAD")
Part = pytest.importorskip("Part")

from automotive_core import errors
from automotive_core.geomkit import is_shape_valid, safe_shape_check, shape_from_linksub

pytestmark = pytest.mark.freecad


@pytest.fixture
def box(fc_doc):
    obj = fc_doc.addObject("Part::Feature", "GeoBox")
    obj.Shape = Part.makeBox(10, 20, 30)
    return obj


# ---------------------------------------------------------------------------
# is_shape_valid / safe_shape_check
# ---------------------------------------------------------------------------

def test_is_shape_valid():
    assert is_shape_valid(Part.makeBox(1, 1, 1)) is True
    assert is_shape_valid(Part.Shape()) is False  # shape nul
    assert is_shape_valid(None) is False
    assert is_shape_valid(object()) is False  # pas un shape : pas de crash


def test_safe_shape_check_on_valid_box():
    report = safe_shape_check(Part.makeBox(10, 20, 30))
    assert report["exists"] and not report["null"] and report["valid"]
    assert report["shape_type"] == "Solid"
    assert report["faces"] == 6
    assert report["edges"] == 12
    assert report["area"] == pytest.approx(2 * (10 * 20 + 10 * 30 + 20 * 30))
    assert report["issues"] == []


def test_safe_shape_check_on_null_and_none():
    null_report = safe_shape_check(Part.Shape())
    assert null_report["null"] is True
    assert any("nul" in issue for issue in null_report["issues"])

    none_report = safe_shape_check(None)
    assert none_report["exists"] is False
    assert none_report["issues"]


# ---------------------------------------------------------------------------
# shape_from_linksub
# ---------------------------------------------------------------------------

def test_shape_from_linksub_whole_object(box):
    assert shape_from_linksub(box).Volume == pytest.approx(10 * 20 * 30)
    # Forme « objet entier » FreeCAD 1.1 : subname vide filtré.
    assert shape_from_linksub((box, ("",))).Volume == pytest.approx(10 * 20 * 30)
    assert shape_from_linksub((box, [])).Volume == pytest.approx(10 * 20 * 30)


def test_shape_from_linksub_subelement(box):
    edge = shape_from_linksub((box, ("Edge1",)))
    assert edge.ShapeType == "Edge"
    compound = shape_from_linksub((box, ("Edge1", "Face1")))
    assert compound.ShapeType == "Compound"


def test_shape_from_linksub_errors(fc_doc, box):
    with pytest.raises(errors.GeometryError):
        shape_from_linksub(None)
    with pytest.raises(errors.GeometryError):
        shape_from_linksub(())
    with pytest.raises(errors.GeometryError):
        shape_from_linksub((box, ("Edge999",)))
    empty = fc_doc.addObject("Part::Feature", "SansGeo")
    with pytest.raises(errors.GeometryError):
        shape_from_linksub(empty)
