# Interopérabilité des fichiers CAO — étape 21

L'étape 21 fournit une passerelle locale, auditable et honnête sur le niveau de
fidélité. « Format natif » ne signifie pas automatiquement « format ouvert » :
les fichiers CATIA, NX, Creo, SOLIDWORKS, JT, 3DXML et Parasolid requièrent un
SDK ou un convertisseur externe disposant des licences appropriées.

## Capacités intégrées

| Famille | Extensions | Statut |
|---|---|---|
| B-Rep neutre | STEP/STP, IGES/IGS, BREP/BRP | import intégré |
| Maillage | STL, OBJ, PLY | import intégré, non paramétrique |
| 2D | DXF, SVG | optionnel selon modules FreeCAD installés |
| FreeCAD | FCStd | ouverture native, pas de fusion automatique |
| Propriétaire | CATPart/CATProduct, SLDPRT/SLDASM, PRT/ASM, JT, 3DXML, X_T/X_B | traducteur externe requis |

STEP est le chemin privilégié pour l'échange industriel. Le traducteur OCCT
de base couvre géométrie, topologie et assemblages ; XDE peut également porter
noms, couleurs, couches, propriétés de validation et GD&T. La passerelle Python
de cette étape importe une Shape consolidée et indique donc explicitement que
certaines métadonnées peuvent ne pas être conservées.

## Sécurité et traçabilité

- fichiers locaux uniquement, URL refusées ;
- limite de taille avant traduction ;
- SHA-256 calculé avant import ;
- chemin complet jamais persisté dans le FCStd ;
- nom du fichier, format, empreinte et UTC attachés à l'objet ;
- import sous transaction annulable ;
- audit B-Rep (`isValid`, solides/faces/arêtes/volume) ou maillage
  (facettes/points).

## Commandes

- `AUTO_ListCADFormats` ;
- `AUTO_ProbeCADFile` ;
- `AUTO_ImportCADFile` ;
- `AUTO_AuditImportedGeometry`.

## Validation

```powershell
& "$fc\FreeCADCmd.exe" "$repo\run_freecad_tests.py"
& "$fc\FreeCADCmd.exe" "$repo\scripts\cad_interoperability_smoke.py"
```

Le smoke doit terminer par `CAD_INTEROPERABILITY_SMOKE_OK`.
