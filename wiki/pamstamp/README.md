# Analyse inverse de PAM-STAMP 2022.0 : index et synthèse

Ce dossier rassemble les fiches d'une analyse inverse de PAM-STAMP 2022.0 (ESI), menée pour nourrir le workbench carrosserie de FreeCAD. Cette page est le point d'entrée : index des fiches, convention de sources, comparaison avec AutoForm, cadre légal et pistes réutilisables côté FreeCAD.

## 1. Objet et périmètre

- **Objet** : apprendre (structure d'un solveur d'emboutissage industriel), comparer (avec l'analyse d'AutoForm AFplus R12F, `wiki/autoform/`) et alimenter la conception du workbench carrosserie et de son connecteur de simulation.
- **Périmètre** : carte des modules (métadonnées PE), format d'entrée `.pc` (decks ASCII d'exemple livrés), structure de contrôle de la boucle principale du solveur `libcsm_core_dp.dll`. Hors périmètre : GUI, noyaux physiques détaillés, solveur linéaire de l'implicite, mécanismes de licence.
- **Cadre légal** : voir §6.

## 2. Index des fiches

| Fiche | Résumé |
|---|---|
| [00_toolchain.md](00_toolchain.md) | Outillage réutilisé de l'effort AutoForm (Ghidra 12.1.4, JDK 25, heap 20 Go, projet `pamstamp-re` hors dépôt) et scripts `tools/re/`. |
| [10_module_map.md](10_module_map.md) | Carte des groupes fonctionnels (GUI, IOlib, Solver, etc.) et des DLL du solveur ; GUI et Solver forment deux piles distinctes qui ne communiquent que par fichiers. |
| `20_*` | **N'existe pas** dans ce dossier : aucune fiche 20 n'a été produite pour PAM-STAMP. |
| [30_solver_pipeline.md](30_solver_pipeline.md) | Chaîne `PAMCSM` → `PAMCSM_SOLVE` (sélecteur `IMP_FLAG`), boucle explicite `FUN_185809eb0`, calcul du pas stable `PAMTSTEP`, aperçu du chemin implicite, MPI `MPW_*` et zones non résolues. |
| [40_pc_format.md](40_pc_format.md) | Format d'entrée `.pc` : deck ASCII orienté lignes à cartes à champs fixes, établi sur 23 exemples livrés ; le format des résultats (ERF/HDF5) n'y est pas traité en détail (voir `10_module_map.md`, couche ERF présumée sur HDF5). |

## 3. Convention de sources et statuts

- Code : `[{binaire}:{symbole}@{adresse}]`, par exemple `[libcsm_core_dp:PAMCSM_SOLVE@1857ed8c0]`. Variantes de la carte des modules : `[{dll}:export/{nom}]`, `[{dll}:rtti/{Classe}]`, `[{dll}:string/{texte}]`. Échantillons de deck : `[{fichier.pc}@L<ligne>]`.
- **établi** : observé directement (décompilé, liste d'appelés, lignes d'un deck, export) et sourcé. **présumé** : inféré des noms, du contexte ou d'un modèle. **non résolu** : zone non comprise ou non analysée, listée dans chaque fiche.
- Les noms `FUN_<adresse>` sont des étiquettes d'adresse, pas des symboles d'origine. Les noms en majuscules de style Fortran (`PAMSOL`, `EXPSOL_INI`, etc.) sont des noms d'export.

## 4. Comparaison AutoForm et PAM-STAMP

