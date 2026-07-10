# Automotive Workbench for FreeCAD

Workbench de conception automobile paramétrique, inspiré de l'architecture du workbench **BIM**.

## Phase 1 — Squelette (actuelle)
- `AutomotiveVehicle` — conteneur racine (≈ IfcProject)
- `AutomotiveAxisSystem` — DRF ISO 4130 (≈ Levels BIM)
- `AutomotiveWheel` — roue paramétrique ETRTO
- Task Panel de création guidée

## Installation
```bash
bash install.sh
```
Ou copiez le dossier dans `~/.local/share/FreeCAD/Mod/Automotive/`

## Structure des fichiers
```
Automotive/
├── InitGui.py          # Enregistrement workbench (GUI)
├── Automotive.py       # Module principal (non-GUI)
├── AutomotiveCommands.py
├── features/           # Objets paramétriques FeaturePython (Vehicle, Wheel, AxisSystem)
├── commands/           # Commandes FreeCAD utilisateur
├── core/               # Noyau géométrique maison + I/O fichiers
├── ai/                 # Orchestrateur, agents IA, CDC, profils
├── ui/                 # Dialogs, docks, panels Qt
├── App/, Gui/          # Extensions C++ OCCT
└── _legacy/            # Code archivé hors périmètre actif
```

Voir `docs/architecture.md` pour le détail des responsabilités par couche.

## Convention ISO 4130
| Axe | Direction | Origine |
|-----|-----------|---------|
| X+  | Avant     | Essieu arrière |
| Y+  | Gauche conducteur | Plan symétrie |
| Z+  | Haut      | Sol charge nominale |
