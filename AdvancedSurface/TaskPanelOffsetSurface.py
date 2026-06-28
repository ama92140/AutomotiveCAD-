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
from advanced_surface_services.common import update_validation_only

try:
    from PySide2 import QtWidgets, QtCore
except ImportError:
    from PySide import QtGui as QtWidgets, QtCore


class _PickField(QtWidgets.QWidget):
    def __init__(self, label_text, parent=None):
        super().__init__(parent)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._edit = QtWidgets.QLineEdit()
        self._edit.setReadOnly(True)
        self._edit.setPlaceholderText("Aucune sélection")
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
                f"[AdvancedSurface] Offset : aucune sélection pour '{self._label}'.\n"
            )
            return
        s = sel[0]
        obj_ref = getattr(s, "Object", None)
        if obj_ref is None:
            return
        subs = list(getattr(s, "SubElementNames", []) or [])
        sub = subs[0] if subs else ""
        self._ref = (obj_ref, sub)
        display = obj_ref.Label + (f"  ›  {sub}" if sub else "")
        self._edit.setText(display)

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


class TaskPanelOffsetSurface:

    def __init__(self, obj, transaction=None):
        self.obj = obj
        self._transaction = transaction or get_panel_transaction(App.ActiveDocument, obj) or begin_panel_transaction(App.ActiveDocument, "AdvancedSurface Offset")
        if transaction is None and not getattr(obj, "SourceSurface", None):
            track_temporary_object(self._transaction, obj)
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Parallèle d'une surface")

        main = QtWidgets.QVBoxLayout(self.form)

        # ── Source ──────────────────────────────────────────────────────────
        grp_src = QtWidgets.QGroupBox("Source")
        frm_src = QtWidgets.QFormLayout(grp_src)
        self._pick_src = _PickField("Surface source")
        frm_src.addRow("Surface source :", self._pick_src)
        main.addWidget(grp_src)

        # ── Paramètres ──────────────────────────────────────────────────────
        grp_p = QtWidgets.QGroupBox("Paramètres")
        frm_p = QtWidgets.QFormLayout(grp_p)

        self._spin_dist = QtWidgets.QDoubleSpinBox()
        self._spin_dist.setRange(-100000.0, 100000.0)
        self._spin_dist.setSuffix(" mm")
        self._spin_dist.setDecimals(3)
        self._spin_dist.setValue(10.0)

        self._chk_both = QtWidgets.QCheckBox()

        frm_p.addRow("Distance :", self._spin_dist)
        frm_p.addRow("Les deux côtés :", self._chk_both)
        main.addWidget(grp_p)

        # ── Statut ──────────────────────────────────────────────────────────
        self._lbl_status = QtWidgets.QLabel("Statut : —")
        self._lbl_status.setWordWrap(True)
        main.addWidget(self._lbl_status)

        self._load_from_object()

    # ------------------------------------------------------------------

    def _load_from_object(self):
        obj = self.obj
        src = getattr(obj, "SourceSurface", None)
        if src and isinstance(src, (tuple, list)) and src[0]:
            subs = src[1]
            sub = subs[0] if isinstance(subs, (tuple, list)) and subs else (subs or "")
            self._pick_src.set_ref(src[0], sub)
        self._spin_dist.setValue(float(getattr(obj, "Distance", 10.0)))
        self._chk_both.setChecked(bool(getattr(obj, "BothSides", False)))

    # ------------------------------------------------------------------

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel

    def accept(self):
        if App.ActiveDocument is None:
            Gui.Control.closeDialog()
            return False

        ref = self._pick_src.ref()
        if ref is None:
            App.Console.PrintError("[AdvancedSurface] Offset : Surface source requise.\n")
            self._lbl_status.setText("⚠  Surface source requise.")
            self._lbl_status.setStyleSheet("color:red;")
            return False

        obj = self.obj
        try:
            obj_r, sub = ref
            obj.SourceSurface = (obj_r, sub)
        except Exception as exc:
            App.Console.PrintWarning(f"[AdvancedSurface] Offset set SourceSurface : {exc}\n")

        obj.Distance  = self._spin_dist.value()
        obj.BothSides = self._chk_both.isChecked()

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
            App.Console.PrintError(f"[AdvancedSurface] Offset accept : {exc}\n")
            return False

    def reject(self):
        abort_panel_transaction(self._transaction)
        try:
            if App.ActiveDocument and hasattr(self.obj, "Distance"):
                src = getattr(self.obj, "SourceSurface", None)
                if not src or (isinstance(src, (tuple, list)) and not src[0]):
                    App.ActiveDocument.removeObject(self.obj.Name)
                    App.ActiveDocument.recompute()
        except Exception:
            pass
        Gui.Control.closeDialog()
        return True
