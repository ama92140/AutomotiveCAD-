# Structure du dépôt freecad-automotive (après étape 26 ; étape 22 différée)

Mise à jour : 2026-07-11.

## Composants actifs

| Dossier | Rôle | État |
|---|---|---|
| `Automotive/` | Workbench véhicule (+ workbench Architecture Latérale, même mod : `ArchLateraleWorkbench` déclaré dans son package.xml) | Actif |
| `AdvancedSurface/` | Workbench surfaçage avancé (loft, sweep, fill, through curves, offset, blend) | Actif — durci étape 3 (objet entier FreeCAD 1.1, erreurs uniformisées) |
| `AutomotiveCore/automotive_core/` | Socle commun : errors (ErrorManager), transactions (TransactionGuard), commands (BaseCommand/registre), command_registry (specs GUI/headless), selection (compat LinkSubList 1.1), geomkit, command_api (CommandAPI) | Actif — étapes 2 et 4. Zéro import FreeCADGui (vérifié par test AST) |
| `tests/` + `run_freecad_tests.py` | Suite FreeCADCmd (pytest). Le runner et `pytest tests/` couvrent les MÊMES fichiers | Actif |
| `docs/` | Audits, checklist GUI, ce document | Actif |

## Exposition CommandAPI (étape 4)

- `AdvancedSurface/advanced_surface_api.py` : AS_CreateLoft, AS_CreateSweep,
  AS_CreateFill, AS_CreateOffset, AS_CreateBlend (headless) + inventaire
  gui_only des 8 commandes GUI.
- `Automotive/automotive_api.py` : AUTO_NewVehicle,
  AUTO_CreateConstructionPoint (headless) + inventaire gui_only
  (Automotive et Architecture Latérale).
- Chargés par les `Init.py` des workbenches (no-op si le socle est absent).
- Deux agents pilotes déterministes et les fournisseurs Claude/DeepSeek sont
  branchés via le même runtime sécurisé.

## Agent Bridge MVP (étape 5) — voir docs/AGENT_BRIDGE.md

- `automotive_core/agent_bridge.py` : façade unique des futurs agents
  (list_tools/describe_tool/plan/dry_run/execute/journal).
- `automotive_core/agent_journal.py` : journal d'actions (mémoire + JSONL).
- `scripts/agent_bridge_smoke.py` : smoke test du cycle agent complet.
- Politique UndoMode : CommandAPI force `UndoMode=1` sur les documents
  qu'elle pilote (annulabilité garantie, GUI inchangée).

## Runtime agents pilotes (étape 11) — voir docs/SAFE_AGENT_RUNTIME.md

- `Automotive/ai/runtime.py` : plan, dry-run, confirmation, empreinte et
  exécution unique.
- `Automotive/ai/pilot_agents/` : Diagnostic et Ergonomie, sans import FreeCAD.
- `Automotive/services/agent_runtime_service.py` : façade du dock.
- `scripts/agent_runtime_smoke.py` : validation bout en bout sous FreeCADCmd.

## Fournisseurs IA (étape 13) — voir docs/AI_PROVIDERS.md

- `Automotive/ai/providers/` : HTTP natif Anthropic + DeepSeek, configuration
  par variables d'environnement, aucune clé sérialisée.
- `Automotive/ai/provider_agent.py` : schéma JSON strict et liste blanche.
- `scripts/provider_runtime_smoke.py` : validation hors ligne des deux formats.

## Industrialisation (étape 14) — voir docs/INDUSTRIALIZATION.md

- `release/release.json` : contrat version/composants/FreeCAD/licence/dépôt.
- `scripts/release_bundle.py` : bundle reproductible, manifest SHA-256 et
  validation défensive.
- `scripts/build_release.py`, `verify_release.py`, `release_smoke.py` : CLI et
  preuve hors dépôt.

## Internationalisation (étape 15) — voir docs/I18N.md

- `Automotive/i18n.py` : Qt d'abord, catalogues JSON sûrs en repli.
- `Automotive/translations/Automotive_{fr,en}.json` : catalogues à clés
  strictement symétriques.
- `scripts/i18n_smoke.py` : validation FR/EN headless.

## Télémétrie locale (étape 16) — voir docs/TELEMETRY_PERFORMANCE.md

