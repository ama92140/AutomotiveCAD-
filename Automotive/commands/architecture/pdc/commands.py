# -*- coding: utf-8 -*-
"""Commandes de l'Architecture PDC : pédalier, colonnes de direction, volant.

Même pattern que l'Architecture Latérale : PDC_DEFS = (groupe, identifiant FreeCAD, libellé menu, info-bulle, action).
La logique métier (lecture des exports CATIA, pose du mannequin 2D) est dans le module AutomotiveErgonomy (``ergonomy_core.pedalier``) ; ces commandes
ne font que la lancer. Les colonnes et le volant attendent leurs exports CATIA.
"""

from __future__ import annotations

import os
import sys
import traceback

import FreeCAD

try:
    from PySide import QtWidgets
except ImportError:                                    # pragma: no cover
    try:
        from PySide6 import QtWidgets
    except ImportError:
        from PySide2 import QtWidgets

PDC_DEFS = [
    ("Projet", "Automotive_ArchPDC_Projet", "Projet PDC : paramètres",
     "Instancie le projet : point Hx du H50, glissière (inclinaison, cran, décalages F05 / H05 / H95), déplacements haut et bas du siège, hauteur d'assise et angles du volant ; "
     "les valeurs des modèles CATIA ne sont que des valeurs génériques par défaut",
     "projet"),
    ("Pédalier", "Automotive_ArchPDC_PedalierImport", "Pédalier : importer les exports CATIA",
     "Lit les exports de la macro CATIA (accélérateur, débrayage, frein, repose-pied, ergonomie transversale) : une forme par pédale et le point H du véhicule",
     "pedalier_import"),
    ("Pédalier", "Automotive_ArchPDC_PedalierMannequin", "Pédalier : poser le mannequin sur la pédale",
     "Place le mannequin 2D au point H, talon sur le plancher de l'épure, semelle dirigée vers le contact de début de course de l'accélérateur",
     "pedalier_mannequin"),
    ("Pédalier", "Automotive_ArchPDC_PedalierPosition", "Pédalier : chercher la position de H",
     "Cherche le point H du mannequin pour le talon et la pédale d'accélérateur importés : l'angle tibia-semelle fixe le genou, la cuisse rejoint la courbe de confort ; la hauteur d'assise est un résultat",
     "pedalier_position"),
    ("Pédalier", "Automotive_ArchPDC_PedalierRebuild", "Pédalier : reconstruire l'épure (esquisses CATIA)",
     "Reconstruit les esquisses (courbes exactes placées dans l'espace), les points 3D et les STEP d'un export CATIA",
     "pedalier_rebuild"),
    ("Colonnes", "Automotive_ArchPDC_Colonne", "Colonne : importer l'export CATIA",
     "Lit l'export de la colonne de direction (points A, B, C, D, volant, crémaillère, réglages) et trace les segments avec les mesures recalculées", "colonne"),
    ("Volant", "Automotive_ArchPDC_Volant", "Volant : zone d'implantation (H50)",
     "Calcule et trace la zone où doit se trouver le centre du volant pour le H50 (portée des bras, cuisse, genou et colonne) selon le point Hx, la hauteur d'assise et l'angle du volant",
     "volant"),
    ("Volant", "Automotive_ArchPDC_VolantPlage", "Volant : plage de réglage (hauteur + profondeur)",
     "Trace la plage de réglage que le volant doit couvrir en hauteur et en profondeur : deux axes de colonne et deux arcs autour du pivot, à partir des points haut tiré et bas poussé",
     "volant_plage"),
]


def ergonomy_path() -> str:
    """Dossier du module AutomotiveErgonomy (à côté de Automotive dans le dépôt, ou dans Mod) ; chaîne vide s'il est introuvable."""
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    candidates = [os.path.join(os.path.dirname(here), "AutomotiveErgonomy")]
    try:
        candidates.append(os.path.join(FreeCAD.getResourceDir(), "Mod", "AutomotiveErgonomy"))
    except Exception:
        pass
    for path in candidates:
        if os.path.isfile(os.path.join(path, "ergonomy_core", "pedalier.py")):
            return path
    return ""


