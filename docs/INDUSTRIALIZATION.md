# Industrialisation — étape 14

L'étape 14 ouvre la Phase 8 de la feuille de route d'origine. Ce premier lot
industrialise la distribution runtime avant les chantiers i18n, télémétrie et
migration ciblée de GeomKit en C++/pybind11.

## Contrat de release

`release/release.json` est la référence contrôlée pour :

- version applicative : `0.1.0` ;
- FreeCAD minimal : `1.1.0` ;
- licence : `LGPL-2.1-or-later` ;
- dépôt : `https://github.com/ama92140/AutomotiveCAD-` ;
- composants distribués : `Automotive`, `AutomotiveCore`, `AdvancedSurface`.

Le build refuse toute divergence avec `Automotive.py`,
`automotive_core.__version__` et les deux `package.xml`.

## Bundle runtime

La commande suivante construit une archive installable :

```powershell
python scripts\build_release.py
```

Sortie par défaut :

```text
dist/freecad-automotive-0.1.0.zip
```

L'archive contient :

```text
Mod/
├── Automotive/
├── AutomotiveCore/
└── AdvancedSurface/
LICENSE
release-manifest.json
```

Elle exclut automatiquement tests, documentation de développement, caches,
legacy, sources C++ optionnelles, `.env`, fichiers temporaires et
`ColumnAIWorkbench`.

Chaque fichier est listé dans `release-manifest.json` avec sa taille et son
SHA-256. Les chemins sont triés, les dates ZIP fixées et la compression stable :
deux builds du même arbre produisent exactement les mêmes octets.

## Traçabilité Git

Le manifest enregistre le commit et l'état propre/modifié du dépôt. Pour une
release officielle, utiliser :

```powershell
python scripts\build_release.py --strict
```

Le mode strict refuse tout arbre Git modifié. Dans le dépôt de travail actuel,
la suppression locale non commitée de `ColumnAIWorkbench/init.py` doit donc
être résolue séparément avant une release officielle ; elle n'entre jamais
dans le bundle Automotive.

## Vérification indépendante

```powershell
python scripts\verify_release.py dist\freecad-automotive-0.1.0.zip
```

La vérification refuse : chemin absolu ou traversée `..`, doublon, fichier
sensible, composant requis absent, taille ou empreinte modifiée et contenu non
déclaré dans le manifest.

## Installation manuelle Windows

Après vérification, extraire le bundle dans le dossier FreeCAD utilisateur afin
que le dossier `Mod` de l'archive fusionne avec celui-ci :

```text
%APPDATA%\FreeCAD\v1-1\
```

Le résultat doit notamment contenir :

```text
%APPDATA%\FreeCAD\v1-1\Mod\Automotive\Init.py
%APPDATA%\FreeCAD\v1-1\Mod\AutomotiveCore\automotive_core\__init__.py
%APPDATA%\FreeCAD\v1-1\Mod\AdvancedSurface\Init.py
```

## Validation

```powershell
& "$fc\FreeCADCmd.exe" "$repo\run_freecad_tests.py"
& "$fc\FreeCADCmd.exe" "$repo\scripts\release_smoke.py"
```

Le smoke doit finir par `RELEASE_SMOKE_OK`. Il ne modifie pas le dépôt et écrit
ses archives dans le dossier temporaire système.

## Suite de la Phase 8

1. introduire un catalogue i18n Qt sans modifier la logique métier — réalisé
   à l'étape 15 pour le dock IA (FR/EN, repli JSON) ;
2. ajouter une télémétrie locale opt-in, sans prompt ni géométrie — réalisé à
   l'étape 16 au niveau CommandAPI ;
3. mesurer les temps GeomKit/OCCT avant de choisir les fonctions à migrer —
   socle p50/p95 et benchmark smoke réalisé à l'étape 16 ;
4. versionner, auditer et migrer les documents avec copie de récupération —
   réalisé à l'étape 17 (voir `DOCUMENT_LIFECYCLE.md`) ;
5. introduire les assemblages industriels, variantes, BOM et propriétés de
   masse — réalisé à l'étape 18 (voir `ASSEMBLIES.md`) ;
6. industrialiser le benchmark de sections concurrentes et ses rapports —
   réalisé à l'étape 19 (voir `SECTION_COMPARISON.md`) ;
7. appliquer des règles métier sourcées aux zones de sections — réalisé à
   l'étape 20 (voir `SECTION_VALIDATION.md`) ;
8. sécuriser l'interopérabilité CAO et expliciter les limites des formats
   propriétaires — réalisé à l'étape 21 (voir `CAD_INTEROPERABILITY.md`) ;
9. mise en plan et cotation TechDraw — étape 22 différée ;
10. décrire les fédérations MBD/FEM/CFD/système et inspecter FMI — réalisé à
    l'étape 23 (voir `SIMULATION_FEDERATION.md`) ;
11. établir le fil numérique, les baselines et la porte de diffusion — réalisé
    à l'étape 24 (voir `DIGITAL_THREAD.md`) ;
12. ajouter le PDM/PLM local (articles, révisions, verrous et jalons) — réalisé
    à l'étape 25 (voir `PDM_LIGHT.md`) ;
13. mesurer la qualité B-Rep et les continuités G0/G1/G2 — réalisé à l'étape
    26 (voir `SURFACE_QUALITY.md`) ;
14. figer des golden masters et détecter les régressions géométriques — réalisé
    à l'étape 27 (voir `GEOMETRY_REGRESSION.md`) ;
15. automatiser la release Windows et la validation sur copie installée —
    réalisé à l'étape 28 (voir `WINDOWS_RELEASE.md`) ;
16. formaliser les exigences et leur dossier d'homologation traçable — réalisé
    à l'étape 29 (voir `REQUIREMENTS_COMPLIANCE.md`) ;
17. étendre les agents spécialisés, le RAG sourcé et leurs évaluations métier —
    réalisé à l'étape 30 (voir `MULTI_AGENT_SPECIALISTS.md`) ;
18. produire le SBOM et le verdict de readiness de la release candidate —
    réalisé à l'étape 31 (voir `RELEASE_CANDIDATE.md`) ;
19. exécuter la qualification Windows et collecter les preuves réelles — réalisé
    à l'étape 32 (voir `RC_QUALIFICATION.md`) ;
20. publier `v1.0` seulement après revue et approbation humaines des preuves.
