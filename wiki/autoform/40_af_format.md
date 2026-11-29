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
- Hiérarchie de groupes (noms des groupes de haut niveau, jeux de données, types composés des tables) non reconstituée.
- Compression (`AFHLgetHandleToCompressionGroup`, `deflater`, `AFHLdeflateByRename`) : existence établie par les noms de symboles/chaînes ; paramètres non analysés.
- Rôle précis de l'« AFD file » et du cas « 16 octets nuls ».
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
3. Tracer les appelants de la fonction de test d'un fichier AFD (FUN_18001b600 ; hypothèse : signature du `.af` projet, H-B1) et du pilote `AFH_drv_*` pour fixer le décalage.
4. Identifier le lecteur du format `#Mesh` (probablement un module de géométrie d'outillage de presse) pour confirmer la grammaire de la variante A.
