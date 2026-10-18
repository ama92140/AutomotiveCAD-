# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-
"""Importe les icônes CATIA des commandes du catalogue vers ``Gui/Resources/icons/catia/*.png``.

Les icônes CATIA sont des BMP 22x22 indexés dont le gris 0xC0C0C0 sert de fond transparent. Elles ne sont pas versionnées
(actifs de l'installation CATIA) : relancer ce script après un clonage. Usage, avec le Python de FreeCAD :

    "C:/Program Files/FreeCAD 1.1/bin/python.exe" AdvancedSurface/tools/import_catia_icons.py [dossier_icones_catia] [taille]
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

DEFAULT_SOURCE = r"C:\Program Files (x86)\Dassault Systemes\B21\intel_a\resources\graphic\icons\normal"
KEY = 0xFFC0C0C0


def main(source=DEFAULT_SOURCE, size=24):
    try:
        from PySide6 import QtCore, QtGui
    except ImportError:
        from PySide2 import QtCore, QtGui
    from FeatureCatalog import CATALOG, icon_name

    out = os.path.join(ROOT, "Gui", "Resources", "icons", "catia")
    os.makedirs(out, exist_ok=True)
    done, missing = [], []
    for entry in CATALOG:
        name = icon_name(entry)
        if not name:
            continue
        src = os.path.join(source, name + ".bmp")
        if not os.path.isfile(src):
            missing.append(name)
            continue
        image = QtGui.QImage(src).convertToFormat(QtGui.QImage.Format_ARGB32)
        _make_transparent(image)                                                  # fond gris -> transparent
        if size and size != image.width():
            image = image.scaled(size, size, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
        image.save(os.path.join(out, name + ".png"))
        done.append(name)
    print("%d icône(s) importée(s) dans %s" % (len(done), out))
    if missing:
        print("introuvables : %s" % ", ".join(sorted(set(missing))))


def _make_transparent(image):
    """Pixels de la couleur clé -> transparents ; les autres opaques (image ARGB32, modifiée en place)."""
    for y in range(image.height()):
        for x in range(image.width()):
            pixel = image.pixel(x, y)
            image.setPixel(x, y, 0x00000000 if pixel == KEY else (pixel | 0xFF000000))


if __name__ == "__main__":
    args = sys.argv[1:]
    main(args[0] if args else DEFAULT_SOURCE, int(args[1]) if len(args) > 1 else 24)
