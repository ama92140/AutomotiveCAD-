# Convergence des modèles véhicule

Mise à jour : 2026-07-10 (étape 7). Voir aussi
`docs/adr/ADR-vehicle-context-convergence.md`.

## Pourquoi deux modèles

- `AutomotiveVehicle` : modèle GUI historique riche (dialogue AUTO_NewVehicle,
  ~50 propriétés — géométrie, pneus, ergonomie, CDC, powertrain).
- `VehicleContext` : modèle léger (étape 6) pilotant les références
  paramétriques (axes/plans/roues), conçu pour les agents (headless).

Ils répondent à deux usages différents ; on ne les fusionne pas
brutalement. On garde leurs **champs communs** cohérents.

## Rôles

| | AutomotiveVehicle | VehicleContext |
|---|---|---|
| Créé par | AUTO_NewVehicle (dialogue GUI) | AUTO_CreateVehicleContext, sync |
| Utilisé par | GUI humain | Agents (AgentBridge / CommandAPI) |
| Portée | riche (métier complet) | architecture d'ensemble |
| Source de vérité | oui (quand présent) | dérivé du véhicule si présent |

## Champs synchronisés

nom (ProjectName ↔ VehicleName), Wheelbase, TrackFront, TrackRear,
FrontOverhang, RearOverhang. Les autres champs ne sont jamais touchés par
la sync.

## Quelle API l'agent doit utiliser

L'agent utilise **VehicleContext** et les tools d'architecture (étape 6) +
les tools de sync (étape 7). Il ne manipule pas `AutomotiveVehicle`
directement ; s'il en a besoin, il synchronise via `AUTO_SyncVehicleContext`.

## Comment synchroniser

```python
from automotive_core.agent_bridge import AgentBridge
import json
bridge = AgentBridge(App.ActiveDocument, agent_name="architecte")

# 1) Diagnostic (lecture seule)
cmp = json.loads(bridge.execute("AUTO_CompareVehicleModels").message)
# → {has_automotive_vehicle, has_vehicle_context, fields_equal, differences, recommendation}

# 2) Si véhicule GUI seul : créer le contexte depuis lui
bridge.execute("AUTO_CreateVehicleContextFromLegacyVehicle")

# 3) Dry-run d'une sync (rien n'est modifié)
plan = bridge.dry_run("AUTO_SyncVehicleContext", params={"direction": "auto"})
# → would_modify = ['VehicleContext'] si divergence

# 4) Exécuter (annulable)
bridge.execute("AUTO_SyncVehicleContext", params={"direction": "legacy_to_context"})
```

## Risques de divergence

- Modifier l'empattement dans l'éditeur GUI d'AutomotiveVehicle SANS
  re-synchroniser → le contexte (et donc les références agent) reste en
  arrière. Parade : `AUTO_CompareVehicleModels` puis `AUTO_SyncVehicleContext`.
- La sync ne couvre que 5 champs + le nom : les autres paramètres restent
  propres à chaque modèle par conception.

## Stratégie future de migration

Moyen terme : `VehicleContext` devient le noyau d'architecture ; les
propriétés d'architecture d'`AutomotiveVehicle` deviennent des miroirs.
Migration incrémentale des consommateurs GUI, sans big-bang.
