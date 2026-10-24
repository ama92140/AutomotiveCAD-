# -*- coding: utf-8 -*-
"""Extraction des icônes de NX (ugres.dll) : ignorée si NX n'est pas installé."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "AdvancedSurface" / "tools"))
sys.path.insert(0, str(REPO_ROOT / "AdvancedSurface"))

import FeatureCatalog as FC  # noqa: E402

DLL = r"C:\Program Files (x86)\UGS\NX 6.0\UGII\ugres.dll"


def test_nx_icon_fallback_table():
    assert FC.nx_icon_for_command("AdvancedSurface_Untrim") == "restore"
    assert FC.nx_icon_for_command("AdvancedSurface_Loft") == ""
    assert "restore" in FC.all_nx_icon_names()


@pytest.mark.skipif(not os.path.isfile(DLL) or sys.platform != "win32", reason="NX 6.0 non installé")
def test_ugres_names_and_bitmaps():
    import import_nx_icons as NX
    res = NX.Resources(DLL)
    names = res.names()
    assert len(names["large"]) == 6333 and len(names["small"]) == 2939
    ids = NX.icon_ids(res, names)
    for name in ("sweep", "swept", "blend", "n_sided", "match_edge", "thicken"):
        data = res.bitmap_file(ids[("large", name)])
        assert data is not None and data[:2] == b"BM"
    assert ids[("small", "sweep")] > ids[("large", "sweep")]
