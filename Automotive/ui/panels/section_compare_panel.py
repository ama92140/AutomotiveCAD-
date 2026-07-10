# -*- coding: utf-8 -*-
"""Panneau Qt simple pour comparer deux sections."""
from __future__ import annotations

import os
import sys
import traceback
from typing import List, Optional

import FreeCAD as App
import FreeCADGui as Gui

try:
    from PySide import QtCore, QtGui
    QtWidgets = QtGui
except Exception:  # FreeCAD récents
    from PySide2 import QtCore, QtWidgets

_MOD_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _MOD_DIR not in sys.path:
    sys.path.insert(0, _MOD_DIR)


_DIALOG = None


def _objects_with_shape():
    doc = App.ActiveDocument
    if doc is None:
        return []
    objs = []
    for obj in doc.Objects:
        shape = getattr(obj, "Shape", None)
        if shape is None:
            continue
        try:
            if shape.isNull():
                continue
        except Exception:
            pass
        objs.append(obj)
    return objs


def _label(obj) -> str:
    return f"{getattr(obj, 'Label', obj.Name)}  [{obj.Name}]"


class SectionCompareDialog(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Automotive — Comparer sections")
        self.resize(540, 360)
        self._objects = []
        self._build_ui()
        self._reload_objects()
        self._use_selection()

    def _build_ui(self):
        layout = QtWidgets.QVBoxLayout(self)

        info = QtWidgets.QLabel(
            "Sélectionne deux objets porteurs d'une Shape, puis choisis un plan de coupe.\n"
            "Exemple : X = position pied B, ou Z = hauteur bavolet."
        )
        info.setWordWrap(True)
        layout.addWidget(info)

        form = QtWidgets.QFormLayout()
        self.internal_combo = QtWidgets.QComboBox()
        self.competitor_combo = QtWidgets.QComboBox()
        form.addRow("Objet interne", self.internal_combo)
        form.addRow("Objet concurrent", self.competitor_combo)

        axis_row = QtWidgets.QHBoxLayout()
        self.axis_combo = QtWidgets.QComboBox()
        self.axis_combo.addItems(["X", "Y", "Z"])
        self.position_spin = QtWidgets.QDoubleSpinBox()
        self.position_spin.setDecimals(3)
        self.position_spin.setRange(-1000000.0, 1000000.0)
        self.position_spin.setSingleStep(10.0)
        self.position_spin.setSuffix(" mm")
        axis_row.addWidget(self.axis_combo)
        axis_row.addWidget(self.position_spin)
        form.addRow("Plan de coupe", axis_row)

        self.size_spin = QtWidgets.QDoubleSpinBox()
        self.size_spin.setDecimals(1)
        self.size_spin.setRange(100.0, 1000000.0)
        self.size_spin.setSingleStep(500.0)
        self.size_spin.setValue(10000.0)
        self.size_spin.setSuffix(" mm")
        form.addRow("Taille du plan", self.size_spin)

        self.samples_spin = QtWidgets.QSpinBox()
        self.samples_spin.setRange(50, 5000)
        self.samples_spin.setValue(600)
        self.samples_spin.setSingleStep(50)
        form.addRow("Échantillons", self.samples_spin)

        layout.addLayout(form)

        buttons_row = QtWidgets.QHBoxLayout()
        self.reload_btn = QtWidgets.QPushButton("Recharger objets")
        self.selection_btn = QtWidgets.QPushButton("Utiliser sélection")
        self.run_btn = QtWidgets.QPushButton("Comparer")
        buttons_row.addWidget(self.reload_btn)
        buttons_row.addWidget(self.selection_btn)
        buttons_row.addStretch(1)
        buttons_row.addWidget(self.run_btn)
        layout.addLayout(buttons_row)

        self.output = QtWidgets.QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setMinimumHeight(110)
        layout.addWidget(self.output)

        self.reload_btn.clicked.connect(self._reload_objects)
        self.selection_btn.clicked.connect(self._use_selection)
        self.run_btn.clicked.connect(self._run)

    def _reload_objects(self):
        self._objects = _objects_with_shape()
        current_a = self.internal_combo.currentData()
        current_b = self.competitor_combo.currentData()
        self.internal_combo.clear()
        self.competitor_combo.clear()
        for obj in self._objects:
            self.internal_combo.addItem(_label(obj), obj)
            self.competitor_combo.addItem(_label(obj), obj)

        # Restaure ou choisit deux objets différents si possible.
        if len(self._objects) >= 2:
            self.internal_combo.setCurrentIndex(0)
            self.competitor_combo.setCurrentIndex(1)

    def _use_selection(self):
        sel = [obj for obj in Gui.Selection.getSelection() if hasattr(obj, "Shape")]
        if len(sel) < 2:
            return
        self._set_combo_to_object(self.internal_combo, sel[0])
        self._set_combo_to_object(self.competitor_combo, sel[1])

    def _set_combo_to_object(self, combo, obj):
        for i in range(combo.count()):
            if combo.itemData(i) == obj:
                combo.setCurrentIndex(i)
                return

    def _run(self):
        internal_obj = self.internal_combo.currentData()
        competitor_obj = self.competitor_combo.currentData()
        if internal_obj is None or competitor_obj is None:
            QtWidgets.QMessageBox.warning(self, "Comparaison impossible", "Deux objets doivent être choisis.")
            return
        if internal_obj == competitor_obj:
            QtWidgets.QMessageBox.warning(self, "Comparaison impossible", "Choisis deux objets différents.")
            return

        try:
            from core.geometry.section_compare import create_section_comparison

            result = create_section_comparison(
                internal_obj=internal_obj,
                competitor_obj=competitor_obj,
                axis=self.axis_combo.currentText(),
                position=self.position_spin.value(),
                plane_size=self.size_spin.value(),
                samples=self.samples_spin.value(),
                create_report=True,
            )
            txt = self._format_result(result)
            self.output.setPlainText(txt)
            App.Console.PrintMessage("[Automotive] Comparaison sections OK\n" + txt + "\n")
            try:
                Gui.SendMsgToActiveView("ViewFit")
            except Exception:
                pass
        except Exception:
            err = traceback.format_exc()
            self.output.setPlainText(err)
            App.Console.PrintError("[Automotive] Erreur comparaison sections:\n" + err + "\n")
            QtWidgets.QMessageBox.critical(self, "Erreur comparaison sections", err)

    def _format_result(self, r):
        return (
            f"Plan : {r.axis} = {r.position:.3f} mm\n"
            f"Interne : {r.internal_name}\n"
            f"Concurrent : {r.competitor_name}\n"
            f"Écart moyen : {r.distances.get('mean', 0.0):.3f} mm\n"
            f"RMS : {r.distances.get('rms', 0.0):.3f} mm\n"
            f"Écart max approx. : {r.distances.get('max', 0.0):.3f} mm\n"
            f"Longueur interne : {r.metrics_internal.get('length', 0.0):.3f} mm\n"
            f"Longueur concurrent : {r.metrics_competitor.get('length', 0.0):.3f} mm\n"
            f"Rapport : {r.report_path or 'non généré'}"
        )


def open_dialog():
    global _DIALOG
    mw = Gui.getMainWindow() if App.GuiUp else None
    if _DIALOG is None:
        _DIALOG = SectionCompareDialog(mw)
    _DIALOG.show()
    _DIALOG.raise_()
    _DIALOG.activateWindow()
    return _DIALOG
