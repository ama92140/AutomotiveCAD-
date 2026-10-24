# -*- coding: utf-8 -*-
"""Step 38: Side Master VDL v1 contract, without geometry generation."""

import ast
import copy
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "AutomotiveCore"
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))

from automotive_core.spatial_ontology import (  # noqa: E402
    SIDE_MASTER_CURVE_ROLES,
    SIDE_MASTER_INTERFACE_ROLES,
    side_master_json_schema,
    validate_side_master_payload,
)


def _provenance(source):
    return {
        "status": "user_confirmed",
        "source_id": source,
        "confidence": 1.0,
        "method": "test_fixture",
        "version": "1",
    }


def valid_side_master_payload():
    curves = []
    landmarks_by_role = {}
    closed_roles = {
        "front_wheel_opening", "rear_wheel_opening",
        "front_door_aperture", "rear_door_aperture",
    }
    for index, role in enumerate(SIDE_MASTER_CURVE_ROLES):
        marks = ["%s_start" % role, "%s_end" % role]
        landmarks_by_role[role] = marks
        curves.append({
            "id": "curve_%02d" % (index + 1),
            "role": role,
            "curve": {
                "object_name": "SideMasterCurve%02d" % (index + 1),
                "subelement": "Edge1",
                "orientation": "forward",
                "closed": role in closed_roles,
            },
            "landmarks": [
                {"id": marks[0], "parameter": 0.1,
                 "source_id": "TEST_FIXTURE:%s:start" % role},
                {"id": marks[1], "parameter": 0.9,
                 "source_id": "TEST_FIXTURE:%s:end" % role},
            ],
            "provenance": _provenance("TEST_FIXTURE:%s" % role),
        })

    interface_curves = {
        "roof": "roof_centerline_y0",
        "windshield": "windshield_boundary",
        "backlight": "backlight_boundary",
        "front_fender": "front_wheel_opening",
        "front_door": "front_door_aperture",
        "rear_door": "rear_door_aperture",
        "quarter_panel": "rear_wheel_opening",
        "rocker": "rocker",
        "a_pillar": "windshield_boundary",
        "b_pillar": "beltline",
        "c_pillar": "backlight_boundary",
    }
    shared_parts = {
        "roof": ["roof_panel", "body_side"],
        "windshield": ["windshield_glass", "body_side"],
        "backlight": ["backlight_glass", "body_side"],
        "front_fender": ["front_fender", "body_side"],
        "front_door": ["front_door", "body_side"],
        "rear_door": ["rear_door", "body_side"],
        "quarter_panel": ["quarter_panel", "body_side"],
        "rocker": ["rocker_reinforcement", "body_side"],
        "a_pillar": ["a_pillar", "body_side"],
        "b_pillar": ["b_pillar", "body_side"],
        "c_pillar": ["c_pillar", "body_side"],
    }
    interfaces = []
    for index, role in enumerate(SIDE_MASTER_INTERFACE_ROLES):
        curve_role = interface_curves[role]
        interfaces.append({
            "id": "interface_%02d" % (index + 1),
            "role": role,
            "curve_roles": [curve_role],
            "landmark_ids": [landmarks_by_role[curve_role][0]],
            "shared_by": shared_parts[role],
            "provenance": _provenance("TEST_FIXTURE:interface:%s" % role),
        })

    return {
        "schema_version": "side-master-vdl-1.0",
        "request_id": "side-master-test-001",
        "zone": "side_master",
        "frame": "vehicle.VODM",
        "side": "left",
        "coordinate_system": {
            "longitudinal_axis": "X",
            "transverse_axis": "Y",
            "vertical_axis": "Z",
            "unit": "mm",
        },
        "curves": curves,
        "interfaces": interfaces,
        "relations": [
            {"id": "rel_belt_front_door", "type": "intersects",
             "source_id": "beltline", "target_id": "front_door_aperture",
             "tolerance_mm": 0.5,
             "provenance": _provenance("TEST_FIXTURE:rel:belt:front-door")},
            {"id": "rel_front_rear_door", "type": "ordered_before",
             "source_id": "front_door_aperture", "target_id": "rear_door_aperture",
             "tolerance_mm": 0.0,
             "provenance": _provenance("TEST_FIXTURE:rel:doors")},
        ],
        "validation": {
            "planarity_tolerance_mm": 0.2,
            "connection_tolerance_mm": 0.5,
            "landmark_tolerance_mm": 0.5,
            "samples": 50,
        },
        "intent": {
            "strategy": "interface_skeleton_only",
            "create_geometry": False,
            "allow_inference": False,
        },
        "provenance": _provenance("TEST_FIXTURE:side-master"),
    }


