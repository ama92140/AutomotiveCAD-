# -*- coding: utf-8 -*-
"""Workbench Automotive Ergonomy : sous-ensembles, données des mannequins, poste de conduite, accessibilité."""
from __future__ import annotations

import math
import pathlib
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
    assert {i["name"] for i in schema["pending_parameters"]} >= {"Dimensions_mannequin", "constructions"}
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
    assert data["format"] == X.FORMAT and data["catia_release"] == "5.21 SP3" and data["counts"] == {"parameters": 7, "relations": 5, "construction_elements": 7, "sketches": 1, "errors": 0}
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
    assert "1 pièce(s), 7 paramètre(s), 5 relation(s)" in text and "Formula 1" in text and "Rule 1" in text and "n'a pas donnés : 0" in text
    assert "Constructions : 7 élément(s)" in text and "1 esquisse(s)" in text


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


# ------------------------------------------------------------------------- export CATIA : constructions, table de conception, cinématique
def test_the_macro_exports_the_construction_tree_with_the_creation_command_of_each_element(mock_export):
    data = X.load(str(mock_export))
    nodes = {n["path"]: n for _d, n in X.construction_nodes(data)}
    assert list(nodes)[:2] == ["constructions", "constructions\\H50"] and nodes["constructions\\H50"]["parent"] == "constructions"
    assert nodes["constructions"]["kind"] == "HybridBody" and nodes["constructions"]["parent"] == ""
    point, line = nodes["constructions\\H50\\PT_HX"], nodes["constructions\\H50\\Ligne_buste"]
    assert point["type"] == "HybridShapePointCoord" and point["index"] == 1 and point["comment"] == "point H" and point["activity"] is True
    assert line["type"] == "HybridShapeLinePtPt" and line["index"] == 2 and line["inputs"] == [{"role": "Point1", "name": "Point.1"}]
    pad = nodes["PartBody\\Pad.1"]
    assert pad["kind"] == "Shape" and pad["type"] == "Pad" and pad["inputs"] == [{"role": "Sketch", "name": "Esquisse.1"}]
    assert pad["parameters"] == [{"name": "Longueur", "type": "Length", "value_text": "20mm", "value": 20}]
    assert X.creation_commands(data) == {"HybridShapeLinePtPt": 1, "HybridShapePointCoord": 1, "Pad": 1, "Sketch": 1}
    assert [n["name"] for n in X.children_of(data, "constructions\\H50")] == ["PT_HX", "Ligne_buste"]


def test_the_construction_tree_is_nested_and_printed(mock_export):
    data = X.load(str(mock_export))
    roots = X.construction_tree(data)
    assert [r["name"] for r in roots] == ["constructions", "PartBody"]
    assert [c["name"] for c in roots[0]["children"]] == ["H50"] and [c["name"] for c in roots[0]["children"][0]["children"]] == ["PT_HX", "Ligne_buste"]
    text = X.tree_text(data)
    assert text.splitlines() == ["constructions", "  H50", "    PT_HX [HybridShapePointCoord]", "    Ligne_buste [HybridShapeLinePtPt]",
                                 "PartBody", "  Pad.1 [Pad]", "  Esquisse.1 [Sketch]"]


def test_the_sketch_geometry_and_constraints_are_exported(mock_export):
    data = X.load(str(mock_export))
    (_doc, sketch), = X.sketches(data)
    assert sketch["path"] == "PartBody\\Esquisse.1" and sketch["parent"] == "PartBody" and sketch["support"] == "Point.1"
    kinds = {g["name"]: g for g in sketch["geometries"]}
    assert kinds["Point.2"]["point"] == [10.5, 20] and kinds["Ligne.1"]["start"] == [0, 0] and kinds["Ligne.1"]["end"] == [10.5, 20]
    assert kinds["Ligne.1"]["construction"] is True and kinds["Point.1"]["type"] == "Point2D"
    (constraint,) = sketch["constraints"]
    assert constraint["dimension"] == {"name": "Longueur", "value_text": "20mm", "value": 20} and constraint["references"] == [{"role": "FirstElement", "name": "Point.1"}]


def test_the_design_table_file_and_configurations_are_exported(mock_export):
    data = X.load(str(mock_export))
    table = next(r for _d, r in X.all_relations(data) if r["type"] == "DesignTable")
    assert table["name"] == "Dimensions_mannequin"
    assert table["design_table"] == {"file": "C:\\data\\Dimensions_mannequin.xls", "configurations": ["H50", "H95"], "active_configuration": "H95"}


def test_the_real_model_values_are_read_through_prefixed_names_and_boolean_parameters(tmp_path):
    import json
    export = {"format": X.FORMAT, "version": 1, "parts": [{"document": {"name": "m"}, "parameters": [
        {"name": "type_de_mannequin", "value_text": "H95", "value": "H95"},
        {"name": "M000308158_V01_02\\Cinematique", "value_text": "Libre_Talon_cheville", "value": "Libre_Talon_cheville"},
        {"name": "Controle_des_mains", "value_text": "automatique", "value": "automatique"},
        {"name": "Extrusion", "type": "BoolParam", "value_text": "true", "value": True}]}]}
    path = tmp_path / "e.json"
    path.write_text(json.dumps(export), encoding="utf-8")
    found, missing, errors = X.mannequin2d_values(X.load(str(path)))
    assert (missing, errors) == ([], []) and found == {"type_de_mannequin": "H95", "Cinematique": "Libre_Talon_cheville", "Controle_des_mains": "automatique", "Extrusion": "vrai"}


def test_each_kinematics_value_has_its_driving_and_measured_constraints():
    assert set(M.KINEMATICS_ACTIVE) == set(M.KINEMATICS) and all(set(v) <= set(M.ACTIVITY_LABELS) for v in M.KINEMATICS_ACTIVE.values())
    talon = M.active_constraints("Point_Talon_fixe")
    assert talon["X_talon"] and talon["Z_talon"] and not talon["X_HX"] and not talon["Z_HX"] and talon["hauteur_assise"] and talon["profondeur_assise"]
    free = M.active_constraints("Libre_Talon_cheville")
    assert free["X_HX"] and free["Z_HX"] and free["X_talon"] and free["angle_semelle_tibia"] and not free["hauteur_assise"] and not free["angle_semelle_horizontale"]
    assert sum(M.active_constraints("Libre_Pedale_semelle").values()) == 6 and all(len(v) == 6 for v in M.KINEMATICS_ACTIVE.values())
    schema = M.schema()
    assert schema["kinematics"]["Point_HX_fixe"]["driving_constraints"] == ["X_HX", "Z_HX", "angle_semelle_tibia", "distance_talon_pedale", "hauteur_assise", "profondeur_assise"]
    assert "X_talon" in schema["kinematics"]["Point_HX_fixe"]["measured_constraints"] and schema["constraint_labels_fr"]["Z_HX"] == "hauteur du point H"
    help_text = next(p for p in schema["parameters"] if p["name"] == "Cinematique")["value_help_fr"]
    assert set(help_text) == set(M.KINEMATICS) and "hauteur du point H" in help_text["Point_HX_fixe"]


def test_the_catia_parameter_reference_lists_the_model_parameters():
    import json
    ref = json.loads((WB / "data" / "mannequin2d" / "catia_parameters_reference.json").read_text(encoding="utf-8"))
    by_name = {p["name"]: p for p in ref["parameters"]}
    assert len(ref["parameters"]) == 61 and by_name["Longueur_cuisse"]["unit"] == "mm" and by_name["Angle_buste"]["unit"] == "deg"
    assert {"X_HX", "Z_talon", "activite_X_HX", "type_de_mannequin", "Cinematique", "Extrusion", "DV_Oeil_Tete"} <= set(by_name)
    assert by_name["Extrusion"]["type"] == "BoolParam" and by_name["Cinematique"]["type"] == "StrParam"


# ------------------------------------------------------------------------- squelette 2D (table de conception CATIA)
def test_the_design_table_gives_the_dimensions_of_each_percentile():
    from ergonomy_core import skeleton as K
    assert K.SEGMENTS[0] == ("H", "epaule") and all(a != b for a, b in K.SEGMENTS)
    h95 = K.dimensions_for("H95")
    assert h95["Longueur_cuisse"] == 472 and h95["angle_buste_cou"] == 140 and K.dimensions_for("H50")["Longueur_cou"] == 143.92
    assert "Longueur_bras" not in K.dimensions_for("SAE") and K.dimensions_for("F05")["DH_Cheville"] == 34.2
    with pytest.raises(KeyError):
        K.dimensions_for("H99")


def test_the_skeleton_reproduces_the_catia_h50_sketch():
    from ergonomy_core import skeleton as K
    p = K.solve(K.dimensions_for("H50"), talon=(710.016449118455, -298.866), hand=(330, 360), torso_angle=25, shoe_tibia=93.944)
    expected = {"epaule": (-193.1365, 414.1827), "cou": (-179.9927, 557.5012), "oeil": (-85.0, 635.0012), "coude": (13.4572, 210.666),
                "poignet": (248.6033, 321.5998), "genou": (398.0959, 117.2376), "cheville": (681.1755, -172.4018)}      # Esquisse_Squelette, repère du point H
    for name, (x, z) in expected.items():
        assert abs(p[name][0] - x) < 0.02 and abs(p[name][1] - z) < 0.02, name
    assert abs(p["angle_semelle_horizontale"] - 40.4) < 0.01                      # mesuré par CATIA : 40,4°
    assert all(a in p and b in p for a, b in K.SEGMENTS)


