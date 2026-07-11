# -*- coding: utf-8 -*-
from __future__ import annotations
import ast, json, sys, uuid, zipfile
from pathlib import Path
import pytest
App = pytest.importorskip("FreeCAD")
ROOT = Path(__file__).resolve().parents[1]
for extra in (ROOT, ROOT / "Automotive", ROOT / "AutomotiveCore"):
    if str(extra) not in sys.path: sys.path.insert(0, str(extra))
import automotive_api  # noqa
from automotive_core.command_api import CommandAPI
from simulation.fmu import inspect_fmu
from simulation.federation import audit_study, federation_manifest, make_coupling, make_participant, make_study
pytestmark = pytest.mark.freecad

FMI3 = """<fmiModelDescription fmiVersion='3.0' modelName='Plant' instantiationToken='tok'><CoSimulation modelIdentifier='p'/><ModelVariables><Float64 name='force' valueReference='1' causality='input' unit='N'/><Float64 name='speed' valueReference='2' causality='output' unit='m/s'/></ModelVariables></fmiModelDescription>"""
FMI2 = """<fmiModelDescription fmiVersion='2.0' modelName='Ctrl' guid='guid'><ModelExchange modelIdentifier='c'/><ModelVariables><ScalarVariable name='speed' valueReference='1' causality='input'><Real unit='m/s'/></ScalarVariable><ScalarVariable name='force' valueReference='2' causality='output'><Real unit='N'/></ScalarVariable></ModelVariables></fmiModelDescription>"""

@pytest.fixture
def doc():
    value = App.newDocument("Federation_%s" % uuid.uuid4().hex[:8]); value.UndoMode = 1
    yield value
    try: App.closeDocument(value.Name)
    except Exception: pass

def _fmu(path, xml=FMI3, extra=None):
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("modelDescription.xml", xml)
        archive.writestr("binaries/x86_64-windows/model.dll", b"never executed")
        for name, data in extra or []: archive.writestr(name, data)
    return path

def _var(name, unit=""):
    return {"name": name, "unit": unit, "causality": "input"}

def _pair(doc, units=("m", "m")):
    study = make_study(doc)
    a = make_participant(doc, study, "A", "MBD", "a", outputs=[_var("x", units[0])])
    b = make_participant(doc, study, "B", "FEM", "b", inputs=[_var("y", units[1])])
    return study, a, b

def test_inspect_fmi3_cosimulation(tmp_path):
    report = inspect_fmu(_fmu(tmp_path / "plant.fmu"))
    assert report["fmi_version"] == "3.0" and report["interfaces"] == ["CoSimulation"]
    assert report["outputs"][0]["name"] == "speed"

def test_inspect_fmi2_model_exchange(tmp_path):
    report = inspect_fmu(_fmu(tmp_path / "ctrl.fmu", FMI2))
    assert report["fmi_version"] == "2.0" and report["interfaces"] == ["ModelExchange"]
    assert report["instantiation_token"] == "guid"

def test_probe_lists_platform_but_never_executes_binary(tmp_path):
    report = inspect_fmu(_fmu(tmp_path / "m.fmu"))
    assert report["binary_platforms"] == ["x86_64-windows"] and report["executes_binaries"] is False

def test_fmu_requires_model_description(tmp_path):
    path = tmp_path / "bad.fmu"
    with zipfile.ZipFile(path, "w") as archive: archive.writestr("readme.txt", "x")
    with pytest.raises(ValueError, match="absent"): inspect_fmu(path)

def test_fmu_rejects_zip_traversal(tmp_path):
    path = tmp_path / "bad.fmu"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("modelDescription.xml", FMI3); archive.writestr("../evil", "x")
    with pytest.raises(ValueError, match="dangereuse"): inspect_fmu(path)

def test_fmu_rejects_doctype_and_entities(tmp_path):
    xml = "<!DOCTYPE x [<!ENTITY e SYSTEM 'file:///etc/passwd'>]><fmiModelDescription fmiVersion='3.0' modelName='x'/>"
    with pytest.raises(ValueError, match="interdites"): inspect_fmu(_fmu(tmp_path / "bad.fmu", xml))

def test_fmu_rejects_unsupported_version(tmp_path):
    with pytest.raises(ValueError, match="Version"): inspect_fmu(_fmu(tmp_path / "old.fmu", "<fmiModelDescription fmiVersion='1.0'/>") )

def test_study_persists_horizon_and_identity(doc):
    study = make_study(doc, "Study", "Étude", 0, 5, .02)
    assert len(study.StudyUUID) == 32 and study.StopTime == 5 and study.StepSize == pytest.approx(.02)

def test_study_rejects_invalid_horizon(doc):
    with pytest.raises(ValueError, match="Horizon"): make_study(doc, stop_time=0)

def test_abstract_multidomain_participants(doc):
    study, a, b = _pair(doc)
    assert [p.Domain for p in study.Participants] == ["MBD", "FEM"]
    assert a.Backend == "a" and b.Status == "DESCRIBED"

