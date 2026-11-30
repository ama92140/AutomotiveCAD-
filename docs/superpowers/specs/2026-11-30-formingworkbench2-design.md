# FormingWorkbench2 — solveur d'emboutissage fidèle aux pipelines (design)

**Date :** 2026-11-30
**Statut :** design (en attente de validation humaine)
**Approche retenue :** A (fidélité à l'architecture / au pilotage), avec un volet B léger (entrée lisible + résultats structurés)

## Intention et pourquoi

Créer un **nouveau workbench FreeCAD, `FormingWorkbench2`**, qui reproduit *fidèlement la structure de contrôle* des deux solveurs d'emboutissage rétro-analysés — AutoForm AFplus R12F (implicite) et PAM-STAMP 2022.0 (explicite) — pour **apprendre** comment un solveur industriel est *piloté* (boucles, pas, convergence, arrêts, sorties, hooks utilisateur).

Le but n'est **pas** la précision physique : c'est la fidélité au *pipeline*. Le noyau numérique reste un modèle simplifié (évolution du `PythonFormingSolver` existant), isolé derrière une interface ; la valeur pédagogique est dans l'orchestration observée en RE, pas dans la physique (restée « présumée / non résolue »).

Clean-room strict : aucune reprise de code propriétaire ; on réimplémente *à partir de la compréhension*. Références RE : `wiki/autoform/30_solver_pipeline.md`, `wiki/pamstamp/30_solver_pipeline.md`, `40_pc_format.md`.

## Objectifs

1. **Deux moteurs fidèles à la structure observée**, derrière le contrat `SolverAdapter` :
   - `ExplicitDynamicSolver` (fidèle PAM-STAMP) : boucle de cycles `init → forces (méca/therm/flux) → pas de temps stable = min(contributions) → contraintes → sorties → mise à jour état/temps → fin de cycle`, avec conditions d'arrêt (temps final, course d'outil, limite CPU, capteur/utilisateur). Réf. `[libcsm_core_dp:FUN_185809eb0]`, `[libcsm_core_dp:PAMTSTEP@18580c3f0]`.
   - `IncrementalImplicitSolver` (fidèle AutoForm) : boucle externe de reprise d'incrément (budget de reprises), boucle interne de Newton à itérations bornées, critères de convergence multiples (force/déplacement/énergie), diagnostics « divergence » vs « mauvaise convergence », réduction/rollback de pas. Réf. `[AFFormingSolver.exe:FUN_140318b2c]`.