def _ergonomy():
    path = ergonomy_path()
    if not path:
        raise RuntimeError("le module AutomotiveErgonomy est introuvable (attendu à côté de Automotive)")
    if path not in sys.path:
        sys.path.insert(0, path)
    from ergonomy_core import pedalier
    return pedalier


def _main_window():
    try:
        import FreeCADGui
        return FreeCADGui.getMainWindow()
    except Exception:
        return None


def _say(title: str, text: str, error: bool = False) -> None:
    FreeCAD.Console.PrintMessage("[ArchPDC] %s : %s\n" % (title, text.replace("\n", " ")))
    box = QtWidgets.QMessageBox.warning if error else QtWidgets.QMessageBox.information
    box(_main_window(), title, text)


def _doc():
    doc = FreeCAD.ActiveDocument
    if doc is None:
        doc = FreeCAD.newDocument("Architecture_PDC")
    return doc


def _ask_projet(values):
    """Boîte de saisie des paramètres du projet ; None si annulée. ``values`` : dictionnaire de ``projet`` (ou de ``projet_doc.get``)."""
    dialog = QtWidgets.QDialog(_main_window())
    dialog.setWindowTitle("Projet PDC : paramètres")
    form = QtWidgets.QFormLayout(dialog)
    note = QtWidgets.QLabel("Les valeurs des modèles CATIA sont génériques : renseignez celles du projet.")
    note.setWordWrap(True)
    form.addRow(note)
    hx = values["hx"] or (1300.0, -350.0, 500.0)
    fields = (("hx_x", "Point Hx du H50, X (vers l'arrière)", hx[0], -20000.0, 20000.0, " mm"), ("hx_y", "Point Hx, Y", hx[1], -20000.0, 20000.0, " mm"),
              ("hx_z", "Point Hx, Z", hx[2], -20000.0, 20000.0, " mm"), ("slide_angle", "Inclinaison de la glissière", values["slide_angle"], 0.0, 15.0, " °"),
              ("slide_step", "Cran de la glissière", values["slide_step"], 0.0, 100.0, " mm"),
              ("F05", "Décalage F05 vers l'avant", values["travel"]["F05"], 0.0, 400.0, " mm"), ("H05", "Décalage H05 vers l'avant", values["travel"]["H05"], 0.0, 400.0, " mm"),
              ("H95", "Décalage H95 vers l'arrière", values["travel"]["H95"], 0.0, 400.0, " mm"),
              ("up_x", "Déplacement haut, dX", values["riser_up"][0], -200.0, 200.0, " mm"), ("up_z", "Déplacement haut, dZ", values["riser_up"][1], -200.0, 200.0, " mm"),
              ("down_x", "Déplacement bas, dX", values["riser_down"][0], -200.0, 200.0, " mm"), ("down_z", "Déplacement bas, dZ", values["riser_down"][1], -200.0, 200.0, " mm"),
              ("seat", "Hauteur d'assise du H50", values["seat_height"], 100.0, 690.0, " mm"), ("w_bas", "Angle du volant, bas", values["wheel_angles"]["bas"], 5.0, 60.0, " °"),
              ("w_nom", "Angle du volant, nominal", values["wheel_angles"]["nominal"], 5.0, 60.0, " °"), ("w_haut", "Angle du volant, haut", values["wheel_angles"]["haut"], 5.0, 60.0, " °"))
    boxes = {}
    for key, label, value, low, high, unit in fields:
        box = QtWidgets.QDoubleSpinBox()
        box.setRange(low, high)
        box.setDecimals(3)
        box.setSuffix(unit)
        box.setValue(float(value))
        boxes[key] = box
        form.addRow(label + " :", box)
    buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    form.addRow(buttons)
    if dialog.exec_() != QtWidgets.QDialog.Accepted:
        return None
    v = {k: b.value() for k, b in boxes.items()}
    return {"hx": (v["hx_x"], v["hx_y"], v["hx_z"]), "slide_angle": v["slide_angle"], "slide_step": v["slide_step"], "travel": {"F05": v["F05"], "H05": v["H05"], "H95": v["H95"]},
            "riser_up": (v["up_x"], v["up_z"]), "riser_down": (v["down_x"], v["down_z"]), "seat_height": v["seat"],
            "wheel_angles": {"bas": v["w_bas"], "nominal": v["w_nom"], "haut": v["w_haut"]}}


