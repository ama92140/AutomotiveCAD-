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


# ------------------------------------------------------------------------- mannequin 2D : paramètres et JSON de l'agent
from ergonomy_core import mannequin2d as M  # noqa: E402


def test_the_four_parameters_of_the_capture_are_described_with_their_exact_lists():
    assert [p.name for p in M.PARAMETERS] == ["type_de_mannequin", "Cinematique", "Controle_des_mains", "Extrusion"]
    assert M.BY_NAME["type_de_mannequin"].values == ("H50", "H95", "H05", "F05", "SAE") and M.BY_NAME["type_de_mannequin"].default == "H50"
    assert M.BY_NAME["Cinematique"].values == ("Point_HX_fixe", "Point_Talon_fixe", "Xpedale_Ztalon_fixes", "Libre_Talon_cheville",
                                               "Libre_Talon_semelle", "Libre_Pedale_cheville", "Libre_Pedale_semelle", "Libre_Direction_pedale")
    assert M.BY_NAME["Cinematique"].default == "Libre_Talon_cheville"
    assert M.BY_NAME["Controle_des_mains"].values == ("automatique", "utilisateur") and M.BY_NAME["Extrusion"].values == ("faux", "vrai")
    assert {"F05", "H05", "H50", "H95"} <= set(M.TYPES)
    assert M.defaults() == {"type_de_mannequin": "H50", "Cinematique": "Libre_Talon_cheville", "Controle_des_mains": "automatique", "Extrusion": "vrai"}


def test_validation_refuses_unknown_names_and_values_but_keeps_the_valid_ones():
    values, errors = M.validate({"type_de_mannequin": "F05", "Extrusion": True})
    assert errors == [] and values["type_de_mannequin"] == "F05" and values["Extrusion"] == "vrai" and values["Cinematique"] == "Libre_Talon_cheville"
    _v, errors = M.validate({"type_de_mannequin": "H70", "Taille": 1700, "Extrusion": "peut-être"})
    assert len(errors) == 3 and "H70" in errors[0] and "Taille" in errors[1] and "peut-être" in errors[2]
    assert M.validate([1, 2])[1]
    with pytest.raises(ValueError):
        M.parameters_document({"Cinematique": "Libre"})


def test_the_agent_schema_file_matches_the_code_and_the_example_file_is_valid():
    import json
    schema_file = WB / "data" / "mannequin2d" / "parameter_schema.json"
    assert json.loads(schema_file.read_text(encoding="utf-8")) == json.loads(json.dumps(M.schema())), "régénérer parameter_schema.json"
    schema = M.schema()
    assert [p["name"] for p in schema["parameters"]] == [p.name for p in M.PARAMETERS]
    assert all(p["type"] == "enumeration" and p["default"] in p["values"] for p in schema["parameters"])
    assert {i["name"] for i in schema["pending_parameters"]} >= {"DV_Oeil_Tete", "DH_Oeil_Tete", "placement_origine", "Angle_horizontale_semelle"}
    assert all(i["status"] == "à fournir" for i in schema["pending_parameters"])
    values, errors = M.read_parameters(str(WB / "data" / "mannequin2d" / "parameters.json"))
    assert errors == [] and values == M.defaults()


def test_reading_a_parameter_file_reports_every_kind_of_problem(tmp_path):
    missing = M.read_parameters(str(tmp_path / "absent.json"))
    assert missing[0] == M.defaults() and "lecture impossible" in missing[1][0]
    bad = tmp_path / "bad.json"
    bad.write_text('{"format": "autre"}', encoding="utf-8")
    assert "n'est pas un fichier de paramètres" in M.read_parameters(str(bad))[1][0]
    future = tmp_path / "future.json"
    future.write_text('{"format": "%s", "version": 99, "parameters": {}}' % M.FORMAT, encoding="utf-8")
    assert "plus récente" in M.read_parameters(str(future))[1][0]
    agent = tmp_path / "agent.json"
    M.write_json(str(agent), M.parameters_document({"type_de_mannequin": "H95", "Controle_des_mains": "utilisateur"}, source="agent"))
    values, errors = M.read_parameters(str(agent))
    assert errors == [] and values["type_de_mannequin"] == "H95" and values["Controle_des_mains"] == "utilisateur"


