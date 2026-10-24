# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Rangement des barres d'outils de la fenêtre FreeCAD

Les barres standard de FreeCAD (Vue, Structure, Navigation) occupent une rangée à elles seules sous celle des fichiers et des
macros. ``tidy_toolbars`` les remonte sur la première rangée (là où il reste de la place) et fait tenir toutes les barres de
l'atelier sur une rangée qui suit. L'opération est faite une seule fois à la première activation de l'atelier (paramètre
``ToolbarsTidied``) et à la demande avec la commande « Ranger les barres d'outils ».
"""

import FreeCAD as App

try:
    from PySide import QtCore, QtWidgets
except ImportError:                                           # pragma: no cover
    try:
        from PySide6 import QtCore, QtWidgets
    except ImportError:
        from PySide2 import QtCore, QtWidgets

PARAM_PATH = "User parameter:BaseApp/Preferences/Mod/AdvancedSurface"
STANDARD_TOOLBARS = ("View", "Structure", "Navigation")       # barres FreeCAD remontées sur la première rangée
WORKBENCH_PREFIX = "Advanced Surface"


def tidy_toolbars(window):
    """Remonte les barres standard sur la première rangée et aligne les barres de l'atelier sur une seule rangée ;
    renvoie le nombre de barres déplacées."""
    top = QtCore.Qt.TopToolBarArea
    moved = 0
    standard = [tb for tb in window.findChildren(QtWidgets.QToolBar) if tb.objectName() in STANDARD_TOOLBARS
                and window.toolBarArea(tb) == top]
    for tb in standard:
        if window.toolBarBreak(tb):
            window.removeToolBarBreak(tb)
            moved += 1
    ours = [tb for tb in window.findChildren(QtWidgets.QToolBar) if tb.objectName().startswith(WORKBENCH_PREFIX)
            and window.toolBarArea(tb) == top]
    ours.sort(key=lambda tb: (tb.geometry().y(), tb.geometry().x()))
    for index, tb in enumerate(ours):
        has_break = window.toolBarBreak(tb)
        if index == 0 and not has_break:
            window.insertToolBarBreak(tb)                     # the workbench row starts on its own row
            moved += 1
        elif index > 0 and has_break:
            window.removeToolBarBreak(tb)
            moved += 1
    return moved


def _main_window():
    import FreeCADGui as Gui
    return Gui.getMainWindow()


def tidy_once():
    """À la première activation de l'atelier : range les barres puis mémorise que c'est fait."""
    params = App.ParamGet(PARAM_PATH)
    if params.GetBool("ToolbarsTidied", False):
        return 0
    try:
        count = tidy_toolbars(_main_window())
    except Exception as exc:                                  # the interface is not available (console, tests)
        App.Console.PrintWarning("[AdvancedSurface] Rangement des barres d'outils impossible : %s\n" % exc)
        return 0
    params.SetBool("ToolbarsTidied", True)
    return count


def schedule_tidy_once():
    """Planifie le rangement après la création des barres de l'atelier (boucle d'événements Qt)."""
    try:
        QtCore.QTimer.singleShot(0, tidy_once)
    except Exception:
        pass


class TidyToolbarsCommand:
    def GetResources(self):
        return {"MenuText": "Ranger les barres d'outils",
                "ToolTip": "Remonte les barres Vue, Structure et Navigation sur la première rangée et aligne les barres de l'atelier"}

    def Activated(self):
        try:
            count = tidy_toolbars(_main_window())
            App.Console.PrintMessage("[AdvancedSurface] Barres d'outils rangées (%d changement(s))\n" % count)
        except Exception as exc:
            App.Console.PrintError("[AdvancedSurface] Rangement des barres d'outils impossible : %s\n" % exc)

    def IsActive(self):
        return True
