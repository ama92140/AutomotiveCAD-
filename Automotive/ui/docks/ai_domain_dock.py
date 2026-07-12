# -*- coding: utf-8 -*-
"""Dock IA multi-domaines pour Automotive.

Lot 14:
- zone prompt toujours visible
- boutons de prompts rapides Catégorie B / C / SUV
- chargement robuste via orchestrateur V2
"""

from __future__ import annotations

import os
import sys

import FreeCAD
import FreeCADGui

try:
    from PySide6 import QtCore, QtWidgets
except Exception:  # pragma: no cover
    from PySide2 import QtCore, QtWidgets  # type: ignore

# Le dock peut être chargé via un import standard (`ui.docks.ai_domain_dock`) ou par chemin
# depuis AutomotiveCommands. On garantit que la racine du module Automotive est dans sys.path
# pour permettre les imports absolus `ai.*` qui suivent.
_THIS_DIR = os.path.dirname(__file__)
_AUTOMOTIVE_ROOT = os.path.abspath(os.path.join(_THIS_DIR, os.pardir, os.pardir))
if _AUTOMOTIVE_ROOT not in sys.path:
    sys.path.insert(0, _AUTOMOTIVE_ROOT)

from ai import cdc_store, vehicle_prompt_library
from i18n import tr
from services import agent_runtime_service, ai_service

_DOCK_OBJECT_NAME = "AutomotiveAIDomainDock"
_DOMAINS = ["Ergonomie", "Diagnostic", "Architecture", "Surfaces", "Simulation", "Homologation", "Design", "BIW", "Ouvrants"]
_SAFE_AGENT_DOMAINS = {"Ergonomie", "Diagnostic", "Architecture", "Surfaces", "Simulation", "Homologation"}


def _main_window():
    return FreeCADGui.getMainWindow()


class PlaceholderPanel(QtWidgets.QWidget):
    def __init__(self, domain_name: str, apply_callback):
        super().__init__()
        self.domain_name = domain_name
        self.apply_callback = apply_callback
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.info = QtWidgets.QLabel(tr(
            "AIDomainDock", "{domain} — module en préparation",
            domain=tr("AIDomainDock", domain_name)))
        self.info.setWordWrap(True)
        layout.addWidget(self.info)

        self.brief = QtWidgets.QPlainTextEdit()
        self.brief.setPlaceholderText(tr("AIDomainDock", "Saisir ici le CDC du domaine…"))
        self.brief.setMinimumHeight(110)
        self.brief.setMaximumBlockCount(300)
        layout.addWidget(self.brief, 1)

        self.apply_btn = QtWidgets.QPushButton(tr("AIDomainDock", "MAJ CDC"))
        self.apply_btn.clicked.connect(self._apply)
        layout.addWidget(self.apply_btn)

    def _apply(self):
        self.apply_callback(self.domain_name, {"Brief": self.brief.toPlainText()})

    def load_from_vehicle(self, vehicle):
        return


class ArchitecturePanel(QtWidgets.QWidget):
    def __init__(self, apply_callback):
        super().__init__()
        self.apply_callback = apply_callback
        self.fields = {}

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        title = QtWidgets.QLabel(tr("AIDomainDock", "CDC Architecture"))
        title.setStyleSheet("font-weight:600;")
        layout.addWidget(title)

        form = QtWidgets.QFormLayout()
        form.setLabelAlignment(QtCore.Qt.AlignLeft)
        for key, label in [
            ("L0", tr("AIDomainDock", "L0 — longueur hors tout")),
            ("Ed", tr("AIDomainDock", "Ed — empattement")),
            ("PV", tr("AIDomainDock", "PV — porte-à-faux avant")),
            ("PR", tr("AIDomainDock", "PR — porte-à-faux arrière")),
            ("HT", tr("AIDomainDock", "HT — hauteur hors tout")),
            ("SolAVideZ", tr("AIDomainDock", "Sol à vide")),
        ]:
            edit = QtWidgets.QLineEdit()
            edit.setPlaceholderText("mm")
            self.fields[key] = edit
            form.addRow(label, edit)
        layout.addLayout(form)

        self.coherence = QtWidgets.QLabel(tr("AIDomainDock", "Relation : L0 = PV + Ed + PR"))
        self.coherence.setWordWrap(True)
        layout.addWidget(self.coherence)

        self.brief = QtWidgets.QPlainTextEdit()
        self.brief.setPlaceholderText(tr("AIDomainDock", "Zone de saisie CDC Architecture…"))
        self.brief.setMaximumBlockCount(300)
        self.brief.setMinimumHeight(110)
        layout.addWidget(self.brief, 1)

        btns = QtWidgets.QHBoxLayout()
        self.apply_btn = QtWidgets.QPushButton(tr("AIDomainDock", "MAJ CDC"))
        self.apply_btn.clicked.connect(self._apply)
        self.coherence_btn = QtWidgets.QPushButton(tr("AIDomainDock", "Vérifier cohérence"))
        self.coherence_btn.clicked.connect(self._apply)
        btns.addWidget(self.apply_btn)
        btns.addWidget(self.coherence_btn)
        layout.addLayout(btns)

    def _apply(self):
        data = {k: _safe_float(w.text()) for k, w in self.fields.items()}
        data["Brief"] = self.brief.toPlainText()
        self.apply_callback("Architecture", data)

    def load_from_vehicle(self, vehicle):
        data = cdc_store.get_architecture_data(vehicle)
        for key, edit in self.fields.items():
            edit.setText(_fmt_mm(data.get(key)))
        self.brief.setPlainText(str(data.get("Brief", "")))
        self.coherence.setText(str(data.get("Coherence", "Relation : L0 = PV + Ed + PR")))


