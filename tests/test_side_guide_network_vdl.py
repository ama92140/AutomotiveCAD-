# -*- coding: utf-8 -*-
"""Step 42B: longitudinal guides and measured section intersections."""

import ast
import copy
import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "AutomotiveCore"
for extra in (str(CORE), str(ROOT / "Automotive"), str(ROOT / "tests")):
    if extra not in sys.path: sys.path.insert(0, extra)

from automotive_core.spatial_ontology import (  # noqa: E402
    CANONICAL_SECTION_FAMILIES, SIDE_GUIDE_ROLES,
    side_guide_network_json_schema, validate_side_guide_network_payload,
)
from core.geometry.side_guide_network_validation import (  # noqa: E402
    validate_side_guide_network_document,
)
import section_comparison_api  # noqa: E402,F401


def _prov(source):
    return {"status": "user_confirmed", "source_id": source, "confidence": 1.0,
            "method": "test_fixture", "version": "1"}


def valid_side_guide_network_payload():
    guides = []
    for role_index, role in enumerate(SIDE_GUIDE_ROLES):
        intersections = []
        for section_index, family in enumerate(CANONICAL_SECTION_FAMILIES):
            station = float(section_index * 500)
            intersections.append({"section_id": "section_%02d" % section_index,
                "section_family": family, "station_x_mm": station,
                "section_profile": {"object_name": "BodySection%02d" % section_index,
                                    "subelement": "Edge1", "orientation": "forward",
                                    "closed": False},
                "section_landmark_id": "%s_%s" % (family, role), "landmark_role": role,
                "guide_parameter": section_index / 8.0,
                "section_parameter": role_index / 4.0,
                "point_mm": [station, -700.0, 150.0 + role_index * 250.0],
                "source_id": "TEST:%s:%s" % (role, family)})
        guides.append({"id": "guide_%s" % role, "role": role,
                       "curve": {"object_name": "Guide%02d" % role_index,
                                 "subelement": "Edge1", "orientation": "forward",
                                 "closed": False}, "intersections": intersections,
                       "provenance": _prov("TEST:guide:%s" % role)})
    return {"schema_version": "side-guide-network-vdl-1.0",
            "request_id": "side-guides-test-001", "zone": "side_guide_network",
            "frame": "vehicle.VODM", "side": "left",
            "source_section_network_request_id": "side-sections-test-001",
            "guides": guides,
            "validation": {"guide_curve_tolerance_mm": 0.2,
                           "section_curve_tolerance_mm": 0.2,
                           "station_tolerance_mm": 0.1,
                           "parameter_order_epsilon": 0.001, "samples": 100},
            "intent": {"strategy": "guide_network_contract_only",
                       "create_geometry": False, "allow_inference": False,
                       "auto_snap": False},
            "provenance": _prov("TEST:side-guide-network")}


class Shape:
    def __init__(self, points, closed=False): self.points, self.closed = points, closed
    def isNull(self): return False
    def isClosed(self): return self.closed
    def getElement(self, _name): return self
    def discretize(self, Number=None):
        count = int(Number or len(self.points))
        result = []
        for index in range(count):
            t = index / float(count - 1); p = t * (len(self.points) - 1)
            left = min(int(p), len(self.points) - 2); ratio = p - left
            a, b = self.points[left], self.points[left + 1]
            xyz = tuple(a[i] + ratio * (b[i] - a[i]) for i in range(3))
            result.append(SimpleNamespace(x=xyz[0], y=xyz[1], z=xyz[2]))
        return result


class Obj:
    def __init__(self, name, shape): self.Name, self.Shape = name, shape


class Doc:
    def __init__(self, payload):
        self.objects = {}
        for role_index, guide in enumerate(payload["guides"]):
            z = 150.0 + role_index * 250.0
            points = [(i * 500.0, -700.0, z) for i in range(9)]
            self.objects[guide["curve"]["object_name"]] = Obj(
                guide["curve"]["object_name"], Shape(points))
        for index in range(9):
            points = [(index * 500.0, -700.0, 150.0 + i * 250.0) for i in range(5)]
            self.objects["BodySection%02d" % index] = Obj(
                "BodySection%02d" % index, Shape(points))
    def getObject(self, name): return self.objects.get(name)


def _fixture():
    payload = valid_side_guide_network_payload()
    result = validate_side_guide_network_payload(payload)
    assert result.ok, result.issues
    return payload, result.request, Doc(payload)


def test_valid_contract_round_trips():
    payload, request, _doc = _fixture()
    assert request.to_dict() == payload


def test_exactly_five_guides_are_required_in_fixed_order():
    payload = valid_side_guide_network_payload()
    payload["guides"][0], payload["guides"][1] = payload["guides"][1], payload["guides"][0]
    result = validate_side_guide_network_payload(payload)
    assert any(issue.code == "INVALID_GUIDE_ORDER" for issue in result.issues)