def action_projet() -> None:
    _ergonomy()
    from ergonomy_core import projet, projet_doc
    doc = _doc()
    values = _ask_projet(projet_doc.get(doc))
    if values is None:
        return
    doc.openTransaction("Projet PDC")
    try:
        projet_doc.update(doc, values)
        points = projet.seat_points(projet_doc.get(doc))
    except Exception as exc:
        doc.abortTransaction()
        _say("Projet PDC", "Paramètres non appliqués : %s" % exc, error=True)
        return
    doc.commitTransaction()
    lines = ["%s : H nominal X %.1f / Z %.1f" % (name, pts["nominal"][0], pts["nominal"][1]) for name, pts in points.items()]
    _say("Projet PDC", "Projet instancié.%s%s" % (chr(10), chr(10).join(lines)))


def action_pedalier_import() -> None:
    pedalier = _ergonomy()
    paths, _f = QtWidgets.QFileDialog.getOpenFileNames(_main_window(), "Exports CATIA de l'ensemble pédalier", "", "Export CATIA (*.json);;Tous les fichiers (*)")
    if not paths:
        return
    doc = _doc()
    doc.openTransaction("Pédalier : import")
    try:
        text, created = pedalier.import_files(doc, list(paths))
    except Exception as exc:
        doc.abortTransaction()
        _say("Pédalier", "Import impossible : %s" % exc, error=True)
        return
    doc.commitTransaction()
    try:
        import FreeCADGui
        FreeCADGui.SendMsgToActiveView("ViewFit")
    except Exception:
        pass
    _say("Pédalier", "%d pédale(s) créée(s).\n%s" % (len(created), text))


def action_pedalier_mannequin() -> None:
    pedalier = _ergonomy()
    doc = _doc()
    doc.openTransaction("Pédalier : mannequin sur la pédale")
    try:
        sk = pedalier.place_mannequin(doc, None, "debut")
    except Exception as exc:
        doc.abortTransaction()
        _say("Pédalier", "Mannequin non posé : %s" % exc, error=True)
        return
    doc.commitTransaction()
    try:
        import FreeCADGui
        FreeCADGui.SendMsgToActiveView("ViewFit")
    except Exception:
        pass
    _say("Pédalier", "Mannequin %s posé : angle tibia-semelle %.1f°, semelle %.1f° (début de course)." % (sk.Profil, sk.AnkleAngle.Value, sk.SoleAngle.Value),
         error=bool(sk.Erreur))


def action_pedalier_position() -> None:
    pedalier = _ergonomy()
    doc = _doc()
    try:
        r = pedalier.search_position(doc)
    except Exception as exc:
        _say("Pédalier", "Recherche impossible : %s" % exc, error=True)
        return
    text = ("Point H trouvé : X %.1f mm, Z %.1f mm (repère véhicule).\n" % (r["hx"][0], r["hx"][1])
            + "Hauteur d'assise (résultat) : %.1f mm ; profondeur talon-H : %.1f mm ; angle tibia-semelle imposé : %.1f°." % (
                r["hauteur_assise"], r["profondeur_assise"], r["tibia_angle"]))
    if "ecart_glissiere" in r:
        text += "\nÉcart avec le H déduit de la glissière : %.1f mm." % r["ecart_glissiere"]
    if r.get("approximation"):
        text += "\n(Courbe de confort approchée par trois points : data/pedalier/courbe_confort.json est absent.)"
    text += "\n\nPoser le mannequin à ce point H ?"
    answer = QtWidgets.QMessageBox.question(_main_window(), "Pédalier : position de H", text)
    if answer != QtWidgets.QMessageBox.Yes:
        return
    doc.openTransaction("Pédalier : position de H")
    try:
        pedalier.search_position(doc, apply=True)
    except Exception as exc:
        doc.abortTransaction()
        _say("Pédalier", "Mannequin non posé : %s" % exc, error=True)
        return
    doc.commitTransaction()


