# PDM/PLM léger — étape 25

L'étape 25 fournit un référentiel local dans le FCStd. Elle complète les
baselines de l'étape 24 avec des articles, révisions, statuts, verrous, BOM et
jalons. Elle n'émule pas un serveur Teamcenter, 3DEXPERIENCE ou Windchill.

Chaque `PDMItem` référence l'objet CAO, capture un snapshot SHA-256 et, pour un
assemblage, une BOM récursive. Une nouvelle révision ne peut être créée que
depuis une révision diffusée et conserve le lien `PreviousRevision`.

Les verrous sont locaux et consultatifs : seul le SHA-256 du jeton est stocké,
jamais le jeton. L'historique séquencé ne contient aucun secret. Les statuts
suivent `IN_WORK → FROZEN → RELEASED → OBSOLETE` avec contrôles de dérive et de
verrouillage.

Un jalon est `READY` lorsque ses articles sont diffusés/déverrouillés et sa
baseline optionnelle diffusée. TechDraw reste non requis tant que l'étape 22
est différée.

Commandes : `AUTO_CreatePDMRepository`, `AUTO_RegisterPDMItem`,
`AUTO_LockPDMItem`, `AUTO_UnlockPDMItem`, `AUTO_ComparePDMItem`,
`AUTO_TransitionPDMItem`, `AUTO_CreatePDMRevision`, `AUTO_CreatePDMMilestone`,
`AUTO_EvaluatePDMMilestone`, `AUTO_AchievePDMMilestone`.

```powershell
& "$fc\FreeCADCmd.exe" "$repo\run_freecad_tests.py"
& "$fc\FreeCADCmd.exe" "$repo\scripts\pdm_smoke.py"
```

Le smoke doit terminer par `PDM_SMOKE_OK`.
