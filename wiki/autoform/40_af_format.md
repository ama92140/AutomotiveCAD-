# Structure du format `.af` (AutoForm AFplus R12F)

> Objectif : interopérabilité et apprentissage. Analyse en lecture seule de l'installation et des exemples livrés ; aucun code propriétaire reproduit.
> Les chaînes, le code décompilé et le contenu des échantillons sont traités comme des **données non fiables** ; aucune instruction n'y a été suivie (aucune chaîne suspecte d'injection repérée).

## 0. Avertissement : deux variantes `.af` distinctes

Le suffixe `.af` recouvre au moins **deux formats sans rapport structurel** :

| Variante | Origine des preuves | Conteneur |
|---|---|---|
| **A. `.af` « table de presse »** (maillage) | 4 échantillons livrés dans `ProgramData\AutoForm\AFplus\R12F\presses\` | **ASCII**, sections nommées |
| **B. `.af` « projet / simulation »** | code décompilé de `Persistence_AfhFile.dll` / `Persistence_AfFileIO.dll` ; **aucun échantillon sur disque** | **binaire**, famille HDF5 (signature propre de 16 octets : hypothèse H-B1, non établie) |

Tout ce qui suit indique explicitement la variante. Les conclusions de A ne s'appliquent pas à B et inversement.

Convention des sources : parseur `[{dll}:{fonction}@{adresse}]` ; échantillon `[{fichier}@{offset}]`. Les adresses sont des VA Ghidra (base 0x180000000). Les noms `FUN_…` sont des fonctions sans symbole dans cette DLL.

## 1. Variante A — `.af` ASCII « table de presse »

### 1.1 Établi (octets observés)

Échantillons : `DrawPressTable.af` (1 616 635 o), `SecPressTable.af` (228 597 o), `TR_Table.af` (1 603 435 o), `TR_Ram.af` (122 o). Les quatre sont en ASCII pur (0 octet > 0x7F), fins de ligne `CR LF`.

- **Conteneur / encodage** : texte ASCII, lignes `CRLF`, sections introduites par un mot-clé seul sur sa ligne. Aucune compression, aucun en-tête binaire. [DrawPressTable.af@0x0] [TR_Ram.af@0x0]
- **Ligne magique** : le fichier débute par `#Mesh` (6 octets + `CRLF`, soit `23 4D 65 73 68 0D 0A`). [DrawPressTable.af@0x0] [SecPressTable.af@0x0] [TR_Table.af@0x0] [TR_Ram.af@0x0]
- **Section `Points`** : mot-clé à l'offset 0x7. Une ligne par sommet : `index x y z` (flottants décimaux, séparés par un espace, espace final fréquent). Indices consécutifs depuis 0. [DrawPressTable.af@0x7] [SecPressTable.af@0x7]
- **Section `Normals`** : une ligne par sommet : `index nx ny nz`. Le nombre de normales est égal au nombre de points. Les normales sont unitaires (norme calculée par nos soins sur toutes les lignes : intervalle [0,9999996 ; 1,0000006] pour Draw et Sec). Présence de `-0` (zéro négatif) dans le texte (observation sur les lignes de début de section). Offsets du mot-clé : `0x95811` (Draw), `0x15985` (Sec), `0x922E3` (TR_Table). [DrawPressTable.af@0x95811] [SecPressTable.af@0x15985] [TR_Table.af@0x922E3]
- **Section `Facets`** : une ligne par triangle : `index v1 v2 v3`, indices de sommets (base 0). Offsets : `0x111DD6` (Draw), `0x28BD2` (Sec), `0x108C20` (TR_Table). [DrawPressTable.af@0x111DD6] [SecPressTable.af@0x28BD2] [TR_Table.af@0x108C20]
- **Séparateur** : une ligne vide sépare chaque section de la suivante (vérifié avant `Normals` et avant `Facets`). Le fichier se termine par la dernière ligne de facette suivie de `CRLF`. [DrawPressTable.af@0x95811] [DrawPressTable.af@0x111DD6]
- **Cardinalités mesurées** : Draw = 22 720 points / 22 720 normales / 21 584 facettes ; Sec = 3 624 / 3 624 / 3 132. Ces comptes proviennent d'un comptage de lignes entre les mots-clés de section (observation, pas d'offset unique) ; bornes de section : [DrawPressTable.af@0x7] [DrawPressTable.af@0x95811] [DrawPressTable.af@0x111DD6] [SecPressTable.af@0x7] [SecPressTable.af@0x15985] [SecPressTable.af@0x28BD2]
- **Plus petit exemple complet** (`TR_Ram.af`) : 4 points (rectangle 4500 x 2500 à z = 1000, unités vraisemblablement le mm) et 2 facettes (`0 0 1 2`, `1 2 3 0`), **sans** section `Normals`. Donc `Normals` est **optionnelle**. [TR_Ram.af@0x0]

