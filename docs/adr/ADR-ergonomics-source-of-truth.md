# ADR — Source de vérité ergonomique

- Statut : accepté (étape 8, 2026-07-10)
- Contexte : réconcilier le point H du véhicule GUI (`HxX/HxY/HxZ`) et les
  points MVP de l'étape 6 (`DriverHPoint`/`DriverHeelPoint`), en s'appuyant
  UNIQUEMENT sur les données réellement présentes dans `ergo_data`
  (voir `docs/ERGO_DATA_INVENTORY.md`).

## Point H

- Quand un `AutomotiveVehicle` fournit `HxX/HxY/HxZ` : **ces propriétés sont
  la source de vérité**. `DriverHPoint` en est une représentation
  géométrique synchronisée — il ne conserve jamais silencieusement une
  autre valeur.
- Sans véhicule : le point H peut être fourni explicitement par
  l'utilisateur ; un fallback heuristique n'est autorisé que **marqué**
  (`IsHPointHeuristic=True`, `HPointSource=HEURISTIC`, méthode documentée).
- `AUTO_SyncDriverHPoint direction=auto` : le véhicule est prioritaire ;
  jamais d'écrasement d'une valeur métier par une heuristique.

## Point talon

Priorité imposée :
1. valeur explicite dans les données/propriétés — **ABSENTE** dans ce dépôt ;
2. relation géométrique calibrée — **INDISPONIBLE** (aucune donnée talon) ;
3. valeur utilisateur (`x/y/z` de `AUTO_SyncDriverHeelPoint`) ;
4. fallback heuristique **marqué** (`is_heuristic=True`).

Interdiction d'introduire une valeur AA27, longueur de tibia ou loi de
confort non retrouvée et vérifiée localement. Les données manquantes sont
listées dans le résultat (`missing_data`).

## Mannequins

- Ressources externes référencées, pas des sources de vérité du véhicule.
- Catalogue dérivé des fichiers réels (aucun nom codé en dur).
- Placement dépendant du point H et du référentiel ISO 4130 ; pas de
  troisième jeu de coordonnées H/talon indépendant.
- Géométrie stockée dans l'objet (`SourceShape`) → survit au save/reload
  sans le fichier source.

## Géométries de référence (étape 9)

- Les points œil et sommet de tête sont des offsets lus dans les fichiers
  SYNTH et restent liés au même `DriverHPoint`.
- L'enveloppe tête H95 est une géométrie filaire de référence, pas un volume
  réglementaire.
- La relation de confort peut être interrogée comme une courbe géométrique.
  Son repère talon est une interprétation documentée non certifiée ; aucun
  statut de distance n'est une conformité.
- L'angle d'une ligne de vision est toujours une valeur utilisateur
  explicite, jamais une constante anthropométrique cachée.

## Interdits

- Présenter le point talon comme calibré.
- Affirmer une conformité SAE/réglementaire sans donnée locale vérifiable.
- Créer une constante anthropométrique non justifiée par un fichier ou une
  propriété du dépôt.
- Dupliquer les coordonnées H/talon dans des objets sans lien clair.
