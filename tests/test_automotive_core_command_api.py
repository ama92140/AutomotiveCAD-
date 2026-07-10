# -*- coding: utf-8 -*-
"""automotive_core.commands + command_api : registre, run, façade MVP.

Vérifie aussi la migration pilote A (make_construction_point sous
TransactionGuard).
"""

from __future__ import annotations

import pytest

App = pytest.importorskip("FreeCAD")
Part = pytest.importorskip("Part")

from automotive_core import commands as registry
from automotive_core import errors
from automotive_core.command_api import CommandAPI, RunReport
from automotive_core.commands import BaseCommand

pytestmark = pytest.mark.freecad


class _MakeBoxCommand(BaseCommand):
    name = "CORE_TEST_MakeBox"
    description = "Boîte de test du socle"
    transaction_label = "Créer boîte de test"
    params_schema = {
        "size": {"type": "float", "default": 10.0, "min": 0.001},
        "fail": {"type": "bool", "default": False},
    }

    def build(self, doc, sel, params):
        obj = doc.addObject("Part::Feature", "ApiBox")
        obj.Shape = Part.makeBox(params["size"], params["size"], params["size"])
        if params["fail"]:
            raise errors.GeometryError("échec volontaire", obj_name=obj.Name)
        return obj


# Enregistrements au niveau module : une seule fois par session pytest.
if not registry.is_registered("CORE_TEST_MakeBox"):
    registry.register(_MakeBoxCommand())
if not registry.is_registered("CORE_TEST_Legacy"):
    registry.register_function(
        "CORE_TEST_Legacy",
        lambda doc, sel, params: doc.addObject("Part::Box", "LegacyBox"),
        description="Adaptateur legacy",
        transaction_label="Créer boîte legacy",
    )


# ---------------------------------------------------------------------------
# Registre
# ---------------------------------------------------------------------------

def test_register_duplicate_rejected():
    with pytest.raises(errors.InternalError):
        registry.register(_MakeBoxCommand())


def test_get_unknown_command():
    with pytest.raises(errors.UserInputError):
        registry.get("CORE_TEST_Inexistante")


# ---------------------------------------------------------------------------
# BaseCommand.run
# ---------------------------------------------------------------------------

def test_run_success_single_transaction(fc_doc, core_errors):
    result = registry.get("CORE_TEST_MakeBox").run(fc_doc, None, {"size": 20.0})
    assert result.ok, result.message
    assert result.obj_names == ["ApiBox"]
    assert list(fc_doc.UndoNames) == ["Créer boîte de test"]
    fc_doc.undo()
    assert len(fc_doc.Objects) == 0


def test_run_invalid_params_leaves_doc_intact(fc_doc, core_errors):
    result = registry.get("CORE_TEST_MakeBox").run(fc_doc, None, {"size": -1.0})
    assert not result.ok and "minimum" in result.message
    assert len(fc_doc.Objects) == 0 and len(fc_doc.UndoNames) == 0


def test_run_build_failure_aborts(fc_doc, core_errors):
    result = registry.get("CORE_TEST_MakeBox").run(fc_doc, None, {"fail": True})
    assert not result.ok and "volontaire" in result.message
    assert len(fc_doc.Objects) == 0


def test_run_without_document(core_errors):
    result = registry.get("CORE_TEST_MakeBox").run(None, None, {})
    assert not result.ok and "document" in result.message.lower()


def test_legacy_function_command(fc_doc, core_errors):
    result = registry.get("CORE_TEST_Legacy").run(fc_doc)
    assert result.ok and result.obj_names == ["LegacyBox"]
    assert "Créer boîte legacy" in fc_doc.UndoNames


# ---------------------------------------------------------------------------
# CommandAPI
# ---------------------------------------------------------------------------

def test_list_commands(fc_doc):
    api = CommandAPI(fc_doc)
    names = [c["name"] for c in api.list_commands()]
    assert "CORE_TEST_MakeBox" in names and "CORE_TEST_Legacy" in names
    spec = next(c for c in api.list_commands() if c["name"] == "CORE_TEST_MakeBox")
    assert spec["params"]["size"]["type"] == "float"
    assert spec["description"]


def test_run_command_and_describe(fc_doc, core_errors):
    api = CommandAPI(fc_doc)
    result = api.run_command("CORE_TEST_MakeBox", params={"size": 5.0})
    assert result.ok, result.message
    described = api.describe_document()
    box = next(o for o in described["objects"] if o["name"] == result.obj_names[0])
    assert box["error"] is False
    assert isinstance(box["properties"]["Label"], str)


def test_run_command_unknown(fc_doc, core_errors):
    result = CommandAPI(fc_doc).run_command("CORE_TEST_Inexistante")
    assert isinstance(result, RunReport) and not result.ok
    assert "inconnue" in result.message.lower()


def test_run_command_bad_target(fc_doc, core_errors):
    result = CommandAPI(fc_doc).run_command("CORE_TEST_MakeBox", targets=["Fantome"])
    assert not result.ok and "introuvable" in result.message
    assert len(fc_doc.Objects) == 0


def test_run_command_with_targets(fc_doc, core_errors):
    seen = {}

    class _Probe(BaseCommand):
        name = "CORE_TEST_Probe"
        transaction_label = "Sonde"

        def build(self, doc, sel, params):
            seen["sel"] = sel
            return None

    if not registry.is_registered("CORE_TEST_Probe"):
        registry.register(_Probe())
    target = fc_doc.addObject("Part::Feature", "Cible")
    target.Shape = Part.makeBox(1, 1, 1)
    result = CommandAPI(fc_doc).run_command(
        "CORE_TEST_Probe", targets=[("Cible", "Edge1")]
    )
    assert result.ok
    assert [(o.Name, s) for o, s in seen["sel"]] == [("Cible", "Edge1")]


def test_get_errors_flow(fc_doc, core_errors):
    api = CommandAPI(fc_doc)
    api.run_command("CORE_TEST_MakeBox", params={"size": -3.0})
    assert any(e["level"] == "WARNING" for e in api.get_errors())


# ---------------------------------------------------------------------------
# Migration pilote A : make_construction_point sous TransactionGuard
# ---------------------------------------------------------------------------

def test_pilot_construction_point_uses_transaction_guard(fc_doc, core_errors):
    import sys
    from pathlib import Path

    automotive_dir = Path(__file__).resolve().parents[1] / "Automotive"
    if str(automotive_dir) not in sys.path:
        sys.path.insert(0, str(automotive_dir))
    from features import obj_construction_point as ocp

    assert ocp._TransactionGuard is not None, (
        "le socle doit être détecté dans l'environnement de test"
    )
    App.setActiveDocument(fc_doc.Name)
    obj = ocp.make_construction_point(name="PilotPoint")
    assert obj is not None
    obj_name = obj.Name  # jamais de référence d'objet à travers un undo
    assert "Créer point de construction" in fc_doc.UndoNames
    fc_doc.undo()
    assert fc_doc.getObject(obj_name) is None
