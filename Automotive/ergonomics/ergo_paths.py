# -*- coding: utf-8 -*-
"""Localisation du dossier ergo_data (robuste junction Windows)."""

from __future__ import annotations

import os

#: sous-dossiers connus (documentés dans ergo_data/README.md)
SUBDIRS = ("mannequins", "refs", "volumes", "profiles")
PROFILES = ("F05", "H50", "H95")


def ergo_data_root() -> str:
    """Chemin absolu de Automotive/ergo_data, résolu depuis ce fichier.

    __file__ = .../Automotive/ergonomics/ergo_paths.py → ../../ergo_data.
    realpath résout les junctions d'installation.
    """
    here = os.path.dirname(os.path.abspath(os.path.realpath(__file__)))
    return os.path.join(os.path.dirname(here), "ergo_data")


def exists() -> bool:
    return os.path.isdir(ergo_data_root())
