# CAO-AUDIT-0001

## 0. Périmètre, méthode et preuves

- **Dépôt audité** : `/workspace/freecad-automotive`
- **Branche observée** : `audit/CAO-AUDIT-0001`
- **Commit observé** : `a15fe9706c2c58fa9ffdf84c1832692439c7e964`
- **Mission demandée** : auditer les deux workbenches présents dans ce dépôt, `AutomotiveAI` et `ColumnAIWorkbench`, et mettre à jour uniquement ce rapport.
- **Permissions d’écriture vérifiées** :
  - `/workspace/freecad-automotive` : inscriptible
  - `/workspace/freecad-automotive/docs` : inscriptible
  - `/workspace/freecad-automotive/docs/CAO_AUDIT_0001.md` : inscriptible

### Skills appliqués explicitement
- `automotive-project-architecture`
- `freecad-workbench-development`
- `opencascade-geometry`
- `build-test-visual-studio`
- `git-review-security`

### Vérifications réellement exécutées
- lecture des fichiers suivis par Git du dépôt ;
- lecture complète des fichiers des deux workbenches ;
- compilation Python (`py_compile`) des 9 fichiers Python des workbenches : **OK** ;
- test HTTP du backend codé en dur `http://127.0.0.1:8000/workflow/run` : **`Connection refused`** ;
- détection AST des clés dupliquées dans `vehicle_context` : **5 doublons confirmés** ;
- test d’import dans l’environnement d’audit courant :
  - `FreeCAD` : **absent**
  - `FreeCADGui` : **absent**
  - `Part` : **absent**
  - `numpy` : **absent**

> **Note de méthode** : le dépôt réel audité est un module FreeCAD Python minimal. Il ne contient ni source tree FreeCAD complet, ni build tree Visual Studio, ni copie installée de FreeCAD dans cette session Linux. Les constats ci-dessous distinguent donc les **faits prouvés par le dépôt** des éléments **attendus par la baseline skill** mais non démontrables ici.

---

## 0.1 Baseline attendue

D’après la baseline du skill `automotive-project-architecture`, l’application cible attendue est une plateforme Automotive FreeCAD plus large, avec notamment :
- `AutomotiveCommands.py`
- `features/obj_vehicle.py`
- `services/ai_service.py`
- `ai/protocol.py`
- les workbenches `Automotive`, `Architecture Latérale`, `AdvancedSurface`
- une boucle Windows / Visual Studio / BuildAll / INSTALL / runtime FreeCAD frais

## 0.2 Fait important de périmètre

Dans **le dépôt réellement présent** `/workspace/freecad-automotive`, je trouve bien :
- `AutomotiveAI/`
- `ColumnAIWorkbench/`
- `docs/`

Le rapport précédent était donc obsolète sur ce point : **`ColumnAIWorkbench` est bien présent dans ce dépôt et a été audité ci-dessous**.

---

## 1. Arborescence réelle du dépôt

### 1.1 Fichiers suivis par Git pertinents pour l’audit

```text
/workspace/freecad-automotive/
  .gitignore
  AutomotiveAI/
    Init.py
    InitGui.py
    client/
      __init__.py
      automotive_api_client.py
    commands/
      __init__.py
      cmd_generate_vehicle.py
  ColumnAIWorkbench/
    ColumnAI.py
    InitGui.py
    Resources/icons/column_ai.svg
    fem_analysis.py
    init.py
    optimizer.py
```

### 1.2 Lecture architecturale

| Domaine | Constat |
|---|---|
| Nature du dépôt | module FreeCAD Python minimal |
| Workbenches custom présents | `AutomotiveAI`, `ColumnAIWorkbench` |
| Architecture Automotive complète attendue par skill | absente de ce dépôt |
| Service headless structuré | absent |
| Schéma véhicule persistant | absent |
| Modules OCC/geometry dédiés | absents |
| Sources de build/install | absentes |

### 1.3 Écart à l’architecture cible

Le dépôt ne contient pas les éléments structurants attendus par les skills (`AutomotiveCommands.py`, `features/obj_vehicle.py`, `services/ai_service.py`, `ai/protocol.py`).

