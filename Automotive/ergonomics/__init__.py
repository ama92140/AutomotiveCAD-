# -*- coding: utf-8 -*-
"""Couche ergonomique automobile (étape 8).

Logique PURE, sans FreeCADGui (vérifié par test AST) :
- ergo_paths       : localisation robuste du dossier ergo_data ;
- mannequin_catalog: inventaire dérivé des fichiers RÉELLEMENT présents ;
- hpoint_calibration: réconciliation point H véhicule ↔ référence ;
- heel_point       : calcul du point talon (calibré si données, sinon
                     heuristique EXPLICITEMENT marquée).

Règle absolue : aucune valeur anthropométrique inventée. Toute coordonnée
indique sa source (propriété véhicule, fichier ergo_data, formule
documentée, valeur utilisateur, ou fallback heuristique marqué).
"""