class ErgonomiePanel(QtWidgets.QWidget):
    def __init__(self, apply_callback):
        super().__init__()
        self.apply_callback = apply_callback
        self.fields = {}

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        title = QtWidgets.QLabel(tr("AIDomainDock", "CDC Ergonomie"))
        title.setStyleSheet("font-weight:600;")
        layout.addWidget(title)

        form = QtWidgets.QFormLayout()
        form.setLabelAlignment(QtCore.Qt.AlignLeft)
        for key, label in [
            ("HxX", "Hx X"),
            ("HxY", "Hx Y"),
            ("HxZ", "Hx Z"),
            ("Rx", tr("AIDomainDock", "Point R X")),
            ("Ry", tr("AIDomainDock", "Point R Y")),
            ("Rz", tr("AIDomainDock", "Point R Z")),
            ("VisionHigh", tr("AIDomainDock", "Vision haute")),
            ("VisionLow", tr("AIDomainDock", "Vision basse")),
            ("AA10", "AA10"),
            ("AA22", "AA22"),
            ("AA20", "AA20"),
        ]:
            edit = QtWidgets.QLineEdit()
            edit.setPlaceholderText("mm")
            self.fields[key] = edit
            form.addRow(label, edit)
        layout.addLayout(form)

        self.brief = QtWidgets.QPlainTextEdit()
        self.brief.setPlaceholderText(tr("AIDomainDock", "Zone de saisie CDC Ergonomie…"))
        self.brief.setMaximumBlockCount(300)
        self.brief.setMinimumHeight(110)
        layout.addWidget(self.brief, 1)

        self.apply_btn = QtWidgets.QPushButton(tr("AIDomainDock", "MAJ CDC"))
        self.apply_btn.clicked.connect(self._apply)
        layout.addWidget(self.apply_btn)

    def _apply(self):
        data = {k: _safe_float(w.text()) for k, w in self.fields.items()}
        data["Brief"] = self.brief.toPlainText()
        self.apply_callback("Ergonomie", data)

    def load_from_vehicle(self, vehicle):
        data = cdc_store.get_ergonomie_data(vehicle)
        for key, edit in self.fields.items():
            edit.setText(_fmt_mm(data.get(key)))
        self.brief.setPlainText(str(data.get("Brief", "")))