def test_each_guide_must_cross_every_section_in_same_order():
    payload = valid_side_guide_network_payload()
    payload["guides"][2]["intersections"][3]["section_id"] = "wrong"
    result = validate_side_guide_network_payload(payload)
    assert any(issue.code == "INCONSISTENT_SECTION_SEQUENCE" for issue in result.issues)


def test_guide_parameters_are_strictly_monotonic():
    payload = valid_side_guide_network_payload()
    payload["guides"][0]["intersections"][4]["guide_parameter"] = 0.375
    result = validate_side_guide_network_payload(payload)
    assert any(issue.code == "NON_MONOTONIC_GUIDE_PARAMETERS" for issue in result.issues)


def test_intersection_role_must_match_guide_role():
    payload = valid_side_guide_network_payload()
    payload["guides"][1]["intersections"][0]["landmark_role"] = "shoulder"
    result = validate_side_guide_network_payload(payload)
    assert any(issue.code == "INVALID_LANDMARK_BINDING" for issue in result.issues)


def test_declared_point_must_match_station_x():
    payload = valid_side_guide_network_payload()
    payload["guides"][0]["intersections"][0]["point_mm"][0] = 2.0
    result = validate_side_guide_network_payload(payload)
    assert any(issue.code == "INTERSECTION_OFF_STATION" for issue in result.issues)


def test_guides_and_section_profiles_are_open_explicit_refs():
    payload = valid_side_guide_network_payload()
    payload["guides"][0]["curve"]["closed"] = True
    payload["guides"][1]["intersections"][0]["section_profile"]["closed"] = True
    result = validate_side_guide_network_payload(payload)
    assert sum(issue.code == "INVALID_GUIDE_TOPOLOGY" for issue in result.issues) == 2


def test_geometry_inference_and_snap_are_forbidden():
    payload = valid_side_guide_network_payload()
    payload["intent"]["create_geometry"] = True
    payload["intent"]["allow_inference"] = True
    payload["intent"]["auto_snap"] = True
    result = validate_side_guide_network_payload(payload)
    assert sum(issue.code == "UNSAFE_INTENT" for issue in result.issues) == 3


def test_document_validation_measures_all_45_crossings_without_mutation():
    _payload, request, doc = _fixture(); before = dict(doc.objects)
    report = validate_side_guide_network_document(doc, request)
    assert report["status"] == "VALID" and report["intersection_count"] == 45
    assert report["guide_count"] == 5 and report["section_profile_count"] == 9
    assert report["would_create"] == [] and report["would_modify"] == []
    assert doc.objects == before


def test_document_validation_rejects_point_outside_guide():
    payload = valid_side_guide_network_payload()
    payload["guides"][0]["intersections"][4]["point_mm"][2] += 10.0
    result = validate_side_guide_network_payload(payload); assert result.ok
    try:
        validate_side_guide_network_document(Doc(payload), result.request)
    except ValueError as exc:
        assert "hors guide" in str(exc)
    else: raise AssertionError("off-guide point accepted")


def test_missing_document_curve_is_blocking():
    _payload, request, doc = _fixture(); del doc.objects["Guide00"]
    try: validate_side_guide_network_document(doc, request)
    except ValueError as exc: assert "introuvable" in str(exc)
    else: raise AssertionError("missing curve accepted")


def test_command_dry_run_is_read_only():
    payload, _request, doc = _fixture()
    from automotive_core import command_registry
    command = command_registry.get_spec("AUTO_ValidateSideGuideNetwork").command
    params = command.validate_params({"contract_json": json.dumps(payload)})
    report = command.dry_run_report(doc, params, None)
    assert report["intersection_count"] == 45 and report["mutated"] is False


def test_unknown_fields_missing_tolerances_and_payload_mutation():
    payload = valid_side_guide_network_payload(); before = copy.deepcopy(payload)
    validate_side_guide_network_payload(payload); assert payload == before
    payload["guides"][0]["auto_fair"] = True
    del payload["validation"]["guide_curve_tolerance_mm"]
    codes = {i.code for i in validate_side_guide_network_payload(payload).issues}
    assert {"UNKNOWN_FIELD", "INVALID_NUMBER"} <= codes


def test_schema_is_closed_and_has_no_defaults():
    schema = side_guide_network_json_schema()
    assert schema["additionalProperties"] is False
    assert schema["properties"]["guides"]["minItems"] == 5
    assert "default" not in schema["properties"]["validation"]["properties"]["samples"]


def test_contract_module_has_no_cad_gui_or_network_imports():
    path = CORE / "automotive_core" / "spatial_ontology" / "side_guide_network_vdl.py"
    tree = ast.parse(path.read_text(encoding="utf-8")); imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import): imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module: imported.add(node.module.split(".")[0])
    assert not ({"FreeCAD", "FreeCADGui", "Part", "PySide", "requests", "httpx"} & imported)
