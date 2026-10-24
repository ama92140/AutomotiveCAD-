# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
Copie les icônes de Rhino 4 utilisées par AdvancedSurface (FeatureCatalog.RHINO_ICONS) vers Gui/Resources/icons/rhino.

Les icônes de Rhino 4 sont des images 24 x 24 de l'aide (rhinov4.chm, dossier image/icons) : décompiler d'abord l'aide, par exemple
``7z x rhinov4.chm -ochm4``. Les fichiers copiés ne sont pas versionnés (voir .gitignore).

Usage : python import_rhino_icons.py <dossier chm4/image/icons>
"""

import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from FeatureCatalog import RHINO_ICONS  # noqa: E402

DEST = os.path.join(os.path.dirname(HERE), "Gui", "Resources", "icons", "rhino")


def main(source):
    os.makedirs(DEST, exist_ok=True)
    copied, missing = 0, []
    for name in sorted(set(RHINO_ICONS.values())):
        path = os.path.join(source, name + ".png")
        if os.path.isfile(path):
            shutil.copyfile(path, os.path.join(DEST, name + ".png"))
            copied += 1
        else:
            missing.append(name)
    print("%d icône(s) copiée(s) vers %s" % (copied, DEST))
    if missing:
        print("introuvable(s) : %s" % ", ".join(missing))
    return 0 if not missing else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
