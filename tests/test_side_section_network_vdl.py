# -*- coding: utf-8 -*-
"""Step 42A: strict ontology contract for full side transverse sections."""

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
    CANONICAL_SECTION_FAMILIES, SECTION_LANDMARK_ROLES,
    side_section_network_json_schema, validate_side_section_network_payload,
)
import section_comparison_api  # noqa: E402,F401  registers headless commands


def _prov(source):
    return {"status": "user_confirmed", "source_id": source, "confidence": 1.0,
            "method": "test_fixture", "version": "1"}


def valid_side_section_network_payload():
    sections = []
    for index, family in enumerate(CANONICAL_SECTION_FAMILIES):
        station = float(index * 500)
        landmarks = []
        for mark_index, role in enumerate(SECTION_LANDMARK_ROLES):
            landmarks.append({"id": "%s_%s" % (family, role), "role": role,
                              "parameter": mark_index / 4.0,
                              "point_mm": [station, -700.0, 150.0 + mark_index * 250.0],
                              "guide_role": role,
                              "source_id": "TEST:%s:%s" % (family, role)})
        sections.append({"id": "section_%02d" % index, "family": family,
                         "sequence_index": index, "station_x_mm": station,
                         "plane": {"origin_mm": [station, 0.0, 0.0], "normal_axis": "X",
                                   "lateral_axis": "Y", "vertical_axis": "Z"},
                         "profile": {"object_name": "BodySection%02d" % index,
                                     "subelement": "Edge1", "orientation": "forward",
                                     "closed": False},
                         "landmarks": landmarks,
                         "provenance": _prov("TEST:section:%s" % family)})
    spans = []
    for index in range(len(sections) - 1):
        spans.append({"id": "span_%02d" % index,
                      "from_section_id": sections[index]["id"],
                      "to_section_id": sections[index + 1]["id"],
                      "continuity": "G2", "max_position_error_mm": 0.2,
                      "max_tangent_error_deg": 0.5, "max_curvature_error_ratio": 0.05,
                      "provenance": _prov("TEST:span:%02d" % index)})
    return {"schema_version": "side-section-network-vdl-1.0",
            "request_id": "side-sections-test-001", "zone": "side_section_network",
            "frame": "vehicle.VODM", "side": "left",
            "coordinate_system": {"longitudinal_axis": "X",
                                  "longitudinal_direction": "rearward",
                                  "transverse_axis": "Y", "transverse_direction": "rightward",
                                  "vertical_axis": "Z", "vertical_direction": "upward",
                                  "unit": "mm"},
            "source_side_master_request_id": "side-master-test-001",
            "sections": sections, "spans": spans,
            "validation": {"station_tolerance_mm": 0.1,
                           "planarity_tolerance_mm": 0.2,
                           "landmark_curve_tolerance_mm": 0.2,
                           "minimum_station_spacing_mm": 10.0, "samples": 100},
            "intent": {"strategy": "section_network_contract_only",
                       "create_geometry": False, "allow_inference": False,
                       "auto_repair": False},
            "provenance": _prov("TEST:side-section-network")}


def test_valid_contract_round_trips_without_geometry():
    payload = valid_side_section_network_payload()
    result = validate_side_section_network_payload(payload)
    assert result.ok, result.issues
    assert result.request.to_dict() == payload


def test_nine_canonical_families_are_required_in_order():
    payload = valid_side_section_network_payload()
    payload["sections"][3]["family"], payload["sections"][4]["family"] = (
        payload["sections"][4]["family"], payload["sections"][3]["family"])
    result = validate_side_section_network_payload(payload)
    assert not result.ok
    assert any(issue.code == "INVALID_CANONICAL_ORDER" for issue in result.issues)


def test_intermediate_section_is_allowed_without_changing_canonical_order():
    payload = valid_side_section_network_payload()
    extra = copy.deepcopy(payload["sections"][1])
    extra["id"], extra["family"], extra["station_x_mm"] = "section_extra", "intermediate", 750.0
    extra["plane"]["origin_mm"][0] = 750.0
    for mark in extra["landmarks"]:
        mark["id"] += "_extra"; mark["point_mm"][0] = 750.0
    payload["sections"].insert(2, extra)
    for index, section in enumerate(payload["sections"]): section["sequence_index"] = index
    payload["spans"] = []
    for index in range(len(payload["sections"]) - 1):
        payload["spans"].append({"id": "new_span_%d" % index,
            "from_section_id": payload["sections"][index]["id"],
            "to_section_id": payload["sections"][index + 1]["id"],
            "continuity": "G0", "max_position_error_mm": 0.2,
            "max_tangent_error_deg": 0.0, "max_curvature_error_ratio": 0.0,
            "provenance": _prov("TEST:new-span")})
    assert validate_side_section_network_payload(payload).ok


