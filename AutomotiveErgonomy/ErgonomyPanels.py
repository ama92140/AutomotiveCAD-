# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
Automotive Ergonomy — panneau des paramètres du mannequin 2D

Les listes de choix viennent de ergonomy_core.mannequin2d (la même description que celle donnée à l'agent IA). « Appliquer » modifie l'objet
« Mannequin 2D » du document et réécrit le fichier JSON lu par l'agent ; « Importer » fait l'inverse : l'agent écrit le fichier, l'utilisateur le
charge.
"""

try:
    from PySide import QtCore, QtWidgets
except ImportError:                                    # pragma: no cover
    try:
        from PySide6 import QtCore, QtWidgets
    except ImportError:
        from PySide2 import QtCore, QtWidgets

from ergonomy_core import builders as B
from ergonomy_core import mannequin2d as M
from ergonomy_core import paths as P


class Mannequin2DDialog(QtWidgets.QDialog):
    def __init__(self, doc, parent=None):
        super().__init__(parent)
        self.doc = doc
        self.setWindowTitle("Paramètres du mannequin 2D")
        self.combos = {}
        layout = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        for spec in M.PARAMETERS:
            combo = QtWidgets.QComboBox()
            combo.addItems(list(spec.values))
            combo.setToolTip(spec.description + "".join("\n%s : %s" % item for item in spec.value_help))
            self.combos[spec.name] = combo
            form.addRow(spec.label + " :", combo)
        layout.addLayout(form)
        self.path_label = QtWidgets.QLabel()
        self.path_label.setWordWrap(True)
        self.message = QtWidgets.QLabel()
        self.message.setWordWrap(True)
        layout.addWidget(self.path_label)
        layout.addWidget(self.message)
        buttons = QtWidgets.QHBoxLayout()
        self.apply_button = QtWidgets.QPushButton("Appliquer")
        self.import_button = QtWidgets.QPushButton("Importer le JSON")
        self.close_button = QtWidgets.QPushButton("Fermer")
        for button in (self.apply_button, self.import_button, self.close_button):
            buttons.addWidget(button)
        layout.addLayout(buttons)
        self.apply_button.clicked.connect(self.apply)
        self.import_button.clicked.connect(self.import_json)
        self.close_button.clicked.connect(self.accept)
        self.obj = B.find_mannequin2d(doc)
        self.refresh()

    # -- état ----------------------------------------------------------------------------------------------------------
    def values(self):
        return {name: combo.currentText() for name, combo in self.combos.items()}

    def set_values(self, values):
        for name, value in values.items():
            index = self.combos[name].findText(value)
            if index >= 0:
                self.combos[name].setCurrentIndex(index)

    def refresh(self):
        self.set_values(B.read_mannequin2d(self.obj) if self.obj is not None else M.defaults())
        self.path_label.setText("Fichier JSON de l'agent : %s" % P.mannequin2d_json_path(self.doc))

    def _show(self, text, error=False):
        self.message.setStyleSheet("color: #b00020;" if error else "color: #1b6e2d;")
        self.message.setText(text)

    # -- actions -------------------------------------------------------------------------------------------------------
    def apply(self):
        self.doc.openTransaction("Mannequin 2D")
        try:
            if self.obj is None:
                self.obj = B.create_mannequin2d(self.doc)
            errors = B.apply_mannequin2d(self.obj, self.values())
            if errors:
                raise ValueError("; ".join(errors))
            path = B.export_mannequin2d(self.obj, source="interface")
            skeleton = B.sync_skeleton(self.doc)
            self.doc.commitTransaction()
        except Exception as exc:
            self.doc.abortTransaction()
            self._show("Paramètres non appliqués : %s" % exc, error=True)
            return False
        QtCore.QTimer.singleShot(150, lambda sk=skeleton: self._reveal(sk))     # après les éventuels observateurs qui masquent les objets neufs
        if skeleton.Erreur:
            self._show("Paramètres appliqués (%s), mais %s" % (path, skeleton.Erreur), error=True)
            return True
        self._show("Paramètres appliqués et écrits dans %s ; squelette %s mis à jour." % (path, skeleton.Profil))
        return True

    def _reveal(self, skeleton):
        """Affiche le squelette et cadre la vue dessus."""
        try:
            import FreeCADGui as Gui
            B.show_skeleton(skeleton)
            Gui.updateGui()
            Gui.SendMsgToActiveView("ViewFit")
        except Exception:
            pass

    def import_json(self):
        if self.obj is None:
            self.obj = B.create_mannequin2d(self.doc)
        self.doc.openTransaction("Mannequin 2D (import JSON)")
        path, errors = B.import_mannequin2d(self.obj)
        if errors:
            self.doc.abortTransaction()
            self._show("Import refusé : %s" % "; ".join(errors), error=True)
            return False
        skeleton = B.sync_skeleton(self.doc)
        self.doc.commitTransaction()
        QtCore.QTimer.singleShot(150, lambda sk=skeleton: self._reveal(sk))
        self.refresh()
        self._show("Paramètres lus dans %s ; squelette %s mis à jour." % (path, skeleton.Profil))
        return True
