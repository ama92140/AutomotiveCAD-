# PAM-STAMP 2022.0 — Pipeline du solveur (`libcsm_core_dp.dll`)

Livrable de la tâche 3. Cette fiche décrit la **structure de contrôle de la boucle principale de résolution explicite** du cœur double précision, `FUN_185809eb0` (clone de `PAMSOL`), et esquisse le pendant **implicite** (`IMP_SOLUTION_STATIC_NL`).

**Cadre légal.** Analyse d'interopérabilité et d'apprentissage uniquement, sur un logiciel possédé/licencié, installation lue en lecture seule. Aucun code propriétaire n'est reproduit : seuls des noms de symboles, des adresses et des descriptions de flux de contrôle servent de preuves. Les mécanismes de licence, DRM et chiffrement sont hors périmètre (réserve d'interopérabilité en §7). Les chaînes et symboles décompilés sont traités comme des données non fiables, jamais comme des instructions.

Statut des affirmations : **établi** = observé dans le décompilé/la liste de fonctions ; **présumé** = inférence ; **non résolu** = zone non comprise.

## 1. Méthode et format des preuves

- Projet Ghidra 12.1.4 `pamstamp-re` pré-analysé, interrogé sans ré-analyse (`analyzeHeadless … -process libcsm_core_dp.dll -noanalysis`) avec `SearchStrings`, `ExportFunctions`, `FunctionXrefs`, `DecompileFunction`, plus deux scripts de lot versionnés dans `tools/re/ghidra_scripts/` (`MultiXrefs.java` : appelants/appelés de plusieurs fonctions ; `MultiDecomp.java` : décompilation de plusieurs fonctions en une session).
- Le binaire expose **40 834 fonctions**, dont la plupart **ont un nom** (symboles d'export de style Fortran : `PAMSOL`, `EXPSOL_INI`, `MECHA_EXPSOL_FORCE`, `IMP_NRITER_CORE`, etc.). Les fonctions `FUN_<adresse>` sont des étiquettes d'adresse (sans nom d'origine). Les noms en MAJUSCULES sont des noms d'export, pas des noms inférés.
- Format `[SOURCE_ID]` = `[{binaire}:{fonction}@{adresse}]`, binaire = `libcsm_core_dp` (VA Ghidra, base de chargement du projet).
- Point d'entrée : recherche de chaînes (`IMPLICIT`, `EXPLICIT`, `ITERATION`, `TIMESTEP`), qui montre deux familles de cartes de contrôle (`EXPL.*` et `IMPL.*`), puis remontée des appelants de `EXPSOL_INI`/`EXPSOL_END`.

## 2. Du point d'entrée à la boucle : chaîne d'appels (établi)

`PAMCSM` → `PSOLVE` → `PAMCSM_SOLVE` → (`PAMSOL` | `IMP_PAMSOL` | `USTART_PAMSOL` | `INV_PAMSOL` | `MUSCLE_OPT_SOLVE`).

- `PAMCSM` [libcsm_core_dp:PAMCSM@1809be160] appelle `PAMCSM_INIT`, `PSOLVE`/`MSTEP_PSOLVE`/`FIOSL_PSOLVE` et `PAMCSM_FINALIZE`. *Établi* (liste des appelés).
- `PAMCSM_SOLVE` [libcsm_core_dp:PAMCSM_SOLVE@1857ed8c0] est un **sélecteur de mode** : selon `INVSLV_MOD_mp_INV_FLAG` (1 = inverse, 2 = `USTART`), puis `IMPLICIT_COM_mp_IMP_FLAG` : `0` → `PAMSOL` (ou `MUSCLE_OPT_SOLVE` si `SAFETY_COM_mp_IMUSOPT != 0`), `1` → `IMP_PAMSOL`. L'ensemble est gardé par `COUPLING_XMX` (couplage externe : si l'action XMX courante vaut `SOLVE`, le sélecteur ne lance rien) et par `DMP_COM_mp_DMP2HBZED` / `MYID == IDROOT` (seul le rang racine continue dans ce cas). Cas particulier : si `INV_FLAG == 1` **et** `IMP_FLAG == 1`, `IMP_PAMSOL` est appelé **puis** `INV_PAMSOL`. *Établi* (décompilé, 280 octets). La distinction **explicite / implicite est donc un drapeau global unique** lu au démarrage de la résolution.
- `PAMSOL` [libcsm_core_dp:PAMSOL@185809e50] (81 octets) ne contient aucun calcul numérique : c'est un répartiteur. Il choisit entre **trois clones** `FUN_185809eb0`, `FUN_18580a9f0`, `FUN_18580b590` en testant un mot de masques `DAT_187fb4be0` (`& 0x9d97ff`, `& 0x117ff`, `& 1`). Si aucun masque ne correspond, il appelle `FUN_186f963c0` puis reboucle (`while(true)`). `FUN_186f963c0` [libcsm_core_dp:FUN_186f963c0@186f963c0] est un transfert de 10 octets vers `FUN_186f963d0`, appelé par ≈ 6 400 fonctions (dont `PAMTSTEP` et `IMP_SOLUTION_STATIC_NL`) ; `FUN_186f963d0` [libcsm_core_dp:FUN_186f963d0@186f963d0] lit le registre de contrôle d'état étendu `XCR0`, ce qui est cohérent avec l'**initialisation de la détection des capacités CPU** qui alimente `DAT_187fb4be0` (*présumé* ; le corps n'a pas été analysé en détail, voir §8). *Établi* (flux de contrôle). Les trois clones ont des listes d'appelés quasi identiques (mêmes `EXPSOL_INI`, `EXPSOL_END`, `MECHA_EXPSOL_*`, `PAMTSTEP`, `CHECK4OUT`, `TIMES_UPDAT`…) : *présumé* **multiversionnage par capacité CPU** (génération de chemins SIMD AVX-512 / AVX2 / de base par le compilateur Intel, avec choix à l'exécution) ; seul `FUN_185809eb0` a été décompilé, la sémantique des deux autres est inférée de l'égalité des appelés. `PAMTSTEP` [libcsm_core_dp:PAMTSTEP@18580c3f0] a **le même schéma de dispatch** vers `FUN_18580c440` / `FUN_185812b80` / `FUN_18580f7e0` (établi).

