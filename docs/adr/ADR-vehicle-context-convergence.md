# ADR — Convergence AutomotiveVehicle ↔ VehicleContext

- Statut : accepté (étape 7, 2026-07-10)
- Contexte : deux modèles véhicule coexistent depuis l'étape 6.

## Problème

1. `AutomotiveVehicle` (`AutomotiveType='Vehicle'`) — modèle GUI historique,
   riche (~50 propriétés : géométrie, roues détaillées pneu/jante,
   ergonomie Hx/R/vision/accessibilité, CDC, powertrain). Créé par le
   dialogue `AUTO_NewVehicle`. Source de vérité côté humain.
2. `VehicleContext` (`AutomotiveType='VehicleContext'`) — modèle léger
   (étape 6), ~10 propriétés d'architecture. Pilote les objets de référence
   paramétriques (axes/plans/roues). Utilisé par CommandAPI / AgentBridge.

Risque : divergence des paramètres entre ce que voit le GUI et ce que
manipulent les agents.

## Décision

**Court terme (cette étape)** :
- ne PAS casser `AutomotiveVehicle` ni `AUTO_NewVehicle` ;
- `AutomotiveVehicle` reste la **source de vérité** quand il existe ;
- une couche de sync explicite (`vehicle_context_sync.py`) garde cohérents
  les **champs communs** (nom + Wheelbase/TrackFront/TrackRear/
  FrontOverhang/RearOverhang) dans les deux sens ;
- `AUTO_NewVehicle` crée/aligne automatiquement un `VehicleContext` après
  création (protégé, dans sa propre transaction, non bloquant) ;
- l'agent IA utilise `VehicleContext` (léger, headless, paramétrique).

**Moyen terme** :
- `VehicleContext` devient le noyau d'architecture partagé ; les propriétés
  d'architecture d'`AutomotiveVehicle` deviennent des vues/miroirs.
- migration incrémentale des consommateurs GUI vers `VehicleContext` pour
  les champs communs, à mesure que les besoins agents grandissent.

## Stratégie de synchronisation

- Champs synchronisés : uniquement communs ET compatibles (5 longueurs +
  nom). Les champs propres restent intouchés (GroundClearance/VehicleCode
  côté contexte ; ergonomie/pneus/CDC côté véhicule).
- Directions : `legacy_to_context`, `context_to_legacy`, `auto`
  (auto = crée le contexte s'il manque, sinon legacy→context ; le GUI riche
  fait foi).
- La sync ne crée JAMAIS d'`AutomotiveVehicle` (objet lourd réservé au
  dialogue GUI).
- Aucune transaction si rien ne change.

## Ce que chacun utilise

- **Agent IA** : `VehicleContext` via AgentBridge / CommandAPI.
- **GUI humain** : `AutomotiveVehicle` via `AUTO_NewVehicle` et l'éditeur de
  propriétés (inchangé).
- **Pont** : `AUTO_CompareVehicleModels` (diagnostic),
  `AUTO_SyncVehicleContext`, `AUTO_CreateVehicleContextFromLegacyVehicle`.

## Interdits

- Supprimer ou renommer `AutomotiveVehicle`.
- Sync magique cachée hors des commandes explicites (sauf le post-hook
  documenté d'`AUTO_NewVehicle`).
- Créer un `AutomotiveVehicle` depuis la couche agent.
- Écraser un modèle sans direction/option explicite.
- Dupliquer un `VehicleContext` (un seul par document).