def action_pedalier_rebuild() -> None:
    _ergonomy()
    from ergonomy_core import catia_export as X
    from ergonomy_core import catia_rebuild as R
    path, _f = QtWidgets.QFileDialog.getOpenFileName(_main_window(), "Export CATIA (JSON)", "", "Export CATIA (*.json);;Tous les fichiers (*)")
    if not path:
        return
    doc = _doc()
    doc.openTransaction("Pédalier : reconstruction")
    try:
        report = R.rebuild(doc, X.load(path), base_dir=path[:-len(".json")] + "_files" if path.endswith(".json") else None)
    except Exception as exc:
        doc.abortTransaction()
        _say("Pédalier", "Reconstruction impossible : %s" % exc, error=True)
        return
    doc.commitTransaction()
    text = "%d objet(s) créé(s), %d STEP relu(s)." % (len(report["created"]), len(report["steps"]))
    if report["missing"]:
        text += "\n\nNon reconstruit (CATIA ne l'a pas détaillé) :\n- " + "\n- ".join(report["missing"][:15])
    _say("Pédalier", text)


def _ask_plage(project):
    """Boîte de saisie de la plage de réglage du volant : points haut tiré et bas poussé (X, Z), Y du plan, angles de colonne et débattement ; None si annulée."""
    dialog = QtWidgets.QDialog(_main_window())
    dialog.setWindowTitle("Plage de réglage du volant")
    form = QtWidgets.QFormLayout(dialog)
    note = QtWidgets.QLabel("Les points haut tiré et bas poussé viennent des zones d'atteinte (courbe H95 2015, limite de confort F05) : valeurs génériques du modèle CATIA par défaut.")
    note.setWordWrap(True)
    form.addRow(note)
    hx = project["hx"] or (1300.0, -350.0, 500.0)
    angles = project["wheel_angles"]
    fields = (("ht_x", "Point haut tiré, X", 993.794, -20000.0, 20000.0, " mm"), ("ht_z", "Point haut tiré, Z", 878.442, -20000.0, 20000.0, " mm"),
              ("bp_x", "Point bas poussé, X", 967.257, -20000.0, 20000.0, " mm"), ("bp_z", "Point bas poussé, Z", 816.300, -20000.0, 20000.0, " mm"),
              ("y", "Plan Y", hx[1], -20000.0, 20000.0, " mm"), ("a_haut", "Angle de colonne, haut", angles["haut"], 5.0, 60.0, " °"),
              ("a_bas", "Angle de colonne, bas", angles["bas"], 5.0, 60.0, " °"), ("deb", "Débattement du volant", 50.0, 0.0, 300.0, " mm"))
    boxes = {}
    for key, label, value, low, high, unit in fields:
        box = QtWidgets.QDoubleSpinBox()
        box.setRange(low, high)
        box.setDecimals(3)
        box.setSuffix(unit)
        box.setValue(float(value))
        boxes[key] = box
        form.addRow(label + " :", box)
    buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    form.addRow(buttons)
    if dialog.exec_() != QtWidgets.QDialog.Accepted:
        return None
    return {k: b.value() for k, b in boxes.items()}


def action_volant_plage() -> None:
    _ergonomy()
    from ergonomy_core import projet_doc, volant_doc
    doc = _doc()
    values = _ask_plage(projet_doc.get(doc))
    if values is None:
        return
    doc.openTransaction("Plage de réglage du volant")
    try:
        text, _zone = volant_doc.build_plage(doc, values["y"], (values["ht_x"], values["ht_z"]), (values["bp_x"], values["bp_z"]), values["a_haut"], values["a_bas"], values["deb"])
    except Exception as exc:
        doc.abortTransaction()
        _say("Plage de réglage du volant", "Calcul impossible : %s" % exc, error=True)
        return
    doc.commitTransaction()
    try:
        import FreeCADGui
        FreeCADGui.SendMsgToActiveView("ViewFit")
    except Exception:
        pass
    _say("Plage de réglage du volant", text)


