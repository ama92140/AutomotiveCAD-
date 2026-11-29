# AutoForm AFplus R12F : carte des modules (triage statique)

Livrable de la tâche 2 du projet d'analyse inverse AutoForm. Cette carte sert de base aux tâches suivantes (trace dynamique, décompilation, format `.af`).

**Cadre légal.** Cartographie de mécanismes à des fins d'interopérabilité et d'apprentissage. Aucun code propriétaire n'est copié ; seuls des noms publics (exports, noms de classes RTTI) servent de preuves. L'installation (`C:\Program Files\AutoForm\AFplus\R12F\bin`) n'a été lue qu'en lecture seule.

## 1. Méthode et conventions

- Outil : `dumpbin /exports` et `dumpbin /dependents` (MSVC 14.44, Hostx64), piloté par `tools/re/extract_pe_metadata.ps1`. Pas de PDB.
- Indice RTTI : balayage binaire des descripteurs de type MSVC (`.?AV` classe, `.?AU` struct). Presque toutes les DLL en contiennent (445 des 469 DLL profilées en contiennent), donc les noms de classes sont un signal sémantique fiable.
- Périmètre : 512 DLL dans `bin`, dont 469 profilées et 43 tierces non profilées (section 8). 27 `.exe` (section 7).
- Couche = préfixe de nom (`Business_`/`AFMBusiness_`, `Presentation_`, `Persistence_`, `Service_`/`AFMService_`, `Application_`).
- **Format des preuves** `[SOURCE_ID]` :
  - `[{dll}:export/{nom}]` : nom exporté, sous sa forme décorée (parfois tronquée après un `@@` pour la lisibilité).
  - `[{dll}:rtti/{Classe}]` : classe trouvée dans les descripteurs RTTI.
  - `[{dll}:import/{dll_cible}]` : dépendance d'import (extension de la convention, utilisée surtout pour le graphe de dépendances).
  - Le suffixe `.dll` est omis dans les identifiants.
- Les rôles sont des **hypothèses** déduites des noms ; aucune n'est confirmée par exécution à ce stade.

## 2. Vue d'ensemble des 4 couches

| Couche | DLL | Taille cumulée | Rôle présumé | Preuve de référence |
|---|---|---|---|---|
| Business | 236 (228 `Business_` + 8 `AFMBusiness_`) | ~415 Mo | Métier : géométrie, topologie, définition de procédé/outillage, simulation incrémentale et OneStep, évaluation, trim, springback, QuickLink, Sigma | [Business_IncSimulationSolver:export/?canItBeComputed@IncSimulationSolver@AutoForm@@], [Business_ProcessDefinition:export/??8BinderColumn@AutoForm@@] |
| Presentation | 137 | ~256 Mo | IHM Qt + moteur d'affichage 3D (HOOPS), presenters/view-models par domaine | [Presentation_Actions:rtti/QAction], [Presentation_HoopsScene:export/?CameraChangedEvent@OperatorView@AutoForm@@] |
| Persistence | 31 | ~28 Mo | Accès aux fichiers/données : DAO, couche HDF5 (`AFH`), conteneur `.afz`, E/S de configuration | [Persistence_AfFileIO:export/?checkSavePossible@AfFileIO@AutoForm@@] |
| Service | 36 (7 `Service_` + 29 `AFMService_`) | ~36 Mo | Infrastructure transverse : identifiants, signaux, journalisation, math, archivage, commandes, calcul distribué | [AFMService_Signals:export/??RInvoker@Private@Signals@@QEBAXPEBX@Z] |
| Application | 5 | ~11 Mo | Coque applicative des exe (fenêtre principale, designer, rapports) | [Application_ApplicationFramework:export/?acceptMimeData@MainWindowView@AutoForm@@] |

Les 24 DLL restantes (`Other`, ~133 Mo) sont des noyaux de calcul ou des bibliothèques natives non AutoForm : sections 7 et 8. Les tailles sont arrondies à partir du CSV d'extraction (non versionné, régénérable par le script).

## 3. Couche Service (36 DLL, infrastructure)

Couche la plus basse : importée par toutes les autres (section 9).

