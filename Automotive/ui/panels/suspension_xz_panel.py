# -*- coding: utf-8 -*-
"""Panneau Qt — saisie / chargement / tracé suspension XZ.

Fournit une boîte de dialogue (QDialog) qui :
    1) permet de saisir manuellement tous les paramètres ``SuspensionXZParams``
    2) propose un bouton "Charger Excel..." qui parse un .xlsm TDS
       et pré-remplit les champs (l'utilisateur peut ensuite éditer)
    3) propose un bouton "Tracer" qui crée un objet
       `Part::FeaturePython` paramétrique dans le document actif.

Usage (depuis une commande FreeCAD) :
    from ui.panels.suspension_xz_panel import open_dialog
    open_dialog()
"""

from __future__ import annotations

import os
import traceback
from typing import Any, Dict, Optional

import FreeCAD
import FreeCADGui

try:
    from PySide6 import QtCore, QtWidgets  # type: ignore
except ImportError:  # pragma: no cover
    from PySide2 import QtCore, QtWidgets  # type: ignore


def _import_geom():
    from core.geometry.suspension_xz import (
        SuspensionXZParams,
        build_shapes,
    )
    return SuspensionXZParams, build_shapes


def _import_loader():
    from core.io.maquette_loader import load_maquette
    return load_maquette


# =============================================================================
# Objet document — feature paramétrique XZ
# =============================================================================


class AutomotiveSuspensionXZ:
    """Proxy ``Part::FeaturePython`` portant les paramètres XZ.

    Permet l'édition à chaud (modifier une propriété → recompute auto).
    """

    AUTOMOTIVE_TYPE = "SuspensionXZ"

    def __init__(self, obj):
        obj.Proxy = self
        self._setup(obj)

    def _setup(self, obj):
        if "AutomotiveType" not in obj.PropertiesList:
            obj.addProperty("App::PropertyString", "AutomotiveType",
                            "Automotive", "")
            obj.AutomotiveType = self.AUTOMOTIVE_TYPE

        defs = [
            ("App::PropertyLength", "Empattement", "Geometry", "Empattement (mm)", "2570.23 mm"),
            ("App::PropertyString", "TireAVCode", "Tires", "Code pneu AV (ex: 245/35 R20)", "245/35 R20"),
            ("App::PropertyString", "TireARCode", "Tires", "Code pneu AR", "275/35 R20"),
            ("App::PropertyBool", "UseLoadedRadius", "Tires", "Utiliser le rayon sous charge", True),
            ("App::PropertyDistance", "W1", "Mesures AV", "Distance X axe roue AV → point sol", "150.31 mm"),
            ("App::PropertyDistance", "H1", "Mesures AV", "ΔZ centre roue AV → point sol", "-140.11 mm"),
            ("App::PropertyDistance", "PK1", "Mesures AV", "ΔZ centre roue AV → point K", "175 mm"),
            ("App::PropertyAngle",   "CarrossageAV", "Mesures AV", "Carrossage AV", "0 deg"),
            ("App::PropertyDistance", "W2", "Mesures AR", "Distance X axe roue AR → point sol", "156.57 mm"),
            ("App::PropertyDistance", "H2", "Mesures AR", "ΔZ centre roue AR → point sol", "-156.57 mm"),
            ("App::PropertyDistance", "PK2", "Mesures AR", "ΔZ centre roue AR → point K", "192 mm"),
            ("App::PropertyAngle",   "CarrossageAR", "Mesures AR", "Carrossage AR", "0 deg"),
        ]
        for ptype, name, group, doc, default in defs:
            if name not in obj.PropertiesList:
                obj.addProperty(ptype, name, group, doc)
                try:
                    setattr(obj, name, default)
                except Exception:
                    pass

    def _params(self, obj):
        SuspensionXZParams, _ = _import_geom()

        def _val(name, fallback):
            try:
                v = getattr(obj, name)
                return float(v.Value) if hasattr(v, "Value") else float(v)
            except Exception:
                return fallback

        return SuspensionXZParams(
            empattement=_val("Empattement", 2570.23),
            tire_av_code=str(getattr(obj, "TireAVCode", "245/35 R20")),
            tire_ar_code=str(getattr(obj, "TireARCode", "275/35 R20")),
            use_loaded_radius=bool(getattr(obj, "UseLoadedRadius", True)),
            W1=_val("W1", 150.31),
            H1=_val("H1", -140.11),
            pK1=_val("PK1", 175.0),
            carrossage_av=_val("CarrossageAV", 0.0),
            W2=_val("W2", 156.57),
            H2=_val("H2", -156.57),
            pK2=_val("PK2", 192.0),
            carrossage_ar=_val("CarrossageAR", 0.0),
        )

    def execute(self, obj):
        try:
            _, build_shapes = _import_geom()
            shape, _ = build_shapes(self._params(obj))
            obj.Shape = shape
        except Exception as exc:
            FreeCAD.Console.PrintWarning(
                f"[AutomotiveSuspensionXZ] execute: {exc}\n"
            )

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None


