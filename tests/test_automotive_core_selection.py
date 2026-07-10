# -*- coding: utf-8 -*-
"""automotive_core.selection : normalisation des liens, compat FreeCAD 1.1."""

from __future__ import annotations

import pytest

App = pytest.importorskip("FreeCAD")
Part = pytest.importorskip("Part")

from automotive_core import errors, selection

pytestmark = pytest.mark.freecad


@pytest.fixture
def box(fc_doc):
    obj = fc_doc.addObject("Part::Feature", "SelBox")
    obj.Shape = Part.makeBox(10, 10, 10)
    return obj


# ---------------------------------------------------------------------------
# Normalisation pure
# ---------------------------------------------------------------------------

def test_normalize_subnames():
    assert selection.normalize_subnames(None) == ()
    assert selection.normalize_subnames("") == ()
    assert selection.normalize_subnames("Edge1") == ("Edge1",)
    assert selection.normalize_subnames(["", "Edge1", None and "", "Face2"]) == ("Edge1", "Face2")
    assert selection.normalize_subnames(("", "")) == ()


def test_link_entry_whole_object(box):
    obj, subs = selection.link_entry(box)
    assert obj is box
    assert subs == ("",)  # forme « objet entier » qui persiste sous 1.1
    assert selection.link_entry(box, "")[1] == ("",)
    assert selection.link_entry(box, [])[1] == ("",)


def test_link_entry_with_subelements(box):
    assert selection.link_entry(box, "Edge1")[1] == ("Edge1",)
    assert selection.link_entry(box, ["Edge1", "", "Face2"])[1] == ("Edge1", "Face2")


def test_link_entry_rejects_none():
    with pytest.raises(errors.SelectionError):
        selection.link_entry(None)


def test_link_entries_mixed_forms(box):
    entries = selection.link_entries([box, (box, "Edge1"), (box, ""), (box, ["Face1"])])
    assert [subs for _obj, subs in entries] == [("",), ("Edge1",), ("",), ("Face1",)]


def test_read_links_filters_empty_subnames(box):
    value = [(box, ("",)), (box, ("Edge1", "")), None]
    assert selection.read_links(value) == [(box, []), (box, ["Edge1"])]
    assert selection.read_links(None) == []


# ---------------------------------------------------------------------------
# Le point critique : persistance réelle dans une PropertyLinkSubList
# ---------------------------------------------------------------------------

def test_link_entries_survive_real_linksublist(fc_doc, box):
    holder = fc_doc.addObject("Part::FeaturePython", "Holder")
    holder.addProperty("App::PropertyLinkSubList", "Refs", "T", "")

    # Forme naïve : PERDUE en silence sous FreeCAD 1.1 (régression connue).
    holder.Refs = [(box, [])]
    assert list(holder.Refs) == []

    # Forme normalisée par le socle : persiste.
    holder.Refs = selection.link_entries([box])
    stored = selection.read_links(holder.Refs)
    assert len(stored) == 1
    assert stored[0][0].Name == box.Name
    assert stored[0][1] == []  # objet entier


# ---------------------------------------------------------------------------
# Sélection GUI et résolution de cibles
# ---------------------------------------------------------------------------

def test_current_selection_headless_returns_empty():
    # Sous FreeCADCmd, FreeCADGui est un stub sans Selection : aucun crash.
    assert selection.current_selection() == []
    assert selection.selection_link_entries() == []


def test_resolve_targets(fc_doc, box):
    resolved = selection.resolve_targets(fc_doc, ["SelBox", ("SelBox", "Edge1")])
    assert [(o.Name, s) for o, s in resolved] == [("SelBox", ""), ("SelBox", "Edge1")]


def test_resolve_targets_missing_object(fc_doc):
    with pytest.raises(errors.SelectionError):
        selection.resolve_targets(fc_doc, ["Fantome"])
    with pytest.raises(errors.SelectionError):
        selection.resolve_targets(None, ["X"])
