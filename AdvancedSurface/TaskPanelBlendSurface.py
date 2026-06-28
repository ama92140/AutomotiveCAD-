# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

import FreeCAD as App
import FreeCADGui as Gui

from advanced_surface_core.transactions import (
    abort_panel_transaction,
    begin_panel_transaction,
    get_panel_transaction,
    commit_panel_transaction,
    track_temporary_object,
)

try:
    from PySide2 import QtWidgets, QtCore
except ImportError:
    from PySide import QtGui as QtWidgets, QtCore

from BlendSurfaceFeature import CONTINUITY_MODES
from advanced_surface_services.common import update_validation_only


# ---------------------------------------------------------------------------
# Widget de sélection réutilisable
# ---------------------------------------------------------------------------

class _PickField(QtWidgets.QWidget):
    def __init__(self, label_text, placeholder="Aucune sélection", parent=None):
        super().__init__(parent)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._edit = QtWidgets.QLineEdit()
        self._edit.setReadOnly(True)
        self._edit.setPlaceholderText(placeholder)
        self._btn = QtWidgets.QPushButton("Sélect.")
        self._btn.setFixedWidth(70)
        layout.addWidget(self._edit, 1)
        layout.addWidget(self._btn)
        self._ref = None
        self._label = label_text
        self._btn.clicked.connect(self._pick)

    def _pick(self):
        sel = Gui.Selection.getSelectionEx()
        if not sel:
            App.Console.PrintWarning(
                f"[AdvancedSurface] Blend : aucune sélection pour '{self._label}'.\n"
            )
            return
        s = sel[0]
        obj_ref = getattr(s, "Object", None)
        if obj_ref is None:
            return
        subs = list(getattr(s, "SubElementNames", []) or [])
        sub = subs[0] if subs else ""
        self._ref = (obj_ref, sub)
        self._edit.setText(obj_ref.Label + (f"  ›  {sub}" if sub else ""))

    def ref(self):
        return self._ref

    def set_ref(self, obj_ref, sub):
        if obj_ref is None:
            self._ref = None
            self._edit.clear()
            return
        self._ref = (obj_ref, sub or "")
        self._edit.setText(obj_ref.Label + (f"  ›  {sub}" if sub else ""))

    def clear(self):
        self._ref = None
        self._edit.clear()


# ---------------------------------------------------------------------------
# TaskPanel
# ---------------------------------------------------------------------------

