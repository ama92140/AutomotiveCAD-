# AgentBridge — couche d'accès des agents IA à FreeCAD

Mise à jour : 2026-07-11 (étape 13). Deux agents pilotes déterministes et deux
planificateurs distants interchangeables (Claude, DeepSeek) passent tous par
`SafeAgentRuntime`.

## Pourquoi cette architecture

```
Agent pilote pur ou fournisseur Claude / DeepSeek
  → SafeAgentRuntime     (liste blanche, empreinte, confirmation humaine)
    → AgentBridge        (plan, dry-run, execute, journal)
    → CommandAPI         (validation, refus GUI-only, RunReport)
      → command_registry (specs : workbench, schémas, gui_only/headless)
        → adaptateurs    (advanced_surface_api.py, automotive_api.py)
          → factories existantes des workbenches (make_loft_object, makeVehicle…)
            → TransactionGuard / ErrorManager (automotive_core)
```

**Pourquoi l'IA passe par AgentBridge** : l'agent obtient un contrat unique
(découverte, simulation, exécution, journal) au lieu d'un accès libre.
Chaque action est tracée dans un journal exportable JSONL — auditable et
rejouable par un humain.

**Pourquoi AgentBridge passe par CommandAPI** : c'est la seule surface qui
garantit les invariants CAO — paramètres validés AVANT transaction, une
action = une transaction = une entrée d'undo (annulable par l'humain),
erreurs typées classées par ErrorManager, refus des commandes GUI.

**Pourquoi un agent ne doit JAMAIS manipuler FreeCAD directement** : un
`doc.addObject` ou un appel OCCT hors transaction produit des états
non annulables, des recomputes incohérents et des erreurs silencieuses —
exactement ce que les étapes 1-3 ont corrigé. Un agent = un utilisateur
scripté, soumis aux mêmes règles que l'humain.

## GUI-only vs headless

- **headless** (`AS_CreateLoft`, `AUTO_NewVehicle`…) : exécutables par
  l'API, testés sous FreeCADCmd, transactionnels.
- **gui_only** (`AdvancedSurface_Loft`, `Automotive_NewVehicle`…) :
  panneaux/dialogues/sélection 3D interactive. Inventoriées pour que
  l'agent sache qu'elles existent, mais TOUJOURS refusées à l'exécution,
  avec suggestion de l'équivalent headless quand il existe :

```
Commande 'AdvancedSurface_Loft' : GUI uniquement … Équivalent headless : 'AS_CreateLoft'.
```

## Exemples

### Découverte (mapping LLM tools/function-calling)

```python
from automotive_core.agent_bridge import AgentBridge
bridge = AgentBridge(doc, agent_name="architecte")
tools = bridge.list_tools()      # schémas JSON : params_schema, targets_schema,
tool = bridge.describe_tool("AS_CreateSweep")  # examples, risks, tags…
```

### Dry-run (aucune modification, aucune transaction, aucun recompute)

```python
report = bridge.dry_run("AS_CreateLoft", targets=["C1", "C2"])
# RunReport(ok=True, dry_run=True, would_create=['AdvancedLoft'],
#           would_modify=[], warnings=[], errors=[])
```

### Exécution (transaction réelle, annulable)

```python
report = bridge.execute("AUTO_CreateConstructionPoint",
                        params={"x": 50.0, "y": 0.0, "z": 120.0})
# RunReport(ok=True, created_objects=['ConstructionPoint'], …)
# → Ctrl+Z côté FreeCAD retire l'action de l'agent en une fois.
```

Politique UndoMode : tout document piloté par CommandAPI reçoit
`UndoMode = 1` (les documents créés par script sous FreeCADCmd ont
l'undo désactivé par défaut ; en GUI, aucun changement).

### Journal JSONL

```python
bridge.export_journal("session.jsonl")
```

```json
{"ts": 1783108000.1, "session": "a1b2c3", "agent": "architecte", "kind": "dry_run",
 "command": "AS_CreateLoft", "params": {"solid": false}, "targets": [["C1", ""], ["C2", ""]],
 "dry_run": true, "ok": true, "would_create": ["AdvancedLoft"], "errors": [], "warnings": [],
 "undo_stack": []}
{"ts": 1783108001.7, "session": "a1b2c3", "agent": "architecte", "kind": "execution",
 "command": "AUTO_CreateConstructionPoint", "params": {"x": 50.0}, "dry_run": false,
 "ok": true, "created_objects": ["ConstructionPoint"],
 "undo_stack": ["Créer point de construction"]}
```

## Contrat des fournisseurs LLM

1. L'agent construit ses tools LLM depuis `bridge.list_tools()` (déjà
   JSON-sérialisable) ; 1 tool = 1 commande headless.
2. Boucle recommandée : `plan()` (validation sans document) → `dry_run()`
   (présenté à l'humain) → `execute()` seulement après approbation.
3. Le feedback vers le LLM = `RunReport` + `get_errors()` (messages
   classés WARNING/ERROR/CRITICAL par ErrorManager).
4. Le journal JSONL sert de mémoire de session et d'audit.
5. Interdits qui restent : pas d'accès direct `FreeCAD.*`/`Part.*` depuis
   le code agent ; pas d'exécution silencieuse (dry-run d'abord) ; pas de
   commande GUI-only.

## Limites actuelles

- Les agents pilotes utilisent une liste blanche ergonomique volontairement
  plus petite que l'inventaire complet des commandes headless.
- `would_create` = prédiction déclarative (noms probables), pas une
  simulation géométrique : un dry-run OK peut encore échouer à
  l'exécution sur une géométrie pathologique (l'échec est alors abort +
  journalisé).
- Journal en mémoire process (export JSONL manuel) — pas de persistance
  automatique.
- Pas de serveur intermédiaire : les adaptateurs HTTP tournent dans le process
  FreeCAD, sans SDK externe. Voir `docs/SAFE_AGENT_RUNTIME.md` et
  `docs/AI_PROVIDERS.md`.
