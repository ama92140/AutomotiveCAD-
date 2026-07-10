# -*- coding: utf-8 -*-
"""
Panneau Qt — Balayage avancé (Advanced Sweep) type CATIA GSD.

Architecture :
  - SelectionObserver  : écoute FreeCADGui.Selection et route vers le champ actif
  - _SelectionField    : widget (QLineEdit + QPushButton) pour 1 entrée
  - AdvSweepPanel      : QDialog principal, gère la logique de visibilité et la création
"""
from __future__ import annotations

import traceback
from typing import Dict, Optional, Tuple

import FreeCAD
import FreeCADGui

try:
    from PySide6 import QtCore, QtGui, QtWidgets
except ImportError:
    from PySide2 import QtCore, QtGui, QtWidgets  # type: ignore

from core.geometry.adv_sweep_builder import (
    ProfileType, ExplicitSubType, SegmentSubType, CircleSubType,
)


# ---------------------------------------------------------------------------
# Constantes : quels champs sont visibles pour chaque (ProfileType, SubType)
# ---------------------------------------------------------------------------

# Champs shape sélectionnables
FIELD_DEFS = {
    "profile":       ("Profil",              "wire",    "Courbe/fil du profil explicite"),
    "guide1":        ("Guide 1",             "wire",    "Courbe guide principale"),
    "guide2":        ("Guide 2",             "wire",    "Courbe guide secondaire"),
    "guide3":        ("Guide 3",             "wire",    "Courbe guide tertiaire"),
    "ref_surface":   ("Surface réf.",        "surface", "Face/surface de référence"),
    "tang_surface1": ("Surface tang. 1",     "surface", "Surface de tangence 1"),
    "tang_surface2": ("Surface tang. 2",     "surface", "Surface de tangence 2"),
    "ref_curve":     ("Courbe réf.",         "wire",    "Courbe de référence"),
    "limit1":        ("Limite 1",            "wire",    "Courbe ou face limite 1"),
    "limit2":        ("Limite 2",            "wire",    "Courbe ou face limite 2"),
    "center_curve":  ("Courbe centre",       "wire",    "Courbe définissant le centre"),
}

# {(ProfileType.value, SubType.value): [field_keys_to_show]}
VISIBLE_FIELDS: Dict[Tuple[str, str], list] = {
    (ProfileType.EXPLICIT.value, ExplicitSubType.REF_SURFACE.value):
        ["profile", "guide1", "ref_surface"],
    (ProfileType.EXPLICIT.value, ExplicitSubType.TWO_GUIDES.value):
        ["profile", "guide1", "guide2"],
    (ProfileType.EXPLICIT.value, ExplicitSubType.DIRECTION.value):
        ["profile", "guide1"],  # + direction widget

    (ProfileType.SEGMENT.value, SegmentSubType.TWO_LIMITS.value):
        ["guide1", "limit1", "limit2"],
    (ProfileType.SEGMENT.value, SegmentSubType.REF_SURFACE.value):
        ["guide1", "ref_surface"],
    (ProfileType.SEGMENT.value, SegmentSubType.REF_CURVE.value):
        ["guide1", "ref_curve"],
    (ProfileType.SEGMENT.value, SegmentSubType.TANGENCY.value):
        ["guide1", "tang_surface1"],
    (ProfileType.SEGMENT.value, SegmentSubType.DRAFT.value):
        ["guide1"],  # + direction + angle
    (ProfileType.SEGMENT.value, SegmentSubType.TWO_TANGENCIES.value):
        ["guide1", "tang_surface1", "tang_surface2"],

    (ProfileType.CIRCLE.value, CircleSubType.THREE_GUIDES.value):
        ["guide1", "guide2", "guide3"],
    (ProfileType.CIRCLE.value, CircleSubType.TWO_GUIDES_RADIUS.value):
        ["guide1", "guide2"],  # + radius
    (ProfileType.CIRCLE.value, CircleSubType.CENTER_RADIUS.value):
        ["center_curve"],  # + radius
}

# Sous-types par ProfileType
SUBTYPES: Dict[str, list] = {
    ProfileType.EXPLICIT.value: [e.value for e in ExplicitSubType],
    ProfileType.SEGMENT.value:  [e.value for e in SegmentSubType],
    ProfileType.CIRCLE.value:   [e.value for e in CircleSubType],
}

