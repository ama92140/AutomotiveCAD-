# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Task Panel Sweep Surface

UI : 3 familles × sous-types → QStackedWidget dynamique.
Chaque page expose uniquement les champs pertinents pour le mode sélectionné.

Famille    Sous-type                    Champs principaux
───────────────────────────────────────────────────────────
Explicite  Standard                     Guide1(spine), Profile, Frenet, Solid, Transition
           Direction d'extraction       Guide1, Profile, DraftDirection, Solid, Transition
           Surface de référence ⚠C++   Guide1, Profile, RefSurface
           Deux courbes guides ⚠C++    Guide1, Profile, Guide2, ScaleProfile
Réglé      Deux limites                 Guide1, [Guide2], L1, L2
           Direction de dépouille       Guide1, DraftDirection, DraftAngle, L1, L2
           Surface de référence ⚠C++   Guide1, RefSurface, DraftAngle, L
           Surface de tangence ⚠C++    Guide1, RefSurface, L
Circulaire Rayon                        Guide1(spine), Radius
           Deux courbes guides          Guide1, Guide2, Radius, NSamples
           Trois courbes guides         Guide1, Guide2(mid), Guide3, NSamples
"""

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
    from PySide2 import QtWidgets, QtCore, QtGui
except ImportError:
    from PySide import QtGui as QtWidgets, QtCore, QtGui

from SweepFeature import SWEEP_MODES
from advanced_surface_services.common import update_validation_only

# Regroupement des modes par famille pour les radio buttons
_FAMILIES = {
    "Explicite": [
        "Explicite — Standard",
        "Explicite — Direction d'extraction",
        "Explicite — Surface de référence",
        "Explicite — Deux courbes guides",
    ],
    "Réglé": [
        "Réglé — Deux limites",
        "Réglé — Direction de dépouille",
        "Réglé — Surface de référence",
        "Réglé — Surface de tangence",
    ],
    "Circulaire": [
        "Circulaire — Rayon",
        "Circulaire — Deux courbes guides",
        "Circulaire — Trois courbes guides",
    ],
}

_FAMILY_NAMES = list(_FAMILIES.keys())

# Label court par mode (pour le combo)
_MODE_SHORT = {
    "Explicite — Standard":               "Standard",
    "Explicite — Direction d'extraction": "Direction d'extraction",
    "Explicite — Surface de référence":   "Surface de référence",
    "Explicite — Deux courbes guides":    "Deux courbes guides",
    "Réglé — Deux limites":              "Deux limites",
    "Réglé — Direction de dépouille":    "Direction de dépouille",
    "Réglé — Surface de référence":      "Surface de référence",
    "Réglé — Surface de tangence":       "Surface de tangence",
    "Circulaire — Rayon":                "Rayon (tube / pipe)",
    "Circulaire — Deux courbes guides":  "Deux courbes guides",
    "Circulaire — Trois courbes guides": "Trois courbes guides",
}


# ---------------------------------------------------------------------------
# Widget de champ de sélection (label + QLineEdit readonly + bouton "...")
# ---------------------------------------------------------------------------

class _PickField(QtWidgets.QWidget):
    """Champ de sélection : affiche le label du shape sélectionné."""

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

        # Stockage de la référence FreeCAD : (DocumentObject, subname_str) ou None
        self._ref = None
        self._label_text = label_text

        self._btn.clicked.connect(self._pick_from_selection)

    def _pick_from_selection(self):
        sel = Gui.Selection.getSelectionEx()
        if not sel:
            App.Console.PrintWarning(
                f"[AdvancedSurface] Sweep : aucune sélection pour '{self._label_text}'.\n"
            )
            return
        s = sel[0]
        obj_ref = getattr(s, "Object", None)
        if obj_ref is None:
            return
        sub_names = list(getattr(s, "SubElementNames", []) or [])
        subname = sub_names[0] if sub_names else ""
        self._ref = (obj_ref, subname)
        display = f"{obj_ref.Label}"
        if subname:
            display += f"  ›  {subname}"
        self._edit.setText(display)

    def ref(self):
        """Retourne (DocumentObject, subname_str) ou None."""
        return self._ref

    def set_ref(self, obj_ref, subname):
        """Charge une référence existante."""
        if obj_ref is None:
            self._ref = None
            self._edit.clear()
            return
        self._ref = (obj_ref, subname if subname else "")
        display = f"{obj_ref.Label}"
        if subname:
            display += f"  ›  {subname}"
        self._edit.setText(display)

    def clear(self):
        self._ref = None
        self._edit.clear()


# ---------------------------------------------------------------------------
# TaskPanel principal
# ---------------------------------------------------------------------------

class TaskPanelSweep:

    def __init__(self, obj, transaction=None):
        self.obj = obj
        self._transaction = transaction or get_panel_transaction(App.ActiveDocument, obj) or begin_panel_transaction(App.ActiveDocument, "AdvancedSurface Sweep")
        if transaction is None and not getattr(obj, "Guide1", None):
            track_temporary_object(self._transaction, obj)
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Advanced Sweep")
        self._updating = False

        main_layout = QtWidgets.QVBoxLayout(self.form)

        # ── 1. Famille ──────────────────────────────────────────────────────
        grp_family = QtWidgets.QGroupBox("Famille")
        family_layout = QtWidgets.QHBoxLayout(grp_family)
        self._family_group = QtWidgets.QButtonGroup(self.form)
        self._family_btns = {}
        for i, fname in enumerate(_FAMILY_NAMES):
            rb = QtWidgets.QRadioButton(fname)
            self._family_group.addButton(rb, i)
            family_layout.addWidget(rb)
            self._family_btns[fname] = rb
        self._family_btns[_FAMILY_NAMES[0]].setChecked(True)
        main_layout.addWidget(grp_family)

        # ── 2. Sous-type ────────────────────────────────────────────────────
        sub_layout = QtWidgets.QHBoxLayout()
        sub_layout.addWidget(QtWidgets.QLabel("Sous-type :"))
        self._subtype_combo = QtWidgets.QComboBox()
        sub_layout.addWidget(self._subtype_combo, 1)
        main_layout.addLayout(sub_layout)

        # ── 4. Pages dynamiques (QStackedWidget) ─────────────────────────────
        self._stack = QtWidgets.QStackedWidget()
        main_layout.addWidget(self._stack)

        # Création des pages → une par sous-type
        self._pages = {}       # mode_str → (index_in_stack, dict_of_widgets)
        self._build_all_pages()

        # ── 5. Options générales ─────────────────────────────────────────────
        grp_opt = QtWidgets.QGroupBox("Options générales")
        opt_form = QtWidgets.QFormLayout(grp_opt)

        self._chk_solid  = QtWidgets.QCheckBox()
        self._chk_frenet = QtWidgets.QCheckBox()
        self._chk_scale  = QtWidgets.QCheckBox()
        self._cmb_trans  = QtWidgets.QComboBox()
        self._cmb_trans.addItems(["Transformed", "RightCorner", "RoundedCorner"])
        self._spin_nsamples = QtWidgets.QSpinBox()
        self._spin_nsamples.setRange(5, 200)
        self._spin_nsamples.setValue(30)

        opt_form.addRow("Solide :", self._chk_solid)
        opt_form.addRow("Repère Frenet :", self._chk_frenet)
        opt_form.addRow("Mise à l'échelle profil :", self._chk_scale)
        opt_form.addRow("Transition coins :", self._cmb_trans)
        opt_form.addRow("Nb de tranches (sampling) :", self._spin_nsamples)
        main_layout.addWidget(grp_opt)

        # ── 6. Statut ────────────────────────────────────────────────────────
        self._lbl_status = QtWidgets.QLabel("Statut : —")
        self._lbl_status.setWordWrap(True)
        main_layout.addWidget(self._lbl_status)

        # ── Chargement de l'objet ────────────────────────────────────────────
        self._load_from_object()

        # ── Signaux ──────────────────────────────────────────────────────────
        self._family_group.idClicked.connect(self._on_family_changed)
        self._subtype_combo.currentIndexChanged.connect(self._on_subtype_changed)

    # ------------------------------------------------------------------
    # Construction des pages
    # ------------------------------------------------------------------

    def _add_page(self, mode_str, builder_fn):
        """Crée la page pour un mode et l'ajoute au stack."""
        page = QtWidgets.QWidget()
        widgets = builder_fn(page)
        idx = self._stack.addWidget(page)
        self._pages[mode_str] = (idx, widgets)

    def _build_all_pages(self):
        self._add_page("Explicite — Standard",               self._page_explicit_standard)
        self._add_page("Explicite — Direction d'extraction", self._page_explicit_pull_dir)
        self._add_page("Explicite — Surface de référence",   self._page_explicit_ref_surface)
        self._add_page("Explicite — Deux courbes guides",    self._page_explicit_two_guides)
        self._add_page("Réglé — Deux limites",               self._page_ruled_two_limits)
        self._add_page("Réglé — Direction de dépouille",     self._page_ruled_draft_dir)
        self._add_page("Réglé — Surface de référence",       self._page_ruled_ref_surface)
        self._add_page("Réglé — Surface de tangence",        self._page_ruled_tangent_surface)
        self._add_page("Circulaire — Rayon",                 self._page_circular_radius)
        self._add_page("Circulaire — Deux courbes guides",   self._page_circular_two_guides)
        self._add_page("Circulaire — Trois courbes guides",  self._page_circular_three_guides)

    # ── Pages par mode ──────────────────────────────────────────────────────

    def _page_explicit_standard(self, parent):
        form = QtWidgets.QFormLayout(parent)
        w = {
            "guide1":  _PickField("Guide1 (spine)"),
            "profile": _PickField("Profile"),
        }
        form.addRow("Guide1 (spine) :", w["guide1"])
        form.addRow("Profil :", w["profile"])
        return w

    def _page_explicit_pull_dir(self, parent):
        layout = QtWidgets.QVBoxLayout(parent)
        form = QtWidgets.QFormLayout()
        w = {
            "guide1":  _PickField("Guide1 (spine)"),
            "profile": _PickField("Profile"),
            "dir_x":   QtWidgets.QDoubleSpinBox(),
            "dir_y":   QtWidgets.QDoubleSpinBox(),
            "dir_z":   QtWidgets.QDoubleSpinBox(),
        }
        for key in ("dir_x", "dir_y", "dir_z"):
            w[key].setRange(-1.0, 1.0); w[key].setDecimals(3); w[key].setSingleStep(0.1)
        w["dir_z"].setValue(1.0)

        form.addRow("Guide1 (spine) :", w["guide1"])
        form.addRow("Profil :", w["profile"])
        dir_row = QtWidgets.QHBoxLayout()
        dir_row.addWidget(QtWidgets.QLabel("X")); dir_row.addWidget(w["dir_x"])
        dir_row.addWidget(QtWidgets.QLabel("Y")); dir_row.addWidget(w["dir_y"])
        dir_row.addWidget(QtWidgets.QLabel("Z")); dir_row.addWidget(w["dir_z"])
        form.addRow("Direction d'extraction :", dir_row)
        layout.addLayout(form)
        layout.addStretch()
        return w

    def _page_explicit_ref_surface(self, parent):
        form = QtWidgets.QFormLayout(parent)
        w = {
            "guide1":      _PickField("Guide1 (spine)"),
            "profile":     _PickField("Profile"),
            "ref_surface": _PickField("Surface de référence"),
        }
        form.addRow("Guide1 (spine) :", w["guide1"])
        form.addRow("Profil :", w["profile"])
        form.addRow("Surface de référence :", w["ref_surface"])
        return w

    def _page_explicit_two_guides(self, parent):
        layout = QtWidgets.QVBoxLayout(parent)
        note = QtWidgets.QLabel(
            "Guide2 contraint l'orientation du profil :\n"
            "l'axe Y du profil pointe toujours vers Guide2."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color:#555; font-size:11px;")
        w = {
            "guide1":  _PickField("Guide1 (spine)"),
            "profile": _PickField("Profile"),
            "guide2":  _PickField("Guide2"),
        }
        form = QtWidgets.QFormLayout()
        form.addRow("Guide1 (spine) :", w["guide1"])
        form.addRow("Profil :", w["profile"])
        form.addRow("Guide2 :", w["guide2"])
        layout.addWidget(note)
        layout.addLayout(form)
        layout.addStretch()
        return w

    def _page_ruled_ref_surface(self, parent):
        layout = QtWidgets.QVBoxLayout(parent)
        note = QtWidgets.QLabel(
            "Surface réglée faisant Angle avec RefSurface le long de Guide1.\n"
            "Angle 0° = tangent à la surface."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color:#555; font-size:11px;")
        w = {
            "guide1":      _PickField("Guide1"),
            "ref_surface": _PickField("Surface de référence"),
            "L1":          QtWidgets.QDoubleSpinBox(),
            "angle":       QtWidgets.QDoubleSpinBox(),
        }
        w["L1"].setRange(0.0, 100000.0); w["L1"].setSuffix(" mm"); w["L1"].setDecimals(2)
        w["L1"].setValue(20.0)
        w["angle"].setRange(-180.0, 180.0); w["angle"].setSuffix(" °"); w["angle"].setDecimals(2)
        form = QtWidgets.QFormLayout()
        form.addRow("Guide1 :", w["guide1"])
        form.addRow("Surface de référence :", w["ref_surface"])
        form.addRow("Longueur :", w["L1"])
        form.addRow("Angle :", w["angle"])
        layout.addWidget(note)
        layout.addLayout(form)
        layout.addStretch()
        return w

    def _page_ruled_tangent_surface(self, parent):
        layout = QtWidgets.QVBoxLayout(parent)
        note = QtWidgets.QLabel(
            "Surface réglée tangente à RefSurface le long de Guide1.\n"
            "La direction des génératrices reste dans le plan tangent de RefSurface."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color:#555; font-size:11px;")
        w = {
            "guide1":      _PickField("Guide1"),
            "ref_surface": _PickField("Surface de tangence"),
            "L1":          QtWidgets.QDoubleSpinBox(),
        }
        w["L1"].setRange(0.0, 100000.0); w["L1"].setSuffix(" mm"); w["L1"].setDecimals(2)
        w["L1"].setValue(20.0)
        form = QtWidgets.QFormLayout()
        form.addRow("Guide1 :", w["guide1"])
        form.addRow("Surface de tangence :", w["ref_surface"])
        form.addRow("Longueur :", w["L1"])
        layout.addWidget(note)
        layout.addLayout(form)
        layout.addStretch()
        return w

    def _page_ruled_two_limits(self, parent):
        layout = QtWidgets.QVBoxLayout(parent)
        form = QtWidgets.QFormLayout()
        w = {
            "guide1": _PickField("Guide1"),
            "guide2": _PickField("Guide2 (optionnel)"),
            "L1": QtWidgets.QDoubleSpinBox(),
            "L2": QtWidgets.QDoubleSpinBox(),
        }
        for key in ("L1", "L2"):
            w[key].setRange(0.0, 10000.0); w[key].setSuffix(" mm"); w[key].setDecimals(2)
        w["L1"].setValue(20.0)

        note = QtWidgets.QLabel(
            "Avec Guide2 : surface réglée Guide1→Guide2 (L1,L2 ignorés).\n"
            "Sans Guide2 : bande [-L2, +L1] le long de Guide1."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color:#555; font-size:11px;")

        form.addRow("Guide1 :", w["guide1"])
        form.addRow("Guide2 :", w["guide2"])
        form.addRow("Longueur 1 (côté +) :", w["L1"])
        form.addRow("Longueur 2 (côté -) :", w["L2"])
        layout.addWidget(note)
        layout.addLayout(form)
        layout.addStretch()
        return w

    def _page_ruled_draft_dir(self, parent):
        layout = QtWidgets.QVBoxLayout(parent)
        form = QtWidgets.QFormLayout()
        w = {
            "guide1": _PickField("Guide1"),
            "L1": QtWidgets.QDoubleSpinBox(),
            "L2": QtWidgets.QDoubleSpinBox(),
            "angle": QtWidgets.QDoubleSpinBox(),
            "dir_x": QtWidgets.QDoubleSpinBox(),
            "dir_y": QtWidgets.QDoubleSpinBox(),
            "dir_z": QtWidgets.QDoubleSpinBox(),
        }
        for key in ("L1", "L2"):
            w[key].setRange(0.0, 10000.0); w[key].setSuffix(" mm"); w[key].setDecimals(2)
        w["L1"].setValue(20.0)
        w["angle"].setRange(-90.0, 90.0); w["angle"].setSuffix(" °"); w["angle"].setDecimals(2)
        for key in ("dir_x", "dir_y", "dir_z"):
            w[key].setRange(-1.0, 1.0); w[key].setDecimals(3); w[key].setSingleStep(0.1)
        w["dir_z"].setValue(1.0)

        dir_row = QtWidgets.QHBoxLayout()
        dir_row.addWidget(QtWidgets.QLabel("X")); dir_row.addWidget(w["dir_x"])
        dir_row.addWidget(QtWidgets.QLabel("Y")); dir_row.addWidget(w["dir_y"])
        dir_row.addWidget(QtWidgets.QLabel("Z")); dir_row.addWidget(w["dir_z"])

        form.addRow("Guide1 :", w["guide1"])
        form.addRow("Direction dépouille :", dir_row)
        form.addRow("Angle de dépouille :", w["angle"])
        form.addRow("Longueur 1 (+ dir) :", w["L1"])
        form.addRow("Longueur 2 (- dir) :", w["L2"])
        layout.addLayout(form)
        layout.addStretch()
        return w

    def _page_circular_radius(self, parent):
        form = QtWidgets.QFormLayout(parent)
        w = {
            "guide1": _PickField("Guide1 (spine)"),
            "radius": QtWidgets.QDoubleSpinBox(),
        }
        w["radius"].setRange(0.001, 100000.0)
        w["radius"].setSuffix(" mm"); w["radius"].setDecimals(3); w["radius"].setValue(10.0)
        form.addRow("Guide1 (spine) :", w["guide1"])
        form.addRow("Rayon :", w["radius"])
        return w

    def _page_circular_two_guides(self, parent):
        form = QtWidgets.QFormLayout(parent)
        note = QtWidgets.QLabel(
            "Arc de cercle de Guide1 à Guide2 avec rayon donné à chaque tranche.\n"
            "Le côté du centre est déterminé automatiquement par continuité."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color:#555; font-size:11px;")
        w = {
            "guide1": _PickField("Guide1"),
            "guide2": _PickField("Guide2"),
            "radius": QtWidgets.QDoubleSpinBox(),
        }
        w["radius"].setRange(0.001, 100000.0)
        w["radius"].setSuffix(" mm"); w["radius"].setDecimals(3); w["radius"].setValue(20.0)
        # ajouter note au layout parent
        parent.layout().addWidget(note) if parent.layout() else None

        form.addRow("Guide1 :", w["guide1"])
        form.addRow("Guide2 :", w["guide2"])
        form.addRow("Rayon de l'arc :", w["radius"])

        # Recréer le layout de la page pour inclure la note
        page_layout = QtWidgets.QVBoxLayout(parent)
        page_layout.addWidget(note)
        page_layout.addLayout(form)
        page_layout.addStretch()
        return w

    def _page_circular_three_guides(self, parent):
        note = QtWidgets.QLabel(
            "Guide1 = courbe de départ de l'arc.\n"
            "Guide2 = locus des points intermédiaires (milieu de l'arc).\n"
            "Guide3 = courbe d'arrivée de l'arc."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color:#555; font-size:11px;")
        w = {
            "guide1": _PickField("Guide1 (début arc)"),
            "guide2": _PickField("Guide2 (milieu arc)"),
            "guide3": _PickField("Guide3 (fin arc)"),
        }
        form = QtWidgets.QFormLayout()
        form.addRow("Guide1 :", w["guide1"])
        form.addRow("Guide2 :", w["guide2"])
        form.addRow("Guide3 :", w["guide3"])
        page_layout = QtWidgets.QVBoxLayout(parent)
        page_layout.addWidget(note)
        page_layout.addLayout(form)
        page_layout.addStretch()
        return w

    # ------------------------------------------------------------------
    # Navigation famille / sous-type
    # ------------------------------------------------------------------

    def _current_family(self):
        btn = self._family_group.checkedButton()
        return btn.text() if btn else _FAMILY_NAMES[0]

    def _current_mode(self):
        family = self._current_family()
        modes = _FAMILIES[family]
        idx = self._subtype_combo.currentIndex()
        if 0 <= idx < len(modes):
            return modes[idx]
        return modes[0]

    def _on_family_changed(self, btn_id):
        if self._updating:
            return
        family = _FAMILY_NAMES[btn_id]
        self._refresh_subtype_combo(family)
        self._on_subtype_changed(0)

    def _refresh_subtype_combo(self, family):
        self._updating = True
        self._subtype_combo.clear()
        for m in _FAMILIES[family]:
            self._subtype_combo.addItem(_MODE_SHORT.get(m, m))
        self._updating = False

    def _on_subtype_changed(self, idx=None):
        if self._updating:
            return
        mode = self._current_mode()
        page_info = self._pages.get(mode)
        if page_info:
            self._stack.setCurrentIndex(page_info[0])
        self._update_status()

    def _update_status(self):
        mode = self._current_mode()
        self._lbl_status.setText(f"Mode : {mode}")
        self._lbl_status.setStyleSheet("color:#2a7;")

    # ------------------------------------------------------------------
    # Chargement depuis l'objet FreeCAD
    # ------------------------------------------------------------------

    def _load_from_object(self):
        obj = self.obj
        mode = getattr(obj, "SweepMode", "Explicite — Standard")

        # Sélectionner la famille et sous-type correspondants
        for fname, modes in _FAMILIES.items():
            if mode in modes:
                self._updating = True
                self._family_btns[fname].setChecked(True)
                self._refresh_subtype_combo(fname)
                idx = modes.index(mode)
                self._subtype_combo.setCurrentIndex(idx)
                self._updating = False
                break
        else:
            self._refresh_subtype_combo(_FAMILY_NAMES[0])

        # Options générales
        self._chk_solid.setChecked(bool(getattr(obj, "Solid", False)))
        self._chk_frenet.setChecked(bool(getattr(obj, "Frenet", True)))
        self._chk_scale.setChecked(bool(getattr(obj, "ScaleProfile", False)))
        tr = getattr(obj, "Transition", "Transformed")
        idx_tr = self._cmb_trans.findText(tr)
        if idx_tr >= 0:
            self._cmb_trans.setCurrentIndex(idx_tr)
        self._spin_nsamples.setValue(int(getattr(obj, "NSamples", 30)))

        # Charger les champs de la page active
        self._load_page_fields(mode)
        self._on_subtype_changed()

    def _load_page_fields(self, mode):
        """Charge les références et valeurs dans les widgets de la page du mode."""
        obj = self.obj
        page_info = self._pages.get(mode)
        if page_info is None:
            return
        _, w = page_info

        def _load_linksub(field_key, prop_name):
            if field_key not in w:
                return
            ref = getattr(obj, prop_name, None)
            if ref and isinstance(ref, (tuple, list)) and ref[0]:
                subs = ref[1]
                sub = subs[0] if isinstance(subs, (list, tuple)) and subs else (subs or "")
                w[field_key].set_ref(ref[0], sub)

        _load_linksub("guide1",      "Guide1")
        _load_linksub("guide2",      "Guide2")
        _load_linksub("guide3",      "Guide3")
        _load_linksub("profile",     "Profile")
        _load_linksub("ref_surface", "RefSurface")

        def _f(key, prop, default=None):
            if key in w:
                val = getattr(obj, prop, default)
                if val is not None:
                    w[key].setValue(float(val))

        _f("L1", "Length1", 20.0)
        _f("L2", "Length2", 0.0)
        _f("angle", "DraftAngle", 0.0)
        _f("radius", "Radius", 10.0)

        d = getattr(obj, "DraftDirection", App.Vector(0, 0, 1))
        for ax, key in [("x", "dir_x"), ("y", "dir_y"), ("z", "dir_z")]:
            if key in w:
                w[key].setValue(float(getattr(d, ax, 0.0)))

    # ------------------------------------------------------------------
    # Lecture des champs de la page active → retourne un dict de kwargs
    # ------------------------------------------------------------------

    def _collect_page_values(self):
        mode = self._current_mode()
        page_info = self._pages.get(mode)
        if page_info is None:
            return {}
        _, w = page_info

        out = {}

        def _ref(key):
            if key in w and w[key].ref() is not None:
                return w[key].ref()
            return None

        out["guide1_ref"]       = _ref("guide1")
        out["guide2_ref"]       = _ref("guide2")
        out["guide3_ref"]       = _ref("guide3")
        out["profile_ref"]      = _ref("profile")
        out["ref_surface_ref"]  = _ref("ref_surface")

        def _fval(key, default=None):
            return float(w[key].value()) if key in w else default

        out["L1"]     = _fval("L1", 20.0)
        out["L2"]     = _fval("L2", 0.0)
        out["angle"]  = _fval("angle", 0.0)
        out["radius"] = _fval("radius", 10.0)
        out["dir_x"]  = _fval("dir_x", 0.0)
        out["dir_y"]  = _fval("dir_y", 0.0)
        out["dir_z"]  = _fval("dir_z", 1.0)
        return out

    # ------------------------------------------------------------------
    # Accept / Reject
    # ------------------------------------------------------------------

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel

    def accept(self):
        if App.ActiveDocument is None:
            App.Console.PrintError("[AdvancedSurface] Aucun document actif.\n")
            Gui.Control.closeDialog()
            return False

        mode = self._current_mode()
        vals = self._collect_page_values()

        # Vérification minimale des entrées obligatoires
        if vals.get("guide1_ref") is None:
            App.Console.PrintError(
                f"[AdvancedSurface] Sweep '{mode}' : Guide1 requis.\n"
            )
            return False

        if mode.startswith("Explicite") and vals.get("profile_ref") is None:
            App.Console.PrintError(
                f"[AdvancedSurface] Sweep '{mode}' : Profile requis.\n"
            )
            return False

        obj = self.obj

        # --- Commit sur l'objet ---
        obj.SweepMode = mode

        # Guides
        def _set_linksub(prop, ref):
            if ref is not None:
                try:
                    obj_r, sub = ref
                    setattr(obj, prop, (obj_r, sub))
                except Exception as exc:
                    App.Console.PrintWarning(
                        f"[AdvancedSurface] Sweep : impossible de set {prop} : {exc}\n"
                    )

        _set_linksub("Guide1",      vals["guide1_ref"])
        _set_linksub("Guide2",      vals["guide2_ref"])
        _set_linksub("Guide3",      vals["guide3_ref"])
        _set_linksub("Profile",     vals["profile_ref"])
        _set_linksub("RefSurface",  vals["ref_surface_ref"])

        # Scalaires
        obj.Length1      = vals["L1"]
        obj.Length2      = vals["L2"]
        obj.DraftAngle   = vals["angle"]
        obj.Radius       = vals["radius"]
        obj.DraftDirection = App.Vector(vals["dir_x"], vals["dir_y"], vals["dir_z"])

        # Options générales
        obj.Solid          = self._chk_solid.isChecked()
        obj.Frenet         = self._chk_frenet.isChecked()
        obj.ScaleProfile   = self._chk_scale.isChecked()
        obj.Transition     = self._cmb_trans.currentText()
        obj.NSamples       = self._spin_nsamples.value()
        obj.ViewObject.Visibility = True

        try:
            App.ActiveDocument.recompute()
            result = update_validation_only(obj, ("Shell", "Solid", "Face", "Compound"), require_volume=obj.Solid)
            if not result.success:
                abort_panel_transaction(self._transaction)
                App.Console.PrintError(f"[AdvancedSurface] Sweep '{mode}' invalide après recompute.\n")
                return False
            Gui.Control.closeDialog()
            commit_panel_transaction(self._transaction)
            Gui.SendMsgToActiveView("ViewFit")
            return True
        except Exception as exc:
            abort_panel_transaction(self._transaction)
            App.Console.PrintError(f"[AdvancedSurface] Sweep accept erreur : {exc}\n")
            return False

    def reject(self):
        abort_panel_transaction(self._transaction)
        try:
            if App.ActiveDocument and hasattr(self.obj, "SweepMode"):
                if not getattr(self.obj, "Guide1", None):
                    App.ActiveDocument.removeObject(self.obj.Name)
                    App.ActiveDocument.recompute()
        except Exception:
            pass
        Gui.Control.closeDialog()
        return True
