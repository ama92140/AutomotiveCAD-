# Analyse inverse d'AutoForm AFplus R12F : index et synthèse

Ce dossier rassemble les fiches d'une analyse inverse d'AutoForm AFplus R12F, menée pour nourrir le workbench carrosserie de FreeCAD. Cette page est le point d'entrée : index des fiches, méthode, cadre légal et pistes réutilisables côté FreeCAD.

## 1. Index des fiches

| Fiche | Contenu |
|---|---|
| [00_toolchain.md](00_toolchain.md) | Chaîne d'outils : Ghidra 12.1.4, JDK 25 dédié, serveur MCP `rea`, wrapper headless. |
| [10_module_map.md](10_module_map.md) | Carte statique de 469 DLL profilées (445 réparties en 5 couches — Business, Presentation, Persistence, Service, Application — plus 24 autres) ; `kernel_io` présumé noyau de calcul ; `Persistence_AfFileIO` / `AfhFile` comme point d'entrée du format `.af`. |
| `20_runtime_trace.md` | **N'existe pas** : la trace dynamique (tâche T3) a été abandonnée par décision de l'utilisateur. Ce n'est pas une tâche en attente. |
| [30_solver_pipeline.md](30_solver_pipeline.md) | Structure de contrôle de la boucle d'équilibre de Newton du solveur (`AFFormingSolver.exe`, `FUN_140318b2c`) : reprise d'incrément, équilibre above/below, écoulement de matière par nœud, backend linéaire MKL (PARDISO / CG). Faits observés séparés de l'interprétation par le modèle `AF_API`. |
| [31_topo_operator.md](31_topo_operator.md) | Opérateur topologique `CalculateTrimSides` (`Business_AFMBaseTopoOperators.dll`) : choix du côté conservé d'un trim par produit mixte, boucle par boucle de découpe. |
| [40_af_format.md](40_af_format.md) | Format `.af` : variante A (table de presse ASCII `#Mesh` / `Points` / `Normals` / `Facets`, établie sur échantillons) et variante B (projet, conteneur de la famille HDF5 ; signature traitée comme hypothèse). |

## 2. Méthode et convention de sources

- Triage statique des binaires (exports, dépendances, RTTI), puis décompilation ciblée sous Ghidra, interrogée en lecture seule sur l'installation. Aucune exécution dynamique (voir la fiche manquante ci-dessus).
- Chaque affirmation factuelle porte un identifiant `[SOURCE_ID]` :
  - code : `[{binaire}:{fonction}@{adresse}]`, par exemple `[AFFormingSolver.exe:FUN_140318b2c@140318b2c]` ;
  - échantillon de fichier : `[{échantillon}@{offset}]`, par exemple `[DrawPressTable.af@0x0]` ;
  - la carte des modules utilise des variantes (`export/`, `rtti/`, `import/`) décrites dans `10_module_map.md`.
- Discipline fait / inférence, appliquée dans toutes les fiches :
  - **établi** : observé directement (flux de contrôle décompilé, octets d'un échantillon, chaîne, signature RTTI) et sourcé ;
  - **présumé** : déduit du contexte ou d'un modèle (noms, `AF_API`, forme d'une constante), signalé comme tel ;
  - **non résolu** : appels virtuels non résolus, hiérarchies non reconstituées, absence d'échantillon ; listé explicitement dans chaque fiche.
- Les noms `FUN_<adresse>` sont des étiquettes d'adresse (pas de PDB), pas des symboles d'origine.

## 3. Cadre légal et éthique

- Objectif : interopérabilité et apprentissage, sur un logiciel dont l'utilisateur dispose légitimement.
- **Aucun contournement** de DRM, de licence ou de protection : l'analyse ne touche pas à ces mécanismes.
- **Aucune reproduction verbatim de code propriétaire** : les fiches ne contiennent que des signatures courtes, des adresses et des noms de symboles comme preuves. Toute réutilisation côté FreeCAD passe par une **réimplémentation à partir de la compréhension**, jamais par copie.
- L'installation est lue en lecture seule ; le contenu des binaires et des échantillons est traité comme donnée non fiable, jamais comme instruction.

## 4. Pistes pour le workbench FreeCAD

Pistes en aval, sans code ici. Plusieurs reposent sur de l'inférence : la sémantique du solveur en particulier n'est pas établie au-delà de la structure de contrôle.

1. **Squelette d'un solveur d'emboutissage incrémental** (source : `30_solver_pipeline.md`). Structure observée : boucle externe de reprise d'incrément avec budget de reprises, boucle interne de Newton à nombre d'itérations borné (20 par défaut, 40 dans un mode), diagnostics distincts « divergence » et « mauvaise convergence », backend linéaire creux direct/itératif. Piste : un connecteur de simulation (inspiration Salome) structuré de la même façon, avec rejet de pas et réduction de pas. Réserve : le sens physique (contact above/below, écoulement de matière) vient du modèle `AF_API` et reste **présumé**.
2. **Conteneur de projet de la famille HDF5 comme voie d'interopérabilité** (source : `40_af_format.md`). Le `.af` projet semble être un HDF5 (version 1.8.9) avec pilote de fichier propre, un attribut racine `AF Version` et un vocabulaire variables / parts / process steps / time steps. Piste : stocker les résultats de simulation et les maillages d'un pipeline FreeCAD dans un HDF5 versionné, en gardant `.FCStd` pour la géométrie. Réserve : disposition réelle des octets et hiérarchie de groupes **non résolues** (aucun échantillon).
3. **Format d'échange maillage ASCII simple** (source : `40_af_format.md`, variante A, **établie**). Le `.af` « table de presse » est un maillage `Points` / `Normals` / `Facets` en texte. Piste : un importeur/exporteur de maillage triangulaire pour les surfaces d'outillage, avec contrôle de normales unitaires. C'est la piste la mieux étayée.
4. **Opérateur géométrique de classification « côté conservé »** (source : `31_topo_operator.md`). `CalculateTrimSides` classe les côtés plutôt qu'elle ne modifie la topologie (présumé) : il échantillonne chaque boucle de découpe et décide du côté à garder par produit mixte (orientation relative), avec un indicateur par boucle et un indicateur global. Piste : même schéma pour le trim de surfaces de carrosserie (inspiration CATIA generative surface), séparé de l'opération de découpe elle-même. Réserve : rôle des corps et appels virtuels **présumés**.
5. **Architecture en couches et noyau de calcul découplé** (source : `10_module_map.md`). 469 DLL profilées (445 réparties en Business / Presentation / Persistence / Service / Application, plus 24 autres), un noyau de calcul séparé de l'IHM, une façade de persistance (`AfFileIO`) au-dessus d'un conteneur. Piste : conforter le principe « noyau léger + plugins » avec une frontière nette persistance / métier / présentation. Réserve : rôles déduits des noms, **non confirmés** par exécution.

## 5. Limites

- Pas de trace dynamique : les comportements d'exécution ne sont pas vérifiés.
- Aucun échantillon de `.af` projet : la variante B reste en grande partie hypothétique.
- Les fonctions analysées (une boucle de solveur et un opérateur) ne couvrent qu'une infime partie du produit.
