# -*- coding: utf-8 -*-
"""Étape 18 : assemblages industriels, variantes, BOM et masse."""
from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest

App = pytest.importorskip("FreeCAD")
Part = pytest.importorskip("Part")
ROOT = Path(__file__).resolve().parents[1]
for extra in (ROOT, ROOT / "Automotive", ROOT / "AutomotiveCore"):
    if str(extra) not in sys.path: sys.path.insert(0, str(extra))

import automotive_api  # noqa: F401
from automotive_core.command_api import CommandAPI
from features.assembly import (
    apply_configuration, audit_assembly, build_bom, describe_assembly,
    make_assembly, make_constraint, make_instance, mass_properties,
    set_configurations,
)

pytestmark = pytest.mark.freecad


@pytest.fixture
def doc():
    value = App.newDocument("Assembly_%s" % uuid.uuid4().hex[:8])
    value.UndoMode = 1
    yield value
    try: App.closeDocument(value.Name)
    except Exception: pass


def _source(doc, name, pn=None):
    obj = doc.addObject("Part::Feature", name)
    obj.Shape = Part.makeBox(10, 10, 10)
    obj.addProperty("App::PropertyString", "PartNumber", "Identification")
    obj.addProperty("App::PropertyString", "Revision", "Identification")
    obj.PartNumber = pn or name
    obj.Revision = "A"
    return obj


def test_assembly_is_app_part_with_persistent_identity(doc):
    obj = make_assembly(doc, "VehicleAssembly", part_number="VEH-001")
    assert obj.TypeId == "App::Part" and obj.AutomotiveType == "Assembly"
    assert obj.PartNumber == "VEH-001" and len(obj.AssemblyUUID) == 32


def test_assembly_uuids_are_unique(doc):
    assert make_assembly(doc, "A").AssemblyUUID != make_assembly(doc, "B").AssemblyUUID


def test_subassembly_is_owned_by_parent(doc):
    root, child = make_assembly(doc, "Root"), make_assembly(doc, "Axle")
    root.addObject(child)
    assert child in root.Group


def test_instance_is_lightweight_app_link(doc):
    root, source = make_assembly(doc, "Root"), _source(doc, "Wheel")
    link = make_instance(doc, source, root, "WheelFL")
    assert link.TypeId == "App::Link" and link.LinkedObject is source
    assert link in root.Group and link.AutomotiveType == "AssemblyInstance"


def test_instance_quantity_mass_and_placement(doc):
    root, source = make_assembly(doc, "Root"), _source(doc, "Bolt")
    link = make_instance(doc, source, root, "Bolts", 4, 0.2, 10, 20, 30)
    assert link.Quantity == 4 and link.MassOverrideKg == pytest.approx(0.2)
    assert tuple(link.Placement.Base) == pytest.approx((10, 20, 30))


def test_fixed_constraint_is_persistent_and_declarative(doc):
    root, source = make_assembly(doc, "Root"), _source(doc, "Wheel")
    link = make_instance(doc, source, root, "WheelFL")
    constraint = make_constraint(doc, link, kind="Fixed", parent=root)
    assert constraint.First is link and constraint.Second is None
    assert str(constraint.ConstraintKind) == "Fixed" and constraint.Status == "Declarative"


def test_binary_constraint_requires_second_instance(doc):
    root, source = make_assembly(doc, "Root"), _source(doc, "Part")
    first = make_instance(doc, source, root, "First")
    with pytest.raises(ValueError, match="deux occurrences"):
        make_constraint(doc, first, kind="Coincident")


def test_configuration_suppresses_declared_instances(doc):
    root, source = make_assembly(doc, "Root"), _source(doc, "Option")
    option = make_instance(doc, source, root, "Sunroof")
    set_configurations(root, ["Base", "Premium"], {"Base": {"suppressed": ["Sunroof"]}})
    apply_configuration(root, "Base")
    assert option.Suppressed
    apply_configuration(root, "Premium")
    assert not option.Suppressed


def test_unknown_configuration_is_rejected(doc):
    root = make_assembly(doc, "Root")
    with pytest.raises(ValueError, match="inconnue"):
        apply_configuration(root, "Ghost")


def test_bom_aggregates_quantities_by_part_number(doc):
    root, bolt = make_assembly(doc, "Root"), _source(doc, "Bolt", "STD-BOLT")
    make_instance(doc, bolt, root, "BoltsA", 4)
    make_instance(doc, bolt, root, "BoltsB", 2)
    assert build_bom(root)[0]["quantity"] == 6


