# -*- coding: utf-8 -*-
"""Étape 4 : exposition des commandes réelles à CommandAPI.

Vérifie le registre de specs (headless vs gui_only), l'exécution des
adaptateurs AdvancedSurface/Automotive stables, le refus des commandes
GUI-only en headless, le RunReport structuré et l'undo/redo.
"""

from __future__ import annotations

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

import advanced_surface_api  # noqa: F401 — enregistre AS_* + gui_only
import automotive_api  # noqa: F401 — enregistre AUTO_* + gui_only
from automotive_core import errors
from automotive_core.command_api import CommandAPI, RunReport

pytestmark = pytest.mark.freecad


@pytest.fixture(autouse=True)
def _fresh_workbench_modules():
    """Les adaptateurs importent les factories AU MOMENT du build : purge
    les modules workbench laissés dans sys.modules par les tests à fakes
    (stabilization/bootstrap) pour ré-importer sous le vrai FreeCAD."""
    from conftest import _purge_workbench_modules

    _purge_workbench_modules()
    yield


@pytest.fixture
def doc():
    doc = App.newDocument("ApiExpo_%s" % uuid.uuid4().hex[:8])
    doc.UndoMode = 1
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def _feature(doc, name, shape):
    obj = doc.addObject("Part::Feature", name)
    obj.Shape = shape
    return obj


def _circle_wire(doc, name, radius, z):
    return _feature(doc, name, Part.Wire([
        Part.makeCircle(radius, App.Vector(0, 0, z), App.Vector(0, 0, 1))
    ]))


# ---------------------------------------------------------------------------
# Registre / list / describe
# ---------------------------------------------------------------------------

def test_list_commands_contains_exposed_and_gui(doc):
    listed = {c["name"]: c for c in CommandAPI(doc).list_commands()}

    for name in ("AS_CreateLoft", "AS_CreateSweep", "AS_CreateFill",
                 "AS_CreateOffset", "AS_CreateBlend",
                 "AUTO_NewVehicle", "AUTO_CreateConstructionPoint"):
        assert name in listed, name
        assert listed[name]["headless_supported"] is True
        assert listed[name]["gui_only"] is False

    for name in ("AdvancedSurface_Loft", "Automotive_NewVehicle",
                 "Automotive_ArchLat_Bavolet"):
        assert name in listed, name
        assert listed[name]["gui_only"] is True
        assert listed[name]["headless_supported"] is False

    assert listed["AS_CreateLoft"]["workbench"] == "AdvancedSurface"
    assert "surface" in listed["AS_CreateSweep"]["tags"]
    assert listed["Automotive_ArchLat_Bavolet"]["workbench"] == "ArchLaterale"
    assert "architecture" in listed["Automotive_ArchLat_Bavolet"]["tags"]


def test_describe_command(doc):
    api = CommandAPI(doc)
    spec = api.describe_command("AS_CreateOffset")
    assert spec["workbench"] == "AdvancedSurface"
    assert spec["params"]["distance"]["type"] == "float"
    assert spec["description"]
    with pytest.raises(errors.UserInputError):
        api.describe_command("Inexistante")


# ---------------------------------------------------------------------------
# Refus propres
# ---------------------------------------------------------------------------

def test_run_unknown_command_clean_refusal(doc, core_errors):
    report = CommandAPI(doc).run_command("Fantome_Command")
    assert isinstance(report, RunReport)
    assert not report.ok and "inconnue" in report.message.lower()
    assert report.created_objects == []


def test_run_gui_only_command_refused_headless(doc, core_errors):
    report = CommandAPI(doc).run_command("AdvancedSurface_Loft")
    assert not report.ok
    assert "GUI" in report.message
    assert len(doc.Objects) == 0
    assert len(doc.UndoNames) == 0  # rien n'a été tenté


# ---------------------------------------------------------------------------
# Exécution AdvancedSurface (commandes stables)
# ---------------------------------------------------------------------------

def test_run_as_create_sweep(doc, core_errors):
    _feature(doc, "Spine", Part.makeLine(App.Vector(0, 0, 0), App.Vector(0, 0, 80)))
    _circle_wire(doc, "Profil", 7, 0)

    report = CommandAPI(doc).run_command(
        "AS_CreateSweep", targets=["Spine", "Profil"]
    )
    assert report.ok, report.message
    assert len(report.created_objects) == 1
    sweep = doc.getObject(report.created_objects[0])
    assert sweep.Shape.isValid()
    assert report.modified_objects == []
    assert report.errors == []


def test_run_as_create_loft_and_undo_redo(doc, core_errors):
    _circle_wire(doc, "C1", 10, 0)
    _circle_wire(doc, "C2", 6, 30)
    n_before = len(doc.Objects)

    report = CommandAPI(doc).run_command("AS_CreateLoft", targets=["C1", "C2"])
    assert report.ok, report.message
    loft_name = report.created_objects[0]
    assert "API : création loft" in doc.UndoNames

    doc.undo()
    assert doc.getObject(loft_name) is None
    assert len(doc.Objects) == n_before
    doc.redo()
    assert doc.getObject(loft_name) is not None


def test_run_as_create_fill(doc, core_errors):
    pts = [App.Vector(0, 0, 0), App.Vector(15, 0, 0),
           App.Vector(15, 15, 3), App.Vector(0, 15, 0)]
    for i in range(4):
        _feature(doc, "F%d" % i, Part.makeLine(pts[i], pts[(i + 1) % 4]))

    report = CommandAPI(doc).run_command(
        "AS_CreateFill",
        targets=[("F0", "Edge1"), ("F1", "Edge1"), ("F2", "Edge1"), ("F3", "Edge1")],
    )
    assert report.ok, report.message
    fill = doc.getObject(report.created_objects[0])
    assert fill.Shape.isValid() and len(fill.Shape.Faces) == 1