def test_fmu_participant_keeps_basename_hash_and_variables(doc, tmp_path):
    study = make_study(doc)
    participant = make_participant(doc, study, "Plant", "SYSTEM", "FMI", str(_fmu(tmp_path / "plant.fmu")))
    assert participant.ModelFileName == "plant.fmu" and len(participant.ModelSHA256) == 64
    assert json.loads(participant.OutputsJSON)[0]["name"] == "speed"

def test_coupling_persists_transform_and_sample_time(doc):
    study, a, b = _pair(doc); coupling = make_coupling(doc, study, a, "x", b, "y", 2, 3, .05)
    assert coupling.Scale == 2 and coupling.Offset == 3 and coupling.SampleTime == pytest.approx(.05)

def test_self_coupling_is_rejected(doc):
    study = make_study(doc); a = make_participant(doc, study, "A", "SYSTEM", "a")
    with pytest.raises(ValueError, match="Auto"): make_coupling(doc, study, a, "x", a, "y")

def test_ready_audit_and_execution_order(doc):
    study, a, b = _pair(doc); make_coupling(doc, study, a, "x", b, "y")
    report = audit_study(study)
    assert report["status"] == "READY" and report["execution_order"] == ["A", "B"]
    assert report["executes_solvers"] is False

def test_unknown_signal_makes_federation_invalid(doc):
    study = make_study(doc); a = make_participant(doc, study, "A", "MBD", "a"); b = make_participant(doc, study, "B", "FEM", "b")
    make_coupling(doc, study, a, "ghost", b, "missing")
    report = audit_study(study); assert report["status"] == "INVALID" and len(report["issues"]) == 2

def test_unit_mismatch_is_warning_not_silent(doc):
    study, a, b = _pair(doc, ("m", "mm")); make_coupling(doc, study, a, "x", b, "y", 1000)
    report = audit_study(study); assert report["status"] == "READY" and "Unités" in report["warnings"][0]

def test_cycle_requires_iterative_master(doc):
    study = make_study(doc)
    a = make_participant(doc, study, "A", "SYSTEM", "a", inputs=[_var("ai")], outputs=[_var("ao")])
    b = make_participant(doc, study, "B", "CONTROL", "b", inputs=[_var("bi")], outputs=[_var("bo")])
    make_coupling(doc, study, a, "ao", b, "bi"); make_coupling(doc, study, b, "bo", a, "ai")
    report = audit_study(study); assert report["status"] == "READY" and report["iterative_master_required"]

def test_manifest_is_self_contained_and_descriptive(doc):
    study, a, b = _pair(doc); make_coupling(doc, study, a, "x", b, "y")
    manifest = federation_manifest(study)
    assert manifest["schema"] == "automotive-federation-v1" and len(manifest["participants"]) == 2
    assert manifest["audit"]["executes_solvers"] is False

def test_command_api_full_workflow_export_and_reload(doc, tmp_path):
    api = CommandAPI(doc); names = {tool["name"] for tool in api.list_tools()}
    expected = {"AUTO_ProbeFMU", "AUTO_CreateSimulationStudy", "AUTO_AddSimulationParticipant", "AUTO_ConnectSimulationSignals", "AUTO_AuditSimulationFederation", "AUTO_ExportSimulationManifest"}
    assert expected.issubset(names)
    assert api.run_command("AUTO_CreateSimulationStudy", {"name":"Study","label":"Study","start_time":0,"stop_time":1,"step_size":.01}).ok
    base = {"study":"Study","model_path":"","cad_reference":""}
    assert api.run_command("AUTO_AddSimulationParticipant", {**base,"name":"A","domain":"MBD","backend":"a","inputs_json":"[]","outputs_json":json.dumps([_var("x","m")])}).ok
    assert api.run_command("AUTO_AddSimulationParticipant", {**base,"name":"B","domain":"FEM","backend":"b","inputs_json":json.dumps([_var("y","m")]),"outputs_json":"[]"}).ok
    assert api.run_command("AUTO_ConnectSimulationSignals", {"study":"Study","source":"A","source_variable":"x","target":"B","target_variable":"y","scale":1,"offset":0,"sample_time":.01}).ok
    audit = api.run_command("AUTO_AuditSimulationFederation", {"study":"Study"}); assert json.loads(audit.message)["status"] == "READY"
    exported = api.run_command("AUTO_ExportSimulationManifest", {"study":"Study","directory":str(tmp_path)}); assert Path(json.loads(exported.message)["path"]).is_file()
    path = tmp_path / "study.FCStd"; doc.saveCopy(str(path)); reopened = App.openDocument(str(path))
    try: assert reopened.getObject("Study").AutomotiveType == "SimulationStudy"
    finally: App.closeDocument(reopened.Name)

def test_simulation_modules_have_no_gui_network_or_binary_loading():
    for rel in ("Automotive/simulation/fmu.py", "Automotive/simulation/federation.py"):
        path = ROOT / rel; tree = ast.parse(path.read_text(encoding="utf-8")); imports = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import): imports.extend(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module: imports.append(node.module)
        assert not {"FreeCADGui", "requests", "urllib", "socket", "ctypes", "subprocess"}.intersection(imports)