# Champs scalaires visibles
SHOW_DIRECTION = {
    (ProfileType.EXPLICIT.value, ExplicitSubType.DIRECTION.value),
    (ProfileType.SEGMENT.value,  SegmentSubType.DRAFT.value),
}
SHOW_DRAFT_ANGLE = {
    (ProfileType.SEGMENT.value, SegmentSubType.DRAFT.value),
}
SHOW_RADIUS = {
    (ProfileType.CIRCLE.value, CircleSubType.THREE_GUIDES.value),   # non, pas de rayon ici
    (ProfileType.CIRCLE.value, CircleSubType.TWO_GUIDES_RADIUS.value),
    (ProfileType.CIRCLE.value, CircleSubType.CENTER_RADIUS.value),
}
# On enlève THREE_GUIDES du SHOW_RADIUS (le rayon est calculé)
SHOW_RADIUS.discard((ProfileType.CIRCLE.value, CircleSubType.THREE_GUIDES.value))

SHOW_SEG_LENGTH = {
    (ProfileType.SEGMENT.value, SegmentSubType.REF_SURFACE.value),
    (ProfileType.SEGMENT.value, SegmentSubType.TANGENCY.value),
    (ProfileType.SEGMENT.value, SegmentSubType.DRAFT.value),
    (ProfileType.SEGMENT.value, SegmentSubType.TWO_TANGENCIES.value),
}


# ---------------------------------------------------------------------------
# Widget champ de sélection
# ---------------------------------------------------------------------------

class _SelectionField(QtWidgets.QWidget):
    """
    1 ligne : label + QLineEdit (read-only, affiche l'objet sélectionné)
              + QPushButton "Sélect." qui active le mode capture.
    """
    pick_requested = QtCore.Signal(str)   # émet le nom du champ quand on clique "Sélect."

    def __init__(self, field_key: str, label: str, tooltip: str, parent=None):
        super().__init__(parent)
        self.field_key = field_key
        self._value: Optional[Tuple] = None   # (obj_ref, subname)

        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._label = QtWidgets.QLabel(f"{label} :")
        self._label.setFixedWidth(120)
        self._label.setToolTip(tooltip)

        self._edit = QtWidgets.QLineEdit()
        self._edit.setReadOnly(True)
        self._edit.setPlaceholderText("< cliquer Sélect. puis choisir dans la vue >")
        self._edit.setToolTip(tooltip)

        self._btn = QtWidgets.QPushButton("Sélect.")
        self._btn.setFixedWidth(70)
        self._btn.setCheckable(True)
        self._btn.setToolTip(f"Activer la sélection pour : {label}")
        self._btn.clicked.connect(self._on_click)

        self._clear_btn = QtWidgets.QPushButton("✕")
        self._clear_btn.setFixedWidth(24)
        self._clear_btn.setToolTip("Effacer la sélection")
        self._clear_btn.clicked.connect(self.clear)

        layout.addWidget(self._label)
        layout.addWidget(self._edit, 1)
        layout.addWidget(self._btn)
        layout.addWidget(self._clear_btn)

    def _on_click(self):
        if self._btn.isChecked():
            self.pick_requested.emit(self.field_key)
        else:
            self.pick_requested.emit("")

    def set_active(self, active: bool):
        """Change l'aspect visuel quand ce champ est actif."""
        self._btn.setChecked(active)
        self._edit.setStyleSheet(
            "background-color: #d0f0ff; border: 1px solid #0078d7;"
            if active else ""
        )

    def set_value(self, obj_ref, subname: str):
        """Enregistre la sélection et met à jour l'affichage."""
        self._value = (obj_ref, subname)
        label = obj_ref.Label if hasattr(obj_ref, "Label") else str(obj_ref)
        display = f"{label}  [{subname}]" if subname else label
        self._edit.setText(display)
        self._edit.setToolTip(display)

    def clear(self):
        self._value = None
        self._edit.clear()
        self._edit.setStyleSheet("")
        self._btn.setChecked(False)

    @property
    def value(self) -> Optional[Tuple]:
        return self._value

    @property
    def has_value(self) -> bool:
        return self._value is not None


