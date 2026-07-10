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

# Compatibilité PySide2 (FreeCAD 0.21+) : les widgets sont dans QtWidgets, pas QtGui.
try:
    from PySide2 import QtWidgets, QtGui
except ImportError:
    from PySide import QtGui as QtWidgets  # FreeCAD < 0.21 fallback


class TaskPanelLoft:
    def __init__(self, obj, transaction=None):
        self.obj = obj
        self._transaction = transaction or get_panel_transaction(App.ActiveDocument, obj) or begin_panel_transaction(App.ActiveDocument, "AdvancedSurface Loft")
        if transaction is None and not getattr(obj, "Sections", None):
            track_temporary_object(self._transaction, obj)
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Advanced Loft")

        layout = QtWidgets.QVBoxLayout(self.form)

        info = QtWidgets.QLabel(
            "Ajoute les sections une par une.\n"
            "Tu peux sélectionner dans l'arbre ou dans le viewer,\n"
            "puis cliquer sur 'Ajouter la sélection'."
        )
        layout.addWidget(info)

        self.listWidget = QtWidgets.QListWidget()
        layout.addWidget(self.listWidget)

        btnLayout = QtWidgets.QHBoxLayout()
        self.btnAdd = QtWidgets.QPushButton("Ajouter la sélection")
        self.btnReload = QtWidgets.QPushButton("Remplacer par sélection")
        self.btnRemove = QtWidgets.QPushButton("Supprimer la ligne")
        self.btnClear = QtWidgets.QPushButton("Vider")

        btnLayout.addWidget(self.btnAdd)
        btnLayout.addWidget(self.btnReload)
        btnLayout.addWidget(self.btnRemove)
        btnLayout.addWidget(self.btnClear)

        layout.addLayout(btnLayout)

        self.chkSolid = QtWidgets.QCheckBox("Créer un solide")
        self.chkSolid.setChecked(bool(getattr(obj, "Solid", False)))
        layout.addWidget(self.chkSolid)

        self.sections = []
        self._load_from_object()

        self.btnAdd.clicked.connect(self.addSelection)
        self.btnReload.clicked.connect(self.reloadSelection)
        self.btnRemove.clicked.connect(self.removeCurrentItem)
        self.btnClear.clicked.connect(self.clearSelection)

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel

    def _entry_key(self, entry):
        obj, names = entry
        return (obj.Name, tuple(names or []))

    def _entry_label(self, entry):
        obj, names = entry
        if names:
            return f"{obj.Name} : {', '.join(names)}"
        return obj.Name

    def _current_gui_selection(self):
        out = []
        for s in Gui.Selection.getSelectionEx():
            if not getattr(s, "Object", None):
                continue
            names = list(getattr(s, "SubElementNames", []) or [])
            # Objet entier sélectionné (arbre) : FreeCAD 1.1 exige ('',)
            # dans une PropertyLinkSubList — (obj, []) serait perdu en silence.
            out.append((s.Object, names or [""]))
        return out

    def _load_from_object(self):
        self.sections = list(getattr(self.obj, "Sections", []) or [])
        self.listWidget.clear()
        for entry in self.sections:
            self.listWidget.addItem(self._entry_label(entry))

    def addSelection(self):
        current = self._current_gui_selection()
        existing_keys = {self._entry_key(e) for e in self.sections}

        for entry in current:
            key = self._entry_key(entry)
            if key in existing_keys:
                continue
            self.sections.append(entry)
            self.listWidget.addItem(self._entry_label(entry))
            existing_keys.add(key)

    def reloadSelection(self):
        self.sections = []
        self.listWidget.clear()
        self.addSelection()

    def removeCurrentItem(self):
        row = self.listWidget.currentRow()
        if row < 0:
            return
        self.listWidget.takeItem(row)
        del self.sections[row]

    def clearSelection(self):
        self.sections = []
        self.listWidget.clear()

    def accept(self):
        if App.ActiveDocument is None:
            App.Console.PrintError("[AdvancedSurface] Aucun document actif.\n")
            Gui.Control.closeDialog()
            return False

        if len(self.sections) < 2:
            App.Console.PrintError("[AdvancedSurface] Il faut au moins 2 sections pour un loft.\n")
            return False

        try:
            self.obj.Sections = self.sections
            self.obj.Solid = self.chkSolid.isChecked()
            self.obj.ViewObject.Visibility = True

            App.ActiveDocument.recompute()
            result = update_validation_only(self.obj, ("Face", "Shell", "Solid"), require_volume=self.obj.Solid)
            if not result.success:
                abort_panel_transaction(self._transaction)
                App.Console.PrintError("[AdvancedSurface] Loft invalide après recompute.\n")
                return False
            commit_panel_transaction(self._transaction)
            Gui.ActiveDocument.resetEdit()
            Gui.SendMsgToActiveView("ViewFit")
            return True

        except Exception as e:
            abort_panel_transaction(self._transaction)
            App.Console.PrintError(f"[AdvancedSurface] Erreur Advanced Loft: {e}\n")
            return False

    def reject(self):
        abort_panel_transaction(self._transaction)
        try:
            if App.ActiveDocument and hasattr(self.obj, "Sections") and not self.obj.Sections:
                App.ActiveDocument.removeObject(self.obj.Name)
                App.ActiveDocument.recompute()
        except Exception:
            pass
        Gui.ActiveDocument.resetEdit()
        return True
