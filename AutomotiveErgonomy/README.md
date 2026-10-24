# Automotive Ergonomy

Workbench FreeCAD d'ergonomie automobile. Quatre sous-ensembles, chacun avec sa barre d'outils et son menu « Automotive Ergonomy » :

| Sous-ensemble | Commandes actuelles |
|---|---|
| **Ergonomie PDC** (poste de conduite) | Définir le poste de conduite (point H, point talon, centre du volant) ; Bilan du poste de conduite |
| **Accessibilité** | Zone d'atteinte (sphère) ; Distance de dégagement entre deux objets |
| **Mannequins RG1** (rang 1) | Importer un mannequin RG1 ; Points de repère RG1 (œil, sommet de la tête) ; Placer au point H |
| **Mannequins RG2** (rang 2) | Idem pour le rang 2 |

Les mannequins sont les fichiers STEP de `Automotive/ergo_data` (voir `data/README.md` pour en ajouter ou changer de dossier). Repère : ISO 4130.
Les positions du point talon et du volant créées par défaut sont **provisoires** : à remplacer par celles du véhicule.

## Ajouter une commande
1. Ajouter une ligne `Command(...)` dans le sous-ensemble voulu de `ergonomy_core/catalog.py`.
2. Écrire la fonction du même nom dans `ErgonomyCommands.HANDLERS`, qui appelle des fabriques de `ergonomy_core/builders.py`.
3. Ajouter un test dans `tests/test_automotive_ergonomy.py`.

Installation : dossier ou jonction `Mod/AutomotiveErgonomy` dans le dossier de données de FreeCAD.

## Mannequin 2D : paramètres et fichier JSON de l'agent IA
Le mannequin 2D (F05, H05, H50, H95, SAE) se pilote par les paramètres du modèle CATIA de positionnement ergonomique. Pour l'instant quatre :
`type_de_mannequin`, `Cinematique`, `Controle_des_mains`, `Extrusion` (listes de choix exactes dans `ergonomy_core/mannequin2d.py`).

- **Utilisateur** : commande « Mannequin 2D : paramètres » (barre Ergonomie PDC) — quatre listes déroulantes, « Appliquer » et « Importer le JSON ».
- **Agent IA** : `data/mannequin2d/parameter_schema.json` décrit chaque paramètre (valeurs permises, défaut, sens) et les paramètres encore à fournir ;
  les valeurs courantes sont lues et écrites dans `<document>.mannequin2d.json` (ou le fichier du paramètre FreeCAD `Mannequin2DJsonPath`).
  Format : `{"format": "automotive-ergonomy/mannequin2d-parameters", "version": 1, "model": "mannequin_2d", "source": "agent", "parameters": {...}}`.
  Toute valeur hors liste ou clé inconnue est refusée avec un message qui dit pourquoi ; l'objet « Mannequin 2D » n'est alors pas modifié.
- Régénérer le descriptif après une modification des paramètres : `M.write_json("data/mannequin2d/parameter_schema.json", M.schema())` (un test vérifie qu'il est à jour).
