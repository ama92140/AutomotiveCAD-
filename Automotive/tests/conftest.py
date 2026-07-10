# -*- coding: utf-8 -*-
"""Configuration pytest pour le workbench Automotive.

Les tests sont headless : ils n'importent jamais ``FreeCADGui`` ni Qt.
Ils doivent être exécutés dans un interpréteur Python qui fournit le
module ``FreeCAD`` (typiquement via ``freecadcmd``).

Ce conftest :
- insère la racine du module Automotive dans ``sys.path`` afin que les
  imports absolus (``from features.obj_vehicle import …``, ``from ai
  import cdc_store``…) fonctionnent comme en exécution réelle,
- fournit une fixture ``fresh_doc`` qui crée un document FreeCAD isolé
  par test et le ferme à la fin.
"""

from __future__ import annotations

import os
import sys

import pytest

_TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
_AUTOMOTIVE_ROOT = os.path.abspath(os.path.join(_TESTS_DIR, os.pardir))

if _AUTOMOTIVE_ROOT not in sys.path:
    sys.path.insert(0, _AUTOMOTIVE_ROOT)

try:
    import FreeCAD  # noqa: F401
except ImportError as exc:  # pragma: no cover
    raise RuntimeError(
        "Les tests Automotive doivent être lancés avec un interpréteur "
        "Python qui expose le module FreeCAD (ex. freecadcmd)."
    ) from exc


@pytest.fixture()
def fresh_doc():
    """Crée un document FreeCAD vierge et le ferme en fin de test."""
    import FreeCAD

    doc = FreeCAD.newDocument("AutomotiveTest")
    try:
        yield doc
    finally:
        try:
            FreeCAD.closeDocument(doc.Name)
        except Exception:
            pass
