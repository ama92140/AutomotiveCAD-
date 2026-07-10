# -*- coding: utf-8 -*-
"""Étape 5 : AgentBridge MVP (dry-run, journal, schémas d'outils, UndoMode)."""

from __future__ import annotations

import json
import re
import sys
import uuid
from pathlib import Path

import pytest

App = pytest.importorskip("FreeCAD")
Part = pytest.importorskip("Part")

REPO_ROOT = Path(__file__).resolve().parents[1]
for extra in (str(REPO_ROOT), str(REPO_ROOT / "AdvancedSurface"),
              str(REPO_ROOT / "Automotive")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

import advanced_surface_api  # noqa: F401 — enregistre AS_*
import automotive_api  # noqa: F401 — enregistre AUTO_*
from automotive_core import errors
from automotive_core.agent_bridge import AgentBridge
from automotive_core.command_api import CommandAPI

pytestmark = pytest.mark.freecad


@pytest.fixture(autouse=True)
def _fresh_workbench_modules():
    """Les adaptateurs importent les factories AU MOMENT du build : purge
    des modules laissés par les tests à fakes (voir test_command_api_exposure)."""
    from conftest import _purge_workbench_modules

    _purge_workbench_modules()
    yield


@pytest.fixture
def doc():
    doc = App.newDocument("Bridge_%s" % uuid.uuid4().hex[:8])
    # volontairement SANS doc.UndoMode = 1 : la politique API doit le garantir
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


@pytest.fixture
def bridge(doc):
    return AgentBridge(doc, agent_name="test-agent")


def _snapshot(doc):
    """État observable du document (détection de toute modification).

    Les reprs volatils (adresse mémoire, ex. '<Shape object at 0x…>') sont
    remplacés par une empreinte stable pour ne pas fausser la comparaison.
    """
    state = []
    for obj in doc.Objects:
        props = {}
        for prop in obj.PropertiesList:
            try:
                text = str(getattr(obj, prop))
            except Exception:
                text = "<?>"
            if re.search(r" at [0-9A-Fa-fx]{8,}", text):
                if prop == "Shape":
                    shape = getattr(obj, "Shape", None)
                    text = ("shape(area=%.6f)" % shape.Area
                            if shape is not None and not shape.isNull() else "shape(null)")
                else:
                    text = "<repr volatil>"
            props[prop] = text
        state.append((obj.Name, props))
    return state


# ---------------------------------------------------------------------------
# Découverte / schémas
# ---------------------------------------------------------------------------

def test_agent_bridge_list_tools(bridge):
    tools = {t["name"]: t for t in bridge.list_tools()}
    for name in ("AS_CreateLoft", "AS_CreateSweep", "AS_CreateFill",
                 "AS_CreateOffset", "AS_CreateBlend",
                 "AUTO_NewVehicle", "AUTO_CreateConstructionPoint"):
        assert name in tools
        assert tools[name]["headless_supported"] is True
    # par défaut : pas de commandes GUI dans les tools
    assert "AdvancedSurface_Loft" not in tools
    assert "AdvancedSurface_Loft" in {
        t["name"] for t in bridge.list_tools(include_gui=True)
    }


def test_agent_bridge_describe_tool(bridge):
    tool = bridge.describe_tool("AS_CreateSweep")
    assert tool["workbench"] == "AdvancedSurface"
    assert tool["params_schema"]["solid"]["type"] == "bool"
    assert "spine" in tool["targets_schema"]
    assert tool["examples"] and tool["examples"][0]["command"] == "AS_CreateSweep"
    assert isinstance(tool["risks"], list)


def test_tool_schema_for_all_headless_commands(bridge):
    """Chaque tool headless a un schéma complet, mappable en LLM tools."""
    for tool in bridge.list_tools():
        for key in ("name", "label", "workbench", "description", "gui_only",
                    "headless_supported", "params_schema", "targets_schema",
                    "examples", "risks", "tags"):
            assert key in tool, "%s manque dans %s" % (key, tool["name"])
        assert tool["description"]
        assert isinstance(tool["params_schema"], dict)
        assert isinstance(tool["targets_schema"], dict)
        json.dumps(tool)  # sérialisable tel quel


def test_agent_bridge_refuses_unknown_tool(bridge, core_errors):
    with pytest.raises(errors.UserInputError):
        bridge.describe_tool("Tool_Fantome")
    report = bridge.execute("Tool_Fantome")
    assert not report.ok and "inconnue" in report.message.lower()


def test_agent_bridge_refuses_gui_only(bridge, doc, core_errors):
    for method in (bridge.dry_run, bridge.execute):
        report = method("AdvancedSurface_Loft")
        assert not report.ok
        assert "GUI" in report.message
        assert "AS_CreateLoft" in report.message  # équivalent proposé
    assert len(doc.Objects) == 0


# ---------------------------------------------------------------------------
# Plan / dry-run
# ---------------------------------------------------------------------------

def test_plan_without_document(core_errors):
    bridge = AgentBridge(doc=None, agent_name="planner")
    plan = bridge.plan("AUTO_CreateConstructionPoint", params={"x": 5.0})
    assert plan["ok"], plan["issues"]
    assert plan["params"]["y"] == 0.0  # défauts fusionnés
    assert plan["would_create"] == ["ConstructionPoint"]

    bad = bridge.plan("AS_CreateOffset", params={"distance": 0.0})
    assert not bad["ok"] and any("nulle" in issue for issue in bad["issues"])

    gui = bridge.plan("Automotive_NewVehicle")
    assert not gui["ok"] and any("AUTO_NewVehicle" in issue for issue in gui["issues"])


def test_agent_bridge_dry_run_no_document_change(bridge, doc, core_errors):
    obj = doc.addObject("Part::Feature", "C1")
    obj.Shape = Part.Wire([Part.makeCircle(10, App.Vector(0, 0, 0), App.Vector(0, 0, 1))])
    obj2 = doc.addObject("Part::Feature", "C2")
    obj2.Shape = Part.Wire([Part.makeCircle(6, App.Vector(0, 0, 30), App.Vector(0, 0, 1))])
    doc.recompute()
    before = _snapshot(doc)
    undo_before = list(doc.UndoNames)

    report = bridge.dry_run("AS_CreateLoft", targets=["C1", "C2"])
    assert report.ok and report.dry_run
    assert report.would_create == ["AdvancedLoft"]
    assert report.created_objects == []

    assert _snapshot(doc) == before          # aucune propriété modifiée
    assert list(doc.UndoNames) == undo_before  # aucune transaction

    # dry-run invalide : cibles manquantes → refus propre, rien touché
    bad = bridge.dry_run("AS_CreateLoft", targets=["C1"])
    assert not bad.ok and _snapshot(doc) == before


def test_dry_run_predicts_vehicle_name(bridge, core_errors):
    report = bridge.dry_run("AUTO_NewVehicle", params={"name": "Proto7"})
    assert report.ok
    assert report.would_create == ["Proto7"]


# ---------------------------------------------------------------------------
# Exécution / UndoMode
# ---------------------------------------------------------------------------

def test_command_api_undomode_enabled(doc, core_errors):
    assert doc.UndoMode == 0  # défaut FreeCADCmd pour un doc scripté
    report = CommandAPI(doc).run_command(
        "AUTO_CreateConstructionPoint", params={"x": 1.0, "y": 2.0, "z": 3.0}
    )
    assert report.ok
    assert doc.UndoMode == 1  # politique API appliquée
    assert "Créer point de construction" in doc.UndoNames


def test_command_api_undo_after_execution(bridge, doc, core_errors):
    report = bridge.execute("AUTO_CreateConstructionPoint",
                            params={"x": 9.0, "y": 0.0, "z": 0.0})
    assert report.ok
    name = report.created_objects[0]
    doc.undo()
    assert doc.getObject(name) is None
    doc.redo()
    assert doc.getObject(name) is not None


def test_agent_bridge_execute_construction_point(bridge, doc, core_errors):
    report = bridge.execute("AUTO_CreateConstructionPoint",
                            params={"x": 10.0, "y": 20.0, "z": 30.0})
    assert report.ok, report.message
    point = doc.getObject(report.created_objects[0])
    assert point.X == pytest.approx(10.0)
    assert report.errors == []


# ---------------------------------------------------------------------------
# Journal
# ---------------------------------------------------------------------------

def test_agent_bridge_journal_records_dry_run(bridge, core_errors):
    bridge.dry_run("AUTO_CreateConstructionPoint", params={"x": 1.0})
    events = bridge.get_journal()
    dry = [e for e in events if e["kind"] == "dry_run"]
    assert len(dry) == 1
    assert dry[0]["command"] == "AUTO_CreateConstructionPoint"
    assert dry[0]["dry_run"] is True and dry[0]["ok"] is True
    assert dry[0]["would_create"] == ["ConstructionPoint"]
    assert dry[0]["agent"] == "test-agent"
    assert events[0]["kind"] == "session_start"


def test_agent_bridge_journal_records_execution(bridge, doc, core_errors):
    bridge.execute("AUTO_CreateConstructionPoint", params={"x": 2.0})
    execs = [e for e in bridge.get_journal() if e["kind"] == "execution"]
    assert len(execs) == 1
    assert execs[0]["ok"] is True
    assert execs[0]["created_objects"] == ["ConstructionPoint"]
    assert "Créer point de construction" in execs[0]["undo_stack"]

    bridge.execute("AS_CreateLoft", targets=["Fantome1", "Fantome2"])
    kinds = [e["kind"] for e in bridge.get_journal()]
    assert "error" in kinds  # l'échec est journalisé en plus de l'exécution


def test_agent_bridge_export_jsonl(bridge, doc, tmp_path, core_errors):
    bridge.dry_run("AUTO_CreateConstructionPoint")
    bridge.execute("AUTO_CreateConstructionPoint", params={"x": 4.0})
    bridge.end_session("test terminé")

    path = str(tmp_path / "journal.jsonl")
    assert bridge.export_journal(path) == path
    lines = Path(path).read_text(encoding="utf-8").strip().splitlines()
    events = [json.loads(line) for line in lines]
    assert [e["kind"] for e in events][0] == "session_start"
    assert [e["kind"] for e in events][-1] == "session_end"
    assert any(e["kind"] == "execution" and e["ok"] for e in events)
    session_ids = {e["session"] for e in events if e["kind"] != "session_end"}
    assert len(session_ids) == 1 and "" not in session_ids
