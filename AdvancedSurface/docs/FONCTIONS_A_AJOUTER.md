# Fonctions CATIA GSD à ajouter — analyse consolidée

Sources : aide en ligne CATIA GSD (https://www.maruf.ca/files/catiahelp/ : pages `sdgug_C2`, `cfyug_C2`, `cfyugfss_C2`), libellés des
panneaux lus dans l'installation B21 (`RAPPORT_UI_GSD.md`, noms français de `CATShapeDesignCommandHeader.CATNls`), classes et
opérateurs relevés dans le décompilé (`RAPPORT_GSD_COMPLET.md`). Rien ci-dessous n'est du code CATIA lu : les algorithmes sont
décrits par leur comportement documenté, la réalisation FreeCAD/OpenCASCADE est notre choix.

Principe de travail : une fonction à la fois — tu envoies les captures de la boîte CATIA, je la reproduis, tu testes, on passe à la suivante.

## Ordre proposé (dépendances)

| # | Fonction (nom CATIA français) | Pourquoi dans cet ordre |
|---|---|---|
| 1 | **Système d'axes** puis **Axe** | base des transformations (coordonnées, affinité, axe à axe) ; le bloc « Référence » des points s'y appuie déjà |
| 2 | **Courbe (Spline)** | courbe de base très utilisée (sections, guides) |
| 3 | **Extraction** et **Extraction multiple** | alimente toutes les autres opérations (propagation, seuils) |
| 4 | **Transformations** : Translation, Rotation, Symétrie, Homothétie, Affinité, Axe à axe | fondation de la répétition |
| 5 | **Courbe isoparamétrique** | extraction de courbes de surface |
| 6 | **Décalage de courbe 3D** | variante 3D de la courbe parallèle |
| 7 | **Loi** | consommée par Courbe parallèle, Balayage, Décalage variable |
| 8 | **Répétitions** : Répétition d'objet, Répétition de points et de plans, Plans entre deux autres | s'appuient sur les transformations et sur les points sur courbe |

---

## 1. Système d'axes (« Axis System ») et Axe (« Axis »)

### Système d'axes — boîte « Définition du système d'axes »
- **Types** : *Standard* (origine + 3 directions orthogonales), *Rotation d'axe* (comme Standard + un angle depuis une référence, par exemple une arête), *Angles d'Euler* (angle 1 : rotation autour de Z qui amène X en N ; angle 2 : rotation autour de N qui amène Z en W ; angle 3 : rotation autour de W).
- **Champs** : *Origine* (point : menus contextuels Créer un point, Coordonnées, Créer un milieu, Créer une extrémité), *Axe X*, *Axe Y*, *Axe Z* (droite, point ou plan ; menus Créer une droite, Rotation…, Coordonnées…, Aucune sélection), *Inverser* (près de l'axe Y), bouton *Plus…* (tableau origine + X/Y/Z), case *Courant*, case *Sous le nœud Systèmes d'axes*.
- **Règles** : saisie partielle (les directions non choisies sont calculées) ; ordre de sélection significatif : le premier axe définit son axe, le deuxième définit le plan avec le premier, le troisième choisit le côté du plan ; droitier ou gaucher (trait plein, tirets, pointillés selon l'état courant) ; les points créés par coordonnées sont relatifs au système courant.
- **Réalisation FreeCAD** : objet `App::LocalCoordinateSystem` (déjà accepté par le bloc « Référence » des points) ; propriété *Courant* qui désigne le repère de référence de la session ; les axes calculés à partir de la sélection (règle de l'ordre).

### Axe — boîte « Définition de l'axe »
- **Éléments acceptés** : cercle ou arc, ellipse ou arc, courbe oblongue, surface de révolution.
- **Type d'axe** : cercle → *Aligné avec la direction de référence* / *Normal à la direction de référence* / *Normal au cercle* (champ *Direction* si le plan du cercle n'est pas normal à la surface) ; ellipse et oblongue → *Axe majeur* / *Axe mineur* / *Normal à l'ellipse (oblong)* ; surface de révolution → son propre axe (liste désactivée).
- **Résultat** : une droite « Axe.xxx » ; affichage *infini* ou *limité au bloc de géométrie* (option générale).
- **Réalisation FreeCAD** : OpenCASCADE donne axe et plan des cercles/ellipses (`Curve.Axis`, `MajorRadius` …), surfaces de révolution : `Surface.Axis`.

## 2. Courbe (Spline) — boîte « Définition de la courbe »
- **Champs** : *Points de la courbe* (liste, boutons ajouter après / avant, supprimer, remplacer), case *Type Wilson-Fowler* (facultative), case *Géométrie sur support* + *Support* (plan ou surface : la courbe est projetée), case *Fermer la courbe*, bouton *Afficher les paramètres*.
- **Contraintes** (après *Afficher les paramètres*) : *Tangentes* : *Direction de départ* / *Direction d'arrivée* ; par point : *Dir. tangente* explicite (droite ou plan) ou *depuis une courbe* ; *Tension tangente* ; *Inverser tgt.*, *Supprimer tgt.*, *Supprimer cour.* ; **courbure** : *Dir. courbure* + *Rayon de courbure* (exige une tangente au même point ; direction projetée dans le plan normal à la tangente).
- **Règles** : au moins 2 points ; points non plus proches que la résolution ; fermeture seulement si la géométrie le permet.
- **Réalisation** : `mathkit/spline.py` fournit déjà Wilson-Fowler (tangentes circulaires) ; reste l'interpolation avec tangentes/courbures imposées (BSpline OpenCASCADE `interpolate` avec tangentes) et la projection sur support.

## 3. Extraction (« Extract ») et Extraction multiple
- **Boîte « Définition de l'extraction »** : *Élément(s) à extraire* (arêtes, faces, volumes ; sélection multiple), *Type de propagation* : *Continuité en point* (sans trou ; seul le seuil de distance agit), *Continuité en tangence* (seuils de distance et d'angle ; erreur si non tangent), *Continuité en courbure* (courbe ; tous les seuils), *Aucune propagation*.
- **Paramètres (courbes)** : *Seuil de distance* 0,001 à 0,1 mm (défaut 0,1) ; *Seuil angulaire* 0,5° à 5° (défaut 0,5°) ; *Seuil de courbure* : rapport r de 0 à 1 (défaut 0,98) : une discontinuité est lissée si ‖ρ1−ρ2‖ / max(‖ρ1‖,‖ρ2‖) < (1−r)/r.
- **Options** : *Mode complémentaire* (extrait ce qui n'était pas sélectionné), *Fédération* (groupe les sous-éléments), *Support* (arête interne : stabilise l'orientation).
- **Extraction multiple** : même boîte pour plusieurs éléments **du même type** (le premier donne le type) ; un seul résultat.
- **Règles** : propagation sur arêtes de bord ignore les arêtes internes ; plusieurs solutions → arrêt au point de jonction ; résultat non connexe → choisir la partie à garder ; entre pièces d'un produit : seulement « Aucune propagation ».
- **Réalisation** : la propagation existe déjà côté Limite (propagation en tangence 0,5°) ; à généraliser (distance, angle, courbure) ; l'extraction rend une copie de la sous-forme (`Part` sous-éléments), la fédération = regroupement dans un composé.

## 4. Transformations (« Translate, Rotate, Symmetry, Scaling, Affinity, Axis To Axis »)
Toutes : *Élément* (point, ligne, surface, volume ; un système d'axes aussi), case *Masquer/Afficher l'élément initial*, option *Résultat : Surface / Volume* (volumes seulement, nécessite Optimizer), résultat nommé « Translate.xxx » etc., l'élément d'origine est inchangé, case *Répéter l'objet après OK* (voir répétitions).
- **Translation** — *Définition du vecteur* : *Direction, distance* (droite ou normale d'un plan, ou composantes X Y Z par menu contextuel ; *Distance*), *Point à point* (*Point de départ*, *Point d'arrivée*), *Coordonnées* (*X, Y, Z*, *Système d'axes* : défaut = courant ou « Défaut » ; changer de système recalcule les coordonnées pour garder l'élément en place).
- **Rotation** — *Mode de définition* : *Axe-Angle* (défaut ; angle éditable ou manipulateur), *Axe-Deux éléments* (axe + angle défini par deux éléments point/droite/plan : 6 combinaisons), *Trois points* (axe = normale au plan des 3 points passant par le 2ᵉ ; angle entre P2P1 et P2P3) ; flèche rouge d'orientation inversable.
- **Symétrie** — *Élément*, *Référence* (point, droite ou plan).
- **Homothétie** — *Élément*, *Référence* (point, plan ou surface plane), *Rapport*.
- **Affinité** — *Élément*, *Système d'axes* (*Origine*, *Plan XY*, *Axe X*), *Rapports X, Y, Z*.
- **Axe à axe** — *Élément*, *Référence* (système d'axes initial), *Cible* (système d'axes final) ; la géométrie est dupliquée.
- **Réalisation** : `shape.transformGeometry` (matrice) pour affinité/homothétie non uniforme ; `Placement` pour rigides ; les transformations produisent une copie (association paramétrique conservée par la feature).

## 5. Courbe isoparamétrique — boîte « Courbe isoparamétrique »
- **Champs** : *Support* (une ou plusieurs surfaces), *Point* (position sur le support), *Direction* (élément géométrique), *Cellules permutées* (cellules dont le sens de propagation a été échangé ; liste éditable), icône *Permuter U/V*.
- **Manipulateur** (menu contextuel) : *Éditer* (définir par paramètres, option *Relatif*, *Longueur vraie*, *Réinitialiser l'origine*), *Garder ce point*, *Permuter UV*.
- **Résultat** : « Isoparamètre.n » + un point et une droite (orientation) créés ; la courbe reste associée au support.
- **Réalisation** : `Surface.uIso(v)` / `vIso(u)` d'OpenCASCADE ; sur plusieurs surfaces : propagation de cellule en cellule (à préciser avec tes captures).

## 6. Décalage de courbe 3D — boîte « Définition du décalage de courbe 3D »
- **Champs** : *Courbe* (continue en tangence, non colinéaire à la direction), *Direction de tirage* (direction de dépouille, pas celle de la courbe ; un plan donne sa normale ; flèche inversable), *Décalage* (valeur), bouton *Aperçu*.
- **Paramètres de coin** (singularités) : *Rayon* (si le rayon de courbure de la courbe est inférieur au décalage, des courbes de coin 3D comblent les trous), *Tension* (forme des courbes de coin).
- **Réalisation** : décalage dans les plans perpendiculaires à la direction de tirage (`makeOffset2D` par section) + raccords de coin ; à valider avec tes captures (les champs exacts ne figurent pas dans la page texte).

## 7. Loi (« Law »)
- **Boîte « Définition de la loi »** : *Référence* (droite de référence), *Définition* (courbe de définition) : la loi est la distance entre les points de la droite et les points correspondants de la courbe ; *Analyse* (X = abscisse curviligne en %, Y = distance, case *Paramètre X sur la définition*) ; *Échelle* (amplitude) ; case *Loi hétérogène* avec *Unité appliquée* (aucune = rapport ; degré, radian, grade = angle) et *Unité de mesure*.
- **Règles** : valeurs négatives permises (changement de signe à l'intersection) ; longueurs différentes → zone commune ; sans « paramètre X sur la définition », la courbe ne doit pas couper plus d'une fois le plan normal à la droite.
- **Usage** : *Courbe parallèle* (champ *Loi…*, option *Deux côtés*), balayages, décalage variable ; lois Knowledge Advisor aussi.
- **Réalisation** : objet « loi » = fonction d'évaluation échantillonnée (spline) ; à brancher dans Courbe parallèle puis Balayage.

## 8. Répétitions
- **Répétition d'objet** (« Object Repetition ») : objets pris en charge : points sur courbe, droites à angle ou normales à une courbe, plans à angle, plans décalés, surfaces décalées, résultats de translation/rotation/homothétie. Champs : *Instance(s)* (nombre), *Mode de répétition* *Absolu* / *Relatif*, case *Utiliser la même référence pour les fonctions répétées* (sinon : *Référence : fonction répétée précédente*), case *Créer dans un nouveau corps*.
- **Répétition de points et de plans** (« Points & Planes Repetition ») : *Premier point* (si point sur courbe : la courbe se remplit ; sinon *Extrémité par défaut*), *Courbe*, bouton *Inverser la direction* (ou flèche), *Deuxième point* (limite facultative ; par défaut une extrémité), *Paramètres* : *Instances* ou *Instances et espacement* (seulement avec un point sur courbe), *Instances*, *Espacement*, *Aperçu*, cases *Avec les extrémités*, *Créer aussi des plans normaux*, *Créer dans un nouveau corps*. Résultat : points « Point.xxx » régulièrement espacés.
- **Plans entre deux autres** (« Planes Between ») : *Plan 1*, *Plan 2*, *Instance(s)*, *Inverser la direction*, *Aperçu*, *Créer dans un nouveau corps*. Résultat : plans « Plan.xxx » équidistants.
- **Restrictions** : pas de sous-élément d'une feature (arête, face) ni d'un système d'axes ; pas d'annulation locale.
- **Réalisation** : pur calcul de points/plans à pas régulier sur courbe (abscisse curviligne) ou par interpolation de plans ; la répétition d'objet rappelle la feature source avec un paramètre multiplié (modèle « instance » : copies liées).

---

## Ce que j'attends de toi pour chaque fonction
1. La boîte CATIA ouverte dans chaque **mode / type** (menus déroulants dépliés).
2. Un cas simple avec le résultat dans la vue.
3. Ce qui te semble important ou faux dans ma reproduction après l'essai.
