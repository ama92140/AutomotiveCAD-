# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
Automotive Ergonomy — commandes de l'interface

Une commande FreeCAD par ligne du catalogue (ergonomy_core.catalog) ; chaque commande interroge l'utilisateur puis appelle les fabriques
de ergonomy_core.builders. Les messages sont en français.
"""

import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui

from ergonomy_core import builders as B
from ergonomy_core import catalog as C
from ergonomy_core import paths as P

try:
    from PySide import QtWidgets
except ImportError:                                    # pragma: no cover
    try:
        from PySide6 import QtWidgets
    except ImportError:
        from PySide2 import QtWidgets

ICON_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Gui", "Resources", "icons")
_REGISTERED = False


def _main_window():
    try:
        return Gui.getMainWindow()
    except Exception:
        return None


def _info(title, text):
    QtWidgets.QMessageBox.information(_main_window(), title, text)


def _warn(title, text):
    QtWidgets.QMessageBox.warning(_main_window(), title, text)


def _doc():
    doc = App.ActiveDocument
    if doc is None:
        _warn(C.WORKBENCH_TITLE, "Aucun document actif : créez ou ouvrez un document.")
    return doc


def _selected_objects():
    return [s.Object for s in Gui.Selection.getSelectionEx()]


def _point_of_selection():
    """Position du premier sommet sélectionné, ou None."""
    for sel in Gui.Selection.getSelectionEx():
        if sel.SubObjects and sel.SubObjects[0].ShapeType == "Vertex":
            return sel.SubObjects[0].Point
        if sel.Object.Shape.Vertexes and len(sel.Object.Shape.Vertexes) == 1:
            return B.reference_point_of(sel.Object)
    return None


# ---------------------------------------------------------------------------
# Poste de conduite
# ---------------------------------------------------------------------------

def pdc_define(arg=""):
    doc = _doc()
    if doc is None:
        return
    if B.find_pdc(doc) is not None:
        _warn("Poste de conduite", "Ce document contient déjà un poste de conduite : modifiez ses propriétés (point H, point talon, volant).")
        return
    doc.openTransaction("Poste de conduite")
    try:
        pdc = B.create_pdc(doc, h_point=_point_of_selection() or (0.0, 0.0, 0.0))
        doc.commitTransaction()
    except Exception:
        doc.abortTransaction()
        raise
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(pdc)
    _info("Poste de conduite", "Poste créé. Le point talon et le centre du volant sont des valeurs provisoires : "
                               "modifiez-les dans les propriétés de « %s »." % pdc.Label)


def pdc_report(arg=""):
    doc = _doc()
    if doc is None:
        return
    pdc = B.find_pdc(doc)
    if pdc is None:
        _warn("Poste de conduite", "Aucun poste de conduite dans ce document : utilisez d'abord « Définir le poste de conduite ».")
        return
    _metrics, text = B.pdc_report(pdc)
    App.Console.PrintMessage(text + "\n")
    _info("Bilan du poste de conduite", text)


# ---------------------------------------------------------------------------
# Mannequins
# ---------------------------------------------------------------------------

def _choose(title, label, items):
    """Une entrée parmi ``items`` (liste de textes) choisie dans une liste ; None si l'utilisateur annule."""
    value, ok = QtWidgets.QInputDialog.getItem(_main_window(), title, label, items, 0, False)
    return value if ok else None


