# -*- coding: utf-8 -*-
"""
Panneau Qt — Point de construction (CATIA-like).

Modes : Coordonnées / Sur courbe / Sur surface / Entre 2 points.

Architecture :
  _SelectionField      : widget label + QLineEdit read-only + btn Sélect. + btn ✕
  _SelectionObserver   : écoute FreeCADGui.Selection, route vers le champ actif
  ConstructionPointPanel : QDialog principal, gère la visibilité et la création
"""
from __future__ import annotations

import importlib.util
import os
import sys
import traceback
from typing import Dict, Optional, Tuple

import FreeCAD
import FreeCADGui

try:
    from PySide6 import QtCore, QtWidgets
except ImportError:
    from PySide2 import QtCore, QtWidgets  # type: ignore

# Chemin vers la racine du module Automotive — garanti quelle que soit la façon
# dont ce panel est importé (depuis Automotive ou depuis AdvancedSurface).
_PANEL_DIR = os.path.dirname(os.path.abspath(__file__))
_MOD_DIR = os.path.normpath(os.path.join(_PANEL_DIR, "..", ".."))
if _MOD_DIR not in sys.path:
    sys.path.insert(0, _MOD_DIR)

from core.geometry.construction_builder import PointType


# ---------------------------------------------------------------------------
# Définition des champs de sélection
# { clé: (label_fr, type_topo_attendu, tooltip) }
# type_topo: "vertex", "edge", "face"
# ---------------------------------------------------------------------------
_FIELD_DEFS: Dict[str, Tuple[str, str, str]] = {
    "ref1_curve":    ("Courbe",    "edge",   "Sélectionner une arête (courbe)"),
    "ref1_surface":  ("Surface",   "face",   "Sélectionner une face (surface)"),
    "ref1_point":    ("Point 1",   "vertex", "Sélectionner un sommet ou une arête"),
    "ref2_point":    ("Point 2",   "vertex", "Sélectionner un sommet ou une arête"),
}

# Champs visibles par mode
_VISIBLE: Dict[str, list] = {
    PointType.COORDINATES.value:    [],
    PointType.ON_CURVE.value:       ["ref1_curve"],
    PointType.ON_SURFACE.value:     ["ref1_surface"],
    PointType.BETWEEN_POINTS.value: ["ref1_point", "ref2_point"],
}


# ---------------------------------------------------------------------------
# Widget champ de sélection (repris du pattern adv_sweep_panel)
# ---------------------------------------------------------------------------

class _SelectionField(QtWidgets.QWidget):
    pick_requested = QtCore.Signal(str)

    def __init__(self, key: str, label: str, tooltip: str, parent=None):
        super().__init__(parent)
        self.key = key
        self._value: Optional[Tuple] = None

        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        lbl = QtWidgets.QLabel(f"{label} :")
        lbl.setFixedWidth(80)
        lbl.setToolTip(tooltip)

        self._edit = QtWidgets.QLineEdit()
        self._edit.setReadOnly(True)
        self._edit.setPlaceholderText("< cliquer Sélect. puis choisir >")
        self._edit.setToolTip(tooltip)

        self._btn = QtWidgets.QPushButton("Sélect.")
        self._btn.setFixedWidth(70)
        self._btn.setCheckable(True)
        self._btn.clicked.connect(self._on_click)

        self._clear = QtWidgets.QPushButton("✕")
        self._clear.setFixedWidth(24)
        self._clear.clicked.connect(self.clear)

        layout.addWidget(lbl)
        layout.addWidget(self._edit, 1)
        layout.addWidget(self._btn)
        layout.addWidget(self._clear)

    def _on_click(self):
        if self._btn.isChecked():
            self.pick_requested.emit(self.key)
        else:
            self.pick_requested.emit("")

    def set_active(self, active: bool):
        self._btn.setChecked(active)
        self._edit.setStyleSheet(
            "background:#d0f0ff;border:1px solid #0078d7;" if active else ""
        )

    def set_value(self, obj_ref, subname: str):
        self._value = (obj_ref, subname)
        label = getattr(obj_ref, "Label", str(obj_ref))
        self._edit.setText(f"{label}  [{subname}]" if subname else label)

    def clear(self):
        self._value = None
        self._edit.clear()
        self._edit.setStyleSheet("")
        self._btn.setChecked(False)

    @property
    def value(self):
        return self._value

    @property
    def has_value(self) -> bool:
        return self._value is not None


# ---------------------------------------------------------------------------
# Observateur de sélection
# ---------------------------------------------------------------------------