def test_the_mannequin_2d_object_round_trips_through_the_json_file(doc, tmp_path):
    obj = B.create_mannequin2d(doc)
    assert B.find_mannequin2d(doc) is obj and B.read_mannequin2d(obj) == M.defaults()
    assert obj.getEnumerationsOfProperty("type_de_mannequin") == ["H50", "H95", "H05", "F05", "SAE"]
    assert B.apply_mannequin2d(obj, {"type_de_mannequin": "F05", "Cinematique": "Point_Talon_fixe", "Extrusion": "faux"}) == []
    assert obj.type_de_mannequin == "F05" and obj.Cinematique == "Point_Talon_fixe" and obj.Extrusion == "faux"
    errors = B.apply_mannequin2d(obj, {"type_de_mannequin": "H70"})
    assert errors and obj.type_de_mannequin == "F05"                                          # a refused change leaves the object alone
    path = str(tmp_path / "m.json")
    assert B.export_mannequin2d(obj, path) == path
    import json
    written = json.loads(Path(path).read_text(encoding="utf-8"))
    assert written["format"] == M.FORMAT and written["parameters"]["type_de_mannequin"] == "F05" and written["source"] == "interface"
    written["parameters"].update({"type_de_mannequin": "H05", "Controle_des_mains": "utilisateur"})     # what the agent would write
    written["source"] = "agent"
    Path(path).write_text(json.dumps(written), encoding="utf-8")
    assert B.import_mannequin2d(obj, path) == (path, [])
    assert obj.type_de_mannequin == "H05" and obj.Controle_des_mains == "utilisateur" and obj.Cinematique == "Point_Talon_fixe"
    written["parameters"]["Extrusion"] = "oui"
    Path(path).write_text(json.dumps(written), encoding="utf-8")
    _p, errors = B.import_mannequin2d(obj, path)
    assert errors and obj.type_de_mannequin == "H05"


def test_the_json_file_follows_the_document_or_the_user_folder(doc, tmp_path, monkeypatch):
    assert P.mannequin2d_json_path(doc).endswith("mannequin2d_parameters.json")              # unsaved document: user folder
    saved = tmp_path / "poste.FCStd"
    doc.saveAs(str(saved))
    assert P.mannequin2d_json_path(doc) == str(tmp_path / "poste.mannequin2d.json")


def test_the_parameter_dialog_edits_the_object_and_writes_the_file(doc, tmp_path):
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    doc.saveAs(str(tmp_path / "p.FCStd"))
    from ErgonomyPanels import Mannequin2DDialog
    dialog = Mannequin2DDialog(doc)
    assert dialog.values() == M.defaults() and [dialog.combos["type_de_mannequin"].itemText(i) for i in range(5)] == list(M.TYPES)
    dialog.set_values({"type_de_mannequin": "H95", "Extrusion": "faux"})
    assert dialog.apply() is True
    obj = B.find_mannequin2d(doc)
    assert obj.type_de_mannequin == "H95" and obj.Extrusion == "faux"
    assert (tmp_path / "p.mannequin2d.json").is_file()
    import json
    data = json.loads((tmp_path / "p.mannequin2d.json").read_text(encoding="utf-8"))
    data["parameters"]["type_de_mannequin"] = "F05"
    (tmp_path / "p.mannequin2d.json").write_text(json.dumps(data), encoding="utf-8")
    assert dialog.import_json() is True and dialog.values()["type_de_mannequin"] == "F05" and obj.type_de_mannequin == "F05"
    data["parameters"]["Cinematique"] = "inconnue"
    (tmp_path / "p.mannequin2d.json").write_text(json.dumps(data), encoding="utf-8")
    assert dialog.import_json() is False and "refusé" in dialog.message.text()
    del app


# ------------------------------------------------------------------------- export CATIA (macro + lecture)
import shutil  # noqa: E402
import subprocess  # noqa: E402

