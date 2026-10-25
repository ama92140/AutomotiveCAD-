# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
Automotive Ergonomy — où se trouvent les mannequins et les points de repère

Les actifs STEP (mannequins de percentiles F05, H50, H95 pour le rang 1 et le rang 2, points de l'œil et du sommet de la tête) sont ceux du
dossier ``ergo_data`` de l'atelier Automotive : le workbench les lit sans les copier. Convention vérifiée dans ces données : l'origine
locale d'un mannequin est son point H et le repère est celui de l'ISO 4130 (X vers l'avant, Y à gauche, Z vertical, sol à Z = 0).

Ordre de recherche du dossier : variable d'environnement ``AUTOMOTIVE_ERGO_DATA``, paramètre FreeCAD ``ErgoDataPath``, dossier ``data`` du
workbench, puis ``Automotive/ergo_data`` à côté du workbench dans le dépôt. Aucun import FreeCAD obligatoire (le paramètre est lu si
FreeCAD est présent).
"""

import os

PROFILES = ("F05", "H50", "H95")
PARAM_PATH = "User parameter:BaseApp/Preferences/Mod/AutomotiveErgonomy"
SILHOUETTE_FILE = {"H50": "Mannequin 50 %.stp"}                      # silhouette complète, indépendante du rang
H_POINT_FILE = {"H50": "Point_Repere-Mannequin 50 %.stp"}


def package_dir():
    return os.path.dirname(os.path.dirname(os.path.realpath(__file__)))


def _param_path():
    try:
        import FreeCAD
        return FreeCAD.ParamGet(PARAM_PATH).GetString("ErgoDataPath", "")
    except Exception:
        return ""


def candidate_roots():
    here = package_dir()
    return [os.environ.get("AUTOMOTIVE_ERGO_DATA", ""), _param_path(), os.path.join(here, "data"),
            os.path.join(os.path.dirname(here), "Automotive", "ergo_data")]


def ergo_data_root():
    """Premier dossier de données contenant ``mannequins`` ou ``refs`` ; à défaut le dossier ``data`` du workbench."""
    for root in candidate_roots():
        if root and (os.path.isdir(os.path.join(root, "mannequins")) or os.path.isdir(os.path.join(root, "refs"))):
            return root
    return os.path.join(package_dir(), "data")


def _file(root, *parts):
    path = os.path.join(root, *parts)
    return path if os.path.isfile(path) and os.path.getsize(path) > 0 else ""


def body_files(rank, profile, root=None):
    """Fichiers de corps importables du rang ``rank`` pour un percentile : [{id, label, kind, path}] (liste vide : aucun)."""
    root = root or ergo_data_root()
    out = []
    curves = _file(root, "mannequins", profile, "MannequinRG%s_Courbes_%s.stp" % (rank, profile))
    if curves:
        out.append({"id": "%s/RG%s_courbes" % (profile, rank), "label": "%s — courbes du rang %s" % (profile, rank), "kind": "courbes", "path": curves})
    if profile in SILHOUETTE_FILE:
        path = _file(root, "mannequins", profile, SILHOUETTE_FILE[profile])
        if path:
            out.append({"id": "%s/silhouette" % profile, "label": "%s — silhouette complète" % profile, "kind": "silhouette", "path": path})
    return out


def reference_files(rank, profile, root=None):
    """Points de repère du rang ``rank`` : {'oeil': chemin, 'sommet_tete': chemin} (seulement ceux qui existent)."""
    root = root or ergo_data_root()
    wanted = {"oeil": "MannequinRG%s_Point_Oeil_%s_SYNTH.stp" % (rank, profile),
              "sommet_tete": "MannequinRG%s_Point_SommetTete_%s_SYNTH.stp" % (rank, profile)}
    return {k: p for k, p in ((k, _file(root, "refs", profile, f)) for k, f in wanted.items()) if p}


def available_profiles(rank, root=None):
    """{percentile: {'bodies': [...], 'refs': {...}}} pour les percentiles qui ont au moins un corps ou un repère."""
    root = root or ergo_data_root()
    out = {}
    for profile in PROFILES:
        bodies, refs = body_files(rank, profile, root), reference_files(rank, profile, root)
        if bodies or refs:
            out[profile] = {"bodies": bodies, "refs": refs}
    return out


def mannequin2d_json_path(doc=None):
    """Fichier des paramètres du mannequin 2D lu et écrit par l'agent IA : paramètre FreeCAD ``Mannequin2DJsonPath`` s'il est renseigné,
    sinon à côté du document enregistré (``<document>.mannequin2d.json``), sinon dans le dossier utilisateur de FreeCAD."""
    try:
        import FreeCAD
        explicit = FreeCAD.ParamGet(PARAM_PATH).GetString("Mannequin2DJsonPath", "")
        if explicit:
            return explicit
        name = getattr(doc, "FileName", "") if doc is not None else ""
        if name:
            return os.path.splitext(name)[0] + ".mannequin2d.json"
        return os.path.join(FreeCAD.getUserAppDataDir(), "AutomotiveErgonomy", "mannequin2d_parameters.json")
    except ImportError:
        return os.path.join(package_dir(), "data", "mannequin2d", "parameters.json")


def contours_dir(profile):
    """Dossier des STEP de contours 2D d'un percentile (data/mannequin2d/contours/<profil>), ou None s'il n'existe pas encore."""
    path = os.path.join(package_dir(), "data", "mannequin2d", "contours", profile)
    return path if os.path.isdir(path) else None