def test_the_skeleton_follows_the_percentile_and_rejects_impossible_postures():
    from ergonomy_core import skeleton as K
    tall = K.solve(K.dimensions_for("H95"), talon=(700, -300), hand=(330, 360))
    short = K.solve(K.dimensions_for("F05"), talon=(700, -300), hand=(330, 360))
    assert tall["tete_haut"][1] > short["tete_haut"][1]
    with pytest.raises(ValueError):
        K.solve(K.dimensions_for("H50"), talon=(2000, -300), hand=(330, 360))


def test_the_skeleton_object_is_built_from_the_driving_position_and_follows_it(doc):
    pdc = B.create_pdc(doc, h_point=(1000, 0, 500), heel_point=(1710.016, 0, 201.134))
    sk = B.create_skeleton(doc, "H50", hand_offset=(330, 0, 360))
    assert sk.Erreur == "" and len(sk.Shape.Edges) == 12 and B.find_skeleton(doc) is sk
    assert abs(sk.SoleAngle.Value - 40.4) < 0.05
    box = sk.Shape.BoundBox
    assert abs(box.ZMax - (500 + 749.0)) < 1.0 and abs(box.XMin - (1000 - 193.0 - 0.0)) < 40        # sommet de tête / épaule ou coude, repère du point H
    pdc.HPoint = V(1100, 0, 500)
    pdc.HeelPoint = V(1810.016, 0, 201.134)
    sk.HPoint, sk.HeelPoint, sk.HandPoint = pdc.HPoint, pdc.HeelPoint, V(1430, 0, 860)
    doc.recompute()
    assert abs(sk.Shape.BoundBox.XMin - (box.XMin + 100)) < 0.5
    sk.Profil = "H95"
    doc.recompute()
    assert sk.Shape.BoundBox.ZMax > box.ZMax


def test_the_skeleton_reports_why_it_cannot_be_built(doc):
    B.create_pdc(doc, h_point=(0, 0, 0))
    sk = B.create_skeleton(doc, "H50")
    assert sk.Erreur == ""
    sk.HeelPoint = V(3000, 0, -300)
    doc.recompute()
    assert "impossible" in sk.Erreur and sk.Shape.isNull()
    sk2 = B.create_skeleton(doc, "SAE")
    assert "Squelette impossible" in sk2.Erreur


def test_the_dialog_applies_the_posture_to_the_skeleton(doc):
    from ErgonomyPanels import Mannequin2DDialog
    dialog = Mannequin2DDialog(doc)
    assert dialog.posture["talon_x"].value() == pytest.approx(710.016449, abs=1e-3)                  # posture CATIA par défaut
    assert dialog.apply() is True
    sk = B.find_skeleton(doc)
    assert sk.Erreur == "" and abs(sk.SoleAngle.Value - 40.4) < 0.01
    dialog.posture["talon_x"].setValue(500.0)
    dialog.posture["talon_z"].setValue(-250.0)
    assert dialog.apply() is True
    assert abs(sk.SoleAngle.Value - 21.9) < 0.1 and abs(sk.HeelPoint.x - (sk.HPoint.x - 500.0)) < 1e-6      # avant du véhicule vers -X par défaut
    reopened = Mannequin2DDialog(doc)
    assert reopened.posture["talon_x"].value() == pytest.approx(500.0)
    reopened.catia_button.click()
    assert reopened.posture["talon_z"].value() == pytest.approx(-298.866)


# ------------------------------------------------------------------------- contours du mannequin (STEP du modèle CATIA)
from ergonomy_core import contours as CT  # noqa: E402
from ergonomy_core import skeleton as K  # noqa: E402


def test_the_plane_transform_maps_origin_direction_and_side():
    tr = CT.transform_for((10.0, 5.0), (1.0, 0.0), (100.0, 200.0), (0.0, 1.0))                  # x local -> z global, rotation de 90°
    assert CT.apply(tr, [(10.0, 5.0), (11.0, 5.0), (10.0, 6.0)]) == pytest.approx([(100.0, 200.0), (100.0, 201.0), (99.0, 200.0)])
    flipped = CT.transform_for((0.0, 0.0), (1.0, 0.0), (0.0, 0.0), (0.0, 1.0), flip=True)
    assert CT.apply(flipped, [(0.0, 1.0)]) == pytest.approx([(1.0, 0.0)])                        # l'autre côté de la direction


def test_the_named_points_of_the_step_files_are_read():
    folder = P.contours_dir("H50")
    assert folder and P.contours_dir("H99") is None
    assert CT.named_points(folder + "/Tete_H50.stp")["PT_OEIL"] == pytest.approx((95.0, 0.0))
    assert CT.named_points(folder + "/Buste_H50.stp")["PT_EPAULE"] == pytest.approx((-59.308, 453.135), abs=1e-2)
    assert CT.named_points(folder + "/Tibia_H50.stp")["PT_CHEVILLE"][0] == pytest.approx(405.0)


def test_every_h50_contour_is_placed_on_its_skeleton_segment():
    folder = P.contours_dir("H50")
    pts = K.solve(K.dimensions_for("H50"), talon=(710.016449, -298.866), hand=(330, 360), torso_angle=25, shoe_tibia=93.944)
    head = [p for curve in CT.place_segment("tete", pts, folder) for p in curve]
    assert max(z for _x, z in head) == pytest.approx(pts["centre_tete"][1] + 114.0, abs=0.01)             # sommet de la tête
    assert max(x for x, _z in head) > pts["oeil"][0] + 30                                                  # le nez est devant l'œil
    thigh = [p for curve in CT.place_segment("cuisse", pts, folder) for p in curve]
    knee = pts["genou"]
    assert any(abs(x - knee[0]) < 120 and abs(z - knee[1]) < 120 for x, z in thigh)                         # la cuisse se termine au genou
    calf = [p for curve in CT.place_segment("tibia", pts, folder) for p in curve]
    behind = max(abs((x - knee[0]) * 0.7 + (z - knee[1]) * 0.7) for x, z in calf)                           # mollet côté arrière du tibia
    assert behind > 40


def test_the_skeleton_stays_bare_and_the_mannequin_object_carries_the_dressing(doc):
    B.create_pdc(doc, h_point=(0, 0, 0), heel_point=(710.016449, 0, -298.866))
    sk = B.sync_skeleton(doc)
    mannequin = B.find_mannequin2d(doc)
    assert len(sk.Shape.Edges) == 12 and mannequin.Squelette is sk and sk.Erreur == "" and mannequin.Erreur == ""
    assert len(mannequin.Shape.Edges) > 50
    box = mannequin.Shape.BoundBox
    assert box.XMin < -230 and box.ZMax > 745
    mannequin.Habillage = False
    doc.recompute()
    assert mannequin.Shape.isNull()
    mannequin.Habillage = True
    mannequin.type_de_mannequin = "H95"                                                                       # pas encore de contours H95
    B.sync_skeleton(doc)
    assert sk.Profil == "H95" and mannequin.Shape.isNull() and mannequin.Erreur == ""


def test_the_skeleton_reports_the_joint_angles_to_compare_with_catia(doc):
    B.create_pdc(doc, h_point=(0, 0, 0), heel_point=(710.016449, 0, -298.866))
    sk = B.sync_skeleton(doc)
    assert sk.AnkleAngle.Value == pytest.approx(93.944, abs=0.01)
    assert sk.HipAngle.Value == pytest.approx(98.6, abs=0.1) and sk.KneeAngle.Value == pytest.approx(117.9, abs=0.1)


def test_the_thigh_has_its_large_end_at_the_hip_and_the_foot_heel_on_the_heel_point():
    folder = P.contours_dir("H50")
    pts = K.solve(K.dimensions_for("H50"), talon=(710.016449, -298.866), hand=(330, 360), torso_angle=25, shoe_tibia=93.944)

    thigh = [p for curve in CT.place_segment("cuisse", pts, folder) for p in curve]
    hx, hz = pts["H"]
    kx, kz = pts["genou"]
    length = math.hypot(kx - hx, kz - hz)
    ux, uz = (kx - hx) / length, (kz - hz) / length

    def thickness(t_min, t_max):                                           # épaisseur du contour (perpendiculairement à la cuisse) sur une tranche de l'axe
        side = [(x - hx) * -uz + (z - hz) * ux for x, z in thigh if t_min <= (x - hx) * ux + (z - hz) * uz <= t_max]
        return max(side) - min(side)
    assert thickness(-40, 60) > thickness(length - 100, length - 20) + 40                                  # la fesse est plus épaisse que le genou
    foot = [p for curve in CT.place_segment("pied", pts, folder) for p in curve]
    talon = pts["talon"]
    assert min(math.hypot(x - talon[0], z - talon[1]) for x, z in foot) < 30                               # le talon du contour touche le point talon