| DLL | Rôle présumé | Preuve |
|---|---|---|
| AFMService_GeneralServices | Utilitaires généraux, nommage d'entités | [AFMService_GeneralServices:export/??6AutoForm@@YAAEAV?$basic_ostream@DU?$char_traits@D@std@@@std@@AEAV12@AEBVCountingNameCreator@0@@Z] |
| AFMService_Identifier | Identifiants d'objets ; DLL la plus importée (222 dependants) | [AFMService_Identifier:export/??5AutoForm@@YAAEAVPersistenceArchiver@0@AEAV10@AEAVIdentifier@0@@Z] |
| AFMService_PersistenceArchiver | Sérialisation binaire (opérateurs `<<`/`>>`) | [AFMService_PersistenceArchiver:export/??5AutoForm@@YAAEAVPersistenceArchiver@0@AEAV10@AEAD@Z] |
| AFMService_Signals | Signaux/slots maison | [AFMService_Signals:export/??RInvoker@Private@Signals@@QEBAXPEBX@Z] |
| AFMService_CommandPattern | Gestionnaire de commandes (macros) | [AFMService_CommandPattern:export/?abortExecution@ThreadedMacroCommand@AutoForm@@QEAAXXZ] |
| AFMService_ApplyFramework | Graphe de modules « Apply » (propagation de mises à jour) | [AFMService_ApplyFramework:export/?addFork@ApplyGraph@AutoForm@@SAXV?$shared_ptr@VApplyModule@AutoForm@@@std@@0@Z] |
| AFMService_ConfigurationFramework | Gestion de la configuration | [AFMService_ConfigurationFramework:export/?addConfigurationObject@ConfigurationManager@AutoForm@@QEAAXV?$shared_ptr@VConfigurationObject@AutoForm@@@std@@AEBV?$basic_string@DU?$char_traits@D@std@@V?$allocator@D@2@@4@@Z] |
| AFMService_Math, AFMService_MathTypes | Matrices/vecteurs, type `halff` | [AFMService_Math:export/??$?5M$01@AutoForm@@YAAEAV?$basic_istream@DU?$char_traits@D@std@@@std@@AEAV12@AEAV?$Vector@M$01@0@@Z], [AFMService_MathTypes:export/??6@YAAEAV?$basic_ostream@DU?$char_traits@D@std@@@std@@AEAV01@Vhalff@@@Z] |
| AFMService_StatisticalServices | Statistiques (histogrammes, Sigma) | [AFMService_StatisticalServices:rtti/StatisticalCalculator] |
| AFMService_Afz_Shared | API C du conteneur `.afz` | [AFMService_Afz_Shared:export/afzAddSimObject], [AFMService_Afz_Shared:export/afzAbortWriter] |
| AFMService_FileHandling, AFMService_PathConfiguration | Fichiers et chemins | [AFMService_FileHandling:export/??8FileName@AutoForm@@QEBA_NAEBV01@@Z], [AFMService_PathConfiguration:export/?ACCESS_RIGHT_READ@PathConfiguration@AutoForm@@0IB] |
| AFMService_Multitasking, AFMService_Synchronization | Threads, workers, semaphores | [AFMService_Multitasking:export/?abortRun@Worker@Tasks@AutoForm@@MEAAXXZ], [AFMService_Synchronization:export/?acquire@Semaphore@synchronization@AutoForm@@QEAAXXZ] |
| AFMService_ComputingBase, Service_Computing | Jobs de calcul, sockets d'écoute, verrous | [AFMService_ComputingBase:export/?accept@ListenSocket@Computing@AutoForm@@QEAA_KXZ], [Service_Computing:export/?addJob@RunningJob@Computing@AutoForm@@AEAAXXZ] |
| Service_RequestHandling, Service_RequestHandlingBase, Service_CommunicationXml | Protocole de requêtes entre processus (XML, ZeroMQ) | [Service_RequestHandlingBase:export/?addSchema@RequestXmlHelper@AutoForm@@QEAAXAEBVAbstractRequestSchema@2@@Z], [Service_CommunicationXml:rtti/CxBuffer], [Service_RequestHandling:import/libzmq-v143-mt-4_3_5] |
| AFMService_Logging, AFMService_ExceptionHandling, Service_Profiling | Journaux (log4cxx), exceptions, profilage | [AFMService_Logging:import/log4cxx], [AFMService_ExceptionHandling:rtti/AfAppException], [Service_Profiling:export/?beginBlock@?$BlockProfiler@VTimeProfiler@profiling@AutoForm@@@profiling@AutoForm@@QEAAXAEBV?$basic_string@DU?$char_traits@D@std@@V?$allocator@D@2@@std@@@Z] |
| AFMService_Translator, AFMService_UnicodeTools, Service_HelpHandling | i18n, Unicode, aide | [AFMService_Translator:export/?arg@ArgString@AutoForm@@QEAA?AV12@AEBV?$basic_string@DU?$char_traits@D@std@@V?$allocator@D@2@@std@@@Z], [AFMService_UnicodeTools:export/?get_codepoint_length@UnicodeTools@AutoForm@@SA_KPEBE@Z], [Service_HelpHandling:export/?composeUrl@HelpDisplayer@AutoForm@@AEBA?AVQString@@AEBV3@@Z] |
| Service_Versioning, AFMService_VersionControl | Version/build, type de produit | [Service_Versioning:export/?getBuildDate@VersionControl@@QEBA?AV?$basic_string@DU?$char_traits@D@std@@V?$allocator@D@2@@std@@XZ], [AFMService_VersionControl:export/?fullStrToProductType@BuildInformation@AutoForm@@SA?AW4ProductType@12@AEBV?$basic_string@DU?$char_traits@D@std@@V?$allocator@D@2@@std@@@Z] |
| Autres : Parameterization, DependencyManagement, HighLevelServices, Query, System, ApplicationUtility, InformationTheory, ApplyFrameworkInterfaces | Paramètres dynamiques, dépendances, groupes, requêtes d'objets, ligne de commande, algorithmes (Hongrois) | [AFMService_DependencyManagement:export/??8NumberBasedDependencyContextIdentifier@AutoForm@@UEBA_NAEBVDependencyContextIdentifier@1@@Z], [AFMService_Query:rtti/QueryBase], [AFMService_System:export/?addDocumentedFlag@CommandLineParser@AutoForm@@QEAAXAEBV?$basic_string@DU?$char_traits@D@std@@V?$allocator@D@2@@std@@0@Z], [AFMService_InformationTheory:export/?Solve@HungarianAlgorithm@@QEAANAEAV?$vector@V?$vector@NV?$allocator@N@std@@@std@@V?$allocator@V?$vector@NV?$allocator@N@std@@@std@@@2@@std@@AEAV?$vector@HV?$allocator@H@std@@@3@@Z] |

