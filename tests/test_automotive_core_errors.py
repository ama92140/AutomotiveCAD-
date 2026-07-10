# -*- coding: utf-8 -*-
"""automotive_core.errors : taxonomie, classification, buffer, sinks."""

from __future__ import annotations

import ast
import os
import time

import pytest

from automotive_core import errors

pytestmark = pytest.mark.freecad


# ---------------------------------------------------------------------------
# Classification
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "exc_cls,expected_level",
    [
        (errors.UserInputError, errors.Level.WARNING),
        (errors.SelectionError, errors.Level.WARNING),
        (errors.GeometryError, errors.Level.ERROR),
        (errors.ImportExportError, errors.Level.ERROR),
        (errors.RecomputeError, errors.Level.ERROR),
        (errors.InternalError, errors.Level.CRITICAL),
        (errors.AutomotiveError, errors.Level.ERROR),
    ],
)
def test_handle_classifies_typed_errors(core_errors, exc_cls, expected_level):
    event = core_errors.handle(exc_cls("boom"))
    assert event.level == expected_level
    assert event.error_type == exc_cls.__name__
    assert "boom" in event.message


def test_handle_classifies_occ_error(core_errors):
    Part = pytest.importorskip("Part")
    event = core_errors.handle(Part.OCCError("occ boom"))
    assert event.level == errors.Level.ERROR
    assert "OpenCascade" in event.message


def test_handle_unknown_exception_is_critical(core_errors):
    try:
        raise ValueError("bad value")
    except ValueError as exc:
        event = core_errors.handle(exc)
    assert event.level == errors.Level.CRITICAL
    assert event.error_type == "ValueError"
    assert event.traceback is not None and "ValueError" in event.traceback


def test_obj_name_propagation(core_errors):
    event = core_errors.handle(errors.GeometryError("boom", obj_name="Longeron001"))
    assert event.obj_name == "Longeron001"
    event2 = core_errors.handle(errors.GeometryError("boom", obj_name="A"), obj_name="B")
    assert event2.obj_name == "B"


# ---------------------------------------------------------------------------
# Buffer
# ---------------------------------------------------------------------------

def test_buffer_is_circular(core_errors):
    manager = core_errors.get_error_manager()
    manager.remove_sink(errors._console_sink)  # évite 600 lignes de console
    for i in range(manager.BUFFER_SIZE + 100):
        manager.info("m%d" % i)
    events = manager.get_events()
    assert len(events) == manager.BUFFER_SIZE
    assert events[0].message == "m100"


def test_get_events_since(core_errors):
    manager = core_errors.get_error_manager()
    manager.info("avant")
    time.sleep(0.02)
    threshold = time.time()
    manager.info("après")
    assert [e.message for e in manager.get_events(since=threshold)] == ["après"]


# ---------------------------------------------------------------------------
# Sinks
# ---------------------------------------------------------------------------

def test_failing_sink_does_not_block_others(core_errors):
    manager = core_errors.get_error_manager()
    seen = []

    def bad_sink(event):
        raise RuntimeError("sink cassé")

    manager.add_sink(bad_sink)
    manager.add_sink(seen.append)
    manager.warning("hello")
    assert len(seen) == 1 and seen[0].message == "hello"


def test_sinks_order_and_idempotence(core_errors):
    manager = core_errors.get_error_manager()
    calls = []
    first = lambda e: calls.append("premier")  # noqa: E731
    manager.add_sink(first)
    manager.add_sink(lambda e: calls.append("second"))
    manager.add_sink(first)  # idempotent
    manager.info("x")
    assert calls == ["premier", "second"]


def test_reset_clears_events_and_sinks(core_errors):
    manager = core_errors.get_error_manager()
    seen = []
    manager.add_sink(seen.append)
    manager.error("x")
    manager.reset()
    assert manager.get_events() == []
    manager.info("y")
    assert not seen or seen[-1].message != "y"


# ---------------------------------------------------------------------------
# Règle d'architecture : aucun GUI dans automotive_core
# ---------------------------------------------------------------------------

_FORBIDDEN_ROOTS = {"FreeCADGui", "PySide", "PySide2", "PySide6", "Qt",
                    "shiboken2", "shiboken6"}


def test_no_gui_import_in_automotive_core():
    package_dir = os.path.dirname(os.path.abspath(errors.__file__))
    checked = 0
    for dirpath, _dirs, files in os.walk(package_dir):
        for filename in files:
            if not filename.endswith(".py"):
                continue
            path = os.path.join(dirpath, filename)
            with open(path, encoding="utf-8") as handle:
                tree = ast.parse(handle.read(), filename=path)
            for node in ast.walk(tree):
                roots = []
                if isinstance(node, ast.Import):
                    roots = [alias.name.split(".")[0] for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    roots = [node.module.split(".")[0]]
                bad = set(roots) & _FORBIDDEN_ROOTS
                assert not bad, "%s importe des modules GUI interdits : %s" % (path, bad)
            checked += 1
    assert checked >= 7  # garde-fou : tout le package a été scanné