class AIDomainDock(QtWidgets.QDockWidget):
    def __init__(self):
        super().__init__(tr("AIDomainDock", "Assistant IA"), _main_window())
        self.setObjectName(_DOCK_OBJECT_NAME)
        self.setAllowedAreas(QtCore.Qt.RightDockWidgetArea | QtCore.Qt.LeftDockWidgetArea)
        self.setMinimumWidth(560)
        self.active_domain = "Ergonomie"
        self._pending_plan = None
        self.quick_prompts = vehicle_prompt_library.prompt_examples()
        self._build_ui()

    def _build_ui(self):
        root = QtWidgets.QWidget()
        self.setWidget(root)
        root_layout = QtWidgets.QVBoxLayout(root)
        root_layout.setContentsMargins(8, 8, 8, 8)
        root_layout.setSpacing(8)

        self.header = QtWidgets.QLabel(tr("AIDomainDock", "Assistant IA Automotive"))
        self.header.setStyleSheet("font-weight:600; font-size:16px;")
        root_layout.addWidget(self.header)

        self.context = QtWidgets.QLabel("")
        self.context.setWordWrap(True)
        root_layout.addWidget(self.context)

        top = QtWidgets.QWidget()
        top_layout = QtWidgets.QHBoxLayout(top)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.setSpacing(8)
        root_layout.addWidget(top, 1)

        nav_box = QtWidgets.QGroupBox(tr("AIDomainDock", "Domaines"))
        nav_layout = QtWidgets.QVBoxLayout(nav_box)
        nav_layout.setContentsMargins(8, 10, 8, 8)
        nav_layout.setSpacing(6)
        self.domain_buttons = {}
        for name in _DOMAINS:
            btn = QtWidgets.QPushButton(tr("AIDomainDock", name))
            btn.clicked.connect(lambda checked=False, n=name: self.set_domain(n))
            btn.setCheckable(True)
            btn.setMinimumHeight(34)
            nav_layout.addWidget(btn)
            self.domain_buttons[name] = btn
        nav_layout.addStretch(1)
        nav_box.setMinimumWidth(145)
        top_layout.addWidget(nav_box, 0)

        edit_box = QtWidgets.QGroupBox(tr("AIDomainDock", "Zone CDC"))
        edit_layout = QtWidgets.QVBoxLayout(edit_box)
        edit_layout.setContentsMargins(8, 10, 8, 8)
        edit_layout.setSpacing(6)
        self.stack = QtWidgets.QStackedWidget()
        edit_layout.addWidget(self.stack, 1)
        top_layout.addWidget(edit_box, 1)

        self.arch_panel = ArchitecturePanel(self.apply_domain_data)
        self.ergo_panel = ErgonomiePanel(self.apply_domain_data)
        self.diagnostic_panel = PlaceholderPanel("Diagnostic", self.apply_domain_data)
        self.diagnostic_panel.info.setText(
            tr("AIDomainDock", "Diagnostic — lecture seule via AgentBridge (utilisez la zone IA)"))
        self.diagnostic_panel.brief.hide()
        self.diagnostic_panel.apply_btn.hide()
        self.design_panel = PlaceholderPanel("Design", self.apply_domain_data)
        self.surfaces_panel = PlaceholderPanel("Surfaces", self.apply_domain_data)
        self.sim_panel = PlaceholderPanel("Simulation", self.apply_domain_data)
        self.homologation_panel = PlaceholderPanel("Homologation", self.apply_domain_data)
        self.biw_panel = PlaceholderPanel("BIW", self.apply_domain_data)
        self.ouvrants_panel = PlaceholderPanel("Ouvrants", self.apply_domain_data)
        self._panels = {
            "Ergonomie": self.ergo_panel,
            "Diagnostic": self.diagnostic_panel,
            "Architecture": self.arch_panel,
            "Design": self.design_panel,
            "Surfaces": self.surfaces_panel,
            "Simulation": self.sim_panel,
            "Homologation": self.homologation_panel,
            "BIW": self.biw_panel,
            "Ouvrants": self.ouvrants_panel,
        }
        for name in _DOMAINS:
            self.stack.addWidget(self._panels[name])

        self.bottom_box = QtWidgets.QGroupBox(tr("AIDomainDock", "Zone IA"))
        self.bottom_box.setMinimumHeight(430)
        bottom_layout = QtWidgets.QVBoxLayout(self.bottom_box)
        bottom_layout.setContentsMargins(8, 10, 8, 8)
        bottom_layout.setSpacing(8)

        quick_label = QtWidgets.QLabel(tr("AIDomainDock", "Prompts rapides véhicules"))
        quick_label.setStyleSheet("font-weight:600;")
        bottom_layout.addWidget(quick_label)

        quick_row = QtWidgets.QHBoxLayout()
        self.quick_buttons = {}
        for key in ["B", "C", "SUV"]:
            btn = QtWidgets.QPushButton(key)
            btn.setToolTip(self.quick_prompts.get(key, ""))
            btn.clicked.connect(lambda checked=False, k=key: self.inject_quick_prompt(k))
            btn.setMinimumHeight(30)
            quick_row.addWidget(btn)
            self.quick_buttons[key] = btn
        quick_row.addStretch(1)
        bottom_layout.addLayout(quick_row)

        examples = QtWidgets.QLabel(tr(
            "AIDomainDock",
            "Exemples : créer un véhicule catégorie B, catégorie C ou un SUV compact."))
        examples.setWordWrap(True)
        bottom_layout.addWidget(examples)

        prompt_label = QtWidgets.QLabel(tr("AIDomainDock", "Saisie prompt IA"))
        prompt_label.setStyleSheet("font-weight:600;")
        bottom_layout.addWidget(prompt_label)

        provider_row = QtWidgets.QHBoxLayout()
        provider_row.addWidget(QtWidgets.QLabel(tr("AIDomainDock", "Planificateur :")))
        self.provider_combo = QtWidgets.QComboBox()
        self.provider_combo.addItem(tr("AIDomainDock", "Local sécurisé (sans API)"), "local")
        status = agent_runtime_service.provider_status()
        for label, name in ((tr("AIDomainDock", "Claude / Anthropic"), "anthropic"),
                            (tr("AIDomainDock", "DeepSeek"), "deepseek")):
            configured = status.get(name, {}).get("configured", False)
            text = label if configured else tr(
                "AIDomainDock", "{provider} — clé absente", provider=label)
            self.provider_combo.addItem(text, name)
        self.provider_combo.setToolTip(tr(
            "AIDomainDock",
            "Le fournisseur propose uniquement un plan JSON. Dry-run et confirmation humaine restent obligatoires."))
        provider_row.addWidget(self.provider_combo, 1)
        bottom_layout.addLayout(provider_row)

        self.prompt = QtWidgets.QPlainTextEdit()
        self.prompt.setPlaceholderText(tr(
            "AIDomainDock",
            "Décrivez ici le véhicule ou donnez une instruction à l’IA.\nEx. : créer un véhicule catégorie B, 5 portes, usage urbain."))
        self.prompt.setTabChangesFocus(True)
        self.prompt.setMinimumHeight(120)
        self.prompt.setMaximumBlockCount(400)
        bottom_layout.addWidget(self.prompt, 0)

        prompt_buttons = QtWidgets.QHBoxLayout()
        self.send_btn = QtWidgets.QPushButton(tr("AIDomainDock", "Envoyer"))
        self.send_btn.setMinimumHeight(34)
        self.send_btn.clicked.connect(self.handle_prompt)
        self.clear_prompt_btn = QtWidgets.QPushButton(tr("AIDomainDock", "Effacer saisie"))
        self.clear_prompt_btn.clicked.connect(self.prompt.clear)
        self.clear_history_btn = QtWidgets.QPushButton(tr("AIDomainDock", "Effacer historique"))
        prompt_buttons.addWidget(self.send_btn)
        prompt_buttons.addWidget(self.clear_prompt_btn)
        prompt_buttons.addWidget(self.clear_history_btn)
        prompt_buttons.addStretch(1)
        bottom_layout.addLayout(prompt_buttons)

        confirmation_row = QtWidgets.QHBoxLayout()
        self.confirm_plan_btn = QtWidgets.QPushButton(tr("AIDomainDock", "Confirmer et exécuter"))
        self.confirm_plan_btn.clicked.connect(self.confirm_pending_plan)
        self.reject_plan_btn = QtWidgets.QPushButton(tr("AIDomainDock", "Rejeter le plan"))
        self.reject_plan_btn.clicked.connect(self.reject_pending_plan)
        confirmation_row.addWidget(self.confirm_plan_btn)
        confirmation_row.addWidget(self.reject_plan_btn)
        confirmation_row.addStretch(1)
        bottom_layout.addLayout(confirmation_row)
        self._set_confirmation_visible(False)

        history_label = QtWidgets.QLabel(tr("AIDomainDock", "Réponse / historique IA"))
        history_label.setStyleSheet("font-weight:600;")
        bottom_layout.addWidget(history_label)

        self.output = QtWidgets.QPlainTextEdit()
        self.output.setObjectName("AutomotiveAIDomainDockOutput")
        self.output.setReadOnly(True)
        self.output.setPlaceholderText(tr("AIDomainDock", "Historique IA et réponses du domaine actif…"))
        self.output.setMinimumHeight(140)
        bottom_layout.addWidget(self.output, 1)
        self.clear_history_btn.clicked.connect(self.output.clear)

        root_layout.addWidget(self.bottom_box, 0)

        self.refresh_context()
        self.set_domain("Ergonomie")

    def _vehicle(self):
        return cdc_store.get_active_vehicle()

    def refresh_context(self):
        doc = FreeCAD.ActiveDocument
        vehicle = self._vehicle()
        doc_name = doc.Name if doc else "—"
        veh_name = vehicle.Label if vehicle else "—"
        self.context.setText(tr(
            "AIDomainDock",
            "Document : {document} | Véhicule : {vehicle} | Domaine actif : {domain}",
            document=doc_name, vehicle=veh_name,
            domain=tr("AIDomainDock", self.active_domain)))

    def inject_quick_prompt(self, key: str):
        """Injecte un prompt rapide (B / C / SUV) et l'envoie immédiatement."""
        text = self.quick_prompts.get(key, "")
        if not text:
            return
        self.prompt.setPlainText(text)
        self.append_output(tr(
            "AIDomainDock", "[Prompt rapide] {key} → envoi automatique.", key=key))
        self.handle_prompt()

    def set_domain(self, domain_name: str):
        self.active_domain = domain_name if domain_name in self._panels else "Ergonomie"
        for name, btn in self.domain_buttons.items():
            btn.setChecked(name == self.active_domain)
        index = _DOMAINS.index(self.active_domain)
        self.stack.setCurrentIndex(index)
        self.refresh_context()
        panel = self._panels[self.active_domain]
        if hasattr(panel, "load_from_vehicle"):
            panel.load_from_vehicle(self._vehicle())
        self.append_output(tr(
            "AIDomainDock", "[Contexte] Domaine activé : {domain}",
            domain=tr("AIDomainDock", self.active_domain)))

    def append_output(self, text: str):
        output = getattr(self, "output", None)
        if output is None:
            return
        output.appendPlainText(text)

    def refresh_all_panels(self):
        """Recharge Architecture + Ergonomie depuis le véhicule actif."""
        vehicle = self._vehicle()
        if vehicle is None:
            return
        self.arch_panel.load_from_vehicle(vehicle)
        self.ergo_panel.load_from_vehicle(vehicle)
        self.refresh_context()

    def apply_domain_data(self, domain_name: str, data):
        vehicle = self._vehicle()
        if vehicle is None:
            self.append_output(tr("AIDomainDock", "[Erreur] Aucun véhicule actif."))
            return
        if domain_name == "Architecture":
            status = cdc_store.apply_architecture_cdc(vehicle, data)
            self.arch_panel.load_from_vehicle(vehicle)
            self.append_output(f"[Architecture] CDC mis à jour — {status}")
        elif domain_name == "Ergonomie":
            status = cdc_store.apply_ergonomie_cdc(vehicle, data)
            self.ergo_panel.load_from_vehicle(vehicle)
            self.append_output(f"[Ergonomie] {status}")
        else:
            self.append_output(f"[{domain_name}] CDC enregistré en session.")
        self.refresh_context()

    def handle_prompt(self):
        text = self.prompt.toPlainText().strip()
        if not text:
            return
        self.append_output(f"> {text}")
        self.prompt.clear()

        vehicle = self._vehicle()
        if self.active_domain in _SAFE_AGENT_DOMAINS:
            result = agent_runtime_service.propose(
                self.active_domain, text, FreeCAD.ActiveDocument,
                provider_name=self.provider_combo.currentData())
            if not result.get("ok"):
                self.append_output(tr(
                    "AIDomainDock", "[Plan refusé] {error}",
                    error=result.get("error", "Erreur inconnue")))
                self._pending_plan = None
                self._set_confirmation_visible(False)
                return
            self._pending_plan = result["plan"]
            self._display_plan(self._pending_plan)
            self._set_confirmation_visible(
                self._pending_plan.get("status") == "CONFIRMATION_REQUIRED")
            return
        response = ai_service.run_ai_loop(self.active_domain, text, vehicle)

        if response.message:
            self.append_output(response.message)
        if not response.ok:
            self.append_output(f"[Erreur] {response.error}")

        if vehicle is not None:
            if response.data.get("refresh_architecture"):
                self.arch_panel.load_from_vehicle(vehicle)
            if response.data.get("refresh_ergonomie"):
                self.ergo_panel.load_from_vehicle(vehicle)
        self.refresh_context()

    def _display_plan(self, plan):
        self.append_output("[Plan %s] %s" % (plan.get("plan_id"), plan.get("summary")))
        metadata = plan.get("metadata", {})
        if metadata.get("provider"):
            self.append_output(tr(
                "AIDomainDock", "[Fournisseur] {provider} — modèle {model}",
                provider=metadata.get("provider"), model=metadata.get("model", "—")))
        for index, action in enumerate(plan.get("actions", []), 1):
            line = "%d. %s" % (index, action.get("command"))
            if action.get("params"):
                line += " params=%s" % action.get("params")
            if action.get("targets"):
                line += " cibles=%s" % action.get("targets")
            self.append_output(line + " — " + action.get("reason", ""))
        for report in plan.get("dry_runs", []):
            state = "OK" if report.get("ok") else tr("AIDomainDock", "ÉCHEC")
            self.append_output(tr(
                "AIDomainDock", "[Dry-run {state}] {message}",
                state=state, message=report.get("message", "")))
        if plan.get("status") == "CONFIRMATION_REQUIRED":
            self.append_output(tr(
                "AIDomainDock",
                "[Sécurité] Aucune action exécutée. Confirmation humaine requise."))

    def _set_confirmation_visible(self, visible):
        for button_name in ("confirm_plan_btn", "reject_plan_btn"):
            button = getattr(self, button_name, None)
            if button is not None:
                button.setVisible(bool(visible))

    def confirm_pending_plan(self):
        plan = self._pending_plan
        if not plan:
            return
        result = agent_runtime_service.confirm_and_execute(
            plan["plan_id"], plan["digest"], FreeCAD.ActiveDocument)
        if result.get("ok"):
            plan = result["plan"]
            self.append_output(tr(
                "AIDomainDock", "[Exécution {status}] plan {plan_id}",
                status=plan["status"], plan_id=plan["plan_id"]))
            for report in plan.get("executions", []):
                self.append_output("- %s : %s" % (report.get("command"), report.get("message", "")))
        else:
            self.append_output(tr(
                "AIDomainDock", "[Erreur runtime] {error}",
                error=result.get("error", "Erreur inconnue")))
        self._pending_plan = None
        self._set_confirmation_visible(False)
        self.refresh_all_panels()

    def reject_pending_plan(self):
        plan = self._pending_plan
        if not plan:
            return
        result = agent_runtime_service.reject(plan["plan_id"], FreeCAD.ActiveDocument)
        if result.get("ok"):
            self.append_output(tr(
                "AIDomainDock", "[Plan rejeté] {plan_id} — aucune action exécutée.",
                plan_id=plan["plan_id"]))
        else:
            self.append_output(tr(
                "AIDomainDock", "[Erreur runtime] {error}",
                error=result.get("error", "Erreur inconnue")))
        self._pending_plan = None
        self._set_confirmation_visible(False)


def _safe_float(text: str, none_if_empty: bool = False):
    if text is None:
        return None if none_if_empty else 0.0
    txt = str(text).strip().lower().replace("mm", "").replace(",", ".")
    if not txt:
        return None if none_if_empty else 0.0
    try:
        return float(txt)
    except Exception:
        return None if none_if_empty else 0.0


def _fmt_mm(value):
    if value is None:
        return ""
    try:
        return f"{float(value):.3f}".rstrip("0").rstrip(".")
    except Exception:
        return str(value)


def ensure_domain_dock(domain: str = "Ergonomie", show: bool = True):
    mw = _main_window()
    dock = mw.findChild(QtWidgets.QDockWidget, _DOCK_OBJECT_NAME)
    if dock is None:
        dock = AIDomainDock()
        mw.addDockWidget(QtCore.Qt.RightDockWidgetArea, dock)
    dock.set_domain(domain)
    if show:
        dock.show()
        dock.raise_()
    return dock


def toggle_domain_dock(domain: str = "Ergonomie"):
    dock = ensure_domain_dock(domain=domain, show=False)
    new_state = not dock.isVisible()
    dock.setVisible(new_state)
    if new_state:
        dock.set_domain(domain)
        dock.raise_()
    return dock
