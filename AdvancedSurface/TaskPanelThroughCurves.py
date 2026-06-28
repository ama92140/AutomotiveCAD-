# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Task Panel Through Curves

Gère la sélection de sections (edges) pour Surface::Sections (GeomFill_NSections).

Rappel OCCT : chaque section = une edge individuelle.
  Si l'utilisateur sélectionne un wire → auto-explosion en edges ordonnées.
  Toutes les sections doivent avoir la même direction paramétrique.
  Une section inversée par rapport à la précédente produit une surface tordue.

UI :
  - Colonne U (sections) : liste ordonnée avec indicateur d'orientation
  - Boutons : Ajouter sélection, Exploser wire, ↑↓ Monter/Descendre, Supprimer, Vider
  - Bouton "Vérifier orientations" + "Auto-corriger"
  - Indicateur : nombre de sections / statut / problèmes d'orientation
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
from advanced_surface_services.common import update_validation_only

try:
    from PySide2 import QtWidgets, QtCore, QtGui
except ImportError:
    from PySide import QtGui as QtWidgets, QtCore, QtGui

# Indicateurs visuels d'orientation dans la liste
_ICON_OK  = "✓"   # orientation correcte
_ICON_REV = "⚠ inversé"  # orientation inversée par rapport à la précédente


class TaskPanelThroughCurves:
    def __init__(self, obj, transaction=None):
        self.obj = obj
        self._transaction = transaction or get_panel_transaction(App.ActiveDocument, obj) or begin_panel_transaction(App.ActiveDocument, "AdvancedSurface Through Curves")
        if transaction is None and not getattr(obj, "NSections", None):
            track_temporary_object(self._transaction, obj)
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Through Curves")

        layout = QtWidgets.QVBoxLayout(self.form)

        # ---- En-tête ----
        header = QtWidgets.QLabel(
            "Définis les courbes-sections dans l'ordre U.\n"
            "Chaque section = une edge (courbe individuelle).\n"
            "Sélectionner un wire → 'Exploser' pour extraire ses edges."
        )
        header.setWordWrap(True)
        header.setStyleSheet("background:#eef5ff; padding:6px; border-radius:4px;")
        layout.addWidget(header)

        # ---- Sections (direction U) ----
        grp_u = QtWidgets.QGroupBox("Sections — direction U (≥ 2 requises)")
        u_layout = QtWidgets.QVBoxLayout(grp_u)

        self.listSections = QtWidgets.QListWidget()
        self.listSections.setAlternatingRowColors(True)
        u_layout.addWidget(self.listSections)

        # Boutons ajout
        row_add = QtWidgets.QHBoxLayout()
        self.btnAdd = QtWidgets.QPushButton("Ajouter sélection")
        self.btnAdd.setToolTip("Ajoute l'edge sélectionnée comme section suivante")
        self.btnExplode = QtWidgets.QPushButton("Exploser wire")
        self.btnExplode.setToolTip(
            "Si un wire est sélectionné, ajoute ses edges ordonnées comme sections successives"
        )
        row_add.addWidget(self.btnAdd)
        row_add.addWidget(self.btnExplode)
        u_layout.addLayout(row_add)

        # Boutons ordre / suppression
        row_ctrl = QtWidgets.QHBoxLayout()
        self.btnUp = QtWidgets.QPushButton("↑ Monter")
        self.btnDown = QtWidgets.QPushButton("↓ Descendre")
        self.btnRemove = QtWidgets.QPushButton("Supprimer")
        self.btnClear = QtWidgets.QPushButton("Vider tout")
        row_ctrl.addWidget(self.btnUp)
        row_ctrl.addWidget(self.btnDown)
        row_ctrl.addWidget(self.btnRemove)
        row_ctrl.addWidget(self.btnClear)
        u_layout.addLayout(row_ctrl)

        layout.addWidget(grp_u)

        # ---- Bloc orientation ----
        grp_orient = QtWidgets.QGroupBox("Orientation des sections")
        orient_layout = QtWidgets.QVBoxLayout(grp_orient)

        orient_info = QtWidgets.QLabel(
            "OCCT requiert que toutes les sections aient la même direction\n"
            "paramétrique (start→end). Une section inversée produit\n"
            "une surface tordue ou invalide."
        )
        orient_info.setWordWrap(True)
        orient_info.setStyleSheet("color:#555; font-size:11px;")
        orient_layout.addWidget(orient_info)

        row_orient = QtWidgets.QHBoxLayout()
        self.btnCheckOrient = QtWidgets.QPushButton("Vérifier orientations")
        self.btnCheckOrient.setToolTip(
            "Analyse la cohérence des directions start→end entre sections consécutives\n"
            "et marque les sections inversées dans la liste."
        )
        self.btnFixOrient = QtWidgets.QPushButton("Auto-corriger")
        self.btnFixOrient.setToolTip(
            "Crée des edges retournées dans le document pour les sections inversées\n"
            "et met à jour les références."
        )
        self.btnFixOrient.setEnabled(False)
        row_orient.addWidget(self.btnCheckOrient)
        row_orient.addWidget(self.btnFixOrient)
        orient_layout.addLayout(row_orient)

        layout.addWidget(grp_orient)

        # ---- Statut ----
        self.lblStatus = QtWidgets.QLabel("Statut : —")
        self.lblStatus.setWordWrap(True)
        layout.addWidget(self.lblStatus)

        # ---- État interne ----
        # [(DocumentObject, "EdgeN"), ...]
        self._sections = []
        # [bool, ...] — True = section inversée par rapport à la précédente
        self._flip_flags = []

        self._load_from_object()

        # ---- Signaux ----
        self.btnAdd.clicked.connect(self._add_from_selection)
        self.btnExplode.clicked.connect(self._explode_from_selection)
        self.btnUp.clicked.connect(self._move_up)
        self.btnDown.clicked.connect(self._move_down)
        self.btnRemove.clicked.connect(self._remove_current)
        self.btnClear.clicked.connect(self._clear)
        self.btnCheckOrient.clicked.connect(self._check_orientations)
        self.btnFixOrient.clicked.connect(self._auto_fix_orientations)

    # ------------------------------------------------------------------
    # Helpers internes
    # ------------------------------------------------------------------

    def _label(self, obj_ref, edge_name, flip=None):
        """Construit le label d'une entrée de liste avec indicateur d'orientation."""
        base = f"{obj_ref.Name}  ›  {edge_name}"
        if flip is True:
            return f"{_ICON_REV}  {base}"
        if flip is False and len(self._flip_flags) > 0:
            return f"{_ICON_OK}  {base}"
        return base

    def _key(self, obj_ref, edge_name):
        return (obj_ref.Name, edge_name)

    def _rebuild_list(self):
        """Reconstruit la QListWidget depuis _sections et _flip_flags."""
        self.listSections.clear()
        for i, (obj_ref, ename) in enumerate(self._sections):
            flip = self._flip_flags[i] if i < len(self._flip_flags) else None
            item = QtWidgets.QListWidgetItem(self._label(obj_ref, ename, flip))
            if flip is True:
                item.setForeground(QtGui.QColor("#c60000"))
            elif flip is False:
                item.setForeground(QtGui.QColor("#1a7a1a"))
            self.listSections.addItem(item)

    def _load_from_object(self):
        """Charge NSections depuis l'objet FreeCAD (format PropertyLinkSubList)."""
        self._sections = []
        self._flip_flags = []
        self.listSections.clear()

        raw = list(getattr(self.obj, "NSections", []) or [])
        for entry in raw:
            if not isinstance(entry, (tuple, list)) or not entry[0]:
                continue
            obj_ref = entry[0]
            subs = entry[1]
            if isinstance(subs, str):
                names = [subs] if subs else []
            else:
                names = list(subs or [])
            for ename in names:
                if ename:
                    self._sections.append((obj_ref, ename))
                    self.listSections.addItem(self._label(obj_ref, ename))

        self._refresh_status()

    def _refresh_status(self):
        n = len(self._sections)
        n_bad = sum(1 for f in self._flip_flags if f)

        if n == 0:
            self.lblStatus.setText("Statut : aucune section. Ajouter au moins 2.")
            self.lblStatus.setStyleSheet("color:#c00;")
        elif n == 1:
            self.lblStatus.setText("Statut : 1 section — il en faut au moins 2.")
            self.lblStatus.setStyleSheet("color:#c80;")
        elif n_bad > 0:
            self.lblStatus.setText(
                f"Statut : {n} sections — {n_bad} inversée(s) détectée(s). "
                "Cliquer 'Auto-corriger'."
            )
            self.lblStatus.setStyleSheet("color:#c60000;")
            self.btnFixOrient.setEnabled(True)
        else:
            had_check = len(self._flip_flags) == n
            if had_check:
                self.lblStatus.setText(f"Statut : {n} sections — orientations OK.")
            else:
                self.lblStatus.setText(f"Statut : {n} sections — prêt.")
            self.lblStatus.setStyleSheet("color:#2a7;")
            self.btnFixOrient.setEnabled(False)

    def _existing_keys(self):
        return {self._key(o, e) for o, e in self._sections}

    # ------------------------------------------------------------------
    # Actions liste
    # ------------------------------------------------------------------

    def _add_from_selection(self):
        """Ajoute chaque edge sélectionnée comme une section."""
        from ThroughCurvesFeature import edges_from_selection_entry

        existing = self._existing_keys()
        added = 0

        for s in Gui.Selection.getSelectionEx():
            obj_ref = getattr(s, "Object", None)
            if obj_ref is None:
                continue
            sub_names = list(getattr(s, "SubElementNames", []) or [])
            pairs = edges_from_selection_entry(obj_ref, sub_names)
            for obj_r, ename in pairs:
                k = self._key(obj_r, ename)
                if k in existing:
                    continue
                self._sections.append((obj_r, ename))
                existing.add(k)
                added += 1

        if added == 0:
            App.Console.PrintWarning(
                "[AdvancedSurface] Through Curves : aucune edge trouvée dans la sélection.\n"
            )
        else:
            # Reset les flags : l'utilisateur devra relancer la vérification
            self._flip_flags = []
            self._rebuild_list()

        self._refresh_status()

    def _explode_from_selection(self):
        """Explode un wire sélectionné : ajoute ses edges dans OrderedEdges order."""
        from ThroughCurvesFeature import edges_from_selection_entry

        existing = self._existing_keys()
        added = 0

        for s in Gui.Selection.getSelectionEx():
            obj_ref = getattr(s, "Object", None)
            if obj_ref is None or not hasattr(obj_ref, "Shape"):
                continue
            sub_names = list(getattr(s, "SubElementNames", []) or [])

            if not sub_names:
                shape = obj_ref.Shape
                for i, _ in enumerate(shape.Wires, start=1):
                    sub_names.append(f"Wire{i}")

            pairs = edges_from_selection_entry(obj_ref, sub_names)
            for obj_r, ename in pairs:
                k = self._key(obj_r, ename)
                if k in existing:
                    continue
                self._sections.append((obj_r, ename))
                existing.add(k)
                added += 1

        if added == 0:
            App.Console.PrintWarning(
                "[AdvancedSurface] Through Curves : aucun wire trouvé à exploser.\n"
            )
        else:
            App.Console.PrintMessage(
                f"[AdvancedSurface] Through Curves : {added} edge(s) extraite(s) du wire.\n"
            )
            self._flip_flags = []
            self._rebuild_list()

        self._refresh_status()

    def _move_up(self):
        row = self.listSections.currentRow()
        if row <= 0:
            return
        self._sections[row - 1], self._sections[row] = (
            self._sections[row], self._sections[row - 1]
        )
        if self._flip_flags:
            self._flip_flags = []   # L'ordre a changé → reset flags
        item = self.listSections.takeItem(row)
        self.listSections.insertItem(row - 1, item)
        self.listSections.setCurrentRow(row - 1)
        self._refresh_status()

    def _move_down(self):
        row = self.listSections.currentRow()
        if row < 0 or row >= self.listSections.count() - 1:
            return
        self._sections[row + 1], self._sections[row] = (
            self._sections[row], self._sections[row + 1]
        )
        if self._flip_flags:
            self._flip_flags = []   # L'ordre a changé → reset flags
        item = self.listSections.takeItem(row)
        self.listSections.insertItem(row + 1, item)
        self.listSections.setCurrentRow(row + 1)
        self._refresh_status()

    def _remove_current(self):
        row = self.listSections.currentRow()
        if row < 0:
            return
        self.listSections.takeItem(row)
        del self._sections[row]
        if self._flip_flags:
            self._flip_flags = []   # Reset flags
        self._refresh_status()

    def _clear(self):
        self._sections = []
        self._flip_flags = []
        self.listSections.clear()
        self.btnFixOrient.setEnabled(False)
        self._refresh_status()

    # ------------------------------------------------------------------
    # Vérification et correction d'orientation
    # ------------------------------------------------------------------

    def _check_orientations(self):
        """Analyse les orientations des sections et met à jour la liste."""
        from ThroughCurvesFeature import compute_section_orientations

        if len(self._sections) < 2:
            App.Console.PrintMessage(
                "[AdvancedSurface] Through Curves : moins de 2 sections, rien à vérifier.\n"
            )
            return

        self._flip_flags = compute_section_orientations(self._sections)
        self._rebuild_list()
        self._refresh_status()

        n_bad = sum(1 for f in self._flip_flags if f)
        if n_bad == 0:
            App.Console.PrintMessage(
                "[AdvancedSurface] Through Curves : toutes les orientations sont cohérentes.\n"
            )
        else:
            App.Console.PrintWarning(
                f"[AdvancedSurface] Through Curves : {n_bad} section(s) inversée(s) détectée(s). "
                "Cliquer 'Auto-corriger' pour créer les edges retournées.\n"
            )

    def _auto_fix_orientations(self):
        """Corrige les sections inversées en créant des edges retournées dans le document."""
        from ThroughCurvesFeature import apply_orientation_fixes

        doc = App.ActiveDocument
        if doc is None:
            return
        if not self._flip_flags or len(self._flip_flags) != len(self._sections):
            App.Console.PrintWarning(
                "[AdvancedSurface] Through Curves : lancer d'abord 'Vérifier orientations'.\n"
            )
            return

        n_bad = sum(1 for f in self._flip_flags if f)
        if n_bad == 0:
            App.Console.PrintMessage(
                "[AdvancedSurface] Through Curves : aucune correction nécessaire.\n"
            )
            return

        self._sections, fixed = apply_orientation_fixes(doc, self._sections, self._flip_flags)

        # Après correction toutes les sections sont dans le bon sens
        self._flip_flags = [False] * len(self._sections)
        self._rebuild_list()
        self._refresh_status()

        App.Console.PrintMessage(
            f"[AdvancedSurface] Through Curves : {fixed} section(s) corrigée(s). "
            "Les objets helper [Rev] sont visibles dans l'arbre du modèle.\n"
        )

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

        if len(self._sections) < 2:
            App.Console.PrintError(
                "[AdvancedSurface] Through Curves : au moins 2 sections requises "
                f"(actuellement {len(self._sections)}).\n"
            )
            return False

        # Si des flags sont présents et qu'il y a des sections inversées → correction auto
        from ThroughCurvesFeature import compute_section_orientations, apply_orientation_fixes

        doc = App.ActiveDocument
        flags = self._flip_flags if len(self._flip_flags) == len(self._sections) \
            else compute_section_orientations(self._sections)

        n_bad = sum(1 for f in flags if f)
        if n_bad > 0:
            App.Console.PrintMessage(
                f"[AdvancedSurface] Through Curves : correction automatique de "
                f"{n_bad} section(s) inversée(s) avant commit.\n"
            )
            self._sections, _, helper_names = apply_orientation_fixes(doc, self._sections, flags)
            for helper_name in helper_names:
                track_temporary_object(self._transaction, helper_name)

        try:
            # NSections format : [(obj, "EdgeN"), ...] — une edge par entrée
            self.obj.NSections = self._sections
            self.obj.ViewObject.Visibility = True

            App.ActiveDocument.recompute()
            result = update_validation_only(self.obj, ("Face", "Shell", "Solid", "Compound"))
            if not result.success:
                abort_panel_transaction(self._transaction)
                App.Console.PrintError("[AdvancedSurface] Through Curves invalide après recompute.\n")
                return False

            Gui.Control.closeDialog()
            commit_panel_transaction(self._transaction)
            Gui.SendMsgToActiveView("ViewFit")
            return True

        except Exception as e:
            abort_panel_transaction(self._transaction)
            App.Console.PrintError(
                f"[AdvancedSurface] Erreur Through Curves accept : {e}\n"
            )
            return False

    def reject(self):
        abort_panel_transaction(self._transaction)
        try:
            if (
                App.ActiveDocument
                and hasattr(self.obj, "NSections")
                and not self.obj.NSections
            ):
                App.ActiveDocument.removeObject(self.obj.Name)
                App.ActiveDocument.recompute()
        except Exception:
            pass
        Gui.Control.closeDialog()
        return True
