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
    default_h = (1300.0, -350.0, 500.0)
    if group is not None and group.HPoint.Length > 0:
        default_h = (group.HPoint.x, group.HPoint.y, group.HPoint.z)
    values = _ask_volant(default_h)
    if values is None:
        return
    doc.openTransaction("Zone volant")
    try:
        text, _zone = volant_doc.build(doc, (values["x"], values["y"], values["z"]), values["seat"], {"angle_volant": values["angle"]})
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


ACTIONS = {"pedalier_position": action_pedalier_position, "pedalier_import": action_pedalier_import, "pedalier_mannequin": action_pedalier_mannequin, "pedalier_rebuild": action_pedalier_rebuild,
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
