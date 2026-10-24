# -*- coding: utf-8 -*-
"""Step 36: Section-VDL v1 roof contract, no geometry generation."""

import ast
import copy
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "AutomotiveCore"
if str(CORE) not in sys.path:
    sys.path.insert(0, str(CORE))

from automotive_core.spatial_ontology import (  # noqa: E402
    GUIDE_ROLES,
    SECTION_ROLES,
    roof_section_json_schema,
    validate_roof_section_payload,
)


def _provenance(source):
    return {
        "status": "user_confirmed",
        "source_id": source,
        "confidence": 1.0,
        "method": "test_fixture",
        "version": "1",
    }


def valid_payload():
    landmarks = ("roof_center", "left_rail", "right_rail")
    sections = []
    for index, role in enumerate(SECTION_ROLES):
        sections.append({
            "id": "roof_section_%d" % (index + 1),
            "role": role,
            "station_mm": float(1000 + index * 250),
            "curve": {
                "object_name": "RoofSection%d" % (index + 1),
                "subelement": "",
                "orientation": "forward",
                "closed": False,
            },
            "landmarks": [
                {"id": landmark, "parameter": parameter,
                 "source_id": "TEST_FIXTURE:%s:%s" % (role, landmark)}
                for landmark, parameter in zip(landmarks, (0.1, 0.5, 0.9))
            ],
            "provenance": _provenance("TEST_FIXTURE:%s" % role),
        })
    guides = []
    for index, (role, landmark) in enumerate(zip(GUIDE_ROLES, landmarks)):
        guides.append({
            "id": "roof_guide_%d" % (index + 1),
            "role": role,
            "curve": {
                "object_name": "RoofGuide%d" % (index + 1),
                "subelement": "Edge1",
                "orientation": "forward",
                "closed": False,
            },
            "section_landmark_id": landmark,
            "provenance": _provenance("TEST_FIXTURE:%s" % role),
        })
    return {
        "schema_version": "section-vdl-1.0",
        "request_id": "roof-test-001",
        "zone": "roof",
        "frame": "vehicle.VODM",
        "station_direction": "increasing",
        "symmetry": {"mode": "mirror", "plane_id": "vehicle.Y0"},
        "sections": sections,
        "guides": guides,
        "boundaries": [
            {"id": "left_join", "guide_role": "left_boundary", "continuity": "G2",
             "tolerance_mm": 0.1, "source_id": "TEST_FIXTURE:left_join"},
            {"id": "right_join", "guide_role": "right_boundary", "continuity": "G2",
             "tolerance_mm": 0.1, "source_id": "TEST_FIXTURE:right_join"},
        ],
        "generation": {
            "strategy": "loft_with_guides",
            "solid": False,
            "allow_auto_reverse": False,
        },
        "document_validation": {
            "station_tolerance_mm": 0.1,
            "planarity_tolerance_mm": 0.1,
            "guide_landmark_tolerance_mm": 0.5,
            "samples": 50,
        },
    }


def test_valid_roof_contract_round_trips_without_geometry():
    payload = valid_payload()
    result = validate_roof_section_payload(payload)
    assert result.ok, result.issues
    assert result.request is not None
    assert result.request.to_dict() == payload
    assert tuple(item.role for item in result.request.sections) == SECTION_ROLES
    assert tuple(item.role for item in result.request.guides) == GUIDE_ROLES


def test_exact_section_roles_and_order_are_required():
    payload = valid_payload()
    payload["sections"][1], payload["sections"][2] = (
        payload["sections"][2], payload["sections"][1])
    result = validate_roof_section_payload(payload)
    assert not result.ok
    assert any(item.code == "INVALID_SECTION_ORDER" for item in result.issues)


def test_station_direction_must_match_strict_monotonic_order():
    payload = valid_payload()
    payload["sections"][3]["station_mm"] = payload["sections"][2]["station_mm"]
    result = validate_roof_section_payload(payload)
    assert not result.ok
    assert any(item.code == "NON_MONOTONIC_STATIONS" for item in result.issues)


def test_landmarks_must_correspond_in_same_semantic_order():
    payload = valid_payload()
    payload["sections"][3]["landmarks"][1]["id"] = "unmatched_landmark"
    result = validate_roof_section_payload(payload)
    assert not result.ok
    codes = {item.code for item in result.issues}
    assert "LANDMARK_CORRESPONDENCE_MISMATCH" in codes


def test_guide_must_reference_landmark_present_on_every_section():
    payload = valid_payload()
    payload["guides"][0]["section_landmark_id"] = "unknown"
    result = validate_roof_section_payload(payload)
    assert not result.ok
    assert any(item.code == "UNKNOWN_GUIDE_LANDMARK" for item in result.issues)


def test_curve_orientation_is_explicit_and_allow_auto_reverse_is_not_a_default():
    payload = valid_payload()
    del payload["sections"][0]["curve"]["orientation"]
    del payload["generation"]["allow_auto_reverse"]
    result = validate_roof_section_payload(payload)
    assert not result.ok
    paths = {item.path for item in result.issues}
    assert "$.sections[0].curve.orientation" in paths
    assert "$.generation.allow_auto_reverse" in paths


def test_tolerance_and_station_have_no_implicit_values():
    payload = valid_payload()
    del payload["sections"][0]["station_mm"]
    del payload["boundaries"][0]["tolerance_mm"]
    del payload["document_validation"]["planarity_tolerance_mm"]
    result = validate_roof_section_payload(payload)
    assert not result.ok
    assert sum(item.code == "INVALID_NUMBER" for item in result.issues) >= 3


def test_unknown_fields_are_rejected_at_nested_levels():
    payload = valid_payload()
    payload["sections"][0]["curve"]["magic_offset"] = 12.0
    result = validate_roof_section_payload(payload)
    assert not result.ok
    assert any(item.code == "UNKNOWN_FIELD" for item in result.issues)


def test_decreasing_station_contract_is_supported_when_explicit():
    payload = valid_payload()
    payload["station_direction"] = "decreasing"
    for index, section in enumerate(payload["sections"]):
        section["station_mm"] = float(2000 - index * 250)
    result = validate_roof_section_payload(payload)
    assert result.ok, result.issues


def test_contract_module_has_no_cad_or_gui_imports():
    path = CORE / "automotive_core" / "spatial_ontology" / "section_vdl.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert not ({"FreeCAD", "FreeCADGui", "Part", "PySide", "PySide2", "PySide6"} & imported)


def test_json_schema_is_closed_and_fixes_ordered_roles():
    schema = roof_section_json_schema()
    assert schema["additionalProperties"] is False
    sections = schema["properties"]["sections"]
    guides = schema["properties"]["guides"]
    assert sections["minItems"] == sections["maxItems"] == 5
    assert guides["minItems"] == guides["maxItems"] == 3
    assert [item["properties"]["role"]["const"]
            for item in sections["prefixItems"]] == list(SECTION_ROLES)
    assert [item["properties"]["role"]["const"]
            for item in guides["prefixItems"]] == list(GUIDE_ROLES)
    boundary = schema["properties"]["boundaries"]["items"]
    assert "default" not in boundary["properties"]["tolerance_mm"]


def test_validation_never_mutates_input_payload():
    payload = valid_payload()
    before = copy.deepcopy(payload)
    validate_roof_section_payload(payload)
    assert payload == before
