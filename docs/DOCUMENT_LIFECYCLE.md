# Cycle de vie des documents — étape 17

L'étape 17 introduit un contrat explicite de compatibilité pour les fichiers
Automotive. Elle ne prétend pas reconstruire des migrations historiques qui
n'ont jamais été documentées : les données existantes sont conservées, les
propriétés manquantes sont ajoutées, puis la version courante est inscrite.

## Versions courantes

- schéma du document : `1` ;
- protocole `AutomotiveVehicle` : `11` ;
- une seule instance `AutomotiveDocumentInfo` par document ;
- un seul `VehicleContext` par document.

`AutomotiveDocumentInfo` contient un UUID anonyme, la version du schéma et un
historique court des migrations. Ces métadonnées sont persistées dans le
fichier FCStd.

## Audit en lecture seule

La commande `AUTO_AuditDocumentHealth` renvoie un objet JSON et ne crée ni ne
modifie aucun objet. Les statuts possibles sont :

- `HEALTHY` : document compatible et à jour ;
- `NEEDS_MIGRATION` : métadonnées absentes ou version ancienne ;
- `INVALID` : invariants structurels violés (doublons) ;
- `INCOMPATIBLE` : fichier créé par un schéma/protocole futur.

Une version future n'est jamais rétrogradée. La migration est refusée avant
toute modification.

## Migration conservatrice

`AUTO_MigrateDocumentSchema` :

1. calcule un plan sans modifier le document ;
2. crée par défaut une copie locale de récupération ;
3. ouvre une seule transaction FreeCAD annulable ;
4. ajoute les propriétés véhicule manquantes en restaurant toutes les valeurs
   déjà présentes, y compris les valeurs numériques nulles ;
5. passe le protocole véhicule à `11` et le schéma document à `1`.

Une seconde exécution sur un document sain ne fait rien et n'allonge pas
l'historique. Pour une automatisation contrôlée, le dry-run CommandAPI prédit
les objets créés/modifiés sans écrire de snapshot.

## Copies de récupération

`AUTO_CreateRecoverySnapshot` écrit :

- `automotive-recovery-<UTC>-<id>.FCStd` ;
- le manifeste voisin `.FCStd.json` avec taille et SHA-256.

Le chemin Windows par défaut est :

```text
%APPDATA%\FreeCAD\v1-1\AutomotiveCAD\recovery
```

Le nom du fichier et le manifeste ne contiennent ni nom du document, ni nom
du projet. Aucune donnée n'est envoyée sur le réseau et aucune suppression
automatique n'est effectuée.

## Validation

```powershell
& "$fc\FreeCADCmd.exe" "$repo\run_freecad_tests.py"
& "$fc\FreeCADCmd.exe" "$repo\scripts\document_lifecycle_smoke.py"
```

Le smoke doit terminer par `DOCUMENT_LIFECYCLE_SMOKE_OK`.
