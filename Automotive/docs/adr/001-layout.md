# ADR-001 — Arborescence figée du workbench Automotive

- **Statut** : Accepté
- **Date** : 2026-04-09
- **Portée** : structure de dépôt du module `src/Mod/Automotive/`

## Contexte

Le workbench Automotive est passé par plusieurs itérations (objets/, ia/,
analysis/, stubs multiples). Un refactor minimal (Étapes A+B+C+D+8) a
aligné l'arborescence sur `CLAUDE.md` en supprimant les morts et en
renommant `objects/ → features/`, `ia/ → ai/`. Il faut maintenant figer
cette disposition pour stopper le churn et permettre l'enrichissement.

## Décision

L'arborescence suivante est figée comme référence. Aucun renommage ni
déplacement n'est autorisé sans un nouvel ADR.

```
Automotive/
├── Init.py, InitGui.py, Automotive.py, AutomotiveCommands.py
├── package.xml, CMakeLists.txt
├── commands/       # Commandes FreeCAD utilisateur
├── features/       # FeaturePython paramétriques (Vehicle, Wheel, AxisSystem)
├── core/
│   ├── geometry/   # Algorithmes géométriques Python purs
│   └── io/         # Lecture/écriture de formats fichiers métier
├── ai/             # Orchestrateur, protocole, stores CDC, profils
│   └── agents/     # Agents métier (un par domaine)
├── ui/
│   ├── dialogs/    # Modales de saisie
│   ├── docks/      # Panneaux dockables persistants
│   ├── panels/     # Task panels
│   └── resources/  # Icônes, QSS
├── _legacy/        # Code archivé, lecture seule
├── App/, Gui/      # Extensions C++ OCCT
├── docs/           # Architecture, ADRs, guides
├── ergo_data/      # Données métier (STEP, profils)
└── Scripts/        # CMakeLists des sources Python
```

### Règles de création de dossier

1. **Un dossier ne se crée que pour un fichier réel.** Pas de squelettes
   vides. `utils/`, `services/`, `viewproviders/` n'existent pas tant
   qu'un vrai fichier ne les justifie pas.
2. `_legacy/` est **en lecture seule** pour le code actif. On en sort du
   code (extraction de briques utiles), on n'y entre pas de nouveau code.
3. **Python d'abord, C++ ciblé si nécessaire.** `App/` et `Gui/` sont
   réservés aux calculs OCCT lourds ou aux performances que Python ne
   peut pas tenir. Pas de migration massive vers C++.

### Règles d'imports

- **Imports absolus uniquement** : `from ai.cdc_store import …`,
  `from features.obj_vehicle import …`,
  `from core.geometry.suspension_xz import …`.
- Plus aucun `importlib.util.spec_from_file_location` dans le code actif
  (dette résiduelle à nettoyer à l'Étape S3).
- Aucun package racine ne doit porter le nom d'un module stdlib
  (`io`, `json`, `re`, `os`, `sys`, `math`, `time`, `typing`, …).
  Cf. ADR-002.

## Conséquences

- L'arborescence devient un contrat stable. Toute évolution passe par un
  ADR.
- Les nouveaux contributeurs ont une carte claire du dépôt.
- Les imports absolus sont une règle unique, vérifiable par grep.
- Toute création de dossier « préventive » est refusée en revue.

## Références

- `docs/architecture.md`
- `CLAUDE.md`
- ADR-002, ADR-003, ADR-004