def _import_body(rank):
    doc = _doc()
    if doc is None:
        return
    profiles = {p: v for p, v in P.available_profiles(rank).items() if v["bodies"]}
    if not profiles:
        _warn("Mannequins RG%s" % rank, "Aucun fichier de mannequin du rang %s trouvé dans « %s ».\nDéposez les fichiers STEP dans le dossier "
                                         "data du workbench ou indiquez le dossier dans le paramètre ErgoDataPath." % (rank, P.ergo_data_root()))
        return
    entries = [(e["label"], profile, e) for profile, v in profiles.items() for e in v["bodies"]]
    label = _choose("Mannequin RG%s" % rank, "Mannequin à importer :", [e[0] for e in entries])
    if label is None:
        return
    _label, profile, entry = next(e for e in entries if e[0] == label)
    doc.openTransaction("Mannequin RG%s" % rank)
    try:
        obj = B.import_mannequin(doc, rank, profile, entry)
        doc.commitTransaction()
    except Exception as exc:
        doc.abortTransaction()
        _warn("Mannequin RG%s" % rank, "Import impossible : %s" % exc)
        return
    Gui.SendMsgToActiveView("ViewFit")
    App.Console.PrintMessage("[Automotive Ergonomy] %s importé sur le point H du poste de conduite.\n" % obj.Label)


def _import_refs(rank):
    doc = _doc()
    if doc is None:
        return
    profiles = {p: v for p, v in P.available_profiles(rank).items() if v["refs"]}
    if not profiles:
        _warn("Mannequins RG%s" % rank, "Aucun point de repère du rang %s trouvé dans « %s »." % (rank, P.ergo_data_root()))
        return
    profile = _choose("Repères RG%s" % rank, "Percentile :", list(profiles))
    if profile is None:
        return
    doc.openTransaction("Repères RG%s" % rank)
    try:
        created = B.import_references(doc, rank, profile)
        doc.commitTransaction()
    except Exception as exc:
        doc.abortTransaction()
        _warn("Repères RG%s" % rank, "Import impossible : %s" % exc)
        return
    App.Console.PrintMessage("[Automotive Ergonomy] %d repère(s) importé(s) pour RG%s %s.\n" % (len(created), rank, profile))


def _place(rank):
    doc = _doc()
    if doc is None:
        return
    objects = B.mannequin_objects(_selected_objects(), rank) or B.mannequin_objects(doc.Objects, rank)
    if not objects:
        _warn("Mannequins RG%s" % rank, "Aucun mannequin du rang %s dans le document." % rank)
        return
    h = B.h_point_of(doc)
    doc.openTransaction("Placer au point H")
    count = B.place_mannequins(objects, h, rank)
    doc.commitTransaction()
    doc.recompute()
    App.Console.PrintMessage("[Automotive Ergonomy] %d mannequin(s) placé(s) sur le point H (%.1f, %.1f, %.1f).\n" % (count, h.x, h.y, h.z))


def rg_dispatch(action):
    def run(arg):
        {"import": _import_body, "refs": _import_refs, "place": _place}[action](int(arg))
    return run


# ---------------------------------------------------------------------------
# Accessibilité
# ---------------------------------------------------------------------------

def access_reach(arg=""):
    doc = _doc()
    if doc is None:
        return
    center = _point_of_selection()
    if center is None:
        center = B.h_point_of(doc)
        App.Console.PrintMessage("[Automotive Ergonomy] Aucun point sélectionné : centre de la zone sur le point H.\n")
    radius, ok = QtWidgets.QInputDialog.getDouble(_main_window(), "Zone d'atteinte", "Rayon d'atteinte (mm) :", 700.0, 50.0, 3000.0, 1)
    if not ok:
        return
    doc.openTransaction("Zone d'atteinte")
    try:
        B.make_reach_sphere(doc, center, radius)
        doc.commitTransaction()
    except Exception as exc:
        doc.abortTransaction()
        _warn("Zone d'atteinte", str(exc))


def access_clearance(arg=""):
    doc = _doc()
    if doc is None:
        return
    chosen = [o for o in _selected_objects() if hasattr(o, "Shape")]
    if len(chosen) != 2:
        _warn("Distance de dégagement", "Sélectionnez exactement deux objets (%d sélectionné(s))." % len(chosen))
        return
    doc.openTransaction("Distance de dégagement")
    try:
        distance, _segment = B.clearance(doc, chosen[0], chosen[1])
        doc.commitTransaction()
    except Exception as exc:
        doc.abortTransaction()
        _warn("Distance de dégagement", str(exc))
        return
    _info("Distance de dégagement", "Distance minimale entre « %s » et « %s » : %.2f mm." % (chosen[0].Label, chosen[1].Label, distance))