def test_the_foot_contour_spans_from_the_heel_point_to_the_toe_end_of_the_skeleton():
    folder = P.contours_dir("H50")
    pts = K.solve(K.dimensions_for("H50"), talon=(710.016449, -298.866), hand=(330, 360), torso_angle=25, shoe_tibia=93.944)
    foot = [p for curve in CT.place_segment("pied", pts, folder) for p in curve]
    for name in ("talon", "bout_pied"):
        assert min(math.hypot(x - pts[name][0], z - pts[name][1]) for x, z in foot) < (3.0 if name == "talon" else 60.0), name   # sommet du talon et orteil du contour sur les points du squelette


def test_the_foot_sole_is_tangent_to_the_heel_to_toe_line_of_the_skeleton():
    folder = P.contours_dir("H50")
    pts = K.solve(K.dimensions_for("H50"), talon=(710.016449, -298.866), hand=(330, 360), torso_angle=25, shoe_tibia=93.944)
    (tx, tz), (bx, bz) = pts["talon"], pts["bout_pied"]
    length = math.hypot(bx - tx, bz - tz)
    ux, uz = (bx - tx) / length, (bz - tz) / length
    foot = [p for curve in CT.place_segment("pied", pts, folder) for p in curve]
    distances = [(x - tx) * -uz + (z - tz) * ux for x, z in foot]
    assert min(distances) > -0.5 and min(abs(d) for d in distances) < 0.5      # le contour reste d'un seul côté de la ligne et la touche
    assert sum(1 for (x, z), d in zip(foot, distances) if abs(d) < 1.0 and 100 < (x - tx) * ux + (z - tz) * uz < length) >= 2   # la semelle longe la ligne


def test_the_forearm_and_hand_contour_ends_on_the_hand_point():
    folder = P.contours_dir("H50")
    pts = K.solve(K.dimensions_for("H50"), talon=(710.016449, -298.866), hand=(330, 360), torso_angle=25, shoe_tibia=93.944)
    arm = [p for curve in CT.place_segment("avant_bras", pts, folder) for p in curve]
    assert min(math.hypot(x - 330, z - 360) for x, z in arm) < 25                                           # la main touche le point main
    assert min(math.hypot(x - pts["coude"][0], z - pts["coude"][1]) for x, z in arm) < 25                  # l'avant-bras part du coude


def test_the_mannequin_can_face_minus_x_and_is_mirrored_about_the_h_point(doc):
    sk = B.create_skeleton(doc)
    doc.recompute()
    front = sk.Shape.BoundBox
    mannequin = B.find_mannequin2d(doc)
    sk.SensAvant = "-X"
    B.set_skeleton_posture(sk, B.CATIA_POSTURE)
    back = sk.Shape.BoundBox
    h = sk.HPoint
    assert back.XMin == pytest.approx(2 * h.x - front.XMax, abs=0.01) and back.XMax == pytest.approx(2 * h.x - front.XMin, abs=0.01)
    assert (back.ZMin, back.ZMax) == pytest.approx((front.ZMin, front.ZMax), abs=0.01)
    assert B.skeleton_posture(sk)["talon"][0] == pytest.approx(B.CATIA_POSTURE["talon"][0])
    if mannequin is not None and not mannequin.Shape.isNull():
        mannequin.Squelette = sk
        doc.recompute()
        assert mannequin.Shape.BoundBox.XMax <= back.XMax + 1.0


def test_the_h_point_is_an_input_that_moves_the_whole_mannequin(doc):
    sk = B.create_skeleton(doc)
    before, h0 = sk.Shape.BoundBox, sk.HPoint
    B.set_h_point(doc, (1500.0, 300.0, 700.0))
    after = sk.Shape.BoundBox
    assert B.find_pdc(doc).HPoint.x == pytest.approx(1500.0) and sk.HPoint.z == pytest.approx(700.0)
    assert after.ZMin - before.ZMin == pytest.approx(700.0 - h0.z, abs=0.01)
    assert B.skeleton_posture(sk)["talon"] == pytest.approx(B.CATIA_POSTURE["talon"])
    assert (after.XMax - after.XMin, after.ZMax - after.ZMin) == pytest.approx((before.XMax - before.XMin, before.ZMax - before.ZMin), abs=0.01)


def test_the_h95_skeleton_matches_the_catia_positioning_model_exactly():
    ref = {"cou": (5820.00197554794, 6624.64642697789), "epaule": (5779.39326737136, 6473.09266483313), "coude": (5960.24411774276, 6185.18127235284),
           "poignet": (6222.41821518677, 6309.13587141806), "genou": (6421.63440007146, 6212.15190943373), "cheville": (6687.98123869646, 5829.77073631655),
           "oeil": (5915.00197554794, 6715.94642697789), "bout_pied": (6956.74744256356, 5912.67265221036)}
    posture = B.catia_posture("H95")
    pts = K.solve(K.dimensions_for("H95"), posture["talon"], posture["hand"], posture["torso"], posture["shoe_tibia"])
    for name, (x, z) in ref.items():
        assert math.hypot(pts[name][0] - (x - 6000.0), pts[name][1] - (z - 6000.0)) < 0.01, name
    assert pts["angle_semelle_horizontale"] == pytest.approx(40.6086, abs=1e-3)


def test_the_dialog_switches_to_the_catia_posture_of_the_selected_percentile(doc):
    from ErgonomyPanels import Mannequin2DDialog
    dialog = Mannequin2DDialog(doc)
    dialog.combos["type_de_mannequin"].setCurrentText("H95")
    assert dialog.posture["shoe_tibia"].value() == pytest.approx(84.2504177, abs=1e-3)
    assert dialog.apply() is True
    sk = B.find_skeleton(doc)
    assert str(sk.Profil) == "H95" and sk.Erreur == "" and abs(sk.SoleAngle.Value - 40.6086) < 1e-3


# ------------------------------------------------------------------------- export CATIA v3 : reconstruction des objets
def test_the_macro_v3_exports_sketch_placement_curves_and_resolved_geometry(mock_export):
    data = X.load(str(mock_export))
    assert data["version"] == 2 and data["generator"].startswith("ExportKnowledge v3")
    (_doc, sketch), = X.sketches(data)
    assert X.sketch_frame(sketch) == ((100, 0, 50), (1, 0, 0), (0, 0, 1))
    kinds = [c[0] for c in X.sketch_curves(sketch, construction=True)]
    assert kinds == ["line", "arc", "nurbs", "polyline"] and [c[0] for c in X.sketch_curves(sketch)] == ["arc", "nurbs", "polyline"]      # la droite est en construction
    polyline = X.sketch_curves(sketch)[2]
    assert len(polyline[1]) == 9 and polyline[1][0] == (0, 0) and polyline[1][-1] == (10.5, 20)                     # spline échantillonnée (GetPointAtParam) sans doublon
    nurbs = X.sketch_curves(sketch)[1]
    assert nurbs[1] == [(0, 0), (3, 8), (7, 12), (10.5, 20)] and nurbs[3] == 3 and nurbs[2] == [1, 1, 1, 1]
    nodes = {n["name"]: n for _d, n in X.construction_nodes(data)}
    assert nodes["PT_HX"]["coordinates"] == [12, 0, -34.5] and nodes["PT_HX"]["resolved"]["point"] == [12, 0, -34.5]
    assert data["parts"][0]["axis_systems"][0]["origin"] == [10, 20, 30]
    assert "Reconstruction : 1 esquisse(s) placée(s)" in X.summary(data)


def test_the_macro_exports_the_assembly_of_a_catproduct(tmp_path):
    cscript = shutil.which("cscript")
    if cscript is None:
        pytest.skip("cscript (Windows Script Host) absent")
    done = subprocess.run([cscript, "//nologo", str(CATIA_TOOLS / "mock_harness.vbs"), str(tmp_path), str(CATIA_TOOLS / "ExportKnowledge.CATScript"), "product"],
                          capture_output=True, text=True, timeout=120)
    assert "ok" in done.stdout, done.stdout + done.stderr
    data = X.load(str(next(tmp_path.glob("*.catia_export.json"))))
    (instance,) = X.assembly(data)
    assert instance["name"] == "mannequin.1" and instance["part_number"] == "M000308168" and instance["position"][9:] == [100, 200, 300]
    assert len(data["parts"]) == 1


def test_the_export_is_rebuilt_in_freecad_with_exact_curves_placed_in_space(mock_export, doc):
    from ergonomy_core import catia_rebuild as R
    data = X.load(str(mock_export))
    (_doc, sketch), = X.sketches(data)
    shape = R.sketch_shape(sketch, construction=True)
    assert len(shape.Edges) == 4
    line = next(e for e in shape.Edges if e.Curve.__class__.__name__ == "Line")
    ends = sorted([(round(v.X, 3), round(v.Y, 3), round(v.Z, 3)) for v in line.Vertexes])
    assert ends == [(100.0, 0.0, 50.0), (110.5, 0.0, 70.0)]            # (x, y) de l'esquisse -> origine + x * horizontale + y * verticale
    spline = next(e for e in shape.Edges if "BSpline" in e.Curve.__class__.__name__ or "Bezier" in e.Curve.__class__.__name__)
    assert spline.Curve.Degree == 3 and len(spline.Curve.getPoles()) == 4
    report = R.rebuild(doc, data)
    assert report["missing"] == [] and len(report["created"]) >= 2                                            # la spline sans pôles est échantillonnée
    probe, = X.probes(data)
    assert probe["type"] == "Spline2D" and probe["properties"]["Degree"] == 3
    labels = [o.Label for o in report["created"]]
    assert any("Esquisse.1" in lbl for lbl in labels) and any("éléments 3D" in lbl for lbl in labels)
    points = next(o for o in report["created"] if "éléments 3D" in o.Label)
    assert any(abs(v.Z + 34.5) < 1e-9 for v in points.Shape.Vertexes)


