# Qualité géométrique et continuité — étape 26

L'étape 26 mesure la continuité réelle entre deux faces : elle ne se contente
pas des propriétés G0/G1/G2 demandées lors de la construction.

L'algorithme choisit les bords les plus proches, aligne leur orientation et
échantillonne écart de position, angle entre normales et différence de
courbures principales. Les tolérances sont explicites et le rapport persistant
classe `NONE`, `G0`, `G1` ou `G2`. Une donnée de courbure absente empêche de
revendiquer G2.

L'audit global vérifie la validité B-Rep, les comptes topologiques, fermeture,
aire/volume, petites arêtes et faces minuscules. Un rapport FAIL bloque la
porte de diffusion de l'étape 24.

Commandes : `AS_AnalyzeSurfaceContinuity`, `AS_AuditSurfaceQuality`,
`AS_DescribeSurfaceQualityReport`, `AS_ExportSurfaceQualityReport`.

```powershell
& "$fc\FreeCADCmd.exe" "$repo\run_freecad_tests.py"
& "$fc\FreeCADCmd.exe" "$repo\scripts\surface_quality_smoke.py"
```

Le smoke doit terminer par `SURFACE_QUALITY_SMOKE_OK`.
