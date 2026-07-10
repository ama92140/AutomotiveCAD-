# ADR-003 — Source de vérité du schéma `Vehicle`

- **Statut** : Accepté
- **Date** : 2026-04-09
- **Portée** : définition des propriétés de l'objet `Vehicle`

## Contexte

L'objet paramétrique `Vehicle` expose aujourd'hui plus de 60 propriétés
(architecture, ergonomie, powertrain, concept, masses…). Deux fichiers
connaissent ces propriétés :

1. `features/obj_vehicle.py` — définit le schéma effectif via
   `ensure_vehicle_schema()` : noms, types, unités, valeurs par défaut
   FeaturePython.
2. `ai/cdc_store.py` — définit des valeurs par défaut métier, des
   mappings de fallback et des adaptateurs CDC ↔ propriétés pour les
   agents Architecture et Ergonomie.

Cette dualité crée un risque de désynchronisation : un ajout de
propriété côté `obj_vehicle.py` peut être ignoré par `cdc_store.py`, et
inversement un mapping dans `cdc_store.py` peut pointer sur une
propriété inexistante.

## Décision

**`features/obj_vehicle.py` est la source de vérité unique** du schéma
`Vehicle` :

- noms de propriétés,
- types FreeCAD,
- unités,
- valeurs par défaut FeaturePython,
- documentation inline.

`ai/cdc_store.py` est un **adaptateur métier** au-dessus de ce schéma :

- valeurs par défaut **par catégorie véhicule** (B / C / SUV…),
- lecture / écriture des propriétés via l'API FreeCAD,
- mappings de compatibilité si un nom de propriété évolue,
- cohérence CDC ↔ objet FreeCAD.

`cdc_store.py` **ne doit pas redéfinir** le schéma ni créer de
propriété qui n'existerait pas dans `obj_vehicle.py`.

## Conséquences

- Ajouter une propriété = la déclarer dans `features/obj_vehicle.py`
  puis, si nécessaire, ajouter son default catégorie dans
  `ai/cdc_store.py`. Jamais l'inverse.
- Supprimer une propriété = commencer par `cdc_store.py` (retrait du
  mapping), puis `obj_vehicle.py`.
- Un commentaire d'en-tête dans `ai/cdc_store.py` rappellera ce
  principe (ajout à l'Étape S4, hors périmètre de cet ADR).
- Les agents (`ai/agents/*_agent.py`) consomment `cdc_store.py`, jamais
  directement les propriétés FreeCAD, pour bénéficier de l'adaptation
  métier.

## Références

- `features/obj_vehicle.py`
- `ai/cdc_store.py`
- ADR-001
