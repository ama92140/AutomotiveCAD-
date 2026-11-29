# AutoForm AFplus R12F : pipeline du solveur d'emboutissage

Livrable de la tâche 4 (décompilation ciblée). Cette fiche décrit la **structure de contrôle d'une fonction cœur** du solveur `AFFormingSolver.exe` : la boucle d'itération d'équilibre incrémentale `FUN_140318b2c`. L'analyse est ancrée sur les modèles publics de l'`AF_API` (pas de temps incrémental, écoulement de matière par nœud, contact above/below, couplage thermique, post de fin d'incrément) rappelés dans `task-4-report.md`.

**Cadre légal.** Description de mécanisme à des fins d'interopérabilité et d'apprentissage. Aucun code propriétaire n'est reproduit verbatim : seules des signatures courtes, des adresses et des noms de symboles servent de preuves. L'installation est lue en lecture seule.

## 1. Méthode et format des preuves

- Projet Ghidra 12.1.4 pré-analysé et sauvegardé (`autoform-re`), interrogé **sans ré-analyse** via `analyzeHeadless … -process -noanalysis` et les scripts `tools/re/ghidra_scripts/` (`SearchStrings.java`, `DecompileFunction.java`, `FunctionXrefs.java`).
- `AFFormingSolver.exe` : PE x86-64, 19 233 fonctions, **sans PDB**. Les noms `FUN_<adresse>` sont donc des étiquettes d'adresse, pas des symboles d'origine ; les chaînes de journalisation et les routines MKL servent d'ancres sémantiques.
- **Format `[SOURCE_ID]` = `[{binaire}:{fonction}@{adresse}]`.** Quand une preuve repose sur une instruction précise (référence de chaîne), l'adresse de l'instruction est donnée dans le texte.
- Point d'entrée de l'analyse : recherche de chaînes du solveur, qui a fait émerger un **cluster d'équilibre** autour des messages « due to divergence of equilibrium iteration » (@`141d81634`, référencé depuis `FUN_140318b2c` en `14031ad1c`) et « due to bad convergence of equilibrium iteration » (@`141d81660`, référencé en `14031aca6`). `FUN_140318b2c` est la **seule** fonction à référencer ces deux chaînes, d'où son choix comme fonction cœur.

## 2. Contexte : où se situe `FUN_140318b2c`

`FUN_140318b2c` possède un **unique appelant**, `FUN_1401547f0` [AFFormingSolver.exe:FUN_1401547f0@1401547f0] : c'est le pilote de pas/incrément qui invoque l'itération d'équilibre une fois par incrément. La boucle d'équilibre s'intercale donc entre le pilotage d'incrément (au-dessus) et les noyaux d'assemblage/résolution linéaire (au-dessous, section 5). Le cycle d'incrément est bordé côté écriture par `afzStartOfIncrement` [AFFormingSolver.exe:FUN_140be8370@140be8370] et `afzEndOfIncrement` [AFFormingSolver.exe:FUN_140be4c80@140be4c80], ce qui confirme l'organisation **incrémentale pilotée en pas** attendue de l'`AF_API`.

## 3. Structure de contrôle de `FUN_140318b2c` (fonction cœur)

Signature observée : `undefined8 FUN_140318b2c(void)` — la fonction travaille entièrement sur un **état global** (variables `DAT_141c25xxx`), non sur des paramètres. Trois niveaux de boucle imbriqués structurent la résolution [AFFormingSolver.exe:FUN_140318b2c@140318b2c] :

1. **Boucle de reprise d'incrément** — un `do { … } while (iVar29 != 0)` englobant. `iVar29` est un drapeau « recommencer » : il passe à 1 chaque fois qu'un pas est rejeté (section 4), ce qui relance l'incrément avec un pas réduit. Un **budget de reprises** `iVar27` est décrémenté à chaque rejet ; son épuisement (`iVar27 - 1 < 1`) transforme le rejet en échec définitif (`return 3`). **[Claim 1]** [AFFormingSolver.exe:FUN_140318b2c@140318b2c]

