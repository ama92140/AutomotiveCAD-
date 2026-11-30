"""Task dock: convergence/step history table and a Run button.

PySide/FreeCADGui are imported lazily inside functions.
"""
from FormingWorkbench2.gui import widgets

_dock = None


def _build():
    from PySide import QtWidgets

    class _Panel(QtWidgets.QWidget):
        def __init__(self):
            super().__init__()
            self.cancel = False
            self.setWindowTitle("Forming 2")
            lay = QtWidgets.QVBoxLayout(self)
            self.table = QtWidgets.QTableWidget(0, len(widgets.COLUMNS))
            self.table.setHorizontalHeaderLabels(widgets.COLUMNS)
            self.bar = QtWidgets.QProgressBar()
            self.run_btn = QtWidgets.QPushButton("Lancer")
            self.cancel_btn = QtWidgets.QPushButton("Annuler")
            self.run_btn.clicked.connect(self.run)
            self.cancel_btn.clicked.connect(self._on_cancel)
            for w in (self.table, self.bar, self.run_btn, self.cancel_btn):
                lay.addWidget(w)

        def _on_cancel(self):
            self.cancel = True

        def _progress(self, pct, msg=""):
            self.bar.setValue(int(pct))
            QtWidgets.QApplication.processEvents()

        def fill(self, history):
            rows = widgets.history_rows(history)
            self.table.setRowCount(len(rows))
            for i, row in enumerate(rows):
                for j, cell in enumerate(row):
                    self.table.setItem(i, j, QtWidgets.QTableWidgetItem(cell))

        def run(self):
            # Synchronous run; the table is filled after it ends.
            # TODO (post-MVP): worker thread + live streaming of events.
            from FormingWorkbench2.gui import commands
            self.cancel = False
            self.bar.setValue(0)
            self.run_btn.setEnabled(False)
            try:
                project = commands._project()
                out, _ = commands.run_solver(
                    project, progress=self._progress,
                    should_cancel=lambda: self.cancel)
                self.fill(out.history)
                project.Document.recompute()
            except Exception as exc:  # never propagate into the Qt slot
                QtWidgets.QMessageBox.warning(
                    self, "Forming 2", "Échec du calcul : %s" % exc)
            finally:
                self.bar.setValue(0)
                self.run_btn.setEnabled(True)

    return _Panel()


def show(page=None):
    """Open/raise the dock; ``page`` is "settings", "history" or None."""
    global _dock
    import FreeCADGui as Gui
    from PySide import QtCore, QtWidgets
    if _dock is None:
        _dock = _build()
        mw = Gui.getMainWindow()
        dw = QtWidgets.QDockWidget("Forming 2", mw)
        dw.setWidget(_dock)
        mw.addDockWidget(QtCore.Qt.RightDockWidgetArea, dw)
        _dock._dw = dw
    _dock._dw.show()
    _dock._dw.raise_()
    # Minimal MVP: a single view; "settings" page is not separate yet.
    return _dock
