# ergo_data

Ce dossier reçoit les actifs STEP ergonomiques utilisés par l'atelier Automotive.

## Arborescence attendue

- `mannequins/F05/`
- `mannequins/H50/`
- `mannequins/H95/`
- `refs/F05/`, `refs/H50/`, `refs/H95/`
- `volumes/F05/`, `volumes/H50/`, `volumes/H95/`
- `volumes/common/` pour les volumes partagés

## Noms de fichiers reconnus

### H50
- `mannequins/H50/Mannequin 50 %.stp`
- `refs/H50/MannequinRG2_Point_Oeil_H50_SYNTH.stp`
- `refs/H50/MannequinRG2_Point_SommetTete_H50_SYNTH.stp`

### H95
- `mannequins/H95/Mannequin_H95_Niveau_Prestation.stp`
- `refs/H95/MannequinRG2_Point_Oeil_H95_SYNTH.stp`
- `refs/H95/MannequinRG2_Point_SommetTete_H95_SYNTH.stp`

### F05
- `mannequins/F05/Mannequin_F05.stp` (ou `mannequins/F05/mannequin.stp`)
- `refs/F05/MannequinRG2_Point_Oeil_F05_SYNTH.stp`
- `refs/F05/MannequinRG2_Point_SommetTete_F05_SYNTH.stp`

## Volumes alloués

Les volumes peuvent être fournis soit par profil, soit via `volumes/common/`.
Noms reconnus :
- `head.stp`
- `torso.stp`
- `thigh.stp`
- `leg.stp`
- `foot.stp`
- `arm.stp`
- `shoulder.stp`

Le panneau IA charge automatiquement les actifs disponibles et signale ceux qui
manquent encore.
