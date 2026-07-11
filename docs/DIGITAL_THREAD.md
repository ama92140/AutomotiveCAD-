# Fil numérique et gestion de configuration — étape 24

L'étape 24 relie les objets CAO, assemblages, imports, validations et études de
simulation dans une gouvernance locale. Elle reste indépendante de TechDraw :
la porte de diffusion indique explicitement que l'étape 22 est différée.

## Baseline

Une `EngineeringBaseline` conserve UUID, révision, commit source optionnel,
liste d'artefacts, snapshot JSON déterministe et SHA-256. La comparaison
détecte objets ajoutés, supprimés ou modifiés, y compris un changement de
géométrie via ses métriques topologiques.

## Demandes de modification

Les `EngineeringChangeRequest` suivent un automate fermé :
`DRAFT → SUBMITTED → APPROVED → IMPLEMENTED`, ou rejet depuis `SUBMITTED`.
Une décision est obligatoire pour approuver ou rejeter.

## Porte de diffusion

La diffusion est bloquée en présence de dérive, ECR non clôturée, validation
de section FAIL/INCOMPLETE, assemblage invalide ou fédération non prête. Une
baseline diffusée conserve le rapport exact ayant autorisé sa diffusion.
Aucune écriture vers un PLM externe n'est effectuée.

## Commandes

- `AUTO_CreateEngineeringBaseline` ;
- `AUTO_CompareEngineeringBaseline` ;
- `AUTO_CreateEngineeringChangeRequest` ;
- `AUTO_TransitionEngineeringChange` ;
- `AUTO_EvaluateReleaseGate` ;
- `AUTO_ReleaseEngineeringBaseline`.

## Validation

```powershell
& "$fc\FreeCADCmd.exe" "$repo\run_freecad_tests.py"
& "$fc\FreeCADCmd.exe" "$repo\scripts\digital_thread_smoke.py"
```

Le smoke doit terminer par `DIGITAL_THREAD_SMOKE_OK`.
