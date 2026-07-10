# -*- coding: utf-8 -*-
"""
Panneau Qt — Ligne de construction (CATIA-like).

Modes :
  TwoPoints       : 2 points
  PointDirection  : point + axe/vecteur direction + longueur
  NormalSurface   : surface + UV + longueur + inversion
  NormalPlane     : plan + point + longueur + inversion
  ExtremumCurve   : courbe + axe + max/min + longueur
  ExtremumSurface : surface + axe + max/min + longueur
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

_PANEL_DIR = os.path.dirname(os.path.abspath(__file__))
_MOD_DIR = os.path.normpath(os.path.join(_PANEL_DIR, "..", ".."))
if _MOD_DIR not in sys.path:
    sys.path.insert(0, _MOD_DIR)

from core.geometry.construction_builder import (
    LineType, AxisDirection, ExtremumKind
)


# ---------------------------------------------------------------------------
# Définition des champs de sélection
# { clé: (label_fr, type_topo, tooltip) }
# ---------------------------------------------------------------------------
_FIELD_DEFS: Dict[str, Tuple[str, str, str]] = {
    "point1":     ("Point 1",           "vertex", "Premier point"),
    "point2":     ("Point 2",           "vertex", "Second point"),
    "point_ref":  ("Point réf.",        "vertex", "Point de référence"),
    "surface_ref":("Surface réf.",      "face",   "Face / surface de référence"),
    "plane_ref":  ("Plan réf.",         "face",   "Face plane de référence"),
    "curve_ref":  ("Courbe réf.",       "edge",   "Arête / courbe de référence"),
}

# Champs sélectionnables visibles par mode
_VISIBLE_FIELDS: Dict[str, list] = {
    LineType.TWO_POINTS.value:       ["point1", "point2"],
    LineType.POINT_DIRECTION.value:  ["point_ref"],
    LineType.NORMAL_SURFACE.value:   ["surface_ref"],
    LineType.NORMAL_PLANE.value:     ["plane_ref", "point_ref"],
    LineType.EXTREMUM_CURVE.value:   ["curve_ref"],
    LineType.EXTREMUM_SURFACE.value: ["surface_ref"],
}

# Paramètres numériques / combo visibles par mode
_SHOW_DIRECTION  = {LineType.POINT_DIRECTION.value}
_SHOW_UV         = {LineType.NORMAL_SURFACE.value}
_SHOW_REVERSE    = {LineType.NORMAL_SURFACE.value, LineType.NORMAL_PLANE.value}
_SHOW_AXIS_XYZ   = {LineType.EXTREMUM_CURVE.value, LineType.EXTREMUM_SURFACE.value}
_SHOW_EXTREM     = {LineType.EXTREMUM_CURVE.value, LineType.EXTREMUM_SURFACE.value}
_SHOW_LENGTH     = set(LineType.__members__[m].value for m in LineType.__members__
                       if m != "TWO_POINTS")


# ---------------------------------------------------------------------------
# Widget champ de sélection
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
        lbl.setFixedWidth(90)
        lbl.setToolTip(tooltip)

        self._edit = QtWidgets.QLineEdit()
        self._edit.setReadOnly(True)
        self._edit.setPlaceholderText("< Sélect. puis cliquer dans la vue >")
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
        self.pick_requested.emit(self.key if self._btn.isChecked() else "")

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
    def __init__(self, panel: "ConstructionLinePanel"):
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

        key      = self._panel._active_field
        expected = _FIELD_DEFS.get(key, ("", "any", ""))[1]

        if not self._type_ok(obj, sub_name, expected):
            self._panel._status(
                f"Type incorrect pour «{_FIELD_DEFS[key][0]}» : attendu {expected}.",
                error=True,
            )
            return
        self._panel._receive_selection(key, obj, sub_name)

    def removeSelection(self, *_): pass
    def clearSelection(self, *_):  pass
    def setPreselection(self, *_): pass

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

class ConstructionLinePanel(QtWidgets.QDialog):
    """Boîte de dialogue CATIA-like pour créer une ligne de construction."""

    def __init__(self, parent=None):
        super().__init__(parent or FreeCADGui.getMainWindow())
        self.setWindowTitle("Ligne de construction — Automotive")
        self.setMinimumWidth(480)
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

        # -- Mode --
        mode_group = QtWidgets.QGroupBox("Mode de définition")
        ml = QtWidgets.QFormLayout(mode_group)
        self._cb_mode = QtWidgets.QComboBox()
        self._cb_mode.addItems([e.value for e in LineType])
        self._cb_mode.currentTextChanged.connect(self._on_mode_changed)
        ml.addRow("Type :", self._cb_mode)
        root.addWidget(mode_group)

        # -- Références géométriques --
        self._ref_group = QtWidgets.QGroupBox("Références géométriques")
        self._ref_layout = QtWidgets.QVBoxLayout(self._ref_group)
        for key, (label, ftype, tip) in _FIELD_DEFS.items():
            field = _SelectionField(key, label, tip, self)
            field.pick_requested.connect(self._on_pick_requested)
            self._fields[key] = field
            self._ref_layout.addWidget(field)
        root.addWidget(self._ref_group)

        # -- Paramètres scalaires --
        self._param_group = QtWidgets.QGroupBox("Paramètres")
        pl = QtWidgets.QFormLayout(self._param_group)

        # Direction (PointDirection, mode Custom)
        self._dir_widget = QtWidgets.QWidget()
        dir_row = QtWidgets.QHBoxLayout(self._dir_widget)
        dir_row.setContentsMargins(0, 0, 0, 0)
        self._dir_x = self._make_dir_spin(1.0)
        self._dir_y = self._make_dir_spin(0.0)
        self._dir_z = self._make_dir_spin(0.0)
        for w, lbl in ((self._dir_x, "X:"), (self._dir_y, "Y:"), (self._dir_z, "Z:")):
            dir_row.addWidget(QtWidgets.QLabel(lbl))
            dir_row.addWidget(w)
        pl.addRow("Vecteur direction :", self._dir_widget)

        # Axe (PointDirection: X/Y/Z/Custom | Extremum: X/Y/Z)
        self._cb_axis = QtWidgets.QComboBox()
        self._cb_axis.addItems([e.value for e in AxisDirection])
        self._cb_axis.setCurrentText(AxisDirection.Z.value)
        self._cb_axis.currentTextChanged.connect(self._on_axis_changed)
        pl.addRow("Axe direction :", self._cb_axis)

        # Extrémum max/min
        self._cb_extrem = QtWidgets.QComboBox()
        self._cb_extrem.addItems([e.value for e in ExtremumKind])
        pl.addRow("Extrémum :", self._cb_extrem)

        # U, V pour NormalSurface
        self._spn_u = self._make_param_spin(0.5)
        self._spn_v = self._make_param_spin(0.5)
        pl.addRow("Paramètre U [0;1] :", self._spn_u)
        pl.addRow("Paramètre V [0;1] :", self._spn_v)

        # Longueur
        self._spn_length = QtWidgets.QDoubleSpinBox()
        self._spn_length.setRange(0.001, 1e6)
        self._spn_length.setDecimals(3)
        self._spn_length.setSuffix(" mm")
        self._spn_length.setValue(100.0)
        pl.addRow("Longueur :", self._spn_length)

        # Reverse
        self._chk_reverse = QtWidgets.QCheckBox("Inverser la direction")
        pl.addRow("", self._chk_reverse)

        root.addWidget(self._param_group)

        # -- Statut --
        self._lbl_status = QtWidgets.QLabel()
        self._lbl_status.setWordWrap(True)
        self._lbl_status.setStyleSheet("color:#555;")
        root.addWidget(self._lbl_status)

        # -- Boutons --
        btn_box = QtWidgets.QDialogButtonBox()
        btn_box.addButton("Créer",    QtWidgets.QDialogButtonBox.AcceptRole)
        btn_box.addButton("Annuler",  QtWidgets.QDialogButtonBox.RejectRole)
        btn_box.accepted.connect(self._on_accept)
        btn_box.rejected.connect(self._on_reject)
        root.addWidget(btn_box)

    @staticmethod
    def _make_dir_spin(default: float) -> QtWidgets.QDoubleSpinBox:
        s = QtWidgets.QDoubleSpinBox()
        s.setRange(-1e6, 1e6)
        s.setDecimals(4)
        s.setSingleStep(0.1)
        s.setValue(default)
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

    def _on_axis_changed(self, text: str):
        # Montre le widget vecteur seulement si Custom ET mode PointDirection
        mode = self._cb_mode.currentText()
        show_custom = (mode == LineType.POINT_DIRECTION.value
                       and text == AxisDirection.CUSTOM.value)
        self._dir_widget.setVisible(show_custom)
        self._set_form_row_visible(self._param_group, "Vecteur direction :", show_custom)

    def _update_visibility(self):
        mode = self._cb_mode.currentText()
        vis_keys = _VISIBLE_FIELDS.get(mode, [])

        self._ref_group.setVisible(bool(vis_keys))
        for key, field in self._fields.items():
            field.setVisible(key in vis_keys)

        # Axe
        show_axis = mode in _SHOW_DIRECTION | _SHOW_AXIS_XYZ
        self._set_form_row_visible(self._param_group, "Axe direction :", show_axis)
        self._cb_axis.setVisible(show_axis)

        # Peupler l'axe selon le mode
        self._cb_axis.blockSignals(True)
        cur = self._cb_axis.currentText()
        self._cb_axis.clear()
        if mode in _SHOW_DIRECTION:
            self._cb_axis.addItems([e.value for e in AxisDirection])
        else:
            self._cb_axis.addItems([AxisDirection.X.value, AxisDirection.Y.value,
                                    AxisDirection.Z.value])
        if cur in [self._cb_axis.itemText(i) for i in range(self._cb_axis.count())]:
            self._cb_axis.setCurrentText(cur)
        else:
            self._cb_axis.setCurrentIndex(2)  # Z par défaut
        self._cb_axis.blockSignals(False)

        # Vecteur direction custom
        show_custom_vec = (mode in _SHOW_DIRECTION
                           and self._cb_axis.currentText() == AxisDirection.CUSTOM.value)
        self._dir_widget.setVisible(show_custom_vec)
        self._set_form_row_visible(self._param_group, "Vecteur direction :", show_custom_vec)

        # UV
        show_uv = mode in _SHOW_UV
        self._spn_u.setVisible(show_uv)
        self._spn_v.setVisible(show_uv)
        self._set_form_row_visible(self._param_group, "Paramètre U [0;1] :", show_uv)
        self._set_form_row_visible(self._param_group, "Paramètre V [0;1] :", show_uv)

        # Extrémum
        show_ext = mode in _SHOW_EXTREM
        self._cb_extrem.setVisible(show_ext)
        self._set_form_row_visible(self._param_group, "Extrémum :", show_ext)

        # Reverse
        show_rev = mode in _SHOW_REVERSE
        self._chk_reverse.setVisible(show_rev)
        self._set_form_row_visible(self._param_group, "", show_rev)

        # Longueur
        show_len = mode in _SHOW_LENGTH
        self._spn_length.setVisible(show_len)
        self._set_form_row_visible(self._param_group, "Longueur :", show_len)

        # Cacher le groupe paramètre si rien n'est visible
        any_param = show_axis or show_uv or show_ext or show_len or show_rev
        self._param_group.setVisible(any_param)

        self.adjustSize()

    @staticmethod
    def _set_form_row_visible(group: QtWidgets.QGroupBox, label_text: str, visible: bool):
        layout = group.layout()
        if not isinstance(layout, QtWidgets.QFormLayout):
            return
        for i in range(layout.rowCount()):
            lbl_item = layout.itemAt(i, QtWidgets.QFormLayout.LabelRole)
            fld_item = layout.itemAt(i, QtWidgets.QFormLayout.FieldRole)
            if lbl_item and lbl_item.widget():
                if lbl_item.widget().text() == label_text:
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
        self._status(
            f"Mode sélection : «{label}» (attendu : {ftype}) — cliquez dans la vue 3D."
        )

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
        label   = _FIELD_DEFS[key][0]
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
            _spec = importlib.util.spec_from_file_location(
                "_automotive_obj_construction_line",
                os.path.join(_MOD_DIR, "features", "obj_construction_line.py"),
            )
            _m = importlib.util.module_from_spec(_spec)
            _spec.loader.exec_module(_m)
            obj = _m.make_construction_line(name="ConstructionLine", params=params)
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
        for key in _VISIBLE_FIELDS.get(mode, []):
            if not self._fields[key].has_value:
                return f"Le champ «{_FIELD_DEFS[key][0]}» est requis."

        if mode in _SHOW_DIRECTION and self._cb_axis.currentText() == AxisDirection.CUSTOM.value:
            dx, dy, dz = self._dir_x.value(), self._dir_y.value(), self._dir_z.value()
            if abs(dx) < 1e-9 and abs(dy) < 1e-9 and abs(dz) < 1e-9:
                return "Le vecteur direction est nul."

        if mode in _SHOW_LENGTH and self._spn_length.value() <= 0:
            return "La longueur doit être strictement positive."

        return None

    def _collect_params(self) -> dict:
        mode = self._cb_mode.currentText()
        params: dict = {"LineType": mode}

        # Champs de sélection
        field_map = {
            "point1":      "Point1",
            "point2":      "Point2",
            "point_ref":   "PointRef",
            "surface_ref": "SurfaceRef",
            "plane_ref":   "PlaneRef",
            "curve_ref":   "CurveRef",
        }
        for key in _VISIBLE_FIELDS.get(mode, []):
            v = self._fields[key].value
            if v:
                params[field_map[key]] = v

        # Direction / axe
        if mode in _SHOW_DIRECTION | _SHOW_AXIS_XYZ:
            params["DirectionAxis"] = self._cb_axis.currentText()
            if self._cb_axis.currentText() == AxisDirection.CUSTOM.value:
                params["Direction"] = (
                    self._dir_x.value(),
                    self._dir_y.value(),
                    self._dir_z.value(),
                )

        # UV
        if mode in _SHOW_UV:
            params["UParam"] = self._spn_u.value()
            params["VParam"] = self._spn_v.value()

        # Extrémum
        if mode in _SHOW_EXTREM:
            params["ExtremumKind"] = self._cb_extrem.currentText()

        # Longueur
        if mode in _SHOW_LENGTH:
            params["Length"] = self._spn_length.value()

        # Reverse
        if mode in _SHOW_REVERSE:
            params["Reverse"] = self._chk_reverse.isChecked()

        return params

    # ------------------------------------------------------------------

    def _status(self, msg: str, error: bool = False):
        self._lbl_status.setText(msg)
        color = "#c0392b" if error else "#27ae60" if msg.startswith("✔") else "#555"
        self._lbl_status.setStyleSheet(f"color:{color};")


# ---------------------------------------------------------------------------
# Point d'entrée
# ---------------------------------------------------------------------------

_active_dialog: Optional["ConstructionLinePanel"] = None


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
    _active_dialog = ConstructionLinePanel()
    _active_dialog.show()
    _active_dialog.raise_()
    _active_dialog.activateWindow()