from ergonomy_core import catia_export as X  # noqa: E402

CATIA_TOOLS = WB / "tools" / "catia"


@pytest.fixture
def mock_export(tmp_path):
    """JSON écrit par la vraie macro ExportKnowledge.CATScript sur un faux modèle (mock_harness.vbs) ; nécessite cscript (Windows)."""
    cscript = shutil.which("cscript")
    if cscript is None:
        pytest.skip("cscript (Windows Script Host) absent")
    done = subprocess.run([cscript, "//nologo", str(CATIA_TOOLS / "mock_harness.vbs"), str(tmp_path), str(CATIA_TOOLS / "ExportKnowledge.CATScript")],
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0 and "ok" in done.stdout, done.stdout + done.stderr
    return tmp_path / "mannequin_test.CATPart.catia_export.json"


def test_the_catia_macro_writes_parameters_and_relations_as_json(mock_export):
    data = X.load(str(mock_export))
    assert data["format"] == X.FORMAT and data["catia_release"] == "5.21 SP3" and data["counts"] == {"parameters": 7, "relations": 4, "errors": 0}
    names = [p["name"] for _d, p in X.all_parameters(data)]
    assert names == ["Numero_piece", "type_de_mannequin", "Cinematique", "Controle_des_mains", "Extrusion", "DV_Oeil_Tete", "placement_origine"]
    assert X.find_parameter(data, "TYPE_DE_MANNEQUIN")["values"] == ["H50", "H95", "H05", "F05", "SAE"]
    assert X.find_parameter(data, "DV_Oeil_Tete")["path"] == "\\Dimensions_mannequin" and X.find_parameter(data, "placement_origine")["value_text"] == "6000mm"
    kinds = {r["name"]: r for _d, r in X.all_relations(data)}
    assert kinds["Formule.1"]["type"] == "Formula" and kinds["Formule.1"]["output_parameter"] == "DV_Oeil_Tete"
    assert kinds["Formule.1"]["body"] == 'DV_Oeil_Tete = 114mm\navec saut de ligne et "guillemets"'          # newlines and quotes survive the JSON
    assert kinds["Regle.1"]["type"] == "Rule" and kinds["Regle.1"]["path"] == "\\Relations_de_confort" and kinds["Regle.1"]["body"].startswith("if type_de_mannequin")
    assert kinds["Controle_geometrie"]["type"] == "Check" and kinds["Relations_de_confort"]["type"] == "HSetOfRelations"


def test_the_export_gives_the_mannequin_2d_values_and_a_summary(mock_export):
    data = X.load(str(mock_export))
    found, missing, errors = X.mannequin2d_values(data)
    assert errors == [] and missing == [] and found == M.defaults()
    text = X.summary(data)
    assert "1 pièce(s), 7 paramètre(s), 4 relation(s)" in text and "Formula 1" in text and "Rule 1" in text and "n'a pas donnés : 0" in text


def test_reading_an_export_reports_what_is_wrong(tmp_path):
    import json
    with pytest.raises(ValueError, match="lecture impossible"):
        X.load(str(tmp_path / "absent.json"))
    other = tmp_path / "other.json"
    other.write_text('{"format": "autre"}', encoding="utf-8")
    with pytest.raises(ValueError, match="n'est pas un export"):
        X.load(str(other))
    new = tmp_path / "new.json"
    new.write_text(json.dumps({"format": X.FORMAT, "version": 9, "parts": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="plus récente"):
        X.load(str(new))
    partial = tmp_path / "partial.json"
    partial.write_text(json.dumps({"format": X.FORMAT, "version": 1, "parts": [{"document": {"name": "a"}, "parameters": [
        {"name": "type_de_mannequin", "value_text": "H70"}, {"name": "Extrusion", "value_text": "", "value": "vrai"}]}]}), encoding="utf-8")
    found, missing, errors = X.mannequin2d_values(X.load(str(partial)))
    assert found == {"type_de_mannequin": "H70", "Extrusion": "vrai"} and set(missing) == {"Cinematique", "Controle_des_mains"}
    assert len(errors) == 1 and "H70" in errors[0]