def make_suspension_xz(name: str = "SuspensionXZ",
                      params: Optional[Dict[str, Any]] = None):
    """Crée un objet ``AutomotiveSuspensionXZ`` dans le doc actif."""
    doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("Vehicle")
    doc.openTransaction("Tracer suspension XZ")
    try:
        obj = doc.addObject("Part::FeaturePython", name)
        AutomotiveSuspensionXZ(obj)
        if params:
            for k, v in params.items():
                attr = {
                    "empattement": "Empattement",
                    "tire_av_code": "TireAVCode",
                    "tire_ar_code": "TireARCode",
                    "use_loaded_radius": "UseLoadedRadius",
                    "W1": "W1", "H1": "H1", "pK1": "PK1",
                    "carrossage_av": "CarrossageAV",
                    "W2": "W2", "H2": "H2", "pK2": "PK2",
                    "carrossage_ar": "CarrossageAR",
                }.get(k)
                if attr is None:
                    continue
                try:
                    if attr in ("Empattement", "W1", "H1", "PK1", "W2", "H2", "PK2"):
                        setattr(obj, attr, f"{float(v):.4f} mm")
                    elif attr in ("CarrossageAV", "CarrossageAR"):
                        setattr(obj, attr, f"{float(v)} deg")
                    else:
                        setattr(obj, attr, v)
                except Exception:
                    pass
        if FreeCAD.GuiUp:
            try:
                obj.ViewObject.LineColor = (0.95, 0.55, 0.05)
                obj.ViewObject.LineWidth = 2.0
            except Exception:
                pass
        doc.commitTransaction()
        doc.recompute()
        return obj
    except Exception as exc:
        doc.abortTransaction()
        FreeCAD.Console.PrintError(f"[Automotive] make_suspension_xz: {exc}\n")
        FreeCAD.Console.PrintError(traceback.format_exc() + "\n")
        return None


# =============================================================================
# Boîte de dialogue Qt
# =============================================================================


