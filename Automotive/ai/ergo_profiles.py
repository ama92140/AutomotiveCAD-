# -*- coding: utf-8 -*-
"""Registre des mannequins ergonomiques et des volumes alloués.

Cette couche centralise la configuration des profils F05 / H50 / H95 et la
résolution des actifs STEP stockés dans ``Mod/Automotive/ergo_data``.

La logique reste tolérante : si un fichier n'est pas encore présent, le profil
reste valide et le panneau IA expose simplement l'état "manquant".
"""

from __future__ import annotations

from pathlib import Path

ERGO_DATA_ROOT = Path(__file__).resolve().parents[1] / 'ergo_data'
PROFILE_CHOICES = ['F05', 'H50', 'H95']
PROFILE_ALIASES = {
    '05F': 'F05', 'F5': 'F05',
    '50H': 'H50',
    '95H': 'H95', 'H95_PRESTATION': 'H95', 'H95 PRESTATION': 'H95', 'H95_PREST': 'H95',
}


def normalize_profile_name(value, default='H50'):
    txt = str(value or default).strip().upper().replace('-', '_')
    txt = PROFILE_ALIASES.get(txt, txt)
    return txt if txt in PROFILE_CHOICES else default


def get_ergo_data_root():
    return ERGO_DATA_ROOT


def _candidates(*paths):
    return [p for p in paths if p]


def _profile_entry(profile):
    p = normalize_profile_name(profile)
    base = {
        'profile': p,
        'root': ERGO_DATA_ROOT,
        'mannequin_candidates': [],
        'reference_candidates': {},
        'volume_candidates': {},
        'notes': '',
    }
    if p == 'F05':
        base['mannequin_candidates'] = _candidates(
            'mannequins/F05/Mannequin_F05.stp',
            'mannequins/F05/mannequin.stp',
        )
        base['reference_candidates'] = {
            'eye_point': _candidates(
                'refs/F05/MannequinRG2_Point_Oeil_F05_SYNTH.stp',
                'refs/F05/MannequinRG1_Point_Oeil_F05_SYNTH.stp',
            ),
        }
        base['notes'] = 'Profil F05: repère oeil disponible ; mannequin complet non requis pour l\'instant.'
    elif p == 'H50':
        base['mannequin_candidates'] = _candidates(
            'mannequins/H50/Mannequin 50 %.stp',
            'mannequins/H50/mannequin.stp',
        )
        base['reference_candidates'] = {
            'eye_point': _candidates(
                'refs/H50/MannequinRG2_Point_Oeil_H50_SYNTH.stp',
                'refs/H50/MannequinRG1_Point_Oeil_H50_SYNTH.stp',
            ),
        }
        base['notes'] = 'Profil central de référence ergonomique ; mannequin 50% utilisé pour le packaging de base.'
    elif p == 'H95':
        base['mannequin_candidates'] = _candidates(
            'mannequins/H95/Mannequin_H95_Niveau_Prestation.stp',
            'mannequins/H95/mannequin.stp',
        )
        base['reference_candidates'] = {
            'eye_point': _candidates(
                'refs/H95/MannequinRG2_Point_Oeil_H95_SYNTH.stp',
                'refs/H95/MannequinRG1_Point_Oeil_H95_SYNTH.stp',
            ),
            'head_top_point': _candidates(
                'refs/H95/MannequinRG2_Point_SommetTete_H95_SYNTH.stp',
                'refs/H95/MannequinRG1_Point_SommetTete_H95_SYNTH.stp',
            ),
        }
        base['notes'] = 'Profil H95 prestation ; le STEP complet peut être ajouté plus tard dans mannequins/H95.'

    base['volume_candidates'] = {}
    return base


def available_profiles():
    return list(PROFILE_CHOICES)


def _resolve_first(root: Path, rel_candidates):
    for rel in rel_candidates:
        path = root / rel
        if path.exists():
            return path
    return None


def resolve_profile_assets(profile, root=None):
    entry = _profile_entry(profile)
    root = Path(root) if root else entry['root']
    resolved = {
        'profile': entry['profile'],
        'root': root,
        'mannequin_path': _resolve_first(root, entry['mannequin_candidates']),
        'references': {},
        'volumes': {},
        'notes': entry['notes'],
        'missing': [],
    }

    for key, cands in entry['reference_candidates'].items():
        path = _resolve_first(root, cands)
        resolved['references'][key] = path
        if path is None:
            resolved['missing'].append(f'ref:{key}')
    for key, cands in entry['volume_candidates'].items():
        path = _resolve_first(root, cands)
        resolved['volumes'][key] = path
        if path is None:
            resolved['missing'].append(f'volume:{key}')

    if resolved['mannequin_path'] is None:
        resolved['missing'].append('mannequin')

    resolved['available_volume_count'] = 0
    resolved['available_reference_count'] = sum(1 for p in resolved['references'].values() if p is not None)
    resolved['mannequin_available'] = resolved['mannequin_path'] is not None
    if resolved['mannequin_available']:
        mannequin_txt = f"mannequin={resolved['mannequin_path'].name}"
    else:
        mannequin_txt = 'mannequin=absent'
    resolved['summary'] = (
        f"{resolved['profile']} · {mannequin_txt} · oeil {resolved['available_reference_count']}/"
        f"{len(resolved['references'])} · volumes en attente"
    )
    return resolved
