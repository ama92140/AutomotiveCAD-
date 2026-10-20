# Cahier des charges – AdvancedSurface (réplique fonctionnelle de CATIA V5 Generative Shape Design sur FreeCAD / OpenCASCADE)

Projet : `freecad-automotive/AdvancedSurface` · Usage : personnel (aucune diffusion) · Langues : messages et UI en français, code et commentaires techniques en anglais · Python PEP8 (snake_case), C++ style FreeCAD (CamelCase) · tests pytest.

## 0. Conventions de ce document

**Sources** (format `[SOURCE_ID]`, comme exigé par CLAUDE.md), tous dans `C:\Users\ama92\source\DeveloppementIA\Catia\` :

| ID | Fichier | Contenu |
|---|---|---|
| `[RG]` | `RAPPORT_GSD_COMPLET.md` (+ addendums 1-8) | architecture, table feature→opérateur, pipelines, modèle de données |
| `[RA]` | `RAPPORT_ALGORITHMES.md` | tolérances, solveurs, filets (ruban/nuplet) |
| `[RS]` | `RAPPORT_SWEEP_LOFT.md` | sweep généralisé, loft |
| `[RU]` | `RAPPORT_UI_GSD.md` | paramètres des 73 panneaux de dialogue |
| `[RD]` | `RAPPORT_REA_DECOMPILATION.md` | cadre `Build`, mapping features→fabriques CGM |
| `[CODE]` | `re\crawl_*\c\*.c`, `re\decomp\*.c` | pseudo-code C décompilé (REA 6.5.0 + Ghidra 12.1.4) |

**Provenance de chaque règle** : **[F]** lu dans le code CATIA décompilé · **[D]** déduit de noms/structures/types CATIA · **[P]** proposition d'ingénierie (algorithme standard ou choix de conception, **pas** CATIA). Toute règle [D] ou [P] doit être vérifiée contre le comportement observé de CATIA (§12).

**Principe directeur** : on ne réécrit pas OpenCASCADE (OCC). On construit au-dessus d'OCC une couche qui reproduit (1) le **modèle de feature** de GSD, (2) ses **pipelines de calcul** et leurs réglages, (3) ses **tolérances et critères**, (4) son **comportement utilisateur** (paramètres, diagnostics, associativité). Là où OCC fournit déjà le calcul équivalent, on l'appelle ; là où GSD a une logique propre, on l'implémente.

---

## 1. Périmètre et état de l'existant

### 1.1 Existant (relevé du dossier `AdvancedSurface`)
Features FreeCAD Python : `AdvancedLoft` (`AdvancedSurfaceFeatures.py`), `AdvancedSweep` (`SweepFeature.py`, 1 000 lignes : sous-modes ruled/explicit/circular), `AdvancedFill` (C0), `BlendSurface` (G0/G1 par sections de Bézier cubique + loft), `OffsetSurface`, `ThroughCurves`; API headless (`advanced_surface_api.py`, commandes `AS_Create*`), transactions de panneau, `validate_shape`/`finalize_result`, analyse de continuité par échantillonnage (`continuity.py`, tolérances 0,05 mm / 1° / 0,01 mm⁻¹), C++ `SurfaceBuilderExplicit/Ruled`.

### 1.2 Écarts majeurs avec GSD (à combler)
1. Pas de **tolérances centralisées** ni de configuration/version des algorithmes (§2).
2. Pas de **journal topologique / rapport de procédé** → pas d'associativité fiable des références de sous-éléments (§3.4).
3. Pas de **diagnostics typés** (codes, localisation, élément fautif) (§3.5).
4. Features absentes : Join avec fusion/simplification, Trim/Split Keep-Remove, Healing, Extrapolate, Untrim/Disassemble, Fillets, Offset variable/rolling, Develop/Unfold, Corner/Connect, Projection avancée, Intersection hybride, Law, Invert/Near, Extract avec propagation, Surface Simplification, features GSO.
5. Blend limité à G0/G1 sans couplage/closing points/spine ; Fill sans contraintes ni G1/G2 ; Loft sans guides/spine/couplage/relimitation.
6. UI : panneaux sans le modèle « commande à états + agents de sélection + OK/Repeat ».

### 1.3 Hors périmètre
Features solides du Part Design, Quick Surface Reconstruction/FreeStyle, moteur de rendu, format `.CATPart`, licences. Les booléens solides purs sont délégués à OCC (`BOPAlgo`) ; seule la sélection Keep/Remove des morceaux est spécifiée (§7.5).

---

## 2. Tolérances et critères numériques (module `as_tolerance.py`) – priorité P0

Reproduire `CATTolerance` [F][RA §1] : objet unique, paramétré par `scale` (défaut 1.0 ; unité modèle = mm). Toutes les features l'utilisent ; **aucun littéral de tolérance dans le code des features**.

```python
@dataclass(frozen=True)
class Tolerance:
    scale: float = 1.0
    # longueurs
    resolution_length = 1e-3 * scale          # "points confondus"          [F]
    large_resolution_length = 0.1 * scale     # [F]
    eps_length = 1e-12 * scale                # EpsgForLengthTest           [F]
    eps_length_fine = 1e-15 * scale           # EpsilonForLengthTest        [F]
    large_eps_length = 1e-6 * scale           # [F]
    # angles (rad)
    resolution_angle = 0.0087266463           # 0.5°                        [F]
    large_resolution_angle = 0.04             # ≈ 2.29°                     [F]
    eps_angle = 1e-12; eps_angle_fine = 1e-15 # [F]
    # relatifs
    eps_relative = 1e-12; eps_relative_fine = 1e-15; large_eps_relative = 1e-6   # [F]
    # modèle
    model_size = 1e6 * scale                  # (1e5*scale si scale != 1)   [F]
    model_infinite = 10 * model_size; infinite = 1e38
    # seuils dérivés (CGM)
    tangent_surfaces_angle = 0.0997 deg       # (pi/2-|a|)^2 < 3.0276e-6    [F][RA §ComputeMarchingTangent]