Conclusion : le dépôt observé correspond à **deux prototypes de workbench FreeCAD**, pas à l’application Automotive consolidée décrite par la baseline.

---

## 2. Workbenches présents

| Workbench | Présence | Fichier principal | Classe | Type |
|---|---|---|---|---|
| `AutomotiveAI` | oui | `AutomotiveAI/InitGui.py` | `AutomotiveAIWorkbench` | `Gui::PythonWorkbench` |
| `ColumnAIWorkbench` | oui | `ColumnAIWorkbench/InitGui.py` | `ColumnAIWorkbench` | `FreeCADGui.Workbench` |

### 2.1 Observations de chargement

- `AutomotiveAI` expose un `Init.py` et un `InitGui.py` cohérents avec un module FreeCAD Python classique.
- `ColumnAIWorkbench` expose un `InitGui.py`, mais son fichier d’initialisation est `init.py` en minuscules, pas `Init.py`.

> **Conséquence d’audit** : `ColumnAIWorkbench` présente une fragilité de portabilité/standardisation sur systèmes sensibles à la casse, et s’écarte de la convention observée dans `AutomotiveAI`.

---

## 3. Commandes enregistrées

| Workbench | Command ID | Classe | Source | Rôle observé |
|---|---|---|---|---|
| `AutomotiveAI` | `AutomotiveAI_GenerateVehicle` | `CmdGenerateVehicleAI` | `AutomotiveAI/commands/cmd_generate_vehicle.py` | appelle un backend puis exécute le code FreeCAD retourné |
| `ColumnAIWorkbench` | `GenerateColumn` | `GenerateColumnCmd` | `ColumnAIWorkbench/ColumnAI.py` | génère une colonne creuse simple |
| `ColumnAIWorkbench` | `OptimizeColumn` | `OptimizeColumnCmd` | `ColumnAIWorkbench/ColumnAI.py` | choisit un design « sécurité » puis génère une colonne |

### Menus / toolbar / contexte

| Workbench | Toolbar | Menu | Menu contextuel |
|---|---|---|---|
| `AutomotiveAI` | `AutomotiveAI` | `AutomotiveAI` | oui |
| `ColumnAIWorkbench` | `Column AI Tools` | non observé | non observé |

---

## 4. Fonctions opérationnelles observées

## 4.1 `AutomotiveAI`

### Capacités prouvées par le code
| Zone | Fonction | Preuve |
|---|---|---|
| Chargement module | trace console au chargement | `AutomotiveAI/Init.py` |
| Initialisation GUI | trace console + enregistrement commande | `AutomotiveAI/InitGui.py` |
| Commande utilisateur | `Générer véhicule IA` | `cmd_generate_vehicle.py` |
| Client HTTP | `POST` vers `http://127.0.0.1:8000/workflow/run` | `automotive_api_client.py` |
| Extraction réponse | recherche `agent_name == "CADAgent"` puis `data.generated_code` | `automotive_api_client.py` |
| Exécution locale | `exec(code, exec_globals)` | `cmd_generate_vehicle.py` |
| Ajustement vue | `fitAll()` si document actif | `cmd_generate_vehicle.py` |

### Flux IA réel observé
```text
Utilisateur FreeCAD
-> AutomotiveAIWorkbench
-> AutomotiveAI_GenerateVehicle
-> AutomotiveAPIClient.run_vehicle_workflow()
-> POST http://127.0.0.1:8000/workflow/run
-> réponse JSON
-> recherche de l’agent CADAgent
-> lecture de data.generated_code
-> exec() dans le runtime FreeCAD
-> fitAll()
```

## 4.2 `ColumnAIWorkbench`

