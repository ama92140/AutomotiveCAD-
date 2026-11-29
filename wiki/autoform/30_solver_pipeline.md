# AutoForm AFplus R12F : pipeline du solveur d'emboutissage

Livrable de la tâche 4 (décompilation ciblée). Cette fiche décrit la **structure de contrôle d'une fonction cœur** du solveur `AFFormingSolver.exe` : la boucle d'itération d'équilibre `FUN_140318b2c`.

Les interprétations physiques s'appuient sur les modèles publics de l'`AF_API` (en-têtes livrés par AutoForm) : solution **incrémentale pilotée en pas de temps**, **écoulement de matière par nœud**, traitement de **contact above/below** (une face d'outil de chaque côté de la tôle), **solution thermique couplée** optionnelle et **post de fin d'incrément**. Ces modèles servent d'hypothèses de lecture ; le texte distingue systématiquement ce qui est **observé** dans le décompilé (porteur d'un `[SOURCE_ID]`) de ce qui est **présumé / interprété** via ce modèle.

**Cadre légal.** Description de mécanisme à des fins d'interopérabilité et d'apprentissage. Aucun code propriétaire n'est reproduit verbatim : seules des signatures courtes, des adresses et des noms de symboles servent de preuves. L'installation est lue en lecture seule.

## 1. Méthode et format des preuves

- Projet Ghidra 12.1.4 pré-analysé et sauvegardé (`autoform-re`), interrogé **sans ré-analyse** via `analyzeHeadless … -process -noanalysis` et les scripts `tools/re/ghidra_scripts/` (`SearchStrings.java`, `DecompileFunction.java`, `FunctionXrefs.java`).
- `AFFormingSolver.exe` : PE x86-64, 19 233 fonctions, **sans PDB**. Les noms `FUN_<adresse>` sont donc des étiquettes d'adresse, pas des symboles d'origine ; les chaînes de journalisation et les routines MKL servent d'ancres sémantiques.
- **Format `[SOURCE_ID]` = `[{binaire}:{fonction}@{adresse}]`.** Quand une preuve repose sur une instruction précise (référence de chaîne), l'adresse de l'instruction est aussi donnée dans le texte.
- Convention de rigueur : un énoncé non marqué, suivi d'un `[SOURCE_ID]`, est une **observation directe** du décompilé (flux de contrôle, appels, constantes, références de chaînes). Tout énoncé reposant sur le modèle `AF_API` ou sur une déduction est explicitement marqué **« présumé »** ou **« interprétation (modèle AF_API) »**.
- Point d'entrée de l'analyse : recherche de chaînes du solveur, qui a fait émerger un **cluster d'équilibre** autour des messages « due to divergence of equilibrium iteration » (@`141d81634`, référencé depuis `FUN_140318b2c` en `14031ad1c`) et « due to bad convergence of equilibrium iteration » (@`141d81660`, référencé en `14031aca6`). `FUN_140318b2c` est la **seule** fonction à référencer ces deux chaînes, d'où son choix comme fonction cœur.

## 2. Contexte : où se situe `FUN_140318b2c`

