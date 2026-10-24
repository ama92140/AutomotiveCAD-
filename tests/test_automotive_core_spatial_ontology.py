# -*- coding: utf-8 -*-
"""Step 33: generic spatial ontology and VDL driver-zone contract."""

import ast
import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "AutomotiveCore"
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))

from automotive_core.spatial_ontology import (  # noqa: E402
    Constraint,
    ConstraintKind,
    Entity,
    EntityKind,
    EvidenceStatus,
    Frame,
    Provenance,
    Relation,
    RelationKind,
    SpatialGraph,
    compile_driver_zone_payload,
    validate_driver_zone_payload,
)
from automotive_core.spatial_ontology.vdl import driver_zone_json_schema  # noqa: E402


def provenance(status=EvidenceStatus.IMPORTED):
    return Provenance(status, "VODM:test", 1.0, "fixture")


def valid_payload():
    return {
        "schema_version": "vdl-1.0",
        "request_id": "driver-zone-001",
        "zone": "driver_zone",
        "frame": "vehicle.VODM",
        "vehicle_context": {
            "segment": "C-SUV",
            "architecture": "HEV",
            "drive_side": "left",
        },
        "anchors": {
            "h_point": {
                "value_mm": [1250.0, -355.0, 620.0],
                "source_id": "VehicleContext.Hx",
                "status": "imported",
                "confidence": 1.0,
            },
            "heel_point": {
                "value_mm": [1561.496, -355.0, 120.0],
                "source_id": "Ergonomics.AA27",
                "status": "calculated",
                "confidence": 0.9,
            },
        },
        "requirements": ["preserve_pedal_clearance"],
        "operations": ["place_mannequin", "construct_ergonomic_axes"],
        "validation": ["constraint_solver", "collision_check"],
        "objectives": ["maximize_knee_clearance"],
    }


def test_graph_enforces_frames_endpoints_and_duplicates():
    graph = SpatialGraph("driver-zone")
    graph.add_frame(Frame("vehicle.VODM"))
    graph.add_entity(Entity("zone.driver", EntityKind.ZONE, "Driver zone",
                            "vehicle.VODM", provenance=provenance()))
    graph.add_entity(Entity("point.h", EntityKind.POINT, "H point",
                            "vehicle.VODM", provenance=provenance()))
    graph.add_relation(Relation("zone.driver", RelationKind.CONTAINS, "point.h",
                                "vehicle.VODM", provenance=provenance()))
    with pytest.raises(ValueError, match="duplicate entity"):
        graph.add_entity(Entity("point.h", EntityKind.POINT, "H point",
                                "vehicle.VODM"))
    with pytest.raises(ValueError, match="unknown relation endpoint"):
        graph.add_relation(Relation("zone.driver", RelationKind.CONTAINS, "missing",
                                    "vehicle.VODM"))


def test_graph_bounded_expansion_and_deterministic_serialization():
    graph = SpatialGraph("driver-zone")
    graph.add_frame(Frame("vehicle.VODM"))
    for key in ("zone", "h", "heel", "unrelated"):
        graph.add_entity(Entity(key, EntityKind.POINT, key, "vehicle.VODM",
                                provenance=provenance()))
    graph.add_relation(Relation("zone", RelationKind.CONTAINS, "h", "vehicle.VODM",
                                provenance=provenance()))
    graph.add_relation(Relation("h", RelationKind.DEPENDS_ON, "heel", "vehicle.VODM",
                                provenance=provenance()))
    graph.add_constraint(Constraint("reach", ConstraintKind.HARD,
                                    RelationKind.REACHABLE_BY, "h", "heel",
                                    "reachability_check", provenance=provenance()))
    one_hop = graph.expand(["zone"], max_hops=1)
    assert set(one_hop.entities) == {"zone", "h"}
    two_hops = graph.expand(["zone"], max_hops=2)
    assert set(two_hops.entities) == {"zone", "h", "heel"}
    assert "unrelated" not in two_hops.entities
    assert json.dumps(two_hops.to_dict(), sort_keys=True) == json.dumps(
        two_hops.to_dict(), sort_keys=True
    )


def test_graph_reports_missing_provenance_without_inventing_it():
    graph = SpatialGraph("audit")
    graph.add_frame(Frame("vehicle.VODM"))
    graph.add_entity(Entity("point.h", EntityKind.POINT, "H point", "vehicle.VODM"))
    issues = graph.validate()
    assert [(item.code, item.severity.value) for item in issues] == [
        ("MISSING_PROVENANCE", "warning")
    ]


