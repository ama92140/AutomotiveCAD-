# Non-régression géométrique — étape 27

Cette étape introduit des références géométriques (« golden masters ») locales
et persistantes. Elle détecte les dérives de topologie ou de métriques sans
dépendre de l'interface graphique, d'un serveur ou d'un format propriétaire.

## Modèle

- `GeometryReference` lie une Shape source à sa signature JSON et à son SHA-256.
- `GeometryRegressionReport` conserve un verdict `PASS`, `WARN` ou `FAIL`.
- `GeometryRegressionSuite` regroupe plusieurs références et mémorise son dernier run.

La signature contient le type de Shape, sa validité, les nombres de solides,
coques, faces, fils, arêtes et sommets, l'aire, le volume, la boîte englobante,
le centre de masse et, si FreeCAD le permet, l'empreinte du BREP sérialisé.

## Tolérances

Les valeurs par défaut sont volontairement strictes : 0,01 mm pour les
dimensions et le centre de masse, et `1e-5` en relatif pour aire et volume.
Elles doivent être adaptées et justifiées par le métier, le procédé et la
précision du modèle. Une topologie ou une métrique hors tolérance produit
`FAIL`. L'empreinte BREP reste informative : la sérialisation OCCT n'étant pas
canonique, une différence d'octets ne modifie jamais seule le verdict.

## Commandes headless

- `AUTO_CreateGeometryReference`
- `AUTO_EvaluateGeometryReference`
- `AUTO_DescribeGeometryRegressionReport`
- `AUTO_CreateGeometryRegressionSuite`
- `AUTO_AddGeometryReferenceToSuite`
- `AUTO_RunGeometryRegressionSuite`

Un rapport ou une suite en `FAIL` bloque la porte de diffusion du fil numérique.
Ce contrôle complète l'audit B-Rep et G0/G1/G2 de l'étape 26 ; il ne prouve pas
à lui seul la conformité fonctionnelle ou réglementaire d'une pièce.

## Validation FreeCADCmd

```powershell
& "$fc\FreeCADCmd.exe" "$repo\run_freecad_tests.py"
& "$fc\FreeCADCmd.exe" "$repo\scripts\geometry_regression_smoke.py"
```

Le smoke doit finir par `GEOMETRY_REGRESSION_SMOKE_OK`.