def test_the_pedal_point_directs_the_sole_like_the_catia_libre_direction_pedale_kinematics():
    posture = B.catia_posture("H95")
    pts = K.solve(K.dimensions_for("H95"), posture["talon"], posture["hand"], posture["torso"], None, pedal=posture["pedal"])
    assert pts["angle_semelle_horizontale"] == pytest.approx(40.6086, abs=1e-3) and pts["angle_semelle_tibia"] == pytest.approx(84.2504, abs=1e-3)
    assert math.hypot(pts["cheville"][0] - 687.98124, pts["cheville"][1] - (-170.22926)) < 0.01


def test_the_dialog_drives_the_skeleton_sole_by_the_pedal_point(doc):
    from ErgonomyPanels import Mannequin2DDialog
    dialog = Mannequin2DDialog(doc)
    dialog.combos["type_de_mannequin"].setCurrentText("H95")
    assert dialog.pedal_active.isChecked() and dialog.posture["pedal_x"].value() == pytest.approx(867.165, abs=1e-3)
    assert dialog.apply() is True
    sk = B.find_skeleton(doc)
    assert sk.PedalActive and sk.Erreur == "" and abs(sk.SoleAngle.Value - 40.6086) < 1e-3 and abs(sk.AnkleAngle.Value - 84.2504) < 1e-3
    dialog.pedal_active.setChecked(False)
    dialog.posture["shoe_tibia"].setValue(90.0)
    assert dialog.apply() is True and not sk.PedalActive and abs(sk.AnkleAngle.Value - 90.0) < 1e-3


# ------------------------------------------------------------------------- conception pédale
def _fake_pedal_export():
    def prm(name, value):
        return {"name": name, "path": "", "type": "Length", "value_text": str(value), "value": value}
    return {"format": X.FORMAT, "version": 2, "parts": [{"document": {"name": "p"}, "parameters": [
        prm("X_Point_Talon_Accel", 498.5), prm("Z_Point_Talon_Accel", 100.0), prm("X_Articulation", 230.0), prm("Z_Articulation", 373.0),
        prm("H50_X_Contact_Deb_Course", 386.0835), prm("H50_Z_Contact_Deb_Course", 243.7651), prm("H50_Angle_Tibia_Semelle_Debut_Course", 78.0),
        prm("X_HX", 1207.0), prm("Y_HX", -350.0), prm("Z_HX", 400.0)], "relations": [], "constructions": {"nodes": [], "sketches": []}}]}


def test_the_pedal_design_gives_the_heel_and_contact_points_in_the_mannequin_frame():
    from ergonomy_core import pedal as PD
    data = _fake_pedal_export()
    accel, h = PD.accelerator(data), PD.h_point(data)
    assert accel["talon"] == (498.5, 100.0) and accel["contacts"]["H50"]["debut"] == (386.0835, 243.7651) and accel["contacts"]["H50"]["angle_debut"] == 78.0
    assert h["HX"] == (1207.0, -350.0, 400.0) and h["H95"] is None
    inputs = PD.mannequin_pedal_inputs(accel, (h["HX"][0], h["HX"][2]), "H50", "debut")
    assert inputs["talon"] == pytest.approx((708.5, -300.0)) and inputs["pedal"] == pytest.approx((820.9165, -156.2349))     # x vers l'avant, z relatif à H
    pts = K.solve(K.dimensions_for("H50"), inputs["talon"], (330, 360), 25, None, pedal=inputs["pedal"])
    assert pts["angle_semelle_tibia"] == pytest.approx(78.0, abs=0.05)         # l'angle tibia-semelle du modèle CATIA (78°) est retrouvé
    with pytest.raises(ValueError):
        PD.mannequin_pedal_inputs(accel, (1207.0, 400.0), "F05", "debut")


def test_the_real_pedal_exports_reproduce_the_h50_tibia_sole_angle_at_the_start_of_the_course():
    from ergonomy_core import pedal as PD
    base = pathlib.Path(r"C:\Users\ama92\Documents\info technique automobile\RAG\MG_IV\MG_IV\EnsemblePedalier")
    files = (base / "epure_pedale_accelerateur_v2.1.CATPart.catia_export.json", base / "ergonomie_transversale_v1.1.CATPart.catia_export.json")
    if not all(f.is_file() for f in files):
        pytest.skip("exports réels de l'ensemble pédalier absents")
    accel, h = PD.accelerator(X.load(str(files[0]))), PD.h_point(X.load(str(files[1])))
    inputs = PD.mannequin_pedal_inputs(accel, (h["HX"][0], h["HX"][2]), "H50", "debut")
    pts = K.solve(K.dimensions_for("H50"), inputs["talon"], (330, 360), 25, None, pedal=inputs["pedal"])
    assert pts["angle_semelle_tibia"] == pytest.approx(accel["contacts"]["H50"]["angle_debut"], abs=0.1)
    assert math.dist(inputs["talon"], inputs["pedal"]) == pytest.approx(182.5, abs=0.1)        # Contact_Deb_Course : talon -> contact sur le patin


def _write_export(tmp_path, name, params):
    import json
    data = {"format": X.FORMAT, "version": 2, "parts": [{"document": {"name": name}, "parameters": [
        {"name": n, "path": "", "type": "Length", "value_text": str(v), "value": v} for n, v in params.items()], "relations": [],
        "constructions": {"nodes": [], "sketches": []}}], "errors": []}
    path = tmp_path / (name + ".catia_export.json")
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


def test_the_pedalier_import_recognises_each_export_and_places_the_mannequin_on_the_pedal(tmp_path, doc):
    from ergonomy_core import pedal as PD
    from ergonomy_core import pedalier as PL
    accel = _write_export(tmp_path, "accel", {"X_Point_Talon_Accel": 498.5016, "Z_Point_Talon_Accel": 100.0, "Y_Plan_Accel": -160.0, "X_Articulation": 230.0, "Z_Articulation": 373.0,
                                              "H50_X_Contact_Deb_Course": 386.0835, "H50_Z_Contact_Deb_Course": 243.7651, "H50_X_Contact_Fin_Course": 318.2573, "H50_Z_Contact_Fin_Course": 249.2982})
    trans = _write_export(tmp_path, "trans", {"X_HX": 1207.0, "Y_HX": -350.0, "Z_HX": 400.0, "X_H95": 1306.756, "Z_H95": 393.024})
    brake = _write_export(tmp_path, "frein", {"X_Axe_Articulation_Pedale": 293.5, "Z_Axe_Articulation_Pedale": 557.4, "point_contact_debut_course_X": 419.6, "point_contact_debut_course_Z": 264.5,
                                              "point_contact_fin_course_X": 259.5, "point_contact_fin_course_Z": 320.9, "Y_plan_frein": -275.0})
    unknown = _write_export(tmp_path, "autre", {"Truc": 1.0})
    assert [PD.classify(X.load(p)) for p in (accel, trans, brake, unknown)] == ["accelerateur", "transversale", "frein", ""]
    text, created = PL.import_files(doc, [accel, trans, brake, unknown])
    assert "Accélérateur importé" in text and "Frein importé" in text and "rôle non reconnu" in text and "point H (1207.0 ; -350.0 ; 400.0)" in text
    assert {o.Label for o in created} == {"Pédale : Accélérateur", "Pédale : Frein"} and all(len(o.Shape.Vertexes) > 2 for o in created)
    with pytest.raises(ValueError):
        PL.place_mannequin(doc, "F05")                                    # pas de contact F05 dans l'épure importée
    sk = PL.place_mannequin(doc, "H50", "debut")
    assert sk.PedalActive and sk.SensAvant == "-X" and sk.Erreur == "" and abs(sk.AnkleAngle.Value - 78.0) < 0.05
    assert sk.HPoint.x == pytest.approx(1207.0) and sk.HPoint.y == pytest.approx(-350.0) and sk.HeelPoint.x == pytest.approx(498.5016)      # talon de l'épure, avant vers -X
    PL.import_files(doc, [accel])
    assert len([o for o in PL.find_group(doc).Group if o.Label == "Pédale : Accélérateur"]) == 1       # réimport : remplacé, pas dupliqué


# ------------------------------------------------------------------------- Architecture PDC (workbench Automotive)
def _arch_pdc():
    automotive = str(REPO_ROOT / "Automotive")
    if sys.path[0] != automotive:
        sys.path.insert(0, automotive)
    for name in [m for m in sys.modules if m == "commands" or m.startswith("commands.")]:       # un autre paquet « commands » peut déjà être chargé
        if not str(getattr(sys.modules[name], "__file__", "") or "").startswith(automotive):
            del sys.modules[name]
    import importlib
    return importlib.import_module("ArchPDCCommands"), importlib.import_module("commands.architecture.pdc.commands")


