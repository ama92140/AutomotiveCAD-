# PAM-STAMP 2022.0 — Format d'entrée `.pc` (deck ASCII)

> **Note au lecteur** : la vérification côté analyseur (décompilation du lecteur `.pc` dans les binaires du solveur) est différée à une tâche ultérieure ; le format des résultats (ERF) est traité séparément.

Statut des affirmations : **établi** = observé dans les lignes des exemples (avec SOURCE_ID) ; **présumé** = interprétation du sens d'un champ ; **non résolu** = carte non décodée.

Corpus : 23 fichiers `*.pc` livrés dans `...\PAM-STAMP\2022.0\Binary-64Bit\Solver\users\examples\` (lecture seule, entrées d'exemple ESI, non sensibles). Format de SOURCE_ID : `[fichier.pc@L<ligne>]`. Fichiers : EXP_mat185_0, EXP_mat380_cos3d, EXP_mat85_all (≈ 1,2 Mo), EXP_Rupmo15_{MPCPlink,Plink,SPBeam}, failtyp12 (≈ 0,7 Mo), genpro_linear_spring, mm2d_user_* (8), mm3d_user_* (6), STAMP_EXP_fricmo15_cnt_nts.

## 1. Structure générale

**Établi**
- Texte ASCII, orienté lignes, mots-clés en majuscules en colonne 1. Pas de binaire.
- Commentaires : toute ligne commençant par `$` (≈ 3 400 lignes sur le corpus). Les `$---5---10----5---20...` sont des règles de colonnes de 80 caractères, et les `$#  IDMAT  MATYP ...` des en-têtes de champs aux colonnes fixes [EXP_mat185_0.pc@L66 et L73 pour les en-têtes ; règle de colonnes : EXP_mat185_0.pc@L108]. L'en-tête de fichier est un bloc de commentaires (« VPS 2011.0 », description du cas) [EXP_mat185_0.pc@L1-L3 ; STAMP_EXP_fricmo15_cnt_nts.pc@L1-L30].
- Trois familles de cartes :
  1. **Directives simples** `MOT valeur...` sur une ligne (`INPUTVERSION`, `SOLVER`, `ANALYSIS`, `UNIT`, `RESTARTFILES`, `DATACHECK`, `SIGNAL`) [EXP_mat185_0.pc@L8-L13].
  2. **Blocs à mots-clés** `NOM / ... END_NOM`, dont le corps est une liste `MOT valeur` en format libre (`RUNEND/`, `OCTRL /`, `TCTRL /`, `ECTRL /`, `CATEXP/`, `PRCTRL/`, `NUMPAR/`) [EXP_mat185_0.pc@L16-L51].
  3. **Cartes à champs fixes** `NOM /` suivies de valeurs en colonnes (largeur 8 ou 16 selon la carte, *présumé* — voir plus bas) : `NODE`, `SHELL`, `SOLID`, `MATER`, `PART`, `FUNCT`, `BOUNC`, `RBODY`, `DIS3D`, `SECFO`, `CNTAC`, etc.
- Le nom de carte est suivi d'un séparateur `/` (avec ou sans espace : `NODE  /`, `RUNEND/`, `PRCTRL/`) ; une quarantaine de types de cartes distincts recensés (voir §4).
- Cartes à sous-lignes : une ligne `NAME <texte>` donne le titre de l'entité (382 occurrences) ; les listes d'entités se font par `NOD`/`ELE`/`PART` + identifiants, terminées par `END` [EXP_mat185_0.pc@L261-L264 pour BOUNC ; EXP_mat185_0.pc@L270-L273 pour THELE].
- Marqueur de fin `ENDDATA` : présent dans un seul fichier [EXP_mat185_0.pc@L278] ; donc optionnel.
- Un en-tête `INPUTVERSION` (2004, 2006, 2008, 2010, 2011, 2022 selon les fichiers) identifie la version du format ; 15 fichiers sur 23 sont en 2022. Base : `grep -n "^INPUTVERSION"` sur chacun des 23 fichiers (2004 : 1 ; 2006 : 4 ; 2008 : 1 ; 2010 : 1 ; 2011 : 1 ; 2022 : 15), p. ex. [EXP_mat185_0.pc@L8] pour 2004 et [failtyp12.pc@L1] pour 2022.

