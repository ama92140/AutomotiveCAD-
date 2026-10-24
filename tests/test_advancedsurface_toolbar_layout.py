# -*- coding: utf-8 -*-
"""Rangement des barres d'outils de la fenêtre."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "AdvancedSurface"))

QtWidgets = pytest.importorskip("PySide6.QtWidgets")
QtCore = pytest.importorskip("PySide6.QtCore")
import ToolbarLayout as TL  # noqa: E402


@pytest.fixture
def window():
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    mw = QtWidgets.QMainWindow()
    top = QtCore.Qt.TopToolBarArea
    names = ["File", "Macro", "View", "Structure", "Advanced Surface - Courbes", "Advanced Surface - Surfaces"]
    bars = {}
    for i, name in enumerate(names):
        tb = QtWidgets.QToolBar(name)
        tb.setObjectName(name)
        if i in (2, 4):
            mw.addToolBarBreak(top)                                  # the standard bars sit on a second row, ours on a third
        mw.addToolBar(top, tb)
        bars[name] = tb
    yield mw, bars
    mw.close()
    del app


def test_tidy_moves_the_standard_bars_up_and_lines_up_ours(window):
    mw, bars = window
    assert mw.toolBarBreak(bars["View"]) and mw.toolBarBreak(bars["Advanced Surface - Courbes"])
    moved = TL.tidy_toolbars(mw)
    assert moved >= 1
    assert not mw.toolBarBreak(bars["View"]) and not mw.toolBarBreak(bars["Structure"])      # on the first row now
    assert mw.toolBarBreak(bars["Advanced Surface - Courbes"]) and not mw.toolBarBreak(bars["Advanced Surface - Surfaces"])
    assert TL.tidy_toolbars(mw) == 0                                                         # nothing left to do