class TaskPanelBlendSurface:

    def __init__(self, obj, transaction=None):
        self.obj = obj
        self._transaction = transaction or get_panel_transaction(App.ActiveDocument, obj) or begin_panel_transaction(App.ActiveDocument, "AdvancedSurface Blend")
        if transaction is None and not getattr(obj, "Curve1", None) and not getattr(obj, "Curve2", None):
            track_temporary_object(self._transaction, obj)
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Surface de raccord")

        main = QtWidgets.QVBoxLayout(self.form)

        # ── Limite 1 ────────────────────────────────────────────────────────
        grp1 = QtWidgets.QGroupBox("Limite 1")
        frm1 = QtWidgets.QFormLayout(grp1)
        self._c1  = _PickField("Courbe 1")
        self._s1  = _PickField("Support 1", placeholder="Optionnel (pour G1)")
        self._co1 = QtWidgets.QComboBox()
        self._co1.addItems(CONTINUITY_MODES)
        frm1.addRow("Courbe 1 :",        self._c1)
        frm1.addRow("Support 1 :",       self._s1)
        frm1.addRow("Continuité :",       self._co1)
        main.addWidget(grp1)

        # ── Limite 2 ────────────────────────────────────────────────────────
        grp2 = QtWidgets.QGroupBox("Limite 2")
        frm2 = QtWidgets.QFormLayout(grp2)
        self._c2  = _PickField("Courbe 2")
        self._s2  = _PickField("Support 2", placeholder="Optionnel (pour G1)")
        self._co2 = QtWidgets.QComboBox()
        self._co2.addItems(CONTINUITY_MODES)
        frm2.addRow("Courbe 2 :",        self._c2)
        frm2.addRow("Support 2 :",       self._s2)
        frm2.addRow("Continuité :",       self._co2)
        main.addWidget(grp2)

        # ── Paramètres ──────────────────────────────────────────────────────
        grp_p = QtWidgets.QGroupBox("Paramètres")
        frm_p = QtWidgets.QFormLayout(grp_p)

        self._spin_tension = QtWidgets.QDoubleSpinBox()
        self._spin_tension.setRange(0.05, 2.0)
        self._spin_tension.setSingleStep(0.05)
        self._spin_tension.setDecimals(2)
        self._spin_tension.setValue(0.5)

        note_tension = QtWidgets.QLabel("1.0 = tangence pleine  ·  0.5 = atténuée")
        note_tension.setStyleSheet("color:#555; font-size:10px;")

        self._spin_n = QtWidgets.QSpinBox()
        self._spin_n.setRange(3, 200)
        self._spin_n.setValue(20)

        frm_p.addRow("Tension :",              self._spin_tension)
        frm_p.addRow("",                       note_tension)
        frm_p.addRow("Sections transversales :", self._spin_n)
        main.addWidget(grp_p)

        # ── Statut ──────────────────────────────────────────────────────────
        self._lbl_status = QtWidgets.QLabel("Statut : —")
        self._lbl_status.setWordWrap(True)
        main.addWidget(self._lbl_status)

        # Mise à jour du statut support quand continuité change
        self._co1.currentIndexChanged.connect(self._on_cont_changed)
        self._co2.currentIndexChanged.connect(self._on_cont_changed)

        self._load_from_object()
        self._on_cont_changed()

    # ------------------------------------------------------------------

    def _on_cont_changed(self):
        self._s1.setEnabled(self._co1.currentText() == "G1")
        self._s2.setEnabled(self._co2.currentText() == "G1")

    def _load_from_object(self):
        obj = self.obj

        def _load_linksub(pick_field, prop_name):
            val = getattr(obj, prop_name, None)
            if val and isinstance(val, (tuple, list)) and val[0]:
                subs = val[1]
                sub = subs[0] if isinstance(subs, (tuple, list)) and subs else (subs or "")
                pick_field.set_ref(val[0], sub)

        _load_linksub(self._c1, "Curve1")
        _load_linksub(self._s1, "Support1")
        _load_linksub(self._c2, "Curve2")
        _load_linksub(self._s2, "Support2")

        for combo, prop in [(self._co1, "Continuity1"), (self._co2, "Continuity2")]:
            val = getattr(obj, prop, "G1")
            idx = combo.findText(str(val))
            if idx >= 0:
                combo.setCurrentIndex(idx)

        self._spin_tension.setValue(float(getattr(obj, "Tension",  0.5)))
        self._spin_n.setValue(int(getattr(obj,       "NSamples", 20)))

    # ------------------------------------------------------------------

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel

    def accept(self):
        if App.ActiveDocument is None:
            Gui.Control.closeDialog()
            return False

        if self._c1.ref() is None:
            self._lbl_status.setText("⚠  Courbe 1 requise.")
            self._lbl_status.setStyleSheet("color:red;")
            return False
        if self._c2.ref() is None:
            self._lbl_status.setText("⚠  Courbe 2 requise.")
            self._lbl_status.setStyleSheet("color:red;")
            return False

        obj = self.obj

        def _set(prop, ref):
            if ref is not None:
                try:
                    obj_r, sub = ref
                    setattr(obj, prop, (obj_r, sub))
                except Exception as exc:
                    App.Console.PrintWarning(
                        f"[AdvancedSurface] Blend set {prop} : {exc}\n"
                    )

        _set("Curve1",   self._c1.ref())
        _set("Support1", self._s1.ref())
        _set("Curve2",   self._c2.ref())
        _set("Support2", self._s2.ref())

        obj.Continuity1 = self._co1.currentText()
        obj.Continuity2 = self._co2.currentText()
        obj.Tension     = self._spin_tension.value()
        obj.NSamples    = self._spin_n.value()

        try:
            App.ActiveDocument.recompute()
            result = update_validation_only(obj, ("Face", "Shell", "Solid", "Compound"))
            if not result.success:
                abort_panel_transaction(self._transaction)
                self._lbl_status.setText("⚠  Shape invalide — vérifier les entrées.")
                self._lbl_status.setStyleSheet("color:#856404;")
                return False
            Gui.Control.closeDialog()
            commit_panel_transaction(self._transaction)
            Gui.SendMsgToActiveView("ViewFit")
            return True
        except Exception as exc:
            abort_panel_transaction(self._transaction)
            App.Console.PrintError(f"[AdvancedSurface] Blend accept : {exc}\n")
            return False

    def reject(self):
        abort_panel_transaction(self._transaction)
        try:
            if App.ActiveDocument and hasattr(self.obj, "Curve1"):
                if not getattr(self.obj, "Curve1", None):
                    App.ActiveDocument.removeObject(self.obj.Name)
                    App.ActiveDocument.recompute()
        except Exception:
            pass
        Gui.Control.closeDialog()
        return True
