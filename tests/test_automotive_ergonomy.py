# -*- coding: utf-8 -*-
"""Workbench Automotive Ergonomy : sous-ensembles, données des mannequins, poste de conduite, accessibilité."""
from __future__ import annotations

import math
import sys
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
WB = REPO_ROOT / "AutomotiveErgonomy"
sys.path.insert(0, str(WB))

from ergonomy_core import catalog as C  # noqa: E402
from ergonomy_core import geometry as G  # noqa: E402
from ergonomy_core import paths as P  # noqa: E402

DATA = REPO_ROOT / "Automotive" / "ergo_data"


# ------------------------------------------------------------------------- catalogue
def test_the_four_subsets_are_declared_in_the_requested_order():
    assert [s.title for s in C.SUBSETS] == ["Ergonomie PDC", "Accessibilité", "Mannequins RG1", "Mannequins RG2"]
    assert [s.key for s in C.SUBSETS] == ["pdc", "access", "rg1", "rg2"]
    names = C.command_names()
    assert len(names) == len(set(names)) and all(n.startswith("AutoErgo_") for n in names)
    assert all(len(s.commands) >= 2 for s in C.SUBSETS)
    assert C.toolbar_title("rg1") == "Automotive Ergonomy - Mannequins RG1"
    assert C.BY_NAME["AutoErgo_rg2_import"].arg == "2" and C.BY_NAME["AutoErgo_rg1_import"].arg == "1"


def test_every_command_has_an_icon_a_handler_and_a_french_label():
    icons = WB / "Gui" / "Resources" / "icons"
    assert (icons / "ergo_workbench.svg").is_file()
    for subset in C.SUBSETS:
        assert (icons / (subset.icon + ".svg")).is_file()
        for command in subset.commands:
            assert command.label and command.tooltip and command.subset == subset.key
            if command.icon:
                assert (icons / (command.icon + ".svg")).is_file()


def test_the_package_metadata_names_the_workbench_class():
    root = ET.parse(WB / "package.xml").getroot()
    ns = {"p": "https://wiki.freecad.org/Package_Metadata"}
    assert root.find("p:name", ns).text == "Automotive Ergonomy"
    assert root.find("p:content/p:workbench/p:classname", ns).text == "AutomotiveErgonomyWorkbench"
    init_gui = (WB / "InitGui.py").read_text(encoding="utf-8")
    assert "class AutomotiveErgonomyWorkbench" in init_gui and 'MenuText = "Automotive Ergonomy"' in init_gui


# ------------------------------------------------------------------------- données
@pytest.mark.skipif(not DATA.is_dir(), reason="dossier ergo_data absent")
def test_the_existing_ergo_data_gives_rank_one_and_rank_two_resources():
    root = str(DATA)
    for rank in (1, 2):
        profiles = P.available_profiles(rank, root)
        assert set(profiles) == {"F05", "H50", "H95"}                                  # reference points exist for every percentile
        assert profiles["H50"]["bodies"] and {b["kind"] for b in profiles["H50"]["bodies"]} == {"courbes", "silhouette"}
        assert set(profiles["F05"]["refs"]) == {"oeil", "sommet_tete"} and not profiles["F05"]["bodies"]
    assert "RG1" in P.body_files(1, "H50", root)[0]["path"] and "RG2" in P.body_files(2, "H50", root)[0]["path"]
    assert P.body_files(1, "H95", root) == []


def test_the_data_root_follows_the_environment_variable(tmp_path, monkeypatch):
    (tmp_path / "refs" / "H50").mkdir(parents=True)
    monkeypatch.setenv("AUTOMOTIVE_ERGO_DATA", str(tmp_path))
    assert P.ergo_data_root() == str(tmp_path)
    assert P.available_profiles(1) == {}
    (tmp_path / "refs" / "H50" / "MannequinRG1_Point_Oeil_H50_SYNTH.stp").write_text("ISO-10303-21;", encoding="utf-8")
    assert list(P.available_profiles(1)["H50"]["refs"]) == ["oeil"] and P.available_profiles(2) == {}
    (tmp_path / "refs" / "H50" / "MannequinRG1_Point_SommetTete_H50_SYNTH.stp").write_text("", encoding="utf-8")        # an empty file is ignored
    assert list(P.reference_files(1, "H50")) == ["oeil"]