def test_the_architecture_pdc_workbench_declares_pedalier_columns_and_steering_wheel_commands():
    arch, cmds = _arch_pdc()
    ids = arch.pdc_commands()
    assert len(ids) == len(set(ids)) == 8 and all(i.startswith("Automotive_ArchPDC_") for i in ids)
    assert arch.pdc_group_commands("Pédalier") == ["Automotive_ArchPDC_PedalierImport", "Automotive_ArchPDC_PedalierMannequin", "Automotive_ArchPDC_PedalierPosition", "Automotive_ArchPDC_PedalierRebuild"]
    assert arch.pdc_group_commands("Colonnes") == ["Automotive_ArchPDC_Colonne"] and arch.pdc_group_commands("Volant") == ["Automotive_ArchPDC_Volant", "Automotive_ArchPDC_VolantPlage"]
    assert {c[0] for c in cmds.PDC_DEFS} == set(arch.GROUPS) and all(d[4] in cmds.ACTIONS for d in cmds.PDC_DEFS)
    assert cmds.ergonomy_path() == str(WB)
    source = (REPO_ROOT / "Automotive" / "InitGui.py").read_text(encoding="utf-8")
    assert "class ArchPDCWorkbench" in source and '"Architecture PDC"' in source and 'addWorkbench(ArchPDCWorkbench())' in source


def test_the_architecture_pdc_commands_import_the_pedalier_and_place_the_mannequin(tmp_path, doc, monkeypatch):
    arch, cmds = _arch_pdc()
    App.setActiveDocument(doc.Name)
    accel = _write_export(tmp_path, "accel", {"X_Point_Talon_Accel": 498.5016, "Z_Point_Talon_Accel": 100.0, "Y_Plan_Accel": -160.0, "X_Articulation": 230.0, "Z_Articulation": 373.0,
                                              "H50_X_Contact_Deb_Course": 386.0835, "H50_Z_Contact_Deb_Course": 243.7651})
    trans = _write_export(tmp_path, "trans", {"X_HX": 1207.0, "Y_HX": -350.0, "Z_HX": 400.0})
    said = []
    monkeypatch.setattr(cmds, "_say", lambda title, text, error=False: said.append((title, text, error)))
    monkeypatch.setattr(cmds.QtWidgets.QFileDialog, "getOpenFileNames", staticmethod(lambda *a, **k: ([accel, trans], "")))
    cmds.action_pedalier_import()
    assert said[-1][0] == "Pédalier" and "1 pédale(s) créée(s)" in said[-1][1] and not said[-1][2]
    cmds.action_pedalier_mannequin()
    assert "Mannequin H50 posé" in said[-1][1] and not said[-1][2]
    monkeypatch.setattr(cmds.QtWidgets.QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: ("", "")))
    cmds.action_colonne()                                              # dialogue annulé : rien ne se passe
    assert said[-1][0] == "Pédalier"


def test_the_pedalier_dimension_table_gives_the_h95_angles_of_the_pedal_design(tmp_path, doc):
    from ergonomy_core import pedal as PD
    from ergonomy_core import pedalier as PL
    assert K.dimensions_for("H95", "pedalier_v2_0")["Longueur_cuisse"] == 463 and K.dimensions_for("H95")["Longueur_cuisse"] == 472
    assert K.dimensions_for("CRASH", "pedalier_v2_0")["Longueur_tibia"] == 412.5
    with pytest.raises(KeyError):
        K.dimensions_for("H95", "autre")
    base = pathlib.Path(r"C:\Users\ama92\Documents\info technique automobile\RAG\MG_IV\MG_IV\EnsemblePedalier")
    files = [base / n for n in ("epure_pedale_accelerateur_v2.1.CATPart.catia_export.json", "ergonomie_transversale_v1.1.CATPart.catia_export.json", "epure_repose_pied_v2.1.CATPart.catia_export.json")]
    if not all(f.is_file() for f in files):
        pytest.skip("exports réels de l'ensemble pédalier absents")
    PL.import_files(doc, [str(f) for f in files])
    sk = PL.place_mannequin(doc, "H95", "debut", table="pedalier_v2_0", heel="repose_pied")
    assert str(sk.DimTable) == "pedalier_v2_0" and sk.Erreur == "" and abs(sk.AnkleAngle.Value - 82.75) < 0.5        # CATIA : 82,75°
    sk = PL.place_mannequin(doc, "H95", "fin", table="pedalier_v2_0", heel="repose_pied")
    assert abs(sk.AnkleAngle.Value - 99.06) < 0.5                                                                   # CATIA : 99,06°
    sk = PL.place_mannequin(doc, "H95", "debut")                                  # décisions : dimensions v1.2 (cuisse 472) et talon de l'accélérateur
    assert str(sk.DimTable) == "positionnement_v1_2" and sk.HeelPoint.x == pytest.approx(498.5016, abs=1e-3) and sk.HPoint.x == pytest.approx(1306.756, abs=0.01)


# ------------------------------------------------------------------------- colonne de direction
def _column_export(tmp_path):
    return _write_export(tmp_path, "colonne", {"X_Point_A": 955.5, "Y_Point_A": -370.0, "Z_Point_A": 689.5, "X_Point_B": 408.949, "Y_Point_B": -382.603, "Z_Point_B": 459.762,
                                               "X_Point_C": 221.757, "Y_Point_C": -94.592, "Z_Point_C": 295.901, "X_Point_D": 159.073, "Y_Point_D": -192.2, "Z_Point_D": 114.881,
                                               "X_Pt1_axe_cremaillere": 177.5, "Y_Pt1_axe_cremaillere": 300.0, "Z_Pt1_axe_cremaillere": 108.5,
                                               "X_Pt2_axe_cremaillere": 177.5, "Y_Pt2_axe_cremaillere": -300.0, "Z_Pt2_axe_cremaillere": 108.5, "rayon_cremaillere": 19.5,
                                               "distance_AB": 593.006, "longueur_BC": 380.581, "distance_CD": 215.0, "devers_AB": -1.321, "inclinaison_CD": 19.1, "devers_CD": 27.0,
                                               "reglage_haut": 20.0, "reglage_bas": -20.0, "reglage_court": -30.0, "reglage_long": 30.0})


def test_the_steering_column_measures_follow_the_catia_conventions(tmp_path, doc):
    from ergonomy_core import colonne as CL
    from ergonomy_core import colonne_doc as CD
    path = _column_export(tmp_path)
    column = CL.read(X.load(path))
    m = CL.measures(column["points"], column["rack"])
    assert m["angle_cardan_B"] == pytest.approx(52.84, abs=0.01) and m["angle_cardan_C"] == pytest.approx(80.657, abs=0.01)
    assert m["devers_AB"] == pytest.approx(-1.321, abs=0.001) and m["inclinaison_CD"] == pytest.approx(19.1, abs=0.01) and m["devers_CD"] == pytest.approx(27.0, abs=0.01)
    assert m["distance_D_axe_cremaillere"] == pytest.approx(19.5, abs=0.01)                                  # le pignon est sur le cylindre de la crémaillère
    assert max(abs(v[2]) for v in CL.check(column).values()) < 0.01
    assert CL.wheel_in_mannequin_frame(column, (1300.0, -350.0, 500.0)) == pytest.approx((344.5, 189.5))
    text, _col = CD.import_file(doc, path)
    group = CD.find_group(doc)
    assert {o.Label for o in group.Group} >= {"Colonne : segments", "Colonne : crémaillère"} and "cardans 52.8° en B et 80.7° en C" in text
    with pytest.raises(ValueError):
        CL.read(X.load(_write_export(tmp_path, "autre2", {"Truc": 1.0})))


def test_the_real_steering_column_export_is_reproduced_to_the_millimetre():
    from ergonomy_core import colonne as CL
    path = pathlib.Path(r"C:\Users\ama92\Documents\info technique automobile\RAG\MG_IV\MG_IV\PositionColonne\colonne_de_direction_avec_reglages.CATPart.catia_export.json")
    if not path.is_file():
        pytest.skip("export réel de la colonne absent")
    column = CL.read(X.load(str(path)))
    assert len(CL.check(column)) == 10 and max(abs(v[2]) for v in CL.check(column).values()) < 1e-6
    assert column["wheel"]["rayon"] == 190 and column["type"] == "Double reglage"


def test_the_seat_h_points_lie_on_the_slide_line_through_the_reference_hx():
    from ergonomy_core import pedal as PD
    h95 = PD.seat_h_point((1207.0, 400.0), "H95")
    assert h95 == pytest.approx((1306.756, 393.024), abs=0.001)                  # point H95 du modèle d'ergonomie transversale, retrouvé par la glissière à 4°
    f05 = PD.seat_h_point((1207.0, 400.0), "F05")
    assert f05 == pytest.approx((1207.0 - 110 * math.cos(math.radians(4)), 400.0 + 110 * math.sin(math.radians(4))), abs=1e-6) and f05[0] < 1207.0 and f05[1] > 400.0
    assert PD.seat_h_point((1207.0, 400.0), "H50") == (1207.0, 400.0)


