# Architecture — Workbench Automotive

## Statut

Arborescence **figée** depuis 2026-04-09 (ADR-001). Toute évolution
structurelle passe désormais par un nouvel ADR dans `docs/adr/`.

## Décisions d'architecture (ADRs)

| ADR | Titre | Statut |
|---|---|---|
| [ADR-001](adr/001-layout.md) | Arborescence figée du workbench Automotive | Accepté |
| [ADR-002](adr/002-core-io.md) | `core/io/` plutôt que `io/` à la racine | Accepté |
| [ADR-003](adr/003-vehicle-schema-source-of-truth.md) | Source de vérité du schéma `Vehicle` | Accepté |
| [ADR-004](adr/004-automotivecommands-registry-only.md) | `AutomotiveCommands.py` = registre uniquement | Accepté |

## Règles de vie du dépôt

1. **Un dossier ne se crée que pour un fichier réel.** Pas de
   squelettes vides (cf. ADR-001).
2. **Un schéma = un fichier.** `features/obj_vehicle.py` est la source
   de vérité du schéma `Vehicle` (cf. ADR-003).
3. **Une commande = une classe dans `commands/cmd_*.py`.**
   `AutomotiveCommands.py` n'est qu'un registre (cf. ADR-004,
   migration progressive).
4. **Imports absolus uniquement** : `from ai.cdc_store import …`,
   `from features.obj_vehicle import …`,
   `from core.geometry.suspension_xz import …`. Plus aucun
   `spec_from_file_location` dans le code actif.
5. **Aucun package racine ne doit porter le nom d'un module stdlib**
   (`io`, `json`, `re`, `os`, `sys`, `math`, `time`, `typing`, …)
   (cf. ADR-002).
6. **`_legacy/` est en lecture seule** pour le code actif. On en sort
   des briques utiles, on n'y entre pas de nouveau code.
7. **Python d'abord, C++ ciblé si nécessaire.** `App/` et `Gui/` sont
   réservés aux calculs OCCT lourds. Pas de migration massive.

## Vue d'ensemble

```
Automotive/
├── Init.py / InitGui.py          # Bootstrap FreeCAD (enregistrement workbench)
├── Automotive.py                  # Helpers module (registerTypes, icônes, version)
├── AutomotiveCommands.py          # Câblage commandes + dock domaine
├── package.xml                    # Métadonnées FreeCAD Package Manager
│
├── commands/                      # Commandes FreeCAD utilisateur
│   ├── cmd_new_vehicle.py
│   └── cmd_suspension_xz.py
│
├── features/                      # Document Objects FeaturePython
│   ├── obj_vehicle.py             # Vehicle (60+ propriétés)
│   ├── obj_axis_system.py         # Repère ISO 4130
│   └── obj_wheel.py               # Wheel ETRTO
│
├── core/                          # Noyau géométrique maison (sans dépendance UI)
│   ├── geometry/
│   │   └── suspension_xz.py       # Construction suspension XZ
│   └── io/                        # NB: laissé sous core/ pour ne pas shadower
│       └── maquette_loader.py     # le module stdlib `io` (cf. Déviations)
│
├── ai/                            # Agents IA, orchestration, protocole
│   ├── orchestrator.py
│   ├── protocol.py
│   ├── cdc_store.py
│   ├── concept_profiles.py
│   ├── ergo_profiles.py
│   ├── vehicle_prompt_library.py
│   └── agents/
│       ├── architecture_agent.py  # Règles DPC Renault
│       ├── ergonomics_agent.py    # Règles ergo DPC
│       └── (design, simulation, biw, openings — planifiés, non implémentés)
│
├── viewproviders/                 # ViewProviders Python (affichage arbre, icônes)
│   ├── vp_vehicle.py              # VP Vehicle (claimChildren, icône, couleurs)
│   ├── vp_axis_system.py          # VP AxisSystem ISO 4130
│   └── vp_wheel.py                # VP Wheel ETRTO
│
├── ui/                            # Interface Qt
│   ├── dialogs/
│   ├── docks/ai_domain_dock.py    # Dock multi-domaines (actif)
│   ├── panels/suspension_xz_panel.py
│   └── resources/{icons, qss}
│
├── _legacy/                       # Hors périmètre actif (référence historique)
│   └── ai_assistant_dock.py       # Ancien dock IA monolithique (1403 l.)
│
├── tests/                         # Tests headless (pytest, sans FreeCAD GUI)
│   ├── conftest.py
│   ├── test_import.py
│   ├── test_vehicle_creation.py
│   └── test_cdc_store.py
│
├── App/, Gui/                     # Extensions C++ (FeatureVehicle, ViewProviders)
├── docs/                          # Documentation (ce fichier)
├── ergo_data/                     # Données ergonomie (mannequins, profils)
└── Scripts/CMakeLists.txt         # Liste d'installation des sources Python
```

