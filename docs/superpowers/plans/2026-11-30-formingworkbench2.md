# FormingWorkbench2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Un nouveau workbench FreeCAD `FormingWorkbench2` dont le cœur rejoue *fidèlement la structure de contrôle* des solveurs d'emboutissage AutoForm (implicite) et PAM-STAMP (explicite), clean-room.

**Architecture:** Cœur solveur en **Python pur importable sans FreeCAD** (`solver/`, `io/`) couvert par pytest ; couche FreeCAD (`model/`, `gui/`, `Init*.py`) par-dessus. Deux `SolverAdapter` (explicite/implicite) pilotent un **noyau pseudo-dynamique** qui relaxe vers la réponse d'un modèle empirique partagé ; un **historique** de convergence/pas est exposé. Entrée = deck texte lisible ; sorties = conteneur HDF5 (si `h5py`) sinon JSON.

**Tech Stack:** Python 3 (PEP8), dataclasses, pytest ; FreeCAD (`App::FeaturePython`, `Gui.Workbench`, `ParamGet`, PySide) ; `h5py` **optionnel**.

**Spec:** [docs/superpowers/specs/2026-11-30-formingworkbench2-design.md](../specs/2026-11-30-formingworkbench2-design.md)

## Global Constraints

- Interface et messages **en français** ; code et commentaires **en anglais** ; **PEP8**.
- **Clean-room** : aucun code propriétaire ; commentaires citant une structure RE portent `[SOURCE_ID]` et le statut **établi/présumé** (squelette de boucle = établi ; sens physique = présumé).
- `solver/*`, `io/*` **n'importent jamais FreeCAD** (doivent s'importer et se tester headless).
- **Indépendance v1** : ne pas modifier `FormingWorkbench/` ; registre/plugins/`ParamGet`/commandes/types **propres** à v2 (pas de collision).
- `h5py` est **optionnel** : workbench et tests fonctionnent sans lui (repli JSON).
- Tests : `tests/`, préfixe `test_formingworkbench2_*`. Commits fréquents.

## Review Focus

