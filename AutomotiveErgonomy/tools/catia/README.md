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