# ---------------------------------------------------------------------------
# Observateur de sélection
# ---------------------------------------------------------------------------

class _SelectionObserver:
    """
    Observe FreeCADGui.Selection et route la sélection vers le champ actif du panneau.
    Type filtering : wire / surface / point selon le type du champ.
    """

    def __init__(self, panel: "AdvSweepPanel"):
        self._panel = panel
        self._registered = False

    def register(self):
        if not self._registered:
            FreeCADGui.Selection.addObserver(self)
            self._registered = True

    def unregister(self):
        if self._registered:
            FreeCADGui.Selection.removeObserver(self)
            self._registered = False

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
        field_def = FIELD_DEFS.get(field_key)
        if field_def is None:
            return

        expected_type = field_def[1]  # "wire", "surface", "point"

        # Vérification du type topologique
        if not self._type_ok(obj, sub_name, expected_type):
            self._panel._status(
                f"Type incorrect pour «{field_def[0]}» : attendu {expected_type}.",
                error=True,
            )
            return

        # Enregistre la sélection dans le champ
        self._panel._receive_selection(field_key, obj, sub_name)

    def removeSelection(self, doc_name, obj_name, sub_name):
        pass

    def clearSelection(self, doc_name):
        pass

    def setPreselection(self, doc_name, obj_name, sub_name):
        pass

    # ------------------------------------------------------------------

    @staticmethod
    def _type_ok(obj, sub_name: str, expected: str) -> bool:
        """Vérifie grossièrement la compatibilité topologique."""
        if not hasattr(obj, "Shape"):
            return False
        shape = obj.Shape
        if not sub_name:
            # Objet entier sélectionné
            if expected == "wire":
                return bool(shape.Wires or shape.Edges)
            if expected == "surface":
                return bool(shape.Faces or shape.Shells)
            if expected == "point":
                return bool(shape.Vertexes)
            return True
        sub_up = sub_name.upper()
        if expected == "wire":
            return sub_up.startswith("EDGE") or sub_up.startswith("WIRE")
        if expected == "surface":
            return sub_up.startswith("FACE") or sub_up.startswith("SHELL")
        if expected == "point":
            return sub_up.startswith("VERTEX")
        return True


# ---------------------------------------------------------------------------
# Dialogue principal
# ---------------------------------------------------------------------------