def _mannequin2d(create=False):
    doc = _doc()
    if doc is None:
        return None, None
    obj = B.find_mannequin2d(doc)
    if obj is None and create:
        obj = B.create_mannequin2d(doc)
    return doc, obj


def m2d_params(arg=""):
    doc = _doc()
    if doc is None:
        return
    from ErgonomyPanels import Mannequin2DDialog
    dialog = Mannequin2DDialog(doc, _main_window())
    dialog.exec_() if hasattr(dialog, "exec_") else dialog.exec()


def m2d_import(arg=""):
    doc, obj = _mannequin2d(create=True)
    if doc is None:
        return
    doc.openTransaction("Mannequin 2D (import JSON)")
    path, errors = B.import_mannequin2d(obj)
    if errors:
        doc.abortTransaction()
        _warn("Mannequin 2D", "Import refusé (%s) :\n- %s" % (path, "\n- ".join(errors)))
        return
    doc.commitTransaction()
    App.Console.PrintMessage("[Automotive Ergonomy] Paramètres du mannequin 2D lus dans %s.\n" % path)


def m2d_export(arg=""):
    doc, obj = _mannequin2d(create=True)
    if doc is None:
        return
    path = B.export_mannequin2d(obj)
    App.Console.PrintMessage("[Automotive Ergonomy] Paramètres du mannequin 2D écrits dans %s.\n" % path)
    _info("Mannequin 2D", "Paramètres écrits dans :\n%s" % path)


def m2d_skeleton(arg=""):
    doc = _doc()
    if doc is None:
        return
    doc.openTransaction("Squelette du mannequin 2D")
    obj = B.sync_skeleton(doc)
    doc.commitTransaction()
    if obj.Erreur:
        _warn("Squelette du mannequin 2D", obj.Erreur + "\n\nAjustez le point H, le point talon, la main ou l'angle semelle-tibia dans les propriétés de l'objet.")
        return
    App.Console.PrintMessage("[Automotive Ergonomy] Squelette du mannequin 2D (%s) : angle de semelle %.1f deg.\n" % (obj.Profil, obj.SoleAngle.Value))
    B.show_skeleton(obj)
    try:
        import FreeCADGui as Gui
        Gui.updateGui()
        Gui.SendMsgToActiveView("ViewFit")
        box = obj.Shape.BoundBox
        view = obj.ViewObject
        App.Console.PrintMessage("[Automotive Ergonomy] Diagnostic : %d segments, visible=%s, boite X %.0f..%.0f Z %.0f..%.0f, document actif=%s, document du squelette=%s.\n"
                                 % (len(obj.Shape.Edges), getattr(view, "Visibility", "pas de vue"), box.XMin, box.XMax, box.ZMin, box.ZMax,
                                    App.ActiveDocument.Name if App.ActiveDocument else "aucun", obj.Document.Name))
    except Exception as exc:
        App.Console.PrintWarning("[Automotive Ergonomy] Diagnostic impossible : %s\n" % exc)