def test_run_as_create_fill_rejects_whole_object(doc, core_errors):
    _circle_wire(doc, "Rond", 5, 0)
    report = CommandAPI(doc).run_command(
        "AS_CreateFill", targets=["Rond", "Rond", "Rond"]
    )
    assert not report.ok
    assert "arête" in report.message
    assert len(doc.UndoNames) == 0  # refusé avant transaction


def test_run_as_create_offset_with_params(doc, core_errors):
    _feature(doc, "FaceSrc", Part.Face(Part.Wire(Part.makePolygon([
        App.Vector(0, 0, 0), App.Vector(20, 0, 0),
        App.Vector(20, 20, 0), App.Vector(0, 20, 0), App.Vector(0, 0, 0),
    ]).Edges)))

    report = CommandAPI(doc).run_command(
        "AS_CreateOffset", params={"distance": 3.0}, targets=["FaceSrc"]
    )
    assert report.ok, report.message
    assert doc.getObject(report.created_objects[0]).Shape.isValid()

    bad = CommandAPI(doc).run_command(
        "AS_CreateOffset", params={"distance": 0.0}, targets=["FaceSrc"]
    )
    assert not bad.ok and "nulle" in bad.message


def test_run_as_create_blend(doc, core_errors):
    _feature(doc, "B1", Part.makeLine(App.Vector(0, 0, 0), App.Vector(0, 25, 0)))
    _feature(doc, "B2", Part.makeLine(App.Vector(15, 0, 0), App.Vector(15, 25, 0)))

    report = CommandAPI(doc).run_command("AS_CreateBlend", targets=["B1", "B2"])
    assert report.ok, report.message
    assert doc.getObject(report.created_objects[0]).Shape.isValid()


def test_geometry_failure_reports_and_aborts(doc, core_errors):
    """Références inutilisables → GeometryError classée, transaction abortée."""
    _feature(doc, "Point1", Part.Vertex(App.Vector(0, 0, 0)))
    _feature(doc, "Point2", Part.Vertex(App.Vector(1, 0, 0)))
    n_before = len(doc.Objects)

    report = CommandAPI(doc).run_command("AS_CreateSweep", targets=["Point1", "Point2"])
    assert not report.ok
    assert len(doc.Objects) == n_before  # abort : aucun résidu
    assert len(doc.UndoNames) == 0
    assert report.errors, "l'échec doit être présent dans report.errors"


# ---------------------------------------------------------------------------
# Exécution Automotive (commandes stables)
# ---------------------------------------------------------------------------

def test_run_auto_construction_point(doc, core_errors):
    report = CommandAPI(doc).run_command(
        "AUTO_CreateConstructionPoint", params={"x": 10.0, "y": 20.0, "z": 30.0}
    )
    assert report.ok, report.message
    point = doc.getObject(report.created_objects[0])
    assert point.X == pytest.approx(10.0)
    assert "Créer point de construction" in doc.UndoNames
    doc.undo()
    assert doc.getObject(report.created_objects[0]) is None


def test_run_auto_new_vehicle(doc, core_errors):
    report = CommandAPI(doc).run_command(
        "AUTO_NewVehicle",
        params={"name": "TestCar", "wheelbase_mm": 2800.0},
    )
    assert report.ok, report.message
    vehicle_name = report.created_objects[0]
    vehicle = doc.getObject(vehicle_name)
    assert vehicle is not None
    assert type(vehicle.Proxy).__name__ == "AutomotiveVehicle"
    assert "Créer véhicule" in doc.UndoNames  # transaction interne de makeVehicle
    # Étape 7 : AUTO_NewVehicle garantit désormais un VehicleContext cohérent
    # (post-sync dans une 2e transaction) → 2 pas d'undo.
    assert "Synchroniser contexte véhicule" in doc.UndoNames
    context = next((o for o in doc.Objects
                    if getattr(o, "AutomotiveType", "") == "VehicleContext"), None)
    assert context is not None and context.Wheelbase.Value == pytest.approx(2800.0)
    doc.undo()  # annule la sync du contexte
    doc.undo()  # annule la création du véhicule
    assert doc.getObject(vehicle_name) is None


# ---------------------------------------------------------------------------
# describe_document / get_errors / compat GUI
# ---------------------------------------------------------------------------

def test_describe_document_after_run(doc, core_errors):
    report = CommandAPI(doc).run_command(
        "AUTO_CreateConstructionPoint", params={"x": 1.0, "y": 2.0, "z": 3.0}
    )
    described = CommandAPI(doc).describe_document()
    names = [o["name"] for o in described["objects"]]
    assert report.created_objects[0] in names


def test_get_errors_after_failure(doc, core_errors):
    CommandAPI(doc).run_command("AS_CreateLoft", targets=[])  # sélection invalide
    events = CommandAPI(doc).get_errors()
    assert any(e["level"] in ("WARNING", "ERROR") for e in events)


def test_old_gui_commands_still_registered(freecad_testbed, fresh_import_state):
    """L'exposition API ne change rien à l'enregistrement GUI historique."""
    _app, gui, _console = freecad_testbed
    from conftest import REPO_ROOT as ROOT
    from conftest import load_module_from_path

    module = load_module_from_path(
        ROOT / "AdvancedSurface" / "AdvancedSurfaceCommands.py",
        "test_expo_advancedsurface_commands",
    )
    module.register_commands()
    assert set(module.COMMAND_NAMES) <= set(gui._commands)
