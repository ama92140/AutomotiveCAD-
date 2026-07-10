# Limites de la validation ergonomique (étape 8)

Ce document borne EXPLICITEMENT ce que la couche ergonomie MVP valide et
ne valide pas. Objectif : ne jamais présenter une valeur heuristique comme
calibrée, ni affirmer une conformité normative non démontrée.

## Ce qui est calibré (donnée réelle)

- **Point H** : issu de `AutomotiveVehicle.HxX/HxY/HxZ` — donnée métier du
  véhicule. `DriverHPoint` en est la représentation synchronisée.
- **Placement mannequin** : origine locale du STEP (= point H, vérifié par
  `Point_Repere` à 0,0,0) amenée sur le point H véhicule. Aucun décalage
  arbitraire.
- **Points œil / sommet de tête** : disponibles depuis les fichiers SYNTH
  (`reference_points()`), par percentile et rang.

## Ce qui est HEURISTIQUE (marqué)

- **Point talon** : relation géométrique au point H (dx=+350, dz=−420 mm).
  `is_heuristic=True`, `HEURISTIC_HPOINT_OFFSET_MVP`. **Non calibré.**

## Ce qui N'EST PAS validé

- Aucune conformité SAE J1100 / réglementaire (le rapport
  `AUTO_ValidateErgonomics` porte un `disclaimer` explicite).
- La « Relation confort Hx » peut être évaluée géométriquement (étape 9),
  mais son repère reste une interprétation documentée non certifiée. Le
  résultat est un diagnostic de distance, jamais une conformité normative ;
  avec un talon heuristique il ne vaut pas calibration.
- Les points œil et lignes de vision peuvent être construits, mais aucun
  angle n'est validé comme normatif. Aucune vérification d'angles
  articulaires ou d'accessibilité n'est encore réalisée.
- Orientation du mannequin supposée alignée sur ISO 4130 (rotation nulle) ;
  ajustable via `MannequinInstance.CalibrationOffset` mais non calibrée.

## Données manquantes (bloquantes pour aller plus loin)

- point talon / AA27 / longueur tibia / relation cheville-talon ;
- corps mannequin F05 et H95 (seul H50 présent) ;
- volumes segmentaires (head/torso/leg… : dossiers vides).

## Statuts du rapport de validation

- `VALID` : point H cohérent, talon présent, mannequin placé, sans warning ;
- `WARNING` : présent mais avec heuristique(s) ou données partielles ;
- `INVALID` : incohérence détectée (ex. point H véhicule ≠ référence) ;
- `INCOMPLETE` : données insuffisantes pour toute vérification.

Le rapport de validation liste toujours `checks`, `missing_data`, `warnings`,
`tolerances` et un `disclaimer`.

Le bilan consolidé de l'étape 10 (`automotive.ergonomics.report`) conserve
en plus `normative_status=NOT_ASSESSED`. Les angles articulaires et volumes
alloués restent `NOT_AVAILABLE` tant qu'aucune donnée vérifiable ne les
définit dans le dépôt.