def test_bom_is_recursive_through_subassembly_instances(doc):
    root, axle = make_assembly(doc, "Root"), make_assembly(doc, "Axle", part_number="AXLE")
    wheel = _source(doc, "Wheel", "WHL")
    make_instance(doc, wheel, axle, "WheelPair", 2)
    make_instance(doc, axle, root, "FrontAxle")
    rows = {row["part_number"]: row for row in build_bom(root)}
    assert rows["AXLE"]["quantity"] == 1 and rows["WHL"]["quantity"] == 2


def test_suppressed_instance_is_excluded_from_bom(doc):
    root, source = make_assembly(doc, "Root"), _source(doc, "Option")
    link = make_instance(doc, source, root, "OptionLink")
    link.Suppressed = True
    assert build_bom(root) == []


def test_mass_uses_quantity_and_override(doc):
    root, source = make_assembly(doc, "Root"), _source(doc, "Cell")
    make_instance(doc, source, root, "Cells", quantity=3, mass_kg=2.5)
    assert mass_properties(root)["mass_kg"] == pytest.approx(7.5)


def test_center_of_gravity_uses_instance_positions(doc):
    root, source = make_assembly(doc, "Root"), _source(doc, "Mass")
    make_instance(doc, source, root, "Left", mass_kg=1, x=0)
    make_instance(doc, source, root, "Right", mass_kg=3, x=100)
    props = mass_properties(root)
    assert props["center_of_gravity_mm"] == pytest.approx([75, 0, 0])


def test_inertia_uses_parallel_axis_term(doc):
    root, source = make_assembly(doc, "Root"), _source(doc, "Mass")
    make_instance(doc, source, root, "M1", mass_kg=1, x=-10)
    make_instance(doc, source, root, "M2", mass_kg=1, x=10)
    inertia = mass_properties(root)["inertia_kg_mm2"]
    assert inertia[0] == 0 and inertia[1] == pytest.approx(200) and inertia[2] == pytest.approx(200)


def test_structural_audit_reports_healthy_tree(doc):
    root, source = make_assembly(doc, "Root"), _source(doc, "Part")
    make_instance(doc, source, root, "PartLink")
    report = audit_assembly(root)
    assert report["status"] == "HEALTHY" and report["instances"] == 1


def test_structural_audit_detects_logical_cycle():
    root = SimpleNamespace(Name="Root", AutomotiveType="Assembly", AssemblyUUID="root", Group=[])
    link = SimpleNamespace(Name="Loop", AutomotiveType="AssemblyInstance",
                           InstanceUUID="link", LinkedObject=root, Suppressed=False)
    root.Group.append(link)
    report = audit_assembly(root)
    assert report["status"] == "INVALID" and "Cycle" in report["issues"][0]


def test_describe_assembly_combines_bom_mass_and_audit(doc):
    root, source = make_assembly(doc, "Root"), _source(doc, "Part", "P-1")
    make_instance(doc, source, root, "PartLink", mass_kg=4)
    report = describe_assembly(root)
    assert report["bom"][0]["part_number"] == "P-1"
    assert report["mass_properties"]["mass_kg"] == 4
    assert report["audit"]["status"] == "HEALTHY"


def test_command_api_exposes_and_executes_assembly_workflow(doc):
    api = CommandAPI(doc)
    names = {tool["name"] for tool in api.list_tools()}
    expected = {"AUTO_CreateAssembly", "AUTO_CreateAssemblyInstance",
                "AUTO_CreateAssemblyConstraint", "AUTO_SetAssemblyConfiguration",
                "AUTO_DescribeAssembly"}
    assert expected.issubset(names)
    assert api.run_command("AUTO_CreateAssembly", {"name": "Root", "label": "Root",
        "part_number": "ROOT", "revision": "A", "parent": ""}).ok
    source = _source(doc, "Component", "C-1")
    assert api.run_command("AUTO_CreateAssemblyInstance", {"source": source.Name,
        "parent": "Root", "name": "ComponentLink", "quantity": 2,
        "mass_kg": 1.5, "x": 0, "y": 0, "z": 0}).ok
    report = api.run_command("AUTO_DescribeAssembly", {"assembly": "Root"})
    assert report.ok and json.loads(report.message)["bom"][0]["quantity"] == 2


def test_command_creation_is_undoable_and_saved_structure_reopens(doc, tmp_path):
    api = CommandAPI(doc)
    result = api.run_command("AUTO_CreateAssembly", {"name": "Root", "label": "Root",
        "part_number": "ROOT", "revision": "A", "parent": ""})
    assert result.ok and doc.getObject("Root") is not None
    doc.undo(); assert doc.getObject("Root") is None
    doc.redo(); assert doc.getObject("Root") is not None
    path = tmp_path / "assembly.FCStd"
    doc.saveCopy(str(path))
    reopened = App.openDocument(str(path))
    try:
        assert reopened.getObject("Root").AutomotiveType == "Assembly"
    finally:
        App.closeDocument(reopened.Name)
