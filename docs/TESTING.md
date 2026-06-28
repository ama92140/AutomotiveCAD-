# Testing FreeCAD Automotive workbenches

Ce document sépare les tests reproductibles en trois catégories :

1. **Linux/VPS sans FreeCAD**
2. **Windows avec `FreeCADCmd.exe`**
3. **Tests manuels GUI dans FreeCAD**

Les workbenches couverts sont :

- `Automotive`
- `AdvancedSurface`
- `ColumnAIWorkbench`

## 1. Matrice de test

| Catégorie | Environnement | Cible | Résultat attendu |
| --- | --- | --- | --- |
| Linux sans FreeCAD | VPS Linux | imports Python, bootstrap testable, syntaxe | les tests dépendant de FreeCAD sont ignorés proprement |
| FreeCADCmd | Windows | tests `pytest` nécessitant le module `FreeCAD` | exécution headless avec code de sortie non nul en cas d'échec |
| GUI manuelle | Windows + FreeCAD GUI | menus, toolbars, commandes interactives, comportement visuel | aucun traceback, commandes visibles et activables |

## 2. Prérequis Windows

### Outils requis

- Windows 11
- Visual Studio 2022
- build FreeCAD cible déjà compilée
- arborescence installée après `BuildAll` puis `INSTALL`
- `FreeCADCmd.exe` disponible dans l'installation FreeCAD testée
- Python embarqué par FreeCAD contenant `pytest`

> Important : après modification des workbenches, tester la **copie installée** utilisée par FreeCAD, pas seulement l'arbre source.

## 3. Commande Windows exacte pour `FreeCADCmd.exe`

Commande attendue pour lancer la suite headless AdvancedSurface :

```powershell
& "C:\Users\ama92\source\repos\Freecad_Developpement\AutoCAD\Freecad-install\bin\FreeCADCmd.exe" `
  "C:\Users\ama92\source\repos\freecad-automotive\run_freecad_tests.py"
```

Cette commande doit être exécutée depuis Windows. Ne pas revendiquer son exécution depuis le VPS Linux.

## 4. Procédure Windows : BuildAll puis INSTALL

Après chaque changement à tester dans l'installation FreeCAD :

1. ouvrir la solution Visual Studio de la build concernée ;
2. lancer **BuildAll** dans la configuration attendue ;
3. lancer ensuite **INSTALL** ;
4. vérifier que les modules installés sous `Freecad-install/Mod/` ont bien été mis à jour ;
5. fermer toute ancienne instance de FreeCAD ;
6. relancer un **nouveau** processus FreeCAD/FreeCADCmd.

## 5. Tests Linux exécutables sans FreeCAD

Depuis le VPS Linux, dans la racine du dépôt :

```bash
python3 -m compileall -q AdvancedSurface
uv run --with pytest pytest -q tests/test_workbench_bootstrap.py tests/test_workbench_imports.py
python3 -m py_compile run_freecad_tests.py
```

### Ce que couvre `pytest -q` sous Linux

Ces tests ne nécessitent pas le module `FreeCAD` :

- `tests/test_workbench_bootstrap.py`
- `tests/test_workbench_imports.py`
- `tests/test_advancedsurface_freecad.py`

Ils vérifient notamment :

- l'import des bootstraps `Init.py` / `InitGui.py` des workbenches ;
- l'enregistrement des workbenches et des commandes ;
- la robustesse quand `__file__` n'est pas défini ;
- l'absence d'échec global lorsque FreeCAD n'est pas installé sur le VPS.

### Comportement attendu sans FreeCAD

Les tests nécessitant `FreeCAD` sont marqués `freecad` et ignorés proprement lorsque le module `FreeCAD` est absent. Leur absence ne doit pas faire échouer la CI Linux.

## 6. Tests à lancer avec `FreeCADCmd.exe`

Le runner dédié est :

- `run_freecad_tests.py`

Ce script :

- vérifie explicitement qu'il tourne sous l'interpréteur FreeCAD / `FreeCADCmd.exe` ;
- ajoute la racine du dépôt à `sys.path` et `PYTHONPATH` ;
- échoue explicitement si `FreeCAD` ou `Part` sont absents ;
- indique si `FreeCADGui` est disponible ;
- lance uniquement la suite compatible `FreeCADCmd` pour AdvancedSurface ;
- retourne un code de sortie fiable ;
- laisse les erreurs `pytest` visibles dans la console.

### Commande PowerShell exacte

```powershell
& "C:\Users\ama92\source\repos\Freecad_Developpement\AutoCAD\Freecad-install\bin\FreeCADCmd.exe" `
  "C:\Users\ama92\source\repos\freecad-automotive\run_freecad_tests.py"
```