def test_valid_driver_zone_payload_is_typed_and_round_trips():
    payload = valid_payload()
    result = validate_driver_zone_payload(payload)
    assert result.ok
    assert result.request is not None
    assert result.request.to_dict() == payload
    assert result.request.anchors["h_point"].status == EvidenceStatus.IMPORTED


def test_missing_hard_anchor_is_rejected():
    payload = valid_payload()
    del payload["anchors"]["heel_point"]
    result = validate_driver_zone_payload(payload)
    assert not result.ok
    assert result.request is None
    assert any(item.code == "MISSING_HARD_INPUT" for item in result.issues)


def test_unknown_fields_and_non_allowlisted_operations_are_rejected():
    payload = valid_payload()
    payload["invented_dimension"] = 42
    payload["operations"].append("execute_arbitrary_python")
    result = validate_driver_zone_payload(payload)
    assert not result.ok
    assert {item.code for item in result.issues} >= {"UNKNOWN_FIELD", "NOT_ALLOWLISTED"}


def test_assumption_is_explicit_and_retained_as_warning():
    payload = valid_payload()
    payload["anchors"]["heel_point"]["status"] = "assumed"
    payload["anchors"]["heel_point"]["confidence"] = 0.55
    result = validate_driver_zone_payload(payload)
    assert result.ok
    assert any(item.code == "EXPLICIT_ASSUMPTION" for item in result.issues)


def test_json_schema_is_closed_and_has_hard_anchors():
    schema = driver_zone_json_schema()
    assert schema["additionalProperties"] is False
    assert schema["properties"]["anchors"]["required"] == ["h_point", "heel_point"]
    assert "execute_arbitrary_python" not in schema["properties"]["operations"]["items"]["enum"]


def test_compiler_requires_explicit_mannequin_resource():
    payload = valid_payload()
    payload["operations"] = ["place_mannequin"]
    payload["validation"] = ["local_ergonomics_check"]
    payload["preconditions"] = {"anchor_tolerance_mm": 0.1}
    compiled = compile_driver_zone_payload(payload)
    assert not compiled.ok
    assert compiled.actions == ()
    assert any(item.code == "MISSING_EXECUTION_RESOURCE" for item in compiled.issues)


def test_compiler_maps_only_real_allowlisted_commands():
    payload = valid_payload()
    payload["operations"] = ["place_mannequin"]
    payload["validation"] = ["local_ergonomics_check"]
    payload["resources"] = {
        "mannequin_resource_id": "H50/Mannequin_50_pct",
        "row": 1,
        "side": "driver",
    }
    payload["preconditions"] = {"anchor_tolerance_mm": 0.1}
    compiled = compile_driver_zone_payload(payload)
    assert compiled.ok
    assert [item.command for item in compiled.actions] == [
        "AUTO_ValidateDriverZoneContract", "AUTO_PlaceMannequin",
        "AUTO_ValidateErgonomics"
    ]
    assert compiled.actions[0].params == {
        "h_x": 1250.0, "h_y": -355.0, "h_z": 620.0,
        "heel_x": 1561.496, "heel_y": -355.0, "heel_z": 120.0,
        "tolerance_mm": 0.1,
    }
    assert compiled.actions[1].params == {
        "resource_id": "H50/Mannequin_50_pct",
        "row": 1,
        "side": "driver",
        "use_hpoint": True,
        "replace_existing": False,
    }


def test_compiler_refuses_concept_without_existing_command():
    payload = valid_payload()
    payload["operations"] = ["construct_seat_envelope"]
    payload["validation"] = ["local_ergonomics_check"]
    compiled = compile_driver_zone_payload(payload)
    assert not compiled.ok
    assert compiled.actions == ()
    assert any(item.code == "NO_COMMAND_MAPPING" for item in compiled.issues)


def test_compiler_never_invents_anchor_tolerance():
    payload = valid_payload()
    payload["operations"] = ["place_mannequin"]
    payload["validation"] = ["local_ergonomics_check"]
    payload["resources"] = {"mannequin_resource_id": "H50/Mannequin_50_pct"}
    compiled = compile_driver_zone_payload(payload)
    assert not compiled.ok
    assert compiled.actions == ()
    assert any(item.code == "MISSING_ANCHOR_TOLERANCE" for item in compiled.issues)


def test_core_package_has_no_gui_or_freecad_imports():
    package = CORE / "automotive_core" / "spatial_ontology"
    imported = set()
    for path in package.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
    assert not ({"FreeCAD", "FreeCADGui", "Part", "PySide", "PySide2", "PySide6"} & imported)
