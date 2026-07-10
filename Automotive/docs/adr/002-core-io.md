# ADR-002 — `core/io/` plutôt que `io/` à la racine

- **Statut** : Accepté
- **Date** : 2026-04-09
- **Portée** : emplacement du package I/O fichiers métier

## Contexte

`CLAUDE.md` prévoit un dossier `io/` à la racine du module Automotive
pour les opérations de lecture/écriture (Excel TDS, CSV, JSON métier).

La racine du module Automotive est insérée dans `sys.path` par
`AutomotiveCommands._ensure_root_on_syspath()` ainsi que par les docks
chargés par chemin. Cela permet les imports absolus
(`from ai import …`, `from features.obj_vehicle import …`), mais
transforme tout dossier racine en package Python prioritaire.

Conséquence : un dossier `io/` à la racine **shadowerait le module
stdlib `io`** (utilisé par Python, par FreeCAD, et par toutes les
bibliothèques tierces). Résultat attendu : cassure massive et
difficilement diagnostiquable.

## Décision

Le package I/O reste sous **`core/io/`** et n'est pas promu à la racine.

Cette déviation vs `CLAUDE.md` est assumée et documentée comme une
règle générale : **aucun package racine du module Automotive ne doit
porter le nom d'un module stdlib**.

Liste non exhaustive des noms interdits à la racine : `io`, `json`,
`re`, `os`, `sys`, `math`, `time`, `typing`, `collections`, `email`,
`html`, `http`, `xml`, `csv`, `tempfile`, `pathlib`, `logging`.

## Conséquences

- Les imports métier restent `from core.io.maquette_loader import …`.
- `core/io/` est installé sous `core/io/` par `Scripts/CMakeLists.txt`,
  pas à la racine.
- La règle de non-collision stdlib est ajoutée à ADR-001 et devra être
  vérifiée en revue lors de toute création de package racine.

## Alternatives rejetées

1. **Promotion `core/io/ → io/`** : rejetée, cause un shadowing stdlib
   critique.
2. **Renommer en `metier_io/` ou `file_io/`** : rejetée, ajoute un nom
   non standard sans bénéfice clair par rapport à `core/io/`.
3. **Retirer la racine de `sys.path`** : rejetée, casserait le mécanisme
   de chargement des docks et imposerait une refonte des imports.

## Références

- `docs/architecture.md` → section « Chargement & sys.path »
- ADR-001
