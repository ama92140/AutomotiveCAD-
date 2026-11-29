# PAM-STAMP 2022.0 — Carte des modules

Racine : `C:\Program Files\ESI Group\PAM-STAMP\2022.0\` (lecture seule). Méthode : `dumpbin` (exports, dépendances) + balayage RTTI via `tools/re/extract_pe_metadata.ps1` ; aucun désassemblage. Les rôles marqués « présumé » sont déduits des noms d'export/classes et ne sont pas vérifiés dans le code.

## Vue d'ensemble

`Binary-64Bit` contient six groupes fonctionnels ; `Common` et `SolverManager` sont à la racine 2022.0. Décompte brut des fichiers (Python 3.8 embarqué, MPI Intel et CRT inclus) : GUI 99 DLL / 39 EXE, Solver 233 DLL / 56 EXE, IOlib 6 / 1, MatWizard 6 / 1, Optimizer 5 / 10, BM-Stamp 0 / 0. Le CSV de profilage (hors dépôt) couvre 176 DLL au niveau de chaque dossier de modules PAM-STAMP, hors tierces filtrées et hors `python38`, `ucrt`, `mpirt`. L'écart avec les 233 DLL brutes du Solver (≈ 120 DLL non profilées) correspond à la pile Python 3.8 embarquée (`Solver\python38`, dont MKL), aux CRT `ucrt` (42), à Intel MPI (`mpirt`) et à `engines-1_1` (OpenSSL), plus les tierces filtrées par le script.

| Groupe | Contenu | DLL profilées | Rôle |
|---|---|---|---|
| `BM-Stamp` | `BM-Stamp.bat`, `Visual-Environment.bat`, icône | 0 | lanceurs d'environnement (établi : scripts seulement) |
| `GUI` | `stamp.exe`, `stampapp.dll`, convertisseurs `*fic.exe`/`fic*.exe`, DeltaMesh, `dk_converters`, `renderer` | 49 | interface de pré/post-traitement emboutissage, modules matrice/addendum |
| `IOlib` | `iolibstamp.exe/.dll` + couche de données | 6 | import/export de projet et résultats |
| `MatWizard` | `esimat-wizard.exe` (+ classeur `.xlsm`, PDF) | 5 (runtimes Intel/VC) | ajustement de lois matériau (présumé, d'après le nom) |
| `Optimizer` | `LaunchOptimizer_x64.exe`, `Optimizer.bat`, convertisseurs `fic*` | 5 | pilote d'optimisation (présumé) |
| `Solver` | `bin\` (solveur, ERF, HDF5, Python), `mpirt\`, `python38\`, `CSMPy38\`, `data\` | 91 + 20 en sous-dossiers `lib*` | exécution de la simulation |
| `Common` | Documentation, Examples, Messages, Templates, Toolbars, `Stamp2G.cfg`, Public_Mat/Macros/Roll | — | ressources partagées (établi : aucun binaire au premier niveau) |
| `SolverManager` | `solvermanager.exe` (+ `.cfg`, services VBS) | — | gestion des lancements de calcul (présumé, d'après le nom) |

## Solver (groupe clé)

Les bibliothèques de calcul existent en variantes `_dp` (double précision) et `_sp` (simple précision), et en doublons `libcsm_1_*` de profil identique à `libcsm_*` (mêmes tailles et exports : établi).

| DLL | Rôle présumé | Source |
|---|---|---|
| `libcsm_core_dp.dll` / `_sp` (≈ 147 Mo) | cœur du solveur : 24 167 exports de style Fortran (éléments, conditions limites, champs) | `[libcsm_core_dp.dll:export/ACOUS_BC_ELEM_F]`, `[libcsm_core_dp.dll:export/ACCEL4]` |
| `libcsm_plugin_dp.dll` | adaptateur du cœur au framework solveur (fabrique `createSolver`) | `[libcsm_plugin_dp.dll:export/createSolver]`, `[libcsm_plugin_dp.dll:rtti/SMXSolver]` |
| `SolverFramework.dll` | pilote d'exécution (driver, MPI, lecture XML Xerces) | `[SolverFramework.dll:export/?Execute@Driver@@QEAAHPEAVMPIManager@@@Z]` |
| `libcsm_metal_dp.dll` | lois de comportement métal (présumé), via le parseur de modèles `epcparser.dll` | `[libcsm_metal_dp.dll:export/CMETAL_GETHV]`, `[epcparser.dll:rtti/MMAT]` |
| `libcsm_ioinv_dp.dll` | lecture du modèle d'entrée (conditions limites, flexion, serre-flan) | `[libcsm_ioinv_dp.dll:export/CIOINV_GETMESH]`, `[libcsm_ioinv_dp.dll:rtti/BCBlock]` |
| `libstamp\libcsm_iosl_dp.dll` | E/S par domaine (variantes `libstamp`, `libcomposite`, `libvps`) | `[libcsm_iosl_dp.dll:export/CIOSL_COUNTMESH]` |
| `libuser\libcsm_user_dp.dll` | points d'entrée pour matériaux utilisateur | `[libcsm_user_dp.dll:export/IMP_USRMAT180_SLV]` |
| `libepy38\libcsm_epy_dp.dll` | évaluateur d'expressions Python 3.8 | `[libcsm_epy_dp.dll:export/EPY_EVALUATOR_CREATE]` |
| `libcsm_erf_dp.dll`, `erf_*` | écriture des résultats ERF sur HDF5 (présumé) | `[libcsm_erf_dp.dll:export/CERF_CREATE_EXTLINKS]`, `[erf_cpp_dp.dll:export/?Accept@ErfBlockBase@@UEAA?AW4_ErfErrorCode@@AEAVErfBaseVisitor@@@Z]` |
| `libcsm_sdm_dp.dll`, `SimulationDataModel.dll`, `CATGEN.dll` | modèle de données de simulation partagé | `[libcsm_sdm_dp.dll:export/FCATGEN_ASSIGN_COMPONENT]`, `[SimulationDataModel.dll:rtti/FieldProfile]` |
| `libcsm_acv_dp.dll` | acoustique / éléments de frontière (présumé) | `[libcsm_acv_dp.dll:export/CACV_BEM_ENTRY]` |
| `libfpm{sp,dp}_{sp,dp}.dll` | méthode de particules (présumé) | `[libfpmdp_dp.dll:export/FPM_GET_SIZE_PARTICLES]` |
| `MEC.dll`, `MECPlugin.dll`, `Ann.dll` | contact / voisinage (présumé) | `[MEC.dll:export/MEC_C_Compute_Distance]`, `[Ann.dll:export/?tri_ann@@YAXPEAJPEAPEAXJ@Z]` |
| `PCReader.dll` | lecture de référentiels de maillage du modèle (présumé) | `[PCReader.dll:rtti/PCReader]`, `[PCReader.dll:rtti/MeshReference]` |
| `FMIPlugin.dll`, `FTireVPSController.dll` | co-simulation FMI / pneumatique (présumé) | `[FMIPlugin.dll:rtti/PluginFmiSolver]`, `[FTireVPSController.dll:export/ftdCalculateForces]` |
| `rayon.dll` (86 Mo) | bibliothèque monolithique liée à Ann/MEC/HDF5 ; rôle non résolu | `[rayon.dll:export/?ALLOCATEMAINZONENAME@@YAPEADXZ]` |
| `libpels.dll` (214 Mo) | BLAS/LAPACK embarqués + couche de licence ; licence non analysée | `[libpels.dll:export/CAXPY]`, `[libpels.dll:export/CBDSQR]` |

Exécutables : `pamcsm.exe`, `pamcsm_dp.exe`, `pamcsm_sp.exe` (solveur), `LaunchSTAMP_Solver-x64.exe` (lanceur), `xmx.exe`, `WinTail.exe` (suivi de log).

## IOlib (groupe clé)

| DLL | Rôle présumé | Source |
|---|---|---|
| `iolibstamp.dll` | API d'import/export de projet et de valeurs de post-traitement | `[iolibstamp.dll:export/?IOLibGetPostValuesCount@@YAHXZ]`, `[iolibstamp.dll:rtti/DStProject]` |
| `stampdm.dll` (10 Mo) | modèle de données emboutissage (nœuds, forces, options de simulation) | `[stampdm.dll:rtti/BlankholderForce@SimOptions@ModelDescription]` |
| `coredm.dll` | modèle de données de base (entités, fichiers, projet) | `[coredm.dll:rtti/_DCoFileType]`, `[coredm.dll:rtti/_DCoEntityType]` |
| `genutl.dll` | utilitaires génériques (tableaux, contexte d'application) | `[genutl.dll:rtti/GuAppContext]` |
| `msghelp.dll` | aide aux messages | `[msghelp.dll:export/?MsgCheckLine@@YA?AW4MSGHLPERR@@PEBDPEAD1@Z]` |

`coredm`, `genutl`, `msghelp` et `stampdm` sont aussi livrés dans `Optimizer` et `GUI` : couche de données commune des outils hors solveur (établi : mêmes noms et mêmes nombres d'exports ; `genutl.dll` diffère en taille entre IOlib et GUI/Optimizer). `GUI\iolibstamp_erf.dll` s'appuie sur `erfiolib.dll` (classes `ERFBlock`, `ERFCollector`) : passerelle projet vers résultats ERF `[iolibstamp_erf.dll:rtti/DStProject]`, `[erfiolib.dll:rtti/ERFCollector]`.

## GUI (modules notables)

`stampapp.dll` (23 Mo, 1219 classes RTTI, fenêtres MFC `StChildFrame`) orchestre `deltamesh.dll`, `dieaddendum.dll` (addendum d'outil), `diemorphing.dll`, `dietrimming.dll`, `blankopt.dll` (optimisation de flan), `tubehydro.dll` (hydroformage de tubes). L'affichage repose sur `core.dll`, `graphics.dll`, `Nucleus.dll` (OpenGL). `damodeler*.dll` et `libdeltamesh*.dll` portent la modélisation et le maillage surfacique. `OneStep.dll` expose `osinit`/`osmain` (emboutissage inverse : présumé). Les `*fic.exe` / `fic*.exe` (`ficpam`, `ficnas`, `ficigs`...) sont des convertisseurs de format (présumé, d'après les noms). Sources : `[stampapp.dll:export/?ActivateFrame@StChildFrame@@MEAAXH@Z]`, `[blankopt.dll:rtti/BoAddendumOptimiser]`, `[tubehydro.dll:export/?ActionTool@ThToolMovePlane@@UEAAHIH@Z]`, `[OneStep.dll:export/osmain]`.

## Bibliothèques tierces observées

- Runtimes Intel Fortran/OpenMP (distincts de MKL) : `libifcoremd`, `libmmd`, `svml_dispmd`, `libiomp5md` ; MatWizard embarque les mêmes runtimes. Intel MKL (`mkl_core`, `mkl_avx2`, `mkl_avx512`, `mkl_def`, `mkl_rt`…) est présent dans `Solver\python38\DLLs` (pile Python embarquée, hors périmètre profilé) ; aucun `mkl_*` directement dans `Solver\bin` (vérifié : 0 fichier).
- MPI : Intel MPI (`Solver\mpirt\impi\2018.3` et `2019.9`, `impi.dll`, `mpiexec`, `libfabric.dll`) ; `libpcmpi64.dll` (HP/Platform MPI) dans GUI `[libpcmpi64.dll:export/HPMPIHP_Comm_id]`.
- HDF5 : `hdf5.dll`, `hdf5_cpp`, `hdf5_hl` (Solver) et `hdf5dll.dll` (GUI), avec `szip`, `szlibdll`, `zlib1`, `aec`.
- Datakit : `GUI\dk_converters\dtk_cad2iges.exe` + `dtkConfig.dtk` ; aucune DLL `dtk_*` visible, donc présence sous forme d'exécutable seulement.
- Autres : Python 3.8, OpenSSL 1.1 (`libcrypto-1_1-x64`, `libssl-1_1-x64`), Xerces-C 3.1 (importé par `SolverFramework`), hwloc, pugixml (FMI), MFC 10 et BCGControlBar (`bcgcb551.dll`), Pixie/RenderMan (`renderer\bin\ri.dll`, `rndr.exe`).
- Licence : `esidistutl.dll`, `libhwid64.dll`, `libcsm_els.dll` : simplement nommés, non analysés (hors périmètre).

## Esquisse de dépendances (imports observés)

```
GUI : stampapp -> deltamesh, dieaddendum, diemorphing, blankopt, tubehydro, igesimport
        -> core / graphics / uicontrol -> coredm, stampdm -> genutl -> msghelp
IOlib, Optimizer : coredm, stampdm, genutl, msghelp   (aucun import vers Solver)
GUI/IOlib -> ERF / HDF5 : iolibstamp_erf -> erfiolib -> hdf5dll

Solver : libcsm_plugin -> libcsm_core -> impi, libiomp5md, libifcoremd, esidistutl
         libcsm_plugin -> SolverFramework -> SimulationDataModel/Util, Xerces, impi
         libcsm_metal, libcsm_parser -> epcparser
         libcsm_ioinv, libstamp\libcsm_iosl, libuser -> libcsm_core
         libcsm_erf -> erf_dp -> hdf5 ;  libcsm_epy -> python38
```

Établi : ces imports (dumpbin /dependents) pour les DLL ; GUI et Solver sont deux piles distinctes qui ne communiquent qu'au travers de fichiers (aucun import croisé observé). Présumé : `pamcsm*.exe` en tête de la chaîne solveur (dépendances des EXE non extraites par ce script).