## 4. Couche Persistence (31 DLL)

Cette couche cache le stockage derrière des fabriques de DAO. Trois strates se distinguent.

**Strate 1 : accès générique (ports DAO).** Le registre `DataAccessPort` fabrique des DAO selon la source de données.

| DLL | Rôle présumé | Preuve |
|---|---|---|
| Persistence_DataAccessPort | Registre de fabriques DAO (`getDAOFactory<...>`) | [Persistence_DataAccessPort:rtti/DataAccessPortType], [Persistence_DataAccessPort:export/?add@?$Registry@VDataAccessPortType@AutoForm@@@DataAccessPort@AutoForm@@] |
| Persistence_DataAccessInterface | Interfaces `ArrayDAO`/`VectorDAO` | [Persistence_DataAccessInterface:rtti/ArrayDAO], [Persistence_DataAccessInterface:export/??$create@E@ArrayDAO@AutoForm@@] |
| Persistence_DesignerDataAccessInterface | Port DAO « Designer » | [Persistence_DesignerDataAccessInterface:rtti/DAOException], [Persistence_DesignerDataAccessInterface:export/??$getDAOFactory@VDesignerDAOFactory@AutoForm@@] |
| Persistence_MetaDataAccessInterface | Port DAO métadonnées | [Persistence_MetaDataAccessInterface:export/??$getDAOFactory@VMetaDataDAOFactory@AutoForm@@] |
| Persistence_SolverInteractionDataAccessInterface | Port DAO interaction solveur | [Persistence_SolverInteractionDataAccessInterface:export/??$getDAOFactory@VSolverInteractionDAOFactory@AutoForm@@] |
| Persistence_IncrementalDataAccessInterface | Port DAO résultats incrémentaux | [Persistence_IncrementalDataAccessInterface:rtti/ComputationLogDAO] |

**Strate 2 : implémentations sur HDF5 (préfixe `AFH`).** HDF5 est une hypothèse tirée des noms `AFH5P...`.

| DLL | Rôle présumé | Preuve |
|---|---|---|
| Persistence_AfhFile | Couche bas niveau fichier (575 exports) | [Persistence_AfhFile:export/AFHCreateModel], [Persistence_AfhFile:export/AFH5Pset_fapl_DRV] |
| Persistence_AFHDataAccess, Persistence_AFHDataAccessImplementation | DAO (tableaux, blobs) | [Persistence_AFHDataAccess:rtti/AFHArrayDAO], [Persistence_AFHDataAccessImplementation:export/??$add@VAFHDataAccessPortType@AutoForm@@] |
| Persistence_AFHDesignerDataAccess | DAO « Designer » | [Persistence_AFHDesignerDataAccess:export/?getArrayDAO@AFHDesignerDAOFactory@AutoForm@@] |
| Persistence_AFHMetaDataAccess | DAO métadonnées | [Persistence_AFHMetaDataAccess:export/?getMetaDataDAO@AFHMetaDataDAOFactory@AutoForm@@] |
| Persistence_AFHReportDataAccess | DAO rapports | [Persistence_AFHReportDataAccess:export/?createGroup@AFHReportBaseDAO@AutoForm@@] |
| Persistence_AFHSolverInteractionDataAccess | DAO interaction solveur (`DesignSetup`) | [Persistence_AFHSolverInteractionDataAccess:export/?createStringRepresentation@AFHDesignSetupDAO@AutoForm@@] |
| Persistence_AfhIncremental, Persistence_AfhSigma | Hash et données incrémentales/Sigma | [Persistence_AfhIncremental:export/AFHLHashCompute], [Persistence_AfhSigma:export/AFHLcopySigmaSimulationData] |

**Strate 3 : fichiers et résultats.**

