# Benchmark de sections automobiles — étape 19

L'étape 19 industrialise le prototype historique `Automotive_CompareSections`.
Une même coupe X/Y/Z est appliquée à une géométrie interne et à une référence,
puis le résultat est conservé dans le document FreeCAD.

## Chaîne de calcul

1. construction d'un plan centré à la position demandée ;
2. intersection OCCT de chaque Shape avec ce plan ;
3. création de deux `Part::Feature` de section ;
4. mesure des longueurs, boîtes englobantes, centres et aires indicatives ;
5. distances nearest-neighbour symétriques (moyenne, RMS et maximum de
   Hausdorff approximatif) ;
6. persistance du résultat JSON dans un objet `SectionComparison` ;
7. export explicite JSON et/ou HTML, séparé de la transaction CAO.

Les distances sont des approximations par échantillonnage, clairement
identifiées comme telles. Un plan extérieur aux deux objets est refusé sans
laisser d'objet vide.

## Commandes headless

- `AUTO_ExtractSection` : une cible Shape ;
- `AUTO_CompareSections` : deux cibles Shape dans l'ordre interne/référence ;
- `AUTO_DescribeSectionComparison` : lecture seule du JSON persistant ;
- `AUTO_ExportSectionComparisonReport` : export local `json`, `html` ou `both`.

La commande GUI `Automotive_CompareSections` reste disponible et déclare
désormais `AUTO_CompareSections` comme équivalent headless.

## Validation

```powershell
& "$fc\FreeCADCmd.exe" "$repo\run_freecad_tests.py"
& "$fc\FreeCADCmd.exe" "$repo\scripts\section_comparison_smoke.py"
```

Le smoke doit terminer par `SECTION_COMPARISON_SMOKE_OK`.
