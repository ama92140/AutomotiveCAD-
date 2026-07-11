# Validation métier des sections — étape 20

L'étape 20 relie les comparaisons géométriques de l'étape 19 aux zones de
l'Architecture Latérale : bavolet, pieds A/B/C, vitre, dévers, zone haute et
portes. Elle produit des verdicts internes traçables sans revendiquer une
conformité réglementaire implicite.

## Jeux de règles

Un `SectionRuleSet` contient : UUID, version, source documentaire obligatoire,
schéma JSON fermé et avertissement d'usage. Aucun seuil constructeur ou
normatif n'est codé en dur. Le schéma `automotive-section-rules-v1` accepte des
bornes min/max et une marge d'avertissement sur les métriques persistées par
`SectionComparison`.

## Verdicts

- `PASS` : toutes les valeurs sont dans les limites et hors marge ;
- `WARN` : valeur admise mais proche d'une limite ;
- `FAIL` : au moins une limite dépassée ;
- `INCOMPLETE` : zone non couverte ou donnée manquante.

Chaque `SectionValidation` lie la comparaison et le jeu de règles, conserve la
zone, l'horodatage UTC, la source/version/UUID des règles, les contrôles
élémentaires et le disclaimer.

## Commandes

- `AUTO_ListSectionZones` ;
- `AUTO_CreateSectionRuleSet` ;
- `AUTO_ValidateSectionAgainstRules` ;
- `AUTO_DescribeSectionValidation` ;
- `AUTO_ExportSectionValidationReport` (`json`, `html`, `both`).

## Validation

```powershell
& "$fc\FreeCADCmd.exe" "$repo\run_freecad_tests.py"
& "$fc\FreeCADCmd.exe" "$repo\scripts\section_validation_smoke.py"
```

Le smoke doit terminer par `SECTION_VALIDATION_SMOKE_OK`.
