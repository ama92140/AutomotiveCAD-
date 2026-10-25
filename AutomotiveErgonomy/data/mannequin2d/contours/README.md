# Contours du mannequin 2D (STEP)

Un dossier par percentile (`H50/`…). Chaque STEP contient le contour d'un segment dans son repère local (plan XZ), lu par `ergonomy_core/contours.py`.

| Fichier | Repère local |
| --- | --- |
| `Tete_H50.stp`, `Buste_H50.stp`, `Bras_H50.stp`, `Tibia_H50.stp` | export direct du modèle CATIA (points nommés `PT_*`) |
| `Cuisse_H50.stp` | origine au genou ; `PT_GENOU` (415, 0) est en réalité la hanche |
| `Pied_H50.stp` | origine à hauteur de cheville ; le talon est le sommet d'abscisse minimale |
| `AvantBras_H50.stp` | **reconstruit** : le STEP exporté du modèle CATIA ne contenait aucune courbe. Le contour « Main et coude » de `Automotive/ergo_data/mannequins/H50/Mannequin 50 %.stp` (repère du mannequin posé) a été recalé sur l'esquisse `AvantBrasH50` de l'export CATIA (minimisation de l'écart des sommets, symétrie comprise, écart moyen 4,7 mm) puis ramené dans le repère de l'esquisse : origine au coude, x vers la main. À remplacer par l'export CATIA d'origine dès qu'il contient la courbe. |
