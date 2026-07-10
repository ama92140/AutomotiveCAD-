# Bilan ergonomique traçable — étape 10

L’étape 10 transforme l’état ergonomique du document FreeCAD en un bilan
structuré exploitable par un ingénieur, une archive projet ou un futur agent
ergonome. Elle n’ajoute aucune donnée anthropométrique et ne remplace aucune
validation normative.

## Contrat du rapport

- schéma : `automotive.ergonomics.report` ;
- version : `1` ;
- évaluation normative : toujours `NOT_ASSESSED` dans cette étape ;
- formats exportés : JSON UTF-8 canonique et HTML autonome ;
- aucune transaction FreeCAD et aucun objet créé pendant la génération ;
- aucun moteur PDF implicite ou dépendance externe.

Le rapport contient :

- document, véhicule et `VehicleContext` ;
- profil occupant, rang et côté ;
- point H et origine de sa valeur ;
- point talon et indicateur heuristique ;
- diagnostic de distance à la relation de confort ;
- mannequins placés ;
- points œil/sommet de tête ;
- lignes de vision, avec `angle_source=USER` et `normative=false` ;
- enveloppe tête H95 ;
- inventaire synthétique `ergo_data` ;
- contrôles, avertissements, données manquantes et disclaimer.

## Statuts

- `INCOMPLETE` : aucun point H exploitable ;
- `READY_WITH_LIMITATIONS` : bilan générable, avec limites explicites ;
- `NOT_ASSESSED` : aucune conformité normative n’a été évaluée.

Les contrôles `joint_angles` et `allocated_volumes` restent
`NOT_AVAILABLE` tant que le dépôt ne contient pas respectivement un mapping
vérifié des landmarks articulaires et des volumes STEP exploitables.

## Commandes AgentBridge

### Construire sans écrire de fichier

```python
result = bridge.execute("AUTO_BuildErgonomicsReport")
report = json.loads(result.message)
```

Cette commande est strictement en lecture seule : objets et pile undo restent
inchangés.

### Exporter JSON + HTML

```python
result = bridge.execute(
    "AUTO_ExportErgonomicsReport",
    params={"folder": r"D:\Rapports", "basename": "projet_X_ergo"},
)
paths = json.loads(result.message)["files"]
```

Avec `folder=""`, le dossier par défaut est
`<UserAppData>/Automotive/Reports`. Le nom de fichier est nettoyé contre les
séparateurs et traversées de chemin.

## Sécurité et limites

- toutes les valeurs HTML sont échappées ;
- écritures atomiques par fichier temporaire puis remplacement ;
- le JSON conserve les sources et avertissements ;
- aucune affirmation SAE, réglementaire ou biomécanique ;
- aucun calcul d’angle articulaire à partir d’arêtes non identifiées ;
- aucun PDF tant qu’un moteur reproductible n’est pas choisi et testé.

## Vérification

- tests : `tests/test_ergonomics_reporting.py` ;
- runner : `run_freecad_tests.py` ;
- smoke : `scripts/ergonomics_smoke.py`, marqueur final `ERGO_SMOKE_OK`.