class _SelectionObserver:
    def __init__(self, panel: "ConstructionPointPanel"):
        self._panel = panel
        self._active = False

    def register(self):
        if not self._active:
            FreeCADGui.Selection.addObserver(self)
            self._active = True

    def unregister(self):
        if self._active:
            FreeCADGui.Selection.removeObserver(self)
            self._active = False

    def addSelection(self, doc_name, obj_name, sub_name, pos):
        if self._panel._active_field is None:
            return
        doc = FreeCAD.getDocument(doc_name)
        if doc is None:
            return
        obj = doc.getObject(obj_name)
        if obj is None or not hasattr(obj, "Shape"):
            return

        field_key = self._panel._active_field
        expected  = _FIELD_DEFS.get(field_key, ("", "any", ""))[1]

        if not self._type_ok(obj, sub_name, expected):
            self._panel._status(
                f"Type incorrect — attendu : {expected}", error=True
            )
            return

        self._panel._receive_selection(field_key, obj, sub_name)

    def removeSelection(self, *_):
        pass

    def clearSelection(self, *_):
        pass

    def setPreselection(self, *_):
        pass

    @staticmethod
    def _type_ok(obj, sub: str, expected: str) -> bool:
        if not hasattr(obj, "Shape"):
            return False
        if expected == "any":
            return True
        sub_up = sub.upper() if sub else ""
        if expected == "vertex":
            if sub_up:
                return sub_up.startswith("VERTEX") or sub_up.startswith("EDGE")
            return bool(obj.Shape.Vertexes or obj.Shape.Edges)
        if expected == "edge":
            if sub_up:
                return sub_up.startswith("EDGE") or sub_up.startswith("WIRE")
            return bool(obj.Shape.Edges or obj.Shape.Wires)
        if expected == "face":
            if sub_up:
                return sub_up.startswith("FACE") or sub_up.startswith("SHELL")
            return bool(obj.Shape.Faces)
        return True


# ---------------------------------------------------------------------------
# Dialogue principal
# ---------------------------------------------------------------------------