### Capacités prouvées par le code
| Zone | Fonction | Preuve |
|---|---|---|
| Initialisation GUI | enregistrement de deux commandes | `ColumnAIWorkbench/InitGui.py` |
| Génération géométrique | création de 2 cylindres puis `cut()` | `ColumnAIWorkbench/ColumnAI.py` |
| Affichage FreeCAD | `Part.show(column)` | `ColumnAIWorkbench/ColumnAI.py` |
| Création document | `FreeCAD.newDocument()` | `ColumnAIWorkbench/ColumnAI.py` |
| Optimisation | génération aléatoire de variantes | `ColumnAIWorkbench/optimizer.py` |
| Évaluation | calcul poids/coût/eco_score | `optimizer.py` |
| FEM simplifiée | `deformation = force / young_modulus` | `fem_analysis.py` |

### Flux colonne réel observé
```text
Utilisateur FreeCAD
-> ColumnAIWorkbench
-> GenerateColumn / OptimizeColumn
-> generate_column() ou display_column()
-> optimize_design(30) si optimisation
-> get_best_design(strategy)
-> FreeCAD.newDocument()
-> Part.makeCylinder(...) x2
-> outer.cut(inner)
-> Part.show(column)
```

---

## 5. Fonctions fragiles ou incomplètes

## 5.1 `AutomotiveAI`

| Élément | Niveau | Problème |
|---|---|---|
| `exec(code, exec_globals)` | critique | exécution arbitraire de code externe dans le runtime FreeCAD |
| endpoint hardcodé | élevé | couplage fort à `127.0.0.1:8000/workflow/run` |
| contrat `CADAgent/generated_code` implicite | élevé | schéma de réponse non typé et non versionné |
| `IsActive()` toujours `True` | moyen | aucune validation document/contexte avant commande |
| absence de transaction document | élevé | pas de rollback/recompute structuré |
| absence de service headless | élevé | logique réseau et logique d’exécution collées à la commande GUI |
| absence de validation géométrique OCC/BREP | élevé | aucune garantie de shape valide |
| backend actuellement indisponible dans l’environnement d’audit | élevé | test HTTP réel = `Connection refused` |

## 5.2 `ColumnAIWorkbench`

| Élément | Niveau | Problème |
|---|---|---|
| `FreeCAD.newDocument()` dans `generate_column()` | moyen | création systématique d’un nouveau document sans validation de contexte |
| `IsActive()` toujours `True` | moyen | aucune vérification avant création/optimisation |
| absence de transaction document | élevé | aucune gestion explicite commit/abort/recompute |
| absence de validation OCC/BREP | élevé | la colonne est affichée sans contrôle de validité topologique |
| dépendance `numpy` non gardée | élevé | `optimizer.py` exige `numpy`, absent dans l’environnement d’audit courant |
| `run_fem_analysis()` | élevé | pseudo-FEM constant, sans dépendance à la géométrie |
| `OptimizeColumn` | élevé | la stratégie `sécurité` s’appuie sur une déformation constante, donc peu discriminante |
| structure d’initialisation | moyen | `init.py` minuscule, non standard par rapport à `Init.py` |

### Point important sur `OptimizeColumn`
Le code d’évaluation calcule :
- `deformation = force / young_modulus`
- sans utiliser `length`, `diameter` ni `thickness`

Conséquence : le critère « sécurité » n’évalue pas réellement les géométries candidates. L’optimisation est donc **structurellement trompeuse**.

---

## 6. Doublons éventuels

### 6.1 Doublons confirmés dans `AutomotiveAI/client/automotive_api_client.py`

Détection AST réalisée sur `vehicle_context` :

| Clé | Occurrences | Effet |
|---|---:|---|
| `aa27_talon_sol_vodm_mm` | 2 | la dernière valeur écrase la première |
| `front_track_mm` | 2 | la dernière valeur écrase la première |
| `rack_bar_diameter_mm` | 2 | la dernière valeur écrase la première |
| `steering_lower_joint_ratio_on_wheel_to_pinion` | 2 | la dernière valeur écrase la première |
| `vodm_ground_z` | 2 | la dernière valeur écrase la première |

### 6.2 Duplication logique potentielle
Le dépôt disperse la logique de génération entre :
- commande GUI ;
- client HTTP ;
- exécution dynamique de code ;
- génération géométrique locale côté colonne.

Il n’existe pas de couche de service unifiée ni de source de vérité métier partagée.

---

