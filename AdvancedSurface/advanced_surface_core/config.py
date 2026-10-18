# -*- coding: utf-8 -*-
"""Algorithm level (CATIA ``CATGSMStoreConfiguration`` / ``CATCGMVersionLevel_*`` equivalent).

A feature remembers the algorithm level it was first computed with, so a later
change of algorithm does not silently alter old documents. New features use
``CURRENT_ALGO_LEVEL``; recomputes keep the stored level until the user
explicitly upgrades it.
"""
from __future__ import annotations

__all__ = ["CURRENT_ALGO_LEVEL", "resolve_algo_level", "upgrade_algo_level"]

#: bump when an operator changes behaviour in a way that alters results.
CURRENT_ALGO_LEVEL = 1


def resolve_algo_level(stored: int | None) -> int:
    """Level to use for a (re)build: the stored one if valid, else the current one."""
    try:
        level = int(stored)
    except (TypeError, ValueError):
        return CURRENT_ALGO_LEVEL
    return level if 1 <= level <= CURRENT_ALGO_LEVEL else CURRENT_ALGO_LEVEL


def upgrade_algo_level(stored: int | None) -> int:
    return CURRENT_ALGO_LEVEL