```
Règles : les carrés/racines de chaque seuil sont précalculés (`square_*`, `sqrt_*`) [F]. L'égalité de deux points = distance < `resolution_length` ; parallélisme de deux directions = angle < `resolution_angle` ; « grand » = variantes `large_*` (tests de proximité grossière).
**Écart assumé** : les seuils d'analyse utilisateur de `continuity.py` (0,05 mm / 1° / 0,01) restent des **paramètres d'analyse** ; leurs défauts passent à `resolution_length`, `resolution_angle` (G1) et à une tolérance de courbure relative pour G2 [P].

**Configuration de version** [F][RD]: chaque feature enregistre à la fin du build le niveau d'algorithme avec lequel elle a été calculée (`CATGSMStoreConfiguration`), pour que de futurs changements d'algorithme n'altèrent pas les anciens documents. → propriété `AlgoLevel` (int) sur chaque objet ; `as_config.algo_level(feature_name)`.

Tests : `test_tolerance.py` (valeurs ci-dessus, scale=25.4 → dérivées) ; interdiction CI de nombres littéraux < 1e-3 dans `AdvancedSurface/**` hors `as_tolerance.py` (grep).

---

## 3. Architecture de la couche feature (priorité P0)

### 3.1 Couches
```
UI (TaskPanel + StateCommand/agents)           <- §10
Features FreeCAD (FeaturePython "AS_<Name>")   <- §3.2/3.3  (attributs persistants nommés, Build)
Opérateurs as_ops.* (Run/GetResult/Report)     <- §5-9      (wrappers OCC + logique GSD)
Mathématiques as_math.* (solveurs)             <- §4
Tolerance / Journal / Diagnostic               <- §2, §3.4, §3.5
OpenCASCADE (via FreeCAD Part)
```
Reproduit la séparation GSD UI → feature (CATIBuild) → opérateurs de feature → fabriques CGM → noyau [F][RG §1].

### 3.2 Convention opérateur (comme `CATTopOperator`) [F][RA][RS]
```python
class Operator:                    # base abstraite ; une classe d'implémentation par opérateur ("Cx2")
    def __init__(self, factory_doc, topdata): ...   # topdata = (Tolerance, Journal, algo_level)
    def run(self) -> int: ...                       # code retour 0 = OK, 200 = entrée invalide, 300 = erreur interne [F, loft]
    def result(self) -> Shape
    def release(self): ...
```
`TopData` = `{tolerance, journal, algo_level, progress, interrupt}` (équivalent `CATTopData`, `CATCGMProgressBar`, `CATIInterrupt`). Les erreurs sont des exceptions typées (`InputError`, `InternalError`) avec **code, fichier source, ligne, éléments fautifs** [F: `CATGmoInputError/InternalError`].

### 3.3 Cadre `Build` commun [F][RG add.6 §B][CODE re/crawl_ops: CATGSMNear, SurfaceSimplification]
```python
def build(feature):
    with build_transaction(feature):                 # BuildBegin/EndTransaction
        spec = read_inputs(feature)                  # conversions d'interfaces + validation (InputError)
        if not feature.Active: return inactive_result(feature)   # BuildGeneralizedInactiveResult
        topdata = TopData(tol, Journal(), feature.AlgoLevel or current_level)
        result = compute(spec, topdata)              # appelle un ou plusieurs Operator
        feature.AlgoLevel = topdata.algo_level      # StoreConfiguration
        proc_report = ProcReport.from_journal(topdata.journal)   # StoreGSMProcReport
        naming.update(feature, proc_report)          # §3.4
        feature.Diagnostics = topdata.diagnostics    # §3.5
        feature.Shape = result
```
En cas d'exception : nettoyage des corps temporaires (`RemoveBody`) et diagnostic, jamais d'état partiel [F].
Mapping FreeCAD : `execute(self, obj)` appelle `build(obj)` ; `finalize_result` existant est étendu avec `diagnostics`, `journal`, `algo_level`.

### 3.4 Journal topologique et naming (résout le problème de nommage topologique) – P0
**Constat** [F]: chaque opérateur GSD écrit un **journal** (`CATTopData::SetJournal`, `CATCGMJournalList`: ReportCreation/Deletion/Keeping/Modification sur éléments) ; la feature en tire un **rapport de procédé** (`CATIMfProcReport`) ; les références des features aval portent sur des éléments **nommés par ce rapport** (`CATGmoNamingTools::GetCells`), avec résolution d'ambiguïté (`CATGmoNamingAmbiguitySolver`) [RG add.2 §B, add.3, add.8].

*Alternatives (CLAUDE.md : ≥ 2) :*
- **A (recommandée)** – journal explicite : chaque `Operator` encapsule les `BRepBuilderAPI_MakeShape.Generated/Modified/IsDeleted` d'OCC (+ ses propres créations) dans un `Journal` d'entrées `(op, kind∈{created, modified, deleted, kept}, inputs[ids], outputs[ids])`. Chaque sous-élément (face/arête/sommet) reçoit un **identifiant stable** `as_id = hash(feature_uid, op_index, role, ordinal_in_role)`. Les références de feature stockent `as_id`, résolus après recompute par le rapport. Avantage : indépendant de la version FreeCAD, testable.
- **B** – s'appuyer sur l'ElementMap de FreeCAD 1.0 (`Part.TopoShape` avec `mapSubElement`). Avantage : moins de code ; inconvénient : dépend de la version, couvre mal les opérateurs « maison ».
Décision : A, avec B comme repli lorsque l'ElementMap est disponible. Résolution d'ambiguïté : si un `as_id` désigne plusieurs éléments après modification (scission) → choisir par proximité au point de référence mémorisé (`GetCuttingInfosOnSupport`-like [D]) ; si aucun → diagnostic « élément perdu ».
Tests : modifier un paramètre amont (rayon d'un cercle) et vérifier que les références aval (arête d'un Join, face d'un Fillet) restent résolues.

### 3.5 Diagnostics typés – P0 [F][RG]
```python
@dataclass class Diagnostic: code:str; severity:Literal["info","warning","error"]; message_fr:str;
                              location:str; elements:list[as_id]; data:dict
```
Codes à reprendre (noms CATIA, [F]) : `GSMMODELINPUT_ERR_nnnn` (entrée invalide), `GSMMODELINTERNAL_ERR_nnnn` (interne), `TopOpIntRibbon*`, `TopOpIntTopRibSewing_ERR_6146`, `TopOpIntHybOpInvalidRunManagement_ERR_7551`, `TopOpInAllTopo_ERR_7505`. Diagnostics spécialisés par feature (champs [F] : Assemble — localisation, corps, contexte, arêtes avant/après ; Healing — warning/edge/liste d'arêtes ; Offset ; Sweep — opérateur de sweep, liste d'axes ; SplitTrim — corps, coupes ; Coupling ; ShapeFillet ; SurfaceSimplification — `MaxInnerDeviation`, `MaxBoundG0Deviations`, `MaxBoundG1Deviations`). Représentation visuelle : éléments fautifs colorés dans la vue (`CATGuiCheckErrorViewer` [F]).

### 3.6 Modèle de données des features [F][RG add.8]
Chaque feature = `App::FeaturePython` `AS_<Type>` avec attributs persistants **nommés comme dans GSD** pour traçabilité :
Loft `SmoothDeviation`, `SmoothDeviationActivity`, `SmoothAngleThreshold`, `SmoothAngleThresholdActivity` ; Join `Elements`, `AngularToleranceMode`, `AngularTolerance`, `DevUser` (distance de fusion) ; Fill `Boundary[]` (+ `BoundaryContinuity`), `Constraint[]` ; Healing `BodyToHeal`, `Freeze`… ; Extract `Federation` ; Unfold `Origin`, `ReferenceDirection`, `AxisPlane`, `SpecsToTear`, `SpecsToUnfold`, `SpecsToTransfer`, `TypesOfTransfer` ; Junction `Sections`, `SectionSurface` ; SeatDiabolo `DraftDirection`, `BaseSurface` ; WrapCurve `ReferenceDirection(Type)`, `ReferenceSpine(Type)`. Transfo : une classe unique pour Translate/Rotate/Symmetry/Scaling/Affinity/AxisToAxis.
**Replace** (commande de remplacement d'entrée) [F]: parcourt tous les attributs de lien d'un objet et substitue l'ancienne référence ; cas spéciaux : drapeaux d'orientation, supports de travail, paramètres, références sous-élément (rapport de procédé), `Inverse` local (recalcul d'orientation) ; avant substitution tous les liens sont mis à `None` (`SetLinksToNul`). → `as_replace.replace_input(obj, old, new)` + test.

---

## 4. Bibliothèque mathématique (`as_math`) – P1

Base : numpy/scipy + OCC `math_*`. Chaque routine reproduit l'interface et les réglages CGM.

### 4.1 Racines 1D (`SolveX`) [F noms][D formules]
Modes : `newton`, `newton_with_init`, `dichotomy`, `monotone`, `polynomial`, `trigonometric`, `adaptive_subsolve` (subdivision récursive de l'intervalle, `max_depth`). Entrées : intervalle, `tol` ← `Tolerance.eps_relative`, `epsg` ← `eps_relative`. Newton avec coefficients de sécurité 0,98 / 0,02 [F valeurs, rôle D : ne pas laisser x dans les 2 % extrêmes de l'intervalle / amortissement 0,98]. Sorties : racines uniques triées + pas de racine perdue (« GiveBackLostSolution » : si Newton quitte l'intervalle, tenter la dichotomie) [D].

### 4.2 Systèmes implicites N-D avec suivi de branche (`CATMathImplicitSystem`) – cœur des intersections, projections, raccords [F structure + constantes][RA §2]
Résout `F: Rⁿ→Rᵐ`, `m = n-1`, courbe solution. Paramètres [F] : pas maximal par dimension `h_max[i] = 0,100001 × (hi_i − lo_i)` ; prédiction **sécante** `x_pred = x0 + ρ (x1 − x0)`, `ρ = (cible_k − x0_k)/(x1_k − x0_k)` si `|x1_k − x0_k| > resolution` sinon 0 (`ComputePrediction`) ; correction de Newton sur l'**hyperplan orthogonal à la tangente** (`SolveOnHyperPlane`, `SolveSafeOnHyperPlane`) ; tangente par noyau du jacobien (`EvalTangent`) ; points singuliers : tangente par **forme quadratique** (`SolveQuadraticForm`, `EvalSingularTangents`) ; bifurcations (`SolveOnBifurcation`), singularité de bord (`SolveOnBorderSingularity`) ; énumération de **toutes les branches** (`RunMultipleSolutions`, `ComputeBranch`).
```python
def trace_branch(F, J, x_start, domain, tol):
    t = null_vector(J(x_start), orient=prev_t)           # SVD ; singulier -> quadratic_form_tangent()
    pts = [x_start]; h = h_max/4
    while True:
        x_p = pts[-1] + h*t                              # prédiction
        x_c = newton_on_hyperplane(F, J, x_p, plane=(pts[-1], t), tol=tol.resolution_length)
        if not converged or angle(t_new, t) > tol.large_resolution_angle: h /= 2; continue   # rejet [P]
        if outside(domain, x_c): x_c = secant_to_border(pts[-1], x_c, domain); pts.append(x_c); break  # [F] ComputePrediction
        pts.append(x_c); t = update_tangent(); h = min(h*1.5, h_max)   # adaptation [P]
        if returned_to_start(pts): close(); break         # ComputeReturningPoints [F nom]
    return pts
```
Les facteurs d'adaptation et le critère de rejet sont [P] (non lus). Seuil de tangence de deux surfaces : `(π/2 − |angle(n1,n2)|)² < 3,0276e-6` (≈ 0,1°) [F].
*Alternatives pour les intersections de surfaces :* (A) `GeomAPI_IntSS` / `BRepAlgoAPI_Section` (OCC) par défaut, (B) ce marcheur en **repli** pour les cas tangents/singuliers/pôles où OCC échoue, avec points de départ (§5.6). Recommandation : A+B ; B est P2.

### 4.3 Optimisation globale `DIRECT` (`CATMathDirectMinimizerXY`) [F noms][P détail]
Algorithme de Jones (DIviding RECTangles) : subdivision de l'espace en rectangles, sélection des « potentiellement optimaux » (enveloppe convexe valeur/taille), division en trisection ; filtre `FilterGraph`, rectangles « dangereux » ; **raffinement local** (`LocalMinimization`) à la fin. Utilisation : distance minimale et projection globales (`CATDistanceMin*`, `RunOnGenericProj`). Implémentation : `scipy.optimize.direct` (identique) + `scipy.optimize.minimize` local. Variante `MinimizeXY` : grille globale + Newton par intervalles [F noms].

### 4.4 Intégration (`CATMathIntegration`) [F]
Subdivision adaptative (`min_depth`, `max_depth`) avec règles **Romberg-9**, **2×Newton-Cotes-5**, **2×Clenshaw-Curtis-7**, **Lagrange-3** ; `scipy.integrate.quad` en baseline, règle ci-dessus pour la parité numérique des longueurs d'arc/aires.

### 4.5 Interpolation / splines
- `CleverInterpol` [D] : interpolation de points avec tangentes/courbures aux extrémités et estimation de tangente voisine (`ComputeNeighborPointAndTangent`, `ComputeDataAtMiddle`, orientation de champ vectoriel) ; baseline : B-spline cubique d'interpolation (`GeomAPI_Interpolate` avec tangentes) + estimation de tangentes par différences finies d'ordre 2 ; contrôle de la déviation.
- **Spline Wilson-Fowler** (`CATBasicBodySplineWilsonFohler`) [F nom][P formule] : spline cubique « Hermite à tension » (méthode Wilson-Fowler : tangentes aux nœuds estimées par cercle passant par 3 points consécutifs, paramétrisation par longueur de corde, raccord G1 et courbure continue approchée). Implémentation [P] : tangente au nœud i = direction du cercle osculateur par (Pi−1, Pi, Pi+1), module = (|Pi+1−Pi−1|)/2, Hermite cubique par segment → conversion en BSpline degré 3.

### 4.6 Réseaux de points et boîtes
`MathBox` AABB/OBB avec `is_intersecting(box, tol)`, `inflate(tol)`, `set_to_union` [F] ; arbre pour accélérer les requêtes (`MathTreeDim`) [D] ; `SetOfPointsND` (points de dimension quelconque avec tangentes) pour échantillonnages.

Tests : racines de polynômes/trigo vs numpy ; DIRECT sur fonctions classiques (Branin) ; intégrales vs `quad` ; trace_branch sur sphère∩plan, cylindre∩cylindre (cas bifurcation), tores tangents.

---

## 5. Fil de fer (Wireframe) – P1

Chaque primitive est un **corps hybride** (point/fil) construit par des opérateurs `Basic*` [F][RG add.2] avec les mêmes sous-types qu'une feature (11 plans, 9 cercles, 8 lignes, points…). Journal et nommage identiques aux autres features.

| Feature | Sous-types (source `[RG add.6 §A]`) | Algorithme / mapping OCC |
|---|---|---|
| Point | coordonnées, sur courbe (distance/ratio, mode « from reference »), sur plan, sur surface, centre (cercle/sphère), tangent, entre deux points (ratio) | construction directe ; sur courbe par longueur d'arc (`GCPnts_AbscissaPoint`) ; tangent : projection `GeomAPI_ProjectPointOnCurve` + `CATTolerance` [P] |
| Line | pt-pt, pt-dir, angle/normale à courbe, tangente à courbe, bi-tangent (`CATTopLineTangentCrvCrvOperator`), normale surface, bissectrice, « ligne de coin » | bi-tangentes courbe-courbe : système implicite 2 inconnues (§4.2) [D] ; options *infinie / support / début-fin* |
| Plane | équation, 3 points, 2 lignes, point+ligne, point+normale, courbe, tangente à surface, angle/normal à plan, offset, moyenne de points, paramétrable | `BasicBodyPlanar::ComputePlane` [F nom] ; moyenne : plan des moindres carrés par SVD [P] |
| Circle | centre+rayon (support), centre+point, 2 pts+rayon, 3 pts, centre+axe, bitangent(rayon / point), tritangent, centre tangent (`CornerTgtCenterOnPt`) | tritangent/bitangent : résolution implicite (§4.2) avec départ par `ConnectStartInPlane` (§9.2) ; arcs : début/fin, complémentaire |
| Conic | par 5 contraintes (extrémités, tangentes, passage, paramètre) | conique rationnelle quadratique : poids w du point milieu ← paramètre p (`CATTopPConicOperator`) ; `Geom_BezierCurve` rationnelle degré 2 [D][P] |
| Spline / Curve | points avec tangentes/courbures/supports | §4.5 ; options *tension*, *fermeture*, *géométrie sur support* |
| Helix | pas, hauteur/révolutions, axe, rayon de départ, angle de dépouille, sens | paramétrique ; `CATTopHelixOperator` [F nom] |
| Spiral | rayon de départ, rayon d'arrivée, pas/révolutions, sens | spirale d'Archimède/logarithmique selon le mode [D] |
| Spine | courbes guides → spine orthogonale aux plans de sections | `CATTopSpine` [F] ; spine = courbe passant par les centres normalisés des plans des sections [D] |
| Polyline | sommets + rayons de coin | `LineCorner` : TopTrimWire + TopAssemble [F] |
| Axis | origine + directions (explicite / pt-pt / depuis courbe) | |
| Extremum / ExtremumPolar | point/courbe/surface extrême selon une direction, ou polaire | `BodyExtremumCoord`, `DirBodyExtremumCoord`, `PolarExtremum` [F] ; recherche globale DIRECT (§4.3) puis raffinement |
| Boundary | bord d'une surface (complet / entre deux points / jusqu'à), propagation | `TopBoundary` ; options *propagation tangente/point/complète*, *limite 1/2* [RU Boundary] ; `SetThrowErrorForClosedWireWithSingleVertex` [F] |
| Corner | rayon entre deux courbes sur support, 3D corner, `CornerTgtCenterOnPt` | `CATGSMCornerOnVertexOpe` (`SetCornerType`, `SetSupport`) + `TangentCurveOperator` (orientation de tangente/courbure) [F] |
| Connect Curve | raccord de 2 courbes avec continuité (G0/G1/G2), tensions, support | courbe de Hermite/Bézier degré 5 pour G2 [P] ; tension par module de tangente |
| Intersection | courbe∩courbe, courbe∩surface, surface∩surface, extrapolation de l'intersection | opérateur hybride §7.4 |
| Projection | normale / selon direction ; solution la plus proche ; support | §5.4 |
| Combine | deux courbes → intersection de leurs extrusions selon deux directions | `TopIntersect` + `TopPrism` + `DistanceMinTopo` pour trier les solutions [F] |
| Reflect Line | lignes de réflexion (direction de vue, angle) | `TopReflectLine` : lieu où `n·d = cos(angle)` ; marche sur surface [D][P] |
| Silhouette | contour apparent selon direction ; `SetViewDirection`, `SetShadowScreen` | `TopSilhouette`; lieu `n·d = 0` [F options] |
| Parallel Curve | courbe parallèle sur support, distance (constante/loi), côté, coin (rond/vif), « most continuous » | `TopParallel`, `TopParallelMostContinuous`, `NONL1Parallel` [F noms] ; offset 2D sur surface = marche dans l'espace UV sur `|P−P0|_surface = d` ; OCC : `BRepOffsetAPI_MakeOffset` pour cas plans |
| 3D Curve Offset | offset 3D avec direction, tangente/courbure | `CATGSM3DCurveOffsetOpe` + `TangentCurveOperator`, `LengthFromBodyOnWire` [F] |

### 5.4 Projection (`CATProjectionCrvSurCx2`) [F structure][RG add.5 §2]
Cas traités dans cet ordre : **canonique** (plan, cylindre, cône, sphère, tore : solution analytique) → **générique** (échantillonner la courbe, chercher la projection globale par DIRECT sur le domaine (u,v,t) puis marche §4.2) → **singularités** → **bord du domaine** → **étiré** (surface très étirée) → filtre des solutions admissibles ; options : *solution la plus proche* (`SetClosestProjection`), *couper aux cusps* (`SetCuspCut`), *pas de projection fermée*, projection canonique ; gestion tangente nulle (`TreatNullTangent`) et continuité (`DecideContinuity`). OCC : `BRepProj_Projection` / `GeomProjLib.ProjectOnPlane|Curve` pour les cas courants ; les cas marqués ci-dessus en repli maison.

### 5.5 Définition « support » (`WorkingSupport`) et grilles
Support de travail 3D (`GSM3DWorkingSupport`) pour poser des points/courbes sur plan/surface avec grille cartésienne (`CartesianGrid`, `GridFace`) [D].

### 5.6 Points de départ d'une intersection avec inits (`IntersectionSurSurWithInits`) [F noms]
Entrées : surfaces, domaines UV, **liste de points de départ (u1,v1,u2,v2)**, validation (`ValidNewInit`, `ValidExitPoint`, orientation), correspondance des points de sortie sur bord (`FindExitBorderPointCorrespondence`, `FindCornerPointCorrespondence`), détection de surfaces identiques/confondues (`AreSurfacesConfused`), cas d'iso-paramétrique → p-ligne (`FindIsoparPLine`), déformation locale pour contourner une zone difficile (`IsDeformationNeeded`). Cas tangent : `Tg` — reconvergence des inits (`CheckAndReconvergeInit`, `ReconvergeSmoothInit`), `MarchThroughInits`, post-traitement `ProcessCutCrvparam` et `CreateFinalResult`.

---

## 6. Surfaces – primitives

### 6.1 Extrude / Revolve / Sphere / Cylinder – P1
`TopPrism` (+ `WireHealerOperator`, option `SetRelimitationMode`) ; `TopRevol` ; `TopSkin` pour sphère [F][RG add.6]. Options UI [RU] : limites 1/2 (longueur / jusqu'à élément), direction (normale / composantes / courbe), « mirrored extent ». OCC : `BRepPrimAPI_MakePrism/MakeRevol`. Healing du fil avant extrusion (`WireHealer`) = assembler les arêtes d'un contour avec la tolérance de résolution.

### 6.2 Extract (simple, Multiple Extract) – P1
Extraction d'une face/arête avec **propagation** : *aucune / continuité de point / de tangence / complète* ; propagation par « fédération » d'arêtes (`Federation`) [F nom] ; clonage journalisé `CATCloneManager::Run` ; `TopAssemble` + `TopCreateDomains` pour regrouper en domaines [F]. Propagation tangente : suivre les arêtes adjacentes avec angle < `resolution_angle` (0,5°) [D].

---

## 7. Opérations hybrides – priorité P2 (cœur de GSD)

### 7.1 Principe : corps hybrides
Un **corps hybride** contient fils, coques et volumes simultanément (`CATBody`) ; les opérateurs `Hyb*` y travaillent via des « cellules hybrides » `HybCell/HybEdge/HybVertex` [F]. Représentation : `as_hybrid.HybridBody` = `list[Wire] + list[Shell] + list[Solid]` + table d'adjacence ; stockage en `Part.Compound`.

### 7.2 Join / Assemble (`CATHybNewAssembleShell`) [F pipeline][RG add.3 §A] – cahier précis
Entrées : éléments (corps hybrides), `merge_distance` (défaut = `resolution_length`, ou `DevUser`), `angular_tolerance` (mode *Check* seulement), options : *Check connexity*, *Check manifold*, *Check tangency*, *Check simplification*, *Ignore erroneous elements*, *Federation*, *Simplify result* [RU Assemble].
**Pipeline (ordre exact)** :
1. `IsRunDone` garde (un opérateur = un run ; sinon `TopOpIntHybOpInvalidRunManagement_ERR_7551`) ; chrono par phase.
2. **MakeHybTopo** : `VerticesFromMatchingEdges` → `WithMatchingCells` (si mode « cellules à apparier » : correspondances données par l'utilisateur) → `NewAlgo` : construire pour chaque corps les cellules hybrides avec attributs.
3. **MergeVertices** : fusionner les sommets à moins de `merge_distance`; la fusion est **propagée de sommet en sommet** (`PropagateMergeFromVertex`) : si deux sommets fusionnent, leurs arêtes incidentes deviennent candidates à la fusion.
4. **MergeEdges** (`MergeEdgesWithTol(distance, nb_steps)`) – algorithme de comparaison d'arêtes [F structure + [P] détails] :
```python
def merge_edges(edges, dist, tol, steps):
    for i, ea in enumerate(edges):
        if ea.merged: continue
        for eb in edges[i+1:]:
            if eb.merged or not compatible_kind(ea, eb): continue     # 2 modes : arêtes libres puis restantes [F]
            if not box(ea).inflate(dist).intersects(box(eb)): continue # pré-filtre boîtes [F]
            m = compare_edges(ea, eb, dist)                            # projection/tri de points [F]
            if m and m.max_dev < dist: create_merged_curve(ea, eb, m)  # "HE::CreateMergeEcrv" [F]
def compare_edges(ea, eb, dist, n=21):
    pts = sample(ea, n); proj = [project(p, eb) for p in pts]           # "pts projetés/triés sur" [F]
    order = sorted(range(n), key=lambda k: proj[k].param)               # tri par paramètre
    dev = max(distance(pts[k], proj[k].pt) for k in range(n))
    sign = +1 if dot(tangent(ea, mid), tangent(eb, proj_mid)) > 0 else -1   # orientation relative [F]
    ends_ok = endpoint_gap(ea, eb) < tol.eps_length                    # [F: EpsgForLengthTest]
    strong_curv = option 'NewJoin_StrongCurvature' -> compare aussi la courbure   # [F nom]
    return Match(dev, sign, ends_ok) if dev < dist else None
```
Le seuil ≈ 0,17 (≈ sin 10°) apparaît dans le test de tangence entre arêtes [F valeur, rôle D] : le candidat est rejeté si `|t_a × t_b| > 0.17` pour une fusion d'arêtes supposées confondues.
5. **MakeConvexity** (marquage convexe/concave des arêtes), **MakeDomains** (création des coques/domaines, faces supprimées mémorisées `StoreSuppressedFaces`, `CheckOrientationStability`), **MakeTopology**, `MarkCellsForHiddenSeam` (coutures cachées, tangentes), `RemoveKeptDegeneratedEdges` si *Keep small edges*, `CreateMergedEdgesList`.
6. **MakeSimplify** (option) : fusionner faces/arêtes adjacentes si continues (G1 au sens `angular_tolerance`) et de même support analytique ; **CreateVolumesFromClosedShells** : une coque fermée devient volume ; `CheckHybTopo` ; **MakeReport** (journal).
Baseline OCC : `BRepBuilderAPI_Sewing(tol)` + `ShapeUpgrade_UnifySameDomain` ; **le pipeline ci-dessus remplace la couture OCC seulement quand Sewing échoue ou pour les fils/hybrides** ; les étapes 3-4 sont exécutées d'abord pour contrôler les arêtes fusionnées.
Diagnostics : arêtes non fusionnées (`CheckDiagnosisForUnmergedEdges`), cellules partagées (`WarningForSharedCells`), non-manifold. Tests : deux faces adjacentes avec gap 0,0009 → joint ; 0,2 → warning ; coque fermée → volume ; fil+surface.

### 7.3 Healing (`CATGSMHealing` → `TopAssemble/NewTopAssemble/Healing`) [F]
Paramètres [RU Healing] : *Continuity* (point / tangent), *Merging distance*, *Distance objective*, *Tangency angle*, *Tangency objective*, *Compute mode* (Freeze), éléments à geler (plans, canoniques), *Sharpness* (arêtes à garder vives, angle de netteté), visualisation (toutes / non corrigées / aucune). Algorithme [D] : (1) assembler (§7.2) avec `merging distance` ; (2) pour chaque arête interne, mesurer l'écart de position (G0) et d'angle de normales (G1) le long de l'arête ; (3) si écart > objectif et < distance de fusion → **déformer** les surfaces voisines (déplacement des pôles de contrôle près de l'arête, `CATExtHybHealing`/`CATDynTransformation`) pour atteindre l'objectif ; plans et surfaces canoniques gelées ; arêtes « vives » (angle > sharpness) exclues du lissage G1 ; (4) diagnostics par arête (`SetListEdgeAvant`, `SetIsAWarning`). Baseline OCC : `ShapeFix_Shape`, `ShapeFix_Wire`, `ShapeUpgrade_ShapeDivide` ; déformation [P] : `Geom_BSplineSurface` — ajustement des deux rangées de pôles voisines de l'arête par moindres carrés sous contrainte de gap.

### 7.4 Intersection hybride (`CATHybIntersect…`) [F][RG add.3 §C]
Variantes : Shell∩Shell, Wire∩Shell, Wire∩Wire (+ `ShellShell` extrapolation sur option). Étapes : activer les corps ; `ComputeIntersection`/`ComputeBoundary` ; `FilterCurveGeometry` ; `ComputeWarningTangentDesignCells` (cellules tangentes) ; rapport (`ReportCreationOnElem`, `…OnDomainBoundary`) ; mode **support unique** ; option `SetBoundaryResultMode` (résultat = bord) ; `SetWarningOnTangentDesign`. Géométrie : §4.2 / `BRepAlgoAPI_Section`, `GeomAPI_IntCS`.

### 7.5 Trim / Split (`CATHybTrimShell/Wire/WireOnSupport`, `CATHybSplit…`) [F][RG add.3 §B] – cahier précis
Entrées : éléments à couper, éléments coupants, option *Other side/next/previous element* (côté), *Result simplification*, *Intersections computation*, *Automatic extrapolation*, éléments à garder/retirer (`Keep`/`Remove`), *Check connexity*, *Check manifold* [RU Trim/Split].
**Pipeline** :
1. `TrimShellInitial` : **intersection** des opérandes (§7.4) avec `BooleanOperationWillFollow` ; si *Automatic extrapolation* : prolonger un fil jusqu'à la coque (`ExtrapolOpWireOnShell`).
2. `CheckCuttingBodyValidity` ; `SmartDuplicateOperandes` / `SmartDuplicateCutting` (clones journalisés).
3. `MakeDisconnection` : couper les cellules le long de l'intersection (déconnexion).
4. Diagnostics : cellules ambiguës, confondues, tangent-design.
5. `MakeSimplifEcrvs` (simplification des courbes d'arête).
6. **MakeSelect** – deux modes :
   - *Keep/Remove explicite* : un morceau est gardé si un de ses éléments est dans `Keep`, retiré si dans `Remove` (`SelectWithKeepRemoveCriteria`, `MakeSeparateByKeepRemove`) ;
   - *Par côtés* : le côté retenu est déterminé par le côté de l'élément coupant sélectionné ; le morceau est classé par **dedans/dehors** (§7.7) ou par le signe de l'orientation du coupant (`MakeSeparateBySides[_New]`).
7. `MakeResultOrientation`, `MakeSimplify`, `MakeReport` (création/suppression), nettoyage.
`Split` = Trim qui conserve éventuellement les deux côtés (*Keep both sides*), options *Ignore non-intersecting elements*, *Keep elements in half space*, *Result : surface / volume*.
OCC baseline : `BRepAlgoAPI_Section` + `BOPAlgo_Splitter` ; sélection par §7.7.

### 7.6 Couture (`CATSewing`) – utilisée par les filets, extrapolation, etc. [F][RG add.3 §D]
Trois domaines : support, à coudre, complémentaires. Pipeline : dupliquer → liste des faces → **découper les faces complémentaires** → découper les faces → liste des faces à supprimer → **propager la suppression par adjacence** (faces voisines liées par arêtes de coupure) → enlever → nettoyer (`CleanEdges`, `CleanLoopExtensions`) → `CheckFlatBody` → journal. Les erreurs (`TopOpIntTopRibSewing_ERR_6146`) sont remontées. Trace de debug nommée `Sewing_Propagation`.

### 7.7 Classement dedans/dehors d'un point (booléens, sélection de morceaux) [F][RG add.5 §4]
```python
DIRS = [( 0.348132454,  0.57893487,  0.4453654),
        (-0.329271377, -0.08965348,  0.2843774),
        ( 0.391901324, -0.27121487, -0.3942496),
        ( 0.348132454, -0.31009742,  0.2253654),
        (-0.328121377,  0.29265348,  0.2845521)]
def position_pt_vol(P, shell, tol):
    box = bbox(shell)
    if not box.contains(P, tol.resolution_length): return OUTSIDE          # pré-test [F]
    L = (sum_of_half_extents(box)) / sqrt(3)  # facteur L tel que lu : (dx+dy+dz)/sqrt(...)   [F, normalisation exacte D]
    r = [segment_crossing_sign(P, P + L*d, shell) for d in DIRS[:2]]
    if r[0] and r[0] == r[1]: return r[0]                                   # 2 rayons concordants [F]
    r += [segment_crossing_sign(P, P + L*d, shell) for d in DIRS[2:]]
    s = sum(r)
    return INSIDE if s > 0 else OUTSIDE if s < 0 else UNDETERMINED          # vote [F]
```
`segment_crossing_sign` renvoie le signe du nombre de traversées orientées du segment avec les faces (0 si dégénéré : le rayon passe par une arête/sommet ⇒ essayer un autre rayon). Les directions fixes « irrationnelles » évitent les alignements. OCC : `BRepClass3d_SolidClassifier` en baseline ; ce vote sert au repli et aux coques non solides. Classer une **arête** par son point milieu géométrique (`EvaluateGeometricalMiddle`) [F].

### 7.8 Extrapolate (`CATGSMExtrapol`) [F]
Opérateurs : `SkinExtrapolation` (surface), `TopExtrapolWireOpe` / `WireExtrapolationOp` (fil, avec numéro de version), `ExtrapolOpWireOnShell` (fil sur coque). Paramètres [RU Extrapol] : bord, longueur ou « jusqu'à », continuité (tangente / point), optimisation à distance constante, extrémités, support, mode de propagation, arêtes internes, *Assemble result*, *Extend extrapolated edges*. Algorithme [D][P] : prolonger la B-spline de bord de la longueur voulue en conservant la tangence (extension polynomiale de degré = degré courant, pôles supplémentaires déterminés par la continuité de dérivées jusqu'à l'ordre demandé, `Geom_BSplineSurface.ExtendSurfByLength` en OCC : `GeomLib::ExtendSurfByLength`).

### 7.9 Untrim / Disassemble / Invert / Near [D]
- **Untrim** : restaurer le domaine naturel d'une surface issue d'un trim : `Geom_BSplineSurface` support de la face → nouvelle face sur son domaine paramétrique complet (`BRepBuilderAPI_MakeFace(surface, tol)`).
- **Disassemble** : éclater un corps en éléments (domaines ou cellules) ; deux modes (*tous les domaines* / *cellules*) ; chaque résultat est un enfant journalisé.
- **Invert** : inverser l'orientation (corps entier ou local : `GSMInverseLocal`, orientation d'une face dans une coque non-manifold) ; clone journalisé.
- **Near** [F]: parmi plusieurs éléments résultats, garder celui **le plus proche** d'une référence ; calcul `DistanceMinBodyBody` ; erreur d'entrée `GSMMODELINPUT_ERR_2300`.

---

## 8. Surfaces construites – priorité P3

### 8.1 Loft (Multi-Sections Surface) – `CATGSMLoft` + `FrFTopologicalLoft` [F][RS §3][RU Loft]
Entrées : sections (liste ordonnée de fils/courbes composites + support tangent optionnel + continuité), guides, spine (calculée ou donnée), points de fermeture, couplage, relimitation, lissage.
**Algorithme (ordre lu dans `FrFTopologicalLoftCx2::Run`)** :
1. Validation (`FUN_10037dd0`) ; code retour 200 si entrée invalide.
2. Convertir chaque section et chaque guide en **courbe composite** (`CreateCompositeCurve`: concaténer les arêtes d'un fil en une courbe continue paramétrée).
3. Aiguillage par **mode** : 1 = loft général sections+guides ; 2/3/4 = variantes (`…LoftMonoBase`, `…LoftMonoGuide`, `…ProfiledSurfaces`) qui correspondent à : une seule section de base, un seul guide, surfaces profilées.
4. Mode général : si guides ou sections portent des supports tangents → construire un **réseau de support** (`CATFrFNetSupport`) à partir des familles sections/guides ; recréer les courbes composites du côté dual avec l'orientation imposée.
5. Construire la surface (famille de sections compatibles, couplées), puis assembler le corps résultat (`FUN_1003aad0`) ; erreur attrapée → code 300.
**Couplage** [RU Loft] : *Ratio* (correspondance par abscisse curviligne normalisée), *Tangency* (aligne les points où les tangentes des sections sont parallèles), *Tangency then Curvature* (tangence puis ajustement par courbure), *Vertices* (sommets ↔ sommets, exige le même nombre) ; option *couple only if same number of points* ; affichage des courbes de couplage. Algorithme [P] : pour chaque couple de sections consécutives, établir une correspondance monotone par programmation dynamique minimisant `Σ |Δ param normalisé|² + w·angle(tangentes)²` ; ajouter des nœuds pour que les deux courbes aient les mêmes nœuds (`Geom_BSplineCurve.InsertKnots`), puis `ThruSections`.
**Relimitation** : *aux sections de début/fin* ou non (la surface est coupée aux sections limites) [RU]. **Paramètres de lissage** : déviation max et correction angulaire (activables) → réduction de degré/nœuds tant que l'écart < déviation et angle < seuil [P]. **Canonical portion detection** : appel §8.7.
**Continuité aux supports** : pour une section avec support + continuité tangente, imposer le plan tangent le long de la section (colonne de pôles adjacente) ; option *Computed / Non computed tangent* (tangente calculée par la loi ou imposée par le support).
OCC baseline : `BRepOffsetAPI_ThruSections(isSolid, ruled)` + `SetSmoothing`, `SetMaxDegree` ; **complément à écrire** : réseau guides, spine, couplages, tangence aux supports.
Variante volume : `DynBoolean` (union/retrait) [F].

### 8.2 Sweep généralisé – `CATGSMSweep*` + `CATGeneralizedSweepSurfaceCx2` [F][RS §2][RU Sweep]
**Sous-modes** [F] (`stateSE/CI/CO/UN`) : Segment, Circle, Conic, Unspecified. Chacun a ses sous-types ; les sous-types déjà présents dans `SweepFeature.py` (`ruled_tangent_surface`, `ruled_ref_surface`, `explicit_*`, `ruled_two_limits`, `ruled_draft_dir`, `circular_radius/two_guides/three_guides`) sont conservés et rattachés à cette taxonomie.
**Chaîne de `Run`** [F] : profils et guides → **multi-forme NURBS** (`CATFrFNurbsMultiForm` : surface décrite par morceaux compatibles) → **contraintes de forme** (`CATFrFShapeConstraintCx2`: loi angulaire φ(u), loi de position du profil/repère) → **détection de torsion** (`CATTwistDetectionOnSweep`, `CATTwistAnalysis`: test de courbure et de retournement) → si torsion et mode `UnTwist` : **dé-vrillage** (`CATFrFSweepRecoilDistanceUnTwist::Run`) → création de la `CATSweepSurface` → **reconnaissance canonique** (§8.7) → découpe/lissage (G2→C2, `CATG2IntoC2CommonEngine`) → relimitation.
**Dé-vrillage** [F structure][D] : (1) `Compute3DSpline` : spline 3D des points de l'arête de croisement ; (2) la projeter sur le plan ⟂ direction de vue (`ViewingDirection`; erreur si la projection échoue) ; (3) repérer croisements (`IsZOrIntersection`, `CATIntersectionPCrvPCrv`) et classer le côté (`WhichPCurveNearIntersectionPoint`) ; (4) créer des « coins » entre p-courbes (`CATCornerPCrvPCrv`) et les fusionner (`MergeCorners`) ; (5) recoller la surface sans le pli (zone vrillée ⇒ *Fill twisted areas*, *Compute C0 vertices as twisted areas*, *Setback* [RU]). Implémentation [P] : détecter les zones où le repère mobile se retourne (déterminant de la jacobienne change de signe), les exclure de la surface balayée et les remplir (§8.4) avec continuité C0 ou G1 selon l'option.
**Repère mobile** [F types] : Frenet, pseudo-orthogonal à la spine, moyenne tangente, parallèle à un plan, avec guides (`MovingFrame`, `PseudoOrthoMovingFrame`, `MeanTangMovingFrame`, `OrthoCrvCrvMovingFrame`, `ParallelToPlaneMovingFrame`). OCC : `BRepOffsetAPI_MakePipeShell.SetMode(...)` (Frenet / CorrectedFrenet / Fixed / auxiliary spine / binormal) et `SetLaw` pour les lois.
**Sweep Circle** : sous-types : trois guides ; deux guides + rayon ; centre+rayon ; deux guides + tangente à surface (rayon / angle) ; `FrFTopologicalCircleSweep` ; option `SetModeTrim`. **Sweep Conic** : 5 contraintes, `FrFTopologicalConicSweep`. **Sweep Segment** : sous-types : *two limits*, *limit and middle*, *with reference surface / curve*, *with tangency surface*, *draft direction* (angle, longueurs 1/2) ; opérateurs `TopParallel`, `WireExtrapolationOp(version)`, `LawOnWire`, `CloseOperator`, `FrFSweepChecker.Run` (contrôle d'écarts max profils/guides).
**Paramètres UI à exposer** [RU Sweep, add.7] : type de profil, profil, courbe guide 1/2, surface de référence, angle (loi…), ancrage (points/direction), spine, relimiteurs 1/2, gestion des zones vrillées (setback %, remplir, sommets C0, stratégie de connexion, ajouter coupeur), *Smooth sweeping* (angular correction, deviation from guide), positionnement du profil (origine, X/Y, angle), *Canonical*, mode dépouille (angle, longueurs, direction).

### 8.3 Adaptive Sweep (`CATGmoVariationalSweep`, `SweepSketch`) [F noms]
Sweep d'un **profil esquisse piloté par contraintes** : le profil (sketch) est résolu à chaque station de la spine (`CATGSMSketchDriver::SetSolvingMode`, `SketchEval`, `SketchSuivi` = suivi de la solution d'une station à l'autre). Implémentation [P] : pour chaque station t_k, évaluer les paramètres pilotes (lois) → résoudre le sketch avec le solveur contraint de FreeCAD (Sketcher/planegcs) en partant de la solution précédente (**suivi**) → sections → `ThruSections`. Aperçu rapide : `SweepVarQuickPreview` (échantillonnage grossier).

### 8.4 Fill – `CATGSMFill` / `TopologicalAutomaticFill` / `GapFill` [F][RG add.2][RU Fill]
Paramètres [RU] : frontières extérieures (arêtes/fils ordonnés) + **frontières intérieures** (jusqu'à N), continuité par frontière (G0/G1 + support), *Passing point(s)/element(s)*, *Deviation*, *Planar boundary only*, *Canonical portion detection*.
**Algorithme** `CATTopGapFillImp::RunOperator2` [F structure] : (1) `GetShell`, (2) `GetOrderedData` : ordonner sommets/arêtes du contour, (3) `IsVerticesOnSameSide` (boîte englobante + tolérance), (4) `GetTransverseEdge`, (5) `CreateSplineBetweenVertices` : spline avec **deux tangentes imposées** (Hermite) entre sommets, (6) `GetOrientationOfFill`. Pour le cas général multi-bords `TopologicalAutomaticFill` [F nom] : initialisation d'une surface (coons/plaque) puis ajustement aux contraintes.
OCC : `BRepFill_Filling` (n-side, `Add(edge, order, isBound)`, `Add(point)`, tolérances 2D/3D, `SetApproxParam`) couvre G0/G1/G2 avec points de passage → baseline ; ajouter : frontières intérieures, vérification de déviation, mode planaire, détection canonique.

### 8.5 Blend (`CATGSMBlend` : `TopBlend`, `DynTransformation`, `TopAssemble`) [F][RU Blend]
Paramètres [RU] : courbe 1/2 + support 1/2, continuité 1/2 (**point / tangent / curvature**), trim support 1/2, bords tangents (« tangent borders »), points de fermeture 1/2, **couplage** (*Ratio, Tangency, Tangency then curvature, Vertices*), spine, tensions 1/2 (défaut / constante / linéaire / S / loi), *Smooth parameters* (déviation, correction angulaire), option **Developable** (surface réglée développable), connexions iso-paramétriques de bord (début/fin : aucune / les deux / début / fin), extrémités libres.
Algorithme actuel du projet (Bézier cubique par sections, h = tension·|P2−P1|/3) = **cas G1 constant** de la règle générale : pour chaque couple de points couplés (P1(s), P2(s)) : `C(s,t)` = courbe de Hermite d'ordre `k` avec dérivées imposées à chaque bout :
- G0 : degré 1 ; G1 : Hermite cubique, tangentes `T_i = tension_i · |P2−P1| · t_i` (où `t_i` est la direction dans le plan tangent du support ⟂ à la courbe, orientée vers l'autre bord) ; **G2** (nouveau) : Hermite quintique, contraintes de courbure `κ_i` de la section normale du support ; **G3** non supporté.
- La surface = `ThruSections` des `C(s_j,·)` (échantillonnage adaptatif `NSamples` ↔ erreur < déviation de lissage).
- Couplage + points de fermeture + trim support (via §7.5) + développable (réglée à normale constante le long des génératrices : calculer les paires de points couplés minimisant l'angle entre normales, ou approx. par `GeomFill_Coons` sous contrainte).
Diagnostics `CouplingBuildDiagnosis` [F nom] si le couplage est impossible.

### 8.6 Offset et variantes (`CATGSMOffset`) [F][RU Offset]
- **Offset** : `CATThickPlus` avec `SetOffsetMixte`, `SetDeviationAllowed` (écart autorisé) ; options : *Reverse direction*, *Both sides*, *Smoothing* (régularisation locale/globale), *Maximum deviation*, *Sub-elements to remove*, analyse de déviation. OCC : `BRepOffsetAPI_MakeOffsetShape(shape, d, tol, mode, intersection, selfInter, join)` ; **complément** : régularisation (approximation B-spline sous déviation max) quand l'offset exact n'est pas B-spline (`ICMCLAShpMdlSurfaceOffset*`).
- **Variable Offset** (`CATHybridVariableOffsetOpe`, `CATGSOVariableOffset`) [F] : `ComputeConstraints` (valeurs d'offset aux points de contrôle/arêtes/sommets) → `HybridVariableOffsetImp::Run` : l'offset `d(u,v)` est **interpolé** à partir des contraintes (loi sur la surface) puis la surface décalée `S(u,v) + d(u,v) n(u,v)` est approchée par une B-spline à tolérance donnée [P pour l'interpolation : RBF/Coons].
- **Rough Offset** : offset approché rapide, tolérance large (`FuzzySurfaceOffset`, `FuzzyTopoSimplify`) [F noms] : décaler les pôles de contrôle le long de la normale moyenne.
- **Rolling Offset** (`CATGSMRollingOffset`) : `CreateTopThickWire` — épaisseur d'un fil le long d'un support (offset d'une courbe en roulant une sphère/cercle sur le support) [F nom].
- **3D Curve Offset** : §5.

### 8.7 Reconnaissance de portions canoniques (`CATMultiFormCanonicity`, `SurfaceToCanonic`) [F][RS §4]
```python
def is_planar(surface_samples, tol):             # CATMultiFormCanonicity::Run
    pts = sample_grid(surface)                    # CATMathSetOfPointsND
    dim = affine_space_dimension(pts, tol)        # GetAffineSpace ; dim == 2 -> candidat plan  [F]
    if dim != 2: return None
    # trois points non alignés (distance > tol), normales par produits vectoriels, cohérence d'orientation   [F]
    n = cross(p1-p0, p2-p0).normalize()
    return Plane(p0, n) if all(|dot(n, p-p0)| < tol_canonic for p in pts) else None
```
Deux tolérances selon `AlgoLevel` (`Sweep_CanonicSurfacesDetectionTolerance2`), et option « autoriser plan vrillé » (`AuthorizeTwistedPlanarSurfaces`) [F]. Étendre à cylindre/cône/sphère/tore (`CATSurfaceToCanonic::SearchIsoCone` [F nom]) par ajustement aux moindres carrés + test de résidu. Usage : après Loft/Sweep/Fill → remplacer la B-spline par la surface analytique si résidu < `resolution_length`.

---

## 9. Filets, raccords, développements – priorité P4

### 9.1 Pipeline général d'un filet (`CATBlendTopOp::Run`) [F][RA §3][RG add.3]
Opérateur de la famille **ruban** (`CATRibTopOp`). Phases chronométrées, dans cet ordre :
1. **Parting** (`SetupParting`, `DesactivateCellsOnSupport`) : préparer/séparer les supports ; infos de coupe par support (`AddCuttingInfosOnSupport`).
2. **ComputeBRib** (`ComputeBlendRibbon`) : calcul du ruban de nuplets (§9.3).
3. **CreateBRib** : créer les faces du ruban.
4. **RelimitBRib** : `ExtrapolBlendRibbon`, `RelimitBlendRibbon`, contrôle de qualité (`CheckRelimQuality`), aide au diagnostic.
5. **DiscBRib** : déconnecter les faces support le long du filet (`DisconnectBlendRibbon`).
6. **SewBRib** : coudre (§7.6) ; dump de debug nommé `BlendTopOpSewing`, `SkinBlendBeforeSewing`.
7. **Error / Clean** : erreurs, `CleanUp`, `CleanExtraNuplets`, `CleanPartiallyRedundantRibs`.
Étapes intermédiaires : `SearchForRedundantRibs`, `CheckCurvatureAlongTracks`, `RemoveCrossingSkinRibbons`, `RemoveIncompleteTracks`, `MarkTwistedNuplet`, `HelpPointUsedToSelectSolution` / `SelectRibbonWithHelpPoint` (le **point d'aide** départage les solutions), `AddBlendVertex`/`AddSmoothEdgesForBlendVertex` (coins), `CheckThatResultShellIsAVolume`, `UpdateEdgesJournal`.

### 9.2 Section d'un filet : le « nuplet » [F structure][D][P formules]
Un **nuplet** = ensemble de contacts de la bille roulante avec n supports en un point de la spine. Pour deux supports `S1,S2` et rayon `r` : inconnues `(u1,v1,u2,v2)` + position sur la spine ; équations : `c = S1(u1,v1) + r n1 = S2(u2,v2) + r n2` (centre équidistant) soit 3 équations ⇒ courbe-solution à 1 paramètre : exactement le **système implicite §4.2** (n = 4, m = 3). Pour trois supports (tritangent) : 6 inconnues, 6 équations ⇒ points isolés (Newton avec départ). Départs : `ConnectStartInPlane` (échantillonnage de la spine, résolution dans un plan, `SamplingPoints`), `ConnectStartHomotopy` (homotopie d'un problème simple résolu vers le problème réel, `SolveLinearizedInit`, contrôle `CheckSolution`), `ConnectSphereReconverge`.
```python
def compute_nuplets(supports, spine, radius_law, tol):
    inits = start_in_plane(supports, spine, radius_law) or start_homotopy(...)
    branches = []
    for init in inits:                                   # ComputeInitAndExitData : qualité Topo/Math/Singular
        branch = trace_branch(F_rolling_ball, J, init, uv_domain, tol)     # §4.2
        branches.append(classify(branch))                # SetTopQuality / SetMathQuality / SetSingular
    return select_by_help_point(branches)                # HelpPointUsedToSelectSolution
```
Cas rayon variable : `r(s)` par loi (`CATVariableFilletTool`, `ChordalFilletTool` : filet **cordal** = longueur de corde constante ; `HoldCurveCircleFilletTool` : filet à courbe de maintien, `GetCircleSpine`). **Continuité** : `DynFilletRibbon.SetContinuityLevel` (tangent / curvature), `SetSegmentationMode`, `SetRelimitationMode`, `SetFilletTool`, `SetMaxOption`.
OCC baseline : `BRepFilletAPI_MakeFillet` (rayon constant/variable sur arêtes) ; pour *Shape fillet* face-face, *Tritangent*, *Chordal*, *Hold curve*, *Styling* → implémenter le ruban ci-dessus (spine = intersection des offsets `S1⊕r ∩ S2⊕r` par §4.2 ; section = arc de cercle entre les points de contact ; surface = balayage).

### 9.3 Coins (`CATBlendSmoothCorner::BuildFace`, `BlendVertex`) [F noms]
Aux sommets où plusieurs rubans se rencontrent : classer le sommet (`BlendVertexDiag`, `BlendVertexSpec`), déterminer l'ordre des rubans autour du sommet (`DynFilletVertexRibbonOrder`, `SortBlendVertexSpecs`), construire une face de coin par remplissage (§8.4) de la boucle des bords de rubans, avec setback (`SetbackManager`) pour le retrait du coin.

### 9.4 Develop / Unfold / Transfer (`CATUnFoldedAeroOperator`, `CATFlattener`, `DevelopTopOp`) [F noms]
- **Develop** (`CATGSMDevelop`, `CATDevelopTopOp::ComputeRibbon`, `CATDevelopRuledSurface`) : développer une surface développable (réglée à normale constante) en un plan : rouler la surface sur le plan, chaque génératrice devient une droite, longueurs conservées ; position (`DevelopPosInputs`).
- **Unfold** (`CATGSMUnfold`, attributs `Origin`, `ReferenceDirection`, `AxisPlane`, `SpecsToTear`) : aplatir une surface **non développable** en minimisant la distorsion : `CATFlattener::ComputeDistortion`, compensation d'angle (`ComputeAngleCompensation`), extrémité commune (`ComputeCommonExtremity`) ; arêtes à déchirer (*tear*) ; sortie : surface dépliée + éléments transférés (`GSMTransferedMonoDim/ZeroDim`, `TypesOfTransfer`). Algorithme [P] : maillage triangulaire de la surface → paramétrisation planaire **LSCM** ou **ARAP** (distorsion min) avec coupures aux arêtes à déchirer → reconstruire la surface plane par B-spline sur la paramétrisation ; distorsion rapportée (rapport d'aires, angles).
- **Transfer** : reporter points/courbes entre surface 3D et dépliée via la correspondance de paramétrisation (`TopPoseSur` [F]).

### 9.5 Surface Simplification [F][RG add.7 §C]
`CATPGMCreateSurfaceSimplification` + `CreateDomains` : réduire le nombre de faces/patchs en fusionnant les faces adjacentes approximables par une seule surface avec contrôle de **déviation interne max**, **déviation de bord G0 max**, **G1 max** (diagnostics `MaxInnerDeviation`, `MaxBoundG0Deviations`, `MaxBoundG1Deviations`) ; barre de progression interruptible. Implémentation [P] : regrouper les faces voisines (graphe d'adjacence pondéré par la qualité d'approximation), pour chaque groupe approcher par B-spline (`GeomPlate` / ajustement par moindres carrés sur échantillonnage) ; accepter si les trois déviations < seuils.

### 9.6 Features GSO (priorité P6) [F noms][D]
`Junction` (`GSOJunction`, couplages point/courbe/surface) : surface de jonction entre sections avec couplage ; `Bump` (`BumpDefine`) : bosse locale = déformation d'une surface par un champ (gaussien/polynomial) sur une zone limitée par courbe, avec continuité aux bords ; `Seat Diabolo` : surface formée par projection/split le long d'une direction de dépouille et d'une surface de base (`TopProject`, `TopSplitWire/Shell`) ; `Wrap Curve` / `Wrap Surface` (`WrapCurveDefine`, `DirWrapSurfaceDefine`) : déformer une courbe/surface d'une surface de référence vers une cible par application de repère (spine de référence) ; `Shape Morphing` (`TopSimulation`, `TopDeformation`) : déformation globale pilotée par contraintes (`SpaceDeformation`) ; `Transfer` : §9.4 ; `Variable Offset` : §8.6.

---

## 10. Analyse – priorité P5 (existant à étendre)

- **Connect Checker** (`CATConnectChecker*`) : G0 (gap max/min/moyen), G1 (angle des normales), G2 (écart de courbure), G3 (variation de courbure) le long des bords communs, **avec valeurs et couleurs** ; reprendre `analyze_face_continuity` mais : (1) tolérances par défaut = §2 ; (2) échantillonnage adaptatif (≥ 21 pts, raffinage aux max) ; (3) sorties par arête et par point pour peigne ; (4) G3 par différence finie de la courbure.
- **Porcupine / peigne de courbure** (`CATFrFComb`, `CATFrFMultiComb`, `PorcAnalysis`) : segments de longueur `k·κ(t)` normaux à la courbe ; `k` (échelle) et densité ajustables ; multi-peigne pour fils composés.
- **Courbure surfacique** (Gauss, moyenne, min/max) : `Part.Face.curvatureAt` ; échelles de couleur.
- **Draft Analysis**, **Distance Analysis** (`CATDistanceMinBodyBody`: distance min/max entre corps, pas de DIRECT pour le global).
- **Isoparametric curve**, **Geometric information**.

---

## 11. Interface (FreeCAD) – transverse

### 11.1 Modèle « commande à états + agents » [F][RG add.7]
Chaque commande GSD = machine à états (`StateCommand`) avec **agents de sélection** typés (courbe / surface / point / direction / loi / relimiteur / plan de relimitation), des **boutons-agents** (options), des **indicateurs 3D** manipulables (`IndElem1…10`), un **aperçu temps réel** (`PreviewSite`) et le comportement `OK` : vider la sélection, traiter les multi-sélections, **mode « Répéter l'objet après OK »**, enregistrer dans le journal de macros, définir la feature courante, mode *Shape Feature*, option d'affichage des entrées (`GSD_INPUTSDISPLAY`). Hiérarchie visée : `AsStateCommand` ← `AsSurfacicStateCommand` ← `AsMechanicalStateCommand`.
Mapping FreeCAD : `TaskPanel` (Qt) + `Gui.Selection` + `coin3d` pour indicateurs/aperçu ; chaque panneau déclare ses champs depuis une table (§11.2) ; `AsPreviewSite` calcule l'aperçu dans un document temporaire (existant : `begin_panel_transaction` → étendre avec aperçu et cleanup).

### 11.2 Panneaux
`RAPPORT_UI_GSD.md` [RU] donne, pour les 73 panneaux, tous les libellés (champs, listes, cases, menus contextuels). Règle : **un panneau par feature, mêmes champs et mêmes libellés (traduits)**. Table de description déclarative (YAML) : `{field, type, agent, default, visible_if}`. Exemples déjà détaillés : Loft (§8.1), Sweep (§8.2), Fill (§8.4), Blend (§8.5), Offset (§8.6), Trim/Split (§7.5), Healing (§7.3), Extrapol (§7.8), Intersect (§7.4).
Barres d'outils/ordre des commandes : celles du workbench `CATShapeDesignWorkbench` (Select, Wireframe, Law, Surfaces, Operations, Replication, Tools, Constraints, Analysis, Advanced Surfaces, Developed Shapes, Annotations, Views, Sketcher) ; groupes déroulants (Circle-Conic, Extrude-Revolution, Join-Healing, Trim-Split, Fillets, Transformations) – liste complète des 157 commandes dans `data\gsd_commands.txt`.
Contextuel : menus contextuels de listes (Replace, Remove, Add, Add after/before, Computed/Non computed support, Create/Edit closing point).

### 11.3 Géométrical Sets et groupes
`Geometrical Set` = conteneur ordonné (insertion « sous le courant »), commandes *Change/Remove/AutoSort/Duplicate Geometrical Set*, groupes visuels (Create/Edit/Expand/Collapse group), Show/Hide ; mapping : `App::DocumentObjectGroup` + propriété `InsertAfter`.

---

## 12. Plan de vérification et d'acceptation

### 12.1 Oracle CATIA
CATIA V5 B21 est installé sur la machine : pour chaque feature, créer **N cas canoniques** dans CATIA (pièces fournies dans `…\B21\intel_a\reffiles`, exemples du dossier `docs`), exporter en **STEP/IGES**, charger dans pytest et comparer : aire, volume, boîte englobante, nombre de faces/arêtes, **distance de Hausdorff** (échantillonnage) < `large_resolution_length`, continuité sur arêtes. Seuil d'acceptation global : écart ≤ 10 × `resolution_length` ; sinon écart documenté.

### 12.2 Tests unitaires par couche
- `as_tolerance`, `as_math` (§4) – valeurs et propriétés.
- Opérateurs : un test « petit cas » + un test « cas dégénéré » (gap < tolérance, tangence parfaite, pôle, surfaces confondues).
- Journal/naming : changement amont → références aval stables (§3.4).
- Diagnostics : chaque code déclenché par une entrée volontairement invalide.
- Non-régression des features existantes (Loft/Sweep/Fill/Blend/Offset) : tests actuels (`tests/test_advancedsurface_freecadcmd.py`, CAO-AS-0001) conservés.

### 12.3 Estimation avant simulation lourde
(CLAUDE.md) Les cas de test CATIA/OCC coûteux (> 60 s) sont marqués `@pytest.mark.slow` et exclus par défaut.

---

## 13. Feuille de route

| Phase | Contenu | Livrables | Dépendances |
|---|---|---|---|
| **P0** | Tolérances, Operator/TopData, cadre Build, Journal + naming (option A), Diagnostics typés, AlgoLevel, Replace | `as_tolerance.py`, `as_core/{operator,journal,naming,diagnostic,replace}.py`, tests | – |
| **P1** | `as_math` (§4), fil de fer complet (§5), Extrude/Revolve/Extract (§6) | opérateurs `Basic*`, projection, parallèle, boundary, corner, connect | P0 |
| **P2** | Hybride : Join, Trim/Split, Healing, Intersection, Extrapolate, Couture, classement point/volume, Untrim/Disassemble/Invert/Near | `as_hybrid/` | P0, §4.2 |
| **P3** | Fill (contraintes), Loft (guides/spine/couplage/relimitation), Sweep (taxonomie, dé-vrillage, canonique), Blend G2, Offsets, Canonique | mise à niveau des features existantes | P1-P2 |
| **P4** | Filets (ruban/nuplet), coins, Develop/Unfold, Simplification | `as_blend/`, `as_unfold/` | P2-P3 |
| **P5** | Analyses (Connect checker G0–G3, peigne, courbures, draft) | | P1 |
| **P6** | GSO (Junction, Bump, Wrap, Morphing, Seat Diabolo), Adaptive Sweep | | P3-P4 |
| Transverse | UI à états + agents + aperçu, panneaux déclaratifs, Geometrical Sets | | P0 |

Chaque phase se termine par : tests verts, comparaison oracle (§12.1) sur ≥ 3 cas, mise à jour de ce document (statut de chaque règle : implémentée / écart documenté).

---

## 14. Limites connues de ce cahier des charges
1. Les règles [D] et [P] ne sont **pas** des algorithmes CATIA lus : elles décrivent le comportement attendu et un moyen d'y parvenir ; l'oracle (§12.1) est le juge.
2. Non lus (donc [P]) : formules de construction des surfaces de Loft/Sweep/Blend, pas de marche (facteurs d'adaptation), résolution exacte du rayon variable, déformation de Healing, dépliage, offset variable, Bump/Wrap/Morphing.
3. Une fonction partagée (`0x10030190` de `CATGmoOperators`, utilisée par TrimWire, Intersect, SimilarCurve…) est restée illisible ; le comportement correspondant (relimitation de fils, `similar curve`) est [D].
4. Fidèles au décompilé mais à re-confirmer sur CATIA : seuils (0,17 de tangence de fusion, 0,98/0,02 de Newton), directions de vote, normalisation exacte du facteur L du vote.

---

## 15. Statut d'avancement (branche `feature/as-p0-core`, 663 tests réussis, 2 ignorés GUI, dans les deux ordres)

| Phase | Statut | Détail |
|---|---|---|
| **P0** socle (§2, §3) | **Fait** | `tolerance`, `diagnostic`, `journal`, `naming`, `op_base`, `build`, `config`, `replace`, `persist` dans `advanced_surface_core/`. Option A du nommage (journal explicite). |
| Intégration au cadre `Build` | **Fait** pour toutes les features | `execute_with_build()` ; chaque feature persiste `AsAlgoLevel`, `AsDiagnosticsJson`, `AsJournalJson`. |
| P1 `as_math` (§4) | **En grande partie fait** | `mathkit/` : racines 1D, intégration (4 règles), suivi de branche prédicteur-correcteur, DIRECT + Nelder-Mead, spline à tangentes circulaires. Reste : points singuliers (forme quadratique), interpolation « clever », arbre de boîtes. |
| P1 fil de fer (§5) | **Fait** (hors IHM) | `WireframeFeatures` : Plane ×8, Line ×5, Circle ×7. `WireframeCurves` : Point ×7, Conic, Helix, Spiral, Polyline, Connect (G0/G1/G2), Corner, Spine, Extremum. `WireframeOps` : Boundary (propagation tangente 0,5°), Intersection, Projection, Combine, Parallel (support plan). **Ligne de reflet** (`reflect.py` + `ReflectLine` : types cylindrique/conique, angle depuis la normale ou le plan tangent, famille de lignes à pas d'angle, troncature aux faces découpées). Reste : Silhouette en feature dédiée (équivalent : ligne de reflet à 90°), Spline Wilson-Fowler en feature, Parallel hors plan, panneaux, registre de commandes. |
| P2 hybride (§7) | **Fait** (cœur) | `HybridOps` : Join (chaînage, fermeture des jeux ≤ tolérance, contrôle connexité/tangence, couture de faces), Split, Trim (Keep/Remove par point), Healing. `HybridTopo` : Extrapolate (courbe G1/G2, bord de face G1), Untrim, Disassemble, Invert, Near. `classify.py` : classement point/volume par vote de rayons. Reste : Intersection hybride dédiée, couture avec jeu (non gérée par `sewShape`), Extrapolate de surface G2, simplification à l'assemblage. |
| P3 mise à niveau (§8) | **Fait**, avec réserves | Fill : contraintes intérieures (courbes, points) + rapport d'écart. Loft : Ruled, ClosedLoft, **guides** (surface de Gordon, `GuidedLoft`). Blend : **G2** (section quintique à courbure imposée). Sweep : mode transport parallèle + répartition de torsion (`frames.py`), détection de surfaces canoniques plan/sphère/cylindre (information). Réserves : pas de spine ni de couplage explicite pour le Loft (OpenCASCADE couple déjà les sections), guides + Solid refusé, couture C0 des sections fermées guidées, canonique non substitué, cône/tore non détectés. |
| P4 filets, développements (§9) | **Fait**, première version | `RibbonFillet` : filet face-face par bille roulante (système implicite tracé par le marcheur), filet d'arêtes (rayon constant/linéaire, OCC). `DevelopOps` : Unfold (LSCM, rapport de distorsion), Develop (refus si non développable), Simplify (UnifySameDomain + écart interne). Reste : rayon variable par loi, filet cordal/tritangent/courbe de maintien, coins (`BlendVertex`), relimitation des supports, déchirures et transferts de l'Unfold, simplification par approximation de patchs. |
| P5 analyse (§10) | **Fait**, première version | `analysis.py` (pur) + `AnalysisOps` : peigne de courbure (statistiques, rayon min, inflexions, poils auto-échelonnés) ; **Connect Checker G0-G3** le long du bord commun (G2 = écart des vecteurs de courbure des sections normales, G3 = variation de courbure en s'éloignant du bord, échantillonnage adaptatif ≥ 21 points + 2 passes de raffinement, position du pire point, poils d'erreur) ; dépouille (angle signé, part de surface sous le minimum, faces fautives) ; distance min/max (maximum unilatéral raffiné par DIRECT) ; courbure surfacique (Gauss, moyenne, fraction développable). Résultats dans les diagnostics typés (`AS_*_REPORT`), pas de coloration de la face (limite FreeCAD : une forme n'a pas de champ de couleurs). Reste : isoparamétriques, information géométrique, échelle de couleur affichée (`color_scale` prête), anciens `continuity.py`/`surface_quality_api.py` conservés tels quels. |
| P6 GSO (§9.6) | **Fait**, première version | `gso.py` (pur) + `GsoOps` : **Junction** (couplage point à point par cartes d'abscisse monotones, tangence G0/G1/G2 aux supports, réutilise les sections de Blend), **Bump** (profil quintique C2, zéro pente/courbure au bord, zone fermée plane, hauteur signée, normale ou direction fixe), **Wrap** (report courbe ou face par paramètres normalisés, hauteur conservée le long de la normale), **Morph** (déformation d'espace par RBF triharmonique + affine : passage exact par les couples de contrôle, translations/affinités reproduites), **Seat Diabolo** (parois de dépouille de part et d'autre d'une courbe de joint plane, limitées par des surfaces de base). Ces algorithmes ne sont pas lus dans CATIA (noms seulement) : règle [D]. Limites : Bump/Wrap/Morph de faces ré-interpolent le domaine complet (les découpes sont perdues), Morph refuse volumes et coques, Seat Diabolo exige une courbe plane perpendiculaire à la direction de dépouille, pas d'Adaptive Sweep. |
| Transverse (§11) | **Fait**, première version | **Interface déclarative** : `FeatureCatalog` (42 features, 5 groupes) → `AdvancedSurfaceCommands._FeatureCommand` (une commande par ligne du catalogue, préremplie depuis la sélection) → `GenericPanel` (un seul panneau pour tout, éditeurs déduits des propriétés par `PropertySchema` : nombres, booléens, énumérations, vecteurs, listes de points, liens et listes de liens avec boutons Sélect./Ajouter/Effacer ; liens masqués selon le sous-type ; aperçu en direct ; diagnostics typés affichés en couleur ; OK refusé tant que le calcul échoue ; Annuler supprime l'objet et annule la transaction). **Disposition calquée sur l'aide en ligne CATIA GSD** (pages « Toolbars » et « Menu Bar » du guide utilisateur, et noms français des en-têtes de commandes `CATShapeDesignCommandHeader.CATNls`) : 7 barres (Linéaires, Surfaces, Opérations, Analyses, Surfaces optimisées, Formes développées, Gabarits BiW), 28 emplacements, déroulants Points, Droite-Axe, Projection-Combinaison, Cercle-Conique (cercle, coin, raccord, conique), Courbes, Multi-sections, Joindre-Ajuster, Découpages, Congés, Inverser-Proche, Analyse ; menu « Insertion » avec sous-menus Fil de fer, Surfaces, Opérations, Analyse, Surfaces optimisées, Formes développées, Gabarits BiW. Libellés en français de CATIA (Polydroite, Limite, Assemblage, Coupe, Découpage assemblé, Bombage, Dépliage…). Dialogues **flottants** non modaux (`FloatingDialog`, OK/Aperçu/Annuler, position mémorisée, préférence `FloatingDialogs`). Vérifié en lançant l'interface réelle de FreeCAD hors écran (barres, libellés, icônes). Les commandes sont déclarées `gui_only` dans le registre `CommandAPI`. Choix d'architecture : panneau générique plutôt qu'un panneau écrit à la main par feature (alternative écartée : 41 panneaux, ~40 fois plus de code à maintenir). Reste : commande à états avec aperçu en vue 3D et sélection dans la vue (§11.1), panneaux dédiés pour Loft/Sweep/Blend/Fill (existants, inchangés), équivalents headless `AS_Create*` pour les nouvelles features, vérification dans l'interface réelle (nécessite la jonction du profil FreeCAD repointée). |
| Fonctions ajoutées (voir `FONCTIONS_A_AJOUTER.md`) | **Fait**, première version, à affiner avec les captures CATIA | Spline à contraintes (`CurveOps`, `constrained_spline.py`), Extraction / Extraction multiple avec propagation (`ExtractOps`, `propagation.py`), Transformations ×6 (`TransformOps`, `transform.py`), Courbe isoparamétrique, Décalage de courbe 3D, **Loi** (`LawOps`, `law.py`) branchée dans Courbe parallèle (mode Loi, deux côtés), Répétition de points et de plans, Plans entre deux autres, Répétition d'objets (`RepeatOps` ; paramètre numérique rejoué : source + k·pas). Hors périmètre : Axe et Système d'axes (système d'axes de FreeCAD). Hypothèses à vérifier : mise à l'échelle par un plan, pas des instances, Absolu/Relatif de la répétition d'objets, rayon/tension du décalage 3D (non utilisés), Masquer la source (non réalisé). |

**Défauts préexistants corrigés en cours de route**
- Fill : le test de fermeture déclarait fermé tout contour dont la dernière arête était retournée.
- Blend et Sweep : l'échantillonnage des courbes supprimait les deux extrémités (surfaces trop courtes, trou de ~34° sur les courbes fermées) ; les normales de support venaient d'une grille 12×12 (jusqu'à 7° d'erreur) et sont désormais exactes (projection OCC).

**Écarts et suites connus**
- Sweep : les 11 modes historiques gardent leurs messages console et ne lèvent pas d'erreurs typées (forme vide rapportée `GSMMODELINTERNAL_ERR_2800` avec le nom du mode) ; le nouveau mode transport parallèle journalise de la même façon.
- Blend : les seuils `1e-9` de directions dégénérées sont conservés ; G2 exige un support de chaque côté (sinon rétrogradé G1 avec avertissement).
- Nommage : les identifiants du journal sont posés (faces/arêtes créées) ; `naming.resolve` n'est pas encore consommé par les features.
- Les résultats de Healing/Join sur faces avec jeu dépendent de `sewShape` d'OpenCASCADE, qui ne coud pas un jeu de 0,5 µm même à tolérance 1 : seules les faces jointives sont cousues.
- OpenCASCADE : `makeFillet` renvoie un composé invalide au lieu de lever une erreur quand le rayon est trop grand (contrôle ajouté) ; `Part.makeLoft` couple déjà seul sens et sommet de départ des sections.
- Le répertoire `Mod/AdvancedSurface` du profil FreeCAD (v1-1) pointe vers une autre copie du dépôt (`freecad-automotive-audit`) ; l'interface graphique n'utilise donc pas cette branche tant que la jonction n'est pas repointée. Les tests AS sont isolés de cette copie (`tests/_as_paths.py`).
- Aucun commit n'est poussé. L'interface a été testée avec Qt hors écran (panneaux construits pour les 42 features, saisie, aperçu, acceptation/refus, sélection simulée) mais pas dans la fenêtre FreeCAD réelle.
- Trois tests existants qui figeaient la liste exacte des 8 commandes historiques ont été étendus (`test_workbench_imports`, `test_advancedsurface_freecadcmd`, `test_advancedsurface_stabilization`) : les commandes historiques restent enregistrées dans le même ordre, le catalogue vient après.