## 7. Schéma véhicule et propriétés

## 7.1 Schéma véhicule persistant

Je n’ai trouvé **aucun** :
- `features/obj_vehicle.py`
- `App::Property...`
- `addProperty(...)`
- objet document `Vehicle`
- feature Python persistant

Conclusion : **aucun schéma véhicule persistant n’existe dans ce dépôt**.

## 7.2 Schéma transitoire observable

Le seul « schéma » véhicule visible est le dictionnaire JSON `vehicle_context` dans `AutomotiveAI/client/automotive_api_client.py`.

### Groupes de propriétés observés
| Groupe | Exemples |
|---|---|
| Type véhicule | `vehicle_type` |
| Dimensions globales | `overall_length_mm`, `overall_width_mm`, `overall_height_mm`, `wheelbase_mm` |
| Référentiel véhicule | `vehicle_coordinate_mode`, `front_axle_x_mm`, `front_overhang_mm` |
| VODM / plancher | `line_plancher_*`, `aa27_talon_sol_vodm_mm`, `vodm_ground_z` |
| Direction / volant | `steering_wheel_diameter_mm`, `column_outer_diameter_mm`, `target_column_angle_deg`, `target_column_length_mm` |
| Arbre / joints | `intermediate_shaft_*`, `steering_ab_*` |
| Crémaillère / pignon | `rack_*`, `pinion_*`, `rack_ratio`, `steering_total_turns` |
| Roues | `front_track_mm`, `wheel_radius_mm`, `max_wheel_angle_deg` |
| Ergonomie | `driver_y_mm`, `hx`, `roof_z_mm`, `mannequin` |

### Problèmes du schéma actuel
- non typé côté FreeCAD ;
- non persisté dans le document ;
- non validé ;
- partiellement dupliqué ;
- mélange paramètres géométriques, ergonomiques et d’exécution.

---

## 8. Dépendances FreeCAD, Qt et OpenCascade

## 8.1 Dépendances réellement prouvées par le code

| Domaine | Dépendances observées |
|---|---|
| FreeCAD | `FreeCAD`, `FreeCADGui` |
| OpenCascade via FreeCAD | `Part` |
| Python stdlib | `json`, `urllib.request`, `urllib.error`, `traceback`, `random` |
| Dépendance externe Python | `numpy` |
| Qt direct | aucune importation directe observée |

## 8.2 Dépendances réellement importables dans l’environnement d’audit courant

| Module | Résultat |
|---|---|
| `FreeCAD` | `ModuleNotFoundError` |
| `FreeCADGui` | `ModuleNotFoundError` |
| `Part` | `ModuleNotFoundError` |
| `numpy` | `ModuleNotFoundError` |

### Conclusion dépendances
- le code suppose un runtime FreeCAD externe non présent dans cette session Linux ;
- `ColumnAIWorkbench` ajoute une dépendance `numpy` non packagée dans le dépôt ;
- aucune preuve locale d’intégration Qt directe n’est visible.

---

## 9. Procédures BuildAll et INSTALL

## 9.1 Fichiers de build recherchés
Aucun élément suivant n’a été trouvé dans le dépôt :
- `CMakeLists.txt`
- `*.sln`
- `*.vcxproj`
- fichier/script `INSTALL*`

## 9.2 Conclusion build/install
Le dépôt audité ne contient **pas** les sources ou scripts permettant de démontrer une procédure locale `BuildAll` / `INSTALL`.

La seule conclusion rigoureuse est :
- `BuildAll` / `INSTALL` sont **attendus par la baseline** ;
- mais ils sont **non démontrables depuis ce dépôt minimal**.

---

## 10. Risques techniques

### 10.1 Risques critiques

| Risque | Niveau | Motif |
|---|---|---|
| exécution directe de code IA via `exec()` | critique | surface d’exécution arbitraire dans le runtime FreeCAD |
| absence de frontière déterministe IA/CAD | critique | l’IA peut piloter directement des actions Python FreeCAD |

### 10.2 Risques élevés