## Responsabilités par couche

| Couche | Rôle | Ne doit pas |
|---|---|---|
| `commands/` | Recevoir l'action utilisateur, déléguer à un service ou un feature | Contenir la logique métier |
| `features/` | Définir les FeaturePython persistants (propriétés, recompute, traçabilité) | Connaître l'UI ou l'IA |
| `viewproviders/` | Affichage arbre (icône, claimChildren), couleurs, modes d'affichage | Contenir de la logique métier |
| `services/` | Logique applicative, orchestration locale, pont IA ↔ FreeCAD | Importer Qt ou FreeCADGui |
| `core/` | Algorithmes géométriques maison, I/O fichiers | Importer FreeCADGui ou Qt |
| `ai/` | Orchestrer les agents, structurer les CDC, parser les prompts | Manipuler directement les FeaturePython |
| `ui/` | Composants Qt (dialogs, docks, panels) | Définir des règles métier |
| `App/`, `Gui/` | Code C++ OCCT-lourd (futur noyau performance) | — |

## Déviations vs `CLAUDE.md`

1. **`io/` reste sous `core/io/`** (et non à la racine du module).
   La racine du module Automotive est insérée dans `sys.path` (par
   `AutomotiveCommands._ensure_root_on_syspath` et plusieurs docks). Un dossier
   `io/` à la racine **shadowerait le module stdlib `io` de Python**, ce qui
   casserait massivement FreeCAD et notre propre code. La promotion est donc
   interdite tant que ce mécanisme `sys.path` est en place.

2. **`utils/` n'existe pas** : tous les helpers actuels étaient des stubs
   vides, supprimés à l'audit. Le dossier sera recréé quand un vrai
   utilitaire le justifiera.

3. **`viewproviders/` n'existe pas encore** : aucun ViewProvider Python pour
   l'instant (Vehicle/Wheel/AxisSystem utilisent l'affichage par défaut). Le
   dossier sera créé quand un ViewProvider sera écrit.

4. **`services/` n'existe pas encore** : la logique applicative qui justifierait
   ce dossier reste minime. Sera créé à la première vraie orchestration.

## Chargement & sys.path

`AutomotiveCommands._ensure_root_on_syspath()` insère la racine du module
dans `sys.path` au moment de l'initialisation du workbench. Cela permet au
code interne d'utiliser des imports absolus simples (`from ai import …`,
`from features.obj_vehicle import …`, `from core.geometry.suspension_xz import …`).

Conséquence directe : **aucun package au niveau racine du module ne doit
porter le même nom qu'un module stdlib** (`io`, `json`, `re`, `os`, `sys`,
`math`, `time`, `typing`, `collections`, `email`, `html`, `http`, `xml`…).

## Point d'entrée

`InitGui.py` reste le point d'entrée canonique du workbench. La classe
`AutomotiveWorkbench` y est définie et enregistrée via
`FreeCADGui.addWorkbench()`. `package.xml` pointe vers cette classe.
