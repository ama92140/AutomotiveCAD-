# Exigences et homologation — étape 29

Cette étape fournit une traçabilité locale et persistante entre exigences,
géométrie, calculs, preuves et rapports. Elle complète le fil numérique et la
porte de diffusion, sans prétendre produire une certification officielle.

## Objets

- `RequirementSet` : source documentaire, version des règles et périmètre.
- `Requirement` : texte, criticité, méthode, critère d'acceptation et statut.
- `RequirementTraceLink` : lien typé vers un artefact avec empreinte SHA-256.
- `HomologationCase` : dossier interne regroupant plusieurs jeux d'exigences.

Une exigence complète et approuvée doit posséder les quatre rôles suivants :

```text
Exigence → GEOMETRY → CALCULATION → EVIDENCE → REPORT
```

Le cycle d'une exigence est `DRAFT → APPROVED → RETIRED`. L'approbation exige
un critère d'acceptation explicite. Les sources réglementaires ou internes ne
sont jamais déduites : elles doivent être renseignées et versionnées.

## Commandes headless

- `AUTO_CreateRequirementSet`
- `AUTO_CreateRequirement`
- `AUTO_TransitionRequirement`
- `AUTO_LinkRequirementArtifact`
- `AUTO_DescribeTraceabilityMatrix`
- `AUTO_CreateHomologationCase`
- `AUTO_EvaluateHomologationCase`

Un dossier non évalué ou `BLOCKED` bloque la porte de diffusion dès qu'un
dossier existe dans le document. Une preuve modifiée après sa liaison invalide
également la matrice. Le verdict `PASS` signifie uniquement que la
matrice interne est complète ; il ne vaut ni réception administrative, ni
homologation réglementaire.

## Validation

```powershell
& "$fc\FreeCADCmd.exe" "$repo\run_freecad_tests.py"
& "$fc\FreeCADCmd.exe" "$repo\scripts\compliance_smoke.py"
```

Le smoke doit finir par `COMPLIANCE_SMOKE_OK`.