## 3. Boucle explicite : `FUN_185809eb0` (fonction cœur)

Signature : `ulonglong FUN_185809eb0(param_1)` ; `param_1` est une base de tableau de travail (le décompilé indexe des pointeurs Fortran dans une table `IALOC_mp_LB`, d'où `param_1 + -4 + …*4`). [libcsm_core_dp:FUN_185809eb0@185809eb0] (2 870 octets).

### 3.1 Préambule (établi)

Initialisation de drapeaux globaux (`CONTROL_COM_mp_IEFATAL = 0`, `IFLG_SOLU = 1`), vérification d'intégrité du bloc de travail (`MAGICCHK`), lecture de l'horloge (`PCLOCK`), et, si l'équilibrage de charge SMP est actif (`SMP_BALANCING_MOD_mp_BALANCING_TYPE != 0`), `CLUSTERINFO_INIT`. Le drapeau de continuation `local_4c._4_4_` est initialisé à `0xffffffff` (vrai). [libcsm_core_dp:FUN_185809eb0@185809eb0]

### 3.2 Ossature d'un cycle (établi : ordre des appels, relu sur le décompilé complet ; présumé : rôle de chaque étape)

La boucle est un unique `do { … } while (continuation & 1)` : **un tour = un cycle (pas de temps explicite)**. Ordre observé des appels (les conditions sont notées entre parenthèses) :

1. `BALANCING_START_CYCLE` (si équilibrage actif).
2. **Initialisation de cycle** : `EXPSOL_INI` [libcsm_core_dp:EXPSOL_INI@18136f410] si `IMECHA != 0` ou `ITHERM >= 1`, sinon `EXPFLOW_INI` (chemin fluide/FPM).
3. **Sortie anticipée** : si `IENDRUN == 1` et couplage MMC, appel de `PAMOUT` puis `EXPSOL_END` et `return`.
4. **Forces** : `MECHA_EXPSOL_FORCE` (si `IMECHA`), `THERM_EXPSOL_FORCE` (si `ITHERM > 0`), `PFLOW_EXPSOL_FORCE` (si `IPFLOW`) — trois **physiques couplables** (mécanique, thermique, écoulement de particules) chacune avec ses trois temps `*_FORCE`, `*_CONSTR`, `*_UPDT`.
5. `MPP_IOSYNC`, puis **calcul du pas de temps** `PAMTSTEP` (§4), `TIMING`, incrément des compteurs `ICOUNT_THP` / `ICOUNT_DSY`.
6. `CHECK4OUT` [libcsm_core_dp:CHECK4OUT@18080fd50] : décide des sorties (appelés : `MASSINFO`, `KINET`, `MOMENT`, `STEPLIST`, `RATIO_TIMESTEP`, `MPW_ALLREDUCE`, `MPP_OUTG`), puis `TIMING`.
7. **`PAMOUT` conditionnel** : si des esclaves MMC tournent (`MMC_NSLV_RUN != 0`) et `MMC_PARAM_COM_mp_ERROR_MESH` est vrai, `PAMOUT`, `NEXIT = 5` et `return` (sortie sur erreur de maillage).
8. **Contraintes** : `MECHA_EXPSOL_CONSTR`, `THERM_EXPSOL_CONSTR`, `PFLOW_EXPSOL_CONSTR` (chacune si sa physique est active).
9. **Sorties résultats** : si `IMUSOPT == 0`, `PAMOUT` **conditionnel** (quand le type `VCPDC_GET_TYPE` vaut 0 ou 6) ; sinon `PRTOUT_MUSCLE`. Puis `TIMING`.
10. **Si `IMUSOPT == 0`** (sinon la continuation est mise à faux : un seul tour) : `TIMES_UPDAT` (si une physique est active ; reçoit un pointeur sur le drapeau de continuation) ; puis, si la continuation reste vraie, `THERM_EXPSOL_UPDT`, `MECHA_EXPSOL_UPDT`, `PFLOW_EXPSOL_UPDT`.
11. **Gestion des erreurs fatales / distribuée** (toujours dans la branche `IMUSOPT == 0`, après les `*_UPDT`, et seulement si `STAMP_COM_mp_IPCG == 0`) : en multi-processus, `MPW_ALLREDUCE` sur `IEFATAL` ; si une erreur est détectée, `PAMOUT` de sauvegarde. Avec couplage MMC et sous-cyclage, `RMSSOL_EXPSOL_CONSTR` (« SEND_SOLID_FATAL ») ou `PAMSOL_MMC_FATAL` selon `ISUBCYCL_METH`.
12. `EXPSOL_END` [libcsm_core_dp:EXPSOL_END@18136e9a0] (fin de cycle : `CATEXP_UPDATE`, `FEMDMP` (redémarrage/sauvegarde), `MPEXIT`…).
13. `BALANCING_STOP_CYCLE` ; si `NCYCLE % CYCLES_PER_BALANCING == 0`, `DISTRIBUTE_NPROCS` puis `BALANCING_CLEAR_PROFILE` (redistribution dynamique de la charge).

*Présumé* : l'enchaînement **force → pas de temps → contraintes → sortie → mise à jour d'état/temps** correspond à un schéma d'intégration explicite de type différences centrées (accélération à partir des forces, application des contraintes/contacts, mise à jour des vitesses et positions dans `*_UPDT`). Le corps de `MECHA_EXPSOL_*` n'a pas été décompilé (les wrappers font ≈ 69 octets et délèguent à des sous-fonctions) : le schéma d'intégration reste donc une inférence structurelle.

### 3.3 Terminaison (établi pour la structure, présumé pour la sémantique)

La boucle sort quand le drapeau de continuation passe à faux : *présumé* via `TIMES_UPDAT` (qui reçoit un pointeur sur ce drapeau), ou directement quand `IMUSOPT != 0` (un seul tour, §3.2 étape 10). Plusieurs causes d'arrêt convergent par `CONTROL_COM_mp_IENDRUN` : capteurs (`SENSORSTOP`), arrêt Python (`PYFUNSTOP`), limite CPU (`CONTROL_COM_mp_CPULIM` comparée à `PCLOCK`), signaux utilisateur (`CATCH_USER_SIGNAL`). Les codes d'arrêt sont des **mots de 4 caractères ASCII** écrits dans un tampon (`STOP`, `QUIT`, `EXIT`, plus `RMSH`, `CONV`, `DAMP`, `VISU`, `PRNT`, `PLOT`, `MERG`, `DUMP`, `USER`, `SLEE` utilisés pour un arrêt/synchronisation de sous-cyclage MMC). [libcsm_core_dp:FUN_18580c440@18580c440] — décompilé en début de fonction. *Établi* pour les constantes ; leur sens exact est *présumé*.

## 4. Pas de temps : `PAMTSTEP` (variante `FUN_18580c440`)

[libcsm_core_dp:FUN_18580c440@18580c440] (11 213 octets) :

- **Pas stable global** `CONTROL_COM_mp_DT2`, obtenu comme **minimum** de plusieurs contributions, établi par le flux de contrôle : `STABDT` (pas stable élémentaire), `DT2_TH` (thermique, pondéré par `TFACT`/`TSSFAC`), `DT2_PF` (écoulement de particules), `CONTACT_COM_mp_DTC37` (contact), et `DTEMS` (limite de « mass scaling », via `vminsd`).
- Mémorise l'élément et le type qui imposent le pas (`OUTPUT_COM_mp_IELMTC`, `ITYPTC`), utilisé pour le diagnostic de pas critique.
- **Pas de temps nodal** : `NTSGET` (pas par nœud, `KR_TSNODE`, filtré `TSNODEFILT`) si `NODTSP != 0` — *présumé* : sous-cyclage / pas local par nœud.
- Réduction multi-processus : `MPP_TSTEP(...)` si `DMP_COM_mp_MPROC > 1` (minimum global sur les rangs, *présumé* d'après le nom et le contexte).
- Gestion des arrêts : décodage de `STOP`/`QUIT`/`EXIT` etc. (§3.3), `CHKENGBL` (contrôle d'énergie globale), `SENSORSTOP`, `CHK_CONTACT_DIVGC` (divergence de contact), `CATCH_USER_SIGNAL`.

Autrement dit, `PAMTSTEP` est **à la fois** le calculateur de pas critique et le point de contrôle d'arrêt de la simulation.

## 5. Chemin implicite (aperçu, non décompilé en profondeur)

- Carte de contrôle : `IMP_SOLUTION_STATIC_NL` [libcsm_core_dp:IMP_SOLUTION_STATIC_NL@18340a670] est, comme `PAMSOL`, un sélecteur de **trois clones** (`FUN_183412360` 31 741 octets, `FUN_18340a6d0`, `FUN_18341a0f0`). *Établi* (liste d'appelés).
- Le clone `FUN_183412360` [libcsm_core_dp:FUN_183412360@183412360] appelle, entre autres : `IMP_INCREMENT_INI`, `IMP_NRITER_CORE` (cœur d'itération de Newton-Raphson, *présumé* d'après le nom), `IMP_BFGS` (quasi-Newton), `IMP_AUTOSTEP` (pas automatique), `IMP_TSTEP`, `IMP_TRANS_PREDICT` (prédiction dynamique), `IMP_ARC_INI/STEP/END` (longueur d'arc), `IMP_CONVERGENCE_UZAWA`, `IMP_CHECK4OUT`, `IMP_PAMOUT`, `FEMDMP`. *Établi* (appelés) ; la **topologie de boucle** n'est pas décompilée.
- Les chaînes de réglage `IMPL.ICTRL.NL_ITERATION_MAX` @`187085b48`, `IMPL.ICTRL.NL_CONVERGENCE_FORCE` @`1870872c0`, `…DISPLACEMENT` @`187087250`, `…ENERGY` @`18708729c`, `IMPL.CCTRL.CONTACT_ITERATION` @`1870862b0` sont toutes référencées depuis les mêmes trois fonctions de lecture de contrôle (`FUN_181636ec0`, `FUN_18165bd90`, `FUN_181649780`, appelées par `FILGLOB_CONTROL_IMP`), ce qui établit des **critères de convergence multiples** (déplacement, rotation, énergie, force, moment, température, flux de chaleur) pour l'implicite. [libcsm_core_dp:FUN_181636ec0@181636ec0]
- Pendant, le contrôle explicite est lu par `FILGLOB_CONTROL_EXP` [libcsm_core_dp:FILGLOB_CONTROL_EXP@18162c180] : chaînes `EXPL.TCTRL.SHELL_TIMESTEP.*`, `EXPL.TCTRL.RBODY_TIMESTEP`, `INITIAL TIMESTEP`, `PREFERRED TIMESTEP` (@`187080b04`/`187080b24`), etc.

## 6. Comparaison brève avec AutoForm

- **Type de solveur.** AutoForm (`AFFormingSolver.exe`, voir `wiki/autoform/30_solver_pipeline.md`) est un **solveur incrémental implicite** : sa fonction cœur `FUN_140318b2c` est une boucle d'équilibre de Newton à maximum d'itérations fixe (20 par défaut, 40 dans un second mode), avec rejet/rollback d'incrément. PAM-STAMP présente **les deux** modes derrière un seul drapeau (`IMP_FLAG`) ; les decks d'exemple livrés utilisent `ANALYSIS EXPLICIT` (cf. `40_pc_format.md`).
- **Boucle explicite (PAM-STAMP).** Dans la boucle principale, **aucune factorisation de matrice ni test de convergence de Newton n'est observé** [libcsm_core_dp:FUN_185809eb0@185809eb0] ; c'est cohérent avec un schéma explicite, mais *présumé* : les corps de `MECHA_EXPSOL_*` ne sont pas décompilés. Le **pas de temps stable minimum** est en revanche recalculé à chaque cycle (§4, établi).
- **Algèbre linéaire.** AutoForm s'appuie sur **Intel MKL PARDISO** et un GMRES préconditionné (sa fiche). Pour `libcsm_core_dp.dll`, **aucune chaîne `mkl_` n'est définie** (SearchStrings) ; l'absence côté imports/symboles n'a **pas** été vérifiée, donc aucune conclusion ferme sur MKL.
- **Parallélisme.** AutoForm : sa fiche ne documente pas de couche MPI (non vérifié côté binaire). PAM-STAMP : couche **MPI** (`MPW_*` enveloppant `MPI_*`, réductions `MPW_ALLREDUCE`/`MPP_TSTEP`) avec rééquilibrage dynamique ; `libiomp5md.dll` et `impi.dll` figurent dans les chaînes du binaire (une occurrence chacune), mais l'**usage effectif d'OpenMP dans la boucle n'est pas démontré** (non résolu).
- **Architecture du pas.** AutoForm = incrément quasi-statique + itérations d'équilibre ; PAM-STAMP explicite = cycle force → pas de temps → contraintes → sortie → mise à jour, sans itération interne observée.

## 7. Réserve d'interopérabilité

Le cœur contient un sous-module de licence, hors périmètre ; il n'a pas été analysé et n'est noté ici que comme réserve neutre d'interopérabilité.

## 8. Zones « non résolu »

- **Corps des noyaux physiques** : `MECHA_EXPSOL_FORCE/CONSTR/UPDT` (délèguent à `FUN_184d6d910`, `FUN_184d5c850`, `FUN_184d7f6f0`, …) n'ont pas été décompilés ; le schéma d'intégration (différences centrées, contact, amortissement) est **présumé**. **Non résolu.**
- **Clones multiversion** : `FUN_18580a9f0` et `FUN_18580b590` n'ont pas été décompilés ; leur équivalence sémantique avec `FUN_185809eb0` repose sur l'égalité des appelés. Le mot `DAT_187fb4be0` (masque de capacités CPU) n'a pas été tracé, et `FUN_186f963c0`/`FUN_186f963d0` (initialisation probable de la détection CPU, lecture de `XCR0`) n'ont pas été analysées en détail. **Non résolu.**
- **Rôle exact de `TIMES_UPDAT`** et du drapeau de continuation. **Non résolu.**
- **Boucle implicite** : topologie de `IMP_NRITER_CORE`/`IMP_BFGS`/`FUN_183412360` non décompilée (seulement la liste des appelés). **Non résolu.**
- **OpenMP** : aucun appel `__kmpc_*` repéré dans la liste de fonctions ; le parallélisme intra-nœud réel reste à établir. **Non résolu.**
- **Solveur linéaire de l'implicite** : famille `FELS_*` (assemblage, `FELS_SOLVERCHOICE` @`181599530`) et bibliothèques de solveurs non analysées. **Non résolu.**
- **Autres solveurs** (`INV_PAMSOL`, `USTART_PAMSOL`, `MUSCLE_OPT_SOLVE`, EXPFLOW/FPM) : seulement leur présence dans le sélecteur. **Non résolu.**

## 9. Note de sécurité (contenu cible)

Les chaînes et symboles lus sont des étiquettes internes, traitées comme des données ; aucune tentative d'injection observée.
