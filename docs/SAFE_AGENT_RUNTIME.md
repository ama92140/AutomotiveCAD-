# Runtime sécurisé des agents pilotes — étape 11

L'étape 11 active deux agents pilotes dans le dock Automotive :
`Diagnostic` et `Ergonomie`. Ils ne manipulent jamais FreeCAD, le document ou
OCCT. Leur seule sortie est une liste de commandes autorisées remise au
`SafeAgentRuntime`, qui utilise exclusivement `AgentBridge`.
Leurs listes blanches réunies couvrent les 17 outils ergonomiques enregistrés ;
chaque agent ne choisit que les commandes compatibles avec son rôle.

## Barrière d'exécution

Le cycle est obligatoire et identique pour une lecture ou une modification :

1. l'agent produit des `PlannedAction` ;
2. le runtime vérifie la liste blanche et appelle `AgentBridge.plan()` ;
3. chaque action passe un `AgentBridge.dry_run()` réel sur le document ;
4. le dock affiche commandes, paramètres, cibles, raisons et résultats ;
5. l'humain choisit **Confirmer et exécuter** ou **Rejeter le plan** ;
6. le runtime vérifie l'empreinte SHA-256 du plan puis exécute une seule fois.

Un plan modifié, expiré, rejeté, déjà exécuté ou non confirmé est refusé.
Une séquence s'arrête à la première commande en échec. Les transactions et le
journal restent ceux de CommandAPI/AgentBridge.

## Politique anti-invention

L'agent ergonomie refuse les données implicites qui changeraient le résultat :

- placement : identifiant réel demandé, par exemple
  `H50/Mannequin_50_pct` ;
- point œil : profil `F05/H50/H95` et repère `RG1/RG2` explicites ;
- ligne de vision : angle utilisateur et cible `ErgoEye_*` explicites ;
- export : dossier explicite, à fournir via l'action structurée.

Le diagnostic ne propose que des commandes de lecture. Aucun de ces agents
n'importe `FreeCAD`, `FreeCADGui` ou `Part`.

## Utilisation dans le dock

Choisir **Ergonomie** ou **Diagnostic**, saisir la demande puis cliquer
**Envoyer**. À ce stade rien n'est exécuté. Examiner le dry-run, puis confirmer
ou rejeter avec les boutons affichés sous la zone de prompt.

Exemples :

- `Fais un bilan ergonomique`
- `Audit des ressources ergonomiques`
- `Pose le mannequin H50/Mannequin_50_pct et vérifie les angles`
- `Crée une ligne de vision angle -6.5 deg cible ErgoEye_H50_RG2`

## Validation FreeCADCmd

```powershell
& "$fc\FreeCADCmd.exe" "$repo\run_freecad_tests.py"
& "$fc\FreeCADCmd.exe" "$repo\scripts\agent_runtime_smoke.py"
```

Le smoke doit finir par `AGENT_RUNTIME_SMOKE_OK`.

L'étape 13 ajoute les planificateurs Claude et DeepSeek sans modifier cette
barrière. Voir `docs/AI_PROVIDERS.md`.
