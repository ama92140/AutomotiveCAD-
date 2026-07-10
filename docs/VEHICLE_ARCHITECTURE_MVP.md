# Vehicle Architecture Tools MVP (étape 6)

Mise à jour : 2026-07-10. Socle métier d'architecture véhicule utilisable
par CommandAPI et AgentBridge. Aucun LLM branché.

## Conventions (alignées sur l'existant — ISO 4130)

Le workbench Automotive utilise déjà ISO 4130 (`features/obj_axis_system.py`) ;
le MVP adopte LA MÊME convention plutôt que d'en introduire une seconde :

- unités internes : **mm** ;
- **X+ vers l'AVANT** du véhicule ; **X = 0 : essieu ARRIÈRE** ;
- **Y+ vers la gauche** ; Y = 0 : plan de symétrie longitudinal ;
- **Z+ vertical haut** ; Z = 0 : sol.

Ces conventions sont portées par les propriétés `OriginConvention` et
`AxisConvention` du VehicleContext (lecture seule).

## Modèle

```
VehicleContext (App::FeaturePython, unique par document)
  ProjectName, VehicleCode, Wheelbase, TrackFront, TrackRear,
  FrontOverhang, RearOverhang, GroundClearance, WheelRadius, WheelWidth
    │  (App::PropertyLink — recompute par le DAG FreeCAD)
    ├─ VehicleAxisX/Y/Z          (lignes)
    ├─ PlaneY0 / PlaneGround / PlaneFrontAxle / PlaneRearAxle (plans)
    ├─ WheelFL/FR/RL/RR          (cylindres — POSITION CALCULÉE du contexte :
    │                             X = empattement (avant) ou 0 (arrière),
    │                             Y = ±voie/2, Z = rayon)
    └─ DriverHPoint / DriverHeelPoint (vertex éditables via X/Y/Z)
```

Changer `Wheelbase` sur le contexte + recompute → les roues, plans et axes
se repositionnent (testé, y compris après save/reload).

Tous les objets sont rangés dans le groupe `VehicleArchitecture`.
Fichiers : `Automotive/features/obj_vehicle_context.py` et
`obj_vehicle_references.py` (builders purs, ViewProviders par défaut —
aucun risque headless).

Cohabitation : l'objet `AutomotiveVehicle` existant (AUTO_NewVehicle,
dialogue GUI) n'est PAS modifié — le VehicleContext MVP est le référentiel
léger pour les agents ; la convergence des deux modèles est un chantier
ultérieur documenté ici.

## Commandes (toutes dans AgentBridge.list_tools())

| Commande | Effet | Tags |
|---|---|---|
| AUTO_CreateVehicleContext | Crée le contexte (1 max/document) | vehicle, architecture |
| AUTO_UpdateVehicleContext | Met à jour LES CLÉS FOURNIES seulement | vehicle, architecture |
| AUTO_CreateVehicleReferences | Axes + 4 plans (idempotent) | …, reference |
| AUTO_CreateWheelReferences | 4 roues paramétriques | …, reference |
| AUTO_CreateDriverHPoint | Point H conducteur MVP | …, ergonomics_mvp |
| AUTO_CreateDriverHeelPoint | Point talon conducteur MVP | …, ergonomics_mvp |
| AUTO_DescribeVehicleArchitecture | Résumé JSON (LECTURE SEULE, dans RunReport.message) | vehicle, architecture |

Défauts MVP des points (heuristiques ÉDITABLES, pas des valeurs SAE
validées) : point H à 48 % de l'empattement devant l'essieu arrière,
Y=+370 (conducteur à gauche), Z=550 ; talon 350 mm devant le point H, Z=130.
`x/y/z` surchargeables à la création, propriétés modifiables ensuite.
VODM : non implémenté (aucun usage existant dans le dépôt).

## Exemples

```python
from automotive_core.agent_bridge import AgentBridge
bridge = AgentBridge(App.ActiveDocument, agent_name="architecte")

# Dry-run : rien n'est créé, aucune transaction
r = bridge.dry_run("AUTO_CreateVehicleContext", params={"wheelbase": 2800.0})
# → ok=True, would_create=['VehicleContext']

# Exécution (chaque commande = 1 entrée d'undo)
bridge.execute("AUTO_CreateVehicleContext", params={"project_name": "Berline X"})
bridge.execute("AUTO_CreateVehicleReferences")
bridge.execute("AUTO_CreateWheelReferences")
bridge.execute("AUTO_CreateDriverHPoint")

# Itération : l'agent modifie l'empattement, tout suit
bridge.execute("AUTO_UpdateVehicleContext", params={"wheelbase": 3000.0})

# Lecture pour le raisonnement de l'agent
import json
summary = json.loads(bridge.execute("AUTO_DescribeVehicleArchitecture").message)
```

## Limites actuelles

- Géométrie volontairement schématique (lignes/plans/cylindres/vertex) —
  objectif structurel, pas esthétique.
- Positions de points de package = heuristiques MVP, à valider métier
  (SAE J1100/H-point machine) avant tout usage réglementaire.
- Pas de VODM, pas de mannequin, pas de packages moteur/batterie.
- Deux modèles véhicule coexistent (AutomotiveVehicle GUI / VehicleContext
  MVP) — convergence à planifier.
- `would_create` du dry-run ne liste pas le groupe `VehicleArchitecture`
  créé à la première exécution (prédiction déclarative).