**Présumé** : les largeurs de champs sont 8 caractères pour les entiers/réels des cartes d'éléments et matériaux, 16 pour les coordonnées de `NODE` (tout le corpus est aligné de cette manière, mais la règle exacte du lecteur n'est pas vérifiée). Certains champs sont fusionnés sans espace (ex. `PART  /        5SHELL          3` : identifiant puis type `SHELL` collés) [EXP_mat185_0.pc@L98], ce qui confirme un découpage par colonnes et non par séparateurs.

## 2. Cartes de contrôle

Cartes universelles (présentes dans les 23 decks) : `INPUTVERSION`, `ANALYSIS`, `SOLVER`, `UNIT`, `TITLE /`, `RUNEND/`, `OCTRL /`, `TCTRL /`. Les autres cartes de ce tableau sont partielles : `RESTARTFILES` 22/23, `DATACHECK` 19/23, `ECTRL` 18/23, `PRCTRL` 14/23 (decks `mm2d`/`mm3d`), `CATEXP` 5 occurrences, `SIGNAL` 17 occurrences (comptes : `grep -c` des lignes débutant par le mot-clé).


| Carte | Contenu | SOURCE_ID |
|---|---|---|
| `INPUTVERSION`, `ANALYSIS EXPLICIT`, `SOLVER CRASH` ou `STAMP`, `UNIT MM KG MS KELVIN` ou `MM TON S KELVIN`, `RESTARTFILES -1`, `DATACHECK NO` | Préambule : version du format, type d'analyse, solveur, système d'unités | [EXP_mat185_0.pc@L8-L13] ; solveur `STAMP` : [STAMP_EXP_fricmo15_cnt_nts.pc@L32-L37] |
| `SIGNAL YES` | Gestion des signaux (présumé) ; absent de certains decks (17 occurrences) | [failtyp12.pc@L5] |
| `RUNEND/` ... `END_RUNEND` | Critère de fin de calcul : `TIME 1.0` ; en mode STAMP : `PINCH_TEST`, `DISTANCE_NODE_OBJECT`, `STROKE` (course d'outil) | [EXP_mat185_0.pc@L16-L18] ; [STAMP_EXP_fricmo15_cnt_nts.pc@L44-L48] |
| `OCTRL /` ... `END_OCTRL` | Contrôle des sorties : `TIME_HISTORY POINT 100`, `CONTOUR_PLOT STATE 10`, `PRTOUTPUT CYCLE`, `GLBTHP`, `SHLPLOT`, `NODPLOT`, `SOLPLOT`, `TOTAL_STRAIN LAGRANGIAN` | [EXP_mat185_0.pc@L20-L29] ; [STAMP_EXP_fricmo15_cnt_nts.pc@L51-L59] |
| `TCTRL /` ... `END_TCTRL` | Contrôle du pas de temps : `INITIAL`, `INIT_MASS_SCALE` | [EXP_mat185_0.pc@L31-L34] |
| `ECTRL /` ... `END_ECTRL` | Contrôle des éléments : `RATEFILTER`, `STRAINRATE`, `RATESCALE` | [EXP_mat185_0.pc@L36-L40] |
| `CATEXP/ 1` ... `END_CATEXP` | Export vers un fichier externe : `WRITE`, `EXPORT_POINT INTERVAL`, `EXPORT_VAR`, `EXPORT_USER_VAR` | [EXP_mat185_0.pc@L42-L51] |
| `PRCTRL/` ... `END_PRCTRL` | Contrôle de pré-traitement : `MATER_INPUT YES` | [mm3d_user_damage.pc@L102-L104] |

Établi : la structure des blocs et les mots-clés. Présumé : le sens des mots-clés d'après leur nom anglais.

## 3. Cartes de modèle (sections principales)

### 3.1 Nœuds — `NODE /`
- Une ligne par nœud : identifiant (entier) puis trois coordonnées réelles x, y, z. Exemple : `NODE  /    20177            12.5            -45.             0.0` [EXP_mat185_0.pc@L112 ; mm3d_user_damage.pc@L255].
- Carte la plus volumineuse : 18 481 occurrences sur le corpus (EXP_mat85_all et failtyp12 dominent). Établi.
- Présumé : x, y, z en unités du système `UNIT`. Les réels peuvent être écrits sans zéro final (`12.5`, `11.`).
- Cas révélateur : `21.7.14285714285714` [EXP_mat380_cos3d.pc@L54] est en fait deux champs de 16 colonnes collés (`21.` puis `7.14285714285714`, ce dernier remplissant exactement 16 caractères). Cela établit des colonnes fixes sans séparateur (présumé : largeur 16).

### 3.2 Éléments — `SHELL /`, `SOLID /`
- `SHELL /` : identifiant d'élément, identifiant de PART, puis 4 nœuds (quadrangle) [EXP_mat185_0.pc@L187 ; failtyp12.pc@L6013 : `SHELL /     7596      13    6034    6897    6892       0`, cas triangle avec un nœud nul/répété — présumé].
- `SOLID /` : identifiant, identifiant de PART, puis ligne de continuation avec 8 nœuds (hexaèdre) [mm3d_user_damage.pc@L265-L267]. Établi : continuation sur la ligne suivante (précédée d'une règle `$-----|-------|` de séparation) ; présumé : 8 nœuds = brique.
- 9 782 `SHELL` et 3 892 `SOLID` sur le corpus. Les sections sont groupées par type, généralement après les cartes PART/matériaux.

### 3.3 Matériaux — `MATER /` et `MMAT /`
- `MATER /` : entête `IDMAT MATYP RHO ISINT ISHG ISTRAT IFROZ [ISHE]` ; exemple `MATER /        1     100          7.8E-6 ...` [STAMP_EXP_fricmo15_cnt_nts.pc@L216] ; MATYP vu : 100, 185, 380, 85, 200 (selon fichiers). Ligne `NAME`, éventuellement `ULIB <nom>` (bibliothèque utilisateur, 12 occurrences) puis lignes de paramètres dont les en-têtes sont donnés en commentaire `$#       E   SIGMA_Y       NUE ...` [EXP_mat185_0.pc@L66-L75].
- `MATER` : 21 occurrences. Établi : champs d'en-tête nommés dans les commentaires ; présumé : IDMAT = identifiant matériau, MATYP = numéro de loi, RHO = masse volumique.
- `MMAT /` (« modèle de matériau modulaire ») : bloc hiérarchique à mots-clés (`MECHANICAL ELASTO_VISCO_PLASTICITY`, `MASS_DENSITY / MODEL HOMOGENEOUS`, `ELASTICITY`, `PLASTICITY_YIELD_CONDITION`, `PLASTICITY_ISOTROPIC_HARDENING`, `FAILURE` — chacun clos par `END_<MOT>`), 14 occurrences, tous dans les `mm2d_user_*`/`mm3d_user_*` [mm3d_user_damage.pc@L150-L158].
- `FUNCT /` : courbes (id, nombre de points, échelles) suivies de lignes de couples X/Y ; 58 occurrences [EXP_mat185_0.pc@L57-L62 et L87-L91].

### 3.4 PART et connectivité de propriétés — `PART /`, `LAYER /`
- `PART /` : id, type (`SHELL`, `BAR`, ...), id de matériau, puis lignes de paramètres (épaisseur, etc.), clos par `END_PART` [EXP_mat185_0.pc@L98-L104 ; STAMP_EXP_fricmo15_cnt_nts.pc@L152 : `PART  /        8     BAR ...`].
- `LAYER /` : couches/plis (IDPLY, épaisseur, angle) [failtyp12.pc@L11914-L11917]. 16 occurrences.

### 3.5 Conditions limites, liaisons, contact
- `BOUNC /` : conditions aux limites sur nœuds ; champ code de degrés de liberté (`111111`, `100011`) puis liste `NOD ... END` [EXP_mat185_0.pc@L261-L264 ; STAMP_EXP_fricmo15_cnt_nts.pc@L5802 ]. 74 occurrences. Présumé : chaque chiffre du code = un DDL bloqué (3 translations + 3 rotations).
- `RBODY /` : corps rigide (nœud maître, liste `PART`, paramètres de masse/inertie, `HRB`) [STAMP_EXP_fricmo15_cnt_nts.pc@L5795-L5800]. 10 occurrences.
- `CNTAC /` : interface de contact (id, type, paramètres dont `T1SL`, `T2SL`, `ISENS`, pénalités) [failtyp12.pc@L12034-L12039]. `CNTAD /` (3) apparaît en support. Présumé uniquement pour la sémantique des paramètres.
- `DBEAD /` : jonc de retenue (drawbead), spécifique emboutissage, avec lois `CBEND1..8` [STAMP_EXP_fricmo15_cnt_nts.pc@L5770-L5772]. 6 occurrences.
- `DIS3D /` : discret (ressort/lien 3D) et `SECFO /` : sections de force pour sorties [EXP_Rupmo15_MPCPlink.pc@L950-L966].
- `THNOD /`, `THELE /` : sorties historiques sur nœud ou élément (`NOD`/`ELE` + `END`) [EXP_mat185_0.pc@L270-L273 pour THELE ; EXP_mat185_0.pc@L274-L278 pour THNOD + `ENDDATA`].

## 4. Récurrences et variations entre les 23 decks

**Commun (présent dans les 23)** : `INPUTVERSION`, `ANALYSIS`, `SOLVER`, `UNIT`, `TITLE /`, `RUNEND/`, `OCTRL /`, `TCTRL /` (23 chacun) ; `RESTARTFILES` (22) ; `DATACHECK` (19) ; `ECTRL` (18).

**Récurrent mais optionnel** : `MATER` (9 fichiers : tous sauf les 14 `mm2d`/`mm3d`), `ULIB` (9 fichiers), `SECFO` (5 fichiers), `THELE`/`THNOD`, `SIGNAL`, `NAME`, `FUNCT`, `PART`.

**Spécifique par famille de decks** :
- `mm2d_user_*`/`mm3d_user_*` (14 fichiers) : `PRCTRL`, `NUMPAR`/`NUMBLOCK`, `MMAT` avec sous-blocs modulaires ; petits maillages (≈ 250-320 lignes).
- `EXP_Rupmo15_*` (3 fichiers) : carte `RUPMO` ; `PLINK` dans 2 d'entre eux (MPCPlink, Plink). `CATEXP` : EXP_mat185_0 et EXP_mat85_all uniquement. Bases : `grep -l "^<CARTE>" *.pc`.
- `STAMP_EXP_fricmo15_cnt_nts` : seul deck avec `SOLVER STAMP`, `DBEAD`, `RBODY`, contact outil/tôle, critères d'arrêt par course.
- `failtyp12` et `EXP_mat85_all` : gros maillages (12 211 et 18 747 lignes) ; `CNTAC` et `LAYER` n'apparaissent que dans failtyp12.

**Compteurs globaux des cartes (corpus)** : NODE 18 481, SHELL 9 782, SOLID 3 892, NAME 382, BOUNC 74, FUNCT 58, DIS3D 52, PART 39, MATER 21, THELE 20, THNOD 19, LAYER 16, MMAT/NUMPAR/PRCTRL 14, RBODY 10, SECFO 8, DBEAD 6, CATEXP 5, GROUP 5, FRAME 4, CNTAD/RUPMO 3, PLINK/PLANE/CNTAC/CCTRL/SYMPL 2, et 1 occurrence pour VEGTER, TIED, SPRGBM, PLY, PINCH, MASS, LOOKU, GENPRO, GENINT.

## 5. Non résolu

- Règles exactes de découpage en colonnes de chaque carte (largeurs 8/16, champs collés) : seule la lecture du parseur les établit.
- Sémantique complète des champs `ISINT`, `ISHG`, `ISTRAT`, `IFROZ`, `ISENS`, `PENKIN`, `TLSTIF`, des cartes `PINCH`, `GENINT`, `TIED`, `SPRGBM`, `LOOKU`, `FRAME`, `GROUP`, `SYMPL`, `CCTRL`.
- Rôle exact d'`ENDDATA` (un seul deck) et comportement du lecteur en cas de dépassement de largeur de champ.
