# Assemblages industriels — étape 18

L'étape 18 apporte une première structure d'assemblage automobile persistante,
headless et compatible avec CommandAPI. Elle utilise uniquement les primitives
natives de FreeCAD : `App::Part` pour les assemblages/sous-assemblages et
`App::Link` pour les occurrences légères.

## Modèle

- chaque assemblage possède un UUID stable, une référence article et un indice ;
- une occurrence référence sa définition sans recopier sa géométrie ;
- quantité, masse surchargée, placement et suppression sont portés par
  l'occurrence ;
- les contraintes `Fixed`, `Coincident`, `Distance` et `Angle` sont persistées
  comme objets déclaratifs ; aucune position n'est résolue silencieusement ;
- les configurations appliquent des règles JSON explicites de suppression.

## Calculs et contrôles

`build_bom()` construit une nomenclature récursive et agrège les références
identiques. `mass_properties()` fournit masse, centre de gravité et inertie
diagonale en kg/mm. `audit_assembly()` détecte notamment cycles, occurrences
orphelines, UUID dupliqués et contraintes incomplètes.

Les commandes disponibles sont :

- `AUTO_CreateAssembly` ;
- `AUTO_CreateAssemblyInstance` ;
- `AUTO_CreateAssemblyConstraint` ;
- `AUTO_SetAssemblyConfiguration` ;
- `AUTO_DescribeAssembly` (lecture seule : BOM, masse et audit).

## Validation

```powershell
& "$fc\FreeCADCmd.exe" "$repo\run_freecad_tests.py"
& "$fc\FreeCADCmd.exe" "$repo\scripts\assembly_smoke.py"
```

Le smoke doit terminer par `ASSEMBLY_SMOKE_OK`.
