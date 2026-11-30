import pytest

from FormingWorkbench2.solver.history import SolverEvent, SolverHistory


def test_history_rows_formats():
    from FormingWorkbench2.gui.widgets import history_rows
    h = SolverHistory()
    for i in range(3):
        h.append(SolverEvent("cycle", i, 0, 1.5e-3 * (i + 1), 1e-6,
                             "accept", 0.1 * i))
    rows = history_rows(h)
    assert len(rows) == 3
    assert rows[0][:3] == ["cycle", "0", "0"]
    assert rows[0][3] == "1.500e-03"
    assert rows[2][5] == "accept"
    assert all(len(r) == 7 for r in rows)


def test_panel_smoke():
    pytest.importorskip("PySide")
    pytest.importorskip("FreeCADGui")
    from FormingWorkbench2.gui import panel
    assert callable(panel.show)
