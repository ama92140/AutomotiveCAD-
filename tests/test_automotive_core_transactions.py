# -*- coding: utf-8 -*-
"""automotive_core.transactions : TransactionGuard sur de vrais documents."""

from __future__ import annotations

import pytest

App = pytest.importorskip("FreeCAD")
pytest.importorskip("Part")

from automotive_core import errors
from automotive_core.transactions import TransactionGuard

pytestmark = pytest.mark.freecad

LABEL = "Test création boîte (socle)"


def _make_box(doc):
    obj = doc.addObject("Part::Box", "CoreBox")
    return obj


def test_commit_single_undo_entry_with_label(fc_doc, core_errors):
    with TransactionGuard(fc_doc, LABEL) as guard:
        _make_box(fc_doc)
    assert not guard.failed
    assert list(fc_doc.UndoNames) == [LABEL]
    assert len(fc_doc.Objects) == 1


def test_recompute_done_on_commit(fc_doc, core_errors):
    with TransactionGuard(fc_doc, LABEL):
        obj = _make_box(fc_doc)
    assert "Touched" not in obj.State
    assert obj.Shape.Volume > 0


def test_recompute_can_be_skipped(fc_doc, core_errors):
    with TransactionGuard(fc_doc, LABEL, recompute=False):
        obj = _make_box(fc_doc)
    assert "Touched" in obj.State


def test_undo_redo_roundtrip(fc_doc, core_errors):
    with TransactionGuard(fc_doc, LABEL):
        _make_box(fc_doc)
    fc_doc.undo()
    assert len(fc_doc.Objects) == 0
    fc_doc.redo()
    assert len(fc_doc.Objects) == 1


def test_exception_aborts_and_reports(fc_doc, core_errors):
    with TransactionGuard(fc_doc, LABEL) as guard:
        _make_box(fc_doc)
        raise errors.GeometryError("échec simulé", obj_name="CoreBox")
    assert guard.failed
    assert len(fc_doc.Objects) == 0
    assert len(fc_doc.UndoNames) == 0
    assert guard.event is not None
    assert guard.event.level == errors.Level.ERROR
    assert guard.event.obj_name == "CoreBox"
    assert any(e.message == guard.event.message
               for e in core_errors.get_error_manager().get_events())


def test_unknown_exception_absorbed_as_critical(fc_doc, core_errors):
    with TransactionGuard(fc_doc, LABEL) as guard:
        raise ValueError("bug simulé")
    assert guard.failed
    assert guard.event.level == errors.Level.CRITICAL


def test_keyboard_interrupt_aborts_but_propagates(fc_doc, core_errors):
    with pytest.raises(KeyboardInterrupt):
        with TransactionGuard(fc_doc, LABEL):
            _make_box(fc_doc)
            raise KeyboardInterrupt
    assert len(fc_doc.Objects) == 0


def test_nested_guard_raises_and_leaves_no_lock(fc_doc, core_errors):
    with TransactionGuard(fc_doc, "externe"):
        _make_box(fc_doc)
        with pytest.raises(errors.InternalError):
            with TransactionGuard(fc_doc, "interne"):
                pass
    assert "externe" in fc_doc.UndoNames
    # pas de verrou fantôme : un nouveau guard fonctionne
    with TransactionGuard(fc_doc, "suivant") as guard:
        _make_box(fc_doc)
    assert not guard.failed


def test_two_documents_simultaneously(fc_doc, core_errors):
    other = App.newDocument("CoreTestBis")
    try:
        other.UndoMode = 1
        with TransactionGuard(fc_doc, "doc A"):
            _make_box(fc_doc)
            with TransactionGuard(other, "doc B"):
                _make_box(other)
        assert len(fc_doc.Objects) == 1
        assert len(other.Objects) == 1
    finally:
        App.closeDocument(other.Name)


def test_invalid_arguments_rejected(fc_doc, core_errors):
    with pytest.raises(errors.InternalError):
        TransactionGuard(None, LABEL)
    with pytest.raises(errors.InternalError):
        TransactionGuard(fc_doc, "   ")