def test_valid_side_master_round_trips_without_geometry():
    payload = valid_side_master_payload()
    result = validate_side_master_payload(payload)
    assert result.ok, result.issues
    assert result.request is not None
    assert result.request.to_dict() == payload
    assert tuple(item.role for item in result.request.curves) == SIDE_MASTER_CURVE_ROLES
    assert tuple(item.role for item in result.request.interfaces) == SIDE_MASTER_INTERFACE_ROLES


def test_curve_roles_and_order_are_fixed():
    payload = valid_side_master_payload()
    payload["curves"][3], payload["curves"][4] = payload["curves"][4], payload["curves"][3]
    result = validate_side_master_payload(payload)
    assert not result.ok
    assert any(issue.code == "INVALID_CURVE_ORDER" for issue in result.issues)


def test_openings_are_closed_and_character_lines_are_open():
    payload = valid_side_master_payload()
    payload["curves"][0]["curve"]["closed"] = True
    payload["curves"][5]["curve"]["closed"] = False
    result = validate_side_master_payload(payload)
    assert not result.ok
    assert sum(issue.code == "INVALID_CURVE_TOPOLOGY" for issue in result.issues) == 2


def test_vehicle_coordinate_system_is_explicit_and_fixed():
    payload = valid_side_master_payload()
    payload["coordinate_system"]["transverse_axis"] = "Z"
    result = validate_side_master_payload(payload)
    assert not result.ok
    assert any(issue.code == "INVALID_COORDINATE_SYSTEM" for issue in result.issues)


def test_interfaces_only_reference_declared_curves_and_landmarks():
    payload = valid_side_master_payload()
    payload["interfaces"][4]["curve_roles"] = ["invented_curve"]
    payload["interfaces"][5]["landmark_ids"] = ["invented_landmark"]
    result = validate_side_master_payload(payload)
    assert not result.ok
    codes = {issue.code for issue in result.issues}
    assert "UNKNOWN_INTERFACE_CURVE" in codes
    assert "UNKNOWN_INTERFACE_LANDMARK" in codes


def test_every_interface_is_shared_by_at_least_two_parts():
    payload = valid_side_master_payload()
    payload["interfaces"][7]["shared_by"] = ["body_side"]
    result = validate_side_master_payload(payload)
    assert not result.ok
    assert any(issue.path == "$.interfaces[7].shared_by" for issue in result.issues)


def test_relations_reject_unknown_nodes_and_implicit_tolerance():
    payload = valid_side_master_payload()
    payload["relations"][0]["target_id"] = "unknown"
    del payload["relations"][1]["tolerance_mm"]
    result = validate_side_master_payload(payload)
    assert not result.ok
    codes = {issue.code for issue in result.issues}
    assert "UNKNOWN_RELATION_TARGET" in codes
    assert "INVALID_NUMBER" in codes


def test_generation_and_geometric_inference_are_forbidden_at_step_38():
    payload = valid_side_master_payload()
    payload["intent"]["create_geometry"] = True
    payload["intent"]["allow_inference"] = True
    result = validate_side_master_payload(payload)
    assert not result.ok
    assert sum(issue.code == "UNSAFE_INTENT" for issue in result.issues) == 2


def test_tolerances_have_no_implicit_defaults():
    payload = valid_side_master_payload()
    del payload["validation"]["connection_tolerance_mm"]
    result = validate_side_master_payload(payload)
    assert not result.ok
    assert any(issue.path == "$.validation.connection_tolerance_mm" for issue in result.issues)


def test_unknown_fields_are_rejected_at_nested_levels():
    payload = valid_side_master_payload()
    payload["interfaces"][0]["automatic_blend"] = True
    result = validate_side_master_payload(payload)
    assert not result.ok
    assert any(issue.code == "UNKNOWN_FIELD" for issue in result.issues)


def test_contract_module_has_no_cad_or_gui_imports():
    path = CORE / "automotive_core" / "spatial_ontology" / "side_master_vdl.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert not ({"FreeCAD", "FreeCADGui", "Part", "PySide", "PySide2", "PySide6"} & imported)


def test_json_schema_is_closed_and_encodes_roles_and_topology():
    schema = side_master_json_schema()
    assert schema["additionalProperties"] is False
    curves = schema["properties"]["curves"]
    interfaces = schema["properties"]["interfaces"]
    assert curves["minItems"] == curves["maxItems"] == 9
    assert interfaces["minItems"] == interfaces["maxItems"] == 11
    assert [item["properties"]["role"]["const"] for item in curves["prefixItems"]] == list(
        SIDE_MASTER_CURVE_ROLES)
    assert curves["prefixItems"][5]["properties"]["curve"]["properties"]["closed"] == {
        "const": True}
    assert "default" not in schema["properties"]["validation"]["properties"][
        "connection_tolerance_mm"]


def test_validation_never_mutates_input_payload():
    payload = valid_side_master_payload()
    before = copy.deepcopy(payload)
    validate_side_master_payload(payload)
    assert payload == before