class ConstructionPointPanel(QtWidgets.QDialog):
    """
    Boîte de dialogue CATIA-like pour créer un point de construction.
    """

    def __init__(self, parent=None):
        super().__init__(parent or FreeCADGui.getMainWindow())
        self.setWindowTitle("Point de construction — Automotive")
        self.setMinimumWidth(460)
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.WindowStaysOnTopHint)

        self._active_field: Optional[str] = None
        self._fields: Dict[str, _SelectionField] = {}
        self._observer = _SelectionObserver(self)

        self._build_ui()
        self._observer.register()
        self._update_visibility()

    # ------------------------------------------------------------------
    # Construction UI
    # ------------------------------------------------------------------

    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)

        # -- Sélection du mode --
        mode_group = QtWidgets.QGroupBox("Mode de définition")
        ml = QtWidgets.QFormLayout(mode_group)
        self._cb_mode = QtWidgets.QComboBox()
        self._cb_mode.addItems([e.value for e in PointType])
        self._cb_mode.currentTextChanged.connect(self._on_mode_changed)
        ml.addRow("Type :", self._cb_mode)
        root.addWidget(mode_group)

        # -- Coordonnées (mode Coordinates) --
        self._coord_group = QtWidgets.QGroupBox("Coordonnées")
        cl = QtWidgets.QFormLayout(self._coord_group)
        self._spn_x = self._make_coord_spin()
        self._spn_y = self._make_coord_spin()
        self._spn_z = self._make_coord_spin()
        cl.addRow("X (mm) :", self._spn_x)
        cl.addRow("Y (mm) :", self._spn_y)
        cl.addRow("Z (mm) :", self._spn_z)
        root.addWidget(self._coord_group)

        # -- Références géométriques --
        self._ref_group = QtWidgets.QGroupBox("Références géométriques")
        self._ref_layout = QtWidgets.QVBoxLayout(self._ref_group)
        for key, (label, ftype, tip) in _FIELD_DEFS.items():
            field = _SelectionField(key, label, tip, self)
            field.pick_requested.connect(self._on_pick_requested)
            self._fields[key] = field
            self._ref_layout.addWidget(field)
        root.addWidget(self._ref_group)

        # -- Paramètres numériques --
        self._param_group = QtWidgets.QGroupBox("Paramètres")
        pl = QtWidgets.QFormLayout(self._param_group)

        self._spn_curve_param = self._make_param_spin(0.5)
        self._spn_u           = self._make_param_spin(0.5)
        self._spn_v           = self._make_param_spin(0.5)
        self._spn_ratio       = self._make_param_spin(0.5)

        self._row_curve  = pl.addRow("Paramètre courbe [0;1] :", self._spn_curve_param)
        self._row_u      = pl.addRow("Paramètre U [0;1] :",      self._spn_u)
        self._row_v      = pl.addRow("Paramètre V [0;1] :",      self._spn_v)
        self._row_ratio  = pl.addRow("Ratio [0;1] :",            self._spn_ratio)
        root.addWidget(self._param_group)

        # -- Barre de statut --
        self._lbl_status = QtWidgets.QLabel()
        self._lbl_status.setWordWrap(True)
        self._lbl_status.setStyleSheet("color:#555;")
        root.addWidget(self._lbl_status)

        # -- Boutons --
        btn_box = QtWidgets.QDialogButtonBox()
        self._btn_ok = btn_box.addButton("Créer", QtWidgets.QDialogButtonBox.AcceptRole)
        btn_box.addButton("Annuler", QtWidgets.QDialogButtonBox.RejectRole)
        btn_box.accepted.connect(self._on_accept)
        btn_box.rejected.connect(self._on_reject)
        root.addWidget(btn_box)

    @staticmethod
    def _make_coord_spin() -> QtWidgets.QDoubleSpinBox:
        s = QtWidgets.QDoubleSpinBox()
        s.setRange(-1e6, 1e6)
        s.setDecimals(3)
        s.setSingleStep(1.0)
        return s

    @staticmethod
    def _make_param_spin(default: float) -> QtWidgets.QDoubleSpinBox:
        s = QtWidgets.QDoubleSpinBox()
        s.setRange(0.0, 1.0)
        s.setDecimals(4)
        s.setSingleStep(0.01)
        s.setValue(default)
        return s

    # ------------------------------------------------------------------
    # Visibilité dynamique
    # ------------------------------------------------------------------

    def _on_mode_changed(self, _text: str):
        self._deactivate_field()
        self._update_visibility()

    def _update_visibility(self):
        mode = self._cb_mode.currentText()
        visible_keys = _VISIBLE.get(mode, [])

        show_coords = (mode == PointType.COORDINATES.value)
        self._coord_group.setVisible(show_coords)

        show_refs = bool(visible_keys)
        self._ref_group.setVisible(show_refs)
        for key, field in self._fields.items():
            field.setVisible(key in visible_keys)

        self._param_group.setVisible(mode != PointType.COORDINATES.value)

        # Paramètres numériques selon le mode
        self._spn_curve_param.setVisible(mode == PointType.ON_CURVE.value)
        self._spn_u.setVisible(mode == PointType.ON_SURFACE.value)
        self._spn_v.setVisible(mode == PointType.ON_SURFACE.value)
        self._spn_ratio.setVisible(mode == PointType.BETWEEN_POINTS.value)

        self._set_form_row_visible(self._param_group, "Paramètre courbe [0;1] :",
                                   mode == PointType.ON_CURVE.value)
        self._set_form_row_visible(self._param_group, "Paramètre U [0;1] :",
                                   mode == PointType.ON_SURFACE.value)
        self._set_form_row_visible(self._param_group, "Paramètre V [0;1] :",
                                   mode == PointType.ON_SURFACE.value)
        self._set_form_row_visible(self._param_group, "Ratio [0;1] :",
                                   mode == PointType.BETWEEN_POINTS.value)

        if mode == PointType.COORDINATES.value:
            self._param_group.setVisible(False)

        self.adjustSize()

    @staticmethod
    def _set_form_row_visible(group: QtWidgets.QGroupBox, label_text: str, visible: bool):
        layout = group.layout()
        if not isinstance(layout, QtWidgets.QFormLayout):
            return
        for i in range(layout.rowCount()):
            lbl_item = layout.itemAt(i, QtWidgets.QFormLayout.LabelRole)
            fld_item = layout.itemAt(i, QtWidgets.QFormLayout.FieldRole)
            if lbl_item and lbl_item.widget() and lbl_item.widget().text() == label_text:
                lbl_item.widget().setVisible(visible)
                if fld_item and fld_item.widget():
                    fld_item.widget().setVisible(visible)
                return

    # ------------------------------------------------------------------
    # Gestion de la sélection
    # ------------------------------------------------------------------

    def _on_pick_requested(self, key: str):
        if key == "" or key == self._active_field:
            self._deactivate_field()
            return
        self._deactivate_field()
        self._active_field = key
        for k, f in self._fields.items():
            f.set_active(k == key)
        label, ftype, _ = _FIELD_DEFS[key]
        self._status(f"Mode sélection : «{label}» (attendu : {ftype}) — cliquez dans la vue 3D.")

    def _deactivate_field(self):
        self._active_field = None
        for f in self._fields.values():
            f.set_active(False)
        self._status("")

    def _receive_selection(self, key: str, obj, sub: str):
        field = self._fields.get(key)
        if field:
            field.set_value(obj, sub)
        self._deactivate_field()
        label = _FIELD_DEFS[key][0]
        lbl_obj = getattr(obj, "Label", str(obj))
        self._status(f"✔ {label} : {lbl_obj}" + (f" [{sub}]" if sub else ""))

    # ------------------------------------------------------------------
    # Validation & création
    # ------------------------------------------------------------------

    def _on_accept(self):
        err = self._validate()
        if err:
            self._status(f"⚠ {err}", error=True)
            QtWidgets.QMessageBox.warning(self, "Validation", err)
            return

        params = self._collect_params()
        try:
            # Import par chemin direct pour éviter les conflits de namespace
            # dans l'environnement sys.path de FreeCAD.
            _spec = importlib.util.spec_from_file_location(
                "_automotive_obj_construction_point",
                os.path.join(_MOD_DIR, "features", "obj_construction_point.py"),
            )
            _m = importlib.util.module_from_spec(_spec)
            _spec.loader.exec_module(_m)
            obj = _m.make_construction_point(name="ConstructionPoint", params=params)
            if obj is None:
                raise RuntimeError("Échec de la création (voir console FreeCAD).")
            FreeCADGui.SendMsgToActiveView("ViewFit")
            self._observer.unregister()
            self.close()
        except Exception as exc:
            QtWidgets.QMessageBox.critical(
                self, "Erreur construction",
                f"{exc}\n\n{traceback.format_exc()}",
            )

    def _on_reject(self):
        self._observer.unregister()
        self.close()

    def closeEvent(self, event):
        self._observer.unregister()
        super().closeEvent(event)

    # ------------------------------------------------------------------

    def _validate(self) -> Optional[str]:
        mode = self._cb_mode.currentText()
        required_fields = _VISIBLE.get(mode, [])
        for key in required_fields:
            if not self._fields[key].has_value:
                return f"Le champ «{_FIELD_DEFS[key][0]}» est requis."
        return None

    def _collect_params(self) -> dict:
        mode = self._cb_mode.currentText()
        params: dict = {"PointType": mode}

        if mode == PointType.COORDINATES.value:
            params["X"] = self._spn_x.value()
            params["Y"] = self._spn_y.value()
            params["Z"] = self._spn_z.value()

        elif mode == PointType.ON_CURVE.value:
            v = self._fields["ref1_curve"].value
            if v:
                params["Ref1"] = v
            params["CurveParam"] = self._spn_curve_param.value()

        elif mode == PointType.ON_SURFACE.value:
            v = self._fields["ref1_surface"].value
            if v:
                params["Ref1"] = v
            params["UParam"] = self._spn_u.value()
            params["VParam"] = self._spn_v.value()

        elif mode == PointType.BETWEEN_POINTS.value:
            v1 = self._fields["ref1_point"].value
            v2 = self._fields["ref2_point"].value
            if v1:
                params["Ref1"] = v1
            if v2:
                params["Ref2"] = v2
            params["Ratio"] = self._spn_ratio.value()

        return params

    # ------------------------------------------------------------------

    def _status(self, msg: str, error: bool = False):
        self._lbl_status.setText(msg)
        color = "#c0392b" if error else "#27ae60" if msg.startswith("✔") else "#555"
        self._lbl_status.setStyleSheet(f"color:{color};")


# ---------------------------------------------------------------------------
# Point d'entrée
# ---------------------------------------------------------------------------

_active_dialog: Optional["ConstructionPointPanel"] = None


def open_dialog():
    """Ouvre le panneau en mode NON-MODAL pour permettre la sélection 3D."""
    global _active_dialog
    if _active_dialog is not None:
        try:
            if _active_dialog.isVisible():
                _active_dialog.raise_()
                _active_dialog.activateWindow()
                return
        except Exception:
            pass
        _active_dialog = None
    _active_dialog = ConstructionPointPanel()
    _active_dialog.show()
    _active_dialog.raise_()
    _active_dialog.activateWindow()