`FUN_140318b2c` possède un **unique appelant**, `FUN_1401547f0` [AFFormingSolver.exe:FUN_1401547f0@1401547f0] (fait observé : xref unique). Il existe par ailleurs des fonctions bordant l'écriture d'incrément, `afzStartOfIncrement` [AFFormingSolver.exe:FUN_140be8370@140be8370] et `afzEndOfIncrement` [AFFormingSolver.exe:FUN_140be4c80@140be4c80] (fait observé : noms issus des chaînes `afzStartOfIncrement`/`afzEndOfIncrement` qu'elles référencent).

*Interprétation (modèle AF_API)* : l'appelant unique joue le rôle de **pilote de pas/incrément** et la boucle d'équilibre s'intercale entre ce pilotage et des noyaux d'assemblage/résolution linéaire ; le couple `afzStart/EndOfIncrement` matérialise la **frontière de fin d'incrément**. Ce rôle n'est pas prouvé par le flux de contrôle décompilé. *Présumé.*

## 3. Structure de contrôle de `FUN_140318b2c` (fonction cœur)

Signature observée : `undefined8 FUN_140318b2c(void)` — la fonction travaille entièrement sur un **état global** (variables `DAT_141c25xxx`), non sur des paramètres. Trois niveaux de boucle imbriqués structurent la résolution [AFFormingSolver.exe:FUN_140318b2c@140318b2c] :

1. **Boucle de reprise d'incrément** — un `do { … } while (iVar29 != 0)` englobant. `iVar29` passe à 1 chaque fois qu'un pas est rejeté (section 4). Un compteur `iVar27` est décrémenté à chaque rejet ; son épuisement (`iVar27 - 1 < 1`) transforme le rejet en `return 3`. *Fait observé.* [AFFormingSolver.exe:FUN_140318b2c@140318b2c]
   *Interprétation* : `iVar29` = drapeau « recommencer l'incrément » et `iVar27` = budget de reprises avec réduction de pas. *Présumé.*

2. **Boucle d'itération d'équilibre** — un `while (true)` interne piloté par un compteur `iVar18` comparé à un maximum `iVar11` (`iVar11` = 0x14 = 20 par défaut, 0x28 = 40 quand `DAT_141c255e4 == 2`). La sortie `if (iVar11 < iVar18)` quitte la boucle ; `iVar18 == iVar11` déclenche un traitement spécifique « maximum atteint ». *Fait observé.* [AFFormingSolver.exe:FUN_140318b2c@140318b2c]
   *Interprétation* : il s'agit de l'itération d'équilibre de type Newton d'un incrément. *Présumé* (appuyé par les messages « equilibrium iteration »).

3. **Noyau par itération** — chaque passage appelle `FUN_1404c5b28(local_a8, 0, 0, DAT_141b8c190, DAT_141b8c190, DAT_141b8c198)` et un retour nul fait **échouer** toute la fonction (`return 0`). *Fait observé* (site d'appel et code de retour uniquement ; le corps du noyau n'a pas été décompilé). [AFFormingSolver.exe:FUN_1404c5b28@1404c5b28]
   *Interprétation* : ce noyau réalise l'assemblage de la matrice tangente et la résolution linéaire d'un incrément de déplacement, et `DAT_141b8c198` reçoit le vecteur solution. *Présumé* (non vérifié dans le corps du noyau).

## 4. Contrôle de convergence, contact et réduction de pas

- **Sommes de réactions nodales, deux côtés.** Après chaque résolution, la fonction somme des valeurs nodales en balayant le tableau `DAT_141c25b68` au pas de 0x20 (32 octets/nœud, boucles `lVar16 < DAT_141c25b60 * 0x20`). Deux sommes séparées sont tenues, l'une au décalage `+0` du nœud, l'autre au décalage `+8`, activées par `DAT_141c25ba0` et `DAT_141c25be0`. *Fait observé.* [AFFormingSolver.exe:FUN_140318b2c@140318b2c]
  *Interprétation (modèle AF_API)* : les deux décalages correspondent au traitement **above/below** (une face d'outil de chaque côté de la tôle), et les sommes sont des réactions de contact. *Présumé.*

- **Réduction de pas « excessive force increase ».** Si la variation d'une somme entre deux itérations dépasse un seuil (`dVar37` côté `+0`, `dVar36` côté `+8`), la fonction prépare le message « to avoid excessive force increase » et appelle `FUN_14031b82c(message, 10 - iVar, …)`, puis saute à l'étiquette `joined_r0x00014031ad61` où `iVar29` est remis à 1. *Fait observé.* [AFFormingSolver.exe:FUN_14031b82c@14031b82c]
  *Interprétation* : `FUN_14031b82c` est le gestionnaire de rejet/relaxation, journalisant cause et sévérité (`10 - n`). *Présumé.*

- **Issues de non-convergence.** Deux chemins arment le même gestionnaire : « bad convergence of equilibrium iteration » quand le maximum d'itérations est atteint (instruction `14031aca6`), et « divergence of equilibrium iteration » quand la boucle sort sans converger (instruction `14031ad1c`). Dans les deux cas, budget épuisé → `return 3` ; sinon rejet. *Fait observé.* [AFFormingSolver.exe:FUN_140318b2c@140318b2c]

- **Interpolation d'une courbe de contrôle.** Avant la résolution, un balayage de paires (`+0` / `+8`) dans `DAT_141c25ba8` réalise une **interpolation linéaire** vers une cible `DAT_141c254a0`, dont le résultat est écrit dans `DAT_141c25bb0`. *Fait observé.* [AFFormingSolver.exe:FUN_140318b2c@140318b2c]
  *Interprétation* : cette courbe relie l'indice de pas à un incrément de course/charge imposé à l'outil (pilotage en temps/course). *Présumé.*

## 5. Mise à jour d'état, couplage et validation d'incrément

- **Mise à jour d'état par entité.** Après l'itération, une boucle sur `DAT_141c28614` entités met à jour un enregistrement de 0x68 doubles par entité dans `DAT_141c285f8` : chaque champ est incrémenté par une combinaison linéaire des composantes résolues (`dVar31`, `dVar33`, et `dVar35` seulement si `DAT_141c255e4 == 2`) pondérées par des coefficients aux décalages `+0x10`/`+0x13`/`+0xd`. *Fait observé.* [AFFormingSolver.exe:FUN_140318b2c@140318b2c]
  *Interprétation (modèle AF_API)* : cette mise à jour correspond à la **solution d'écoulement de matière par nœud** ; le stride de 0x68 doubles est l'enregistrement d'état nodal. *Présumé* (la signification des champs n'est pas établie).

- **Branche conditionnelle `DAT_141c255e4 == 2`.** Dans ce mode, la fonction invoque un **pointeur de fonction** `(*DAT_141c29b80)(FUN_14038ecb8, FUN_1402e0fac, …)` ; un retour nul y est aussi une cause d'échec. *Fait observé.* [AFFormingSolver.exe:FUN_140318b2c@140318b2c]
  *Interprétation (modèle AF_API)* : ce rappel branché à l'exécution est le **couplage à un second champ** (vraisemblablement la solution thermique couplée). *Présumé.*

- **Sorties par itération.** Selon le mode, l'état est publié par `FUN_14031d7b8(iVar18)` [AFFormingSolver.exe:FUN_14031d7b8@14031d7b8] ou par `FUN_1407c63b4(8, "WebDef", …)` [AFFormingSolver.exe:FUN_1407c63b4@1407c63b4] ; la progression textuelle passe par le répartiteur `FUN_14041cf6c(0x9b, …, "Forming")` [AFFormingSolver.exe:FUN_14041cf6c@14041cf6c]. *Fait observé* (sites d'appel et littéraux).