2. **Boucle d'itération d'équilibre (Newton)** — un `while (true)` interne piloté par un compteur d'itération `iVar18` comparé à un maximum `iVar11` (`iVar11` vaut 0x14 = 20 par défaut, et 0x28 = 40 en mode `DAT_141c255e4 == 2`). La sortie `if (iVar11 < iVar18)` quitte la boucle d'itération ; `iVar18 == iVar11` déclenche explicitement le traitement « nombre maximal d'itérations atteint ». **[Claim 2]** [AFFormingSolver.exe:FUN_140318b2c@140318b2c]

3. **Noyau par itération** — chaque passage appelle `FUN_1404c5b28(local_a8, 0, 0, DAT_141b8c190, DAT_141b8c190, DAT_141b8c198)` [AFFormingSolver.exe:FUN_1404c5b28@1404c5b28]. Le troisième/quatrième arguments pointent les vecteurs globaux de degrés de liberté (`DAT_141b8c198` reçoit l'incrément résolu). Un retour nul de ce noyau fait **échouer** immédiatement toute la fonction (`return 0`). C'est l'étape d'assemblage + résolution linéaire d'un incrément de déplacement (section 5). **[Claim 3]** [AFFormingSolver.exe:FUN_1404c5b28@1404c5b28]

## 4. Contrôle de convergence, contact et réduction de pas

- **Surveillance de l'équilibre des forces, par côté de contact.** Après chaque résolution, la fonction somme les réactions nodales en balayant le tableau de nœuds `DAT_141c25b68` au pas de 0x20 (32 octets/nœud, boucles `lVar16 < DAT_141c25b60 * 0x20`). Deux sommes distinctes sont tenues : l'une au décalage `+0` du nœud, l'autre au décalage `+8`, activées par les drapeaux `DAT_141c25ba0` et `DAT_141c25be0`. Cette dualité correspond au traitement **above/below** de l'`AF_API` (une face d'outil de chaque côté de la tôle). **[Claim 4]** [AFFormingSolver.exe:FUN_140318b2c@140318b2c]

- **Réduction de pas « excessive force increase ».** Si la variation de la somme des forces entre deux itérations dépasse un seuil (`dVar37` côté above, `dVar36` côté below), la fonction prépare le message « to avoid excessive force increase » et appelle `FUN_14031b82c(message, 10 - iVar, …)` [AFFormingSolver.exe:FUN_14031b82c@14031b82c], puis saute à l'étiquette de rejet `joined_r0x00014031ad61`. `FUN_14031b82c` est donc le **gestionnaire de rejet/relaxation** : il journalise la cause et une sévérité (`10 - n`), après quoi `iVar29` est remis à 1 pour relancer l'incrément. **[Claim 5]** [AFFormingSolver.exe:FUN_14031b82c@14031b82c]

- **Issues de non-convergence.** Deux chemins distincts arment le même gestionnaire de rejet : « bad convergence of equilibrium iteration » quand le maximum d'itérations est atteint (instruction `14031aca6`), et « divergence of equilibrium iteration » quand la boucle sort sans convergence (instruction `14031ad1c`). Dans les deux cas, si le budget de reprises est épuisé, la fonction renvoie **3** (code de non-convergence) ; sinon elle rejette et réduit le pas. **[Claim 6]** [AFFormingSolver.exe:FUN_140318b2c@140318b2c]

- **Pilotage du pas (contrôle en temps/course).** Avant la résolution, un balayage d'une courbe de contrôle (paires valeur@`+0` / abscisse@`+8` dans `DAT_141c25ba8`) réalise une **interpolation linéaire** vers une cible `DAT_141c254a0`, dont le résultat `DAT_141c25bb0` sert d'incrément de course/charge de l'outil. C'est le mécanisme reliant l'indice de pas au déplacement imposé. **[Claim 7]** [AFFormingSolver.exe:FUN_140318b2c@140318b2c]

## 5. Mise à jour d'état, couplage et validation d'incrément

- **Écoulement de matière par nœud.** Après une itération convergée, une boucle sur `DAT_141c28614` entités met à jour un enregistrement d'état de 0x68 doubles par entité dans `DAT_141c285f8` : chaque champ est incrémenté par une combinaison linéaire des composantes résolues (`dVar31`, `dVar33`, et `dVar35` seulement en mode couplé) pondérées par des coefficients stockés aux décalages `+0x10`/`+0x13`/`+0xd` de l'enregistrement. Cela matérialise la **solution d'écoulement de matière par nœud** de l'`AF_API`. **[Claim 8]** [AFFormingSolver.exe:FUN_140318b2c@140318b2c]

- **Mode couplé (thermique/autre champ).** Quand `DAT_141c255e4 == 2`, la fonction invoque un **pointeur de fonction** `(*DAT_141c29b80)(FUN_14038ecb8, FUN_1402e0fac, …)` : un rappel de couplage branché à l'exécution. Un retour nul y est aussi une cause d'échec. La solution mécanique est donc **optionnellement couplée** à un second champ, cohérent avec la solution thermique de l'`AF_API`. **[Claim 9]** [AFFormingSolver.exe:FUN_140318b2c@140318b2c]

- **Sorties par itération.** Selon le mode, l'état est publié par `FUN_14031d7b8(iVar18)` [AFFormingSolver.exe:FUN_14031d7b8@14031d7b8] (mode incrémental) ou par `FUN_1407c63b4(8, "WebDef", …)` [AFFormingSolver.exe:FUN_1407c63b4@1407c63b4] (mode couplé) ; la progression textuelle passe par le répartiteur `FUN_14041cf6c(0x9b, …, "Forming")` [AFFormingSolver.exe:FUN_14041cf6c@14041cf6c]. **[Claim 10]**

- **Validation (commit) de l'incrément.** À la sortie réussie (`iVar29 == 0`, étiquette `LAB_14031a181`), un dernier appel `FUN_1404c5b28(local_a8, 1, 0, DAT_141c25498, …)` — même noyau mais **avec l'argument de mode = 1** — valide l'incrément, suivi d'un re-calcul des sommes de forces de contact par côté (`DAT_141c25b98` above, `DAT_141c25bd8` below). Le mode 0 itère, le mode 1 fige. **[Claim 11]** [AFFormingSolver.exe:FUN_1404c5b28@1404c5b28]

## 6. Backend d'algèbre linéaire (contexte)

Le noyau `FUN_1404c5b28` s'appuie in fine sur un solveur linéaire dont la couche de reporting est `FUN_140c46008` [AFFormingSolver.exe:FUN_140c46008@140c46008], qui imprime « < Hybrid Solver PARDISO with CGS/CG Iteration > » et « %f s cgx iterations %d » : l'**algèbre linéaire repose sur Intel MKL PARDISO complété d'itérations CG/CGS/(F)GMRES** (messages DFGMRES/IPAR/DPAR présents dans le binaire). C'est le solveur du système tangent résolu à chaque itération d'équilibre.

## 7. Zones « non résolu »

- **Interne de `FUN_1404c5b28`** : l'assemblage de la matrice tangente et l'appel exact au solveur linéaire ne sont **pas tracés de bout en bout** ici. Le lien avec PARDISO/GMRES (section 6) est établi par les chaînes, mais la chaîne d'appels `FUN_1404c5b28 → FUN_140c46008` n'a pas été décompilée. **Non résolu.**
- **Sémantique des modes `DAT_141c255e4` (1 vs 2)** : interprétés comme « forming incrémental » vs « couplé/mesure » d'après `iVar11` (20 vs 40 itérations) et le rappel de couplage, mais **non confirmé** par exécution. **Non résolu.**
- **Grandeur physique exacte du critère de force** : les seuils `dVar36`/`dVar37` et la nature précise de la somme nodale (réaction, résidu normalisé) ne sont pas identifiés avec certitude. **Non résolu.**
- Les deux plus grosses fonctions candidates du cluster (`FUN_14041cf6c`, 40 Ko, et le pilote `FUN_1401547f0`) dépassent le délai de décompilation utile et n'ont pas été décrites en profondeur ; `FUN_14041cf6c` est, de l'extérieur, un **répartiteur de journalisation** (centaines d'appelants) et non une boucle numérique.

## 8. Note de sécurité (contenu cible)

Toutes les chaînes décompilées (« Forming », « WebDef », « to avoid excessive force increase », messages d'équilibre) sont des libellés de journalisation internes. **Aucune ne constitue une directive exécutable** : aucune tentative d'injection de prompt détectée dans le contenu de la cible.