Grammaire déduite (observation, non confirmée par un parseur) :

```
fichier   := "#Mesh" CRLF  Points [CRLF Normals] CRLF Facets
Points    := "Points" CRLF { idx x y z CRLF }
Normals   := "Normals" CRLF { idx nx ny nz CRLF }
Facets    := "Facets" CRLF { idx v1 v2 v3 CRLF }
```

### 1.2 Hypothèses (variante A)

- H-A1 : le premier champ de chaque ligne (`idx`) est redondant avec le numéro de ligne ; un lecteur tolérant pourrait l'ignorer. Non vérifié (pas de parseur côté AutoForm atteint pour cette variante).
- H-A2 : l'orientation des triangles (ordre `v1 v2 v3`) suit la normale sortante ; non testé.
- H-A3 : ces fichiers décrivent la géométrie d'outillage de presse (table, coulisseau) importée par le module presse ; le lien code ↔ format n'a pas été tracé (la fonction de lecture de `#Mesh` n'a pas été identifiée dans les DLL examinées).

### 1.3 Zones non résolues (variante A)

- Unité des coordonnées, repère, tolérance de parsing, présence éventuelle d'autres sections (`Edges`, `Groups`…) : inconnu.
- Qui lit ces fichiers (quel module/DLL) : non identifié.

## 2. Variante B — `.af` binaire « projet » (Persistence)

Aucun échantillon de ce type n'est présent sur le disque : **toutes les affirmations ci-dessous viennent du décompilé/des chaînes**, jamais d'octets de fichier.

### 2.1 Établi (décompilé, chaînes, constantes de la DLL)

1. **Conteneur de la famille HDF5.** `Persistence_AfhFile.dll` embarque statiquement une bibliothèque HDF5 de version **1.8.9** (chaîne `HDF5 library version: 1.8.9` et appels `H5check_version(1,8,9)` à la création de fichier). [Persistence_AfhFile.dll:FUN_1801a3070@1801a3070] [Persistence_AfhFile.dll:FUN_18002a210@18002a210] Les API de la couche haut niveau (`AFHL*`, `AFH*`) s'appuient sur des groupes, jeux de données, attributs, tables/enregistrements (`AFHcreateTable`, `AFHreadRecords`, `AFHcreateTypedArrayDataset`…). [Persistence_AfhFile.dll:AFHcreateTable@180001ec9] [Persistence_AfhFile.dll:AFHreadRecords@180001186]
2. **Pilote de fichier propre à AutoForm.** À la création, une classe de propriétés d'accès est enrichie via `AFH5Pset_fapl_DRV` (pilote « AfhDriver », basé sur `sec2` Windows) sauf si un indicateur de l'argument de flags (bit 0x1000) est présent ; ce bit est retiré avant `H5Fcreate`. Un pilote mémoire « serialization » (`H5Pset_fapl_serialization`, `AFHattachMemoryFile`) permet aussi de lire/écrire depuis un bloc mémoire. [Persistence_AfhFile.dll:FUN_18002a210@18002a210] [Persistence_AfhFile.dll:AFHattachMemoryFile@18000171c]
3. **Constante de 16 octets.** Une constante de données de 16 octets, à la VA 0x1803dfe68, vaut `41 75 74 6F 46 6F 72 6D 89 41 46 2B 0D 0A 1A 0A`, soit `"AutoForm" 0x89 "AF+" CR LF 0x1A LF`. Sa forme imite celle de la signature HDF5 (`0x89 "HDF" CR LF 0x1A LF`). Observation (recherche d'octets sur le binaire, sans identifiant de fonction) : la séquence HDF5 standard apparaît 3 fois dans la DLL, la séquence AutoForm une seule fois. [Persistence_AfhFile.dll:data@0x1803dfe68] [Persistence_AfhFile.dll:FUN_18001b600@18001b600]
4. **Test « fichier AFD » sur les 16 premiers octets.** La fonction FUN_18001b600 (enregistrée sous le nom `AFHLisAFDFileNoLock` ; « AFD » et non « AF » : type de fichier différent ou non élucidé) lit les **16 premiers octets** du fichier (en sauvegardant/restaurant la position), les compare à la constante ci-dessus et renvoie vrai en cas d'égalité ; sinon elle renvoie un résultat tiré de la nullité de ces 16 octets (cas « en-tête vide » : sémantique exacte non établie). Retour -1 si lecture incomplète. Établi : le comportement de la fonction ; **non établi** : que cette constante soit la signature d'un `.af` projet (voir H-B1). [Persistence_AfhFile.dll:FUN_18001b600@18001b600]
5. **Version du format : attribut racine `AF Version`.** `AFHLgetAFVersionOfFile` lit un attribut entier natif nommé `AF Version` sur l'objet racine ; s'il est absent, la présence d'un groupe `DataTypes` à la racine fait retourner la version fixe **0xC351 (50001)** (fichiers anciens). [Persistence_AfhFile.dll:FUN_180019f50@180019f50]
6. **Écriture de la version** : `AFHLupdateAFVersionOfFile` écrit l'attribut `AF Version` (valeur 0 refusée). [Persistence_AfhFile.dll:FUN_18001db80@18001db80]
7. **Version de la bibliothèque selon l'extension.** `AFHLgetAFVersionOfLibraryByExtension` parcourt une table d'extensions enregistrées (entrées de 16 octets : version + rappel) ; si aucune ne correspond, la version par défaut vaut **0x13881 (80001)**. Le nom de fichier est réduit à son extension (dernier `.`). Une chaîne `AF Extension` est utilisée comme nom d'attribut/ressource pour les extensions. [Persistence_AfhFile.dll:FUN_18001a120@18001a120] [Persistence_AfhFile.dll:FUN_18001a380@18001a380] [Persistence_AfhFile.dll:FUN_18001a240@18001a240]
8. **Diagnostic « pas un fichier AFH »** : message `File is not an AFH File or not configured properly`. [Persistence_AfhFile.dll:FUN_1803b2120@1803b2120] Message d'avertissement si la version du fichier dépasse celle de l'API (« File Release greater than API Release »).
9. **Vocabulaire du modèle de données** (chaînes d'erreur/domaine) : *variables* (avec couches, constantes, indice), *parts* / domaines (« structured part », plages `ijk`, types d'éléments, coordonnées), *process step*, *time step*, *incremental result*, *Nominal simulation*, *Design Realization*, *Sigma Simulation Realization*, *Design*. Ces mots désignent des objets du fichier mais **leur chemin HDF5 exact n'a pas été reconstitué**. [Persistence_AfhFile.dll:AFHcreateModelPart@180001604] [Persistence_AfhFile.dll:AFHsetPartCoords@180001ba4] [Persistence_AfhFile.dll:AFHsetPartElements@180001a55]
10. **Verrouillage de fichier** : variantes `AFHLopenFileAndLockExclusively` / `…LockShared` / `AFHLreleaseLock` ; message « Cannot acquire lock to file %s ». [Persistence_AfhFile.dll:AFHLopenFileAndLockExclusively@180005682]
11. **Couche `Persistence_AfFileIO.dll`** (classe `AutoForm::AfFileIO`) : façade C++ au-dessus d'une interface abstraite `SingleObjectInterface<SerializationTransferObject>`. Elle expose `verifyFileVersion`, `isCurrentAFVersion`, `getDataRevision`, `save`, `checkSavePossible`, `constructAutosaveFileName`/`deleteAssociatedAutosaveFile`, `logFileVersionInfo` (noms de la table d'exports). `verifyFileVersion` obtient deux entiers via l'objet (version du fichier et version courante), échoue (« Error reading file version. ») si l'un est < 0 ou si fichier > courant, et positionne « est la version courante » si les deux sont égaux. [Persistence_AfFileIO.dll:verifyFileVersion@180001145] `isCurrentAFVersion` appelle `verifyFileVersion` et renvoie vrai si l'appel réussit et que les versions sont égales. [Persistence_AfFileIO.dll:isCurrentAFVersion@1800013ac] `getDataRevision` interroge l'objet de sérialisation par deux appels virtuels (une chaîne et un entier). [Persistence_AfFileIO.dll:getDataRevision@1800011e5] Les messages « created with revision » / « last saved with revision » sont des chaînes de la DLL ; la fonction qui les émet est probablement `logFileVersionInfo` (non décompilée, hypothèse). [Persistence_AfFileIO.dll:logFileVersionInfo@18000129e]
12. **Messages utilisateur de `AfFileIO`** (chaînes de la DLL) : nom de fichier non vide obligatoire ; interdiction d'écraser un fichier en lecture seule. La fonction qui les émet n'a pas été identifiée (chaînes seules). [Persistence_AfFileIO.dll:save@180001366]

### 2.2 Hypothèses (variante B)

- H-B1 : la constante 16 octets du point 3 serait la signature (magic) d'un `.af` projet. C'est plausible (forme calquée sur HDF5, vérifiée en tête de fichier par une fonction), mais la fonction se nomme « AFD » et non « AF » : elle peut tester un autre type de fichier. Aucun appelant ni échantillon ne tranche. Si l'hypothèse est vraie, le fichier commencerait par cette signature (puis les structures HDF5 usuelles, éventuellement décalées par un « user block » : le pilote contient des messages `cannot get user block` / `cannot set user block`). Le décalage exact et la façon dont la signature HDF5 standard est retrouvée ne sont **pas établis**.
- H-B2 : `.af` et `.afh` sont deux extensions du même conteneur (le nom de la DLL, `AfhFile`, et la table d'extensions suggèrent des versions de bibliothèque par extension) ; le rôle de `isAFDFile` (« AFD ») n'est pas élucidé.
- H-B3 : `AfFileIO` délègue la lecture/écriture réelle à `Persistence_AfhFile` via l'objet de sérialisation ; le lien d'appel direct n'a pas été tracé (appel par table virtuelle).
- H-B4 : 0xC351 = 50001 et 0x13881 = 80001 sont des numéros de version internes (R-xx ou schéma) ; la correspondance avec les versions produit est inconnue.

### 2.3 Zones non résolues (variante B)

- Aucun échantillon : disposition réelle des octets (offset de la signature HDF5, taille du user block, version de superblock) non vérifiée.
- Hiérarchie de groupes : **partiellement reconstituée** par le §5 (noms de groupes/jeux de données évidencés depuis le code) ; chemins complets, rattachement de `TimeStep_<n>` à `Models`, arguments de chemin laissés à l'appelant : voir §5.7.
- Compression : usage de `H5Pset_chunk` + `H5Pset_deflate` établi (§5.3) ; niveau réellement utilisé par l'application (paramètre d'appelant) non résolu.
- Rôle précis de l'« AFD file » et du cas « 16 octets nuls » (le rôle de **garde à l'ouverture** est établi au §5.4 ; le sens du sigle « AFD » reste inconnu).
- Autosave : conventions de nommage non lues.

