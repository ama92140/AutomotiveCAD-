# Architecture ergonomique (étape 8)

Voir `docs/adr/ADR-ergonomics-source-of-truth.md`,
`docs/ERGO_DATA_INVENTORY.md`, `docs/ERGONOMICS_VALIDATION_LIMITS.md`.

## Sources de vérité

| Élément | Source de vérité | Statut |
|---|---|---|
| Point H | `AutomotiveVehicle.HxX/HxY/HxZ` (si présent) | calibré (donnée véhicule) |
| Point H (sans véhicule) | valeur utilisateur, sinon heuristique marquée | selon le cas |
| Point talon | heuristique au point H (aucune donnée talon) | **heuristique marqué** |
| Mannequin | fichier STEP ergo_data (H50 seul dans ce dépôt) | ressource externe |
| Placement mannequin | origine locale (point H mannequin = 0,0,0) → point H véhicule | données + ISO 4130 |

## Convention

ISO 4130 (héritée de `obj_axis_system` / VehicleContext, étape 6) :
X+ avant, X=0 essieu arrière, Y+ gauche, Z=0 sol, mm.

## Objets

```
DriverErgonomics (nœud, App::FeaturePython)
  VehicleContext / LegacyVehicle / HPoint / HeelPoint  (PropertyLink)
  Percentile / Population / Row / Side
  HPointSource / HeelPointSource / IsHPointHeuristic / IsHeelPointHeuristic
  CalibrationStatus / LastValidationMessage / DataSource
    → DriverHPoint (PackagePoint)  ← synchronisé du véhicule
    → DriverHeelPoint (PackagePoint)  ← heuristique/utilisateur marqué
    → MannequinInstance (Part::FeaturePython)
         SourceShape (géométrie stockée → survit save/reload sans le .stp)
         ReferencePoint = DriverHPoint → SUIT le point H au recompute
         CalibrationOffset (0 par défaut, ajustable)
```

## Point H : réconciliation

`hpoint_calibration.py` (pur) : `find_legacy_hpoint`, `find_driver_hpoint`,
`compare_hpoints`, `plan_hpoint_sync`, `sync_hpoint_from_vehicle`,
`sync_vehicle_hpoint_from_reference`. Commandes `AUTO_CompareErgonomicReferences`
(lecture seule) et `AUTO_SyncDriverHPoint` (auto = le véhicule fait foi).

## Point talon

`heel_point.compute_driver_heel_point` : relation heuristique documentée
(dx=+350, dz=−420 mm au point H), `is_heuristic=True`, `missing_data`
listé. Dès qu'une donnée talon fiable existera, brancher une méthode
calibrée sans changer la signature.

## Mannequins

`mannequin_catalog.py` (pur) : `scan_ergo_data`, `list_mannequins`
(dérivé des fichiers réels), `validate_mannequin_file`, `load_mannequin_shape`,
`resolve_mannequin_origin` (= 0,0,0, point H), `placement_for_hpoint`.
Aucun nom codé en dur.

## Usage via AgentBridge

```python
from automotive_core.agent_bridge import AgentBridge
bridge = AgentBridge(App.ActiveDocument, agent_name="ergo")
bridge.list_tools()                     # 17 tools ergonomie après l'étape 10
bridge.execute("AUTO_CreateDriverErgonomics", params={"percentile": "H50"})
bridge.execute("AUTO_SyncDriverHPoint", params={"direction": "auto"})
bridge.execute("AUTO_SyncDriverHeelPoint")     # talon heuristique marqué
bridge.dry_run("AUTO_PlaceMannequin", params={"resource_id": "H50/Mannequin_50_pct"})
bridge.execute("AUTO_PlaceMannequin", params={"resource_id": "H50/Mannequin_50_pct"})
import json; json.loads(bridge.execute("AUTO_ValidateErgonomics").message)
```

## Extension étape 9

La relation de confort, les points œil/sommet tête, l’enveloppe tête H95 et
les lignes de vision sont décrits dans
[`ERGO_REFERENCE_GEOMETRY.md`](ERGO_REFERENCE_GEOMETRY.md). Ils réutilisent
le même `DriverHPoint` et ne créent aucun troisième modèle de coordonnées.

## Bilan étape 10

`ergonomics/reporting.py` consolide les objets et diagnostics dans le schéma
`automotive.ergonomics.report` puis peut produire un bundle JSON/HTML. Voir
[`ERGONOMICS_REPORTING.md`](ERGONOMICS_REPORTING.md). Les commandes
`AUTO_BuildErgonomicsReport` et `AUTO_ExportErgonomicsReport` ne modifient
pas le document ni la pile undo.

## Extension future

- corps F05/H95 : déposer les STEP dans `mannequins/F05|H95/` → catalogue
  automatique (aucun code) ;
- rang 2 : `Row=2`, points RG2 déjà présents dans ergo_data ;
- point talon calibré : brancher une méthode dans `heel_point._METHODS`
  quand une donnée fiable est ajoutée ;
- validation normative des angles de vision : uniquement lorsqu'une source
  réglementaire vérifiable et versionnée sera ajoutée.