def test_stations_must_increase_toward_rear():
    payload = valid_side_section_network_payload()
    payload["sections"][4]["station_x_mm"] = 1400.0
    payload["sections"][4]["plane"]["origin_mm"][0] = 1400.0
    for mark in payload["sections"][4]["landmarks"]: mark["point_mm"][0] = 1400.0
    result = validate_side_section_network_payload(payload)
    assert any(issue.code == "NON_MONOTONIC_STATIONS" for issue in result.issues)


def test_section_plane_and_landmarks_must_share_station_x():
    payload = valid_side_section_network_payload()
    payload["sections"][2]["plane"]["origin_mm"][0] += 1
    payload["sections"][2]["landmarks"][0]["point_mm"][0] += 1
    codes = {issue.code for issue in validate_side_section_network_payload(payload).issues}
    assert {"STATION_PLANE_MISMATCH", "LANDMARK_OFF_STATION"} <= codes


def test_five_landmarks_are_fixed_and_bound_to_same_guide_role():
    payload = valid_side_section_network_payload()
    payload["sections"][0]["landmarks"][1]["role"] = "beltline"
    payload["sections"][1]["landmarks"][2]["guide_role"] = "shoulder"
    codes = {issue.code for issue in validate_side_section_network_payload(payload).issues}
    assert {"INVALID_LANDMARK_ORDER", "INVALID_GUIDE_BINDING"} <= codes


def test_profiles_are_explicit_open_references():
    payload = valid_side_section_network_payload()
    payload["sections"][0]["profile"]["closed"] = True
    result = validate_side_section_network_payload(payload)
    assert any(issue.code == "INVALID_PROFILE_TOPOLOGY" for issue in result.issues)


def test_spans_must_join_every_consecutive_pair():
    payload = valid_side_section_network_payload()
    payload["spans"][2]["to_section_id"] = payload["sections"][5]["id"]
    result = validate_side_section_network_payload(payload)
    assert any(issue.code == "NON_CONSECUTIVE_SPAN" for issue in result.issues)


def test_continuity_tolerances_are_semantically_applicable():
    payload = valid_side_section_network_payload()
    payload["spans"][0]["continuity"] = "G0"
    result = validate_side_section_network_payload(payload)
    assert any(issue.code == "INAPPLICABLE_CONTINUITY_TOLERANCE" for issue in result.issues)


def test_geometry_inference_and_repair_are_forbidden():
    payload = valid_side_section_network_payload()
    payload["intent"]["create_geometry"] = True
    payload["intent"]["allow_inference"] = True
    payload["intent"]["auto_repair"] = True
    result = validate_side_section_network_payload(payload)
    assert sum(issue.code == "UNSAFE_INTENT" for issue in result.issues) == 3


def test_coordinate_directions_are_frozen():
    payload = valid_side_section_network_payload()
    payload["coordinate_system"]["longitudinal_direction"] = "forward"
    result = validate_side_section_network_payload(payload)
    assert any(issue.code == "INVALID_COORDINATE_SYSTEM" for issue in result.issues)


def test_unknown_fields_and_missing_tolerances_are_rejected():
    payload = valid_side_section_network_payload()
    payload["sections"][0]["automatic_fairing"] = True
    del payload["validation"]["planarity_tolerance_mm"]
    codes = {issue.code for issue in validate_side_section_network_payload(payload).issues}
    assert {"UNKNOWN_FIELD", "INVALID_NUMBER"} <= codes


def test_payload_is_never_mutated():
    payload = valid_side_section_network_payload(); before = copy.deepcopy(payload)
    validate_side_section_network_payload(payload)
    assert payload == before


def test_schema_is_closed_and_has_no_defaults():
    schema = side_section_network_json_schema()
    assert schema["additionalProperties"] is False
    assert schema["properties"]["sections"]["minItems"] == 9
    assert "default" not in schema["properties"]["validation"]["properties"]["samples"]


def test_command_is_read_only_and_registered():
    from automotive_core import command_registry
    assert command_registry.is_registered("AUTO_ValidateSideSectionNetworkContract")
    command = command_registry.get_spec("AUTO_ValidateSideSectionNetworkContract").command
    params = command.validate_params({"contract_json": json.dumps(
        valid_side_section_network_payload())})
    report = command.dry_run_report(None, params, None)
    assert report["section_count"] == 9 and report["would_create"] == []


def test_contract_module_has_no_cad_gui_or_network_imports():
    path = CORE / "automotive_core" / "spatial_ontology" / "side_section_network_vdl.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import): imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert not ({"FreeCAD", "FreeCADGui", "Part", "PySide", "requests", "httpx"} & imported)
