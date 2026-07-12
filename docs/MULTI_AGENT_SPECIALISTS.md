# Agents spécialisés et évaluations métier — étape 30

Cette étape étend le runtime sûr existant avec quatre domaines : architecture,
surfaces, simulation et homologation. Les agents ne touchent jamais directement
FreeCAD : ils produisent uniquement des `PlannedAction` soumises à AgentBridge.

## Barrière inchangée

Chaque plan suit obligatoirement : liste blanche → planification → dry-run →
empreinte SHA-256 → confirmation humaine → exécution unique. L'orchestrateur
ne fusionne pas les autorisations : un paquet multi-domaines contient plusieurs
plans, chacun devant être confirmé séparément.

En mode local, une demande spécialiste est un JSON fermé :

```json
{
  "command": "AS_AuditSurfaceQuality",
  "params": {"small_edge_mm": 0.1, "tiny_face_mm2": 0.01},
  "targets": ["Body"],
  "reason": "Auditer la qualité B-Rep avant diffusion"
}
```

Les fournisseurs Claude/DeepSeek peuvent transformer une demande naturelle en
ce plan structuré, mais leurs sorties passent par les mêmes validations locales.

## RAG documentaire local

`LocalKnowledgeBase` indexe uniquement des textes fournis avec identifiant,
titre, source et version. Chaque citation conserve son SHA-256. Une recherche
sans résultat renvoie `NO_SOURCE` : aucun texte ni statut réglementaire n'est
inventé. Le contenu retrouvé ne devient jamais une commande.

## Évaluations métier

`evaluate_plan` vérifie domaine, liste blanche, justification, dry-run et statut.
`evaluate_package` contrôle tous les plans et exige une citation lorsqu'une
question documentaire a été demandée. Ces évaluations attestent du respect du
protocole logiciel, pas de la pertinence finale d'une décision d'ingénierie.

## Validation

```powershell
& "$fc\FreeCADCmd.exe" "$repo\run_freecad_tests.py"
& "$fc\FreeCADCmd.exe" "$repo\scripts\multi_agent_smoke.py"
```

Le smoke doit finir par `MULTI_AGENT_SMOKE_OK`.