# ------------------------------------------------------------------------- recherche de position Hx / pédale
def test_the_kinematics_constraint_solver_reproduces_the_catia_h95_model_and_round_trips_between_kinematics():
    from ergonomy_core import mannequin2d as MM
    from ergonomy_core import position as PS
    dims = K.dimensions_for("H95")
    # export M000308168 (cinématique Libre_Direction_pedale) : H à l'origine, talon, pédale
    values = {"X_HX": 0.0, "Z_HX": 0.0, "X_talon": -710.016183, "Z_talon": -298.866199, "X_pedale": -867.165016, "Z_pedale": -164.132223}
    state = PS.solve_constraints(dims, "Libre_Direction_pedale", values)
    m = state["measures"]
    assert m["angle_semelle_tibia"] == pytest.approx(84.2504, abs=1e-3) and m["angle_semelle_horizontale"] == pytest.approx(40.6086, abs=1e-3)
    assert m["hauteur_assise"] == pytest.approx(298.866, abs=1e-3) and m["profondeur_assise"] == pytest.approx(710.016, abs=1e-3) and m["distance_talon_pedale"] == pytest.approx(207.0, abs=0.01)
    for kinematics in MM.KINEMATICS_ACTIVE:                                   # chaque cinématique, pilotée par les valeurs mesurées, redonne la même géométrie
        again = PS.solve_constraints(dims, kinematics, {k: m[k] for k in MM.KINEMATICS_ACTIVE[kinematics]}, guess={"hip": (0.0, 0.0), "talon": (700.0, -290.0), "pedal": (850.0, -170.0)})
        assert again["knee"] == pytest.approx(state["knee"], abs=1e-4), kinematics
        assert again["pedal"] == pytest.approx(state["pedal"], abs=1e-4), kinematics
    with pytest.raises(ValueError):
        PS.solve_constraints(dims, "Point_HX_fixe", {"X_HX": 0.0})


def test_the_h_search_finds_the_reference_hx_from_the_pedal_design_and_returns_the_seat_height():
    from ergonomy_core import pedal as PD
    from ergonomy_core import position as PS
    dims = K.dimensions_for("H50")
    talon = (0.0, 0.0)
    inputs = PD.mannequin_pedal_inputs({"talon": (498.5016, 100.0), "contacts": {"H50": {"debut": (386.0835, 243.7651)}}}, (1207.0, 400.0), "H50", "debut")
    pedal = (inputs["pedal"][0] - inputs["talon"][0], inputs["pedal"][1] - inputs["talon"][1])           # pédale relative au talon
    found = PS.search_h(dims, talon, pedal, 78.0)
    assert found["profondeur_assise"] == pytest.approx(708.5, abs=0.5) and found["hauteur_assise"] == pytest.approx(300.0, abs=0.5)     # Hx de référence (1207 ; 400), talon à Z 100
    assert found["courbe_reelle"] and PS.comfort_height(710.016) == pytest.approx(298.866, abs=0.01) and PS.comfort_height(708.5) == pytest.approx(300.0, abs=0.01)
    assert PS.comfort_height(710.016, PS.load_comfort_curve()) == PS.comfort_height(710.016)
    assert abs(PS.comfort_height(710.016, [(x, 0.0) for x in range(1, 4)]) - 0.0) < 1e-9                              # courbe fournie : elle l'emporte
    assert abs(PS.comfort_height(710.016, [(522.108, 690.001), (710.016, 298.866), (874.244, 100.002)]) - 298.866) < 1e-9
    flat = [(x, 100.0 + 0.5 * (800 - x)) for x in range(500, 901, 25)]
    assert PS.comfort_height(700.0, flat) == pytest.approx(150.0, abs=1e-6)                                  # courbe échantillonnée : interpolation linéaire
    with pytest.raises(ValueError):
        PS.search_h(dims, talon, (150.0, 150.0), 20.0)                                                      # une cuisse ne rejoint pas la courbe


def test_the_pedalier_position_search_returns_the_seat_height_and_can_place_the_mannequin(tmp_path, doc):
    from ergonomy_core import builders as BB
    from ergonomy_core import pedalier as PL
    accel = _write_export(tmp_path, "accel", {"X_Point_Talon_Accel": 498.5016, "Z_Point_Talon_Accel": 100.0, "Y_Plan_Accel": -160.0, "X_Articulation": 230.0, "Z_Articulation": 373.0,
                                              "H50_X_Contact_Deb_Course": 386.0835, "H50_Z_Contact_Deb_Course": 243.7651, "H50_Angle_Tibia_Semelle_Debut_Course": 78.0})
    trans = _write_export(tmp_path, "trans", {"X_HX": 1207.0, "Y_HX": -350.0, "Z_HX": 400.0})
    PL.import_files(doc, [accel, trans])
    r = PL.search_position(doc, "H50", "debut")
    assert r["hauteur_assise"] == pytest.approx(300.0, abs=0.5) and r["hx"][0] == pytest.approx(1207.0, abs=0.5) and r["ecart_glissiere"] < 0.7 and r["tibia_angle"] == 78.0
    assert r["approximation"] is False
    PL.search_position(doc, "H50", "debut", apply=True)
    skeleton = BB.find_skeleton(doc)
    assert skeleton.HPoint.x == pytest.approx(r["hx"][0], abs=1e-6) and skeleton.Erreur == "" and abs(skeleton.AnkleAngle.Value - 78.0) < 0.5
    with pytest.raises(ValueError):
        PL.search_position(doc, "F05", "debut")                                  # pas de contact F05 dans l'épure


# ------------------------------------------------------------------------- angles de moindre inconfort et relation de confort
def test_the_comfort_relation_rebuilds_the_comfort_curve_of_the_h50_up_to_330_mm_of_seat_height():
    from ergonomy_core import comfort as CF
    from ergonomy_core import position as PS
    dims = K.dimensions_for("H50")
    curve = PS.load_comfort_curve()
    for height in (150.0, 200.0, 250.0, 300.0, 330.0):
        dx, sole = CF.relation_hx(dims, height)
        assert PS.comfort_height(dx, curve) == pytest.approx(height, abs=0.5), height              # cuisse à 18°, tibia-semelle à 78° : la courbe CATIA est retrouvée
    dx, sole = CF.relation_hx(dims, 300.0)
    assert dx == pytest.approx(708.5, abs=0.5) and sole == pytest.approx(52.0, abs=0.2)          # Hx de référence : H à 708,5 mm du talon
    with pytest.raises(ValueError):
        CF.relation_hx(dims, 370.0)                                                              # au-delà de 330 mm l'angle de cuisse n'est plus constant


def test_the_catia_posture_is_inside_the_comfort_limits_and_a_stretched_arm_is_reported():
    from ergonomy_core import comfort as CF
    posture = B.catia_posture("H50")
    pts = K.solve(K.dimensions_for("H50"), posture["talon"], posture["hand"], posture["torso"], posture["shoe_tibia"])
    result = CF.check(pts, posture["torso"])
    assert all(v[3] for v in result.values()) and result["A4"][0] == pytest.approx(101.944, abs=0.01)       # posture CATIA : cheville 93,9 + 8, dans 86-105
    assert result["A5"][0] == pytest.approx(20.43, abs=0.05) and result["A6"][0] == pytest.approx(110.17, abs=0.05) and result["A2"][0] == pytest.approx(98.59, abs=0.05)
    assert CF.out_of_limits(pts, 25.0) == ""
    assert CF.check(pts, 25.0, CF.WHEEL_ZONE)["A5"][3] and CF.check(pts, 25.0, CF.WHEEL_ZONE)["A6"][3]
    close = K.solve(K.dimensions_for("H50"), posture["talon"], (100.0, 330.0), 25.0, posture["shoe_tibia"])               # main près du buste : coude trop fermé
    assert "A6 coude (bras - avant-bras) 56.0°" in CF.out_of_limits(close, 25.0)
    reach = K.solve(K.dimensions_for("H50"), posture["talon"], (425.0, 340.0), 25.0, posture["shoe_tibia"])           # bras presque tendu
    assert CF.out_of_limits(reach, 25.0) == "" and "A5" in CF.out_of_limits(reach, 25.0, CF.WHEEL_ZONE)             # confort 0-45° mais zone volant 5-40°
    tilted = CF.out_of_limits(pts, 40.0)
    assert "A1" in tilted and "40.0°" in tilted


def test_the_skeleton_lists_the_angles_outside_the_comfort_limits(doc):
    sk = B.create_skeleton(doc)
    assert sk.Confort == ""
    sk.TorsoAngle = 40.0
    doc.recompute()
    assert "A1" in sk.Confort and sk.Erreur == ""


# ------------------------------------------------------------------------- zone d'implantation du volant (objet générique OG411)
_ZONE_CATIA = {      # sommets de Zone_Implantation_H50 / _H50_Haut / _H50_Bas du modèle CATIA (X, Z véhicule) : arc/haut, arc/colonne, colonne/cuisse, cuisse/atteinte, atteinte/haut
    "nominal": ((1300.0, 500.0), 29.0, [(1038.60, 914.18), (1041.19, 865.75), (947.37, 813.75), (905.98, 829.02), (921.08, 914.18)]),
    "haut": ((1294.936, 532.907), 31.0, [(1033.5, 947.1), (1036.9, 892.0), (931.3, 828.5), (903.2, 837.3), (920.1, 947.1)]),
    "bas": ((1314.211, 466.454), 27.0, [(1052.8, 880.6), (1055.3, 832.8), (972.5, 790.6), (917.8, 812.6), (931.1, 880.6)]),
}