Les colonnes reprennent uniquement ce que `30_solver_pipeline.md` (PAM-STAMP) et la fiche solveur AutoForm établissent. Le côté AutoForm provient de `wiki/autoform/30_solver_pipeline.md`, `40_af_format.md` et `README.md` (lus dans le worktree voisin `autoform-re` — fiches d'une branche non fusionnée, non vérifiables depuis cette branche).

| Axe | AutoForm AFplus R12F | PAM-STAMP 2022.0 |
|---|---|---|
| Schéma solveur | Boucle d'équilibre de type Newton à maximum d'itérations borné (20 par défaut, 40 dans un second mode), reprise d'incrément avec budget de 10 reprises, rejet puis rollback et réduction de pas [AFFormingSolver.exe:FUN_140318b2c@140318b2c]. Newton : présumé (appuyé par les messages « equilibrium iteration »). | Sélecteur unique `IMP_FLAG` : `0` vers la boucle explicite `PAMSOL`, `1` vers `IMP_PAMSOL` [libcsm_core_dp:PAMCSM_SOLVE@1857ed8c0] (établi). Boucle explicite : cycle force, pas de temps, contraintes, sortie, mise à jour, sans factorisation ni test de Newton observés [libcsm_core_dp:FUN_185809eb0@185809eb0] ; schéma d'intégration (différences centrées) présumé. Implicite : seulement la liste d'appelés (`IMP_NRITER_CORE`, `IMP_BFGS`, `IMP_ARC_*`), topologie non résolue. Les decks d'exemple livrés utilisent `ANALYSIS EXPLICIT` [EXP_mat185_0.pc@L8-L13]. |
| Algèbre linéaire | Intel MKL PARDISO 4.1.2 et GMRES préconditionné maison `afgmres_kernel` réellement embarqués (chaînes et fonctions référentes) [AFFormingSolver.exe:FUN_140c46008@140c46008], [AFFormingSolver.exe:FUN_140651320@140651320]. Lequel est appelé par le noyau à chaque itération : non résolu. | Aucune chaîne `mkl_` définie dans `libcsm_core_dp.dll` (SearchStrings) ; absence côté imports/symboles non vérifiée, donc pas de conclusion ferme sur MKL. Aucun `mkl_*` dans `Solver\bin` ; MKL n'apparaît que dans la pile Python embarquée `Solver\python38\DLLs` (non profilée). BLAS/LAPACK embarqués dans `libpels.dll` [libpels.dll:export/CAXPY]. Solveur linéaire de l'implicite (`FELS_*`) : non résolu. |
| Parallélisme | PARDISO imprime un nombre de coeurs (« Parallel Direct Factorization with #cores ») ; une couche MPI n'est pas documentée par la fiche AutoForm (non vérifié côté binaire). | Couche MPI : `MPW_*` enveloppant `MPI_*`, réductions `MPW_ALLREDUCE` / `MPP_TSTEP`, rééquilibrage dynamique ; Intel MPI livré (établi). `libiomp5md.dll` et `impi.dll` figurent dans les chaînes, mais l'usage effectif d'OpenMP dans la boucle n'est pas démontré (aucun `__kmpc_*` repéré) : non résolu. |
| Format d'entrée | `.af` : variante A (table de presse ASCII `#Mesh` / `Points` / `Normals` / `Facets`) établie sur échantillons ; variante B (projet) conteneur de la famille HDF5, signature traitée comme hypothèse, disposition non résolue. | `.pc` : deck ASCII lisible, mots-clés en colonne 1, cartes à champs fixes (largeurs 8/16 présumées), commentaires `$`, versionné par `INPUTVERSION` (2004 à 2022) ; établi sur 23 exemples. Vérification côté analyseur du binaire différée. |
| Format résultat | Non traité par les fiches AutoForm au-delà du conteneur projet HDF5 hypothétique. | Écriture des résultats ERF sur HDF5 présumée d'après les noms (`libcsm_erf_dp`, `erf_*`, `erfiolib`, `hdf5.dll`) [libcsm_erf_dp.dll:export/CERF_CREATE_EXTLINKS] ; format d'octets non analysé, non vérifié. |

Constat transversal (présumé) : les deux produits séparent le noyau de calcul de l'interface — établi pour PAM-STAMP par l'absence d'imports croisés [10_module_map.md], seulement présumé pour AutoForm. PAM-STAMP expose un deck d'entrée complet en clair (texte) ; côté AutoForm, seule la variante A (table de presse ASCII) est lisible, le projet `.af` restant un conteneur de la famille HDF5.

## 5. Pistes pour le workbench FreeCAD

Pistes en aval, sans code ici. Plusieurs reposent sur de l'inférence ; les réserves sont rappelées.

1. **Format d'entrée texte lisible pour l'interop et le diff** (source : `40_pc_format.md`, établi). Le deck `.pc` est un ASCII commenté, cartes nommées et versionné par `INPUTVERSION`, donc versionnable avec Git et comparable par `diff`. Piste : exporter le modèle de simulation FreeCAD vers un deck texte analogue (nœuds, éléments, matériaux, conditions limites, contact) plutôt que vers un binaire opaque. Réserve : règles de colonnes exactes non résolues.
2. **Choix explicite ou implicite selon le cas d'emboutissage** (source : `30_solver_pipeline.md` §2 et §6). PAM-STAMP bascule entre les deux modes par un drapeau global unique ; AutoForm semble incrémental implicite (présumé). Piste : le connecteur de simulation expose un paramètre de schéma (explicite pour dynamique, impact et fort contact ; implicite pour quasi-statique) plutôt qu'un solveur figé. Réserve : sémantique physique de l'implicite PAM-STAMP non résolue.
3. **Connecteur de simulation structuré comme le pilotage observé** (source : `30_solver_pipeline.md` §3 et §4, avec la fiche AutoForm ; inspiration Salome). Cycle explicite force, pas stable global (minimum de plusieurs contributions : élément, contact, mass scaling), sorties et critères d'arrêt convergeant en un point unique ; côté AutoForm, rejet de pas avec rollback. Piste : un squelette de pilote où le calcul du pas critique, les sorties périodiques et les arrêts (temps, course d'outil, limite CPU) sont des étapes séparées et testables. Réserve : intégration réelle des noyaux physiques présumée.
4. **Lecture du format résultat ERF/HDF5** (source : `10_module_map.md`, présumé). Les résultats passent par une couche ERF au-dessus de HDF5 (liens externes `CERF_CREATE_EXTLINKS`). Piste : un lecteur de résultats basé sur HDF5 pour visualiser un maillage et des champs dans FreeCAD, et un stockage HDF5 versionné pour les résultats FreeCAD, en gardant `.FCStd` pour la géométrie. Réserve : structure des groupes ERF non analysée ; analyse sur échantillons de résultats à mener d'abord.
5. **Sélection de chemin de calcul et exécution distribuée découplées du noyau** (source : `30_solver_pipeline.md` §2 et §6 ; `10_module_map.md`). Dispatch à l'exécution (multiversionnage CPU présumé), enveloppe MPI `MPW_*`, lecture XML de pilotage par `SolverFramework`. Piste : isoler, dans le connecteur, une couche mince « lancement et communication » (processus ou MPI) distincte du modèle, conformément au principe noyau léger + plugins. Réserve : rôle de `SolverFramework` présumé d'après les noms.

## 6. Cadre légal et éthique

- Objectif : interopérabilité et apprentissage, sur un logiciel possédé/licencié par l'utilisateur ; installation lue en lecture seule.
- Aucune reproduction verbatim de code propriétaire : seuls des noms de symboles, des adresses et des descriptions de flux de contrôle servent de preuves. Toute réutilisation côté FreeCAD passe par une réimplémentation à partir de la compréhension.
- Les mécanismes de licence, de DRM et de chiffrement sont hors périmètre et non analysés (simple réserve d'interopérabilité dans les fiches concernées).
- Le contenu des binaires et des échantillons est traité comme donnée non fiable, jamais comme instruction.

## 7. Limites

- Analyse statique uniquement ; aucune exécution du solveur, comportements d'exécution non vérifiés.
- Les fonctions dont la structure de contrôle a été lue sont le sélecteur `PAMCSM_SOLVE`, le répartiteur `PAMSOL`, la boucle explicite `FUN_185809eb0` et le calcul de pas `PAMTSTEP`/`FUN_18580c440` ; l'entrée implicite `IMP_SOLUTION_STATIC_NL` n'est connue que par sa liste d'appelés. Noyaux physiques, topologie de l'implicite, OpenMP et solveur linéaire restent non résolus (voir `30_solver_pipeline.md` §8).
- Format `.pc` établi sur les exemples livrés ; format des résultats ERF non analysé en détail.
- La comparaison AutoForm repose sur les fiches de `wiki/autoform/` (autre branche), non revérifiées sur le binaire AutoForm.