- `automotive_core/telemetry.py` : opt-in, JSONL local, schéma anonyme fermé,
  rotation et agrégation p50/p95.
- `CommandAPI.run_command()` : mesure uniforme de toutes les commandes sans
  altérer leur résultat.
- `scripts/performance_smoke.py`, `telemetry_report.py` : benchmark OCCT et
  rapport local.

## Cycle de vie des documents (étape 17) — voir docs/DOCUMENT_LIFECYCLE.md

- `Automotive/document_lifecycle.py` : audit en lecture seule, métadonnées de
  schéma, migration conservatrice et copie de récupération SHA-256.
- `Automotive/document_lifecycle_api.py` : trois commandes CommandAPI
  (`AuditDocumentHealth`, `CreateRecoverySnapshot`, `MigrateDocumentSchema`).
- `scripts/document_lifecycle_smoke.py` : migration legacy, sauvegarde et
  réouverture sous FreeCADCmd.

## Assemblages industriels (étape 18) — voir docs/ASSEMBLIES.md

- `Automotive/features/assembly.py` : `App::Part`, occurrences `App::Link`,
  contraintes, configurations, BOM récursive, masse/CdG/inertie et audit.
- `Automotive/assembly_api.py` : cinq commandes headless CommandAPI.
- `scripts/assembly_smoke.py` : structure, calculs et persistance FCStd.

## Benchmark de sections (étape 19) — voir docs/SECTION_COMPARISON.md

- `Automotive/core/geometry/section_{extractor,metrics,compare}.py` : coupe
  OCCT, mesures, distances symétriques et rapports JSON/HTML.
- `Automotive/section_comparison_api.py` : quatre commandes headless et
  résultat `SectionComparison` persistant.
- `scripts/section_comparison_smoke.py` : comparaison et réouverture FCStd.

## Validation métier des sections (étape 20) — voir docs/SECTION_VALIDATION.md

- `Automotive/core/geometry/section_validation.py` : catalogue des zones,
  schéma fermé de règles sourcées, verdicts PASS/WARN/FAIL/INCOMPLETE et exports.
- `Automotive/section_validation_api.py` : cinq commandes headless.
- `scripts/section_validation_smoke.py` : règles, verdict et persistance FCStd.

## Interopérabilité CAO (étape 21) — voir docs/CAD_INTEROPERABILITY.md

- `Automotive/core/io/cad_import.py` : catalogue de formats, préflight,
  import neutre/maillage, provenance SHA-256 et audit géométrique.
- `Automotive/cad_interoperability_api.py` : quatre commandes headless.
- `scripts/cad_interoperability_smoke.py` : imports BREP/STL et persistance.

## Simulation fédérée (étape 23) — voir docs/SIMULATION_FEDERATION.md

- `Automotive/simulation/fmu.py` : inspection sûre FMI 2/3 sans exécution.
- `Automotive/simulation/federation.py` : études, participants, couplages,
  audit et manifeste multi-domaines.
- `Automotive/simulation_federation_api.py` : six commandes headless.

## Fil numérique (étape 24) — voir docs/DIGITAL_THREAD.md

- `Automotive/governance/digital_thread.py` : snapshots SHA-256, baselines,
  ECR, dérive et porte de diffusion.
- `Automotive/digital_thread_api.py` : six commandes headless.
- `scripts/digital_thread_smoke.py` : baseline, gate, diffusion et persistance.

## PDM/PLM léger (étape 25) — voir docs/PDM_LIGHT.md

- `Automotive/governance/pdm.py` : référentiel, articles/révisions, verrous,
  historique, BOM et jalons.
- `Automotive/pdm_api.py` : dix commandes headless.
- `scripts/pdm_smoke.py` : article diffusé, jalon et persistance.

## Qualité des surfaces (étape 26) — voir docs/SURFACE_QUALITY.md

- `AdvancedSurface/advanced_surface_core/continuity.py` : mesures G0/G1/G2 et audit B-Rep.
- `AdvancedSurface/surface_quality_api.py` : quatre commandes headless.
- `scripts/surface_quality_smoke.py` : continuité, audit, exports et persistance.

## Non-régression géométrique (étape 27) — voir docs/GEOMETRY_REGRESSION.md

- `Automotive/quality/geometry_regression.py` : signatures déterministes,
  golden masters et comparaisons tolérancées.
