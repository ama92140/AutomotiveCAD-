# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Dialogues flottants

Dans FreeCAD, une boîte de dialogue de commande s'ouvre par défaut dans le panneau « Tâches » ancré à gauche ou à
droite. Comme dans CATIA, ``show_panel`` l'ouvre à la place dans une fenêtre flottante, non modale (la sélection dans la
vue 3D reste possible), qui retient sa position et sa taille. Fonctionne avec tout panneau de tâche FreeCAD (objet avec
``form``, ``accept()``, ``reject()``) : les panneaux historiques en profitent aussi.

Préférence : ``User parameter:BaseApp/Preferences/Mod/AdvancedSurface`` / ``FloatingDialogs`` (booléen, vrai par défaut).
"""

import FreeCAD as App

try:                                              # FreeCAD 1.x fournit « PySide » ; Qt6 / Qt5 en repli
    from PySide import QtWidgets, QtCore
except ImportError:                               # pragma: no cover - dépend de l'environnement
    try:
        from PySide6 import QtWidgets, QtCore
    except ImportError:
        from PySide2 import QtWidgets, QtCore

PARAM_PATH = "User parameter:BaseApp/Preferences/Mod/AdvancedSurface"
_DEFAULT_SIZE = (440, 560)

_OPEN = None                                      # un seul dialogue de commande à la fois (comme CATIA)


def _params():
    return App.ParamGet(PARAM_PATH)


def floating_enabled():
    try:
        return bool(_params().GetBool("FloatingDialogs", True))
    except Exception:
        return True


class FloatingDialog(QtWidgets.QDialog):
    """Fenêtre flottante autour du formulaire d'un panneau de tâche."""

    def __init__(self, panel, parent=None):
        super().__init__(parent)
        self.panel = panel
        self._finished = False
        self.setWindowFlags(QtCore.Qt.Tool | QtCore.Qt.WindowTitleHint | QtCore.Qt.WindowCloseButtonHint)
        self.setModal(False)
        self.setWindowTitle(str(getattr(panel.form, "windowTitle", lambda: "Advanced Surface")()))
        root = QtWidgets.QVBoxLayout(self)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        scroll.setWidget(panel.form)
        root.addWidget(scroll, 1)
        row = QtWidgets.QHBoxLayout()
        self.ok_btn = QtWidgets.QPushButton("OK")
        self.preview_btn = QtWidgets.QPushButton("Aperçu")
        self.cancel_btn = QtWidgets.QPushButton("Annuler")
        self.ok_btn.setDefault(True)
        row.addStretch(1)
        for b in (self.ok_btn, self.preview_btn, self.cancel_btn):
            row.addWidget(b)
        root.addLayout(row)
        self.preview_btn.setVisible(callable(getattr(panel, "recompute", None)))
        self.ok_btn.clicked.connect(self._ok)
        self.preview_btn.clicked.connect(self._preview)
        self.cancel_btn.clicked.connect(self._cancel)
        self._restore_geometry()

    # -- actions -----------------------------------------------------------------------------------------------
    def _ok(self):
        if self.panel.accept() is not False:                    # False : le panneau reste ouvert (diagnostics visibles)
            self._finish()

    def _preview(self):
        try:
            self.panel._write_all()
            self.panel.recompute()
        except Exception as exc:
            App.Console.PrintWarning("[AdvancedSurface] Aperçu : %s\n" % exc)

    def _cancel(self):
        self.panel.reject()
        self._finish()

    def _finish(self):
        global _OPEN
        self._finished = True
        self._save_geometry()
        if _OPEN is self:
            _OPEN = None
        self.close()

    def closeEvent(self, event):                                # croix de la fenêtre = Annuler
        if not self._finished:
            self._finished = True
            self._save_geometry()
            try:
                self.panel.reject()
            except Exception as exc:
                App.Console.PrintWarning("[AdvancedSurface] Annulation : %s\n" % exc)
            global _OPEN
            if _OPEN is self:
                _OPEN = None
        super().closeEvent(event)

    # -- position et taille ------------------------------------------------------------------------------------
    def _restore_geometry(self):
        p = _params()
        w = int(p.GetInt("DialogWidth", _DEFAULT_SIZE[0]))
        h = int(p.GetInt("DialogHeight", _DEFAULT_SIZE[1]))
        self.resize(max(w, 300), max(h, 240))
        x, y = int(p.GetInt("DialogX", -1)), int(p.GetInt("DialogY", -1))
        if x >= 0 and y >= 0 and self._on_screen(x, y):
            self.move(x, y)

    @staticmethod
    def _on_screen(x, y):
        try:
            screens = QtWidgets.QApplication.screens()
            return any(s.availableGeometry().contains(x + 20, y + 20) for s in screens)
        except Exception:
            return True

    def _save_geometry(self):
        try:
            p = _params()
            p.SetInt("DialogX", int(self.x()))
            p.SetInt("DialogY", int(self.y()))
            p.SetInt("DialogWidth", int(self.width()))
            p.SetInt("DialogHeight", int(self.height()))
        except Exception:
            pass


def show_panel(panel, gui, nested_in=None):
    """Ouvre ``panel`` : fenêtre flottante si la préférence est active, sinon panneau Tâches de FreeCAD.

    ``nested_in`` (widget d'un panneau ouvert) : fenêtre fille, ouverte sans annuler la fenêtre courante."""
    global _OPEN
    if nested_in is not None:
        if not floating_enabled():
            raise RuntimeError("la création imbriquée demande les dialogues flottants (préférence FloatingDialogs)")
        dialog = FloatingDialog(panel, nested_in.window())
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        return dialog
    if not floating_enabled():
        gui.Control.showDialog(panel)
        return None
    try:
        if QtWidgets.QApplication.instance() is None:             # pas d'application Qt (console, tests) : mode historique
            raise RuntimeError("no QApplication")
        dialog = FloatingDialog(panel, gui.getMainWindow())
    except Exception:                                           # Qt ou fenêtre principale indisponibles : mode historique
        gui.Control.showDialog(panel)
        return None
    if _OPEN is not None:
        try:
            _OPEN._cancel()                                      # une seule commande active : l'ancienne est annulée
        except Exception:
            _OPEN = None
    _OPEN = dialog
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()
    return dialog


def show(panel):
    """Raccourci : ouvre ``panel`` avec FreeCADGui (mode flottant ou panneau Tâches selon la préférence)."""
    import FreeCADGui as Gui
    return show_panel(panel, Gui)
