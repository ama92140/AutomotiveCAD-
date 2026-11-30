# FormingWorkbench2

## 1. But et cadre clean-room

FormingWorkbench2 est un nouveau workbench FreeCAD (« Forming 2 ») dont le cœur rejoue **fidèlement la structure de contrôle** des solveurs d'emboutissage rétro-analysés : AutoForm (implicite) et PAM-STAMP (explicite). La fidélité porte sur le **pilotage** (boucles, pas de temps, convergence, arrêts, historique), **pas sur la physique** : le noyau numérique est un substitut simplifié (pseudo-dynamique, cible empirique).

Cadre clean-room : aucun code, aucune table ni aucune constante propriétaire n'est repris. Le code est une réimplémentation à partir de la compréhension de la structure de contrôle décrite dans les fiches RE ([PAM-STAMP](pamstamp/30_solver_pipeline.md), [AutoForm](autoform/30_solver_pipeline.md)). Les valeurs numériques (pas, seuils, budgets) sont **inventées** sauf mention contraire.

## 2. Carte du code

Racine : `FormingWorkbench2/`.

- `solver/base.py` : contrats `SolverInput` / `SolverOutput` / `SolverControls` / `SolverMode` et `SolverAdapter`.
- `solver/history.py` : `SolverHistory` / `SolverEvent`, décimation de l'historique.
- `solver/kernel.py` : noyau pseudo-dynamique, avec cible empirique (pas de physique réelle).
- `solver/stepping.py` : pas stable = minimum de contributions ; raisons d'arrêt.
- `solver/convergence.py` : critères de convergence de type Newton.
- `solver/plugins.py` : points d'extension (hooks) façon AF_API.
- `solver/explicit.py` : moteur explicite (`ExplicitDynamicSolver`).
- `solver/implicit.py` : moteur implicite (`IncrementalImplicitSolver`).
- `deckio/deck.py` : deck lisible (`FORMINGDECK 2`).
- `deckio/results.py` : résultats HDF5 / JSON.
- `model/objects.py` : objets du document, dont `SolverSettings` et `to_input`.
- `model/job.py` : sérialisation du projet et du deck.
- `gui/commands.py` : commandes `F2_*`.
- `gui/panel.py` : panneau d'historique de convergence/pas.
- `gui/widgets.py` : `history_rows` (mise en forme des lignes d'historique).
- `core/config.py`, `core/log.py` : configuration et journalisation.
- `Init.py`, `InitGui.py` : enregistrement du workbench.

## 3. Correspondance structure observée vers code

| Structure observée | Code | Source | Statut |
|---|---|---|---|
| Boucle principale explicite : ordre des appels d'un cycle | `ExplicitDynamicSolver` (`solver/explicit.py`) | [libcsm_core_dp:FUN_185809eb0] | **établi** (ordre des appels) ; sens physique **présumé** |
| Pas stable recalculé à chaque cycle = minimum de contributions | `solver/stepping.py` | [libcsm_core_dp:PAMTSTEP@18580c3f0] | **établi** pour le minimum ; valeurs **inventées** |
| Boucle d'incrément implicite : budget de reprises + Newton borné | `IncrementalImplicitSolver` (`solver/implicit.py`), `solver/convergence.py` | [AFFormingSolver.exe:FUN_140318b2c] | **établi** (budget de reprises, itérations bornées) ; sens physique **présumé** |
| Sélecteur explicite/implicite par drapeau unique | `SolverMode` (`solver/base.py`) | [libcsm_core_dp:PAMCSM_SOLVE@1857ed8c0] (`IMP_FLAG`) | analogue ; lecture du drapeau **établie** |
| Décodage des codes d'arrêt `STOP`/`QUIT`/`EXIT` | raisons d'arrêt (`solver/stepping.py`) | [libcsm_core_dp:FUN_18580c440@18580c440] | décodage **établi** ; sens **présumé** |

Les détails (ordre des étapes, 20 itérations par défaut, rollback d'incrément) sont dans les deux fiches liées ci-dessus.

## 4. Format du deck `FORMINGDECK 2`

Deck texte lisible, **inspiré** du `.pc` PAM-STAMP mais **distinct et documenté** (voir `deckio/deck.py`) : il n'est **pas interchangeable** avec un `.pc` réel (clean-room). L'import/export passe par `F2_ImportDeck` / `F2_ExportDeck`.

## 5. Format des résultats

HDF5 via `h5py` s'il est installé, sinon repli JSON (`deckio/results.py`). Inspiration : ERF de PAM-STAMP et `.af` d'AutoForm, sans compatibilité de format.

## 6. Lancer

- Dans FreeCAD : choisir le workbench « Forming 2 », puis utiliser les commandes `F2_` : `F2_NewProject` (nouveau projet), `F2_SolverSettings` (réglages), `F2_RunSolver` (lancer par mode), `F2_ShowHistory` (historique), `F2_ImportDeck` / `F2_ExportDeck`. Le panneau affiche l'historique de convergence et de pas.
- En headless / tests : `python -m pytest tests/test_formingworkbench2_*.py`. Le cœur `FormingWorkbench2.solver.*` s'importe sans FreeCAD.

## 7. Plugins et limitations

- Le répertoire de plugins (préférence `PluginDirectory`) est **opt-in (vide par défaut)** : tout fichier `.py` qui s'y trouve est **exécuté** (hooks façon AF_API) au lancement du solveur. Il est contrôlé par l'utilisateur, comme en v1.
- Limitation MVP documentée : les objets `Tool` ne sont pas encore sérialisés ni transmis au solveur.