# ------------------------------------------------------------------------- calculs
def test_pdc_metrics_of_a_simple_layout():
    m = G.pdc_metrics((0, 0, 0), (300, 0, -250), (400, 0, 300))
    assert m["h_to_heel"] == pytest.approx(math.hypot(300, 250)) and m["h_to_wheel"] == pytest.approx(500.0)
    assert m["heel_below_h"] == 250.0 and m["wheel_ahead_of_h"] == 400.0 and m["wheel_above_h"] == 300.0
    assert m["heel_h_wheel_angle"] == pytest.approx(math.degrees(math.atan2(250, 300)) + math.degrees(math.atan2(300, 400)))
    assert G.angle_at((1, 0, 0), (0, 0, 0), (0, 1, 0)) == pytest.approx(90.0)
    assert G.elevation_deg((0, 0, 0), (10, 0, 10)) == pytest.approx(45.0)
    with pytest.raises(ValueError):
        G.angle_at((0, 0, 0), (0, 0, 0), (1, 0, 0))


# ------------------------------------------------------------------------- objets FreeCAD
App = pytest.importorskip("FreeCAD")
Part = pytest.importorskip("Part")

from ergonomy_core import builders as B  # noqa: E402

V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("Ergo_%s" % uuid.uuid4().hex[:8])
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def test_the_driving_position_holds_three_points_and_reports_its_distances(doc):
    pdc = B.create_pdc(doc, h_point=(1000.0, 400.0, 500.0))
    assert B.find_pdc(doc) is pdc
    assert pdc.HPoint == V(1000, 400, 500) and pdc.HeelPoint == V(1300, 400, 250) and pdc.WheelCenter == V(1400, 400, 800)
    assert len(pdc.Shape.Vertexes) >= 3 and len(pdc.Shape.Edges) == 2
    metrics, text = B.pdc_report(pdc)
    assert metrics["h_to_wheel"] == pytest.approx(500.0) and "distance H – volant : 500.0 mm" in text
    pdc.HeelPoint = V(1100, 400, 500)
    doc.recompute()
    assert len(pdc.Shape.Edges) == 2
    assert B.h_point_of(doc) == V(1000, 400, 500)
    assert B.h_point_of(App.newDocument("Empty_" + uuid.uuid4().hex[:6])) == V(0, 0, 0)


@pytest.mark.skipif(not DATA.is_dir(), reason="dossier ergo_data absent")
def test_a_rank_one_and_a_rank_two_mannequin_are_imported_on_the_h_point(doc, monkeypatch):
    monkeypatch.setenv("AUTOMOTIVE_ERGO_DATA", str(DATA))
    B.create_pdc(doc, h_point=(1000.0, 400.0, 500.0))
    created = {}
    for rank in (1, 2):
        entry = P.body_files(rank, "H50")[0]
        obj = B.import_mannequin(doc, rank, "H50", entry)
        created[rank] = obj
        assert not obj.Shape.isNull() and obj.ErgoRank == str(rank) and obj.ErgoProfile == "H50" and obj.ErgoKind == "courbes"
        assert obj.Placement.Base == V(1000, 400, 500)
    assert doc.getObject("MannequinsRG1").Group == [created[1]] and doc.getObject("MannequinsRG2").Group == [created[2]]
    assert B.mannequin_objects(doc.Objects, 1) == [created[1]] and len(B.mannequin_objects(doc.Objects)) == 2
    assert B.place_mannequins(doc.Objects, V(2000, 0, 300), rank=2) == 1
    assert created[2].Placement.Base == V(2000, 0, 300) and created[1].Placement.Base == V(1000, 400, 500)
    refs = B.import_references(doc, 1, "F05")
    assert len(refs) == 2 and all(len(o.Shape.Vertexes) >= 1 for o in refs)
    assert refs[0].Placement.Base == V(1000, 400, 500) and {o.ErgoKind for o in refs} == {"oeil", "sommet_tete"}
    assert B.reference_point_of(refs[0]).z > 500.0                                      # the eye is above the H point


def test_a_reach_sphere_and_a_clearance_distance(doc):
    sphere = B.make_reach_sphere(doc, (0, 0, 0), 700.0)
    assert sphere.Shape.Faces and sphere.Shape.BoundBox.XLength == pytest.approx(1400.0, abs=1.0)
    with pytest.raises(ValueError):
        B.make_reach_sphere(doc, (0, 0, 0), 0.0)
    a = doc.addObject("Part::Feature", "A")
    a.Shape = Part.makeBox(10, 10, 10)
    b = doc.addObject("Part::Feature", "B")
    b.Shape = Part.makeBox(10, 10, 10, V(25, 0, 0))
    distance, segment = B.clearance(doc, a, b)
    assert distance == pytest.approx(15.0) and segment is not None and segment.Shape.Length == pytest.approx(15.0)
    c = doc.addObject("Part::Feature", "C")
    c.Shape = Part.makeBox(10, 10, 10, V(5, 5, 5))
    assert B.clearance(doc, a, c) == (0.0, None)                                        # overlapping objects: no segment


def test_every_catalog_command_has_a_handler():
    ErgonomyCommands = pytest.importorskip("ErgonomyCommands")
    assert set(ErgonomyCommands.HANDLERS) == set(C.BY_KEY)
