# -*- coding: utf-8 -*-
"""Step 41A: Semantic Split VDL v1 topology contract, no geometry."""

import ast
import copy
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "AutomotiveCore"
for extra in (str(CORE), str(ROOT / "Automotive")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

from automotive_core.spatial_ontology import (  # noqa: E402
    EXPECTED_NEIGHBORS,
    SEMANTIC_ZONE_ROLES,
    SPLIT_BOUNDARY_ROLES,
    semantic_split_json_schema,
    validate_semantic_split_payload,
)


def _provenance(source):
    return {"status": "user_confirmed", "source_id": source, "confidence": 1.0,
            "method": "test_fixture", "version": "1"}


def _uses(roles, prefix):
    uses = []
    for index, role in enumerate(roles):
        uses.append({
            "boundary_role": role,
            "parameter_start": 0.0,
            "parameter_end": 1.0,
            "start_node": "%s_n%d" % (prefix, index),
            "end_node": "%s_n%d" % (prefix, (index + 1) % len(roles)),
            "orientation": "forward",
            "source_id": "TEST_FIXTURE:%s:%s" % (prefix, role),
        })
    return uses


def valid_semantic_split_payload():
    closed = {"front_wheel_opening", "rear_wheel_opening",
              "front_door_aperture", "rear_door_aperture"}
    existing = {"beltline", "rocker", "front_wheel_opening", "rear_wheel_opening",
                "front_door_aperture", "rear_door_aperture"}
    boundaries = []
    for index, role in enumerate(SPLIT_BOUNDARY_ROLES):
        boundaries.append({
            "id": "split_boundary_%02d" % (index + 1),
            "role": role,
            "curve": {"object_name": "SplitCurve%02d" % (index + 1),
                      "subelement": "Edge1", "orientation": "forward",
                      "closed": role in closed},
            "origin": "side_master" if role in existing else "split_extension",
            "provenance": _provenance("TEST_FIXTURE:boundary:%s" % role),
        })

    loops = {
        "front_fender": ["front_body_boundary", "hood_fender_shutline", "beltline",
                         "front_door_aperture", "rocker", "front_bumper_fender_boundary"],
        "front_door": ["front_door_aperture", "front_door_lower_boundary"],
        "rear_door": ["rear_door_aperture", "rear_door_lower_boundary"],
        "quarter_panel": ["rear_door_aperture", "beltline", "rear_body_boundary",
                          "quarter_rear_bumper_boundary", "rocker"],
        "rocker_shared": ["rocker", "front_door_lower_boundary",
                          "rear_door_lower_boundary"],
    }
    holes = {"front_fender": ["front_wheel_opening"],
             "quarter_panel": ["rear_wheel_opening"]}
    zones = []
    for index, role in enumerate(SEMANTIC_ZONE_ROLES):
        zones.append({
            "id": "semantic_zone_%02d" % (index + 1),
            "role": role,
            "strategy": "project_and_trim",
            "outer_loop": _uses(loops[role], role),
            "holes": holes.get(role, []),
            "neighbors": list(EXPECTED_NEIGHBORS[role]),
            "coverage": "shared_remainder" if role == "rocker_shared" else "required",
            "provenance": _provenance("TEST_FIXTURE:zone:%s" % role),
        })
    return {
        "schema_version": "semantic-split-vdl-1.0",
        "request_id": "semantic-split-test-001",
        "zone": "side_master_split",
        "frame": "vehicle.VODM",
        "side": "left",
        "master_surface": {"object_name": "SideMasterSurface", "subelement": "Face1",
                           "expected_type": "SideMasterSurface",
                           "source_request_id": "side-master-test-001"},
        "boundaries": boundaries,
        "zones": zones,
        "projection": {"mode": "along_axis", "axis": "Y", "both_directions": True},
        "partition": {"overlap_policy": "forbid", "gap_policy": "forbid_unexplained",
                      "remainder_zone": "rocker_shared"},
        "validation": {"projection_tolerance_mm": 0.5, "closure_tolerance_mm": 0.5,
                       "overlap_area_tolerance_mm2": 1.0,
                       "gap_area_tolerance_mm2": 1.0, "samples": 100},
        "intent": {"create_geometry": False, "allow_inference": False,
                   "mutate_master": False},
        "provenance": _provenance("TEST_FIXTURE:semantic-split"),
    }


def test_valid_contract_round_trips_without_geometry():
    payload = valid_semantic_split_payload()
    result = validate_semantic_split_payload(payload)
    assert result.ok, result.issues
    assert result.request.to_dict() == payload
    assert tuple(item.role for item in result.request.zones) == SEMANTIC_ZONE_ROLES


def test_all_thirteen_boundaries_and_order_are_required():
    payload = valid_semantic_split_payload()
    payload["boundaries"].pop()
    result = validate_semantic_split_payload(payload)
    assert not result.ok
    assert any(issue.code == "INVALID_BOUNDARY_COUNT" for issue in result.issues)


def test_missing_front_or_rear_closure_boundary_is_blocking():
    payload = valid_semantic_split_payload()
    payload["zones"][0]["outer_loop"] = [item for item in payload["zones"][0]["outer_loop"]
                                               if item["boundary_role"] != "front_body_boundary"]
    # Repair node chain so the failure isolates semantic completeness.
    for index, item in enumerate(payload["zones"][0]["outer_loop"]):
        item["start_node"] = "repair_%d" % index
        item["end_node"] = "repair_%d" % ((index + 1) % len(payload["zones"][0]["outer_loop"]))
    result = validate_semantic_split_payload(payload)
    assert not result.ok
    assert any(issue.code == "MISSING_ZONE_BOUNDARY" for issue in result.issues)


def test_open_zone_loop_is_blocking():
    payload = valid_semantic_split_payload()
    payload["zones"][3]["outer_loop"][2]["end_node"] = "unconnected"
    result = validate_semantic_split_payload(payload)
    assert not result.ok
    assert any(issue.code == "OPEN_ZONE_LOOP" for issue in result.issues)


def test_boundary_use_requires_explicit_parameter_range():
    payload = valid_semantic_split_payload()
    del payload["zones"][0]["outer_loop"][0]["parameter_end"]
    result = validate_semantic_split_payload(payload)
    assert not result.ok
    assert any(issue.path.endswith("parameter_end") for issue in result.issues)


def test_wheel_openings_are_required_holes_of_fender_and_quarter():
    payload = valid_semantic_split_payload()
    payload["zones"][0]["holes"] = []
    result = validate_semantic_split_payload(payload)
    assert not result.ok
    assert any(issue.code == "INVALID_ZONE_HOLES" for issue in result.issues)


def test_hole_must_reference_a_closed_declared_boundary():
    payload = valid_semantic_split_payload()
    payload["boundaries"][2]["curve"]["closed"] = False
    result = validate_semantic_split_payload(payload)
    assert not result.ok
    assert any(issue.code == "INVALID_BOUNDARY_TOPOLOGY" for issue in result.issues)


def test_canonical_neighbor_graph_is_mandatory_and_symmetric():
    payload = valid_semantic_split_payload()
    payload["zones"][1]["neighbors"] = ["rear_door", "rocker_shared"]
    result = validate_semantic_split_payload(payload)
    assert not result.ok
    codes = {issue.code for issue in result.issues}
    assert "INVALID_ZONE_NEIGHBORS" in codes
    assert "ASYMMETRIC_NEIGHBOR" in codes


def test_rocker_is_explicit_shared_remainder():
    payload = valid_semantic_split_payload()
    payload["zones"][4]["coverage"] = "required"
    payload["partition"]["remainder_zone"] = "rear_door"
    result = validate_semantic_split_payload(payload)
    assert not result.ok
    codes = {issue.code for issue in result.issues}
    assert "INVALID_ZONE_COVERAGE" in codes
    assert "INVALID_PARTITION_POLICY" in codes


def test_overlap_gap_and_tolerances_are_explicit_without_defaults():
    payload = valid_semantic_split_payload()
    del payload["validation"]["gap_area_tolerance_mm2"]
    payload["partition"]["overlap_policy"] = "allow"
    result = validate_semantic_split_payload(payload)
    assert not result.ok
    codes = {issue.code for issue in result.issues}
    assert "INVALID_NUMBER" in codes
    assert "INVALID_PARTITION_POLICY" in codes


def test_geometry_inference_and_master_mutation_are_forbidden():
    payload = valid_semantic_split_payload()
    payload["intent"] = {"create_geometry": True, "allow_inference": True,
                         "mutate_master": True}
    result = validate_semantic_split_payload(payload)
    assert not result.ok
    assert sum(issue.code == "UNSAFE_INTENT" for issue in result.issues) == 3


def test_unknown_nested_fields_are_rejected():
    payload = valid_semantic_split_payload()
    payload["zones"][0]["outer_loop"][0]["auto_close"] = True
    result = validate_semantic_split_payload(payload)
    assert not result.ok
    assert any(issue.code == "UNKNOWN_FIELD" for issue in result.issues)


def test_module_has_no_cad_gui_or_network_imports():
    path = CORE / "automotive_core" / "spatial_ontology" / "semantic_split_vdl.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import): imports.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module: imports.add(node.module.split(".")[0])
    assert not ({"FreeCAD", "FreeCADGui", "Part", "PySide", "requests", "socket"} & imports)


def test_closed_json_schema_fixes_boundary_and_zone_roles():
    schema = semantic_split_json_schema()
    assert schema["additionalProperties"] is False
    boundaries = schema["properties"]["boundaries"]
    zones = schema["properties"]["zones"]
    assert boundaries["minItems"] == boundaries["maxItems"] == 13
    assert zones["minItems"] == zones["maxItems"] == 5
    assert [item["properties"]["role"]["const"] for item in zones["prefixItems"]] == list(
        SEMANTIC_ZONE_ROLES)
    assert "default" not in schema["properties"]["validation"]["properties"][
        "closure_tolerance_mm"]


def test_validation_does_not_mutate_payload():
    payload = valid_semantic_split_payload()
    before = copy.deepcopy(payload)
    validate_semantic_split_payload(payload)
    assert payload == before


def test_read_only_command_validates_contract_and_creates_nothing():
    from section_comparison_api import ValidateSemanticSplitContractCommand
    command = ValidateSemanticSplitContractCommand()
    payload = valid_semantic_split_payload()
    params = command.validate_params({"contract_json": json.dumps(payload)})
    assert command.dry_run_report(object(), params, None) == {
        "would_create": [], "would_modify": []}