| Risque | Niveau | Motif |
|---|---|---|
| backend indisponible | élevé | test réel de l’endpoint configuré = `Connection refused` |
| URL backend codée en dur | élevé | non portable et non configurable |
| contrat de réponse fragile | élevé | dépendance à `CADAgent/generated_code` |
| doublons de schéma JSON | élevé | écrasement silencieux de paramètres |
| absence de schéma véhicule persistant | élevé | stabilité document et migration impossibles |
| absence de validation OCC/BREP | élevé | aucune garantie de validité géométrique |
| dépendance `numpy` non gérée | élevé | `ColumnAIWorkbench` n’est pas autonome dans l’environnement d’audit |
| optimisation « sécurité » trompeuse | élevé | le score sécurité ne dépend pas de la géométrie |

### 10.3 Risques moyens

| Risque | Niveau | Motif |
|---|---|---|
| initialisation non standard de `ColumnAIWorkbench` | moyen | `init.py` minuscule au lieu de `Init.py` |
| absence de tests runtime FreeCAD | moyen | régressions GUI et chargement non couvertes |
| absence de build tree/source tree | moyen | traçabilité de déploiement limitée |
| création automatique de nouveaux documents | moyen | UX et lifecycle FreeCAD peu contrôlés |

---

## 11. Première tranche de développement recommandée

## 11.1 Priorité `AutomotiveAI`
1. supprimer le chemin `generated_code -> exec()` ;
2. introduire `services/ai_service.py` comme frontière headless ;
3. créer `ai/protocol.py` avec contrat structuré et validé ;
4. créer `features/obj_vehicle.py` comme source de vérité persistante ;
5. rendre l’URL backend configurable ;
6. nettoyer `vehicle_context` et supprimer les doublons ;
7. encapsuler les actions document dans des transactions FreeCAD ;
8. ajouter des validations géométriques déterministes si des shapes sont générées.

## 11.2 Priorité `ColumnAIWorkbench`
1. standardiser l’initialisation du module (`Init.py`) ;
2. éviter `FreeCAD.newDocument()` automatique sans politique documentaire explicite ;
3. ajouter une vraie couche de service séparée des commandes GUI ;
4. remplacer la pseudo-FEM constante par une évaluation réellement liée aux paramètres géométriques ;
5. sécuriser la dépendance `numpy` ou la rendre optionnelle avec gestion d’erreur ;
6. ajouter des validations BREP/OCC sur la colonne générée ;
7. stocker les paramètres de colonne dans un objet FreeCAD persistant si le workbench doit produire des modèles éditables.

## 11.3 Ce qu’il ne faut pas faire
- ne pas repartir de zéro ;
- ne pas conserver `exec()` comme mécanisme central ;
- ne pas disperser le schéma métier dans des payloads ad hoc ;
- ne pas appeler une optimisation « sécurité » sans métrique physique discriminante.

---

## 12. Synthèse exécutive

| Rubrique | Conclusion |
|---|---|
| `AutomotiveAI` | présent, auditable, minimal, fragile, critique à cause de `exec()` |
| `ColumnAIWorkbench` | présent, auditable, plus local/déterministe, mais incomplet et scientifiquement faible |
| Commandes observées | 3 au total : `AutomotiveAI_GenerateVehicle`, `GenerateColumn`, `OptimizeColumn` |
| Flux IA | GUI -> HTTP -> `generated_code` -> `exec()` |
| Schéma véhicule | absent côté persistant ; JSON transitoire seulement |
| Dépendances Qt/OCC | Qt direct non prouvé ; `Part` utilisé ; runtime FreeCAD absent de la session d’audit |
| BuildAll / INSTALL | non présents dans le dépôt |
| Risques majeurs | `exec()` IA, absence de service structuré, optimisation colonne trompeuse |

## 13. Verdict d’audit

**Décision : `CHANGES_REQUESTED`**

- `AutomotiveAI` doit être **refactoré** pour respecter une frontière déterministe service/protocole/persistance.
- `ColumnAIWorkbench` est **auditable et présent**, mais doit être **fiabilisé** sur ses dépendances, son lifecycle FreeCAD et la crédibilité de son optimisation.
