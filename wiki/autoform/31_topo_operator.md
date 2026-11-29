# AutoForm AFplus R12F : un opérateur topologique (calcul du côté de trim)

Livrable de la tâche 4 (décompilation ciblée). Cette fiche décrit la **structure de contrôle d'une fonction cœur** de la DLL `Business_AFMBaseTopoOperators.dll` : l'opération géométrique `AFMBsMorphingUtilities::CalculateTrimSides`, qui décide, pour chaque boucle de courbe de découpe (trim), quel côté de la surface conserver.

Comme pour `30_solver_pipeline.md`, le texte distingue ce qui est **observé** dans le décompilé (porteur d'un `[SOURCE_ID]`) de ce qui est **présumé / interprété** (rôles, sémantique géométrique non prouvée par le code).

**Cadre légal.** Description de mécanisme à des fins d'interopérabilité et d'apprentissage. Aucun code propriétaire n'est reproduit verbatim : seules des signatures courtes, des adresses et des noms de symboles RTTI/démanglés servent de preuves. L'installation est lue en lecture seule.

## 1. Méthode et format des preuves

- Même dispositif que `30_solver_pipeline.md` : projet Ghidra 12.1.4 sauvegardé, interrogé via `-process -noanalysis` et les scripts `tools/re/ghidra_scripts/`.
- `Business_AFMBaseTopoOperators.dll` : PE x86-64, 57 642 fonctions, **sans PDB** mais **RTTI récupéré** : les noms de classes et de méthodes (démanglés MSVC) sont fiables. Le fichier d'export des fonctions a servi à repérer les familles d'opérateurs (`AFMBs…TopOperator`) et les utilitaires géométriques associés.
- **Format `[SOURCE_ID]` = `[{binaire}:{fonction}@{adresse}]`.**
- Choix de la cible : parmi les opérateurs concrets (familles `AFMBsTrimTopOperator`, `AFMBsProjectionTopOperator`, `AFMBsProfileTopOperator`…), `CalculateTrimSides` a été retenue car sa signature est **entièrement typée** (types `AFMBsTopBody`, `AFMMthWire`, `AFMBsListOfBool`), sa taille est maîtrisable, et son algorithme — déterminer le côté conservé d'un trim — est central pour la mise en forme de panneaux de carrosserie.

## 2. Identité et signature

Symbole démanglé (depuis le nom décoré `?CalculateTrimSides@AFMBsMorphingUtilities@@SA_N…`) :

`static bool AFMBsMorphingUtilities::CalculateTrimSides(AFMBsTopBody_ptr& body1, AFMBsTopBody_ptr& body2, ListVofAFMBsTopBody_ptr& loops, bool& outSide, AFMBsListOfBool& outSideFlags)`

C'est une **méthode statique** de la classe `AFMBsMorphingUtilities`, d'appelant unique `FUN_180d9ac50`. *Fait observé* (signature démanglée + xref unique). [Business_AFMBaseTopoOperators.dll:AFMBsMorphingUtilities::CalculateTrimSides@18000de27] [Business_AFMBaseTopoOperators.dll:FUN_180d9ac50@180d9ac50]

*Interprétation* : `body1` = surface à découper, `body2` = surface/outil de référence, `loops` = boucles de découpe, `outSideFlags` = booléen de côté **par boucle**, `outSide` = booléen de côté **global**. Les noms de types sont observés ; le rôle de chaque corps est *présumé* (déduit de l'usage, voir section 3).

## 3. Structure de contrôle

L'ossature est une **boucle unique sur les boucles de trim**, encadrée par une initialisation et une finalisation. Tous les énoncés de cette section sont des faits observés dans [Business_AFMBaseTopoOperators.dll:AFMBsMorphingUtilities::CalculateTrimSides@18000de27], sauf mention « interprétation ».

**Initialisation.** `AFMBsListOfBool::RemoveAll(outSideFlags, true)` vide la liste de sortie, puis `iVar3 = ListVofAFMBsTopBody_ptr::Size(loops)` donne le nombre de boucles. Un **garde** exige que `body1` et `body2` aient une représentation non nulle (champ `+8`) et que `iVar3 > 0` ; sinon la fonction retourne `false` sans rien produire.
[Business_AFMBaseTopoOperators.dll:AFMBsMorphingUtilities::CalculateTrimSides@18000de27]

**Boucle `do { … } while (uVar9 < iVar3)` sur chaque boucle de trim.** Pour l'index `uVar9` :

- `loops[uVar9]` est récupéré par `ListVofAFMBsTopBody_ptr::operator[]`, et son fil géométrique est extrait par `AFMBsTopBody::GetAFMMthWire(…)`.
  [Business_AFMBaseTopoOperators.dll:AFMBsMorphingUtilities::CalculateTrimSides@18000de27]

- **Recherche d'un point le plus proche.** Si le fil contient des courbes (`lStack_300 != 0`), la fonction itère sur les segments (`ListVofAFMMthCurve_ptr::Size`) et, pour chaque segment, calcule son **point milieu** via `AFMMthWire::GetCenterPointOfSegment`, puis évalue une valeur (distance) à `body2` par un appel virtuel au décalage `+0x140` de la vtable de `body2`, en retenant le **minimum** (`dVar12 < dVar13`). Pour les fils courts (`iVar4 < 4` segments), le balayage est complété par les **points d'extrémité** (`GetEndPointOfSegment`). Si le fil est vide, un point/direction de repli est obtenu par l'appel virtuel `+0x108`.
  [Business_AFMBaseTopoOperators.dll:AFMBsMorphingUtilities::CalculateTrimSides@18000de27]
  *Interprétation* : l'appel `+0x140` renvoie une distance signée point↔surface, d'où l'échantillon « le plus proche ». *Présumé* (appel virtuel non résolu, section 5).

- **Décision de côté par produit mixte.** La fonction obtient un triplet (point + deux directions) par l'appel virtuel `+0x130` sur `body2` **et** sur `body1`, calcule un vecteur par **produit vectoriel** (composantes `dStack_1c0/1b8/1b0`), puis un **produit mixte** (somme `dStack_218·… + dStack_220·… + dStack_210·…`). Le **signe** de ce scalaire fixe le booléen de côté de la boucle : `bVar11 = (produit_mixte < 0.0)`.
  [Business_AFMBaseTopoOperators.dll:AFMBsMorphingUtilities::CalculateTrimSides@18000de27]
  *Interprétation* : les triplets `+0x130` sont des repères locaux (point + normale/tangentes) et le signe du produit mixte traduit l'orientation relative des surfaces, donc le demi-espace « intérieur ». *Présumé.*

- **Suivi d'une boucle de référence.** La boucle dont la valeur `dVar13` (distance à `body2`) est la plus faible est mémorisée (`uVar10 = uVar9`, `dVar2 = dVar13`). *Fait observé* ; l'étiquette « boucle maîtresse / la plus proche de la surface de référence » est une *interprétation*.
  [Business_AFMBaseTopoOperators.dll:AFMBsMorphingUtilities::CalculateTrimSides@18000de27]

- **Publication par boucle.** `AFMBsListOfBool::Append(outSideFlags, bVar11)` ajoute le booléen de côté de cette boucle.
  [Business_AFMBaseTopoOperators.dll:AFMBsMorphingUtilities::CalculateTrimSides@18000de27]

**Gate de diagnostic.** Quand `DAT_181927f34 > 0`, un bloc construit un libellé « Inner Bound » et trois `AFMMth3DLine` (point + directions) affichés par `AFMMth3DLine::DisplayThis` ; ce bloc n'écrit aucune des sorties de la fonction. *Fait observé* ; « sortie de débogage conditionnée par un niveau de verbosité » est une *interprétation*.
[Business_AFMBaseTopoOperators.dll:AFMBsMorphingUtilities::CalculateTrimSides@18000de27]

**Finalisation.** Si `uVar10 >= 0`, la fonction recalcule un vecteur entre les points mémorisés de la boucle retenue, un produit vectoriel et un **produit mixte avec le triplet de `body1`** (appel virtuel `+0x130`), et stocke son signe dans `*outSide`. Le retour vaut `true` **seulement si** `AFMBsListOfBool::Size(outSideFlags) == iVar3` (un booléen produit par boucle).
[Business_AFMBaseTopoOperators.dll:AFMBsMorphingUtilities::CalculateTrimSides@18000de27]
*Interprétation* : `*outSide` est le **côté global** de la découpe et le test final est un **contrôle de cohérence**. *Présumé.*

## 4. Synthèse du mécanisme (interprétation)

*Présumé, d'après la structure observée en section 3* : l'opérateur ne modifie pas la topologie, il **classifie**. Pour chaque boucle de découpe, il échantillonne la courbe (milieux puis, si besoin, extrémités), retient le point le plus proche de la surface de référence, puis tranche le côté à conserver par le **signe d'un produit mixte** de repères locaux des deux corps. Le résultat est un vecteur de booléens (un par boucle) plus un booléen global. Ce serait une brique de décision en amont d'une opération de trim proprement dite (suppression de faces, reconstruction de contours) — rôle non prouvé par le code.

## 5. Zones « non résolu »

- **Appels virtuels `+0x108`, `+0x130`, `+0x140`.** Dispatchs dynamiques sur les vtables de `body1`/`body2` ; la **classe concrète** et donc la sémantique exacte (hypothèses : point+normale pour `+0x130`, distance/projection signée pour `+0x140`, point/direction de repli pour `+0x108`) **ne sont pas résolues statiquement**. Toute lecture géométrique de la section 3 en dépend. **Non résolu.**
- **Constantes `DAT_18153b508`** (valeur initiale de la distance minimale, sentinelle « grande distance » — *présumé*) et **`DAT_181913518`** (échelle d'affichage des lignes de debug — *présumé*) : non identifiées numériquement. **Non résolu.**
- **Liaison à un opérateur précis.** La méthode est statique (`AFMBsMorphingUtilities`) ; son appelant unique `FUN_180d9ac50` n'est pas nommé par RTTI, donc le rattachement à `AFMBsTrimTopOperator` plutôt qu'à un opérateur de morphing **n'est pas confirmé**. **Non résolu.**

## 6. Note de sécurité (contenu cible)

Les seules chaînes rencontrées dans ce code (« Inner Bound », noms de types démanglés) sont des libellés de diagnostic internes. **Aucune directive exécutable, aucune tentative d'injection de prompt** dans le contenu de la cible.