@pytest.mark.parametrize("case", sorted(_ZONE_CATIA))
def test_the_h50_wheel_zone_reproduces_the_catia_polygon(case):
    from ergonomy_core import volant as VL
    h, angle, expected = _ZONE_CATIA[case]
    zone = VL.zone_h50_from_hx(h, floor_z=135.0, params={"angle_volant": angle})
    tolerance = 0.01 if case == "nominal" else 0.1                              # sommets du Haut / Bas relevés au dixième
    for got, want in zip(zone["vertices"], expected):
        assert math.dist(got, want) < tolerance, (case, got, want)
    if case == "nominal":
        g = zone["geometry"]
        assert g["shoulder"] == pytest.approx((1493.137, 914.183), abs=0.01) and g["reach_min"] == pytest.approx(454.533, abs=0.001)
        assert g["thigh_slope"] == pytest.approx(20.246, abs=0.005) and zone["talon"] == pytest.approx((676.596, 135.0), abs=0.01)


def test_the_wheel_zone_follows_the_hx_and_rejects_impossible_seat_heights(doc):
    from ergonomy_core import volant as VL
    from ergonomy_core import volant_doc as VD
    moved = VL.zone_h50_from_hx((1350.0, 520.0), floor_z=155.0)
    base = VL.zone_h50_from_hx((1300.0, 500.0), floor_z=135.0)
    assert all(math.dist((a[0] - 50.0, a[1] - 20.0), b) < 1e-6 for a, b in zip(moved["vertices"], base["vertices"]))      # translation de Hx : la zone suit
    with pytest.raises(ValueError):
        VL.zone_h50_from_hx((1300.0, 900.0), seat_height=800.0)                                                        # hors de la courbe de confort
    text, zone = VD.build(doc, (1300.0, -350.0, 500.0), 365.0)
    group = VD.find_group(doc)
    assert {o.Label for o in group.Group} == {"Zone volant : contour", "Zone volant : volant (position centrale)", "Zone volant : repères"} and "portée minimale 454.5 mm" in text
    contour = next(o for o in group.Group if o.Label == "Zone volant : contour")
    assert len(contour.Shape.Edges) == 5 and abs(contour.Shape.BoundBox.YMin + 350.0) < 1e-6
    assert contour.Shape.BoundBox.ZMax == pytest.approx(914.18, abs=0.01) and contour.Shape.BoundBox.XMax == pytest.approx(1041.19, abs=0.1)
    # le tracé est remplacé et non dupliqué
    VD.build(doc, (1300.0, -350.0, 500.0), 365.0)
    assert len([o for o in doc.Objects if o.Label == "Zone volant : contour"]) == 1


def test_the_architecture_pdc_wheel_command_draws_the_zone(doc, monkeypatch):
    arch, cmds = _arch_pdc()
    App.setActiveDocument(doc.Name)
    said = []
    monkeypatch.setattr(cmds, "_say", lambda title, text, error=False: said.append((title, text, error)))
    monkeypatch.setattr(cmds, "_ask_volant", lambda default_h: {"x": 1300.0, "y": -350.0, "z": 500.0, "seat": 365.0, "angle": 29.0})
    cmds.action_volant()
    assert said[-1][0] == "Zone volant" and not said[-1][2] and "Zone d'implantation du centre volant" in said[-1][1]
    monkeypatch.setattr(cmds, "_ask_volant", lambda default_h: None)
    count = len(said)
    cmds.action_volant()                                                                      # annulé : rien de plus
    assert len(said) == count


# ------------------------------------------------------------------------- projet PDC : valeurs instanciées, loi de glissière à crans, déplacements haut et bas
def test_the_slide_law_moves_the_seat_along_the_inclined_line_by_notches():
    from ergonomy_core import projet as PR
    project = PR.defaults()
    project.update(hx=(1207.0, -350.0, 400.0), slide_angle=6.0, slide_step=10.0)
    project["travel"] = {"F05": 114.0, "H05": 55.0, "H95": 96.0}
    assert PR.snap(114.0, 10.0) == 110.0 and PR.snap(96.0, 10.0) == 100.0 and PR.snap(7.0, 0) == 7.0
    assert PR.signed_travel(project, "H50") == 0.0 and PR.signed_travel(project, "F05") == -110.0 and PR.signed_travel(project, "H95") == 100.0     # F05 vers l'avant, H95 vers l'arrière
    f05, h95 = PR.slide_point((1207.0, 400.0), project, "F05"), PR.slide_point((1207.0, 400.0), project, "H95")
    a = math.radians(6.0)
    assert h95 == pytest.approx((1207.0 + 100.0 * math.cos(a), 400.0 - 100.0 * math.sin(a))) and f05 == pytest.approx((1207.0 - 110.0 * math.cos(a), 400.0 + 110.0 * math.sin(a)))
    points = PR.seat_points(project, rule=False)
    assert points["H50"]["nominal"] == (1207.0, 400.0) and points["H50"]["haut"] == (1207.0 - 35.0, 400.0 + 35.0) and points["H95"]["bas"] == pytest.approx((h95[0] + 35.0, h95[1] - 35.0))
    with pytest.raises(ValueError):
        PR.seat_points(PR.defaults())                                           # Hx non renseigné : valeurs génériques non instanciées
    with pytest.raises(ValueError):
        PR.signed_travel(project, "SAE")


def test_the_project_object_stores_the_instantiated_values_and_drives_the_pedalier(tmp_path, doc):
    from ergonomy_core import pedalier as PL
    from ergonomy_core import projet_doc as PJ
    assert PJ.find(doc) is None and PJ.get(doc)["instantiated"] is False and PJ.get(doc)["hx"] is None
    accel = _write_export(tmp_path, "accel", {"X_Point_Talon_Accel": 498.5016, "Z_Point_Talon_Accel": 100.0, "Y_Plan_Accel": -160.0, "X_Articulation": 230.0, "Z_Articulation": 373.0,
                                              "H50_X_Contact_Deb_Course": 386.0835, "H50_Z_Contact_Deb_Course": 243.7651, "H95_X_Contact_Deb_Course": 378.8343,
                                              "H95_Z_Contact_Deb_Course": 252.1684, "H50_Angle_Tibia_Semelle_Debut_Course": 78.0})
    trans = _write_export(tmp_path, "trans", {"X_HX": 1207.0, "Y_HX": -350.0, "Z_HX": 400.0, "Angle_de_glissiere": 4.0, "Course_H95": 100.0})
    PL.import_files(doc, [accel, trans])
    generic = PL.place_mannequin(doc, "H95", "debut")                           # projet non instancié : Hx et glissière de l'export importé (valeurs génériques)
    assert generic.HPoint.x == pytest.approx(1207.0 + 100.0 * math.cos(math.radians(4.0)), abs=1e-3)
    PJ.update(doc, {"hx": (1250.0, -360.0, 420.0), "slide_angle": 6.0, "slide_step": 10.0, "travel": {"H95": 87.0}})        # 87 mm -> cran de 90 mm
    obj = PJ.find(doc)
    assert obj.Instancie and obj.HxDonne and obj.AngleGlissiere == 6.0 and PJ.get(doc)["hx"] == (1250.0, -360.0, 420.0)
    sk = PL.place_mannequin(doc, "H95", "debut")
    assert sk.HPoint.x == pytest.approx(1250.0 + 90.0 * math.cos(math.radians(6.0)), abs=1e-3) and sk.HPoint.z == pytest.approx(420.0 - 90.0 * math.sin(math.radians(6.0)), abs=1e-3)
    assert sk.HPoint.y == pytest.approx(-360.0) and sk.Erreur == ""


def test_the_architecture_pdc_project_command_instantiates_the_project_and_the_wheel_command_uses_it(doc, monkeypatch):
    from ergonomy_core import projet_doc as PJ
    arch, cmds = _arch_pdc()
    App.setActiveDocument(doc.Name)
    said = []
    monkeypatch.setattr(cmds, "_say", lambda title, text, error=False: said.append((title, text, error)))
    values = {"hx": (1250.0, -350.0, 480.0), "slide_angle": 5.0, "slide_step": 10.0, "travel": {"F05": 120.0, "H05": 60.0, "H95": 90.0}, "riser_up": (-30.0, 30.0),
              "riser_down": (30.0, -30.0), "seat_height": 350.0, "wheel_angles": {"bas": 26.0, "nominal": 28.0, "haut": 30.0}}
    monkeypatch.setattr(cmds, "_ask_projet", lambda current: values)
    cmds.action_projet()
    assert said[-1][0] == "Projet PDC" and not said[-1][2] and "H50 : H nominal X 1250.0 / Z 480.0" in said[-1][1] and "F05 : H nominal" in said[-1][1]
    assert PJ.get(doc)["travel"]["F05"] == 120.0 and PJ.get(doc)["wheel_angles"]["nominal"] == 28.0 and PJ.get(doc)["instantiated"]
    asked = []
    monkeypatch.setattr(cmds, "_ask_volant", lambda default_h: asked.append(default_h) or None)
    cmds.action_volant()
    assert asked == [(1250.0, -350.0, 480.0)]                                      # le volant part du Hx instancié


