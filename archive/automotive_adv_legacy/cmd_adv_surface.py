# -*- coding: utf-8 -*-
"""
Commande FreeCAD : Automotive_AdvSurface.

Lance un panneau de tâche permettant à l'utilisateur de :
  - choisir le mode (Explicite | Réglée),
  - sélectionner les entrées (spine, surface de référence, profil, 2e courbe),
  - paramétrer les options (longueur profil, sections, offset, direction),
  - valider pour créer l'objet FeatureAdvSurface.

Le panneau de tâche est implémenté via FreeCADGui.Control.showDialog().
La création de l'objet est déléguée à features.obj_adv_surface.make_adv_surface().
"""
from __future__ import annotations

import traceback
from typing import Optional

import FreeCAD
import FreeCADGui


# ─────────────────────────────────────────────────────────────────────────────
#  Commande
# ─────────────────────────────────────────────────────────────────────────────

class CmdAdvSurface:
    """Commande FreeCAD : crée une surface avancée (Explicite ou Réglée)."""

    def GetResources(self):
        import os
        _bdir = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
        icon = os.path.join(_bdir, "ui", "resources", "icons", "menu_voiture.svg")
        return {
            "MenuText": "Surface avancée…",
            "ToolTip":  "Crée une surface avancée automobile (Explicite / Réglée)",
            "Pixmap":   icon,
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        try:
            panel = AdvSurfaceTaskPanel()
            FreeCADGui.Control.showDialog(panel)
        except Exception:
            FreeCAD.Console.PrintError(
                "[Automotive] CmdAdvSurface.Activated:\n"
                + traceback.format_exc() + "\n"
            )


# ─────────────────────────────────────────────────────────────────────────────
#  Panneau de tâche
# ─────────────────────────────────────────────────────────────────────────────

class AdvSurfaceTaskPanel:
    """
    Panneau de tâche Qt pour la configuration et la création de la surface avancée.

    Structure du formulaire :
      ┌─ Mode ──────────────────────────────────────────────────────────────┐
      │  [Explicite ▼]                                                       │
      │  Sous-mode réglée : [2 Courbes ▼]                                   │
      ├─ Entrées ────────────────────────────────────────────────────────────┤
      │  Spine       : [Sélectionner]  ← arête sélectionnée               │
      │  RefSurface  : [Sélectionner]  ← face sélectionnée                │
      │  Profil      : [Sélectionner]  ← optionnel (mode Explicite)        │
      │  Courbe 2    : [Sélectionner]  ← mode Réglée 2 Courbes             │
      ├─ Paramètres ─────────────────────────────────────────────────────────┤
      │  Longueur profil (mm) : [30]                                         │
      │  Sections             : [20]                                         │
      │  Offset (mm)          : [30]                                         │
      │  Direction            : [0, 0, 1]                                    │
      ├─ Options ────────────────────────────────────────────────────────────┤
      │  ☐ Fermer les extrémités                                             │
      │  ☐ Mode contact surface (spine sur la surface)                       │
      └──────────────────────────────────────────────────────────────────────┘

    Note : si PySide2/PySide6 n'est pas disponible, le panneau est créé avec
    un widget minimal. Le widget de sélection utilise la sélection FreeCAD
    active (Selection.getSelection()).
    """

    def __init__(self):
        self._params: dict = {
            "SurfaceMode":    "Explicite",
            "RuledSubMode":   "2 Courbes",
            "Spine":          None,
            "RefSurface":     None,
            "Profile":        None,
            "Curve2":         None,
            "ProfileLength":  30.0,
            "NSections":      20,
            "Offset":         30.0,
            "Direction":      [0.0, 0.0, 1.0],
            "MakeSolid":      False,
            "UseContactMode": False,
        }
        self.form = self._build_form()

    # ------------------------------------------------------------------
    # Construction du formulaire Qt
    # ------------------------------------------------------------------

    def _build_form(self):
        try:
            from PySide2 import QtWidgets, QtCore
        except ImportError:
            try:
                from PySide6 import QtWidgets, QtCore
            except ImportError:
                # Repli minimal
                return self._build_minimal_form()

        widget = QtWidgets.QWidget()
        widget.setWindowTitle("Surface avancée")
        layout = QtWidgets.QVBoxLayout(widget)

        # ── Mode ──────────────────────────────────────────────────────────────
        grp_mode = QtWidgets.QGroupBox("Mode de construction")
        lay_mode = QtWidgets.QFormLayout(grp_mode)

        self._combo_mode = QtWidgets.QComboBox()
        self._combo_mode.addItems(["Explicite", "Réglée"])
        self._combo_mode.currentTextChanged.connect(self._on_mode_changed)
        lay_mode.addRow("Mode :", self._combo_mode)

        self._combo_ruled = QtWidgets.QComboBox()
        self._combo_ruled.addItems(["2 Courbes", "Courbe + Référence", "Courbe + Offset"])
        self._combo_ruled.setEnabled(False)
        lay_mode.addRow("Sous-mode réglée :", self._combo_ruled)

        layout.addWidget(grp_mode)

        # ── Entrées ───────────────────────────────────────────────────────────
        grp_in = QtWidgets.QGroupBox("Entrées géométriques")
        lay_in = QtWidgets.QFormLayout(grp_in)

        self._btn_spine = self._make_select_btn("Spine (courbe directrice)", "Spine")
        self._lbl_spine = QtWidgets.QLabel("—")
        lay_in.addRow(self._btn_spine, self._lbl_spine)

        self._btn_ref   = self._make_select_btn("Surface de référence", "RefSurface")
        self._lbl_ref   = QtWidgets.QLabel("—")
        lay_in.addRow(self._btn_ref, self._lbl_ref)

        self._btn_prof  = self._make_select_btn("Profil (optionnel)", "Profile")
        self._lbl_prof  = QtWidgets.QLabel("—")
        lay_in.addRow(self._btn_prof, self._lbl_prof)

        self._btn_c2    = self._make_select_btn("Courbe 2", "Curve2")
        self._lbl_c2    = QtWidgets.QLabel("—")
        self._row_c2    = (self._btn_c2, self._lbl_c2)
        lay_in.addRow(self._btn_c2, self._lbl_c2)

        layout.addWidget(grp_in)

        # ── Paramètres ────────────────────────────────────────────────────────
        grp_par = QtWidgets.QGroupBox("Paramètres")
        lay_par = QtWidgets.QFormLayout(grp_par)

        self._spin_length = QtWidgets.QDoubleSpinBox()
        self._spin_length.setRange(0.1, 1e6)
        self._spin_length.setValue(30.0)
        self._spin_length.setSuffix(" mm")
        lay_par.addRow("Longueur profil :", self._spin_length)

        self._spin_nsec = QtWidgets.QSpinBox()
        self._spin_nsec.setRange(2, 500)
        self._spin_nsec.setValue(20)
        lay_par.addRow("Sections :", self._spin_nsec)

        self._spin_offset = QtWidgets.QDoubleSpinBox()
        self._spin_offset.setRange(0.1, 1e6)
        self._spin_offset.setValue(30.0)
        self._spin_offset.setSuffix(" mm")
        lay_par.addRow("Offset :", self._spin_offset)

        self._edit_dir = QtWidgets.QLineEdit("0, 0, 1")
        self._edit_dir.setToolTip("Direction de l'offset : x, y, z")
        lay_par.addRow("Direction :", self._edit_dir)

        layout.addWidget(grp_par)

        # ── Options ───────────────────────────────────────────────────────────
        grp_opt = QtWidgets.QGroupBox("Options")
        lay_opt = QtWidgets.QVBoxLayout(grp_opt)

        self._chk_solid   = QtWidgets.QCheckBox("Fermer les extrémités")
        self._chk_contact = QtWidgets.QCheckBox("Mode contact surface (spine sur la surface)")

        lay_opt.addWidget(self._chk_solid)
        lay_opt.addWidget(self._chk_contact)
        layout.addWidget(grp_opt)

        layout.addStretch()
        self._on_mode_changed("Explicite")  # mise à jour initiale
        return widget

    def _make_select_btn(self, label: str, param_key: str):
        try:
            from PySide2 import QtWidgets
        except ImportError:
            from PySide6 import QtWidgets

        btn = QtWidgets.QPushButton(f"Sélectionner {label}")
        btn.setProperty("param_key", param_key)
        btn.clicked.connect(lambda checked=False, k=param_key: self._on_select(k))
        return btn

    def _build_minimal_form(self):
        """Formulaire minimal si PySide n'est pas disponible."""
        class MinimalWidget:
            def setWindowTitle(self, t):
                pass
        return MinimalWidget()

    # ------------------------------------------------------------------
    # Callbacks Qt
    # ------------------------------------------------------------------

    def _on_mode_changed(self, mode: str):
        is_ruled = (mode == "Réglée")
        if hasattr(self, "_combo_ruled"):
            self._combo_ruled.setEnabled(is_ruled)
        self._params["SurfaceMode"] = mode

    def _on_select(self, param_key: str):
        """Capture la sélection FreeCAD courante pour `param_key`."""
        sel = FreeCADGui.Selection.getSelectionEx()
        if not sel:
            FreeCAD.Console.PrintMessage(f"[AdvSurface] Aucune sélection pour {param_key}\n")
            return

        item = sel[0]
        obj  = item.Object
        sub  = item.SubElementNames[0] if item.SubElementNames else ""
        self._params[param_key] = (obj, sub)

        label_map = {
            "Spine":      getattr(self, "_lbl_spine", None),
            "RefSurface": getattr(self, "_lbl_ref",   None),
            "Profile":    getattr(self, "_lbl_prof",  None),
            "Curve2":     getattr(self, "_lbl_c2",    None),
        }
        lbl = label_map.get(param_key)
        if lbl is not None:
            lbl.setText(f"{obj.Label} : {sub}" if sub else obj.Label)

    # ------------------------------------------------------------------
    # Interface TaskPanel FreeCAD
    # ------------------------------------------------------------------

    def accept(self):
        """OK — collecte les paramètres et crée l'objet."""
        self._collect_params()
        try:
            from features.obj_adv_surface import make_adv_surface
            make_adv_surface("AdvSurface", self._params)
        except Exception:
            FreeCAD.Console.PrintError(
                "[AdvSurface] Création échouée :\n" + traceback.format_exc() + "\n")
        FreeCADGui.Control.closeDialog()
        return True

    def reject(self):
        """Annulation."""
        FreeCADGui.Control.closeDialog()
        return True

    def getStandardButtons(self):
        try:
            from PySide2.QtWidgets import QDialogButtonBox
        except ImportError:
            try:
                from PySide6.QtWidgets import QDialogButtonBox
            except ImportError:
                return 0x00400000 | 0x00200000  # Ok | Cancel
        return (QDialogButtonBox.StandardButton.Ok |
                QDialogButtonBox.StandardButton.Cancel)

    # ------------------------------------------------------------------
    # Collecte finale des paramètres depuis le formulaire Qt
    # ------------------------------------------------------------------

    def _collect_params(self):
        self._params["SurfaceMode"]  = getattr(
            self, "_combo_mode",  None) and self._combo_mode.currentText() or \
            self._params["SurfaceMode"]

        self._params["RuledSubMode"] = getattr(
            self, "_combo_ruled", None) and self._combo_ruled.currentText() or \
            self._params["RuledSubMode"]

        self._params["ProfileLength"]  = getattr(
            self, "_spin_length",  None) and self._spin_length.value()  or \
            self._params["ProfileLength"]

        self._params["NSections"] = getattr(
            self, "_spin_nsec",    None) and self._spin_nsec.value()    or \
            self._params["NSections"]

        self._params["Offset"] = getattr(
            self, "_spin_offset",  None) and self._spin_offset.value()  or \
            self._params["Offset"]

        self._params["MakeSolid"] = getattr(
            self, "_chk_solid",    None) and self._chk_solid.isChecked() or \
            self._params["MakeSolid"]

        self._params["UseContactMode"] = getattr(
            self, "_chk_contact",  None) and self._chk_contact.isChecked() or \
            self._params["UseContactMode"]

        # Direction
        try:
            raw = self._edit_dir.text()
            parts = [float(x.strip()) for x in raw.split(",")]
            if len(parts) == 3:
                self._params["Direction"] = parts
        except Exception:
            pass