class SuspensionXZDialog(QtWidgets.QDialog):
    """Saisie + chargement Excel + bouton Tracer."""

    def __init__(self, parent=None):
        super().__init__(parent or FreeCADGui.getMainWindow())
        self.setWindowTitle("Tracé suspension XZ")
        self.setMinimumWidth(460)
        self._build_ui()
        self._set_defaults()

    # ---- UI --------------------------------------------------------------

    def _build_ui(self):
        layout = QtWidgets.QVBoxLayout(self)

        # Bandeau "Charger Excel"
        load_row = QtWidgets.QHBoxLayout()
        self.path_edit = QtWidgets.QLineEdit()
        self.path_edit.setPlaceholderText("Chemin .xlsm Synthèse TDS (optionnel)…")
        btn_browse = QtWidgets.QPushButton("Parcourir…")
        btn_load = QtWidgets.QPushButton("Charger Excel")
        load_row.addWidget(self.path_edit, 1)
        load_row.addWidget(btn_browse)
        load_row.addWidget(btn_load)
        layout.addLayout(load_row)
        btn_browse.clicked.connect(self._on_browse)
        btn_load.clicked.connect(self._on_load_excel)

        # Forme : empattement + pneus
        form_global = QtWidgets.QFormLayout()
        self.empattement = QtWidgets.QDoubleSpinBox()
        self.empattement.setRange(500, 6000)
        self.empattement.setDecimals(2)
        self.empattement.setSuffix(" mm")
        self.tire_av = QtWidgets.QLineEdit()
        self.tire_ar = QtWidgets.QLineEdit()
        self.use_loaded = QtWidgets.QCheckBox("Rayon sous charge (12% écrasement)")
        form_global.addRow("Empattement :", self.empattement)
        form_global.addRow("Pneu AV :", self.tire_av)
        form_global.addRow("Pneu AR :", self.tire_ar)
        form_global.addRow("", self.use_loaded)
        layout.addLayout(form_global)

        # Groupes AV / AR
        layout.addWidget(self._build_axle_group("AVANT", "av"))
        layout.addWidget(self._build_axle_group("ARRIÈRE", "ar"))

        # Boutons OK / Annuler
        btns = QtWidgets.QDialogButtonBox()
        self.btn_trace = btns.addButton("Tracer", QtWidgets.QDialogButtonBox.AcceptRole)
        btns.addButton("Annuler", QtWidgets.QDialogButtonBox.RejectRole)
        btns.accepted.connect(self._on_trace)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def _build_axle_group(self, title: str, suffix: str) -> QtWidgets.QGroupBox:
        gb = QtWidgets.QGroupBox(title)
        form = QtWidgets.QFormLayout(gb)

        def _spin(rng=(-2000, 2000), suff=" mm", dec=2):
            sp = QtWidgets.QDoubleSpinBox()
            sp.setRange(*rng)
            sp.setDecimals(dec)
            sp.setSuffix(suff)
            return sp

        w = _spin()
        h = _spin()
        pk = _spin()
        carr = _spin(rng=(-15, 15), suff=" °", dec=2)

        form.addRow(f"W{1 if suffix == 'av' else 2} (X axe→sol) :", w)
        form.addRow(f"H{1 if suffix == 'av' else 2} (ΔZ axe→sol) :", h)
        form.addRow(f"pK{1 if suffix == 'av' else 2} (ΔZ axe→K) :", pk)
        form.addRow("Carrossage :", carr)

        setattr(self, f"w_{suffix}", w)
        setattr(self, f"h_{suffix}", h)
        setattr(self, f"pk_{suffix}", pk)
        setattr(self, f"carr_{suffix}", carr)
        return gb

    def _set_defaults(self):
        self.empattement.setValue(2570.23)
        self.tire_av.setText("245/35 R20")
        self.tire_ar.setText("275/35 R20")
        self.use_loaded.setChecked(True)
        self.w_av.setValue(150.31)
        self.h_av.setValue(-140.11)
        self.pk_av.setValue(175.0)
        self.carr_av.setValue(0.0)
        self.w_ar.setValue(156.57)
        self.h_ar.setValue(-156.57)
        self.pk_ar.setValue(192.0)
        self.carr_ar.setValue(0.0)

    # ---- Slots -----------------------------------------------------------

    def _on_browse(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Choisir un fichier .xlsm",
            os.path.expanduser("~"),
            "Excel Macro (*.xlsm);;Excel (*.xlsx);;Tous (*.*)",
        )
        if path:
            self.path_edit.setText(path)

    def _on_load_excel(self):
        path = self.path_edit.text().strip()
        if not path:
            QtWidgets.QMessageBox.information(self, "Excel", "Aucun fichier choisi.")
            return
        if not os.path.exists(path):
            QtWidgets.QMessageBox.warning(self, "Excel", f"Fichier introuvable :\n{path}")
            return
        try:
            load_maquette = _import_loader()
            data = load_maquette(path)
        except Exception as exc:
            QtWidgets.QMessageBox.critical(
                self, "Erreur lecture Excel",
                f"{exc}\n\n{traceback.format_exc()}",
            )
            return
        params = data.to_suspension_params()
        self._apply_params(params)
        FreeCAD.Console.PrintMessage(
            f"[SuspensionXZ] Excel chargé : {data.project}/{data.chassis}/{data.indice}\n"
        )

    def _apply_params(self, p: Dict[str, Any]):
        if "empattement" in p:
            self.empattement.setValue(float(p["empattement"]))
        if "tire_av_code" in p:
            self.tire_av.setText(str(p["tire_av_code"]))
        if "tire_ar_code" in p:
            self.tire_ar.setText(str(p["tire_ar_code"]))
        for k, widget in (
            ("W1", self.w_av), ("H1", self.h_av), ("pK1", self.pk_av),
            ("carrossage_av", self.carr_av),
            ("W2", self.w_ar), ("H2", self.h_ar), ("pK2", self.pk_ar),
            ("carrossage_ar", self.carr_ar),
        ):
            if k in p:
                widget.setValue(float(p[k]))

    def _collect(self) -> Dict[str, Any]:
        return {
            "empattement": self.empattement.value(),
            "tire_av_code": self.tire_av.text().strip(),
            "tire_ar_code": self.tire_ar.text().strip(),
            "use_loaded_radius": self.use_loaded.isChecked(),
            "W1": self.w_av.value(), "H1": self.h_av.value(),
            "pK1": self.pk_av.value(), "carrossage_av": self.carr_av.value(),
            "W2": self.w_ar.value(), "H2": self.h_ar.value(),
            "pK2": self.pk_ar.value(), "carrossage_ar": self.carr_ar.value(),
        }

    def _on_trace(self):
        params = self._collect()
        try:
            obj = make_suspension_xz(name="SuspensionXZ", params=params)
            if obj is None:
                raise RuntimeError("Création de l'objet refusée")
            FreeCADGui.SendMsgToActiveView("ViewFit")
            self.accept()
        except Exception as exc:
            QtWidgets.QMessageBox.critical(
                self, "Erreur tracé",
                f"{exc}\n\n{traceback.format_exc()}",
            )


def open_dialog():
    """Point d'entrée appelé par la commande FreeCAD."""
    dlg = SuspensionXZDialog()
    dlg.exec_() if hasattr(dlg, "exec_") else dlg.exec()
