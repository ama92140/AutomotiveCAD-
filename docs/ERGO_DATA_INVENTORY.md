# Inventaire ergo_data (audit étape 8)

Audit réalisé le 2026-07-10 par import réel dans FreeCAD 1.1.1 de chaque
fichier STEP présent dans `Automotive/ergo_data/`. Aucune donnée modifiée.

## Fichiers présents et mesurés

| Ressource | Chemin (rel. ergo_data) | Type | Contenu | Unité | Repère | Fiabilité |
|---|---|---|---|---|---|---|
| Mannequin corps H50 | `mannequins/H50/Mannequin 50 %.stp` | Compound | 40 vertices, 26 edges (squelette filaire) | mm | local, origine = point H | réel |
| Courbes RG1 H50 | `mannequins/H50/MannequinRG1_Courbes_H50.stp` | Compound | 50 v, 33 e | mm | local | réel |
| Courbes RG2 H50 | `mannequins/H50/MannequinRG2_Courbes_H50.stp` | Compound | 44 v, 29 e | mm | local | réel |
| Point repère H50 | `refs/H50/Point_Repere-Mannequin 50 %.stp` | 1 vertex | **(0,0,0)** → confirme origine locale = point H | mm | local | réel |
| Points œil/tête RG1/RG2 | `refs/{F05,H50,H95}/Mannequin*_Point_{Oeil,SommetTete}_*_SYNTH.stp` | 1 vertex chacun | offsets œil/sommet-tête / point H | mm | local (origine point H) | réel |
| Courbe tête H95 | `refs/H95/tete_H95%_2015_Courbe_ZX.stp` | Compound | 30 v, 25 e (profil ZX) | mm | local | réel |
| Relation confort Hx | `refs/Relation confort Hx.stp` | Compound | courbe H-point (control points (100,0,803)→(600,0,320)) | mm | Y=0 latéral | réel (dataset Alliance) |

## Profils réellement disponibles

- **Mannequin corps plaçable : H50 uniquement.** Les dossiers
  `mannequins/F05/` et `mannequins/H95/` ne contiennent que des `.keep`
  vides (aucun corps).
- **Points de référence (œil, sommet tête) : F05, H50, H95** présents (RG1 et RG2).
- `volumes/*` : vides (`.keep`).

## Données ABSENTES (déterminant pour le point talon)

- **Aucun fichier talon / heel / AA27.**
- Aucune longueur de tibia, aucune relation cheville-talon.
- `obj_vehicle.py` expose `AA10`, `AA20`, `AA22` (cotes d'accessibilité)
  mais **pas** `AA27` ni de coordonnée talon.

→ Conséquence : le point talon reste **heuristique marqué** (voir
`docs/ERGONOMICS_VALIDATION_LIMITS.md`). Toute présentation comme « calibré »
serait fausse.

## Reproduire l'audit

```powershell
& "<FreeCAD>\bin\FreeCADCmd.exe" -c "import Part; s=Part.Shape(); s.read(r'<path>.stp'); print(s.ShapeType, len(s.Vertexes), s.BoundBox)"
```
ou `AUTO_AuditErgoData` via CommandAPI/AgentBridge.

## Exploitation ajoutée à l'étape 9

- `comfort_relation.py` sélectionne la courbe primaire par sa géométrie
  (courbe non linéaire la plus longue du plan `Y=0`) et non par un numéro
  d'arête figé ;
- `vision.py` lit les douze offsets œil/sommet de tête et le filaire tête
  H95 ;
- les hypothèses de repère et les limites d'interprétation sont détaillées
  dans `docs/ERGO_REFERENCE_GEOMETRY.md`.
