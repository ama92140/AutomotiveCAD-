# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-
"""Extrait les icônes de NX (``UGII/ugres.dll``) vers des fichiers PNG.

``ugres.dll`` contient 9315 bitmaps (DIB 4 bits, fond gris 0xC0C0C0 = transparent) et deux listes de noms
(``BMPINDEX`` : ``LARGENAMELIST`` pour les identifiants 1..N, ``SMALLNAMELIST`` pour les suivants). Les icônes « large »
font en général 24 px, les « small » 16 px. Les icônes de NX sont des actifs de l'installation : elles ne sont pas versionnées
(voir ``.gitignore``) ; relancer ce script après un clonage. Windows uniquement (ressources lues avec kernel32).

Usage, avec le Python de FreeCAD :

    python import_nx_icons.py --all  [dossier_sortie]          # toutes les icônes + index.json (consultation)
    python import_nx_icons.py --catalog                         # seulement celles du catalogue (NX_ICONS) -> Gui/Resources/icons/nx
    python import_nx_icons.py --find mot [mot ...]              # noms d'icônes contenant les mots

Variables d'environnement : ``NX_UGRES`` (chemin de ugres.dll).
"""
import ctypes
import json
import os
import struct
import sys
from ctypes import wintypes

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

DEFAULT_DLL = r"C:\Program Files (x86)\UGS\NX 6.0\UGII\ugres.dll"
DEFAULT_ALL_OUT = r"C:\Users\ama92\source\DeveloppementIA\NX\icons"
KEY = 0xFFC0C0C0


class Resources:
    """Lecture des ressources BITMAP / BMPINDEX d'une DLL (sans l'exécuter)."""

    def __init__(self, dll=None):
        self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        k = self.k
        k.LoadLibraryExW.restype = wintypes.HMODULE
        k.LoadLibraryExW.argtypes = [wintypes.LPCWSTR, wintypes.HANDLE, wintypes.DWORD]
        k.FindResourceW.restype = wintypes.HANDLE
        k.FindResourceW.argtypes = [wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p]
        k.LoadResource.restype = wintypes.HANDLE
        k.LoadResource.argtypes = [wintypes.HMODULE, wintypes.HANDLE]
        k.LockResource.restype = ctypes.c_void_p
        k.LockResource.argtypes = [wintypes.HANDLE]
        k.SizeofResource.restype = wintypes.DWORD
        k.SizeofResource.argtypes = [wintypes.HMODULE, wintypes.HANDLE]
        path = dll or os.environ.get("NX_UGRES", DEFAULT_DLL)
        self.handle = k.LoadLibraryExW(path, None, 0x2)                    # LOAD_LIBRARY_AS_DATAFILE
        if not self.handle:
            raise OSError("ugres.dll introuvable ou illisible : %s" % path)

    def get(self, rtype, name):
        t = ctypes.c_wchar_p(rtype) if isinstance(rtype, str) else ctypes.c_void_p(rtype)
        n = ctypes.c_wchar_p(name) if isinstance(name, str) else ctypes.c_void_p(name)
        r = self.k.FindResourceW(self.handle, n, t)
        if not r:
            return None
        return ctypes.string_at(self.k.LockResource(self.k.LoadResource(self.handle, r)), self.k.SizeofResource(self.handle, r))

    def names(self):
        """{'large': [...], 'small': [...]} : le nom n°i de chaque liste correspond au bitmap d'identifiant base + i + 1."""
        out = {}
        for key, label in (("LARGENAMELIST", "large"), ("SMALLNAMELIST", "small")):
            data = self.get("BMPINDEX", key)
            out[label] = [x.decode("latin-1") for x in data[4:].split(b"\x00") if x]
        return out

    def bitmap_file(self, bitmap_id):
        """Octets d'un fichier .bmp pour le bitmap ``bitmap_id`` (None s'il n'existe pas)."""
        d = self.get(2, bitmap_id)
        if d is None:
            return None
        header, _w, _h, _planes, bpp, _comp, _size, _xp, _yp, used, _imp = struct.unpack("<IiiHHIIiiII", d[:40])
        colors = used or (1 << bpp if bpp <= 8 else 0)
        return b"BM" + struct.pack("<IHHI", 14 + len(d), 0, 0, 14 + header + 4 * colors) + d


def to_image(bmp_bytes):
    """QImage ARGB32 avec le gris de fond rendu transparent."""
    from PySide6 import QtGui
    image = QtGui.QImage.fromData(bmp_bytes, "BMP").convertToFormat(QtGui.QImage.Format_ARGB32)
    for y in range(image.height()):
        for x in range(image.width()):
            pixel = image.pixel(x, y)
            image.setPixel(x, y, 0x00000000 if pixel == KEY else (pixel | 0xFF000000))
    return image


def icon_ids(resources, names):
    """{(taille, nom): identifiant de bitmap} pour toutes les icônes nommées."""
    count = len(names["large"])
    out = {}
    for i, n in enumerate(names["large"]):
        out[("large", n)] = i + 1
    for i, n in enumerate(names["small"]):
        out[("small", n)] = count + i + 1
    return out


def export_all(out_dir=DEFAULT_ALL_OUT):
    res = Resources()
    names = res.names()
    ids = icon_ids(res, names)
    index = {"large": {}, "small": {}}
    for (size, name), bid in ids.items():
        data = res.bitmap_file(bid)
        if data is None:
            continue
        folder = os.path.join(out_dir, size)
        os.makedirs(folder, exist_ok=True)
        image = to_image(data)
        image.save(os.path.join(folder, name + ".png"))
        index[size][name] = {"id": bid, "w": image.width(), "h": image.height()}
    with open(os.path.join(out_dir, "index.json"), "w", encoding="utf-8") as fh:
        json.dump(index, fh, indent=0)
    print("%d grandes et %d petites icônes exportées dans %s" % (len(index["large"]), len(index["small"]), out_dir))


def export_catalog(size=24):
    from FeatureCatalog import all_nx_icon_names
    out = os.path.join(ROOT, "Gui", "Resources", "icons", "nx")
    os.makedirs(out, exist_ok=True)
    res = Resources()
    names = res.names()
    ids = icon_ids(res, names)
    done, missing = [], []
    for name in all_nx_icon_names():
        bid = ids.get(("large", name)) or ids.get(("small", name))
        data = res.bitmap_file(bid) if bid else None
        if data is None:
            missing.append(name)
            continue
        image = to_image(data)
        if size and image.width() != size:
            from PySide6 import QtCore
            image = image.scaled(size, size, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
        image.save(os.path.join(out, name + ".png"))
        done.append(name)
    print("%d icône(s) NX importée(s) dans %s" % (len(done), out))
    if missing:
        print("introuvables : %s" % ", ".join(sorted(set(missing))))


def find(words):
    names = Resources().names()
    for size in ("large", "small"):
        hits = [n for n in names[size] if all(w.lower() in n.lower() for w in words)]
        print("%s (%d) : %s" % (size, len(hits), ", ".join(hits[:200])))


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["--all"]:
        export_all(args[1] if len(args) > 1 else DEFAULT_ALL_OUT)
    elif args[:1] == ["--catalog"]:
        export_catalog()
    elif args[:1] == ["--find"]:
        find(args[1:])
    else:
        print(__doc__)