def action_colonne() -> None:
    _ergonomy()
    from ergonomy_core import colonne_doc
    path, _f = QtWidgets.QFileDialog.getOpenFileName(_main_window(), "Export CATIA de la colonne de direction", "", "Export CATIA (*.json);;Tous les fichiers (*)")
    if not path:
        return
    doc = _doc()
    doc.openTransaction("Colonne : import")
    try:
        text, _column = colonne_doc.import_file(doc, path)
    except Exception as exc:
        doc.abortTransaction()
        _say("Colonne de direction", "Import impossible : %s" % exc, error=True)
        return
    doc.commitTransaction()
    try:
        import FreeCADGui
        FreeCADGui.SendMsgToActiveView("ViewFit")
    except Exception:
        pass
    _say("Colonne de direction", text)


def _ask_volant(default_h):
    """Boîte de saisie : point Hx (X, Y, Z du véhicule), hauteur d'assise et angle du volant ; None si annulée."""
    dialog = QtWidgets.QDialog(_main_window())
    dialog.setWindowTitle("Zone d'implantation du volant (H50)")
    form = QtWidgets.QFormLayout(dialog)
    boxes = {}
    for key, label, value, low, high, unit in (("x", "Point Hx, X (vers l'arrière)", default_h[0], -20000.0, 20000.0, " mm"), ("y", "Point Hx, Y", default_h[1], -20000.0, 20000.0, " mm"),
                                               ("z", "Point Hx, Z", default_h[2], -20000.0, 20000.0, " mm"), ("seat", "Hauteur d'assise", 365.0, 100.0, 690.0, " mm"),
                                               ("angle", "Angle du volant", 29.0, 5.0, 60.0, " °")):
        box = QtWidgets.QDoubleSpinBox()
        box.setRange(low, high)
        box.setDecimals(3)
        box.setSuffix(unit)
        box.setValue(value)
        boxes[key] = box
        form.addRow(label + " :", box)
    buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    form.addRow(buttons)
    if dialog.exec_() != QtWidgets.QDialog.Accepted:
        return None
    return {k: b.value() for k, b in boxes.items()}


def action_volant() -> None:
    _ergonomy()
    from ergonomy_core import pedalier, volant_doc
    doc = _doc()
    group = pedalier.find_group(doc)
    from ergonomy_core import projet_doc
    project = projet_doc.get(doc)
    default_h = (1300.0, -350.0, 500.0)
    if project["hx"] is not None:
        default_h = tuple(project["hx"])
    elif group is not None and group.HPoint.Length > 0:
        default_h = (group.HPoint.x, group.HPoint.y, group.HPoint.z)
    values = _ask_volant(default_h)
    if values is None:
        return
    doc.openTransaction("Zone volant")
    try:
        text, _zone = volant_doc.build(doc, (values["x"], values["y"], values["z"]), values["seat"], {"angle_volant": values["angle"]}, project=projet_doc.get(doc))
    except Exception as exc:
        doc.abortTransaction()
        _say("Zone volant", "Calcul impossible : %s" % exc, error=True)
        return
    doc.commitTransaction()
    try:
        import FreeCADGui
        FreeCADGui.SendMsgToActiveView("ViewFit")
    except Exception:
        pass
    _say("Zone volant", text)


ACTIONS = {"volant_plage": action_volant_plage, "projet": action_projet, "pedalier_position": action_pedalier_position, "pedalier_import": action_pedalier_import, "pedalier_mannequin": action_pedalier_mannequin, "pedalier_rebuild": action_pedalier_rebuild,
           "colonne": action_colonne, "volant": action_volant}


class _PdcCommand:
    def __init__(self, label: str, tooltip: str, action: str) -> None:
        self._label = label
        self._tooltip = tooltip
        self._action = action

    def GetResources(self):
        return {"MenuText": self._label, "ToolTip": self._tooltip}

    def IsActive(self):
        return True

    def Activated(self):
        try:
            ACTIONS[self._action]()
        except Exception:
            FreeCAD.Console.PrintError("[ArchPDC] %s\n%s\n" % (self._label, traceback.format_exc()))
            _say(self._label, "Commande impossible, voir la console rapport.", error=True)


def make_pdc_commands() -> list[tuple[str, str, _PdcCommand]]:
    """Retourne la liste (groupe, cmd_id, instance commande) pour chaque commande PDC."""
    return [(group, cmd_id, _PdcCommand(label, tip, action)) for group, cmd_id, label, tip, action in PDC_DEFS]