def catia_import(arg=""):
    from ergonomy_core import catia_export as X
    doc = _doc()
    if doc is None:
        return
    path, _filter = QtWidgets.QFileDialog.getOpenFileName(_main_window(), "Export CATIA (JSON)", "", "Export CATIA (*.json);;Tous les fichiers (*)")
    if not path:
        return
    try:
        data = X.load(path)
    except ValueError as exc:
        _warn("Export CATIA", str(exc))
        return
    found, missing, errors = X.mannequin2d_values(data)
    text = X.summary(data)
    if errors:
        _warn("Export CATIA", text + "\n\nParamètres du mannequin 2D refusés :\n- " + "\n- ".join(errors))
        return
    if found:
        obj = B.find_mannequin2d(doc) or B.create_mannequin2d(doc)
        doc.openTransaction("Mannequin 2D (export CATIA)")
        B.apply_mannequin2d(obj, found)
        doc.commitTransaction()
    text += "\n\nMannequin 2D : %d paramètre(s) appliqué(s)" % len(found) + (" ; absents de l'export : %s." % ", ".join(missing) if missing else ".")
    App.Console.PrintMessage("[Automotive Ergonomy] " + text.replace("\n", " ") + "\n")
    _info("Export CATIA", text)


def catia_rebuild(arg=""):
    """Reconstruit dans le document les esquisses (courbes exactes placées dans l'espace), éléments 3D et STEP d'un export CATIA (macro v3)."""
    from ergonomy_core import catia_export as X
    from ergonomy_core import catia_rebuild as R
    doc = _doc()
    if doc is None:
        return
    path, _filter = QtWidgets.QFileDialog.getOpenFileName(_main_window(), "Export CATIA (JSON)", "", "Export CATIA (*.json);;Tous les fichiers (*)")
    if not path:
        return
    try:
        data = X.load(path)
    except ValueError as exc:
        _warn("Reconstruction CATIA", str(exc))
        return
    doc.openTransaction("Reconstruction CATIA")
    try:
        report = R.rebuild(doc, data, base_dir=os.path.dirname(path) + os.sep + os.path.basename(path)[:-len(".json")] + "_files" if path.endswith(".json") else None)
    except Exception as exc:
        doc.abortTransaction()
        _warn("Reconstruction CATIA", "Reconstruction impossible : %s" % exc)
        return
    doc.commitTransaction()
    text = "%d objet(s) créé(s), %d fichier(s) STEP relu(s)." % (len(report["created"]), len(report["steps"]))
    if report["missing"]:
        text += "\n\nNon reconstruit (CATIA ne l'a pas détaillé) :\n- " + "\n- ".join(report["missing"][:20])
    App.Console.PrintMessage("[Automotive Ergonomy] " + text.replace("\n", " ") + "\n")
    try:
        import FreeCADGui as Gui
        Gui.SendMsgToActiveView("ViewFit")
    except Exception:
        pass
    _info("Reconstruction CATIA", text)


HANDLERS = {"catia_rebuild": catia_rebuild, "m2d_skeleton": m2d_skeleton, "catia_import": catia_import, "pdc_define": pdc_define, "m2d_params": m2d_params, "m2d_import": m2d_import, "m2d_export": m2d_export, "pdc_report": pdc_report, "access_reach": access_reach, "access_clearance": access_clearance}
for _rank in (1, 2):
    for _action in ("import", "refs", "place"):
        HANDLERS["rg%d_%s" % (_rank, _action)] = (lambda a: (lambda arg="": rg_dispatch(a)(arg)))(_action)


class _Command:
    def __init__(self, command):
        self.command = command

    def GetResources(self):
        subset = C.SUBSET_BY_KEY[self.command.subset]
        icon = os.path.join(ICON_DIR, (self.command.icon or subset.icon) + ".svg")
        return {"Pixmap": icon, "MenuText": self.command.label, "ToolTip": self.command.tooltip}

    def Activated(self):
        try:
            HANDLERS[self.command.key](self.command.arg)
        except Exception as exc:
            App.Console.PrintError("[Automotive Ergonomy] %s : %s\n%s\n" % (self.command.label, exc, traceback.format_exc()))
            _warn(self.command.label, "La commande a échoué : %s" % exc)

    def IsActive(self):
        return App.ActiveDocument is not None


def register_commands():
    global _REGISTERED
    if _REGISTERED:
        return
    for command in C.BY_KEY.values():
        Gui.addCommand(command.name, _Command(command))
    _REGISTERED = True
