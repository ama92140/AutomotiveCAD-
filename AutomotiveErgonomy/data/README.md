# Données du workbench Automotive Ergonomy

Déposez ici des fichiers STEP de mannequins pour surcharger ceux de `Automotive/ergo_data` (même arborescence) :

- `mannequins/<F05|H50|H95>/MannequinRG1_Courbes_<profil>.stp` et `MannequinRG2_Courbes_<profil>.stp` : courbes du mannequin du rang 1 ou 2 ;
- `mannequins/H50/Mannequin 50 %.stp` : silhouette complète (indépendante du rang) ;
- `refs/<profil>/MannequinRG<1|2>_Point_Oeil_<profil>_SYNTH.stp` et `..._Point_SommetTete_...` : points de l'œil et du sommet de la tête.

L'origine locale de chaque fichier est le point H du mannequin ; le repère est celui de l'ISO 4130 (X vers l'avant, Y à gauche, Z vertical).
Un autre dossier peut être désigné par la variable d'environnement `AUTOMOTIVE_ERGO_DATA` ou le paramètre FreeCAD `ErgoDataPath`
(`User parameter:BaseApp/Preferences/Mod/AutomotiveErgonomy`).