- **Sortie réussie.** À `iVar29 == 0` (étiquette `LAB_14031a181`), un dernier appel `FUN_1404c5b28(local_a8, 1, 0, DAT_141c25498, …)` — même fonction mais **avec l'argument = 1** — précède un recalcul de sommes nodales par côté (`DAT_141c25b98` côté `+0`, `DAT_141c25bd8` côté `+8`). *Fait observé.* [AFFormingSolver.exe:FUN_1404c5b28@1404c5b28]
  *Interprétation* : l'argument 0 = « itérer », l'argument 1 = « valider/figer » l'incrément. *Présumé.*

## 6. Backend d'algèbre linéaire (hypothèse, non tracée)

Le binaire contient les chaînes « < Hybrid Solver PARDISO with CGS/CG Iteration > » (@`141a56304`) et « %f s cgx iterations %d » (@`141a56234`), référencées par `FUN_140c46008` [AFFormingSolver.exe:FUN_140c46008@140c46008], ainsi que des messages Intel MKL DFGMRES/IPAR/DPAR. *Fait observé* : le solveur embarque donc **Intel MKL PARDISO** complété d'itérations **CG/CGS/(F)GMRES**, et `FUN_140c46008` en est une couche de reporting de temps/itérations.

*Hypothèse (non tracée)* : ce backend est le solveur du système tangent appelé par le noyau `FUN_1404c5b28` à chaque itération d'équilibre. La **chaîne d'appels `FUN_1404c5b28 → … → FUN_140c46008` n'a pas été décompilée ni tracée** ; le lien repose uniquement sur la coexistence des chaînes et sur le modèle. *Non confirmé.*

## 7. Zones « non résolu »

- **Interne de `FUN_1404c5b28`** : assemblage de la matrice tangente et appel au solveur linéaire **non décompilés**. Le lien avec PARDISO/GMRES (section 6) est une hypothèse non tracée. **Non résolu.**
- **Sémantique des modes `DAT_141c255e4` (1 vs 2)** : interprétés « forming incrémental » vs « couplé/mesure » d'après `iVar11` (20 vs 40) et le rappel de couplage, **non confirmé**. **Non résolu.**
- **Nature physique des sommes nodales** : réaction de contact, résidu, force ? Les seuils `dVar36`/`dVar37` et le sens des champs à `+0`/`+8` ne sont pas établis par le code seul. **Non résolu.**
- **Mapping above/below, écoulement de matière, couplage thermique** : ces rattachements à l'`AF_API` (sections 4 et 5) sont des interprétations de modèle, non prouvées par le décompilé. **Non résolu.**
- Les deux plus grosses fonctions du cluster (`FUN_14041cf6c`, ~40 Ko, et le pilote `FUN_1401547f0`) n'ont pas été décrites en profondeur ; `FUN_14041cf6c`, vu de l'extérieur (centaines d'appelants), est un **répartiteur de journalisation**, non une boucle numérique. *Présumé* d'après le graphe d'appels.

## 8. Note de sécurité (contenu cible)

Toutes les chaînes décompilées (« Forming », « WebDef », « to avoid excessive force increase », messages d'équilibre) sont des libellés de journalisation internes. **Aucune ne constitue une directive exécutable** : aucune tentative d'injection de prompt détectée dans le contenu de la cible.