| DLL | Rôle présumé | Preuve |
|---|---|---|
| Persistence_AfFileIO | Ouverture/sauvegarde des fichiers de design (autosave, mode d'écriture) | [Persistence_AfFileIO:export/?checkSavePossible@AfFileIO@AutoForm@@], [Persistence_AfFileIO:export/?constructAutosaveFileName@AfFileIO@AutoForm@@], [Persistence_AfFileIO:import/Service_Versioning] |
| Persistence_CoreIo, Persistence_CoreIoFactory, Persistence_CoreIoUtilities | Lecture des résultats de simulation (courbes, maillages) | [Persistence_CoreIoFactory:export/?createLoader@CoreIoFactory@CoreIo@@], [Persistence_CoreIo:rtti/CurveBuilderInterface], [Persistence_CoreIoUtilities:rtti/StepIterator] |
| Persistence_AfzAdapter, Persistence_AfzFilesAccess | Adaptateur vers le conteneur `.afz` | [Persistence_AfzAdapter:rtti/AfzCurveLocator], [Persistence_AfzFilesAccess:export/?initializeAfzLibrary@AfzFilesAccess@@] |
| Persistence_DaoAdapter, Persistence_RestartAdapter | Adaptateur DAO et reprise de calcul | [Persistence_DaoAdapter:rtti/DaoCurveLocator], [Persistence_RestartAdapter:export/?load@RestartLoader@CoreIo@@] |
| Persistence_DataTransferObjects | Objets de transfert (ex. ligne de flan) | [Persistence_DataTransferObjects:export/??5RawStream@AutoForm@@QEAAAEAV01@AEAD@Z] |
| Persistence_GeometryDataIO/Interface, Persistence_ProcessDefinitionDataIO/Interface | E/S XML des profils (drawbead, addendum) | [Persistence_GeometryDataIO:export/?chk4Xml@DrawbeadProfileIO@AutoForm@@], [Persistence_GeometryDataInterface:rtti/AddendumProfileDataInterface], [Persistence_ProcessDefinitionDataIO:export/?chk4Xml@DrawbeadForcesDataIO@AutoForm@@], [Persistence_ProcessDefinitionDataInterface:rtti/DrawbeadForcesDataInterface] |
| Persistence_SimFileOS | Fichiers du solveur OneStep, chiffrement de flux | [Persistence_SimFileOS:export/?encryptStream@@YAHPEBDPEBEPEAPEADPEAI@Z], [Persistence_SimFileOS:export/?freeResults@OSResults@AutoForm@@AEAA_NXZ] |
| Persistence_FileInteraction, Persistence_SkinBaseName | Fichiers Production Assistant ; noms de « skins » de résultats | [Persistence_FileInteraction:export/?existsConfiguration@AFPAFileInteraction@ProductionAssistant@AutoForm@@QEBA_NXZ], [Persistence_SkinBaseName:export/?ADVANCED_FORMABILITY@SkinBaseName@AutoForm@@2V?$basic_string@DU?$char_traits@D@std@@V?$allocator@D@2@@std@@B] |

**Cible pour la tâche `.af`** : `Persistence_AfFileIO` (point d'entrée), `Persistence_AfhFile` et `Persistence_AFHDataAccess*`. `Business_Design` importe `Persistence_AfFileIO` et `Persistence_DataAccessInterface` : [Business_Design:import/Persistence_AfFileIO], [Business_Design:import/Persistence_DataAccessInterface].

## 5. Couche Business (236 DLL, regroupées par domaine)

Convention de découpage observée : pour un domaine `X`, `Business_X` porte l'implémentation, `Business_XInterface` (~530-600 Ko, peu d'exports) ne porte que des interfaces, et `Business_XToQuickLinkAdapter` l'échange de données.

| Domaine | DLL représentatives | Rôle présumé | Preuve |
|---|---|---|---|
| Noyau géométrique (AFM) | AFMBusiness_BaseGeometry (7,7 Mo, 9134 exports), AFMBusiness_CadAlgorithm, Business_AFMBaseTopoOperators (26,9 Mo, 17409 exports), Business_AFMBaseMathematics, Business_AFMBaseTopology, AFMBusiness_Skin | Noyau B-rep / NURBS / opérateurs topologiques ; briques clés pour toute réimplémentation | [Business_AFMBaseTopology:rtti/AFMBsBaseUnknown], [Business_AFMBaseTopoOperatorsImplItf:rtti/AFMBsBlendOperatorImplItf], [AFMBusiness_CadAlgorithm:rtti/ApSew], [AFMBusiness_BaseGeometry:export/?TSS0@?1??getDirectionEps@?$CoordinateSystem@M$01@AutoForm@@SAMXZ@4HA] |
| Définition de procédé | Business_ProcessDefinition (19 Mo), Business_ProcessLayout (13 Mo), Business_SharedProcessDefinition, Business_DesignDefinition, Business_GeometryDefinition (+Base/Modules), Business_QGGeometryDefinition | Gamme d'emboutissage : opérations, binders, outils, drawbeads | [Business_ProcessDefinition:export/??8BinderColumn@AutoForm@@QEBA_NAEBV01@@Z], [Business_ProcessDefinitionToQuickLinkAdapter:export/?addCuttingTools@ToolExport@AutoForm@@], [Business_GeometryDefinition:export/?addAdditionalBinder@DrawGeomSet@AutoForm@@UEAA?AV?$shared_ptr@VBinder] |
| Design / pièce | Business_Design, Business_Design4PLP, Business_DesignInterface, Business_DesignStatus, Business_DesignSetup, Business_PartDefinition, Business_MultiBlankDesign | Document de design (versions, états) | [Business_Design:export/?adaptDesignContentToCurrentVersion@Design@AutoForm@@UEAA_NXZ], [Business_Design4PLP:rtti/Design4PLP], [Business_DesignInterface:rtti/DesignInterface] |
| Flan et matière | Business_Blank, Business_Nesting, Business_MaterialDefinition, Business_MaterialZone, Business_MaterialLine, Business_TriboForm | Flan, imbrication, loi matériau, tribologie | [Business_Blank:export/??8BlankNestOnPlateSettings@AutoForm@@QEAA_NAEBV01@@Z], [Business_Nesting:export/??8Config@Nesting@AutoForm@@QEBA_NAEBV012@@Z], [Business_TriboForm:export/?getDefaultSheetRoughness@TriboFormData@AutoForm@@QEBA_NAEAN@Z] |
| Simulation incrémentale | Business_IncSimulation, Business_IncSimulationSolver, Business_IncSimulationSolverSetup, Business_IncSolver, Business_IncSolverAF500, Business_IncResultsAF500, Business_IncEngine | Orchestration et paramétrage du solveur incrémental (AF500 = format solveur présumé) | [Business_IncSimulationSolver:export/?canItBeComputed@IncSimulationSolver@AutoForm@@QEBA_NXZ], [Business_IncSolverAF500:export/?addAssemblyClampMode@AF501Operation@AF500@AutoForm@@], [Business_IncResultsAF500:rtti/AF500Drawbead] |
| OneStep | Business_OneStepSimulation, Business_OneStepSolver, Business_OSSolver | Solveur inverse (une étape) | [Business_OneStepSolver:export/?addControlParameter@OneStepInput@AutoForm@@QEAAXPEAVOneStepControlPar], [Business_OSSolver:rtti/OSMaterial] |
| Évaluation / résultats | Business_EvaluationCommon, Business_SharedEvaluationStage, Business_SimulationResult, Business_ResultVariables, Business_SharedResults, Business_CompareResults | Variables de résultat, étages d'évaluation, comparaison | [Business_SimulationResult:export/?addChangedSimulationStepIndex@IncSimulationResultModification@AutoForm@@], [Business_ResultVariables:export/??AResVarCollectionBase@AutoForm@@QEAAPEAVResultVariableBase@1@], [Business_CompareResults:rtti/CompareModePolyLineMapper] |
| Formabilité / trim / springback | Business_Forming, Business_Formcheck, Business_SharedFormcheck, Business_TrimDefinition, Business_TrimAnalysis, Business_TrimCheck, Business_SpringbackAnalysis, Business_Wrinkles, Business_EdgeCrack, Business_SkidLine, Business_FeatureDetection | Faisabilité, détourage, retour élastique, plis, fissures | [Business_Forming:export/?abortApply@FormModule@AutoForm@@UEAAXXZ], [Business_TrimCheck:export/?AddCommandToList@TrimCheckModule@AutoForm@@UEAAXV?$shared_ptr@VComman], [Business_SpringbackAnalysis:export/?addLBFZoneAtPos@SpringbackSimUnitUserInputData@AutoForm@@UEAAXV?$shared_ptr@VSpringb], [Business_SkidLine:export/??8SkidLineDetectionProperties@AutoForm@@QEBA_NAEBV01@@Z] |
| Compensation | Business_AutoCompensationLoop (+PortRequestHandling, +RequestHandling), Business_CloneForCompensation, Business_SharedCloneForSpringbackCompensation | Boucle de compensation automatique du retour élastique | [Business_CloneForCompensation:export/?activateGeometries@ElasticToolDeflectionCompensationCreator@AutoForm@@], [Business_AutoCompensationLoopRequestHandling:export/?abortWaitingQueuedJob@RunAutoCompensationLoopRequestHandler@AutoForm@@] |
| Addendum / surfaces de matrice | Business_Addendum, Business_DieFaceAlgorithm, Business_Surface, Business_QGAlgorithm, Business_TubeAlgorithm, Business_FlangeDeveloper | Génération d'addendum et de faces de matrice (intérêt direct pour la carrosserie) | [Business_Addendum:export/?initLocal@AddendumSetCutTemplateCmd@AutoForm@@], [Business_DieFaceAlgorithm:export/??8FormRestrikeProfile@AutoForm@@QEBA_NAEBV01@@Z], [Business_FlangeDeveloper:export/?abort@FlangeDeveloperForGeometryModule@AutoForm@@QEAAXXZ] |
| Échange de données (QuickLink / export) | AFMBusiness_QuickLinkPersistence (10 Mo), Business_QuickLinkExport/Import/DataExchange, Business_Export, Business_Import, Business_ImportASM, Business_RobotPathImport | Import/export CAO, glTF, chemins robot ; format d'échange « QuickLink » | [Business_Export:export/?addIndicesToGltfModel@ExportGLTF@AutoForm@@], [Business_QuickLinkExport:rtti/AdditionalGeometry], [Business_ImportASM:export/?addMeshWithPatchesToBody@ImportASM@AutoForm@@], [Business_RobotPathImport:export/?checkProperties@RobotPathConversionData@AutoForm@@UEAA_NXZ] |
| Sigma (variation, robustesse) | Business_Sigma (12,8 Mo, 8 exports), Business_SigmaAlgorithms, Business_SigmaSetup, Business_SigmaCommon, Business_SigmaConnector | Analyse statistique et modèles de substitution | [Business_Sigma:export/?getSigmaRequestSchema@SigmaRequestHandlerFactory@AFSigma@AutoForm@@SA], [Business_SigmaAlgorithms:export/??RMixer@InitializedSurrogateModelMixer@AutoForm@@QEBAXAEBV?$vector@NV] |
| Jobs et workflow | Business_JobRunner, Business_JobStatus, Business_WorkflowHandling, Business_SolverRequestHandling, Business_TrimRequestHandling | Lancement/suivi de jobs, workflows | [Business_JobRunner:export/?addHelper@JobRunSettings@AutoForm@@QEAAXAEBVHostConfiguration@2@I@Z], [Business_WorkflowHandling:export/?beginActivities@WorkFlowTask@AutoForm@@QEBA?AV?$_List_const_iterator@], [Business_SolverRequestHandling:export/?abortWaitingQueuedJob@RunSimulationRequestHandler@AutoForm@@CAXPEAVRe] |
| Divers | Business_Encryption, Business_UsageIntelligence, Business_ExcelHandling, Business_ReportClient, Business_ReportTree | Chiffrement AES, télémétrie de licence, Excel, rapports | [Business_Encryption:export/?aes_decrypt@Encryption@AutoForm@@SA_NAEBV?$basic_string@DU?$char_trai], [Business_UsageIntelligence:rtti/LicenseLogging], [Business_ExcelHandling:rtti/IPropertyBag], [Business_ReportTree:rtti/CxEntity] |

Certains exports sont cités tronqués (extrait lisible du nom décoré). La liste complète est dans le CSV régénérable par le script.

## 6. Couche Presentation (137 DLL) et Application (5 DLL)

Architecture présumée MVP/MVC : chaque domaine a un `*Generator` ou `*UI` (presenters et vues Qt), un `*ViewModel` (arbre de `DisplayItem`) et un `*ViewModelInterface`. L'affichage 3D passe par HOOPS.

| Groupe | DLL représentatives | Rôle présumé | Preuve |
|---|---|---|---|
| Widgets Qt maison | Presentation_AFWidgets (5,8 Mo), Presentation_Widgets, Presentation_Actions, Presentation_UITools, Presentation_Common | Boîte à outils d'IHM (`AFButton`, `AFComboBox`...) | [Presentation_Actions:rtti/QAction], [Presentation_Widgets:rtti/QAbstractButton], [Presentation_AFDesignerRibbon:rtti/AFComboBox] |
| Moteur 3D (HOOPS) | Presentation_HoopsScene, HoopsBridge, HoopsExt, HoopsPlot, HoopsUtility, HoopsWrapper, DrawingEngine, DrawEngineView, DrawArea | Scène 3D, caméra, sélection, plots 2D | [Presentation_HoopsScene:export/?CameraChangedEvent@OperatorView@AutoForm@@UEAAHPEAVHBaseView@@@Z], [Presentation_HoopsPlot:export/?AddDataSet@AfHVarPlot2D@AutoForm@@QEAAHHPEBVHPoint@@], [Presentation_HoopsUtility:rtti/AfHSelectionSet], [Presentation_DrawArea:rtti/navlib_error_category] (souris 3D) |
| View-models (arbre d'items d'affichage) | Presentation_ViewModelGeneric (6 Mo), DieFaceViewModel, FormingViewModel, ProcessDefinitionViewModel, EvaluationViewModel, SharedViewModelInterface | Modèle d'affichage découplé de la scène | [Presentation_DieFaceViewModel:rtti/NodeProcessorInterface], [Presentation_FormingViewModelInterface:rtti/DesignDisplayItemInterface], [Presentation_ProcessDefinitionViewModel:export/?acceptTransformFor@ProcessDisplayModelImpl@AutoForm@@UEBA_NV?$shared_ptr] |
| Générateurs / éditeurs par métier | Presentation_ProcessGeneratorUI (13,6 Mo), ModifyGenerator, BlankGenerator, AddendumGenerator, BinderGenerator, FilletGenerator, FormcheckGenerator, SharedEvaluationGenerator, QGGeometryGeneratorUI, PressGenerator, StripConceptGenerator | Assistants de saisie des étapes de procédé | [Presentation_AddendumGenerator:export/?addAddendum@AddendumGroupPresenter@AutoForm@@QEAAXXZ], [Presentation_BinderGenerator:rtti/ActionClick], [Presentation_FilletGenerator:rtti/NodeProcessorInterface], [Presentation_StripConceptGenerator:export/?addStripModule@StripPagePresenter@AutoForm@@QEAAXXZ] |
| Édition géométrique interactive | Presentation_CurveEditor, MarkEditor, GeometryConnectors, GeomConnectorStatelessFunctionality | Édition de courbes, marqueurs, snapping | [Presentation_CurveEditor:rtti/SnapLineFilter], [Presentation_MarkEditor:export/?add@EditableMarkSet@AutoForm@@QEAAXAEBVIdentifier@2@@Z] |
| Rapports et Office | Presentation_Reporter, PowerPointReport, ExcelReport, MSOffice/MSOSource/MSOInterface | Rapports PowerPoint/Excel | [Presentation_PowerPointReport:export/?addSlide@RgPptDocument@@AEAAXVQString@@PEAVRgSlide@@@Z], [Presentation_ExcelReport:export/?buildExcelDocument@RgXlsDocument@@QEAA?AW4Error@RgDocumentPlugin@@], [Presentation_Document:rtti/CxEntity] |
| Ribbon, préférences, divers | Presentation_Ribbon, Préférences, Configuration, WorkflowSidebar, Resources (11 Mo) | Navigation, réglages, icônes | [Presentation_Ribbon:export/??8RibbonState@AutoForm@@QEBA_NAEBV01@@Z], [Presentation_Preferences:rtti/AddEditHostDialog], [Presentation_Resources:export/?cleanUp@Resources@AutoForm@@SAXXZ] |
| Debug / tests internes | Presentation_DebugMenuContent, DebugMenuUtilities, DrawingEngineDebug, CoreIoDebugUI, ViewModelTest, TestWidgetCollection | Menus de debug inclus dans la distribution | [Presentation_CoreIoDebugUI:rtti/CoreIoDebugDialog], [Presentation_DebugMenuUtilities:rtti/ItemInfoInterface] |
| Application (5 DLL) | Application_ApplicationFramework (3,9 Mo), AFDesignerApplication, ApplicationCommon, ReportManager, AFJobCommon | Fenêtre principale, designer, gestionnaire de rapports, jobs | [Application_ApplicationFramework:export/?acceptMimeData@MainWindowView@AutoForm@@AEBA_NPEBVQMimeData@@@Z], [Application_AFDesignerApplication:export/?addActions@AFDesignerDesignBarItemConfig@AutoForm@@UEAAXPEAVQMenu@@PEAVDesignBarItem@2@@Z], [Application_ReportManager:rtti/FormingReportToProductConnection], [Application_AFJobCommon:export/?abortRun@AssemblyExportThread@AutoForm@@MEAAXXZ] |

## 7. Noyaux de calcul et exécutables

**Noyaux natifs (couche `Other`).** Probablement les cibles les plus intéressantes pour la décompilation ultérieure.

| DLL | Rôle présumé | Preuve |
|---|---|---|
| kernel_io (113 Mo, 306 exports) | Noyau de solveur / E/S (plus gros binaire, sans RTTI) | [kernel_io:export/AddAttribute] |
| libafinc_WIN64, libafmat_WIN64, libafasm_WIN64 | API C du solveur incrémental (`INC_*`), matériaux, assemblage | [libafinc_WIN64:export/INC_Free], [libafmat_WIN64:export/INC_CreateMaterial], [libafasm_WIN64:export/INC_CheckExistenceWaterTightMesh] |
| libces, vastolib, MBA_Trans, tfplugin, libafuser | Maillage 3D, trempe, TriboForm, frottement utilisateur | [libces:export/GenerateMesh3D], [vastolib:export/GenerateMesh3DPart], [MBA_Trans:export/MbtCalcTempering], [tfplugin:export/TriboForm_CheckPackageAvailability], [libafuser:export/af_Friction] |

**Exécutables (27)** : `AFFormingSolver`, `AFOSSolver`, `AFFormingPostSolve`, `AFFormingRGen`, `AFFormingJob`, `AFFormingUI`, `AFQueueServer`, `AFQueueClient`, `AFRemoteService`, `AFJobStarter`, `AFHostInfo`, `afexchange`, `AFPressConverter`, `AFStrip`, `AFToolShopEditor`, `AFEncryption`, `AFMat2Mtb`, `AFGuideLineConverter`, `AFReportMSOffice`, `AFProtectLubrication`, `AFReconnect`, `AFSplash`, `AFProgressWindow`, `AFVersionDumper`, `AFFormingCopy`, `AnimationWriter`, `7za`. Le rôle n'est indiqué que par le nom ; ils ne sont pas profilés (à faire en trace dynamique).

## 8. Bibliothèques tierces (non profilées)

43 DLL exclues : `mkl*` (21), `Qt*` (9), `boost*` (4), `hoops*` (3), `msvcp*` (2), `vcruntime*` (2), `tbb` (1), `xerces` (1). Parmi les 24 `Other`, sont aussi tierces : Ipopt, libssl-3, libxml2, libxslt, libzmq, log4cxx, pmp, pthreadVC2, oncrpc, rply, ruiSDK, runtimes Intel (libifcoremd, libmmd, libguide40), kernel mis à part.

## 9. Graphe de dépendances inter-couches

Nombre de couples (DLL source, DLL cible) où la source importe la cible, extrait de `dumpbin /dependents` (DLL système ignorées).

| Source \ Cible | Service | Persistence | Business | Presentation | Application | Other |
|---|---|---|---|---|---|---|
| Application | 57 | 10 | 86 | 90 | - | - |
| Presentation | 690 | 38 | 850 | 1026 (interne) | 4 | 2 |
| Business | 1438 | 158 | 1464 (interne) | 0 | 0 | 22 |
| Persistence | 59 | 62 (interne) | 3 | 0 | 0 | 1 |
| Service | 116 (interne) | 1 | 0 | 0 | 0 | 3 |

```
Application_*   (coques des exe)
      |
      v
Presentation_*  --> Qt (112 DLL), HOOPS (17 DLL)
      |
      v
Business_*  --------> noyaux natifs libafinc/libafmat/libafasm (5 DLL Business seulement)
      |
      v
Persistence_*  --> couche AFH (HDF5 présumé), .afz
      |
      v
Service_/AFMService_*  --> log4cxx, ZeroMQ
```

Lecture et preuves :

- **Sens unique, sans cycle de couche** : aucune DLL Business, Persistence ou Service n'importe Presentation ; aucun Service n'importe Business.
- **Business dépend de Service** (1438). Les plus importées sont AFMService_Identifier, AFMService_Signals, AFMService_Translator, AFMService_Logging, AFMService_Parameterization (de 172 à 222 dependants) : [Business_Design:import/AFMService_Identifier], [Business_Design:import/AFMService_Signals], [Business_Design:import/AFMService_PersistenceArchiver].
- **Presentation dépend de Business** (850) : les view-models consomment les interfaces métier, p. ex. [Presentation_FormingViewModelInterface:rtti/DesignDisplayItemInterface] côté vue et [Business_DesignInterface:rtti/DesignInterface] côté métier.
- **Business dépend peu de Persistence** (158) : via les ports DAO et AfFileIO, ce qui suggère un format de fichier derrière des interfaces ; à confirmer en tâche `.af` : [Business_Design:import/Persistence_AfFileIO].
- **Persistence dépend de Service** : [Persistence_AfFileIO:import/Service_Versioning], [Persistence_AfFileIO:import/AFMService_Translator].
- **Anomalies de couplage (Persistence vers Business, 3)** : [Persistence_CoreIo:import/AFMBusiness_BaseGeometry], [Persistence_DaoAdapter:import/Business_JobUtilsCommon], [Persistence_DaoAdapter:import/Business_JobUtilsDeprecated]. Anomalie Service vers Persistence : [Service_RequestHandling:import/Persistence_AfhFile].
- **Noyaux de calcul** : seuls 5 Business importent `libaf*` : [Business_IncSimulationSolver:import/libafinc_WIN64], [Business_IncSolverAF500:import/libafmat_WIN64], [Business_AsmResults:import/libafasm_WIN64], [Business_AFTrim:import/libafinc_WIN64], [Business_MetaDataFactory:import/libafmat_WIN64]. Dans l'autre sens : [libafasm_WIN64:import/Persistence_AfhFile]. `kernel_io` n'est importée par aucune DLL profilée : probablement chargée par les exécutables ou dynamiquement ; à vérifier en trace dynamique.
- **Qt** : importe par 112 DLL Presentation, 4 Application, 2 Business, 1 Service ; HOOPS par 17 DLL, dont [Presentation_HoopsScene:import/hoops*], [Presentation_HoopsBridge:import/hoops*] (préfixe `hoops*` : section 8) et [Application_ApplicationFramework].

## 10. Vérification du critère d'acceptation

| Critère | État |
|---|---|
| 4 couches expliquées | Sections 2 à 6 |
| >= 3 DLL nommées, Business | 13 domaines, plus de 60 DLL nommées (section 5) |
| >= 3 DLL nommées, Persistence | 31 DLL nommées (section 4) |
| Chaque rôle cité >= 1 export/RTTI/string | Une preuve `[SOURCE_ID]` par ligne des tableaux (aucune preuve `string/` : pas d'extraction de chaînes) |
| Esquisse de dépendances sourcée | Section 9 |

## 11. Limites et suites

- Rôles déduits des noms/exports, non vérifiés par exécution.
- Pas d'extraction de chaînes (UTF-8/UTF-16) ni de ressources à ce stade.
- Noms RTTI anonymes (`?A0x...`) et templates non décodés.
- Suites : trace dynamique (ouverture d'un `.af`), décompilation ciblée de `Persistence_AfFileIO` / `Persistence_AfhFile`, spécification du format `.af`.
