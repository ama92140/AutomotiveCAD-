# Télémétrie locale et performances — étape 16

L'étape 16 mesure objectivement les commandes CommandAPI avant toute décision
de migration C++. La télémétrie est **désactivée par défaut**, locale, sans
réseau et indépendante du journal détaillé des agents.

## Données enregistrées

Chaque ligne JSON contient uniquement :

- horodatage et identifiant aléatoire de session locale ;
- nom technique de la commande (`AUTO_*`, `AS_*`) ;
- dry-run ou exécution ;
- succès/échec ;
- durée en millisecondes ;
- nombres d'objets créés/modifiés, warnings et erreurs.

Ne sont jamais enregistrés : prompt, paramètres, cibles, messages, chemin,
nom de document, nom d'objet, géométrie, clé API ou contenu du projet. Le
module n'importe ni bibliothèque réseau, ni FreeCADGui, ni Qt. Une panne de
télémétrie n'affecte jamais le résultat d'une commande CAO.

## Activation temporaire

Dans PowerShell, avant de lancer FreeCAD :

```powershell
$env:AUTOMOTIVE_TELEMETRY = "1"
& "$fc\FreeCAD.exe"
```

Emplacement Windows par défaut :

```text
%APPDATA%\FreeCAD\v1-1\AutomotiveCAD\telemetry\telemetry.jsonl
```

Pour choisir un autre dossier local :

```powershell
$env:AUTOMOTIVE_TELEMETRY_DIR = "$env:TEMP\AutomotiveTelemetry"
```

Pour désactiver dans la session :

```powershell
Remove-Item Env:AUTOMOTIVE_TELEMETRY -ErrorAction SilentlyContinue
Remove-Item Env:AUTOMOTIVE_TELEMETRY_DIR -ErrorAction SilentlyContinue
```

Aucun envoi automatique n'existe. L'utilisateur peut supprimer les fichiers
JSONL à tout moment. La rotation est limitée par défaut à un fichier actif de
5 Mio et trois sauvegardes.

## Rapport agrégé

```powershell
python scripts\telemetry_report.py
```

Ou vers un fichier choisi :

```powershell
python scripts\telemetry_report.py `
  --folder "$env:APPDATA\FreeCAD\v1-1\AutomotiveCAD\telemetry" `
  --output "$env:TEMP\automotive-performance.json"
```

Le rapport contient, par commande : nombre d'échantillons, taux de succès,
dry-runs, p50, p95 et maximum. Le percentile utilise le rang supérieur le plus
proche, documenté et déterministe.

## Benchmark FreeCAD

```powershell
& "$fc\FreeCADCmd.exe" "$repo\scripts\performance_smoke.py"
```

Le scénario mesure sans seuil fragile :

- audit des ressources ergonomiques ;
- génération du bilan ergonomique ;
- création/dry-run d'un point de construction ;
- loft OCCT entre deux sections.

Il écrit exclusivement dans un dossier temporaire, vérifie l'absence des noms
de document/objets/paramètres dans le JSONL et finit par
`PERFORMANCE_SMOKE_OK`.

## Décision C++

Une fonction Python/GeomKit ne sera candidate à pybind11 que si :

1. elle apparaît régulièrement dans les profils réels ;
2. son p95 est significatif face au temps OCCT incompressible ;
3. la migration conserve exactement transactions, erreurs et résultats ;
4. un benchmark avant/après prouve le gain sur les mêmes géométries.