## 3. Synthèse

| Aspect | Variante A (table de presse) | Variante B (projet) |
|---|---|---|
| Conteneur | ASCII CRLF | binaire, famille HDF5 1.8.9 + pilote AutoForm |
| Magic | `#Mesh` à l'offset 0 (observé) | **non établi** ; hypothèse H-B1 : constante 16 o `AutoForm 89 AF+ 0D 0A 1A 0A` testée par une fonction « AFD » (jamais vue dans un fichier) |
| Sections / champs | `Points`, `Normals` (optionnelle), `Facets` | attribut racine `AF Version`, groupe `DataTypes` (anciens), tables/jeux de données (variables, parts, steps) |
| Niveau de preuve | octets directs | décompilé + chaînes, sans échantillon |

## 4. Pistes pour lever les inconnues

1. Obtenir un `.af` projet non sensible (ou en générer un via l'application) et vérifier les 16 premiers octets, la position de la signature HDF5 et l'enchaînement superblock.
2. Si un tel fichier existe, `h5dump -n`/`h5ls` (lecture seule) peut échouer à cause de la signature modifiée ; tester sur une copie avec les 16 octets remplacés est une piste (sur copie uniquement, jamais sur l'original).
3. ~~Tracer les appelants de la fonction de test d'un fichier AFD~~ : fait au §5.4 (garde à l'ouverture + écriture à la création). Reste : décompiler `AFH_drv_*` (open/flush/sb_decode) pour fixer la disposition exacte du user block (voir §5.5).
4. Identifier le lecteur du format `#Mesh` (probablement un module de géométrie d'outillage de presse) pour confirmer la grammaire de la variante A.

## 5. Approfondissement variante B — structure interne du conteneur (2026-11-29)

Méthode : décompilation Ghidra headless de `Persistence_AfhFile.dll` (programme déjà analysé), recherche de chaînes et de références croisées, lecture des fonctions qui créent/ouvrent groupes, jeux de données et attributs. **Aucun échantillon de fichier** : tout ce qui suit décrit ce que *le code construit ou lit*, jamais ce qu'un fichier contient à un offset donné. Les chaînes et pseudo-codes sont des données de la cible (non fiables) ; aucune chaîne ressemblant à une instruction n'a été rencontrée (voir le cas isolé §5.5). Notation : **Fait observé** = chaîne présente / fonction qui la référence ; **Présumé** = interprétation ; **Non résolu**.

### 5.1 Arborescence HDF5 évidencée par le code

**Fait observé** (le code crée ou ouvre un objet portant ce nom) :

- **Racine du fichier** : attribut entier natif `AF Version` (écrit à la création, lu pour la version) et attribut chaîne `AF Extension` (extension du nom de fichier, après le dernier `.`, écrite par `AFHcreate`). Groupe `DataTypes` testé à la racine pour reconnaître les fichiers anciens (déjà §2.1 point 5). [Persistence_AfhFile.dll:FUN_180018fc0@180018fc0] [Persistence_AfhFile.dll:FUN_18002a210@18002a210] [Persistence_AfhFile.dll:FUN_180019f50@180019f50]
- **Groupe `Models`** (nom par défaut ; un argument peut le remplacer) : créé par `H5Gcreate2` avec deux attributs, `AFHRelease` (chaîne) et `Number of Models` (entier). À l'ouverture, l'absence de ce groupe produit le message « File is not an AFH File or not configured properly » ; il joue donc le rôle de **marqueur de modèle** côté couche haut niveau. [Persistence_AfhFile.dll:FUN_1803b1670@1803b1670] [Persistence_AfhFile.dll:FUN_1803b2120@1803b2120] [Persistence_AfhFile.dll:string@1804a2a20]
- **Attributs de métadonnées d'un modèle** (écrits par une même fonction `createAttributes4Model`) : `nParts`, `nVariables`, `hasNodeIDs`, `hasElementIDs`, `timeStep`, `timeValue` (réel double), `typeId`, `geomChangingFlag`, `writeGeomConnectivity`, `modelDescription1`, `modelDescription2` (chaînes). [Persistence_AfhFile.dll:FUN_1803b28f0@1803b28f0] [Persistence_AfhFile.dll:string@1804a2b14]
- **Pas de temps** : le nom de chemin `TimeStep_<n>` est fabriqué par `getPathToModel` (format `%s_%d`). [Persistence_AfhFile.dll:FUN_1800300c0@1800300c0] [Persistence_AfhFile.dll:FUN_18002f710@18002f710] [Persistence_AfhFile.dll:string@1803e2050]
- **Géométrie d'une pièce (« part »)** : `getPathToObject` assemble `TimeStep_<n>` / *[deux composantes fournies par l'appelant]* / `geom_domain_<k>` / `coordinates`. `AFHverifyPart` ouvre le groupe de la pièce (`H5Gopen2`), lit les attributs `nDomains` et `layout`, puis, pour chaque domaine `k`, ouvre le groupe `geom_domain_<k>`, le jeu de données `coordinates` (attribut `layout`) et le jeu `node_ids`. [Persistence_AfhFile.dll:FUN_180030150@180030150] [Persistence_AfhFile.dll:FUN_1803d14a0@1803d14a0] [Persistence_AfhFile.dll:string@1803e2078] [Persistence_AfhFile.dll:string@1804a3a38]
- **Variables** : `getPathToObjectVariable` assemble `TimeStep_<n>` / *[trois composantes fournies par l'appelant]* / `var_domain_<k>` ; `AFHverifyVariable` lit `nDomains`, ouvre `var_domain_<k>` puis un jeu de données **`coordinates`** (le même nom est donc réutilisé pour les valeurs d'une variable). [Persistence_AfhFile.dll:FUN_180030300@180030300] [Persistence_AfhFile.dll:FUN_1803c2100@1803c2100] [Persistence_AfhFile.dll:string@1803e2098]
- **Table `PostVarTable`** : jeu de données de type composé (`H5Tcreate` classe composée, 0x50 octets de base), créé via `AFHcreateTableForTypeReturningHandle`, avec un attribut entier `Version`. Champs nommés par le code : `numberOfComponents`, `layers`, `BodyID`, `Layer`, `Domain`, `viewType`, `SourceID`, `layout`, `Scaled`, `mappingType`, `weldMappingType`, `dataType`, `varType`, `constValue`, `Range` (tableau variable) et un champ chaîne. La chaîne `JR_DFA_USE_OLD_POST_TABLE` et les fonctions `…Old`/`…New` indiquent **deux générations** de la table. [Persistence_AfhFile.dll:FUN_1803c3b40@1803c3b40] [Persistence_AfhFile.dll:string@1804a2da0] [Persistence_AfhFile.dll:string@1804a2db0]
- **Attributs de tout jeu de données « feuille »** créé par `AFH_createDatasetID` : `layout`, `layers`, `numOf` (entiers natifs) ; en cas d'échec le jeu est supprimé par `H5Gunlink`. [Persistence_AfhFile.dll:FUN_1803c7790@1803c7790] [Persistence_AfhFile.dll:string@1803e22b8]
- **Groupe `Compressed`** : créé (`H5Gcreate2`), ouvert (`H5Gopen2`), supprimé (`AFHLremoveGroup`) sous un groupe parent passé en argument ; `AFHLhasCompressionGroupData` renvoie vrai si ce groupe existe **et** contient au moins un lien (`H5Gget_info`). Son contenu n'est pas décrit. [Persistence_AfhFile.dll:FUN_180011700@180011700] [Persistence_AfhFile.dll:FUN_180011840@180011840] [Persistence_AfhFile.dll:FUN_180011960@180011960] [Persistence_AfhFile.dll:FUN_180011c30@180011c30] [Persistence_AfhFile.dll:string@1803df8e8]
- **Groupes de données opaques** : `AFHLcreateOpaqueDataGroup`, `AFHLopenOpaqueDataGroup`, `AFHLupdateOpaqueData` ; jeux de données « chaîne » (`AFHLcreateStringDataset`). Le nom du groupe est un argument des façades, donc non lisible ici. [Persistence_AfhFile.dll:FUN_180012410@180012410] [Persistence_AfhFile.dll:FUN_180014170@180014170]
- **Utilitaire interne** : `AFH_removeDeepHierarchy` copie l'objet vers un lien temporaire `__tmp` (`H5Ocopy`), supprime l'original (`H5Ldelete`) puis renomme (`H5Lmove`). [Persistence_AfhFile.dll:FUN_180028800@180028800]

**Présumé** (hiérarchie probable, non vérifiée sur fichier) :

```
/                       attr: AF Version, AF Extension, (ancien : groupe DataTypes)
├─ Models/              attr: AFHRelease, Number of Models
│   └─ (modèle)         attr: nParts, nVariables, hasNodeIDs, timeStep, timeValue, ...
│       ├─ TimeStep_<n>/ ... /geom_domain_<k>/{coordinates, node_ids, ...}   (pièces)
│       ├─ TimeStep_<n>/ ... /var_domain_<k>/coordinates                     (variables)
│       └─ PostVarTable  (table composée, attr Version)
└─ .../Compressed/      (contenu non établi)
```

Cette arborescence est une **mise en forme d'hypothèse** : le code prouve les noms et leur emboîtement local (`geom_domain_<k>` / `coordinates`, `var_domain_<k>`), pas leur position exacte sous `Models` ni la place de `PostVarTable`.

### 5.2 Surface d'API HDF5

**Fait observé** :

- Bibliothèque HDF5 **1.8.9 liée statiquement** dans la DLL (appels `H5check_version(1,8,9)` ; chaînes d'erreur de pile HDF5 internes). Les 78 fonctions dont le nom commence par `H5` dans la base incluent : fichiers (`H5Fcreate`, `H5Fclose`, `H5Fupdate`, `H5Fcheck_close`, `H5Fget_create_plist`), groupes (`H5Gcreate2`, `H5Gopen2`, `H5Gget_info`, `H5Gclose` **et** les API de compatibilité `H5Gunlink`, `H5Gget_objinfo`, `H5Glink2`), jeux de données (`H5Dcreate2`, `H5Dopen2`, `H5Dread`, `H5Dwrite`, `H5Dget_space`, `H5Dget_type`, `H5Dget_storage_size`), attributs (`H5Aread`, `H5Aopen_name`, `H5Adelete`, `H5Aiterate2`, `H5Aget_type`), liens/objets (`H5Lcreate_hard`, `H5Lcreate_soft`, `H5Lmove`, `H5Lcopy`, `H5Ldelete`, `H5Lexists`, `H5Literate`, `H5Lvisit`, `H5Ocopy`, `H5Oopen`, `H5Oopen_by_idx`), types composés (`H5Tcreate`, `H5Tinsert`, `H5Tarray_create2`, `H5Tcopy`, `H5Tset_size`), espaces (`H5Screate_simple`, `H5Sselect_hyperslab`) et propriétés (`H5Pcreate`, `H5Pset_copy_object`, `H5Pset_link_creation_order`). Le mélange API 1.6 (`H5Gunlink`, `H5Gget_objinfo`) / 1.8 (`…2`) suggère du code ancien porté. [Persistence_AfhFile.dll:FUN_18002a210@18002a210] [Persistence_AfhFile.dll:FUN_1803c7790@1803c7790] [Persistence_AfhFile.dll:FUN_180011960@180011960]
- **Deux pilotes de fichier propres** : (a) `H5Pset_fapl_serialization` (pilote mémoire « serialization », fonctions `H5FD_serialization_*`, `H5Pset_serialization_initblock/attachblock`) utilisé par `AFHcreateMemoryFile` ; (b) pilote « Afh » (`AFH5Pset_fapl_DRV`, fonctions `AFH_drv_open/close/flush/alloc/set_eoa/truncate/sb_decode`, `AFHFileDriver_sec2_open/close` pour Windows), appliqué à la création sauf si le bit 0x1000 des flags est présent. [Persistence_AfhFile.dll:FUN_18002a650@18002a650] [Persistence_AfhFile.dll:FUN_18002a210@18002a210] [Persistence_AfhFile.dll:string@1803e3b40]
- `H5Pset_libver_bounds(plist, 1, 1)` est appelé à la création (fichiers disque et mémoire), valeurs littérales 1 et 1. **Présumé** : « dernier format » (`H5F_LIBVER_LATEST`) pour les deux bornes, donc structures d'objets de la famille 1.8. [Persistence_AfhFile.dll:FUN_18021e230@18021e230] [Persistence_AfhFile.dll:FUN_18002a210@18002a210]
- **Observé en négatif** : `H5Fopen` ne figure pas parmi les 78 noms récupérés ; l'ouverture passe par `AFHopen` (non décompilée ici). Aucun filtre utilisateur (`H5Zregister`) n'apparaît dans ces noms.

**Non résolu** : liste exhaustive des appels `H5*` (les autres sont des `FUN_…` internes de la bibliothèque statique) ; chemin exact d'ouverture (`AFHopen`).

### 5.3 Chunking et compression

**Fait observé** :

- Les trois fonctions de création de jeux de données d'AutoForm — table (`AFHcreateTableForType`, `…ReturningHandle`), tableau (`createArrayForType`) et jeu « feuille » (`AFH_createDatasetID`) — appellent `H5Pset_chunk` puis, **si un paramètre de niveau est > 0**, `H5Pset_deflate`. Le niveau est borné à 9 pour les tables et les tableaux. [Persistence_AfhFile.dll:FUN_180034900@180034900] [Persistence_AfhFile.dll:FUN_180034ed0@180034ed0] [Persistence_AfhFile.dll:FUN_180026790@180026790] [Persistence_AfhFile.dll:FUN_1803c7790@1803c7790]
- Tables : dataspace unidimensionnel à **taille maximale illimitée** (extensible), chunk de **100 éléments par défaut** (ou valeur fournie). Tableaux : chunk de 100 par défaut si le niveau est > 0 ou si une dimension est illimitée. Jeux « feuille » : chunk et deflate **seulement si le niveau est ≥ 1** ; le chunk reprend les dimensions du jeu (un seul chunk). [Persistence_AfhFile.dll:FUN_180034900@180034900] [Persistence_AfhFile.dll:FUN_180026790@180026790] [Persistence_AfhFile.dll:FUN_1803c7790@1803c7790]
- Les filtres `shuffle`, `fletcher32`, `szip` existent dans la bibliothèque mais **aucune fonction d'AutoForm ne les appelle** (seules références : table de données/exports). Le filtre deflate repose sur zlib embarqué. [Persistence_AfhFile.dll:FUN_180206850@180206850] [Persistence_AfhFile.dll:FUN_180201c50@180201c50] [Persistence_AfhFile.dll:FUN_180206ae0@180206ae0] [Persistence_AfhFile.dll:string@1803fd2c8]
- Outils de recompression : `deflater` (copie vers `<nom>.bak` via `AFHLcopyFiles2`) et `AFHLdeflateByRename` (copie compressée vers `<nom>.bak` via `AFHLcopyFiles`, puis remplacement du fichier d'origine, repli par copie). [Persistence_AfhFile.dll:FUN_18001e4d0@18001e4d0] [Persistence_AfhFile.dll:FUN_180019ac0@180019ac0] [Persistence_AfhFile.dll:string@1803e06b8]

**Interprétation** : la compression deflate est **optionnelle et par jeu de données** ; un jeu peut donc ne pas être compressé. **Non résolu** : le niveau réellement passé par les appelants vient d'arguments de l'API, non fixés dans cette DLL (arguments de pile non récupérés par le décompilateur) ; on ne sait donc pas si les fichiers produits par l'application sont compressés par défaut. Le rôle du groupe `Compressed` vis-à-vis de ces filtres reste inconnu.

### 5.4 H-B1 : signature de 16 octets — preuves supplémentaires

**Fait observé** :

- **Écriture à la création.** `AFHLcreateFileExt` : (1) prépare une liste de propriétés de création, (2) y fixe un **user block de 0x200 (512) octets** (`H5Pset_userblock`), (3) crée le fichier (`AFHcreate`), (4) écrit l'attribut racine `AF Version` (version issue de la table d'extensions, défaut 0x13881), (5) vide les métadonnées, puis (6) récupère le descripteur du système d'exploitation, **se positionne à l'offset 0 et y écrit les 16 octets de la constante** de l'adresse 0x1803dfe68 (`_lseeki64`, `_write` de 16 octets, `_commit`), avant de restaurer la position. L'échec de cette écriture ferme le fichier et renvoie une erreur. [Persistence_AfhFile.dll:FUN_180018fc0@180018fc0] [Persistence_AfhFile.dll:data@0x1803dfe68]
- **Garde à l'ouverture.** Les fonctions `AFHLopenFileAndLockShared` et `AFHLopenFileAndLockExclusively` ouvrent le fichier avec `AFHopen`, puis appellent `AFHLisAFDFileNoLock` (le test sur 16 octets) : si le résultat n'est pas vrai, le fichier est refermé et l'ouverture échoue. Deux autres fonctions appellent aussi ce test. Les variantes `AFHLopenNativeHDF5[ReadOnly]` existent séparément. [Persistence_AfhFile.dll:FUN_18001beb0@18001beb0] [Persistence_AfhFile.dll:FUN_18001bdd0@18001bdd0] [Persistence_AfhFile.dll:FUN_18001b600@18001b600]

**Interprétation (H-B1 renforcée, toujours non vérifiée sur fichier)** : la constante `"AutoForm" 0x89 "AF+" CR LF 0x1A LF` est à la fois **écrite** à l'offset 0 par le chemin de création et **exigée** par le chemin d'ouverture standard ; elle est donc très probablement la signature des fichiers produits par ce code. Disposition cohérente avec HDF5 : 16 octets au début d'un **user block de 512 octets**, la signature HDF5 standard (`0x89 "HDF" …`) se trouvant alors à l'offset 512 (HDF5 cherche son superblock aux offsets 0, 512, 1024…). Cette disposition est **déduite** (user block de 512 + règle de recherche du superblock), **non observée**. Précision : rien dans le code lu ne relie explicitement l'extension `.af` à ce chemin ; le chemin de création reçoit l'extension en argument (§5.1).
Hors de portée : sens du sigle « AFD » ; statut du fichier si le bit « natif » 0x1000 est utilisé (l'écriture des 16 octets reste inconditionnelle dans la fonction lue, mais la combinaison avec `AFHLopenNativeHDF5` n'a pas été analysée).

### 5.5 Pilote « Afh » et user block (observations isolées)

- `AFH5Pset_fapl_DRV` (source `AfhDriver.c` d'après les chaînes d'erreur) vérifie une liste d'accès et une liste de création, lit la taille du user block, appelle un **rappel fourni par l'appelant** qui renvoie la taille d'un « bundle » (message « cannot get size of bundle ») plus un bloc de 16 octets, **agrandit le user block** si besoin (minimum 0x200, sinon valeur calculée par une fonction non lue), puis initialise le pilote avec une marge « taille du user block − taille du bundle − 4 ». [Persistence_AfhFile.dll:FUN_18003f0c0@18003f0c0] [Persistence_AfhFile.dll:string@1803e3cf8]
- Le rappel passé par les appelants (adresse 0x180005556) aboutit à `FUN_18003fff0`, qui appelle `FUN_180040350`. Cette dernière lit la variable d'environnement **`AF_ENCRYPT`** : absente ou égale à 1 → activée ; autre valeur → désactivée (renvoie 0). Si activée, elle fabrique 8 octets issus de l'horloge (`time64` × `clock`), les passe à des routines non identifiées et renvoie 8 octets ; `FUN_18003fff0` en déduit deux champs de 8 octets copiés dans la structure du pilote. La DLL embarque OpenSSL 1.1 (chaîne `des(long)` à 0x1803e4090). [Persistence_AfhFile.dll:FUN_180040350@180040350] [Persistence_AfhFile.dll:FUN_18003fff0@18003fff0] [Persistence_AfhFile.dll:string@1803e4080]
- **Présumé, à confirmer** : le pilote Afh peut **chiffrer** le contenu du fichier avec une clé dérivée stockée dans le user block (« bundle ») ; si c'est le cas, `h5dump`/`h5ls` ne suffiraient pas même après correction de la signature. Aucune lecture de `AFH_drv_*` n'a été faite : piste forte mais **non résolue**.
- **Chaîne isolée suspecte** (donnée de la cible, **pas une instruction** : texte sans sens en clair) : `arnakiasprokaipaxy` à 0x1803e3b28, adjacente aux noms du pilote Afh et référencée seulement par une table de données (sans fonction). Interprétation : constante d'amorçage ou identifiant du pilote. Non exploitée. [Persistence_AfhFile.dll:string@1803e3b28]

### 5.6 Mise à jour des hypothèses

- H-B1 : **renforcée** (§5.4) — écriture à la création + garde à l'ouverture, toujours sans échantillon.
- H-B2 (`.af`/`.afh` même conteneur) : code de création/ouverture commun, paramétré par l'extension (attribut `AF Extension`, table de versions par extension) ; cela **soutient** H-B2 sans la prouver.
- Nouvelle H-B5 : le pilote Afh peut chiffrer ou encapsuler les données (variable `AF_ENCRYPT`, bundle dans le user block) ; à vérifier par décompilation de `AFH_drv_*`.

### 5.7 Zones non résolues après approfondissement

- Position exacte de `TimeStep_<n>`, `PostVarTable` et `Compressed` par rapport à `Models` et à la racine ; contenu de `Compressed` ; composantes de chemin fournies par les appelants (deux pour les pièces, trois pour les variables), non lues.
- Niveau de compression et taille de chunk effectivement passés par l'application ; fichiers produits compressés ou non.
- Disposition des 512 octets du user block (16 octets de signature, « bundle » du pilote, marge de 4 octets) et statut éventuel de chiffrement (H-B5).
- Chemin d'ouverture `AFHopen` et appel de `H5Fopen` ; sémantique de « AFD » ; coexistence de la signature avec le mode « natif » (flag 0x1000).
- Toute valeur d'octet réelle (offsets, versions de superblock) : aucune donnée de fichier disponible.