class AdvSweepPanel(QtWidgets.QDialog):
    """
    Boîte de dialogue CATIA-like pour la commande de balayage avancé.

    Flux :
      1. Utilisateur choisit ProfileType → les sous-types se mettent à jour.
      2. Utilisateur choisit SubType → les champs visibles se mettent à jour.
      3. Pour chaque champ : clic "Sélect." → mode capture actif (bouton enfoncé, fond bleu).
      4. Clic dans la vue 3D → SelectionObserver route vers le champ actif.
      5. OK → validation → make_adv_sweep().
    """

    def __init__(self, parent=None):
        super().__init__(parent or FreeCADGui.getMainWindow())
        self.setWindowTitle("Balayage avancé — Automotive")
        self.setMinimumWidth(520)
        self.setWindowFlags(
            self.windowFlags() | QtCore.Qt.WindowStaysOnTopHint
        )

        self._active_field: Optional[str] = None
        self._fields: Dict[str, _SelectionField] = {}
        self._observer = _SelectionObserver(self)

        self._build_ui()
        self._observer.register()
        self._update_subtypes()
        self._update_visibility()

    # ------------------------------------------------------------------
    # Construction UI
    # ------------------------------------------------------------------

    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)

        # ---- Type de profil ----
        type_group = QtWidgets.QGroupBox("Type de profil")
        type_layout = QtWidgets.QFormLayout(type_group)

        self._cb_profile_type = QtWidgets.QComboBox()
        self._cb_profile_type.addItems([e.value for e in ProfileType])
        type_layout.addRow("Type :", self._cb_profile_type)

        self._cb_subtype = QtWidgets.QComboBox()
        type_layout.addRow("Sous-type :", self._cb_subtype)

        self._cb_profile_type.currentTextChanged.connect(self._on_profile_type_changed)
        self._cb_subtype.currentTextChanged.connect(self._on_subtype_changed)
        root.addWidget(type_group)

        # ---- Champs de sélection ----
        self._sel_group = QtWidgets.QGroupBox("Entrées géométriques")
        self._sel_layout = QtWidgets.QFormLayout(self._sel_group)
        self._sel_layout.setLabelAlignment(QtCore.Qt.AlignRight)

        for key, (label, ftype, tip) in FIELD_DEFS.items():
            field = _SelectionField(key, label, tip, self)
            field.pick_requested.connect(self._on_pick_requested)
            self._fields[key] = field
            self._sel_layout.addRow(field)

        root.addWidget(self._sel_group)

        # ---- Paramètres scalaires ----
        self._scalar_group = QtWidgets.QGroupBox("Paramètres")
        scalar_layout = QtWidgets.QFormLayout(self._scalar_group)

        # Direction X, Y, Z
        self._dir_widget = QtWidgets.QWidget()
        dir_row = QtWidgets.QHBoxLayout(self._dir_widget)
        dir_row.setContentsMargins(0, 0, 0, 0)
        self._dir_x = QtWidgets.QDoubleSpinBox(); self._dir_x.setRange(-1e6, 1e6); self._dir_x.setValue(0)
        self._dir_y = QtWidgets.QDoubleSpinBox(); self._dir_y.setRange(-1e6, 1e6); self._dir_y.setValue(0)
        self._dir_z = QtWidgets.QDoubleSpinBox(); self._dir_z.setRange(-1e6, 1e6); self._dir_z.setValue(1)
        for w, lbl in ((self._dir_x, "X:"), (self._dir_y, "Y:"), (self._dir_z, "Z:")):
            dir_row.addWidget(QtWidgets.QLabel(lbl))
            dir_row.addWidget(w)
        self._dir_label = scalar_layout.addRow("Direction (X Y Z) :", self._dir_widget)

        # Angle de dépouille
        self._draft_angle = QtWidgets.QDoubleSpinBox()
        self._draft_angle.setRange(0.0, 89.0)
        self._draft_angle.setDecimals(2)
        self._draft_angle.setSuffix(" °")
        self._draft_angle.setValue(3.0)
        self._draft_row = scalar_layout.addRow("Angle de dépouille :", self._draft_angle)

        # Rayon
        self._radius = QtWidgets.QDoubleSpinBox()
        self._radius.setRange(0.001, 1e6)
        self._radius.setDecimals(3)
        self._radius.setSuffix(" mm")
        self._radius.setValue(10.0)
        self._radius_row = scalar_layout.addRow("Rayon :", self._radius)

        # Longueur segment
        self._seg_length = QtWidgets.QDoubleSpinBox()
        self._seg_length.setRange(0.001, 1e6)
        self._seg_length.setDecimals(3)
        self._seg_length.setSuffix(" mm")
        self._seg_length.setValue(50.0)
        self._seg_len_row = scalar_layout.addRow("Longueur segment :", self._seg_length)

        # Nombre de sections
        self._n_sections = QtWidgets.QSpinBox()
        self._n_sections.setRange(4, 200)
        self._n_sections.setValue(24)
        scalar_layout.addRow("Nb sections :", self._n_sections)

        root.addWidget(self._scalar_group)

        # ---- Barre de statut ----
        self._status_label = QtWidgets.QLabel()
        self._status_label.setWordWrap(True)
        self._status_label.setStyleSheet("color: #555;")
        root.addWidget(self._status_label)

        # ---- Boutons ----
        btn_box = QtWidgets.QDialogButtonBox()
        self._btn_ok     = btn_box.addButton("Créer",    QtWidgets.QDialogButtonBox.AcceptRole)
        self._btn_cancel = btn_box.addButton("Annuler",  QtWidgets.QDialogButtonBox.RejectRole)
        btn_box.accepted.connect(self._on_accept)
        btn_box.rejected.connect(self._on_reject)
        root.addWidget(btn_box)

    # ------------------------------------------------------------------
    # Mise à jour dynamique
    # ------------------------------------------------------------------

    def _on_profile_type_changed(self, text: str):
        self._deactivate_field()
        self._update_subtypes()
        self._update_visibility()

    def _on_subtype_changed(self, text: str):
        self._deactivate_field()
        self._update_visibility()

    def _update_subtypes(self):
        pt = self._cb_profile_type.currentText()
        subtypes = SUBTYPES.get(pt, [])
        self._cb_subtype.blockSignals(True)
        self._cb_subtype.clear()
        self._cb_subtype.addItems(subtypes)
        self._cb_subtype.blockSignals(False)
        if subtypes:
            self._cb_subtype.setCurrentIndex(0)

    def _update_visibility(self):
        pt  = self._cb_profile_type.currentText()
        st  = self._cb_subtype.currentText()
        key = (pt, st)

        visible_fields = VISIBLE_FIELDS.get(key, [])

        for fname, field_widget in self._fields.items():
            field_widget.setVisible(fname in visible_fields)

        # Scalaires
        show_dir   = key in SHOW_DIRECTION
        show_draft = key in SHOW_DRAFT_ANGLE
        show_rad   = key in SHOW_RADIUS
        show_seg   = key in SHOW_SEG_LENGTH

        self._dir_widget.setVisible(show_dir)
        # Retrouver les labels de la QFormLayout pour les cacher aussi
        self._set_form_row_visible(self._scalar_group, "Direction (X Y Z) :", show_dir)
        self._set_form_row_visible(self._scalar_group, "Angle de dépouille :", show_draft)
        self._draft_angle.setVisible(show_draft)
        self._set_form_row_visible(self._scalar_group, "Rayon :", show_rad)
        self._radius.setVisible(show_rad)
        self._set_form_row_visible(self._scalar_group, "Longueur segment :", show_seg)
        self._seg_length.setVisible(show_seg)

        # Cacher le groupe scalaire si rien n'est visible
        any_scalar = show_dir or show_draft or show_rad or show_seg
        self._scalar_group.setVisible(any_scalar)

    @staticmethod
    def _set_form_row_visible(group: QtWidgets.QGroupBox, label_text: str, visible: bool):
        """Cache / affiche une ligne de QFormLayout (label + widget)."""
        layout = group.layout()
        if not isinstance(layout, QtWidgets.QFormLayout):
            return
        for i in range(layout.rowCount()):
            label_item = layout.itemAt(i, QtWidgets.QFormLayout.LabelRole)
            field_item = layout.itemAt(i, QtWidgets.QFormLayout.FieldRole)
            if label_item and label_item.widget():
                if label_item.widget().text() == label_text:
                    label_item.widget().setVisible(visible)
                    if field_item and field_item.widget():
                        field_item.widget().setVisible(visible)
                    return

    # ------------------------------------------------------------------
    # Gestion de la sélection
    # ------------------------------------------------------------------

    def _on_pick_requested(self, field_key: str):
        """Un bouton "Sélect." a été cliqué."""
        if field_key == "" or field_key == self._active_field:
            self._deactivate_field()
            return
        self._deactivate_field()
        self._active_field = field_key
        field = self._fields.get(field_key)
        if field:
            field.set_active(True)
        # Désactive les autres boutons
        for k, f in self._fields.items():
            if k != field_key:
                f.set_active(False)
        self._status(
            f"Mode sélection actif pour «{FIELD_DEFS[field_key][0]}» "
            f"(type attendu : {FIELD_DEFS[field_key][1]}). Cliquez dans la vue 3D."
        )

    def _deactivate_field(self):
        self._active_field = None
        for f in self._fields.values():
            f.set_active(False)
        self._status("")

    def _receive_selection(self, field_key: str, obj, sub_name: str):
        """Appelé par l'observateur quand une sélection valide arrive."""
        field = self._fields.get(field_key)
        if field is None:
            return
        field.set_value(obj, sub_name)
        # Passe automatiquement au champ suivant visible
        self._deactivate_field()
        self._status(
            f"✔ {FIELD_DEFS[field_key][0]} : "
            f"{obj.Label}" + (f" [{sub_name}]" if sub_name else ""),
        )

    # ------------------------------------------------------------------
    # Validation & création
    # ------------------------------------------------------------------

    def _on_accept(self):
        error = self._validate()
        if error:
            self._status(f"⚠ {error}", error=True)
            QtWidgets.QMessageBox.warning(self, "Validation", error)
            return

        params = self._collect_params()
        try:
            from features.obj_adv_sweep import make_adv_sweep
            obj = make_adv_sweep(name="AdvSweep", params=params)
            if obj is None:
                raise RuntimeError("La création de l'objet a échoué (voir console)")
            FreeCADGui.SendMsgToActiveView("ViewFit")
            self._observer.unregister()
            self.accept()
        except Exception as exc:
            QtWidgets.QMessageBox.critical(
                self, "Erreur construction",
                f"{exc}\n\n{traceback.format_exc()}",
            )

    def _on_reject(self):
        self._observer.unregister()
        self.reject()

    def closeEvent(self, event):
        self._observer.unregister()
        super().closeEvent(event)

    # ------------------------------------------------------------------

    def _validate(self) -> Optional[str]:
        """Retourne un message d'erreur ou None si tout est valide."""
        pt = self._cb_profile_type.currentText()
        st = self._cb_subtype.currentText()
        key = (pt, st)
        required = VISIBLE_FIELDS.get(key, [])

        for fname in required:
            field = self._fields.get(fname)
            if field and not field.has_value:
                label = FIELD_DEFS[fname][0]
                return f"Le champ «{label}» est requis pour ce sous-type."

        if key in SHOW_RADIUS:
            if self._radius.value() <= 0:
                return "Le rayon doit être strictement positif."

        if key in SHOW_SEG_LENGTH:
            if self._seg_length.value() <= 0:
                return "La longueur de segment doit être strictement positive."

        if key in SHOW_DIRECTION:
            dx = self._dir_x.value()
            dy = self._dir_y.value()
            dz = self._dir_z.value()
            if abs(dx) < 1e-9 and abs(dy) < 1e-9 and abs(dz) < 1e-9:
                return "La direction est nulle : saisir au moins une composante non nulle."

        return None

    def _collect_params(self) -> dict:
        """Collecte toutes les données du formulaire sous forme de dict pour make_adv_sweep."""
        pt = self._cb_profile_type.currentText()
        st = self._cb_subtype.currentText()
        key = (pt, st)

        params: dict = {
            "ProfileType":    pt,
            "ExplicitSubType": st if pt == ProfileType.EXPLICIT.value else ExplicitSubType.TWO_GUIDES.value,
            "SegmentSubType":  st if pt == ProfileType.SEGMENT.value  else SegmentSubType.TWO_LIMITS.value,
            "CircleSubType":   st if pt == ProfileType.CIRCLE.value   else CircleSubType.TWO_GUIDES_RADIUS.value,
            "NSections": self._n_sections.value(),
        }

        # Champs de sélection
        for fname in VISIBLE_FIELDS.get(key, []):
            field = self._fields.get(fname)
            if field and field.has_value:
                obj_ref, sub = field.value
                prop_name = {
                    "profile":       "Profile",
                    "guide1":        "Guide1",
                    "guide2":        "Guide2",
                    "guide3":        "Guide3",
                    "ref_surface":   "RefSurface",
                    "tang_surface1": "TangSurface1",
                    "tang_surface2": "TangSurface2",
                    "ref_curve":     "RefCurve",
                    "limit1":        "Limit1",
                    "limit2":        "Limit2",
                    "center_curve":  "CenterCurve",
                }[fname]
                params[prop_name] = (obj_ref, sub)

        # Scalaires
        if key in SHOW_DIRECTION:
            params["Direction"] = (
                self._dir_x.value(),
                self._dir_y.value(),
                self._dir_z.value(),
            )
        if key in SHOW_DRAFT_ANGLE:
            params["DraftAngle"] = self._draft_angle.value()
        if key in SHOW_RADIUS:
            params["Radius"] = self._radius.value()
        if key in SHOW_SEG_LENGTH:
            params["SegLength"] = self._seg_length.value()

        return params

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _status(self, msg: str, error: bool = False):
        self._status_label.setText(msg)
        color = "#c0392b" if error else "#27ae60" if msg.startswith("✔") else "#555"
        self._status_label.setStyleSheet(f"color: {color};")


# ---------------------------------------------------------------------------
# Point d'entrée
# ---------------------------------------------------------------------------

def open_dialog():
    """Appelé par la commande FreeCAD."""
    dlg = AdvSweepPanel()
    dlg.exec_() if hasattr(dlg, "exec_") else dlg.exec()