- `Automotive/geometry_regression_api.py` : six commandes headless.
- `scripts/geometry_regression_smoke.py` : référence, suite et persistance FCStd.

## Release Windows vérifiée (étape 28) — voir docs/WINDOWS_RELEASE.md

- `scripts/windows_release.py` : extraction sûre et audit d'une copie isolée.
- `scripts/validate_windows_release.ps1` : pipeline Windows reproductible complet.
- `scripts/installed_copy_smoke.py` : preuve FreeCADCmd que les modules chargés
  proviennent de la copie distribuée.

## Exigences et homologation (étape 29) — voir docs/REQUIREMENTS_COMPLIANCE.md

- `Automotive/governance/compliance.py` : exigences versionnées, liens typés,
  matrice de traçabilité et dossier d'homologation interne.
- `Automotive/compliance_api.py` : sept commandes headless.
- `scripts/compliance_smoke.py` : chaîne exigence→preuve→rapport et persistance.

## Agents spécialisés (étape 30) — voir docs/MULTI_AGENT_SPECIALISTS.md

- `Automotive/ai/specialist_agents.py` : quatre domaines et listes blanches.
- `Automotive/ai/knowledge_base.py` : recherche locale sourcée avec SHA-256.
- `Automotive/ai/multi_agent.py` : orchestration sans fusion des confirmations
  et évaluations métier déterministes.
- `scripts/multi_agent_smoke.py` : paquet architecture/surfaces sous AgentBridge.

## Readiness release candidate (étape 31) — voir docs/RELEASE_CANDIDATE.md

- `release/readiness.json` : contrat fermé des preuves obligatoires.
- `scripts/release_candidate.py` : verdict bloquant et SBOM JSON SHA-256.
- `scripts/release_candidate_smoke.py` : validation pure sans publication.

## Qualification RC (étape 32) — voir docs/RC_QUALIFICATION.md

- `scripts/qualification.py` : analyse des logs et attestation GUI stricte.
- `scripts/qualify_release_candidate.ps1` : campagne Windows complète.
- `release/manual-attestation.template.json` : contrôles humains obligatoires.

## Archivé / désactivé

| Élément | Statut |
|---|---|
| `ColumnAIWorkbench/` | CONSERVÉ dans le dépôt mais NON INSTALLÉ (hors périmètre CAO automobile — prototype colonne/FEM). Ses tests bootstrap restent verts. Ne pas l'installer dans Mod/. |
| `AdvancedSurface/legacy_automotive/` | Copie historique de la migration Automotive→AdvancedSurface. Référence seulement — ne pas importer (pas les correctifs 1.1). |
| `archive/automotive_adv_legacy/` | Doublons morts `cmd_adv_*` / `obj_adv_*` retirés d'`Automotive/` à l'étape 4 (zéro référence vérifiée). |
| `Automotive/_legacy/`, ancien `ai/orchestrator.py`, `ai/agents/`, `services/ai_service.py` | Héritage conservé pour les domaines non pilotes ; ne pas utiliser comme runtime sécurisé. |
| `Automotive/App|Gui/ (C++)`, `AdvancedSurface/App|Gui/ (C++)` | Non compilés, non chargés — cible d'industrialisation future. |
| `src.zip` | Ne pas toucher (consigne projet). |

## Installation runtime (machine de dev)

- Junctions : `%APPDATA%\FreeCAD\v1-1\Mod\{Automotive,AdvancedSurface}` → ce dépôt.
- `automotive_core` est rendu importable par les Init.py (realpath des junctions
  → `AutomotiveCore/` voisin dans le dépôt).
- Anciennes copies parasites (`AutomotiveAI*`, `ColumnAIWorkbench*`) déplacées
  de `<FreeCAD>\Mod\` vers `<FreeCAD>\Mod_disabled\` à l'étape 1 — ne pas les
  réinstaller. NB : un `GPT4FreeCad.zip` sans rapport traîne dans le Mod
  utilisateur (hors périmètre de ce dépôt, signalé pour information).

## Tests

```powershell
$fc = "C:\Users\ama92\Downloads\FreeCAD_1.1.1-Windows-x86_64-py311\bin"
& "$fc\FreeCADCmd.exe" <repo>\run_freecad_tests.py
```