def test_the_riser_law_puts_the_pedal_point_on_the_pedal_arc_like_the_catia_h50_high_and_low_positions(doc):
    from ergonomy_core import projet as PR
    from ergonomy_core import projet_doc as PJ
    project = PR.defaults()
    project.update(hx=(1300.0, -350.0, 500.0), slide_angle=4.0, seat_height=365.0)        # valeurs du modèle zone volant : rehausse (-35 ; 35) / (35 ; -35)
    haut, bas = PR.riser_h50(project, "haut"), PR.riser_h50(project, "bas")
    assert math.dist(haut, (1294.936, 532.907)) < 0.2 and math.dist(bas, (1314.211, 466.454)) < 0.6        # points H50_Haut et H50_Bas du modèle CATIA
    tan = math.tan(math.radians(4.0))
    assert haut[1] == pytest.approx(535.0 - (haut[0] - 1265.0) * tan, abs=1e-6) and bas[1] == pytest.approx(465.0 - (bas[0] - 1335.0) * tan, abs=1e-6)     # sur la droite de rehausse
    points = PR.seat_points(project)
    assert points["H50"]["haut"] == haut and points["H50"]["bas"] == bas and points["H50"]["nominal"] == (1300.0, 500.0)
    simple = PR.seat_points(project, rule=False)
    assert simple["H50"]["haut"] == (1265.0, 535.0) and simple["H95"]["bas"] == pytest.approx((simple["H95"]["nominal"][0] + 35.0, simple["H95"]["nominal"][1] - 35.0))
    mine = dict(project, riser_up=(-15.0, 25.0), riser_down=(13.0, -25.0))                                  # rehausse (-15 ; 25) / (13 ; -25) d'un autre exemplaire du modèle
    h2, b2 = PR.riser_h50(mine, "haut"), PR.riser_h50(mine, "bas")
    assert h2 == pytest.approx((1295.893, 524.238), abs=0.01) and b2 == pytest.approx((1308.791, 475.294), abs=0.01)
    assert h2[1] == pytest.approx(525.0 - (h2[0] - 1285.0) * tan, abs=1e-6)                                  # le point de passage définit la droite
    with pytest.raises(ValueError):
        PR.riser_h50(PR.defaults(), "haut")
    PJ.update(doc, dict(project, travel={}))
    got = PJ.get(doc)
    assert got["pedal_arc"] == (653.371, -109.017, 174.142) and got["heel_pedal_distance"] == 190.0 and got["tibia_sole"] == 78.0


def test_the_wheel_zone_is_drawn_for_the_high_and_low_seat_positions_with_the_riser_law(doc):
    from ergonomy_core import projet as PR
    from ergonomy_core import volant_doc as VD
    project = PR.defaults()
    project.update(hx=(1300.0, -350.0, 500.0))
    text, zone = VD.build(doc, (1300.0, -350.0, 500.0), 365.0, project=project)
    group = VD.find_group(doc)
    assert {o.Label for o in group.Group} >= {"Zone volant : contour", "Zone volant : contour haut", "Zone volant : contour bas"}
    assert set(zone["variants"]) == {"haut", "bas"} and "Position haut" in text and "Position bas" in text
    expected = {"haut": [(1033.5, 947.1), (1036.9, 892.0), (931.3, 828.5), (903.2, 837.3), (920.1, 947.1)], "bas": [(1052.8, 880.6), (1055.3, 832.8), (972.5, 790.6), (917.8, 812.6), (931.1, 880.6)]}
    for key, (_h, z) in zone["variants"].items():
        assert max(math.dist(a, b) for a, b in zip(z["vertices"], expected[key])) < 1.0               # zones Haut / Bas du modèle CATIA à moins de 1 mm (point H par la loi de rehausse)


def test_the_macro_v34_exports_the_definition_of_wire_and_surface_elements(mock_export):
    data = X.load(str(mock_export))
    assert data["generator"].startswith("ExportKnowledge v3.4")
    nodes = {n["name"]: n for _d, n in X.construction_nodes(data)}
    assert nodes["Ligne_buste"]["definition"]["Point1"] == {"ref": "Point.1"}          # références par nom : distances, angles, axes et supports pour les translations, rotations, plans…
    assert nodes["PT_HX"]["definition"] == {}


def test_the_steering_column_adjustments_reproduce_the_catia_cardan_angles(tmp_path):
    from ergonomy_core import colonne as CL
    path = _write_export(tmp_path, "colonne2", {"X_Point_A": 955.5, "Y_Point_A": -370.0, "Z_Point_A": 689.5, "X_Point_B": 408.949091686, "Y_Point_B": -382.603401390, "Z_Point_B": 459.762378069,
                                                "X_Point_C": 221.757, "Y_Point_C": -94.592, "Z_Point_C": 295.901, "X_Point_D": 159.073, "Y_Point_D": -192.2, "Z_Point_D": 114.881,
                                                "X_Pt1_axe_cremaillere": 177.5, "Y_Pt1_axe_cremaillere": 300.0, "Z_Pt1_axe_cremaillere": 108.5, "X_Pt2_axe_cremaillere": 177.5,
                                                "Y_Pt2_axe_cremaillere": -300.0, "Z_Pt2_axe_cremaillere": 108.5, "rayon_cremaillere": 19.5, "reglage_haut": 20.0, "reglage_bas": -20.0,
                                                "reglage_court": -30.0, "reglage_long": 30.0, "distance_boitier Pt B": 55.0, "Hauteur_boitier_AB": 30.0})
    column = CL.read(X.load(path))
    assert CL.pivot(column) == pytest.approx((448.006, -381.703, 508.731), abs=0.03)                    # pivot du modèle CATIA : 55 mm de B vers A, 30 mm au-dessus de l'axe
    height = CL.height_positions(column)
    assert height["haut"]["A"] == pytest.approx((948.444, -370.163, 708.213), abs=0.01) and height["bas"]["A"] == pytest.approx((961.857, -369.853, 670.538), abs=0.01)
    assert height["haut"]["angle"] == pytest.approx(2.1267, abs=1e-3) and height["bas"]["angle"] == pytest.approx(-2.1267, abs=1e-3)
    assert (height["haut"]["cardan_B"], height["haut"]["cardan_C"]) == pytest.approx((52.179, 80.796), abs=0.005)       # Angle_de_cardan_en_B+ / C+ du modèle
    assert (height["bas"]["cardan_B"], height["bas"]["cardan_C"]) == pytest.approx((53.588, 80.518), abs=0.005)        # Angle_de_cardan_en_B- / C- du modèle
    assert math.dist(height["haut"]["B"], (410.39, -382.57, 458.16)) < 0.05 and math.dist(height["haut"]["B"], column["points"]["C"]) == pytest.approx(380.581, abs=0.01)
    depth = CL.depth_positions(column)
    assert depth["court"]["A"] == pytest.approx((927.850, -370.638, 677.878), abs=0.01) and depth["long"]["A"] == pytest.approx((983.150, -369.362, 701.122), abs=0.01)
    column["settings_type"] = "AB fixe"
    with pytest.raises(ValueError):
        CL.height_positions(column)


def test_the_wheel_adjustment_range_rebuilds_the_catia_height_and_depth_zone(doc, monkeypatch):
    from ergonomy_core import reglage_volant as RV
    from ergonomy_core import volant_doc as VD
    zone = RV.plage_hauteur_profondeur((993.793978524824, 878.441750100761), (967.25733987733, 816.299678130305))
    assert zone["centre"] == pytest.approx((461.458, 558.582), abs=0.01) and (zone["r_int"], zone["r_ext"]) == pytest.approx((567.67, 621.04), abs=0.01)
    for got, want in zip(zone["sommets"], [(948.0, 851.0), (993.8, 878.4), (1014.8, 840.5), (967.3, 816.3)]):
        assert math.dist(got, want) < 0.1                                                    # sommets de la zone « hauteur + profondeur avec rehausse » du modèle CATIA
    assert zone["point_a"] == pytest.approx((981.14, 846.65), abs=0.6)
    short = RV.plage_hauteur_profondeur((993.794, 878.442), (975.0, 825.0))                  # écart de rayons inférieur au débattement : rayon extérieur = intérieur + 50
    assert short["r_ext"] - short["r_int"] == pytest.approx(50.0, abs=1e-6)
    with pytest.raises(ValueError):
        RV.plage_hauteur_profondeur((993.794, 878.442), (967.257, 816.300), 30.0, 30.0)
    text, _z = VD.build_plage(doc, -350.0, (993.794, 878.442), (967.257, 816.300))
    group = doc.getObject(VD.PLAGE_GROUP)
    assert {o.Label for o in group.Group} == {"Plage de réglage : contour", "Plage de réglage : repères"} and "rayons 567.7 à 621.0 mm" in text
    contour = next(o for o in group.Group if o.Label == "Plage de réglage : contour")
    assert len(contour.Shape.Edges) == 4 and contour.Shape.BoundBox.YMin == pytest.approx(-350.0) and contour.Shape.BoundBox.XMax == pytest.approx(1014.8, abs=0.5)
    arch, cmds = _arch_pdc()
    App.setActiveDocument(doc.Name)
    said = []
    monkeypatch.setattr(cmds, "_say", lambda title, text, error=False: said.append((title, text, error)))
    monkeypatch.setattr(cmds, "_ask_plage", lambda project: {"ht_x": 993.794, "ht_z": 878.442, "bp_x": 967.257, "bp_z": 816.3, "y": -350.0, "a_haut": 31.0, "a_bas": 27.0, "deb": 50.0})
    cmds.action_volant_plage()
    assert said[-1][0] == "Plage de réglage du volant" and not said[-1][2]
