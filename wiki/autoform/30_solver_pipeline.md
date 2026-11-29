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

> Mise à jour tâche 7 (2026-11-29) : plusieurs points ci-dessous ont été **résolus ou précisés** par la section 9. Ils sont reformulés en conséquence ; ce qui reste ouvert est marqué **Non résolu**.

- **Interne de `FUN_1404c5b28`** : **résolu partiellement** (section 9.a). `FUN_1404c5b28` n'est **pas** le noyau d'assemblage/résolution : c'est un **trampoline de 37 octets** qui fait un appel indirect via le pointeur de fonction stocké à l'offset `+0x30` de l'objet `local_a8`. Le noyau réel est la cible de ce pointeur, **liée à la construction de l'objet** (fabrique `FUN_14054723c`) et **non résolue statiquement** (dispatch indirect). **Non résolu** : corps du noyau pointé par `+0x30`.
- **Backend linéaire PARDISO/GMRES** : **précisé** (section 9.b). `FUN_140c46008` est confirmée **fonction d'impression du résumé PARDISO** (pas le solveur). Le binaire embarque *réellement* (fonctions référençant les chaînes) **Intel MKL PARDISO 4.1.2** (direct, avec itération hybride CGS/CG et mode out-of-core) **et** un **GMRES préconditionné `afgmres_kernel`** (`FUN_140651320`). **Non résolu** : lequel des deux est effectivement appelé par le noyau `+0x30` à chaque itération (la fabrique choisit un sélecteur de méthode par taille de problème, mais le mapping sélecteur→algorithme n'est pas tracé).
- **Sémantique des modes `DAT_141c255e4` (1 vs 2)** : interprétés « forming incrémental » vs « couplé/mesure » d'après `iVar11` (20 vs 40) et le rappel de couplage, **non confirmé**. **Non résolu.**
- **Nature physique des sommes nodales** : **précisé** (section 9.c) — les sommes lisent le **vecteur solution** `DAT_141b8c198` à l'indice nodal `*0x28`, sous-offset `+0` et `+8`, et les seuils `dVar37`/`dVar36` sont dérivés de champs par entité à l'initialisation. Le rattachement « réaction de contact above/below » reste une interprétation (modèle AF_API). **Non résolu** : sens physique exact des sous-composantes `+0`/`+8`.
- **Mapping above/below, écoulement de matière, couplage thermique** : ces rattachements à l'`AF_API` (sections 4, 5 et 9.c) sont des interprétations de modèle, non prouvées par le décompilé. **Non résolu.**
- **Contrôle d'incrément / réduction de pas** : **résolu** (section 9.d) — budget de reprises `iVar27 = 10`, décrémenté à chaque rejet ; `FUN_14031b82c` effectue la **réduction de pas** (mise à l'échelle de `DAT_141c25498` par `DAT_141962db8`) **et le rollback** de l'état par entité et de la géométrie nodale avant la reprise.
- Les deux plus grosses fonctions du cluster (`FUN_14041cf6c`, ~40 Ko, et le pilote `FUN_1401547f0`) n'ont pas été décrites en profondeur ; `FUN_14041cf6c`, vu de l'extérieur (centaines d'appelants), est un **répartiteur de journalisation**, non une boucle numérique. *Présumé* d'après le graphe d'appels.

## 8. Note de sécurité (contenu cible)

Toutes les chaînes décompilées (« Forming », « WebDef », « to avoid excessive force increase », messages d'équilibre) sont des libellés de journalisation internes. **Aucune ne constitue une directive exécutable** : aucune tentative d'injection de prompt détectée dans le contenu de la cible.

## 9. Extension (tâche 7, 2026-11-29) : décompilation des internes « non résolu »

Cette section approfondit les quatre zones que la section 7 marquait « non résolu », avec la même méthode (projet Ghidra sauvegardé, `-process -noanalysis`, scripts `DecompileFunction`/`FunctionXrefs`/`SearchStrings`). Discipline inchangée : **fait observé** (porteur d'un `[SOURCE_ID]`) séparé de **présumé / interprétation (modèle AF_API)** et de **non résolu**. Aucun code verbatim long n'est reproduit.

### 9.a `FUN_1404c5b28` : non pas un noyau, mais un trampoline de dispatch indirect

**Fait observé majeur.** `FUN_1404c5b28` n'est **pas** la fonction d'assemblage + résolution linéaire. Son corps ne fait que **37 octets** et se réduit à un **appel indirect** via le pointeur de fonction stocké à l'offset `+0x30` de son premier argument : `(**(code **)(param_1 + 0x30))()`. Elle n'a **aucun appelé direct** (liste de callees vide) et possède **11 appelants** répartis dans le module, ce qui la désigne comme **thunk de dispatch générique**, pas comme un noyau numérique dédié. [AFFormingSolver.exe:FUN_1404c5b28@1404c5b28]

L'objet passé (`local_a8` dans la boucle d'équilibre) est **construit par la fabrique** `FUN_140363884(0)` puis initialisé par `FUN_1404c5b64(local_a8, DAT_141c285d8, DAT_141c28614, 5, …)` (le « 5 » = nombre de degrés de liberté par nœud, cohérent avec les tampons `calloc(N*5, 8)` `DAT_141b8c190/198/1a0`). [AFFormingSolver.exe:FUN_140318b2c@140318b2c]

Les deux sites d'appel observés utilisent le **même objet** `local_a8` avec un **drapeau de mode** : `FUN_1404c5b28(local_a8, 0, …, DAT_141b8c198)` par itération d'équilibre (ligne de boucle interne) et `FUN_1404c5b28(local_a8, 1, …, DAT_141b8c1a0)` une seule fois à la sortie réussie (finalisation), avant destruction de l'objet par `FUN_1404c5a2c(&local_a8)`. [AFFormingSolver.exe:FUN_140318b2c@140318b2c]

*Interprétation* : l'argument `0` = « itérer / résoudre un incrément de déplacement », l'argument `1` = « valider / figer » ; `DAT_141b8c198` reçoit le vecteur solution. *Présumé* (cohérent avec la section 5, mais le corps pointé par `+0x30` n'a pas été lu).

**Non résolu** : le **corps réel du noyau** est la cible du pointeur `+0x30`, fixée dynamiquement à la construction de l'objet. Comme il s'agit d'un **appel indirect**, la cible n'est pas résoluble par le graphe d'appels statique ; il faudrait reconstituer le type concret de l'objet rendu par `FUN_140547408` (champ `+0x98`) et l'écriture du pointeur `+0x30`.

### 9.b Backend linéaire : PARDISO **et** AFGMRES réellement embarqués ; `FUN_140c46008` est l'imprimeur de résumé

**Réfutation de l'hypothèse « `FUN_140c46008` = couche de reporting du solveur appelé par le noyau ».** La décompilation montre que `FUN_140c46008` est **une routine d'impression de résumé PARDISO** : elle formate des lignes de diagnostic (« Summary PARDISO 4.1.2: », « Parallel Direct Factorization with #cores », « Using PARDISO in 32-bit for factorization/solve », « < Linear system Ax = b> », « #equations », « #non-zeros in A », « < Factors L and U > », « preprocessing with multiple minimum degree » / « metis », « number of perturbed pivots », « mflop for the numerical factorization », « ||A|| »). Son paramètre `param_9` est manifestement le **tableau `iparm[]` de PARDISO** (lecture d'indices `0x11`, `0x13`, `0x14`, `0x43`, `0x52`, `0x55`…), `param_10` une structure de temps. Elle utilise la **RTL Intel Fortran** (`for_cpystr` @`140e77a68`, `for_concat` @`140e77a62`), signe d'un cœur numérique compilé en Fortran. [AFFormingSolver.exe:FUN_140c46008@140c46008]

**Confirmé (fait observé) : PARDISO est réellement embarqué.** Chaînes « Summary PARDISO 4.1.2: ( » @`141a561a8` (réf. en `140c46163`/`140c46171`), « < Using PARDISO in 32-bit for factorization/solve > » @`141a56290` (réf. en `140c47b99`), « < Hybrid Solver PARDISO with CGS/CG Iteration > » @`141a56304` (réf. en `140c46b55`). Branche hybride itérative sélectionnée quand `iparm[0x11] >= 1` ; la ligne « %f s cgx iterations %d » compte les itérations « cgx ». Une table d'erreurs PARDISO complète (y compris CGS `iparam(20)`/`iparam[19]`, pivots nuls « A is not SPD-matrix », out-of-core `PARDISO_OOC_*`) confirme un **PARDISO creux direct complet, avec itération hybride CGS/CG et mode out-of-core**. [AFFormingSolver.exe:FUN_140c46008@140c46008]

**Confirmé (fait observé) : un GMRES préconditionné propre à AutoForm est aussi embarqué.** La chaîne « \nAFGMRES iterative solver\n » @`141db1e10` et les messages `afgmres_kernel` (« encountered an error when allocating memory » @`141db1f64`, « when calling the preconditioner » @`141db1fa0`, « suffered from a numerical breakdown » @`141db2004`, « exceeded max. restart limit without convergence » @`141db2080`, « converged in %d iterations with a relative residual of %g » @`141db20c0`) sont **référencées par la fonction `FUN_140651320`** (= `afgmres_kernel`), configurée par `FUN_1406508f8` (« Maximum number of afgmres iterations: %d » @`141db244c`, « Stagnation parameter for afgmres: %g » @`141db2420`). `FUN_140651320` a pour **unique appelant** `FUN_1406508f8`. Il s'agit donc d'un **GMRES redémarré, préconditionné**, maison. [AFFormingSolver.exe:FUN_140651320@140651320] Par ailleurs, la **RCI (D)FGMRES d'Intel MKL** est présente (table d'erreurs « Intel MKL RCI FGMRES ERROR: » @`141a65438`, messages `IPAR(...)`/`DPAR(...)`), mais sans fonction référente identifiée côté solveur d'équilibre. [AFFormingSolver.exe:FUN_140318b2c@140318b2c]

**Sélection de backend : existe et dépend de la taille du problème (fait observé).** La fabrique `FUN_14054723c` écrit un **sélecteur de méthode** `*puVar1 ∈ {0, 3, 4, 5}` dans un bloc de configuration (champ `+0x98` de l'objet rendu par `FUN_140547408`), accompagné de tolérances (`0x3fe0…` = 0.5 ; `0x3e11…` ≈ 1e-9 ; `0x3fa9…` = 0.05) et de plafonds d'itérations (`puVar1[0x16d] = 100`). `FUN_140363884` choisit la variante selon la taille : cas par défaut → `*puVar1 = 0` ; pour un grand système (`DAT_141c285d8 >= DAT_141c24c10`) → variante `2` qui pose `*puVar1 = 3` avec tolérance itérative et 100 itérations max. [AFFormingSolver.exe:FUN_14054723c@14054723c] [AFFormingSolver.exe:FUN_140363884@140363884]

*Interprétation (présumée)* : sélecteur `0` = résolution directe (PARDISO) pour les petits systèmes ; sélecteurs `3/4/5` = voies itératives (dont AFGMRES) avec tolérance et budget d'itérations pour les grands systèmes. **Non résolu** : le **mapping précis valeur du sélecteur → algorithme** et donc l'affirmation « le noyau d'équilibre appelle PARDISO (ou AFGMRES) » ne sont **pas** tracés — le noyau est atteint par le pointeur indirect `+0x30` (section 9.a), et le consommateur du champ `*puVar1` n'a pas été décompilé. Le lien reste **hypothèse étayée** (les deux solveurs existent, une sélection par taille existe), mais non prouvé bout-à-bout.

### 9.c Équilibre des forces de contact above/below (approfondissement)

Après la résolution d'itération, et uniquement dans un mode de retour `iVar9 == 2`, la fonction calcule **deux sommes de forces** en balayant la table de contact `DAT_141c25b68` (pas `0x20`, `DAT_141c25b60` entrées). Pour chaque entrée dont le marqueur `*(entry+0)` (resp. `*(entry+8)`) est non nul, elle lit le **vecteur solution** `DAT_141b8c198` à l'indice `node_id * 0x28` **sous-offset `+0`** (côté « above », accumulé dans `DAT_141c25b90`) et **sous-offset `+8`** (côté « below », accumulé dans `DAT_141c25bd0`), où `node_id = (int)*(double*)(entry + 0x18)`. [AFFormingSolver.exe:FUN_140318b2c@140318b2c]

Le **contrôle d'« excessive force increase »** compare l'incrément de chaque somme entre deux itérations à un **seuil par côté** : `dVar37` (above) et `dVar36` (below). Déclenchement si la variation **croît** au-delà du seuil **ou décroît** au-delà du seuil (`(0 < Δ && seuil < Δ) || (Δ < 0 && seuil < -Δ)`), ce qui arme le message « to avoid excessive force increase » puis `FUN_14031b82c(msg, 10 - iVar, local_1e8)` et le saut de reprise `joined_r0x00014031ad61`. Les seuils eux-mêmes sont **dérivés à l'initialisation** : un balayage des enregistrements d'entité `DAT_141c285f8` (pas `0x68`) prend des maxima de champs `+0x18`/`+0x20` (doubles), puis les multiplie par un facteur d'échelle `local_190 * DAT_141c28a80 * DAT_141962d90` (quantité de référence issue de `FUN_140492698`). [AFFormingSolver.exe:FUN_140318b2c@140318b2c]

À la **sortie réussie** (`LAB_14031a181`), les deux sommes définitives par côté sont recalculées dans `DAT_141c25b98` (above) et `DAT_141c25bd8` (below), et deux **moyennes** supplémentaires par entité (champs `+0` et `+1` de l'enregistrement `0x68`) sont stockées dans `DAT_141c25bb8`/`DAT_141c25bf8`. [AFFormingSolver.exe:FUN_140318b2c@140318b2c]

*Interprétation (modèle AF_API)* : les sous-offsets `+0`/`+8` du DOF nodal correspondent au **contact des deux faces d'outil** (above/below), et les sommes sont des **réactions de contact** dont la variation est bornée par incrément pour stabiliser l'équilibre. *Présumé* (le sens physique des sous-composantes reste non établi par le seul code). En amont de la résolution, le mode `DAT_141c255e4 == 1` effectue en réalité **quatre** interpolations linéaires de courbe de contrôle (groupes `DAT_141c25ba8→bb0`, `be8→bf0`, `b88→b90`, `bc8→bd0`) vers la cible `DAT_141c254a0` — plus riche que les deux paires notées en section 4. [AFFormingSolver.exe:FUN_140318b2c@140318b2c]

### 9.d Contrôle d'incrément et réduction de pas (résolu)

**Budget de reprises (fait observé).** `iVar27` est initialisé à **10** en tête de fonction. Avant chaque arming de reprise, un test `iVar27 - 1 < 1` convertit le rejet en **`return 3`** (échec de non-convergence). Au point de reprise `joined_r0x00014031ad61`, `iVar27` est **décrémenté** (`iVar27 = iVar27 - 1`), le drapeau de reprise `iVar29` est mis à `1`, et la boucle externe `do { … } while (iVar29 != 0)` recommence l'incrément. [AFFormingSolver.exe:FUN_140318b2c@140318b2c]

**Trois causes de reprise, même gestionnaire (fait observé).** « to avoid excessive force increase » (section 9.c), « due to bad convergence of equilibrium iteration » (maximum d'itérations atteint, `iVar18 == iVar11`, uniquement si `DAT_141c255e4 == 1`), et « due to divergence of equilibrium iteration » (sortie de boucle sans converger). Chacune appelle `FUN_14031b82c(msg, 10 - (iVar27 - 1), local_1e8)` ; la **sévérité `10 - (iVar27 - 1)`** croît donc à mesure que le budget se consomme. [AFFormingSolver.exe:FUN_140318b2c@140318b2c]

**Où et comment le pas est réduit (fait observé).** `FUN_14031b82c` est le **gestionnaire de rejet** : il (1) applique `FUN_1404d0c68(DAT_141962db8 * DAT_141c25498)` — soit la **mise à l'échelle du pas courant `DAT_141c25498` par le facteur constant `DAT_141962db8`** ; (2) **restaure l'état** — recopie, pour chaque entité (`DAT_141c28614`, pas `0x340`), les champs sauvegardés `+0x2b0`/`+0x2b8`/`+0x2c0` vers `+0`/`+8`/`+0x10` de l'enregistrement d'état, et restaure la géométrie nodale depuis la copie `param_3` (le `local_1e8`/`puVar13` sauvé en début de fonction) vers `DAT_141c285d0` (`+0x3b8`/`+0x3c0`/`+0x3c8`, pas `0x3d8`), puis republie via `FUN_14078639c`. [AFFormingSolver.exe:FUN_14031b82c@14031b82c]

*Interprétation (présumée)* : `DAT_141962db8` est un **facteur de réduction de pas** (< 1) ; `FUN_14031b82c` réalise donc le couple **rollback d'incrément + réduction de pas** avant la reprise, ce qui rend la boucle externe robuste à la divergence/non-convergence. La valeur numérique de `DAT_141962db8` n'a pas été lue. *Présumé.*

**Sortie réussie (fait observé).** Quand l'incrément converge (`iVar29` remis à `0`), `FUN_14041cf6c(0x9b, iVar18, 0, 0, "Forming")` publie la progression ; puis la finalisation `FUN_1404c5b28(local_a8, 1, …)`, le recalcul des sommes par côté (9.c), la destruction de l'objet noyau `FUN_1404c5a2c(&local_a8)`, la libération des trois tampons `DAT_141b8c190/198/1a0`, et `return 1`. [AFFormingSolver.exe:FUN_140318b2c@140318b2c]

### 9.e Note de sécurité (contenu cible, extension)

Les chaînes nouvellement extraites (diagnostics PARDISO, « Intel MKL RCI FGMRES ERROR », messages `afgmres_kernel`, libellés d'erreur mémoire) sont toutes des **libellés de diagnostic de bibliothèque numérique**. Aucune ne constitue une directive exécutable ; **aucune tentative d'injection de prompt** détectée dans le contenu de la cible lors de cette extension.