- **`h5py` absent** → `io/results.write_results` doit basculer en JSON sans erreur. Test dans Task 7 forçant l'absence de `h5py`.
- **Déterminisme** → mêmes entrées ⇒ sorties + historique identiques (noyau et deux moteurs). Test dans Task 5 et Task 6 (double run, égalité stricte).
- **Accord inter-moteurs** → explicite et implicite donnent les mêmes indicateurs finaux à une tolérance près sur le même deck. Test dans Task 6.
- **Annulation en cours** → `should_cancel` renvoyant vrai stoppe proprement, `stop_reason == "USER"`, sortie partielle cohérente. Test dans Task 5.
- **Import FreeCAD interdit dans le cœur** → importer `FormingWorkbench2.solver.*` et `.io.*` avec FreeCAD indisponible ne doit rien casser. Test dans Task 1 (garde d'import).

---

### Task 1: Contrats de base + historique (fondation cœur headless)

**Files:**
- Create: `FormingWorkbench2/__init__.py`, `FormingWorkbench2/solver/__init__.py`, `FormingWorkbench2/solver/base.py`, `FormingWorkbench2/solver/history.py`
- Test: `tests/test_formingworkbench2_base.py`

**Interfaces:**
- Produces:
  - `SolverMode(Enum)` = `EXPLICIT`, `IMPLICIT`.
  - `@dataclass SolverControls` : `mode: SolverMode`, `restart_budget: int = 10`, `max_iterations: int = 20`, `force_tol: float = 1e-3`, `disp_tol: float = 1e-3`, `energy_tol: float = 1e-4`, `stop_time: float = 1.0`, `stop_stroke: float = 0.0`, `cpu_limit_s: float = 0.0`, `sensor_thinning_max: float = 0.0`, `dt_safety: float = 0.9`, `max_events: int = 5000`.
  - `@dataclass SolverInput` : `material: dict`, `sheet: dict`, `blank: dict`, `tools: list`, `steps: list`, `drawbeads: list`, `controls: SolverControls`.
  - `@dataclass SolverOutput` : `major_strain, minor_strain, thinning_percent, fld0, safety_margin, draw_ratio: float`, `stop_reason: str`, `history: "SolverHistory"`, `as_dict() -> dict`.
  - `@dataclass SolverEvent` : `phase: str` (`"cycle"`|`"iteration"`), `index: int`, `sub_index: int`, `residual: float`, `dt: float`, `decision: str`, `time: float`.
  - `class SolverHistory`: `append(event: SolverEvent) -> None` (plafonne à `max_events` par **décimation** : au-delà, ne garde qu'un événement sur N), `rows() -> list[dict]`, `__len__`.
  - `class SolverAdapter(ABC)`: attribut `name: str` ; `solve(data: SolverInput, progress=None, should_cancel=None, history=None) -> SolverOutput` (abstrait).

- [ ] **Step 1: Write the failing test** — `tests/test_formingworkbench2_base.py`
  - `test_mode_enum()` : `SolverMode.EXPLICIT != SolverMode.IMPLICIT`.
  - `test_history_decimates()` : créer `SolverHistory(max_events=100)`, appender 10_000 events ; `len(h) <= 100` et `h.rows()[0]["index"] == 0`.
  - `test_output_as_dict()` : `SolverOutput(...).as_dict()["ThinningPercent"]` présent.
  - `test_core_imports_without_freecad()` : `import FormingWorkbench2.solver.base, FormingWorkbench2.solver.history` réussit (ces modules ne référencent pas `FreeCAD`).
- [ ] **Step 2: Run to verify FAIL** — `pytest tests/test_formingworkbench2_base.py -v` → ModuleNotFound.
- [ ] **Step 3: Implement** les dataclasses/enum/ABC dans `solver/base.py` et `SolverHistory`/`SolverEvent` dans `solver/history.py`. `__init__.py` expose `get_module_path()` (pur, `os.path.dirname(__file__)`), sans importer FreeCAD au niveau module.
- [ ] **Step 4: Run to verify PASS**.
- [ ] **Step 5: Commit** — `feat(forming2): headless solver base contracts and history`.

### Task 2: Noyau pseudo-dynamique simplifié (headless)

**Files:**
- Create: `FormingWorkbench2/solver/kernel.py`
- Test: `tests/test_formingworkbench2_kernel.py`

**Interfaces:**
- Consumes: `SolverInput` (Task 1).
- Produces:
  - `target_indicators(data: SolverInput) -> dict` : réponse **fermée** (réutilise les formules empiriques de `FormingWorkbench/solver/adapter.py:PythonFormingSolver` — draw ratio, amincissement par étape, déformations, FLD) ; clés `major_strain, minor_strain, thinning_percent, fld0, safety_margin, draw_ratio`.
  - `@dataclass KernelState` : indicateurs courants + `time: float`.
  - `initial_state(data) -> KernelState` (indicateurs à zéro).
  - `residual(state, target) -> float` : norme de l'écart aux indicateurs cible (≥ 0).
  - `advance(state, target, dt, relax: float = 1.0) -> KernelState` : relaxe les indicateurs vers `target` d'un facteur `~relax*dt` (déterministe, monotone).
  - `dt_contributions(state, controls) -> dict` : `{"element","contact","mass_scaling","thermal"}`, toutes > 0, dérivées de l'état/des contrôles. Commentaire `[SOURCE_ID]` renvoyant à `wiki/pamstamp/30_solver_pipeline.md` (pas stable = min de contributions, *établi* ; valeurs *inventées*).

- [ ] **Step 1: Write the failing test**
  - `test_target_matches_empirical()` : sur un `SolverInput` type, `target_indicators` reproduit (à 1e-9) le résultat du modèle v1 recalculé à la main dans le test (valeurs figées).
  - `test_residual_monotone_decrease()` : en itérant `advance`, `residual` décroît strictement et tend vers 0.
  - `test_dt_contributions_positive()` : toutes les contributions > 0.
  - `test_kernel_deterministic()` : deux exécutions ⇒ mêmes nombres.
- [ ] **Step 2: Run FAIL**.
- [ ] **Step 3: Implement** `kernel.py`. Relaxation : `new = cur + relax*dt*(target-cur)` bornée.
- [ ] **Step 4: Run PASS**.
- [ ] **Step 5: Commit** — `feat(forming2): simplified pseudo-dynamical kernel`.

### Task 3: Pas stable + convergence (headless)

**Files:**
- Create: `FormingWorkbench2/solver/stepping.py`, `FormingWorkbench2/solver/convergence.py`
- Test: `tests/test_formingworkbench2_stepping.py`, `tests/test_formingworkbench2_convergence.py`

**Interfaces:**
- Consumes: `KernelState`, `SolverControls`, `dt_contributions` (Task 2).
- Produces:
  - `stepping.stable_timestep(contribs: dict, controls) -> float` = `controls.dt_safety * min(contribs.values())`. `[SOURCE_ID]` PAMTSTEP.
  - `stepping.stop_reason(state, controls, elapsed_s: float, cancelled: bool) -> str|None` : renvoie `"USER"`, `"CPU"`, `"END_TIME"`, `"STROKE"`, `"SENSOR"` ou `None`, dans cet ordre de priorité. `[SOURCE_ID]` codes STOP/QUIT/EXIT (*établi* : décodage de mots d'arrêt ; *présumé* : sens).
  - `convergence.Status(Enum)` = `CONVERGED, ITERATING, DIVERGED, BAD_CONVERGENCE`.
  - `convergence.evaluate(residual: float, prev_residual: float|None, iteration: int, controls) -> Status` : convergé si `residual < force_tol` ; divergé si `residual > prev_residual` (remontée) ; mauvaise convergence si `iteration >= max_iterations` sans converger ; sinon itère.

- [ ] **Step 1: Write failing tests**
  - `test_stable_timestep_is_safety_times_min()`.
  - `test_stop_reason_priority()` : `cancelled=True` ⇒ `"USER"` même si le temps est atteint ; dépassement CPU ⇒ `"CPU"` ; `time>=stop_time` ⇒ `"END_TIME"` ; amincissement>seuil ⇒ `"SENSOR"` ; sinon `None`.
  - `test_convergence_transitions()` : résidu sous tol ⇒ `CONVERGED` ; résidu remonte ⇒ `DIVERGED` ; `iteration>=max` ⇒ `BAD_CONVERGENCE` ; sinon `ITERATING`.
- [ ] **Step 2: Run FAIL**. **Step 3: Implement**. **Step 4: Run PASS**.
- [ ] **Step 5: Commit** — `feat(forming2): stable timestep, stop reasons and convergence criteria`.

### Task 4: Registre de plugins (headless, esprit AF_API)

**Files:**
- Create: `FormingWorkbench2/solver/plugins.py`
- Test: `tests/test_formingworkbench2_plugins.py`

**Interfaces:**
- Produces:
  - `CALLBACK_NAMES` = v1 (`fc_friction_data_size, fc_init_friction, fc_friction, fc_init_heat_transfer, fc_heat_transfer, fc_one_element_init_post, fc_one_element_finish_post`) **+** `fc_pre_increment, fc_post_increment`.
  - `class PluginRegistry` : `register_module(mod)`, `load_directory(dir) -> int`, `call(name, *args, **kwargs) -> list`, `clear()`. **Instance dédiée v2** `REGISTRY` (pas celle de v1).
  - Impl. par défaut no-op ; `fc_friction` retourne `1.0` (multiplicateur). Docstring mappant AF_API, en précisant « observer + modificateur, pas de mutation d'état ».

- [ ] **Step 1: Write failing tests**
  - `test_registry_is_isolated_from_v1()` : `FormingWorkbench2.solver.plugins.REGISTRY is not FormingWorkbench.solver.plugins.REGISTRY` (import v1 protégé par `try`).
  - `test_friction_modifier_collected()` : enregistrer un module `fc_friction(ctx)->0.5` ; `call("fc_friction", {...})` contient `0.5`.
  - `test_load_directory(tmp_path)` : écrire un `.py` plugin ; `load_directory` == 1 et le hook tire.
  - `test_new_increment_hooks_present()` : `"fc_pre_increment"` et `"fc_post_increment"` dans `CALLBACK_NAMES`.
- [ ] **Step 2: FAIL**. **Step 3: Implement** (adapté de v1, registre propre). **Step 4: PASS**.
- [ ] **Step 5: Commit** — `feat(forming2): isolated AF_API-style plugin registry`.

### Task 5: Moteur explicite (headless, fidèle PAM-STAMP)

**Files:**
- Create: `FormingWorkbench2/solver/explicit.py`
- Test: `tests/test_formingworkbench2_explicit.py`

**Interfaces:**
- Consumes: Tasks 1–4.
- Produces: `class ExplicitDynamicSolver(SolverAdapter)` (`name = "ExplicitDynamic/1"`).
  - Boucle de cycles (`[SOURCE_ID]` `[libcsm_core_dp:FUN_185809eb0]`, *établi* pour l'ordre) : `init → forces (kernel target + hooks friction/heat) → dt = stepping.stable_timestep(kernel.dt_contributions) → constraints → output (history.append phase="cycle") → kernel.advance → stop_reason`. Appelle `fc_pre_increment`/`fc_post_increment`.
  - Renvoie `SolverOutput` : indicateurs finaux = `target_indicators`, `stop_reason` renseigné, `history` rempli.

- [ ] **Step 1: Write failing tests**
  - `test_explicit_converges_to_target()` : `out = ExplicitDynamicSolver().solve(data)` ; `out.thinning_percent == pytest.approx(kernel.target_indicators(data)["thinning_percent"], rel=1e-6)`.
  - `test_explicit_history_has_cycles()` : `len(out.history) >= 1` ; résidu décroissant d'un cycle à l'autre ; `dt > 0`.
  - `test_explicit_stop_reason_end_time()` : run normal ⇒ `out.stop_reason == "END_TIME"`.
  - `test_explicit_cancel()` : `should_cancel=lambda: True` ⇒ `out.stop_reason == "USER"`, sortie partielle cohérente (pas d'exception).
  - `test_explicit_deterministic()` : deux runs ⇒ `out.as_dict()` identiques et `history.rows()` identiques.
- [ ] **Step 2: FAIL**. **Step 3: Implement**. **Step 4: PASS**.
- [ ] **Step 5: Commit** — `feat(forming2): explicit dynamic solver (PAM-STAMP-faithful loop)`.

### Task 6: Moteur implicite (headless, fidèle AutoForm) + accord inter-moteurs

**Files:**
- Create: `FormingWorkbench2/solver/implicit.py`
- Test: `tests/test_formingworkbench2_implicit.py`

**Interfaces:**
- Consumes: Tasks 1–4 ; `ExplicitDynamicSolver` (Task 5, pour le test d'accord).
- Produces: `class IncrementalImplicitSolver(SolverAdapter)` (`name = "IncrementalImplicit/1"`).
  - Boucle externe d'incréments avec `restart_budget` ; boucle interne de Newton bornée par `max_iterations` ; `convergence.evaluate` à chaque itération (history.append phase="iteration") ; sur `DIVERGED`/`BAD_CONVERGENCE` : **réduction de pas + rollback** consommant le budget. `[SOURCE_ID]` `[AFFormingSolver.exe:FUN_140318b2c]` (*établi* : budget de reprises + Newton borné ; *présumé* : sens physique).
  - Paramètre de test `fault: callable|None` injectant une remontée de résidu pour forcer divergence.

- [ ] **Step 1: Write failing tests**
  - `test_implicit_converges_to_target()`.
  - `test_implicit_history_has_iterations()` : events `phase="iteration"` avec résidu décroissant dans un incrément convergent.
  - `test_implicit_rollback_on_fault()` : avec `fault` forçant une divergence une fois, l'historique montre une décision `"rollback"` et le budget décrémente, puis converge.
  - `test_implicit_budget_exhaustion()` : `fault` permanent ⇒ `out.stop_reason == "NO_CONVERGENCE"` sans boucle infinie.
  - `test_cross_engine_agreement()` : `ExplicitDynamicSolver().solve(data)` et `IncrementalImplicitSolver().solve(data)` donnent `thinning_percent`/`major_strain` égaux à `rel=1e-3`.
- [ ] **Step 2: FAIL**. **Step 3: Implement**. **Step 4: PASS**.
- [ ] **Step 5: Commit** — `feat(forming2): incremental implicit solver + cross-engine agreement`.

### Task 7: Deck lisible + conteneur de résultats (headless)

**Files:**
- Create: `FormingWorkbench2/io/__init__.py`, `FormingWorkbench2/io/deck.py`, `FormingWorkbench2/io/results.py`
- Test: `tests/test_formingworkbench2_io.py`

**Interfaces:**
- Consumes: `SolverInput`/`SolverControls` (Task 1), `SolverOutput`/`SolverHistory`.
- Produces:
  - `deck.write_deck(data: SolverInput) -> str` et `deck.read_deck(text: str) -> SolverInput`. En-tête `FORMINGDECK 2` ; `ANALYSIS EXPLICIT|IMPLICIT` (depuis `controls.mode`) ; blocs de contrôle (tolérances, budget, pas, arrêts) ; sections `MATERIAL/SHEET/BLANK/STEP/DRAWBEAD`. Round-trip **sans perte**. Erreur `DeckError` claire si tag manquant/mauvaise version. Grammaire *inspirée* de `.pc`, **non** interchangeable (documentée en tête de fichier, clean-room).
  - `results.write_results(path: str, out: SolverOutput) -> str` : HDF5 via `h5py` si importable (groupes `indicators`, `history`), sinon JSON ; renvoie le format écrit (`"hdf5"`|`"json"`). `results.read_results(path) -> dict`.
- Interfaces consommées plus loin : `deck.read_deck`/`write_deck` (Task 9), `results.write_results` (Task 10/11).

- [ ] **Step 1: Write failing tests**
  - `test_deck_round_trip()` : `read_deck(write_deck(data))` égal à `data` (indicateurs de contrôle, étapes, drawbeads).
  - `test_deck_version_required()` : `read_deck("NODE ...")` sans tag ⇒ `DeckError`.
  - `test_deck_analysis_mode()` : mode implicite ⇒ le texte contient `ANALYSIS IMPLICIT`.
  - `test_results_json_fallback(monkeypatch, tmp_path)` : forcer `h5py` indisponible (monkeypatch de l'import) ⇒ `write_results` renvoie `"json"` et `read_results` relit indicateurs + historique.
  - `test_results_hdf5_if_available(tmp_path)` : `pytest.importorskip("h5py")` ⇒ format `"hdf5"` relisible.
- [ ] **Step 2: FAIL**. **Step 3: Implement**. **Step 4: PASS**.
- [ ] **Step 5: Commit** — `feat(forming2): readable deck I/O and HDF5/JSON results container`.

### Task 8: Objets document FreeCAD + SolverSettings + pont vers le cœur

**Files:**
- Create: `FormingWorkbench2/model/__init__.py`, `FormingWorkbench2/model/objects.py`
- Test: `tests/test_formingworkbench2_model.py`

**Interfaces:**
- Consumes: `SolverInput`/`SolverControls`/`SolverMode` (Task 1).
- Produces:
  - Proxys `App::FeaturePython` adaptés de v1 sous noms **v2** (valeurs `FormingType` préfixées `Forming2`): `Forming2Project, Material, Sheet, Blank, Tool, ProcessStep, Drawbead, SolverResult`, **plus `SolverSettings`** (props : `Mode` enum `["Explicit","Implicit"]`, `RestartBudget`, `MaxIterations`, `ForceTol`, `DispTol`, `EnergyTol`, `StopTime`, `StopStroke`, `CpuLimitS`, `SensorThinningMax`, `DtSafety`, `MaxEvents`). `create(doc, kind, name)`, `ensure_project(doc)`, `_FACTORIES`.
  - `to_input(project) -> SolverInput` : lit les attributs des objets (ou d'un **stub** exposant les mêmes attributs) et construit `SolverInput`/`SolverControls`. **Fonction pure** (pas d'appel FreeCAD), donc testable headless avec un simple namespace.
- La création d'objets (`create`) importe FreeCAD ⇒ tests derrière `pytest.importorskip("FreeCAD")`.

- [ ] **Step 1: Write failing tests**
  - `test_to_input_from_stub()` : construire des `types.SimpleNamespace` project/material/sheet/.../settings ; `to_input(project)` renvoie un `SolverInput` dont `controls.mode == SolverMode.EXPLICIT` et les étapes/matériau sont mappés.
  - `test_type_names_are_v2_prefixed()` : les valeurs `FormingType` des factories commencent par `Forming2` (vérifiable sans FreeCAD en inspectant une table de constantes).
  - `test_object_creation(tmp_path)` : `importorskip("FreeCAD")`, créer un projet et vérifier les propriétés par défaut.
- [ ] **Step 2: FAIL**. **Step 3: Implement**. **Step 4: PASS**.
- [ ] **Step 5: Commit** — `feat(forming2): FeaturePython domain objects, SolverSettings, headless to_input bridge`.

### Task 9: Sérialisation projet ⇄ deck/JSON

**Files:**
- Create: `FormingWorkbench2/model/job.py`
- Test: `tests/test_formingworkbench2_job.py`

**Interfaces:**
- Consumes: `to_input` (Task 8), `deck` (Task 7).
- Produces:
  - `to_dict(project) -> dict` / `from_dict(doc, data) -> project` (JSON, comme v1 mais types v2) ; `save(project, path)` / `load(doc, path)`.
  - `export_deck(project, path)` = `deck.write_deck(to_input(project))` ; `import_deck(doc, path)` construit les objets depuis `deck.read_deck`.
- Round-trip testable via stubs pour `to_dict`/deck ; `from_dict` derrière `importorskip`.

- [ ] **Step 1: Write failing tests**
  - `test_to_dict_from_stub()` : `to_dict(stub_project)` contient `format == "FormingWorkbench2Job/1"`, étapes et réglages.
  - `test_export_deck_round_trips_controls()` : `to_input(stub) -> write_deck -> read_deck` conserve le mode et les tolérances.
- [ ] **Step 2: FAIL**. **Step 3: Implement**. **Step 4: PASS**.
- [ ] **Step 5: Commit** — `feat(forming2): project serialization and deck export/import`.

### Task 10: Enregistrement workbench + config + commandes

**Files:**
- Create: `FormingWorkbench2/Init.py`, `FormingWorkbench2/InitGui.py`, `FormingWorkbench2/core/__init__.py`, `FormingWorkbench2/core/config.py`, `FormingWorkbench2/core/log.py`, `FormingWorkbench2/gui/__init__.py`, `FormingWorkbench2/gui/commands.py`
- Test: `tests/test_formingworkbench2_commands.py`

**Interfaces:**
- Consumes: `objects` (Task 8), `job` (Task 9), solveurs (Tasks 5–6), `results` (Task 7).
- Produces:
  - `core/config.py` : `PATH = "User parameter:BaseApp/Preferences/Mod/FormingWorkbench2"` (distinct de v1), `get/set_/plugin_directory`.
  - `gui/commands.py` : commandes `_Command` préfixées **`F2_`** : `F2_NewProject, F2_SolverSettings, F2_RunSolver, F2_ShowHistory, F2_ImportDeck, F2_ExportDeck`. `COMMAND_NAMES`, `register()`. `RunSolver` choisit le moteur selon `SolverSettings.Mode` et écrit un `SolverResult` + appelle `results.write_results`.
  - `InitGui.py` : `Gui.Workbench` `FormingWorkbench2` (MenuText "Forming 2"), toolbar/menu depuis `COMMAND_NAMES`.

- [ ] **Step 1: Write failing tests**
  - `test_config_path_distinct_from_v1()` : `FormingWorkbench2.core.config.PATH != FormingWorkbench.core.config.PATH`.
  - `test_command_names_prefixed()` : tous les `COMMAND_NAMES` commencent par `F2_` (module importable sans instancier FreeCAD : garder les imports FreeCAD **dans** les méthodes, comme v1).
  - `test_workbench_registration(smoke)` : `importorskip("FreeCADGui")` sinon skip.
- [ ] **Step 2: FAIL**. **Step 3: Implement**. **Step 4: PASS**.
- [ ] **Step 5: Commit** — `feat(forming2): workbench registration, config and F2_ commands`.

### Task 11: Panneau d'historique de convergence + ressources

**Files:**
- Create: `FormingWorkbench2/gui/widgets.py`, `FormingWorkbench2/gui/panels.py`, `FormingWorkbench2/Resources/icons/forming2.svg` (+ icônes commandes)
- Test: `tests/test_formingworkbench2_panel.py`

**Interfaces:**
- Consumes: `SolverHistory` (Task 1), commandes (Task 10).
- Produces:
  - `widgets.history_rows(history: SolverHistory) -> list[list[str]]` : **fonction pure** formatant les events en lignes de tableau (phase, index, sous-index, résidu, dt, décision) — testable headless.
  - `panels.ensure_panels()` / `refresh_panels()` : dock avec un tableau d'historique ; bouton **Lancer** exécutant le solveur **en synchrone** avec `progress` (barre) et `should_cancel` (drapeau du dock) ; remplit le tableau **après** la run. (Thread/live = TODO hors MVP, noté en commentaire.)

- [ ] **Step 1: Write failing tests**
  - `test_history_rows_formats()` : construire une `SolverHistory` à 3 events ⇒ `history_rows` renvoie 3 lignes aux colonnes attendues, résidu formaté.
  - `test_panel_smoke()` : `importorskip("PySide")` et `importorskip("FreeCADGui")` sinon skip.
- [ ] **Step 2: FAIL**. **Step 3: Implement**. **Step 4: PASS**.
- [ ] **Step 5: Commit** — `feat(forming2): convergence/step history panel and icons`.

### Task 12: Documentation workbench + lien RE

**Files:**
- Create: `wiki/formingworkbench2.md`
- Modify: `MEMORY.md` (ligne d'index)

- [ ] **Step 1:** Rédiger `wiki/formingworkbench2.md` : but, cadre clean-room, correspondance **structure observée → code** (quelle boucle rejoue quel `[SOURCE_ID]`, statut établi/présumé), format du deck, format des résultats, comment lancer. Ajouter une ligne dans `MEMORY.md`.
- [ ] **Step 2: Commit** — `docs(forming2): workbench guide and RE mapping`.
