# Macro CATIA : export des paramètres, relations et règles

`ExportKnowledge.CATScript` écrit dans un fichier JSON tout ce que l'automatisation CATIA V5 donne d'un CATPart (ou des CATPart d'un CATProduct) :
l'arbre des paramètres (nom, chemin, type, valeur, liste de valeurs d'un paramètre multi-valeurs), les relations (formules, règles, vérifications,
programmes, lois, tables de conception, ensembles de relations) et la liste de ce que CATIA a refusé de donner (`errors`). La macro ne modifie jamais le modèle.

## Lancer la macro
1. Ouvrir le CATPart (ou le CATProduct) dans CATIA V5 et le laisser actif.
2. **Outils > Macro > Macros…**, bouton **Bibliothèques de macros…**, **Ajouter une bibliothèque existante**, choisir ce dossier (`tools/catia`).
3. Choisir `ExportKnowledge.CATScript`, la macro `CATMain`, puis **Exécuter**.
4. Le fichier `<document>.catia_export.json` est écrit à côté du document (dossier temporaire si le document n'est pas enregistré).

Dans FreeCAD : barre **Ergonomie PDC** > **Importer un export CATIA (JSON)** applique les paramètres du mannequin 2D et résume le contenu.

## Ce qui est vérifié, ce qui ne l'est pas
- La logique de la macro (parcours de l'arbre, échappement du JSON, retours à la ligne et guillemets des formules, ensembles de relations) est essayée hors CATIA par
  `mock_harness.vbs`, qui lui fournit un faux modèle aux mêmes noms de types ; le test `tests/test_automotive_ergonomy.py` l'exécute.
- Les **noms exacts des propriétés de l'automatisation CATIA** (corps d'une règle, d'une vérification, liste de valeurs d'un paramètre multi-valeurs, réactions)
  sont écrits de mémoire et testés avec plusieurs variantes : tout ce qui n'a pas répondu apparaît dans `errors` ou en valeur `null`. **Après le premier vrai
  essai, envoyez-moi le JSON** : j'ajuste la macro d'après ce qu'il contient.
- Les **réactions** (événements du Knowledge Advisor) ne sont peut-être pas exposées par l'automatisation : si elles manquent du JSON, il faudra les recopier à la main
  ou passer par un autre export.

## Arbre de construction (deuxième version de la macro)
Chaque pièce porte en plus `constructions` : `nodes` (ensembles géométriques, corps, éléments de surface/fil, fonctions de forme) et `sketches`.
- `kind` / `type` : le type d'automatisation de l'élément (`HybridShapeLinePtPt`, `HybridShapePointCoord`, `Pad`, `Sketch`…) = la **commande qui l'a créé**.
- `path` / `parent` / `index` : place dans l'arbre et ordre de création.
- `inputs` : objets dont l'élément est issu (dépendances parent → enfant), quand CATIA les expose ; `parameters` : paramètres appartenant à l'élément.
- `sketches` : géométries (points, droites, cercles, mode construction), contraintes et cotes de chaque esquisse.
- Les tables de conception donnent leur fichier, leurs configurations et la configuration active (`design_table`).

Dans FreeCAD, `ergonomy_core.catia_export` fournit `construction_tree`, `tree_text`, `creation_commands`, `children_of` et `sketches`.
Ce volet n'est essayé que sur le faux modèle : les noms de propriétés réels peuvent différer. Relancer la macro sur ERGOMAN2D et renvoyer le JSON, avec le fichier
Excel de la table `Dimensions_mannequin` (dimensions par percentile).

## Troisième version de la macro (format 2) : de quoi reconstruire les objets
Pour reprendre des modèles CATIA génériques (pédales, colonne de direction, volant…) sans refaire les exports à la main, la macro écrit en plus :
- **Esquisses** : `absolute_axis` (origine, direction horizontale, direction verticale dans le repère de la pièce), droites, cercles et arcs (`start_angle`, `end_angle`),
  ellipses et courbes NURBS (`nurbs` : pôles, poids, degré, nœuds ; `source` indique quelle méthode de l'automatisation a répondu).
- **Éléments de fil et de surface** : `coordinates` (points par coordonnées) et `resolved` (géométrie mesurée par SPAWorkbench : point, plan, direction, extrémités d'une droite,
  centre et rayon, centre de gravité, longueur, aire).
- **Repères** (`axis_systems`) de chaque pièce et, pour un CATProduct, l'**assemblage** (`assembly` : instance, numéro, document, position = axes x, y, z puis origine).
- **STEP** : la macro demande s'il faut écrire le document entier et chaque ensemble géométrique / corps dans `<document>.catia_export.json_files` (liste dans `step_files`).
  Les ensembles sont copiés dans un document temporaire puis fermés : le modèle n'est pas touché. C'est le secours pour les surfaces et les courbes que l'automatisation ne détaille pas.

Dans FreeCAD, **Ergonomie PDC > Reconstruire un export CATIA** crée un groupe par pièce avec une forme par esquisse (courbes exactes, NURBS avec leurs poids), les points et droites
3D résolus et les STEP ; le compte rendu liste ce que CATIA n'a pas détaillé. Les fonctions pures (sans FreeCAD) sont dans `ergonomy_core.catia_export` (`sketch_frame`, `sketch_curves`,
`missing_curves`, `resolved_elements`, `assembly`, `step_files`) et la reconstruction dans `ergonomy_core.catia_rebuild`.

**Non vérifié dans un vrai CATIA** : comme pour la version 2, les noms exacts des méthodes d'automatisation (`GetAbsoluteAxisData`, `GetControlPoint`, `GetPlane`, `AxisSystems`,
`PasteSpecial`…) sont écrits de mémoire et essayés avec des variantes ; tout refus est noté dans `errors` ou en `null`. Lancer la macro sur un modèle réel et renvoyer le JSON :
je règle les noms d'après ce qu'il contient.

### Version 3.1 : sondes
Quand l'automatisation ne donne pas les pôles d'une courbe (Spline2D) ou le centre d'un cercle, la macro écrit dans `probes` les noms de propriétés et de méthodes qui ont répondu
sur un exemplaire de chaque type : le JSON suivant permet de régler les noms exacts. Les ensembles « références externes » ne sont plus copiés pour le STEP (CATIA refuse la copie).
Les accents que CATIA restitue mal dans le JSON (U+FFFD) sont tolérés par `catia_rebuild.find_step` pour retrouver les fichiers STEP.

## Conception pédale (`ergonomy_core.pedal`)
Lit les exports de l'épure d'accélérateur, de débrayage et d'ergonomie transversale : point H (X_HX, Y_HX, Z_HX), point talon sur le plancher, contacts de début et de fin de course par percentile.
`mannequin_pedal_inputs` les donne dans le repère du mannequin (x vers l'avant, relatif au point H) ; avec « Semelle dirigée du talon vers la pédale » (cinématique `Libre_Direction_pedale`),
le squelette retrouve l'angle tibia-semelle de CATIA (H50 début de course : 78,0°).
