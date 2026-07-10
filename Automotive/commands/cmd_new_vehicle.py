# -*- coding: utf-8 -*-
"""
cmd_new_vehicle.py — Commande "Nouveau Véhicule".
Ouvre une vraie fenêtre de paramétrage puis crée l'objet AutomotiveVehicle.

Choix d'implémentation pour le Lot 2 :
- fenêtre modale indépendante (QDialog), pas de Task Panel FreeCAD ;
- création du document au moment de la validation ;
- paramètres orientés architecture véhicule : voies, empattement, assiette,
  dimensions de roues AV/AR.
"""

import math

import FreeCAD
import FreeCADGui

try:  # FreeCAD 1.1/1.2 + Qt6
    from PySide6 import QtCore, QtWidgets
except Exception:  # fallback Qt5
    from PySide2 import QtCore, QtWidgets


class CmdNewVehicle:
    """Commande FreeCAD : créer un nouveau véhicule paramétrique."""

    def GetResources(self):
        import Automotive
        return {
            "Pixmap": Automotive.getIcon("vehicle.svg"),
            "MenuText": "Nouveau véhicule",
            "ToolTip": (
                "Ouvre la fenêtre de paramétrage du véhicule "
                "(voies, empattement, assiette, roues)"
            ),
            "Accel": "V, N",
        }

    def IsActive(self):
        # La fenêtre doit pouvoir s'ouvrir même si aucun document n'existe encore.
        return True

    def Activated(self):
        dialog = NewVehicleDialog(parent=FreeCADGui.getMainWindow())
        dialog.exec()


