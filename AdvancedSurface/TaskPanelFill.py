# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Task Panel Fill Surface

Backend : Surface::Filling (C++, BRepFill_Filling OCCT).

Contraintes critiques à respecter pour BRepFill_Filling :
  - Les edges de contour DOIVENT être consécutives (forment un wire test en C++).
  - BoundaryFaces[i] = nom de sous-face DANS LE MÊME OBJET que BoundaryEdges[i].
  - G1/G2 exige une face de tangence non vide.

UI :
  - Liste des edges de contour avec continuité (G0 / G1 / G2) par edge
  - Boutons : Ajouter, Exploser wire, ↑↓, Supprimer, Vider
  - Panneau de détail de l'edge sélectionnée : continuité + face tangente
  - Vérification de l'ordre consécutif avant validation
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

_ORDER_LABELS = ["G0 (point)", "G1 (tangent)", "G2 (courbure)"]
_ORDER_COLORS = ["#1a7a1a", "#1a4aaa", "#8a1aaa"]


class TaskPanelFill:
    """TaskPanel pour Advanced Fill (Surface::Filling backend).

    Structure interne _entries : list of dict
        {
          "obj"   : DocumentObject,   — objet parent de l'edge
          "edge"  : str,              — ex: "Edge3"
          "face"  : str,              — face de tangence dans le même objet, "" = G0
          "order" : int,              — 0=G0, 1=G1, 2=G2
        }
    """

    def __init__(self, obj, transaction=None):
        self.obj = obj
        self._transaction = transaction or get_panel_transaction(App.ActiveDocument, obj) or begin_panel_transaction(App.ActiveDocument, "AdvancedSurface Fill")
        if transaction is None and not getattr(obj, "BoundaryEdges", None):
            track_temporary_object(self._transaction, obj)
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Advanced Fill")

        layout = QtWidgets.QVBoxLayout(self.form)

        # ---- En-tête ----
        hint = QtWidgets.QLabel(
            "Sélectionne les edges formant le contour fermé (ordre consécutif).\n"
            "Pour chaque edge : choisis la continuité et, si G1/G2,\n"
            "sélectionne la face tangente dans le viewport."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("background:#f0f5ff; padding:6px; border-radius:4px;")
        layout.addWidget(hint)

        # ---- Liste des edges ----
        grp_list = QtWidgets.QGroupBox("Edges du contour")
        list_layout = QtWidgets.QVBoxLayout(grp_list)

        self.listEdges = QtWidgets.QListWidget()
        self.listEdges.setAlternatingRowColors(True)
        self.listEdges.currentRowChanged.connect(self._on_selection_changed)
        list_layout.addWidget(self.listEdges)

        row_add = QtWidgets.QHBoxLayout()
        self.btnAdd = QtWidgets.QPushButton("Ajouter sélection")
        self.btnAdd.setToolTip("Ajoute les edges sélectionnées dans le viewer")
        self.btnExplode = QtWidgets.QPushButton("Exploser wire")
        self.btnExplode.setToolTip("Ajoute les edges individuelles d'un wire sélectionné")
        row_add.addWidget(self.btnAdd)
        row_add.addWidget(self.btnExplode)
        list_layout.addLayout(row_add)

        row_ctrl = QtWidgets.QHBoxLayout()
        self.btnMoveUp = QtWidgets.QPushButton("↑")
        self.btnMoveDown = QtWidgets.QPushButton("↓")
        self.btnRemove = QtWidgets.QPushButton("Supprimer")
        self.btnClear = QtWidgets.QPushButton("Vider")
        row_ctrl.addWidget(self.btnMoveUp)
        row_ctrl.addWidget(self.btnMoveDown)
        row_ctrl.addWidget(self.btnRemove)
        row_ctrl.addWidget(self.btnClear)
        list_layout.addLayout(row_ctrl)

        layout.addWidget(grp_list)

        # ---- Panneau de détail edge sélectionnée ----
        self.grpDetail = QtWidgets.QGroupBox("Edge sélectionnée — continuité")
        self.grpDetail.setEnabled(False)
        detail_layout = QtWidgets.QFormLayout(self.grpDetail)

        self.lblEdgeRef = QtWidgets.QLabel("—")
        detail_layout.addRow("Edge :", self.lblEdgeRef)

        self.cmbOrder = QtWidgets.QComboBox()
        self.cmbOrder.addItems(_ORDER_LABELS)
        self.cmbOrder.setToolTip(
            "G0 : raccordement en position seulement.\n"
            "G1 : raccordement en tangence (nécessite une face de référence).\n"
            "G2 : raccordement en courbure (nécessite une face de référence)."
        )
        detail_layout.addRow("Continuité :", self.cmbOrder)

        face_row = QtWidgets.QHBoxLayout()
        self.lblFaceRef = QtWidgets.QLabel("(aucune)")
        self.lblFaceRef.setStyleSheet("color:#888; font-style:italic;")
        self.btnPickFace = QtWidgets.QPushButton("Choisir face…")
        self.btnPickFace.setToolTip(
            "Sélectionne une face adjacente à l'edge dans le viewport.\n"
            "La face DOIT appartenir au même objet que l'edge."
        )
        self.btnClearFace = QtWidgets.QPushButton("✕")
        self.btnClearFace.setFixedWidth(28)
        self.btnClearFace.setToolTip("Effacer la face de tangence (retour en G0)")
        face_row.addWidget(self.lblFaceRef, 1)
        face_row.addWidget(self.btnPickFace)
        face_row.addWidget(self.btnClearFace)
        detail_layout.addRow("Face tangente :", face_row)

        layout.addWidget(self.grpDetail)

        # ---- Statut ----
        self.lblStatus = QtWidgets.QLabel("Statut : —")
        self.lblStatus.setWordWrap(True)
        layout.addWidget(self.lblStatus)

        # ---- État interne ----
        self._entries = []
        self._updating_detail = False   # guard pour éviter les boucles de signaux

        self._load_from_object()

        # ---- Signaux ----
        self.btnAdd.clicked.connect(self._add_from_selection)
        self.btnExplode.clicked.connect(self._explode_from_selection)
        self.btnMoveUp.clicked.connect(self._move_up)
        self.btnMoveDown.clicked.connect(self._move_down)
        self.btnRemove.clicked.connect(self._remove_current)
        self.btnClear.clicked.connect(self._clear)
        self.btnPickFace.clicked.connect(self._pick_face)
        self.btnClearFace.clicked.connect(self._clear_face)
        self.cmbOrder.currentIndexChanged.connect(self._on_order_changed)

    # ------------------------------------------------------------------
    # Helpers — label
    # ------------------------------------------------------------------

    def _entry_label(self, e):
        order = e.get("order", 0)
        face  = e.get("face", "")
        obj_name  = e["obj"].Name if e.get("obj") else "?"
        edge_name = e.get("edge", "?")
        order_str = ["G0", "G1", "G2"][order] if 0 <= order <= 2 else "G0"
        face_str  = f"  ← {face}" if face else ""
        return f"{obj_name}  ›  {edge_name}   [{order_str}{face_str}]"

    def _entry_color(self, e):
        order = e.get("order", 0)
        if 0 <= order < len(_ORDER_COLORS):
            return _ORDER_COLORS[order]
        return _ORDER_COLORS[0]

    def _rebuild_list(self):
        cur = self.listEdges.currentRow()
        self.listEdges.clear()
        for e in self._entries:
            item = QtWidgets.QListWidgetItem(self._entry_label(e))
            item.setForeground(QtGui.QColor(self._entry_color(e)))
            self.listEdges.addItem(item)
        if 0 <= cur < self.listEdges.count():
            self.listEdges.setCurrentRow(cur)

    # ------------------------------------------------------------------
    # Chargement depuis l'objet FreeCAD
    # ------------------------------------------------------------------

    def _load_from_object(self):
        self._entries = []
        self.listEdges.clear()

        raw_edges  = list(getattr(self.obj, "BoundaryEdges",  []) or [])
        raw_faces  = list(getattr(self.obj, "BoundaryFaces",  []) or [])
        raw_orders = list(getattr(self.obj, "BoundaryOrder",  []) or [])

        for i, ref in enumerate(raw_edges):
            if not isinstance(ref, (tuple, list)) or not ref[0]:
                continue
            obj_ref = ref[0]
            subs = ref[1]
            if isinstance(subs, str):
                names = [subs] if subs else []
            else:
                names = list(subs or [])
            for ename in names:
                if not ename:
                    continue
                face  = raw_faces[i]  if i < len(raw_faces)  else ""
                order = raw_orders[i] if i < len(raw_orders) else 0
                self._entries.append({"obj": obj_ref, "edge": ename,
                                      "face": face or "", "order": int(order)})

        self._rebuild_list()
        self._refresh_status()

    # ------------------------------------------------------------------
    # Statut
    # ------------------------------------------------------------------

    def _refresh_status(self):
        n = len(self._entries)
        if n == 0:
            self.lblStatus.setText("Statut : aucune edge. Ajouter au moins 3.")
            self.lblStatus.setStyleSheet("color:#c00;")
            return
        if n < 3:
            self.lblStatus.setText(f"Statut : {n} edge(s) — recommandé ≥ 3 pour Fill.")
            self.lblStatus.setStyleSheet("color:#c80;")
            return

        n_g1 = sum(1 for e in self._entries if e["order"] == 1)
        n_g2 = sum(1 for e in self._entries if e["order"] == 2)
        n_g0 = n - n_g1 - n_g2
        parts = [f"{n_g0}×G0"]
        if n_g1: parts.append(f"{n_g1}×G1")
        if n_g2: parts.append(f"{n_g2}×G2")
        self.lblStatus.setText(f"Statut : {n} edges — {', '.join(parts)} — prêt.")
        self.lblStatus.setStyleSheet("color:#2a7;")

    # ------------------------------------------------------------------
    # Panneau de détail (edge sélectionnée)
    # ------------------------------------------------------------------

    def _on_selection_changed(self, row):
        self._updating_detail = True
        try:
            if row < 0 or row >= len(self._entries):
                self.grpDetail.setEnabled(False)
                self.lblEdgeRef.setText("—")
                self.cmbOrder.setCurrentIndex(0)
                self.lblFaceRef.setText("(aucune)")
                return

            e = self._entries[row]
            self.grpDetail.setEnabled(True)
            self.lblEdgeRef.setText(f"{e['obj'].Name}  ›  {e['edge']}")
            self.cmbOrder.setCurrentIndex(e.get("order", 0))
            face = e.get("face", "")
            if face:
                self.lblFaceRef.setText(face)
                self.lblFaceRef.setStyleSheet("color:#1a4aaa; font-weight:bold;")
            else:
                self.lblFaceRef.setText("(aucune)")
                self.lblFaceRef.setStyleSheet("color:#888; font-style:italic;")
        finally:
            self._updating_detail = False

    def _on_order_changed(self, index):
        if self._updating_detail:
            return
        row = self.listEdges.currentRow()
        if row < 0 or row >= len(self._entries):
            return
        self._entries[row]["order"] = index
        # Si on repasse en G0 → vider la face (pas requise mais plus clair)
        if index == 0:
            self._entries[row]["face"] = ""
            self.lblFaceRef.setText("(aucune)")
            self.lblFaceRef.setStyleSheet("color:#888; font-style:italic;")
        item = self.listEdges.item(row)
        if item:
            item.setText(self._entry_label(self._entries[row]))
            item.setForeground(QtGui.QColor(self._entry_color(self._entries[row])))
        self._refresh_status()

    # ------------------------------------------------------------------
    # Sélection de face tangente
    # ------------------------------------------------------------------

    def _pick_face(self):
        """Lit la sélection courante pour trouver une face dans le même objet que l'edge."""
        row = self.listEdges.currentRow()
        if row < 0 or row >= len(self._entries):
            return

        e = self._entries[row]
        edge_obj_name = e["obj"].Name

        for s in Gui.Selection.getSelectionEx():
            sel_obj = getattr(s, "Object", None)
            if sel_obj is None or sel_obj.Name != edge_obj_name:
                App.Console.PrintWarning(
                    f"[AdvancedSurface] Fill : la face tangente doit appartenir "
                    f"au même objet que l'edge ({edge_obj_name}). "
                    f"'{getattr(sel_obj, 'Name', '?')}' ignoré.\n"
                )
                continue
            sub_names = list(getattr(s, "SubElementNames", []) or [])
            for sn in sub_names:
                if "Face" in sn:
                    e["face"] = sn
                    self.lblFaceRef.setText(sn)
                    self.lblFaceRef.setStyleSheet("color:#1a4aaa; font-weight:bold;")
                    # Auto-passer en G1 si on était en G0
                    if e["order"] == 0:
                        e["order"] = 1
                        self._updating_detail = True
                        self.cmbOrder.setCurrentIndex(1)
                        self._updating_detail = False
                    item = self.listEdges.item(row)
                    if item:
                        item.setText(self._entry_label(e))
                        item.setForeground(QtGui.QColor(self._entry_color(e)))
                    self._refresh_status()
                    return

        App.Console.PrintWarning(
            "[AdvancedSurface] Fill : aucune Face trouvée dans la sélection.\n"
        )

    def _clear_face(self):
        row = self.listEdges.currentRow()
        if row < 0 or row >= len(self._entries):
            return
        e = self._entries[row]
        e["face"] = ""
        e["order"] = 0
        self._updating_detail = True
        self.cmbOrder.setCurrentIndex(0)
        self._updating_detail = False
        self.lblFaceRef.setText("(aucune)")
        self.lblFaceRef.setStyleSheet("color:#888; font-style:italic;")
        item = self.listEdges.item(row)
        if item:
            item.setText(self._entry_label(e))
            item.setForeground(QtGui.QColor(self._entry_color(e)))
        self._refresh_status()

    # ------------------------------------------------------------------
    # Actions liste
    # ------------------------------------------------------------------

    def _add_from_selection(self):
        existing = {(e["obj"].Name, e["edge"]) for e in self._entries}
        added = 0
        for s in Gui.Selection.getSelectionEx():
            obj_ref = getattr(s, "Object", None)
            if obj_ref is None or not hasattr(obj_ref, "Shape"):
                continue
            sub_names = list(getattr(s, "SubElementNames", []) or [])
            if not sub_names:
                for i in range(len(obj_ref.Shape.Edges)):
                    ename = f"Edge{i + 1}"
                    if (obj_ref.Name, ename) not in existing:
                        self._entries.append({"obj": obj_ref, "edge": ename,
                                              "face": "", "order": 0})
                        existing.add((obj_ref.Name, ename))
                        added += 1
            else:
                for sn in sub_names:
                    sub = obj_ref.Shape.getElement(sn)
                    if sub.ShapeType == "Edge":
                        if (obj_ref.Name, sn) not in existing:
                            self._entries.append({"obj": obj_ref, "edge": sn,
                                                  "face": "", "order": 0})
                            existing.add((obj_ref.Name, sn))
                            added += 1
                    elif sub.ShapeType == "Wire":
                        for edge in sub.Edges:
                            for j, e in enumerate(obj_ref.Shape.Edges):
                                if edge.isSame(e):
                                    ename = f"Edge{j + 1}"
                                    if (obj_ref.Name, ename) not in existing:
                                        self._entries.append({"obj": obj_ref, "edge": ename,
                                                              "face": "", "order": 0})
                                        existing.add((obj_ref.Name, ename))
                                        added += 1
                                    break

        if added == 0:
            App.Console.PrintWarning(
                "[AdvancedSurface] Fill : aucune edge trouvée dans la sélection.\n"
            )
        else:
            self._rebuild_list()
        self._refresh_status()

    def _explode_from_selection(self):
        existing = {(e["obj"].Name, e["edge"]) for e in self._entries}
        added = 0
        for s in Gui.Selection.getSelectionEx():
            obj_ref = getattr(s, "Object", None)
            if obj_ref is None or not hasattr(obj_ref, "Shape"):
                continue
            shape = obj_ref.Shape
            sub_names = list(getattr(s, "SubElementNames", []) or [])
            wires = []
            if sub_names:
                for sn in sub_names:
                    sub = shape.getElement(sn)
                    if sub.ShapeType == "Wire":
                        wires.append(sub)
                    elif sub.ShapeType == "Edge":
                        ename = sn
                        if (obj_ref.Name, ename) not in existing:
                            self._entries.append({"obj": obj_ref, "edge": ename,
                                                  "face": "", "order": 0})
                            existing.add((obj_ref.Name, ename))
                            added += 1
            else:
                wires = shape.Wires

            for wire in wires:
                for edge in wire.OrderedEdges:
                    for j, e in enumerate(shape.Edges):
                        if edge.isSame(e):
                            ename = f"Edge{j + 1}"
                            if (obj_ref.Name, ename) not in existing:
                                self._entries.append({"obj": obj_ref, "edge": ename,
                                                      "face": "", "order": 0})
                                existing.add((obj_ref.Name, ename))
                                added += 1
                            break

        if added == 0:
            App.Console.PrintWarning(
                "[AdvancedSurface] Fill : aucun wire/edge trouvé à exploser.\n"
            )
        else:
            App.Console.PrintMessage(
                f"[AdvancedSurface] Fill : {added} edge(s) extraite(s).\n"
            )
            self._rebuild_list()
        self._refresh_status()

    def _move_up(self):
        row = self.listEdges.currentRow()
        if row <= 0:
            return
        self._entries[row - 1], self._entries[row] = self._entries[row], self._entries[row - 1]
        self._rebuild_list()
        self.listEdges.setCurrentRow(row - 1)

    def _move_down(self):
        row = self.listEdges.currentRow()
        if row < 0 or row >= len(self._entries) - 1:
            return
        self._entries[row + 1], self._entries[row] = self._entries[row], self._entries[row + 1]
        self._rebuild_list()
        self.listEdges.setCurrentRow(row + 1)

    def _remove_current(self):
        row = self.listEdges.currentRow()
        if row < 0:
            return
        del self._entries[row]
        self._rebuild_list()
        self._refresh_status()

    def _clear(self):
        self._entries = []
        self.listEdges.clear()
        self.grpDetail.setEnabled(False)
        self._refresh_status()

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

        if len(self._entries) < 2:
            App.Console.PrintError(
                "[AdvancedSurface] Fill : au moins 2 edges requises "
                f"(actuellement {len(self._entries)}).\n"
            )
            return False

        from FillFeature import validate_and_sort_entries, build_surface_filling_args

        # --- Tri consécutif ---
        sorted_entries, is_closed, warning = validate_and_sort_entries(self._entries)

        if warning:
            App.Console.PrintWarning(f"[AdvancedSurface] Fill : {warning}\n")

        if not is_closed:
            App.Console.PrintWarning(
                "[AdvancedSurface] Fill : contour non fermé — "
                "BRepFill_Filling peut échouer ou donner un résultat incorrect.\n"
            )

        # --- Construction des listes Surface::Filling ---
        boundary_edges, boundary_faces, boundary_orders = build_surface_filling_args(sorted_entries)

        try:
            self.obj.BoundaryEdges = boundary_edges
            self.obj.BoundaryFaces = boundary_faces
            self.obj.BoundaryOrder = boundary_orders
            self.obj.ViewObject.Visibility = True

            App.ActiveDocument.recompute()
            result = update_validation_only(self.obj, ("Face", "Shell", "Solid", "Compound"))
            if not result.success:
                abort_panel_transaction(self._transaction)
                App.Console.PrintError("[AdvancedSurface] Fill invalide après recompute.\n")
                return False

            Gui.Control.closeDialog()
            commit_panel_transaction(self._transaction)
            Gui.SendMsgToActiveView("ViewFit")
            return True

        except Exception as exc:
            abort_panel_transaction(self._transaction)
            App.Console.PrintError(
                f"[AdvancedSurface] Erreur Fill accept : {exc}\n"
            )
            return False

    def reject(self):
        abort_panel_transaction(self._transaction)
        try:
            if App.ActiveDocument and hasattr(self.obj, "BoundaryEdges"):
                raw = list(getattr(self.obj, "BoundaryEdges", []) or [])
                if not raw:
                    App.ActiveDocument.removeObject(self.obj.Name)
                    App.ActiveDocument.recompute()
        except Exception:
            pass
        Gui.Control.closeDialog()
        return True
