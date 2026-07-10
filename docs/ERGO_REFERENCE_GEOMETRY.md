# Géométries ergonomiques de référence — étape 9

Cette couche exploite uniquement les fichiers STEP réellement présents dans
`Automotive/ergo_data`. Elle complète l’étape 8 sans modifier ses sources de
vérité : `AutomotiveVehicle.HxX/HxY/HxZ` reste la référence du point H et le
point talon reste explicitement heuristique lorsqu’il n’est pas fourni par
l’utilisateur.

## Ressources utilisées

| Ressource | Fichier | Usage | Statut |
|---|---|---|---|
| Relation de confort Hx | `refs/Relation confort Hx.stp` | projection géométrique du point H dans un repère talon supposé | donnée réelle, interprétation de repère non certifiée |
| Points œil | `refs/{F05,H50,H95}/MannequinRG{1,2}_Point_Oeil_*_SYNTH.stp` | offsets locaux par rapport au point H | données réelles |
| Sommets de tête | `refs/{F05,H50,H95}/MannequinRG{1,2}_Point_SommetTete_*_SYNTH.stp` | offsets locaux par rapport au point H | données réelles |
| Enveloppe tête H95 | `refs/H95/tete_H95%_2015_Courbe_ZX.stp` | filaire local placé sur le point H | géométrie de référence, pas un volume réglementaire |

Les douze points SYNTH disponibles correspondent à trois profils
(`F05`, `H50`, `H95`), deux rangs (`RG1`, `RG2`) et deux natures
(`Oeil`, `SommetTete`). Les offsets sont lus à l’import ; aucune coordonnée
anthropométrique n’est codée dans Python.

## Relation de confort Hx

L’audit du STEP distingue deux lignes d’axes et deux courbes B-spline. La
courbe primaire est la plus longue courbe située dans le plan local `Y=0`.
Le code ne sélectionne donc pas une arête par numéro figé.

Interprétation retenue, toujours renvoyée dans les rapports :

- origine locale supposée au point talon/AHP ;
- `x` = distance horizontale talon → point H, vers l’arrière ;
- `z` = hauteur du point H au-dessus du talon ;
- relation sagittale : la coordonnée latérale est ignorée.

Cette interprétation est cohérente avec les axes du fichier mais n’est pas
certifiée par une métadonnée normative. Les statuts `ON_RELATION`,
`NEAR_RELATION` et `OUTSIDE_RELATION` sont donc des diagnostics de distance,
pas des verdicts de conformité. Si le talon est heuristique, le rapport le
signale explicitement et ne vaut jamais calibration.

## Objets paramétriques

- `ErgoOffsetPoint` : point œil ou sommet de tête ; propriétés `Percentile`,
  `RG`, `PointKind`, `OffsetX/Y/Z`, `DataFile`, `ReferencePoint`. Il suit le
  `DriverHPoint` au recompute.
- `VisionLine` : ligne sagittale liée à un point œil. `AngleDownDeg` est une
  entrée utilisateur obligatoire ; `Length` est seulement une longueur de
  tracé.
- `ErgoReferenceShape` : géométrie locale stockée dans `SourceShape`, placée
  sur le point H et persistante après save/reload. L’étape 9 l’utilise pour
  l’enveloppe tête H95.

## Commandes AgentBridge / CommandAPI

| Commande | Type | Effet |
|---|---|---|
| `AUTO_DescribeErgoReferenceGeometry` | lecture seule | inventaire relation, douze points et enveloppe H95 |
| `AUTO_EvaluateHPointComfort` | lecture seule | projection du couple point H/talon sur la relation réelle |
| `AUTO_CreateErgoReferencePoint` | transaction | crée un point `F05/H50/H95`, `RG1/RG2`, œil ou sommet de tête |
| `AUTO_PlaceH95HeadEnvelope` | transaction | place le filaire tête H95 sur `DriverHPoint` |
| `AUTO_CreateVisionLine` | transaction + cible | crée une ligne depuis exactement un `ErgoOffsetPoint` de type `Oeil` |

Toutes les commandes constructives supportent le dry-run, produisent une
entrée undo/redo et passent exclusivement par `CommandAPI`. Les commandes de
lecture ne créent ni transaction ni objet.

Exemple :

```python
bridge.execute(
    "AUTO_CreateErgoReferencePoint",
    params={"profile": "H50", "rg": 2, "kind": "Oeil"},
)
bridge.dry_run(
    "AUTO_CreateVisionLine",
    params={"angle_down_deg": 0.0, "length_mm": 5000.0},
    targets=["ErgoEye_H50_RG2"],
)
```

L’angle `0.0` de cet exemple représente seulement une construction
horizontale ; ce n’est ni une recommandation ni une valeur normative.

## Limites et interdictions

- Ne pas qualifier la relation de confort de loi SAE certifiée.
- Ne pas présenter un résultat obtenu avec le talon heuristique comme une
  calibration.
- Ne pas créer d’angle de vision par défaut présenté comme anthropométrique.
- Ne pas transformer l’enveloppe filaire H95 en volume réglementaire.
- Ne pas inventer de mannequin corps F05/H95 : seuls leurs points de référence
  sont présents dans ce dépôt.
- Ne pas importer `FreeCADGui`, PySide ou Qt dans `Automotive/ergonomics`.

## Vérification

Tests automatisés : `tests/test_ergo_reference_geometry.py`.

Smoke test FreeCADCmd :

```powershell
& "<FreeCAD>\bin\FreeCADCmd.exe" <repo>\scripts\ergonomics_smoke.py
```

Le marqueur final attendu reste `ERGO_SMOKE_OK`.