class NewVehicleDialog(QtWidgets.QDialog):
    """Fenêtre modale de création d'un véhicule."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Nouveau véhicule")
        self.setModal(True)
        self.resize(560, 520)
        self._build_ui()

    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        title = QtWidgets.QLabel("<b>Paramétrage initial du véhicule</b>")
        title.setAlignment(QtCore.Qt.AlignCenter)
        root.addWidget(title)

        intro = QtWidgets.QLabel(
            "Définissez les paramètres de base avant la création du véhicule. "
            "Les dimensions globales sont déduites automatiquement à partir "
            "de l'empattement, des voies et des roues."
        )
        intro.setWordWrap(True)
        root.addWidget(intro)

        # Identification
        grp_id = QtWidgets.QGroupBox("Identification")
        lay_id = QtWidgets.QFormLayout(grp_id)
        self.name_edit = QtWidgets.QLineEdit("Vehicle")
        self.body_combo = QtWidgets.QComboBox()
        self.body_combo.addItems([
            "Berline", "SUV", "Break", "Cabriolet",
            "Coupé", "Utilitaire", "Camion", "Moto"
        ])
        lay_id.addRow("Nom du véhicule :", self.name_edit)
        lay_id.addRow("Carrosserie :", self.body_combo)
        root.addWidget(grp_id)

        # Architecture
        grp_arch = QtWidgets.QGroupBox("Architecture véhicule")
        lay_arch = QtWidgets.QFormLayout(grp_arch)
        self.track_front_spin = self._spin_int(1540, 800, 2500, " mm")
        self.track_rear_spin = self._spin_int(1520, 800, 2500, " mm")
        self.wheelbase_spin = self._spin_int(2700, 1200, 6000, " mm")
        self.assiette_spin = self._spin_float(0.0, -10.0, 10.0, 0.1, " °")
        self.assiette_spin.setToolTip(
            "Angle de tangage du volume véhicule. "
            "Valeur positive = avant plus haut visuellement."
        )
        lay_arch.addRow("Voie avant :", self.track_front_spin)
        lay_arch.addRow("Voie arrière :", self.track_rear_spin)
        lay_arch.addRow("Empattement :", self.wheelbase_spin)
        lay_arch.addRow("Assiette :", self.assiette_spin)
        root.addWidget(grp_arch)

        # Roues avant / arrière
        wheels_row = QtWidgets.QHBoxLayout()

        grp_front = QtWidgets.QGroupBox("Roues avant")
        lay_front = QtWidgets.QFormLayout(grp_front)
        self.front_tire_width_spin = self._spin_int(225, 125, 395, " mm")
        self.front_aspect_spin = self._spin_int(45, 25, 90, " %")
        self.front_rim_spin = self._spin_float(17.0, 10.0, 30.0, 0.5, ' "')
        lay_front.addRow("Largeur pneu :", self.front_tire_width_spin)
        lay_front.addRow("Série :", self.front_aspect_spin)
        lay_front.addRow("Diamètre jante :", self.front_rim_spin)

        grp_rear = QtWidgets.QGroupBox("Roues arrière")
        lay_rear = QtWidgets.QFormLayout(grp_rear)
        self.rear_tire_width_spin = self._spin_int(225, 125, 395, " mm")
        self.rear_aspect_spin = self._spin_int(45, 25, 90, " %")
        self.rear_rim_spin = self._spin_float(17.0, 10.0, 30.0, 0.5, ' "')
        lay_rear.addRow("Largeur pneu :", self.rear_tire_width_spin)
        lay_rear.addRow("Série :", self.rear_aspect_spin)
        lay_rear.addRow("Diamètre jante :", self.rear_rim_spin)

        wheels_row.addWidget(grp_front)
        wheels_row.addWidget(grp_rear)
        root.addLayout(wheels_row)

        # Options
        grp_opts = QtWidgets.QGroupBox("Objets à créer")
        lay_opts = QtWidgets.QVBoxLayout(grp_opts)
        self.create_axes = QtWidgets.QCheckBox("Créer le système d'axes ISO 4130")
        self.create_axes.setChecked(True)
        self.create_wheels = QtWidgets.QCheckBox("Créer les 4 roues paramétriques")
        self.create_wheels.setChecked(True)
        lay_opts.addWidget(self.create_axes)
        lay_opts.addWidget(self.create_wheels)
        root.addWidget(grp_opts)

        # Aperçu synthétique
        self.preview_label = QtWidgets.QLabel()
        self.preview_label.setWordWrap(True)
        self.preview_label.setStyleSheet("color: palette(mid);")
        root.addWidget(self.preview_label)

        for widget in (
            self.track_front_spin,
            self.track_rear_spin,
            self.wheelbase_spin,
            self.assiette_spin,
            self.front_tire_width_spin,
            self.front_aspect_spin,
            self.front_rim_spin,
            self.rear_tire_width_spin,
            self.rear_aspect_spin,
            self.rear_rim_spin,
        ):
            widget.valueChanged.connect(self._update_preview)

        self._update_preview()

        # Boutons
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    @staticmethod
    def _spin_int(value, minimum, maximum, suffix=""):
        sb = QtWidgets.QSpinBox()
        sb.setRange(minimum, maximum)
        sb.setValue(value)
        sb.setSuffix(suffix)
        return sb

    @staticmethod
    def _spin_float(value, minimum, maximum, step, suffix=""):
        sb = QtWidgets.QDoubleSpinBox()
        sb.setRange(minimum, maximum)
        sb.setDecimals(1)
        sb.setSingleStep(step)
        sb.setValue(value)
        sb.setSuffix(suffix)
        return sb

    @staticmethod
    def _loaded_radius_mm(tire_width_mm, aspect_ratio, rim_diameter_in):
        sidewall = float(tire_width_mm) * float(aspect_ratio) / 100.0
        static_radius = float(rim_diameter_in) * 25.4 / 2.0 + sidewall
        return static_radius - sidewall * 0.12

    def _derive_dimensions(self):
        wb = self.wheelbase_spin.value()
        tf = self.track_front_spin.value()
        tr = self.track_rear_spin.value()

        rf = self._loaded_radius_mm(
            self.front_tire_width_spin.value(),
            self.front_aspect_spin.value(),
            self.front_rim_spin.value(),
        )
        rr = self._loaded_radius_mm(
            self.rear_tire_width_spin.value(),
            self.rear_aspect_spin.value(),
            self.rear_rim_spin.value(),
        )

        front_overhang = int(round(wb * 0.33))
        rear_overhang = int(round(wb * 0.33))
        overall_length = int(round(wb + front_overhang + rear_overhang))
        overall_width = int(round(max(tf, tr) + 310))
        overall_height = int(round(max(rf, rr) * 2.0 + 780.0))

        return {
            "front_overhang_mm": front_overhang,
            "rear_overhang_mm": rear_overhang,
            "overall_length_mm": overall_length,
            "overall_width_mm": overall_width,
            "overall_height_mm": overall_height,
            "front_loaded_radius_mm": round(rf, 1),
            "rear_loaded_radius_mm": round(rr, 1),
        }

    def _update_preview(self):
        dims = self._derive_dimensions()
        self.preview_label.setText(
            "Dimensions déduites : "
            f"L={dims['overall_length_mm']} mm, "
            f"l={dims['overall_width_mm']} mm, "
            f"H={dims['overall_height_mm']} mm · "
            f"Rayon chargé AV={dims['front_loaded_radius_mm']} mm, "
            f"AR={dims['rear_loaded_radius_mm']} mm"
        )

    def _collect_params(self):
        dims = self._derive_dimensions()
        name = self.name_edit.text().strip() or "Vehicle"
        return {
            "name": name,
            "label": name,
            "body_style": self.body_combo.currentText(),
            "wheelbase_mm": self.wheelbase_spin.value(),
            "track_front_mm": self.track_front_spin.value(),
            "track_rear_mm": self.track_rear_spin.value(),
            "assiette_deg": self.assiette_spin.value(),
            "front_tire_width_mm": self.front_tire_width_spin.value(),
            "front_aspect_ratio": self.front_aspect_spin.value(),
            "front_rim_diameter_in": self.front_rim_spin.value(),
            "rear_tire_width_mm": self.rear_tire_width_spin.value(),
            "rear_aspect_ratio": self.rear_aspect_spin.value(),
            "rear_rim_diameter_in": self.rear_rim_spin.value(),
            **dims,
        }

    def _on_accept(self):
        from features.obj_vehicle import makeVehicle
        from features.obj_axis_system import makeAxisSystem
        from features.obj_wheel import makeWheelSet

        params = self._collect_params()
        doc_name = params["name"].replace(" ", "_") or "Automotive"
        doc = FreeCAD.ActiveDocument or FreeCAD.newDocument(doc_name)

        vehicle = makeVehicle(params["name"], params=params)
        if vehicle is None:
            QtWidgets.QMessageBox.critical(
                self,
                "Automotive",
                "Impossible de créer le véhicule paramétrique.",
            )
            return

        # Initialiser le CDC depuis les propriétés directes du véhicule
        try:
            from ai import cdc_store
            cdc_store.ensure_vehicle_cdc_properties(vehicle)
        except Exception as exc:
            FreeCAD.Console.PrintWarning(
                f"[Automotive] CDC init: {exc}\n"
            )

        if self.create_axes.isChecked():
            makeAxisSystem(vehicle=vehicle)

        if self.create_wheels.isChecked():
            makeWheelSet(vehicle=vehicle)

        doc.recompute()
        if FreeCAD.GuiUp:
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(doc.Name, vehicle.Name)
            FreeCADGui.SendMsgToActiveView("ViewFit")
            # Rafraîchir le dock IA s'il est ouvert
            self._refresh_ai_dock(vehicle)

        self.accept()

    @staticmethod
    def _refresh_ai_dock(vehicle):
        """Notifie le dock IA du nouveau véhicule actif."""
        try:
            mw = FreeCADGui.getMainWindow()
            for dock in mw.findChildren(QtWidgets.QDockWidget):
                widget = dock.widget()
                if widget is not None and hasattr(widget, "refresh_all_panels"):
                    widget.refresh_all_panels()
                    FreeCAD.Console.PrintLog(
                        "[Automotive] Dock IA rafraîchi après création véhicule\n"
                    )
                    break
        except Exception:
            pass
