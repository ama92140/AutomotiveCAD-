# -*- coding: utf-8 -*-
"""Couche ergonomique automobile (étapes 8 à 10).

Logique PURE, sans FreeCADGui (vérifié par test AST) :
- ergo_paths       : localisation robuste du dossier ergo_data ;
- mannequin_catalog: inventaire dérivé des fichiers RÉELLEMENT présents ;
- hpoint_calibration: réconciliation point H véhicule ↔ référence ;
- heel_point       : calcul du point talon (calibré si données, sinon
                     heuristique EXPLICITEMENT marquée).
- comfort_relation : lecture/projection sur la relation de confort réelle,
                     avec hypothèse de repère explicitement non certifiée ;
- vision           : offsets œil/sommet tête, enveloppe H95 et construction
                     de lignes de vision à angle utilisateur.
- reporting        : bilan JSON-safe et export JSON/HTML, sans affirmation
                     normative et sans donnée anthropométrique inventée.

Règle absolue : aucune valeur anthropométrique inventée. Toute coordonnée
indique sa source (propriété véhicule, fichier ergo_data, formule
documentée, valeur utilisateur, ou fallback heuristique marqué).
"""