### Tests couverts par `FreeCADCmd`

- `Automotive/tests/test_import.py`
- `Automotive/tests/test_vehicle_creation.py`
- `Automotive/tests/test_ai_service.py`
- `Automotive/tests/test_cdc_store.py`
- `tests/test_workbench_bootstrap.py`
- `tests/test_workbench_imports.py`
- `tests/test_advancedsurface_freecad.py`

## 7. Tests manuels nécessitant l'interface graphique FreeCAD

Ces vérifications ne sont pas couvertes par le VPS Linux et ne doivent pas être revendiquées comme exécutées depuis ce dépôt Linux.

### Automotive

- le workbench **Automotive** apparaît dans le sélecteur de workbench ;
- les toolbars suivantes sont visibles :
  - `Automotive - Général`
  - `Automotive - Construction`
  - `Automotive - Benchmark`
  - `Automotive - Architecture Latérale`
- les commandes principales sont présentes dans les menus ;
- l'ouverture/fermeture du dock IA ne produit aucun traceback.

### AdvancedSurface

- le workbench **AdvancedSurface** apparaît ;
- les menus/toolbar `Advanced Surface` sont présents ;
- les commandes suivantes sont visibles :
  - `AdvancedSurface_Loft`
  - `AdvancedSurface_Sweep`
  - `AdvancedSurface_Fill`
  - `AdvancedSurface_ThroughCurves`
  - `AdvancedSurface_Offset`
  - `AdvancedSurface_Blend`
  - `AdvancedSurface_ConstructionPoint`
  - `AdvancedSurface_ConstructionLine`
- l'ouverture des task panels ne génère pas de traceback dans le Report View.

### ColumnAIWorkbench

- le workbench **Column AI** apparaît ;
- la toolbar `Column AI Tools` est visible ;
- les commandes `GenerateColumn` et `OptimizeColumn` sont enregistrées ;
- l'activation des commandes ne génère pas de traceback inattendu.

## 8. Résultats attendus

### Linux sans FreeCAD

- `compileall` sort avec le code `0` ;
- `pytest -q` passe ;
- les tests `freecad` sont ignorés proprement ;
- `run_freecad_tests.py` est syntaxiquement valide.

### Windows avec FreeCADCmd

- `run_freecad_tests.py` sort avec le code `0` si tous les tests passent ;
- tout échec `pytest` doit produire un code de sortie non nul ;
- la sortie console doit montrer clairement le ou les tests en erreur.

### GUI FreeCAD

- aucun traceback Python dans le Report View ;
- workbenches visibles après redémarrage frais ;
- commandes enregistrées une seule fois ;
- menus et toolbars conformes à la liste ci-dessus.

## 9. Diagnostic en cas d'échec

### Échec Linux `pytest -q`

1. vérifier que `pytest` est disponible (`uv run --with pytest pytest -q`) ;
2. confirmer que seuls les tests root non-FreeCAD sont collectés ;
3. relire `tests/conftest.py` pour la logique d'ignorance quand `FreeCAD` est absent ;
4. corriger d'abord le premier traceback causal.

### Échec `run_freecad_tests.py` sous Windows

1. vérifier le chemin exact de `FreeCADCmd.exe` ;
2. vérifier que `pytest` est importable depuis l'environnement Python de FreeCAD ;
3. confirmer que `BuildAll` puis `INSTALL` ont bien été exécutés ;
4. confirmer que la racine du dépôt est correctement injectée dans `PYTHONPATH` ;
5. relancer dans une nouvelle console pour éviter un ancien processus FreeCAD ;
6. corriger le premier échec `pytest` avant les erreurs secondaires.

### Échec GUI

1. refaire `BuildAll` puis `INSTALL` ;
2. relancer un nouveau FreeCAD ;
3. activer le workbench concerné ;
4. ouvrir le **Report View** ;
5. vérifier les imports de `InitGui.py` et l'enregistrement des commandes ;
6. vérifier que le module installé correspond bien aux sources testées.

## 10. Rappel de périmètre

- Les tests Linux ne prouvent pas le comportement réel de `FreeCADCmd.exe` sous Windows.
- Les tests `FreeCADCmd` ne remplacent pas les vérifications GUI.
- Les workbenches doivent être validés sur la copie installée réellement chargée par FreeCAD.
