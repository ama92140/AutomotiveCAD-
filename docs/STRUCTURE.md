# Structure du dépôt freecad-automotive (après étape 4)

Mise à jour : 2026-07-10.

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
- Aucun LLM/agent branché : CommandAPI est le POINT DE BRANCHEMENT futur.

## Agent Bridge MVP (étape 5) — voir docs/AGENT_BRIDGE.md

- `automotive_core/agent_bridge.py` : façade unique des futurs agents
  (list_tools/describe_tool/plan/dry_run/execute/journal).
- `automotive_core/agent_journal.py` : journal d'actions (mémoire + JSONL).
- `scripts/agent_bridge_smoke.py` : smoke test du cycle agent complet.
- Politique UndoMode : CommandAPI force `UndoMode=1` sur les documents
  qu'elle pilote (annulabilité garantie, GUI inchangée).

## Archivé / désactivé

| Élément | Statut |
|---|---|
| `ColumnAIWorkbench/` | CONSERVÉ dans le dépôt mais NON INSTALLÉ (hors périmètre CAO automobile — prototype colonne/FEM). Ses tests bootstrap restent verts. Ne pas l'installer dans Mod/. |
| `AdvancedSurface/legacy_automotive/` | Copie historique de la migration Automotive→AdvancedSurface. Référence seulement — ne pas importer (pas les correctifs 1.1). |
| `archive/automotive_adv_legacy/` | Doublons morts `cmd_adv_*` / `obj_adv_*` retirés d'`Automotive/` à l'étape 4 (zéro référence vérifiée). |
| `Automotive/_legacy/`, `Automotive/ai/`, `Automotive/services/ai_service.py`, `ui/docks/ai_domain_dock.py` | Gelés — dans l'attente de la couche agents (ne pas brancher sans décision). |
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
