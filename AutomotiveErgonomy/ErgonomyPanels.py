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
        self.posture = {}
        for key, label, unit, low, high in (("talon_x", "Talon, x (avant)", " mm", -3000.0, 3000.0), ("talon_z", "Talon, z (haut)", " mm", -3000.0, 3000.0),
                                            ("hand_x", "Main, x (avant)", " mm", -3000.0, 3000.0), ("hand_z", "Main, z (haut)", " mm", -3000.0, 3000.0),
                                            ("torso", "Inclinaison du buste", " °", -90.0, 90.0), ("shoe_tibia", "Angle semelle - tibia", " °", 30.0, 170.0)):
            box = QtWidgets.QDoubleSpinBox()
            box.setRange(low, high)
            box.setDecimals(3)
            box.setSuffix(unit)
            box.setToolTip("Position relative au point H (x vers l'avant du véhicule, z vers le haut)" if unit == " mm" else "Angle du squelette")
            self.posture[key] = box
            form.addRow(label + " :", box)
        self.hpoint = {}
        for key, label in (("x", "Point Hx, x"), ("y", "Point Hx, y"), ("z", "Point Hx, z")):
            box = QtWidgets.QDoubleSpinBox()
            box.setRange(-100000.0, 100000.0)
            box.setDecimals(3)
            box.setSuffix(" mm")
            box.setToolTip("Coordonnées du point Hx dans le repère du véhicule (donnée d'entrée) : le mannequin est posé sur ce point")
            self.hpoint[key] = box
            form.addRow(label + " :", box)
        self.forward = QtWidgets.QComboBox()
        self.forward.addItems(["+X", "-X"])
        self.forward.setToolTip("Sens de l'avant du véhicule dans le document. -X : l'axe X du véhicule pointe vers l'arrière (repère CATIA), le mannequin est retourné autour du point H")
        form.addRow("Avant du véhicule :", self.forward)
        for key, label in (("pedal_x", "Pédale, x (avant)"), ("pedal_z", "Pédale, z (haut)")):
            box = QtWidgets.QDoubleSpinBox()
            box.setRange(-3000.0, 3000.0)
            box.setDecimals(3)
            box.setSuffix(" mm")
            box.setToolTip("Point de contact du pied sur la pédale, relatif au point H (donnée de la conception pédale)")
            self.posture[key] = box
            form.addRow(label + " :", box)
        self.pedal_active = QtWidgets.QCheckBox("Semelle dirigée du talon vers la pédale")
        self.pedal_active.setToolTip("Cinématique Libre_Direction_pedale : l'angle semelle-tibia devient un résultat au lieu d'une donnée")
        form.addRow("", self.pedal_active)
        self.catia_button = QtWidgets.QPushButton("Posture du modèle CATIA")
        self.catia_button.setToolTip("Talon à 710 mm devant et 299 mm sous le point H, main à (330 ; 360), buste à 25°, angle semelle-tibia du percentile (H50 : 93,944°, H95 : 84,25°)")
        self.catia_button.clicked.connect(lambda: self.set_posture(B.catia_posture(self.combos["type_de_mannequin"].currentText())))
        self.combos["type_de_mannequin"].currentTextChanged.connect(self._profile_changed)
        form.addRow("", self.catia_button)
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

    def posture_values(self):
        p = self.posture
        return {"talon": (p["talon_x"].value(), p["talon_z"].value()), "hand": (p["hand_x"].value(), p["hand_z"].value()),
                "torso": p["torso"].value(), "shoe_tibia": p["shoe_tibia"].value(),
                "pedal": (p["pedal_x"].value(), p["pedal_z"].value()) if self.pedal_active.isChecked() else None}

    def _profile_changed(self, profile):
        """Si la posture affichée est celle du modèle CATIA d'un autre percentile, passe à celle du nouveau percentile."""
        current = self.posture_values()
        for name, posture in B.CATIA_POSTURES.items():
            if name != profile and all(abs(a - b) < 1e-3 for a, b in zip(self._flat(current), self._flat(posture))):
                self.set_posture(B.catia_posture(profile))
                return

    @staticmethod
    def _flat(posture):
        pedal = posture.get("pedal") or (0.0, 0.0)
        return [posture["talon"][0], posture["talon"][1], posture["hand"][0], posture["hand"][1], posture["torso"], posture["shoe_tibia"], pedal[0], pedal[1],
                1.0 if posture.get("pedal") else 0.0]

    def h_value(self):
        return (self.hpoint["x"].value(), self.hpoint["y"].value(), self.hpoint["z"].value())

    def set_posture(self, posture):
        p = self.posture
        p["talon_x"].setValue(posture["talon"][0])
        p["talon_z"].setValue(posture["talon"][1])
        p["hand_x"].setValue(posture["hand"][0])
        p["hand_z"].setValue(posture["hand"][1])
        p["torso"].setValue(posture["torso"])
        p["shoe_tibia"].setValue(posture["shoe_tibia"])
        pedal = posture.get("pedal")
        if pedal is not None:
            p["pedal_x"].setValue(pedal[0])
            p["pedal_z"].setValue(pedal[1])
        self.pedal_active.setChecked(pedal is not None)

    def refresh(self):
        skeleton = B.find_skeleton(self.doc)
        self.set_posture(B.skeleton_posture(skeleton) if skeleton is not None else B.CATIA_POSTURE)
        if skeleton is not None and hasattr(skeleton, "SensAvant"):
            self.forward.setCurrentText(str(skeleton.SensAvant))
        else:
            self.forward.setCurrentText("-X")                      # repère véhicule CATIA : X vers l'arrière
        h = skeleton.HPoint if skeleton is not None else (B.find_pdc(self.doc).HPoint if B.find_pdc(self.doc) is not None else None)
        if h is not None:
            for key in "xyz":
                self.hpoint[key].setValue(getattr(h, key))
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
            B.set_h_point(self.doc, self.h_value())
            skeleton = B.sync_skeleton(self.doc)
            skeleton.SensAvant = self.forward.currentText()
            B.set_skeleton_posture(skeleton, self.posture_values())
            self.doc.commitTransaction()
        except Exception as exc:
            self.doc.abortTransaction()
            self._show("Paramètres non appliqués : %s" % exc, error=True)
            return False
        QtCore.QTimer.singleShot(150, lambda sk=skeleton: self._reveal(sk))     # après les éventuels observateurs qui masquent les objets neufs
        if skeleton.Erreur:
            self._show("Paramètres appliqués (%s), mais %s" % (path, skeleton.Erreur), error=True)
            return True
        text = "Paramètres appliqués et écrits dans %s ; squelette %s mis à jour." % (path, skeleton.Profil)
        if skeleton.Confort:
            self._show(text + " Hors limites de confort : %s." % skeleton.Confort, error=True)
        else:
            self._show(text + " Tous les angles sont dans les limites de confort.")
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
