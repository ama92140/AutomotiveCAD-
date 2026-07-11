# Fournisseurs IA Claude + DeepSeek — étape 13

L'étape 13 ajoute deux planificateurs distants interchangeables au dock :

- **Claude / Anthropic**, via l'API Messages native ;
- **DeepSeek**, via Chat Completions et son mode JSON Output.

Le mode **Local sécurisé (sans API)** de l'étape 11 reste le défaut et le
repli hors ligne. Aucun SDK externe n'est requis : les adaptateurs utilisent
uniquement `urllib` de Python 3.11 embarqué dans FreeCAD.

Références officielles : [Anthropic Messages API](https://docs.anthropic.com/en/api/messages),
[version d'API Anthropic](https://docs.anthropic.com/claude/reference/versioning),
[DeepSeek Chat Completion](https://api-docs.deepseek.com/api/create-chat-completion) et
[DeepSeek JSON Output](https://api-docs.deepseek.com/guides/json_mode/).

## Garantie de sécurité

Le fournisseur ne reçoit que :

- le texte de la demande ;
- la description et les schémas des outils autorisés pour le rôle actif.

Il ne reçoit ni objet FreeCAD, ni géométrie OCCT, ni droit d'exécution. Sa
réponse doit respecter exactement ce JSON :

```json
{
  "summary": "But du plan",
  "actions": [
    {
      "command": "AUTO_AuditErgoData",
      "params": {},
      "targets": [],
      "reason": "Pourquoi cette action est proposée"
    }
  ]
}
```

La validation locale refuse notamment : outil hors liste blanche, clés JSON
supplémentaires, types incorrects, raison vide, plus de six actions, sortie
vide ou markdown/free-text. Toute valeur de paramètre ou cible produite par le
modèle mais absente du texte utilisateur est également refusée ; les valeurs
par défaut restent exclusivement celles de CommandAPI. Ensuite, le runtime de l'étape 11 impose encore
`AgentBridge.plan()` → dry-run → empreinte → confirmation humaine → exécution.

## Configuration Windows

Les clés restent dans les variables d'environnement et ne doivent jamais être
écrites dans un fichier du dépôt. `.env` est ignoré par Git mais n'est pas lu
automatiquement par Automotive.

Pour une session PowerShell de test :

```powershell
$env:ANTHROPIC_API_KEY = "votre-cle-anthropic"
$env:DEEPSEEK_API_KEY = "votre-cle-deepseek"
& "$fc\FreeCAD.exe"
```

Fermer cette fenêtre PowerShell supprime ces variables temporaires. Pour une
configuration durable, utiliser **Windows → Modifier les variables
d'environnement de votre compte**, puis redémarrer FreeCAD.

Modèles par défaut au 11 juillet 2026 :

- Anthropic : `claude-sonnet-4-6` ;
- DeepSeek : `deepseek-v4-flash` (choisi pour réduire coût et latence sur ce
  routage JSON ; `deepseek-v4-pro` reste sélectionnable par variable).

Le mode de réflexion DeepSeek est désactivé pour ce simple routage JSON afin
de limiter latence et consommation ; les validations CAO restent locales.

Ils peuvent être remplacés sans modifier le code :

```powershell
$env:AUTOMOTIVE_ANTHROPIC_MODEL = "identifiant-modele"
$env:AUTOMOTIVE_DEEPSEEK_MODEL = "identifiant-modele"
```

## Utilisation

Dans le dock **Assistant IA** :

1. choisir `Ergonomie` ou `Diagnostic` ;
2. choisir `Local sécurisé`, `Claude / Anthropic` ou `DeepSeek` ;
3. envoyer la demande ;
4. lire le fournisseur, le modèle, les actions et chaque résultat de dry-run ;
5. confirmer ou rejeter le plan.

Une mention **clé absente** dans le sélecteur signifie que FreeCAD n'a pas vu
la variable au démarrage. Aucun basculement silencieux vers un autre
fournisseur n'est effectué.

## Tests sans coût API

La suite et le smoke utilisent des transports simulés : aucune requête réseau,
aucun token facturé et aucune clé nécessaire.

```powershell
& "$fc\FreeCADCmd.exe" "$repo\run_freecad_tests.py"
& "$fc\FreeCADCmd.exe" "$repo\scripts\provider_runtime_smoke.py"
```

Le smoke doit finir par `PROVIDER_RUNTIME_SMOKE_OK`.