2. **Sélecteur de mode** explicite/implicite (analogue à `IMP_FLAG`), choisi par job.
3. **Hooks plugin façon AF_API** (clean-room, même esprit que `FormingWorkbench/solver/plugins.py`) : friction, transfert thermique, post par étape.
4. **Historique de résolution exposé** : à chaque itération de Newton ou cycle explicite, on émet pas/résidu/Δt/état — c'est le livrable pédagogique (on *regarde* converger ou évoluer le pas stable).
5. **Entrée lisible** : un deck texte à cartes, *inspiré* du `.pc` (grammaire propre, documentée, non interchangeable avec PAM-STAMP) : `ANALYSIS EXPLICIT|IMPLICIT`, blocs de contrôle (pas de temps, sorties, convergence), sections modèle.
6. **Résultats structurés** par pas/cycle (format décidé plus bas).
7. **Noyau importable sans FreeCAD** (comme l'`adapter` actuel), couvert par **pytest** headless.
8. **GUI workbench** : commandes (nouveau projet, réglages solveur, lancer, voir l'historique, importer/exporter deck) + un panneau d'historique de convergence/pas.

## Non-objectifs

- Pas de **vraie méthode des éléments finis** (approche C) : pas d'assemblage FE, pas de contact réel, pas de maillage solveur.
- Pas de **portage** de code AutoForm/PAM-STAMP ; pas d'analyse de licence/DRM/chiffrement.
- Pas de lecture/écriture des **vrais** fichiers `.af`/`.pc`/ERF propriétaires ; nos formats sont *distincts* et documentés comme tels.
- Pas de **MPI réel** : on modélise la *frontière* « lancement/communication » et des réductions, sans calcul distribué réel.
- On **ne modifie pas** `FormingWorkbench` (on réutilise ses patterns par copie/adaptation, workbench séparé).

## Anti-objectifs (échec même si « ça marche »)

- Présenter les nombres du noyau simplifié comme des **prédictions physiques** d'emboutissage.
- **Coupler** le cœur solveur à l'IHM FreeCAD (il doit rester importable et testable sans GUI).
- Rendre nos decks/résultats **interchangeables** avec les outils propriétaires (brouillerait le clean-room).

## Contraintes (CLAUDE.md)

- Interface et messages **en français** ; code et commentaires **en anglais** ; **PEP8** ; tests **pytest**.
- Priorité **UI/UX** puis modélisation surfacique.
- Compatibilité **.FCStd** (objets `App::FeaturePython` déclaratifs, comme l'existant).
- Au moins 2 alternatives d'architecture (ci-dessous).
- Design informé par la RE : citer `[SOURCE_ID]` là où une structure vient d'un binaire ; discipline établi/présumé.

## Approches considérées

- **A — Fidèle à l'architecture / au pilotage (RETENUE).** Rejoue les pipelines observés (boucles, pas, arrêts, sorties, hooks) avec un noyau numérique simplifié derrière l'interface. Colle à ce que la RE a *réellement établi*, clean-room, faisable, très pédagogique. *Coût moyen.*
- **B — Fidèle aux E/S et au lancement.** Centré sur un deck lisible, un conteneur de résultats, et un driver capable d'appeler un solveur externe via une frontière process/MPI. *Retenu en partie* (objectifs 5–6) mais insuffisant seul : n'illustre pas les boucles solveur, cœur de la demande.
- **C — Vraie physique (FE simplifié).** Éléments finis réels + intégration explicite + contact. Le plus fidèle à la physique, mais chantier de recherche, et la physique n'a **pas** été établie par la RE. *Écarté* (coût/risque).

Raison du choix : l'utilisateur veut *apprendre comment les vrais solveurs fonctionnent* ; or la RE a livré leur **structure de contrôle**, pas leur physique. A reproduit exactement ce savoir, en restant clean-room et testable.

## Le « comment » décidé

### Arborescence (workbench séparé, patterns réutilisés de `FormingWorkbench`)

```
FormingWorkbench2/
  Init.py, InitGui.py, __init__.py        # enregistrement workbench (copie adaptée)
  core/
    config.py                             # ParamGet (préférences)
    log.py                                # logger
    history.py                            # SolverHistory: événements pas/itération (pédagogie)
  solver/
    base.py                               # SolverAdapter, SolverInput/Output, SolverMode
    kernel.py                             # noyau numérique simplifié partagé (évolution de PythonFormingSolver)
    explicit.py                           # ExplicitDynamicSolver (fidèle PAM-STAMP)
    implicit.py                           # IncrementalImplicitSolver (fidèle AutoForm)
    stepping.py                           # calcul du pas stable (min de contributions) + contrôle d'arrêt
    convergence.py                        # critères (force/déplacement/énergie), diagnostics divergence
    plugins.py                            # hooks AF_API-like (copie adaptée)
  io/
    deck.py                               # deck texte lisible (lecture/écriture, grammaire propre)
    results.py                            # conteneur de résultats structuré
  model/
    objects.py                            # App::FeaturePython (réutilise/étend l'existant) + SolverSettings
    job.py                                # (dé)sérialisation projet <-> deck/JSON
  gui/
    commands.py, panels.py, widgets.py    # commandes + panneau d'historique de convergence/pas
  Resources/icons/*.svg
  tests/ (ou tests/ du dépôt)             # pytest headless sur solver/* et io/*
```

### Contrats clés

- `SolverMode = Enum(EXPLICIT, IMPLICIT)`.
- `SolverInput` : matériau, tôle/flan, outils, étapes, réglages (budget de reprises, itérations max, tolérances, contrôles de pas), drawbeads.
- `SolverOutput` : indicateurs finaux (amincissement, déformations majeure/mineure, marge FLD) **+** `SolverHistory` (liste d'événements horodatés : n° de cycle/incrément, n° d'itération, résidu, Δt, décision — converge/rejette/réduit).
- `SolverAdapter.solve(input, progress, history)` — mêmes signatures esprit que l'existant ; `progress` pour l'IHM, `history` pour la pédagogie.
- **Pilote** : `stepping.stable_timestep(state)` renvoie `min(Δt_élément, Δt_contact, Δt_mass_scaling, Δt_thermique)` ; `stepping.stop_reason(state)` décode des causes d'arrêt nommées (fin de temps, course, CPU, capteur, utilisateur) — structure fidèle à `PAMTSTEP`/codes `STOP/QUIT/EXIT`, valeurs **inventées**.

### Noyau numérique (simplifié, clean-room)

Réutilise le modèle empirique de `PythonFormingSolver` (ratio de tirage, amincissement par étape, FLD) comme *fonction de résidu/mise à jour* appelée par les deux boucles. La fidélité est dans **qui appelle quoi et quand**, pas dans l'équation.

### GUI (priorité UI/UX)

- Commandes : `F2_NewProject`, `F2_SolverSettings`, `F2_RunSolver`, `F2_ShowHistory`, `F2_ImportDeck`, `F2_ExportDeck`.
- Panneau **historique de convergence** : tableau/graphe des itérations de Newton (résidu vs tolérance) en implicite, et de l'évolution du pas stable + cycles en explicite. C'est l'écran qui *montre* la fidélité.

## Laissé au réalisateur

- **Grammaire exacte** du deck lisible (cartes, colonnes) — à concevoir, documentée dans `io/deck.py` et une courte fiche `wiki/`.
- **Équations précises** du noyau simplifié (partir de `PythonFormingSolver`, les factoriser en résidu/MàJ).
- **Rendu** du panneau d'historique (tableau seul d'abord ; graphe si simple).
- Icônes/ressources.

## Réponses au contrôle builder (choix du concepteur, tranchés)

1. **Nature du noyau.** `kernel.py` est un **mini-intégrateur pseudo-dynamique** : un état interne (amincissement / déformation par région) **relaxe vers la cible fermée** du modèle empirique (celui de `PythonFormingSolver`). Le *résidu* = écart à l'équilibre/cible ; les contributions de Δt sont **synthétisées** à partir de l'état (taille d'élément, pénalité de contact, plancher de mass-scaling, thermique). Déterministe → convergence/divergence/rollback **reproductibles** ; des fautes injectables déclenchent divergence/mauvaise convergence pour les tests.
2. **Accord explicite/implicite.** Les deux moteurs relaxent vers **la même cible fermée** → indicateurs finaux **égaux à une tolérance près** → **tests croisés** possibles (une réponse, deux chemins).
3. **Indépendance vis-à-vis de `FormingWorkbench`.** v2 est **autonome** : son **propre** registre de plugins, chemin `ParamGet` `…/Mod/FormingWorkbench2`, commandes préfixées `F2_`, noms de types `Proxy` distincts (`Forming2*`), dossier d'icônes propre. **Aucune** compatibilité croisée de plugins ou de `.FCStd` v1↔v2 (évite collisions et couplage).
4. **Hooks plugin.** Registre v2 dédié ; on **garde les noms v1** (`fc_friction`, `fc_init_friction`, `fc_heat_transfer`, `fc_init_heat_transfer`, `fc_one_element_init_post`, `fc_one_element_finish_post`) et on **ajoute** des hooks par incrément/cycle (`fc_pre_increment`, `fc_post_increment`). Les hooks sont **observateurs + renvoient un modificateur** (multiplicateur friction/chaleur) ; **pas de mutation directe** de l'état → déterminisme préservé.
5. **Objets `.FCStd` et source de vérité.** v2 **copie/adapte** les définitions d'objets v1 sous ses propres noms de types (pas d'import de v1). Nouvel objet `SolverSettings` (par projet) : mode, budget de reprises, itérations max, tolérances (force/déplacement/énergie), conditions d'arrêt, contrôles de pas. **Les objets FreeCAD sont la source de vérité** ; le deck est une **vue** import/export (comme le JSON v1). L'**historique n'est pas persisté** dans le `.FCStd` (artefact de run transitoire) ; seuls les indicateurs finaux le sont (objet `SolverResult`), l'historique étant exportable vers le conteneur de résultats.
6. **Arrêts explicites.** Le cœur reçoit un callback `should_cancel()` (arrêt utilisateur) ; limite CPU = **temps horloge** (secondes) ; capteurs = **arrêts à seuil scalaire** définis dans `SolverSettings` (p. ex. stopper si amincissement > X). Minimal mais réel.
7. **Historique et exécution GUI.** Historique **plafonné** (nombre d'événements max + décimation, configurable). MVP : solveur lancé **en synchrone** avec `progress` ; historique affiché **après** la run ; annulation via le drapeau fourni par `progress`. (Thread + affichage live = amélioration ultérieure, hors MVP.)
8. **Deck.** Round-trip **sans perte** sur les champs couverts ; porte un **tag de version** (`FORMINGDECK 2`) ; couvre **tout le job** (paramètres géométrie, matériau, étapes, drawbeads + blocs de contrôle). La grammaire exacte reste au réalisateur.
9. **Traçabilité RE.** Les commentaires de code citent `[SOURCE_ID]` et marquent **établi / présumé** (CLAUDE.md) ; le réalisateur **vérifie les citations** contre `wiki/*/30_solver_pipeline.md` courant. Squelettes de boucle = *établi* ; sens physique = *présumé* (à dire en commentaire).

**Choix mineur tranché :** tests dans le `tests/` du dépôt, préfixe `test_formingworkbench2_*` (cohérent avec l'existant).

## Décisions prises avec l'utilisateur

1. **Portée de la v1 : les deux moteurs** (explicite PAM-STAMP **+** implicite AutoForm) d'emblée, avec le sélecteur de mode ; livrés et revus **tâche par tâche**.
2. **Résultats : HDF5 si `h5py` est disponible, repli JSON automatique** sinon. `h5py` est une dépendance **optionnelle** (jamais requise pour lancer le workbench ni pour les tests, qui doivent passer en repli JSON).
