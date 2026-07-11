# Simulation fédérée — étape 23

L'étape 23 introduit un contrat persistant pour relier des modèles MBD, FEM,
CFD, système et contrôle. Elle est indépendante de l'étape 22 TechDraw,
explicitement différée.

Le socle décrit les participants, variables, unités, transformations, pas de
communication et horizon temporel. Il audite les signaux manquants, unités
différentes et boucles algébriques, puis produit un manifeste
`automotive-federation-v1`. Il n'exécute aucun solveur.

## FMI

Les FMU FMI 2.x et 3.x sont inspectées statiquement : `modelDescription.xml`,
interfaces Model Exchange/Co-Simulation/Scheduled Execution, variables et
plateformes binaires. Les DLL/SO ne sont jamais chargées. L'inspecteur refuse
traversée ZIP, archive chiffrée, expansion excessive, DTD et entités XML.

## Commandes

- `AUTO_ProbeFMU` ;
- `AUTO_CreateSimulationStudy` ;
- `AUTO_AddSimulationParticipant` ;
- `AUTO_ConnectSimulationSignals` ;
- `AUTO_AuditSimulationFederation` ;
- `AUTO_ExportSimulationManifest`.

## Validation

```powershell
& "$fc\FreeCADCmd.exe" "$repo\run_freecad_tests.py"
& "$fc\FreeCADCmd.exe" "$repo\scripts\simulation_federation_smoke.py"
```

Le smoke doit terminer par `SIMULATION_FEDERATION_SMOKE_OK`.
