# -*- coding: utf-8 -*-
"""Dock Assistant IA Automotive.

Lot 8 :
- introduction d'une vraie rubrique Concept / fiche concept,
- coefficient de compromis,
- ergonomie automatique basée sur la fiche concept,
- suppression du bouton manuel de placement du mannequin,
- placement mannequin automatique si un STEP de référence est connu.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import FreeCAD
import FreeCADGui

try:
    import Part
except Exception:
    Part = None

try:
    from PySide6 import QtCore, QtWidgets, QtGui
except Exception:
    from PySide2 import QtCore, QtWidgets, QtGui

# Ce module est chargé tantôt comme `ui.docks.ai_assistant_dock`, tantôt directement par chemin.
# On force donc la racine du module Automotive dans sys.path, puis on utilise des imports absolus
# simples (`core.*`, `features.*`) pour éviter les erreurs du type `ui.core` ou les imports
# relatifs sans package parent.
_AUTOMOTIVE_ROOT = Path(__file__).resolve().parents[2]
if str(_AUTOMOTIVE_ROOT) not in sys.path:
    sys.path.insert(0, str(_AUTOMOTIVE_ROOT))

from ai.concept_profiles import apply_ergonomic_profile, safe_float
from ai.ergo_profiles import available_profiles, get_ergo_data_root, normalize_profile_name, resolve_profile_assets
from features.obj_vehicle import ensure_vehicle_schema, apply_vehicle_parameters, makeVehicle

PANEL_OBJECT_NAME = 'AutomotiveAIAssistantDock'
PANEL_DOCK_TITLE = 'Assistant IA'

_STYLE_DOCK = (
    'QWidget { background: #0b1220; color: #e5e7eb; }'
    'QLabel { color: #e5e7eb; }'
    'QGroupBox { border: 1px solid #25324a; border-radius: 8px; margin-top: 8px; padding-top: 12px; }'
    'QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: #cbd5e1; }'
)
_STYLE_NAV = (
    'QPushButton {'
    ' text-align:left; background:#111827; color:#cbd5e1; border:1px solid #25324a;'
    ' border-radius:8px; padding:8px 10px; min-height:34px; font-weight:600; }'
    'QPushButton:hover { border-color:#60a5fa; color:#eff6ff; }'
    'QPushButton:checked { background:#172554; border-color:#60a5fa; color:#dbeafe; }'
)
_STYLE_BUTTON = (
    'QPushButton { background:#0f3c78; color:white; border:1px solid #60a5fa; border-radius:8px; padding:8px 12px; }'
    'QPushButton:hover { background:#1553a5; }'
)
_STYLE_CARD = 'QFrame { background: #0b1220; border: 1px solid #25324a; border-radius: 8px; }'
_STYLE_HINT = 'color:#93c5fd; font-size:11px;'
_STYLE_VALUE = 'color:#e2e8f0;'

VEHICLE_PROMPT_PRESETS = {
    'B': {
        'body_style': 'Berline',
        'segment': 'B',
        'params': {
            'overall_length_mm': 4050,
            'wheelbase_mm': 2550,
            'front_overhang_mm': 780,
            'rear_overhang_mm': 720,
            'overall_height_mm': 1480,
            'track_front_mm': 1540,
            'track_rear_mm': 1520,
            'hx_x_mm': 980,
            'hx_y_mm': 360,
            'hx_z_mm': 270,
            'r_point_x_mm': 960,
            'r_point_y_mm': 350,
            'r_point_z_mm': 300,
            'vision_high_mm': 1180,
            'vision_low_mm': 720,
            'compromise': 0.58,
        },
        'profile': 'H50',
        'note': 'Catégorie B urbaine 5 portes',
    },
    'C': {
        'body_style': 'Berline',
        'segment': 'C',
        'params': {
            'overall_length_mm': 4400,
            'wheelbase_mm': 2670,
            'front_overhang_mm': 860,
            'rear_overhang_mm': 870,
            'overall_height_mm': 1450,
            'track_front_mm': 1545,
            'track_rear_mm': 1535,
            'hx_x_mm': 1030,
            'hx_y_mm': 370,
            'hx_z_mm': 280,
            'r_point_x_mm': 1010,
            'r_point_y_mm': 355,
            'r_point_z_mm': 305,
            'vision_high_mm': 1190,
            'vision_low_mm': 725,
            'compromise': 0.55,
        },
        'profile': 'H50',
        'note': 'Catégorie C polyvalente',
    },
    'SUV': {
        'body_style': 'SUV',
        'segment': 'SUV',
        'params': {
            'overall_length_mm': 4450,
            'wheelbase_mm': 2670,
            'front_overhang_mm': 900,
            'rear_overhang_mm': 880,
            'overall_height_mm': 1650,
            'track_front_mm': 1600,
            'track_rear_mm': 1590,
            'hx_x_mm': 1080,
            'hx_y_mm': 390,
            'hx_z_mm': 330,
            'r_point_x_mm': 1060,
            'r_point_y_mm': 370,
            'r_point_z_mm': 345,
            'vision_high_mm': 1280,
            'vision_low_mm': 760,
            'compromise': 0.70,
        },
        'profile': 'H50',
        'note': 'SUV compact',
    },
}

def _detect_vehicle_category(text):
    t = text.lower()
    if 'suv' in t:
        return 'SUV'
    m = re.search(r'cat[ée]gorie\s+([abcde])', t)
    if m:
        return m.group(1).upper()
    if 'citadine' in t:
        return 'B'
    if 'compacte' in t:
        return 'C'
    return None


class AutomotiveAIAssistantPanel(QtWidgets.QWidget):
    SECTION_ORDER = [
        ('concept', 'Concept'),
        ('chassis', 'Châssis'),
        ('ergonomie', 'Ergonomie'),
        ('reglementation', 'Réglementation'),
        ('face_laterale', 'Face latérale'),
        ('face_avant', 'Face avant'),
        ('face_arriere', 'Face arrière'),
        ('vision', 'Vision'),
        ('mannequin', 'Mannequin'),
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName(PANEL_OBJECT_NAME)
        self._pages = {}
        self._section_buttons = {}
        self._updating_ui = False
        self._last_vehicle_key = None
        self._build_ui()
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(1200)
        self._timer.timeout.connect(self.refresh_context)
        self._timer.start()
        self.append_message('system', '🤖 Assistant IA Automotive prêt. La fiche concept pilote maintenant l\'ergonomie automatique.')
        self.set_active_section('concept')
        self.refresh_context(force_summary=True)

    def _build_ui(self):
        self.setStyleSheet(_STYLE_DOCK)
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        title = QtWidgets.QLabel("<h3 style='margin:0'>Assistant IA Automotive</h3>")
        subtitle = QtWidgets.QLabel(
            'Concept à gauche, paramètres détaillés à droite, prompt IA toujours visible en bas.'
        )
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet('color:#94a3b8;')
        root.addWidget(title)
        root.addWidget(subtitle)

        self.context_group = QtWidgets.QGroupBox('Contexte courant')
        ctx = QtWidgets.QGridLayout(self.context_group)
        self.doc_value = QtWidgets.QLabel('—')
        self.zone_value = QtWidgets.QLabel('—')
        self.selection_value = QtWidgets.QLabel('—')
        self.vehicle_value = QtWidgets.QLabel('Aucun véhicule')
        for lbl in (self.doc_value, self.zone_value, self.selection_value, self.vehicle_value):
            lbl.setWordWrap(True)
            lbl.setStyleSheet(_STYLE_VALUE)
        ctx.addWidget(QtWidgets.QLabel('Document :'), 0, 0)
        ctx.addWidget(self.doc_value, 0, 1)
        ctx.addWidget(QtWidgets.QLabel('Zone :'), 0, 2)
        ctx.addWidget(self.zone_value, 0, 3)
        ctx.addWidget(QtWidgets.QLabel('Sélection :'), 1, 0)
        ctx.addWidget(self.selection_value, 1, 1)
        ctx.addWidget(QtWidgets.QLabel('Véhicule :'), 1, 2)
        ctx.addWidget(self.vehicle_value, 1, 3)
        root.addWidget(self.context_group)

        main = QtWidgets.QHBoxLayout()
        main.setSpacing(8)

        nav_group = QtWidgets.QGroupBox('Paramètres')
        nav_group.setMinimumWidth(138)
        nav_group.setMaximumWidth(160)
        nav_layout = QtWidgets.QVBoxLayout(nav_group)
        nav_layout.setContentsMargins(8, 12, 8, 8)
        nav_layout.setSpacing(6)
        self.button_group = QtWidgets.QButtonGroup(self)
        self.button_group.setExclusive(True)
        for idx, (key, label) in enumerate(self.SECTION_ORDER):
            btn = QtWidgets.QPushButton(label)
            btn.setCheckable(True)
            btn.setStyleSheet(_STYLE_NAV)
            btn.clicked.connect(lambda checked=False, k=key: self.set_active_section(k))
            nav_layout.addWidget(btn)
            self.button_group.addButton(btn, idx)
            self._section_buttons[key] = btn
        nav_layout.addStretch(1)
        main.addWidget(nav_group, 0)

        right = QtWidgets.QVBoxLayout()
        self.stack = QtWidgets.QStackedWidget(self)
        right.addWidget(self.stack, 1)
        self._build_pages()
        main.addLayout(right, 1)
        root.addLayout(main, 1)

        hist_group = QtWidgets.QGroupBox('Historique IA')
        hist_layout = QtWidgets.QVBoxLayout(hist_group)
        self.history = QtWidgets.QTextEdit(self)
        self.history.setReadOnly(True)
        self.history.setMinimumHeight(88)
        self.history.setMaximumHeight(120)
        hist_layout.addWidget(self.history)
        root.addWidget(hist_group)

        prompt_group = QtWidgets.QGroupBox('Saisie prompt IA')
        prompt_group.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Minimum)
        prompt_layout = QtWidgets.QVBoxLayout(prompt_group)
        quick_row = QtWidgets.QHBoxLayout()
        quick_row.addWidget(QtWidgets.QLabel('Prompts rapides véhicules :'))
        for key in ('B', 'C', 'SUV'):
            btn = QtWidgets.QPushButton(key)
            btn.setStyleSheet(_STYLE_BUTTON)
            btn.clicked.connect(lambda checked=False, k=key: self._load_quick_prompt(k))
            quick_row.addWidget(btn)
        quick_row.addStretch(1)
        prompt_layout.addLayout(quick_row)

        self.prompt_edit = QtWidgets.QTextEdit(self)
        self.prompt_edit.setPlaceholderText(
            "Décrivez le véhicule ou donnez une instruction à l'IA...\n"
            "Exemples :\n"
            "- Créer un véhicule catégorie B, 5 portes, usage urbain\n"
            "- Créer un SUV compact avec HT 1680 et profil H95\n"
            "- Empattement à 2700"
        )
        self.prompt_edit.setMinimumHeight(96)
        self.prompt_edit.setMaximumHeight(150)
        try:
            shortcut = QtGui.QShortcut(QtGui.QKeySequence('Ctrl+Return'), self.prompt_edit)
            shortcut.activated.connect(self.on_send_prompt)
            shortcut2 = QtGui.QShortcut(QtGui.QKeySequence('Ctrl+Enter'), self.prompt_edit)
            shortcut2.activated.connect(self.on_send_prompt)
        except Exception:
            pass
        prompt_layout.addWidget(self.prompt_edit)

        prompt_bar = QtWidgets.QHBoxLayout()
        send_btn = QtWidgets.QPushButton('Envoyer')
        send_btn.setStyleSheet(_STYLE_BUTTON)
        send_btn.clicked.connect(self.on_send_prompt)
        clear_prompt_btn = QtWidgets.QPushButton('Effacer saisie')
        clear_prompt_btn.clicked.connect(lambda: self.prompt_edit.clear())
        clear_btn = QtWidgets.QPushButton('Effacer historique')
        clear_btn.clicked.connect(self.clear_history)
        prompt_bar.addWidget(send_btn)
        prompt_bar.addWidget(clear_prompt_btn)
        prompt_bar.addWidget(clear_btn)
        prompt_bar.addStretch(1)
        prompt_layout.addLayout(prompt_bar)
        root.addWidget(prompt_group)

        self.status_label = QtWidgets.QLabel('Prêt')
        self.status_label.setStyleSheet('color:#93c5fd;')
        root.addWidget(self.status_label)

    def _build_pages(self):
        self._add_page('concept', self._create_concept_page())
        self._add_page('chassis', self._create_chassis_page())
        self._add_page('ergonomie', self._create_ergonomie_page())
        self._add_page('reglementation', self._create_reglementation_page())
        self._add_page('face_laterale', self._create_face_laterale_page())
        self._add_page('face_avant', self._create_placeholder_page('Face avant', 'La logique métier sera branchée ensuite.'))
        self._add_page('face_arriere', self._create_placeholder_page('Face arrière', 'La logique métier sera branchée ensuite.'))
        self._add_page('vision', self._create_vision_page())
        self._add_page('mannequin', self._create_mannequin_page())

    def _add_page(self, key, widget):
        self._pages[key] = widget
        self.stack.addWidget(widget)

    def _card(self):
        frame = QtWidgets.QFrame(self)
        frame.setStyleSheet(_STYLE_CARD)
        return frame

    def _create_form_row(self, layout, label_text, widget):
        row = QtWidgets.QHBoxLayout()
        label = QtWidgets.QLabel(label_text)
        label.setMinimumWidth(160)
        row.addWidget(label)
        row.addWidget(widget, 1)
        layout.addLayout(row)

    def _value_pair(self, parent_layout, label_text):
        row = QtWidgets.QHBoxLayout()
        lbl = QtWidgets.QLabel(label_text)
        val = QtWidgets.QLabel('—')
        val.setWordWrap(True)
        val.setStyleSheet(_STYLE_VALUE)
        row.addWidget(lbl)
        row.addWidget(val, 1)
        parent_layout.addLayout(row)
        return val

    def _create_concept_page(self):
        page = self._card()
        lay = QtWidgets.QVBoxLayout(page)
        lay.setContentsMargins(10, 10, 10, 10)
        title = QtWidgets.QLabel('<b>Fiche concept</b>')
        hint = QtWidgets.QLabel('Cette fiche pilote la récupération automatique des données ergonomiques.')
        hint.setWordWrap(True)
        hint.setStyleSheet(_STYLE_HINT)
        lay.addWidget(title)
        lay.addWidget(hint)

        self.concept_name_edit = QtWidgets.QLineEdit()
        self.segment_combo = QtWidgets.QComboBox(); self.segment_combo.addItems(['A','B','C','D','E','SUV','MPV','LCV','Sport'])
        self.target_market_edit = QtWidgets.QLineEdit()
        self.driving_combo = QtWidgets.QComboBox(); self.driving_combo.addItems(['Basse', 'Standard', 'Haute'])
        self.population_combo = QtWidgets.QComboBox(); self.population_combo.addItems(['F05', 'H50', 'H95', 'Mixte'])
        self.compromise_spin = QtWidgets.QDoubleSpinBox(); self.compromise_spin.setRange(0.0, 1.0); self.compromise_spin.setSingleStep(0.05); self.compromise_spin.setDecimals(2)
        self.auto_ergo_check = QtWidgets.QCheckBox('Ergonomie automatique')
        self.auto_ergo_check.setChecked(True)
        self.source_value = QtWidgets.QLabel('—'); self.source_value.setWordWrap(True); self.source_value.setStyleSheet(_STYLE_VALUE)

        self._create_form_row(lay, 'Nom concept', self.concept_name_edit)
        self._create_form_row(lay, 'Segment', self.segment_combo)
        self._create_form_row(lay, 'Marché cible', self.target_market_edit)
        self._create_form_row(lay, 'Position de conduite', self.driving_combo)
        self._create_form_row(lay, 'Population cible', self.population_combo)
        self._create_form_row(lay, 'Coefficient compromis', self.compromise_spin)
        self._create_form_row(lay, 'Mode auto', self.auto_ergo_check)
        self._create_form_row(lay, 'Source ergonomie', self.source_value)

        self.concept_status = QtWidgets.QLabel('—')
        self.concept_status.setWordWrap(True)
        self.concept_status.setStyleSheet(_STYLE_HINT)
        lay.addWidget(self.concept_status)

        btns = QtWidgets.QHBoxLayout()
        self.apply_concept_btn = QtWidgets.QPushButton('Appliquer fiche concept')
        self.apply_concept_btn.setStyleSheet(_STYLE_BUTTON)
        self.apply_concept_btn.clicked.connect(self.apply_concept_sheet)
        self.recalc_ergo_btn = QtWidgets.QPushButton('Recalculer ergonomie')
        self.recalc_ergo_btn.clicked.connect(self.recalculate_ergonomics)
        btns.addWidget(self.apply_concept_btn)
        btns.addWidget(self.recalc_ergo_btn)
        lay.addLayout(btns)
        lay.addStretch(1)
        return page

    def _create_chassis_page(self):
        page = self._card(); lay = QtWidgets.QVBoxLayout(page); lay.setContentsMargins(10,10,10,10)
        lay.addWidget(QtWidgets.QLabel('<b>Châssis</b>'))
        self.chassis_arch = self._value_pair(lay, 'Architecture')
        self.chassis_wheels = self._value_pair(lay, 'Roues')
        self.chassis_dims = self._value_pair(lay, 'Dimensions')
        self.chassis_hint = QtWidgets.QLabel('Prompts utiles : empattement à 2900, voie avant à 1620, roues avant en 235/45 R19')
        self.chassis_hint.setWordWrap(True); self.chassis_hint.setStyleSheet(_STYLE_HINT)
        lay.addWidget(self.chassis_hint)
        lay.addStretch(1)
        return page

    def _create_ergonomie_page(self):
        page = self._card(); lay = QtWidgets.QVBoxLayout(page); lay.setContentsMargins(10,10,10,10)
        lay.addWidget(QtWidgets.QLabel('<b>Ergonomie</b>'))
        txt = QtWidgets.QLabel('Références ergonomiques calculées automatiquement depuis la fiche concept.')
        txt.setWordWrap(True); txt.setStyleSheet(_STYLE_HINT)
        lay.addWidget(txt)
        self.ergo_hx_value = self._value_pair(lay, 'Hx')
        self.ergo_profile_value = self._value_pair(lay, 'Profil actif')
        self.ergo_compression_value = self._value_pair(lay, "Plan d'enfoncement")
        self.ergo_plane_value = self._value_pair(lay, 'Plan Y @ Hx')
        self.ergo_aa_value = self._value_pair(lay, 'AA10 / AA22 / AA20')
        self.ergo_structure_value = self._value_pair(lay, 'Structure')
        self.ergo_source_value = self._value_pair(lay, 'Source')
        self.ergo_mannequin_value = self._value_pair(lay, 'Mannequin')
        self.ergo_eye_refs_value = self._value_pair(lay, 'Yeux F05/H50/H95')
        self.ergo_hint = QtWidgets.QLabel('AA22 est tracée à 12.5° et AA20 à 25° depuis la verticale AA10, dans le plan Y passant par Hx.')
        self.ergo_hint.setWordWrap(True); self.ergo_hint.setStyleSheet(_STYLE_HINT)
        lay.addWidget(self.ergo_hint)
        btns = QtWidgets.QHBoxLayout()
        self.ergo_init_btn = QtWidgets.QPushButton('Initialiser ergonomie')
        self.ergo_init_btn.setStyleSheet(_STYLE_BUTTON)
        self.ergo_init_btn.clicked.connect(self.initialize_ergonomics)
        self.ergo_recalc_btn = QtWidgets.QPushButton('Recalcul auto')
        self.ergo_recalc_btn.clicked.connect(self.recalculate_ergonomics)
        self.ergo_sync_assets_btn = QtWidgets.QPushButton('Synchroniser ergo_data')
        self.ergo_sync_assets_btn.clicked.connect(self.synchronize_ergo_assets)
        btns.addWidget(self.ergo_init_btn)
        btns.addWidget(self.ergo_recalc_btn)
        btns.addWidget(self.ergo_sync_assets_btn)
        lay.addLayout(btns)
        lay.addStretch(1)
        return page

    def _create_reglementation_page(self):
        page = self._card(); lay = QtWidgets.QVBoxLayout(page); lay.setContentsMargins(10,10,10,10)
        lay.addWidget(QtWidgets.QLabel('<b>Réglementation</b>'))
        self.reg_r_value = self._value_pair(lay, 'Point R')
        self.reg_vision_value = self._value_pair(lay, 'Vision')
        self.reg_market_value = self._value_pair(lay, 'Marché / cible')
        self.reg_hint = QtWidgets.QLabel('Cette rubrique recevra les paramètres d\'homologation détaillés ensuite.')
        self.reg_hint.setWordWrap(True); self.reg_hint.setStyleSheet(_STYLE_HINT)
        lay.addWidget(self.reg_hint)
        lay.addStretch(1)
        return page

    def _create_face_laterale_page(self):
        page = self._card(); lay = QtWidgets.QVBoxLayout(page); lay.setContentsMargins(10,10,10,10)
        lay.addWidget(QtWidgets.QLabel('<b>Face latérale</b>'))
        self.side_state_value = self._value_pair(lay, 'Structure')
        self.side_counts_value = self._value_pair(lay, 'Contenu')
        hint = QtWidgets.QLabel('Prompts utiles : initialise la face latérale, crée un sketch face latérale')
        hint.setWordWrap(True); hint.setStyleSheet(_STYLE_HINT); lay.addWidget(hint)
        btns = QtWidgets.QHBoxLayout()
        b1 = QtWidgets.QPushButton('Initialiser face latérale'); b1.setStyleSheet(_STYLE_BUTTON); b1.clicked.connect(self._run_side_init)
        b2 = QtWidgets.QPushButton('Nouveau sketch'); b2.clicked.connect(self._run_side_sketch)
        btns.addWidget(b1); btns.addWidget(b2)
        lay.addLayout(btns)
        lay.addStretch(1)
        return page

    def _create_vision_page(self):
        page = self._card(); lay = QtWidgets.QVBoxLayout(page); lay.setContentsMargins(10,10,10,10)
        lay.addWidget(QtWidgets.QLabel('<b>Vision</b>'))
        self.vision_high_value = self._value_pair(lay, 'Vision haute')
        self.vision_low_value = self._value_pair(lay, 'Vision basse')
        hint = QtWidgets.QLabel('Prompts utiles : vision haute à 1180, vision basse à 720')
        hint.setWordWrap(True); hint.setStyleSheet(_STYLE_HINT); lay.addWidget(hint)
        lay.addStretch(1)
        return page

    def _create_mannequin_page(self):
        page = self._card(); lay = QtWidgets.QVBoxLayout(page); lay.setContentsMargins(10,10,10,10)
        lay.addWidget(QtWidgets.QLabel('<b>Mannequins & repères yeux</b>'))
        hint = QtWidgets.QLabel("On utilise pour l'instant le mannequin H50, le mannequin H95 prestation lorsqu'il est disponible, et les points oeil des trois profils.")
        hint.setWordWrap(True); hint.setStyleSheet(_STYLE_HINT); lay.addWidget(hint)
        self.mannequin_profile_combo = QtWidgets.QComboBox(); self.mannequin_profile_combo.addItems(available_profiles())
        self.mannequin_auto_assets_check = QtWidgets.QCheckBox('Chargement automatique ergo_data')
        self.mannequin_auto_assets_check.setChecked(True)
        self._create_form_row(lay, 'Profil actif', self.mannequin_profile_combo)
        self._create_form_row(lay, 'Mode auto', self.mannequin_auto_assets_check)
        self.mannequin_state_value = self._value_pair(lay, 'Mannequin')
        self.mannequin_refs_value = self._value_pair(lay, 'Références yeux')
        self.mannequin_volumes_value = self._value_pair(lay, 'Volumes')
        self.mannequin_path_value = self._value_pair(lay, 'Racine ergo_data')
        self.mannequin_note_value = self._value_pair(lay, 'Note profil')
        btns = QtWidgets.QHBoxLayout()
        self.mannequin_apply_profile_btn = QtWidgets.QPushButton('Appliquer profil')
        self.mannequin_apply_profile_btn.setStyleSheet(_STYLE_BUTTON)
        self.mannequin_apply_profile_btn.clicked.connect(self.apply_mannequin_profile)
        self.mannequin_sync_assets_btn = QtWidgets.QPushButton('Synchroniser assets')
        self.mannequin_sync_assets_btn.clicked.connect(self.synchronize_ergo_assets)
        btns.addWidget(self.mannequin_apply_profile_btn)
        btns.addWidget(self.mannequin_sync_assets_btn)
        lay.addLayout(btns)
        lay.addStretch(1)
        return page

    def _create_placeholder_page(self, title, text):
        page = self._card(); lay = QtWidgets.QVBoxLayout(page); lay.setContentsMargins(10,10,10,10)
        lay.addWidget(QtWidgets.QLabel(f'<b>{title}</b>'))
        hint = QtWidgets.QLabel(text); hint.setWordWrap(True); hint.setStyleSheet(_STYLE_HINT)
        lay.addWidget(hint); lay.addStretch(1)
        return page

    def set_status(self, text):
        self.status_label.setText(text)

    def append_message(self, role, text):
        colors = {'user': '#bfdbfe', 'assistant': '#e2e8f0', 'system': '#93c5fd', 'error': '#fda4af'}
        color = colors.get(role, '#e2e8f0')
        self.history.append(f"<span style='color:{color}'><b>{role}</b> — {text}</span>")

    def clear_history(self):
        self.history.clear()

    def set_active_section(self, key):
        btn = self._section_buttons.get(key)
        if btn is not None:
            btn.setChecked(True)
        widget = self._pages.get(key)
        if widget is not None:
            self.stack.setCurrentWidget(widget)

    def _active_doc(self):
        return FreeCAD.ActiveDocument

    def _selection_names(self):
        if not FreeCAD.GuiUp:
            return []
        try:
            sel = FreeCADGui.Selection.getSelection()
        except Exception:
            return []
        names = []
        for obj in sel:
            try:
                names.append(obj.Label or obj.Name)
            except Exception:
                pass
        return names

    def _find_active_vehicle(self):
        doc = self._active_doc()
        if doc is None:
            return None
        if FreeCAD.GuiUp:
            try:
                for obj in FreeCADGui.Selection.getSelection():
                    if getattr(obj, 'AutomotiveType', '') == 'Vehicle':
                        return ensure_vehicle_schema(obj)
                for obj in FreeCADGui.Selection.getSelection():
                    if hasattr(obj, 'InList'):
                        for parent in getattr(obj, 'InList', []) or []:
                            if getattr(parent, 'AutomotiveType', '') == 'Vehicle':
                                return ensure_vehicle_schema(parent)
            except Exception:
                pass
        for obj in getattr(doc, 'Objects', []):
            if getattr(obj, 'AutomotiveType', '') == 'Vehicle':
                return ensure_vehicle_schema(obj)
        return None

    def _vehicle_base_name(self, vehicle):
        if vehicle is None:
            return 'Vehicle'
        return getattr(vehicle, 'Name', 'Vehicle') or 'Vehicle'

    def _ensure_group(self, doc, name, label=None, parent=None):
        obj = doc.getObject(name)
        if obj is None:
            obj = doc.addObject('App::DocumentObjectGroup', name)
        if label:
            obj.Label = label
        if parent is not None and hasattr(parent, 'addObject'):
            if obj not in list(parent.Group):
                parent.addObject(obj)
        return obj

    def _ensure_part_feature(self, doc, name, label, shape, parent=None, color=None, transparency=None, line_width=None):
        obj = doc.getObject(name)
        if obj is None:
            obj = doc.addObject('Part::Feature', name)
        obj.Label = label
        obj.Shape = shape
        if parent is not None and hasattr(parent, 'addObject'):
            if obj not in list(parent.Group):
                parent.addObject(obj)
        if FreeCAD.GuiUp and hasattr(obj, 'ViewObject'):
            try:
                if color is not None:
                    obj.ViewObject.ShapeColor = color
                    obj.ViewObject.LineColor = color
                if transparency is not None:
                    obj.ViewObject.Transparency = transparency
                if line_width is not None:
                    obj.ViewObject.LineWidth = line_width
            except Exception:
                pass
        return obj

    def _ensure_vehicle_context_groups(self, doc, vehicle):
        base = self._vehicle_base_name(vehicle)
        ctx = self._ensure_group(doc, f'{base}_Construction', f'{vehicle.Label if vehicle else base} - Construction')
        if vehicle is not None and hasattr(ctx, 'addObject'):
            pass
        return ctx

    def _ergo_names(self, vehicle=None):
        base = self._vehicle_base_name(vehicle)
        return {
            'context': f'{base}_Construction',
            'root': f'{base}_Ergonomie',
            'params': f'{base}_ERGO_Parametres',
            'points': f'{base}_ERGO_PointsDeReference',
            'planes': f'{base}_ERGO_Plans',
            'mannequins': f'{base}_ERGO_Mannequins',
            'volumes': f'{base}_ERGO_VolumesAlloues',
            'vision': f'{base}_ERGO_Vision',
            'hx': f'{base}_ERGO_Hx',
            'rpoint': f'{base}_ERGO_PointR',
            'compression': f'{base}_ERGO_PlanEnfoncement',
            'vision_high': f'{base}_ERGO_VisionHaute',
            'vision_low': f'{base}_ERGO_VisionBasse',
            'mannequin': f'{base}_ERGO_Mannequin',
        }

    def _side_names(self, vehicle=None):
        base = self._vehicle_base_name(vehicle)
        return {
            'context': f'{base}_Construction',
            'root': f'{base}_FaceLaterale',
            'params': f'{base}_FL_Parametres',
            'planes': f'{base}_FL_Plans',
            'refs': f'{base}_FL_Reperes',
            'sketches': f'{base}_FL_Sketches',
            'lines': f'{base}_FL_LignesCaracteristiques',
            'construct': f'{base}_FL_Constructions',
            'results': f'{base}_FL_Resultats',
            'main_plane': f'{base}_FL_PlanPrincipal',
        }

    def _ensure_ergo_groups(self, doc, vehicle=None):
        ctx = self._ensure_vehicle_context_groups(doc, vehicle)
        names = self._ergo_names(vehicle)
        ergo = self._ensure_group(doc, names['root'], 'Ergonomie', ctx)
        params = self._ensure_group(doc, names['params'], 'Paramètres', ergo)
        points = self._ensure_group(doc, names['points'], 'Points de référence', ergo)
        planes = self._ensure_group(doc, names['planes'], 'Plans', ergo)
        mannequins = self._ensure_group(doc, names['mannequins'], 'Mannequins', ergo)
        volumes = self._ensure_group(doc, names['volumes'], 'Volumes alloués', ergo)
        vision = self._ensure_group(doc, names['vision'], 'Vision', ergo)
        profile_groups = {}
        for profile in available_profiles():
            profile_groups[profile] = {
                'mannequin_group': self._ensure_group(doc, f"{names['mannequins']}_{profile}", profile, mannequins),
                'volume_group': self._ensure_group(doc, f"{names['volumes']}_{profile}", profile, volumes),
            }
        return {'context': ctx, 'ergo': ergo, 'params': params, 'points': points, 'planes': planes, 'mannequins': mannequins, 'volumes': volumes, 'vision': vision, 'profile_groups': profile_groups, 'names': names}

    def _vehicle_point_vector(self, vehicle, x_attr, y_attr, z_attr, default=(0.0,0.0,0.0)):
        return FreeCAD.Vector(
            safe_float(getattr(vehicle, x_attr, default[0]), default[0]),
            safe_float(getattr(vehicle, y_attr, default[1]), default[1]),
            safe_float(getattr(vehicle, z_attr, default[2]), default[2]),
        )

    def _slug(self, text):
        return re.sub(r'[^A-Za-z0-9_]+', '_', str(text or '').strip()).strip('_') or 'Item'

    def _selected_profile(self, vehicle=None):
        if vehicle is not None:
            try:
                profile = normalize_profile_name(getattr(vehicle, 'ActiveMannequinProfile', 'H50'))
                if profile:
                    return profile
            except Exception:
                pass
            try:
                profile = normalize_profile_name(getattr(vehicle, 'TargetPopulation', 'H50'))
                if profile in available_profiles():
                    return profile
            except Exception:
                pass
        return 'H50'

    def _resolve_ergo_assets(self, vehicle=None):
        profile = self._selected_profile(vehicle)
        return resolve_profile_assets(profile)

    def _ensure_profile_subgroup(self, parent, base_name, label):
        doc = self._active_doc()
        if doc is None or parent is None:
            return None
        return self._ensure_group(doc, base_name, label, parent)

    def _clear_profile_children(self, group, prefix):
        if group is None:
            return
        doc = self._active_doc()
        if doc is None:
            return
        for child in list(getattr(group, 'Group', []) or []):
            name = getattr(child, 'Name', '')
            if name.startswith(prefix):
                try:
                    doc.removeObject(name)
                except Exception:
                    pass

    def _vehicle_dimensions(self, vehicle=None):
        if vehicle is None:
            return {
                'wheelbase': 2700.0, 'track_front': 1540.0, 'track_rear': 1520.0,
                'overall_length': 4482.0, 'overall_width': 1850.0, 'overall_height': 1390.0,
                'front_overhang': 900.0, 'rear_overhang': 882.0,
            }
        return {
            'wheelbase': safe_float(getattr(vehicle, 'Wheelbase', 2700.0), 2700.0),
            'track_front': safe_float(getattr(vehicle, 'TrackFront', 1540.0), 1540.0),
            'track_rear': safe_float(getattr(vehicle, 'TrackRear', 1520.0), 1520.0),
            'overall_length': safe_float(getattr(vehicle, 'OverallLength', 4482.0), 4482.0),
            'overall_width': safe_float(getattr(vehicle, 'OverallWidth', 1850.0), 1850.0),
            'overall_height': safe_float(getattr(vehicle, 'OverallHeight', 1390.0), 1390.0),
            'front_overhang': safe_float(getattr(vehicle, 'FrontOverhang', 900.0), 900.0),
            'rear_overhang': safe_float(getattr(vehicle, 'RearOverhang', 882.0), 882.0),
        }

    def _build_ergo_reference_shapes(self, vehicle=None):
        dims = self._vehicle_dimensions(vehicle)
        x_min = -dims['rear_overhang'] - 140.0
        x_max = dims['wheelbase'] + dims['front_overhang'] + 140.0
        hx = self._vehicle_point_vector(vehicle, 'HxX', 'HxY', 'HxZ', (1000.0, 400.0, 280.0))
        r_point = self._vehicle_point_vector(vehicle, 'RPointX', 'RPointY', 'RPointZ', (980.0, 350.0, 300.0))
        vision_high = safe_float(getattr(vehicle, 'VisionHigh', 1180.0), 1180.0)
        vision_low = safe_float(getattr(vehicle, 'VisionLow', 720.0), 720.0)
        compression_z = safe_float(getattr(vehicle, 'CompressionPlaneZ', 120.0), 120.0)
        plane_length = dims['overall_length'] + 280.0
        plane_width = dims['overall_width'] + 300.0
        plane_origin = FreeCAD.Vector(-dims['rear_overhang'] - 140.0, -plane_width / 2.0, compression_z)
        return {
            'hx': Part.Vertex(hx),
            'rpoint': Part.Vertex(r_point),
            'compression': Part.makePlane(plane_length, plane_width, plane_origin, FreeCAD.Vector(0, 0, 1)),
            'vision_high': Part.makeLine(FreeCAD.Vector(x_min, 0, vision_high), FreeCAD.Vector(x_max, 0, vision_high)),
            'vision_low': Part.makeLine(FreeCAD.Vector(x_min, 0, vision_low), FreeCAD.Vector(x_max, 0, vision_low)),
        }

    def initialize_ergonomics(self):
        doc = self._active_doc()
        vehicle = self._find_active_vehicle()
        if Part is None or doc is None or vehicle is None:
            self.append_message('error', 'Impossible d\'initialiser l\'ergonomie.')
            return
        groups = self._ensure_ergo_groups(doc, vehicle)
        names = groups['names']
        shapes = self._build_ergo_reference_shapes(vehicle)
        self._ensure_part_feature(doc, names['hx'], 'Point Hx', shapes['hx'], parent=groups['points'], color=(0.95, 0.55, 0.10), line_width=5)
        self._ensure_part_feature(doc, names['rpoint'], 'Point R', shapes['rpoint'], parent=groups['points'], color=(0.75, 0.20, 0.95), line_width=5)
        self._ensure_part_feature(doc, names['compression'], 'Plan d\'enfoncement', shapes['compression'], parent=groups['planes'], color=(0.20, 0.75, 0.95), transparency=88)
        self._ensure_part_feature(doc, names['vision_high'], 'Vision haute', shapes['vision_high'], parent=groups['vision'], color=(0.95, 0.85, 0.20), line_width=3)
        self._ensure_part_feature(doc, names['vision_low'], 'Vision basse', shapes['vision_low'], parent=groups['vision'], color=(0.95, 0.45, 0.20), line_width=3)
        doc.recompute()
        if bool(getattr(vehicle, 'AutoLoadErgoAssets', True)):
            try:
                self.synchronize_ergo_assets()
            except Exception as exc:
                self.append_message('error', f'Impossible de synchroniser ergo_data: {exc}')
        self.set_status('Structure Ergonomie initialisée')

    def _read_step_shape(self, path):
        if not path or not os.path.exists(path):
            raise FileNotFoundError(f'Fichier STEP introuvable: {path}')
        shape = Part.read(path)
        if shape.isNull():
            raise RuntimeError('Lecture STEP vide ou échouée')
        return shape

    def _auto_place_mannequin(self, vehicle, doc=None):
        if Part is None or vehicle is None:
            return 'indisponible'
        step_path = str(getattr(vehicle, 'MannequinStepPath', '') or '').strip()
        if not step_path or not os.path.exists(step_path):
            assets = self._resolve_ergo_assets(vehicle)
            mannequin_path = assets.get('mannequin_path')
            if mannequin_path is None or not Path(mannequin_path).exists():
                try:
                    vehicle.MannequinStatus = f"{assets.get('profile', 'H50')} sans STEP mannequin"
                except Exception:
                    pass
                return vehicle.MannequinStatus
            step_path = str(mannequin_path)
        if doc is None:
            doc = self._active_doc()
        if doc is None:
            return 'document manquant'
        groups = self._ensure_ergo_groups(doc, vehicle)
        names = groups['names']
        try:
            raw_shape = self._read_step_shape(step_path)
            hx = self._vehicle_point_vector(vehicle, 'HxX', 'HxY', 'HxZ', (1000.0, 400.0, 280.0))
            moved = raw_shape.copy(); moved.translate(hx)
            mannequin = self._ensure_part_feature(doc, names['mannequin'], 'Mannequin @ Hx', moved, parent=groups['mannequins'], color=(0.95,0.55,0.10), transparency=40, line_width=2)
            mannequin.Label = 'Mannequin @ Hx'
            doc.recompute()
            status = f"placé ({Path(step_path).name})"
            vehicle.MannequinStatus = status
            return status
        except Exception as exc:
            status = f'erreur: {exc}'
            try:
                vehicle.MannequinStatus = status
            except Exception:
                pass
            return status

    def synchronize_ergo_assets(self):
        vehicle = self._find_active_vehicle()
        doc = self._active_doc()
        if vehicle is None or doc is None or Part is None:
            self.append_message('error', 'Impossible de synchroniser ergo_data sans véhicule actif.')
            return
        ensure_vehicle_schema(vehicle)
        assets = self._resolve_ergo_assets(vehicle)
        groups = self._ensure_ergo_groups(doc, vehicle)
        profile = assets['profile']
        profile_groups = groups['profile_groups'].get(profile, {})
        hx = self._vehicle_point_vector(vehicle, 'HxX', 'HxY', 'HxZ', (1000.0, 400.0, 280.0))

        mannequin_path = str(getattr(vehicle, 'MannequinStepPath', '') or '').strip()
        mannequin_file = Path(mannequin_path) if mannequin_path else assets.get('mannequin_path')
        mannequin_status = 'mannequin absent'
        if mannequin_file and Path(mannequin_file).exists():
            raw_shape = self._read_step_shape(str(mannequin_file))
            moved = raw_shape.copy(); moved.translate(hx)
            mg = profile_groups.get('mannequin_group')
            if mg is not None:
                self._clear_profile_children(mg, f"{self._vehicle_base_name(vehicle)}_ERGO_MQ_{profile}")
                self._ensure_part_feature(
                    doc,
                    f"{self._vehicle_base_name(vehicle)}_ERGO_MQ_{profile}",
                    f"Mannequin {profile} @ Hx",
                    moved,
                    parent=mg,
                    color=(0.95,0.55,0.10),
                    transparency=40,
                    line_width=2,
                )
            mannequin_status = f"{profile} chargé ({Path(mannequin_file).name})"
        elif assets.get('mannequin_path') is None:
            mannequin_status = f"{profile} sans STEP mannequin"

        eye_loaded = []
        for pcode in available_profiles():
            p_assets = resolve_profile_assets(pcode, root=get_ergo_data_root())
            ref_path = p_assets.get('references', {}).get('eye_point')
            if ref_path is None or not Path(ref_path).exists():
                continue
            raw_shape = self._read_step_shape(str(ref_path))
            moved = raw_shape.copy(); moved.translate(hx)
            self._ensure_part_feature(
                doc,
                f"{self._vehicle_base_name(vehicle)}_ERGO_EYE_{pcode}",
                f"{pcode} - Point oeil",
                moved,
                parent=groups['points'],
                color=(0.55, 0.85, 0.95),
                transparency=20,
                line_width=2,
            )
            eye_loaded.append(pcode)

        vehicle.MannequinStatus = mannequin_status
        vehicle.AllocatedVolumesStatus = "non utilisés pour l'instant"
        vehicle.MannequinAssetSource = assets.get('summary', '')
        doc.recompute()
        self.append_message('assistant', f"Actifs ergo_data synchronisés — {assets.get('summary', '')}. Yeux chargés: {', '.join(eye_loaded) if eye_loaded else 'aucun'}.")
        self.set_status(f"ergo_data synchronisé — {profile}")
        self.refresh_context(force_summary=True)

    def apply_mannequin_profile(self):
        vehicle = self._find_active_vehicle()
        if vehicle is None:
            self.append_message('error', 'Aucun véhicule actif pour appliquer le profil mannequin.')
            return
        ensure_vehicle_schema(vehicle)
        vehicle.ActiveMannequinProfile = normalize_profile_name(self.mannequin_profile_combo.currentText())
        vehicle.AutoLoadErgoAssets = bool(self.mannequin_auto_assets_check.isChecked())
        self.append_message('assistant', f"Profil mannequin actif fixé à {vehicle.ActiveMannequinProfile}.")
        self.synchronize_ergo_assets()

    def recalculate_ergonomics(self):
        vehicle = self._find_active_vehicle()
        doc = self._active_doc()
        if vehicle is None:
            self.append_message('error', 'Aucun véhicule actif pour recalculer l\'ergonomie.')
            return
        ensure_vehicle_schema(vehicle)
        profile = apply_ergonomic_profile(vehicle)
        if bool(getattr(vehicle, 'AutoLoadErgoAssets', True)):
            pop = normalize_profile_name(getattr(vehicle, 'TargetPopulation', 'H50'))
            if pop in available_profiles():
                vehicle.ActiveMannequinProfile = pop
        self.initialize_ergonomics()
        mannequin_status = str(getattr(vehicle, 'MannequinStatus', 'non placé'))
        if doc is not None:
            doc.recompute()
        self.append_message('assistant', f"Ergonomie recalculée automatiquement depuis {profile['source']}.")
        self.set_status(f"Ergonomie recalculée — mannequin {mannequin_status}")
        self.refresh_context(force_summary=True)

    def apply_concept_sheet(self):
        vehicle = self._find_active_vehicle()
        if vehicle is None:
            self.append_message('error', 'Aucun véhicule actif pour appliquer la fiche concept.')
            return
        ensure_vehicle_schema(vehicle)
        try:
            self._updating_ui = True
            vehicle.ConceptName = self.concept_name_edit.text().strip() or 'Concept V1'
            vehicle.VehicleSegment = self.segment_combo.currentText()
            vehicle.TargetMarket = self.target_market_edit.text().strip() or 'Europe'
            vehicle.DrivingPosition = self.driving_combo.currentText()
            vehicle.TargetPopulation = self.population_combo.currentText()
            vehicle.CompromiseCoefficient = float(self.compromise_spin.value())
            vehicle.AutoErgonomics = bool(self.auto_ergo_check.isChecked())
            if bool(getattr(vehicle, 'AutoLoadErgoAssets', True)):
                pop = normalize_profile_name(vehicle.TargetPopulation)
                if pop in available_profiles():
                    vehicle.ActiveMannequinProfile = pop
        finally:
            self._updating_ui = False
        self.append_message('assistant', 'Fiche concept appliquée au véhicule actif.')
        if bool(getattr(vehicle, 'AutoErgonomics', True)):
            self.recalculate_ergonomics()
        else:
            self.refresh_context(force_summary=True)

    def _run_command(self, cmd_name):
        try:
            FreeCADGui.runCommand(cmd_name, 0)
            return True
        except Exception as exc:
            self.append_message('error', f'Commande {cmd_name} indisponible: {exc}')
            return False

    def _run_side_init(self):
        ok = self._run_command('Automotive_Side_Init') or self._run_command('Automotive_FaceLaterale_Init')
        if ok:
            self.set_status('Structure face latérale initialisée')
            self.refresh_context(force_summary=True)

    def _run_side_sketch(self):
        ok = self._run_command('Automotive_Side_Sketch_New') or self._run_command('Automotive_FaceLaterale_NewSketch')
        if ok:
            self.set_status('Sketch face latérale créé')
            self.refresh_context(force_summary=True)

    def _zone_text(self):
        try:
            import AutomotiveCommands
            return AutomotiveCommands.zone_label(AutomotiveCommands.get_active_zone())
        except Exception:
            return '—'

    def _format_wheels(self, vehicle):
        return f"AV {int(vehicle.FrontTireWidth)}/{int(vehicle.FrontAspectRatio)} R{float(vehicle.FrontRimDiameter):.0f} · AR {int(vehicle.RearTireWidth)}/{int(vehicle.RearAspectRatio)} R{float(vehicle.RearRimDiameter):.0f}"

    def _format_dims(self, vehicle):
        return f"L {safe_float(vehicle.OverallLength):.0f} · l {safe_float(vehicle.OverallWidth):.0f} · h {safe_float(vehicle.OverallHeight):.0f} mm"

    def _format_side_summary(self, doc, vehicle):
        names = self._side_names(vehicle)
        root = doc.getObject(names['root']) if doc else None
        state = 'Structure prête' if root else 'Structure absente'
        counts = []
        for key, label in (('planes', 'plan(s)'), ('refs', 'repère(s)'), ('sketches', 'sketch(es)'), ('lines', 'ligne(s)')):
            group = doc.getObject(names[key]) if doc else None
            count = len(getattr(group, 'Group', []) or []) if group else 0
            counts.append(f'{count} {label}')
        return state, ' · '.join(counts)

    def _format_ergo_structure(self, doc, vehicle):
        names = self._ergo_names(vehicle)
        root = doc.getObject(names['root']) if doc else None
        return 'Structure prête' if root else 'Structure absente'

    def refresh_context(self, force_summary=False):
        doc = self._active_doc()
        vehicle = self._find_active_vehicle()
        self.doc_value.setText(doc.Label if doc else '—')
        self.zone_value.setText(self._zone_text())
        sel = self._selection_names()
        self.selection_value.setText(', '.join(sel) if sel else 'Aucune sélection')
        self.vehicle_value.setText((vehicle.Label or vehicle.Name) if vehicle else 'Aucun véhicule')
        if vehicle is None:
            return
        ensure_vehicle_schema(vehicle)
        vehicle_name = (vehicle.Label or vehicle.Name)
        key = (vehicle_name, safe_float(vehicle.Wheelbase), safe_float(vehicle.HxZ), float(getattr(vehicle, 'CompromiseCoefficient', 0.5)))
        if (not force_summary) and key == self._last_vehicle_key:
            return
        self._last_vehicle_key = key

        self._updating_ui = True
        try:
            self.concept_name_edit.setText(str(getattr(vehicle, 'ConceptName', 'Concept V1')))
            self._set_combo_text(self.segment_combo, str(getattr(vehicle, 'VehicleSegment', 'C')))
            self.target_market_edit.setText(str(getattr(vehicle, 'TargetMarket', 'Europe')))
            self._set_combo_text(self.driving_combo, str(getattr(vehicle, 'DrivingPosition', 'Standard')))
            self._set_combo_text(self.population_combo, str(getattr(vehicle, 'TargetPopulation', 'H50')))
            self.compromise_spin.setValue(float(getattr(vehicle, 'CompromiseCoefficient', 0.5)))
            self.auto_ergo_check.setChecked(bool(getattr(vehicle, 'AutoErgonomics', True)))
        finally:
            self._updating_ui = False

        self.source_value.setText(str(getattr(vehicle, 'ErgonomicsSource', '—')))
        self.concept_status.setText(
            f"Carrosserie {vehicle.BodyStyle} · marché {getattr(vehicle, 'TargetMarket', 'Europe')} · compromis {float(getattr(vehicle, 'CompromiseCoefficient', 0.5)):.2f}"
        )
        self.chassis_arch.setText(
            f"Empattement {safe_float(vehicle.Wheelbase):.0f} mm · Voie AV {safe_float(vehicle.TrackFront):.0f} mm · "
            f"Voie AR {safe_float(vehicle.TrackRear):.0f} mm · Assiette {float(getattr(vehicle, 'Assiette', 0.0)):.2f}°"
        )
        self.chassis_wheels.setText(self._format_wheels(vehicle))
        self.chassis_dims.setText(self._format_dims(vehicle))

        self.ergo_hx_value.setText(
            f"({safe_float(vehicle.HxX):.0f}, {safe_float(vehicle.HxY):.0f}, {safe_float(vehicle.HxZ):.0f}) mm"
        )
        self.ergo_profile_value.setText(str(getattr(vehicle, 'ActiveMannequinProfile', self._selected_profile(vehicle))))
        self.ergo_compression_value.setText(f"Z = {safe_float(vehicle.CompressionPlaneZ):.0f} mm")
        self.ergo_plane_value.setText(f"Y = {safe_float(vehicle.HxY):.0f} mm")
        self.ergo_aa_value.setText(
            f"AA10 {safe_float(vehicle.AA10):.0f} · AA22 {safe_float(vehicle.AA22):.0f} · AA20 {safe_float(vehicle.AA20):.0f} mm"
        )
        self.ergo_structure_value.setText(self._format_ergo_structure(doc, vehicle))
        self.ergo_source_value.setText(str(getattr(vehicle, 'ErgonomicsSource', '—')))
        self.ergo_mannequin_value.setText(str(getattr(vehicle, 'MannequinStatus', 'non placé')))
        self.ergo_eye_refs_value.setText(self._format_eye_refs())

        self.reg_r_value.setText(
            f"({safe_float(vehicle.RPointX):.0f}, {safe_float(vehicle.RPointY):.0f}, {safe_float(vehicle.RPointZ):.0f}) mm"
        )
        self.reg_vision_value.setText(
            f"haute {safe_float(vehicle.VisionHigh):.0f} mm · basse {safe_float(vehicle.VisionLow):.0f} mm"
        )
        self.reg_market_value.setText(str(getattr(vehicle, 'TargetMarket', 'Europe')))

        side_state, side_counts = self._format_side_summary(doc, vehicle)
        self.side_state_value.setText(side_state)
        self.side_counts_value.setText(side_counts)

        self.vision_high_value.setText(f"{safe_float(vehicle.VisionHigh):.0f} mm")
        self.vision_low_value.setText(f"{safe_float(vehicle.VisionLow):.0f} mm")
        profile = self._selected_profile(vehicle)
        assets = self._resolve_ergo_assets(vehicle)
        self._updating_ui = True
        try:
            self._set_combo_text(self.mannequin_profile_combo, profile)
            self.mannequin_auto_assets_check.setChecked(bool(getattr(vehicle, 'AutoLoadErgoAssets', True)))
        finally:
            self._updating_ui = False
        self.mannequin_state_value.setText(str(getattr(vehicle, 'MannequinStatus', 'non placé')))
        self.mannequin_refs_value.setText(self._format_eye_refs())
        self.mannequin_volumes_value.setText(str(getattr(vehicle, 'AllocatedVolumesStatus', 'non utilisés pour l\'instant')))
        self.mannequin_path_value.setText(str(assets.get('root', get_ergo_data_root())))
        self.mannequin_note_value.setText(str(assets.get('notes', '—')))

    def _format_eye_refs(self):
        parts = []
        for pcode in available_profiles():
            assets = resolve_profile_assets(pcode, root=get_ergo_data_root())
            parts.append(f"{pcode}:{'OK' if assets.get('references', {}).get('eye_point') else '—'}")
        return ' · '.join(parts)

    def _set_combo_text(self, combo, text):
        idx = combo.findText(text)
        if idx >= 0:
            combo.setCurrentIndex(idx)

    def _set_length_prop(self, vehicle, attr, value_mm):
        setattr(vehicle, attr, f'{float(value_mm):.1f} mm')

    def _load_quick_prompt(self, key):
        preset = VEHICLE_PROMPT_PRESETS.get(key)
        if not preset:
            return
        if key == 'SUV':
            txt = 'Créer un SUV compact.'
        else:
            txt = f'Créer un véhicule catégorie {key}, 5 portes, usage {preset["note"].lower()}.'
        self.prompt_edit.setPlainText(txt)
        self.prompt_edit.setFocus()

    def _extract_single_value(self, text, labels):
        if isinstance(labels, str):
            labels = [labels]
        for label in labels:
            m = re.search(rf'{label}[^0-9-]*(-?[0-9]+(?:[\.,][0-9]+)?)', text)
            if m:
                return float(m.group(1).replace(',', '.'))
        return None

    def _extract_triplet(self, text, label):
        m = re.search(rf'{label}[^0-9-]*(-?[0-9]+(?:[\.,][0-9]+)?)\s+(-?[0-9]+(?:[\.,][0-9]+)?)\s+(-?[0-9]+(?:[\.,][0-9]+)?)', text)
        if m:
            return [float(v.replace(',', '.')) for v in m.groups()]
        return None

    def _ensure_vehicle_for_prompt(self, normalized_text):
        vehicle = self._find_active_vehicle()
        if vehicle is not None:
            return ensure_vehicle_schema(vehicle), False
        category = _detect_vehicle_category(normalized_text)
        wants_create = ('créer' in normalized_text or 'creer' in normalized_text or 'nouveau véhicule' in normalized_text or 'nouveau vehicule' in normalized_text or category is not None)
        if not wants_create:
            return None, False
        doc = self._active_doc()
        if doc is None:
            name = 'Vehicle'
            try:
                doc = FreeCAD.newDocument(name)
            except Exception:
                doc = FreeCAD.newDocument()
        preset = VEHICLE_PROMPT_PRESETS.get(category or 'C', VEHICLE_PROMPT_PRESETS['C'])
        params = dict(preset.get('params', {}))
        params['body_style'] = preset.get('body_style', 'Berline')
        params['name'] = 'Vehicle'
        params['label'] = 'Vehicle'
        vehicle = makeVehicle('Vehicle', params=params)
        if vehicle is None:
            return None, False
        try:
            vehicle.VehicleSegment = preset.get('segment', 'C')
            vehicle.ActiveMannequinProfile = preset.get('profile', 'H50')
            vehicle.BodyStyle = preset.get('body_style', 'Berline')
            vehicle.CompromiseCoefficient = float(preset.get('params', {}).get('compromise', 0.5))
        except Exception:
            pass
        if FreeCAD.ActiveDocument:
            FreeCAD.ActiveDocument.recompute()
        self.append_message('system', f"Véhicule créé automatiquement depuis le preset {category or 'C'}.")
        return ensure_vehicle_schema(vehicle), True

    def _apply_vehicle_category_prompt(self, raw_text, normalized_text, vehicle, created_now=False):
        category = _detect_vehicle_category(normalized_text)
        if category is None:
            return False
        preset = VEHICLE_PROMPT_PRESETS.get(category, VEHICLE_PROMPT_PRESETS['C'])
        params = dict(preset.get('params', {}))
        body_style = preset.get('body_style', 'Berline')
        profile = preset.get('profile', 'H50')

        l0 = self._extract_single_value(normalized_text, ['l0', 'longueur hors tout'])
        ed = self._extract_single_value(normalized_text, ['empattement', 'ed'])
        pv = self._extract_single_value(normalized_text, ['porte a faux avant', 'porte-à-faux avant', 'pv'])
        pr = self._extract_single_value(normalized_text, ['porte a faux ar', 'porte à faux ar', 'porte-a-faux ar', 'pr'])
        ht = self._extract_single_value(normalized_text, ['hauteur hors tout', 'ht'])
        vh = self._extract_single_value(normalized_text, 'vision haute')
        vb = self._extract_single_value(normalized_text, 'vision basse')
        compromise = self._extract_single_value(normalized_text, ['coefficient compromis', 'compromis'])
        hx = self._extract_triplet(normalized_text, 'hx')
        rp = self._extract_triplet(normalized_text, 'point r')
        m = re.search(r'profil(?: mannequin)?\s+(f05|h50|h95|h95 prestation)', normalized_text)
        if m:
            profile = normalize_profile_name(m.group(1))
        if 'suv' in normalized_text:
            body_style = 'SUV'

        if l0 is not None: params['overall_length_mm'] = l0
        if ed is not None: params['wheelbase_mm'] = ed
        if pv is not None: params['front_overhang_mm'] = pv
        if pr is not None: params['rear_overhang_mm'] = pr
        if ht is not None: params['overall_height_mm'] = ht
        if vh is not None: params['vision_high_mm'] = vh
        if vb is not None: params['vision_low_mm'] = vb
        if compromise is not None: params['compromise'] = compromise
        if hx is not None:
            params['hx_x_mm'], params['hx_y_mm'], params['hx_z_mm'] = hx
        if rp is not None:
            params['r_point_x_mm'], params['r_point_y_mm'], params['r_point_z_mm'] = rp

        if l0 is not None and ed is not None and pv is not None and pr is None:
            params['rear_overhang_mm'] = max(0.0, l0 - ed - pv)
        elif l0 is not None and ed is not None and pr is not None and pv is None:
            params['front_overhang_mm'] = max(0.0, l0 - ed - pr)

        apply_vehicle_parameters(vehicle, params=params)
        try:
            vehicle.VehicleSegment = category
            vehicle.BodyStyle = body_style
            vehicle.ActiveMannequinProfile = profile
            if compromise is not None:
                vehicle.CompromiseCoefficient = float(compromise)
        except Exception:
            pass
        if bool(getattr(vehicle, 'AutoErgonomics', True)):
            try:
                apply_ergonomic_profile(vehicle)
            except Exception:
                pass
        if FreeCAD.ActiveDocument:
            FreeCAD.ActiveDocument.recompute()
        self.refresh_context(True)
        self.append_message('assistant', f"Preset {category} appliqué : L0 {params.get('overall_length_mm', 0):.0f} · Ed {params.get('wheelbase_mm', 0):.0f} · HT {params.get('overall_height_mm', 0):.0f} · profil {profile}.")
        return True

    def on_send_prompt(self):
        text = (self.prompt_edit.toPlainText() or '').strip()
        if not text:
            return
        self.prompt_edit.clear()
        self.append_message('user', text)
        raw = text
        t = re.sub(r'\s+', ' ', raw.lower()).strip()
        vehicle, created_now = self._ensure_vehicle_for_prompt(t)
        if vehicle is None:
            self.append_message('error', 'Aucun véhicule actif et le prompt ne permet pas de créer un véhicule.')
            return
        ensure_vehicle_schema(vehicle)

        if self._apply_vehicle_category_prompt(raw, t, vehicle, created_now=created_now):
            return

        m = re.search(r'coefficient(?: de)? compromis(?: a| à)?\s*([0-9]+(?:[\.,][0-9]+)?)', t)
        if m and vehicle is not None:
            vehicle.CompromiseCoefficient = float(m.group(1).replace(',', '.'))
            self.append_message('assistant', f'Coefficient de compromis fixé à {float(vehicle.CompromiseCoefficient):.2f}.')
            if bool(getattr(vehicle, 'AutoErgonomics', True)):
                self.recalculate_ergonomics(); return

        m = re.search(r'segment\s+([a-z0-9]+)', t)
        if m and vehicle is not None:
            seg = m.group(1).upper()
            if seg == 'SPORTS':
                seg = 'Sport'
            vehicle.VehicleSegment = seg if seg in ['A','B','C','D','E','SUV','MPV','LCV','Sport'] else vehicle.VehicleSegment
            self.append_message('assistant', f'Segment concept mis à jour : {vehicle.VehicleSegment}.')
            if bool(getattr(vehicle, 'AutoErgonomics', True)):
                self.recalculate_ergonomics(); return

        m = re.search(r'profil(?: mannequin)?\s+(f05|h50|h95|h95 prestation)', t)
        if m and vehicle is not None:
            vehicle.ActiveMannequinProfile = normalize_profile_name(m.group(1))
            self.append_message('assistant', f'Profil mannequin actif : {vehicle.ActiveMannequinProfile}.')
            self.synchronize_ergo_assets(); return

        if 'synchronise ergo_data' in t or 'synchroniser ergo_data' in t or 'recharge les assets' in t:
            self.synchronize_ergo_assets(); return

        if 'initialise l ergonomie' in t or ('ergonom' in t and ('initial' in t or 'init' in t)):
            self.initialize_ergonomics(); self.append_message('assistant', 'Structure ergonomie initialisée.'); self.refresh_context(True); return
        if 'recalcule l ergonomie' in t or 'recalcul ergonomie' in t:
            self.recalculate_ergonomics(); return
        if 'initialise la face laterale' in t or 'initialiser face laterale' in t:
            self._run_side_init(); self.append_message('assistant', 'Initialisation de la face latérale envoyée.'); return
        if 'sketch face laterale' in t:
            self._run_side_sketch(); self.append_message('assistant', 'Création du sketch face latérale envoyée.'); return

        m = re.search(r'hx(?: a| à)?\s*(-?[0-9]+(?:[\.,][0-9]+)?)\s+(-?[0-9]+(?:[\.,][0-9]+)?)\s+(-?[0-9]+(?:[\.,][0-9]+)?)', t)
        if m and vehicle is not None:
            x,y,z = [float(v.replace(',', '.')) for v in m.groups()]
            self._set_length_prop(vehicle, 'HxX', x); self._set_length_prop(vehicle, 'HxY', y); self._set_length_prop(vehicle, 'HxZ', z)
            self.initialize_ergonomics(); self._auto_place_mannequin(vehicle); self.refresh_context(True)
            self.append_message('assistant', f'Hx mis à jour à ({x:.0f}, {y:.0f}, {z:.0f}) mm.')
            return

        for label, attr in [('aa10', 'AA10'), ('aa22', 'AA22'), ('aa20', 'AA20')]:
            if label in t and vehicle is not None:
                m = re.search(r'(-?[0-9]+(?:[\.,][0-9]+)?)', t)
                if m:
                    val = float(m.group(1).replace(',', '.'))
                    self._set_length_prop(vehicle, attr, val)
                    self.initialize_ergonomics(); self.refresh_context(True)
                    self.append_message('assistant', f'{label.upper()} mis à jour à {val:.0f} mm.')
                    return

        m = re.search(r'point r(?: a| à)?\s*(-?[0-9]+(?:[\.,][0-9]+)?)\s+(-?[0-9]+(?:[\.,][0-9]+)?)\s+(-?[0-9]+(?:[\.,][0-9]+)?)', t)
        if m and vehicle is not None:
            x,y,z = [float(v.replace(',', '.')) for v in m.groups()]
            self._set_length_prop(vehicle, 'RPointX', x); self._set_length_prop(vehicle, 'RPointY', y); self._set_length_prop(vehicle, 'RPointZ', z)
            self.initialize_ergonomics(); self.refresh_context(True)
            self.append_message('assistant', f'Point R mis à jour à ({x:.0f}, {y:.0f}, {z:.0f}) mm.')
            return

        for label, attr in [('vision haute', 'VisionHigh'), ('vision basse', 'VisionLow'), ('plan d enfoncement', 'CompressionPlaneZ')]:
            if label in t and vehicle is not None:
                m = re.search(r'(-?[0-9]+(?:[\.,][0-9]+)?)', t)
                if m:
                    val = float(m.group(1).replace(',', '.'))
                    self._set_length_prop(vehicle, attr, val)
                    self.initialize_ergonomics(); self.refresh_context(True)
                    self.append_message('assistant', f'{label.capitalize()} mis à jour à {val:.0f} mm.')
                    return

        updates = [('empattement', 'Wheelbase'), ('voie avant', 'TrackFront'), ('voie arriere', 'TrackRear'), ('voie arrière', 'TrackRear')]
        for label, attr in updates:
            if label in t and vehicle is not None:
                m = re.search(r'(-?[0-9]+(?:[\.,][0-9]+)?)', t)
                if m:
                    val = float(m.group(1).replace(',', '.'))
                    self._set_length_prop(vehicle, attr, val)
                    if FreeCAD.ActiveDocument: FreeCAD.ActiveDocument.recompute()
                    self.refresh_context(True)
                    self.append_message('assistant', f'{label.capitalize()} mis à jour à {val:.0f} mm.')
                    return

        if 'assiette' in t and vehicle is not None:
            m = re.search(r'(-?[0-9]+(?:[\.,][0-9]+)?)', t)
            if m:
                vehicle.Assiette = float(m.group(1).replace(',', '.'))
                if FreeCAD.ActiveDocument: FreeCAD.ActiveDocument.recompute()
                self.refresh_context(True)
                self.append_message('assistant', f'Assiette mise à jour à {float(vehicle.Assiette):.2f}°.')
                return

        m = re.search(r'roues?\s+(avant|arriere|arrière)\s+en\s+(\d{3})/(\d{2})\s*r\s*(\d{2})', t)
        if m and vehicle is not None:
            side = m.group(1)
            tw, ar, rim = int(m.group(2)), int(m.group(3)), float(m.group(4))
            if 'avant' in side:
                vehicle.FrontTireWidth = tw; vehicle.FrontAspectRatio = ar; vehicle.FrontRimDiameter = rim
            else:
                vehicle.RearTireWidth = tw; vehicle.RearAspectRatio = ar; vehicle.RearRimDiameter = rim
            if FreeCAD.ActiveDocument: FreeCAD.ActiveDocument.recompute()
            self.refresh_context(True)
            self.append_message('assistant', f'Roues {side} mises à jour en {tw}/{ar} R{rim:.0f}.')
            return

        m = re.search(r'chemin mannequin\s*(?:=|:)?\s*(.+)', raw, re.IGNORECASE)
        if m and vehicle is not None:
            vehicle.MannequinStepPath = m.group(1).strip().strip('"')
            self.synchronize_ergo_assets()
            self.refresh_context(True)
            self.append_message('assistant', f'Chemin mannequin enregistré — {getattr(vehicle, "MannequinStatus", "non placé")}.')
            return

        if 'resume le vehicule' in t or 'résume le véhicule' in t or 'resume véhicule' in t or 'résume véhicule' in t:
            self.refresh_context(True)
            self.append_message('assistant', f"{vehicle.Label or vehicle.Name} : {self.chassis_arch.text()} | {self.chassis_wheels.text()}.")
            return

        self.append_message('assistant', 'Je n\'ai pas reconnu cette commande. Exemples : coefficient compromis à 0.65, recalcule l ergonomie, segment SUV.')


def _find_dock(main_window):
    for dock in main_window.findChildren(QtWidgets.QDockWidget):
        if dock.objectName() == PANEL_OBJECT_NAME:
            return dock
    return None


def ensure_ai_dock(main_window=None, show=False):
    if main_window is None:
        main_window = FreeCADGui.getMainWindow()
    if main_window is None:
        return None
    dock = _find_dock(main_window)
    if dock is None:
        dock = QtWidgets.QDockWidget(PANEL_DOCK_TITLE, main_window)
        dock.setObjectName(PANEL_OBJECT_NAME)
        dock.setAllowedAreas(QtCore.Qt.LeftDockWidgetArea | QtCore.Qt.RightDockWidgetArea)
        panel = AutomotiveAIAssistantPanel(dock)
        dock.setWidget(panel)
        dock.setMinimumWidth(360)
        try:
            dock.resize(420, max(700, main_window.height() - 80))
        except Exception:
            pass
        dock.setFeatures(QtWidgets.QDockWidget.DockWidgetMovable | QtWidgets.QDockWidget.DockWidgetFloatable | QtWidgets.QDockWidget.DockWidgetClosable)
        main_window.addDockWidget(QtCore.Qt.RightDockWidgetArea, dock)
    if show:
        dock.show()
        dock.raise_()
    return dock


def show_ai_dock(main_window=None):
    return ensure_ai_dock(main_window, show=True)


def hide_ai_dock(main_window=None):
    dock = ensure_ai_dock(main_window)
    if dock is None:
        return None
    dock.hide()
    return dock


def toggle_ai_dock(main_window=None):
    dock = ensure_ai_dock(main_window)
    if dock is None:
        return None
    dock.setVisible(not dock.isVisible())
    if dock.isVisible():
        dock.raise_()
    return dock
