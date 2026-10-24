# -*- coding: utf-8 -*-
"""Step 37: read-only Section-VDL to document validation."""

import copy
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[1]
for extra in (str(ROOT), str(ROOT / "Automotive"), str(ROOT / "AutomotiveCore"),
              str(ROOT / "tests")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

from automotive_core.spatial_ontology import validate_roof_section_payload  # noqa: E402
from core.geometry.section_vdl_validation import validate_roof_contract_document  # noqa: E402
from test_automotive_core_section_vdl import valid_payload  # noqa: E402


class Point:
    def __init__(self, x, y, z):
        self.x, self.y, self.z = float(x), float(y), float(z)


class Edge:
    def __init__(self, points):
        self._points = [Point(*point) for point in points]
        self.Edges = []

    def discretize(self, Number=None):
        return list(self._points)


class Shape:
    def __init__(self, edge):
        self.Edges = [edge]
        self._edge = edge

    def isNull(self):
        return False

    def getElement(self, name):
        if name != "Edge1":
            raise KeyError(name)
        return self._edge


class Document:
    def __init__(self, objects):
        self.Name = "SectionVDLTest"
        self._objects = {item.Name: item for item in objects}

    def getObject(self, name):
        return self._objects.get(name)


def _point_at(points, parameter):
    position = parameter * (len(points) - 1)
    low = int(position)
    high = min(low + 1, len(points) - 1)
    ratio = position - low
    return tuple(points[low][i] * (1 - ratio) + points[high][i] * ratio for i in range(3))


def contract_and_document():
    payload = valid_payload()
    section_objects = []
    curves = {}
    yz = [(-10.0, 0.0), (-5.0, 3.0), (0.0, 5.0), (5.0, 3.0), (10.0, 0.0)]
    for section in payload["sections"]:
        points = [(section["station_mm"], y, z) for y, z in yz]
        curves[section["id"]] = points
        section_objects.append(SimpleNamespace(
            Name=section["curve"]["object_name"], Shape=Shape(Edge(points))))
    guide_objects = []
    parameters = {"roof_center": 0.1, "left_rail": 0.5, "right_rail": 0.9}
    for guide in payload["guides"]:
        parameter = parameters[guide["section_landmark_id"]]
        points = [_point_at(curves[section["id"]], parameter)
                  for section in payload["sections"]]
        guide_objects.append(SimpleNamespace(
            Name=guide["curve"]["object_name"], Shape=Shape(Edge(points))))
    validated = validate_roof_section_payload(payload)
    assert validated.ok, validated.issues
    return payload, validated.request, Document(section_objects + guide_objects)


def test_document_contract_match_is_read_only_and_auditable():
    _payload, request, doc = contract_and_document()
    before = dict(doc._objects)
    report = validate_roof_contract_document(doc, request)
    assert report["status"] == "MATCH"
    assert report["mutated"] is False
    assert report["would_create"] == []
    assert report["would_modify"] == []
    assert report["anti_twist"]["risk"] is False
    assert len(report["sections"]) == 5
    assert len(report["guides"]) == 3
    assert doc._objects == before


def test_missing_curve_reference_is_blocking():
    _payload, request, doc = contract_and_document()
    del doc._objects[request.sections[2].curve.object_name]
    with pytest.raises(ValueError, match="introuvable"):
        validate_roof_contract_document(doc, request)


def test_section_outside_declared_station_is_blocking():
    _payload, request, doc = contract_and_document()
    target = doc.getObject(request.sections[1].curve.object_name)
    for point in target.Shape._edge._points:
        point.x += 2.0
    with pytest.raises(ValueError, match="hors station"):
        validate_roof_contract_document(doc, request)


def test_non_planar_transverse_section_is_blocking():
    _payload, request, doc = contract_and_document()
    target = doc.getObject(request.sections[1].curve.object_name)
    target.Shape._edge._points[-1].x += 1.0
    with pytest.raises(ValueError, match="non plane"):
        validate_roof_contract_document(doc, request)


def test_reversed_section_without_matching_declaration_reports_twist_risk():
    payload, _request, doc = contract_and_document()
    payload["sections"][2]["curve"]["orientation"] = "reversed"
    validated = validate_roof_section_payload(payload)
    assert validated.ok
    with pytest.raises(ValueError, match="vrillage"):
        validate_roof_contract_document(doc, validated.request)


def test_guide_landmark_distance_is_blocking():
    _payload, request, doc = contract_and_document()
    guide = doc.getObject(request.guides[1].curve.object_name)
    for point in guide.Shape._edge._points:
        point.z += 4.0
    with pytest.raises(ValueError, match="éloigné"):
        validate_roof_contract_document(doc, request)


def test_command_dry_run_evaluates_contract_and_creates_nothing():
    payload, _request, doc = contract_and_document()
    from section_comparison_api import ValidateRoofSectionContractCommand

    command = ValidateRoofSectionContractCommand()
    params = {"contract_json": json.dumps(payload)}
    assert command.dry_run_report(doc, command.validate_params(params), None) == {
        "would_create": [], "would_modify": []}


def test_command_rejects_invalid_json_before_geometry():
    _payload, _request, doc = contract_and_document()
    from automotive_core import errors
    from section_comparison_api import ValidateRoofSectionContractCommand

    with pytest.raises(errors.UserInputError, match="contract_json"):
        ValidateRoofSectionContractCommand().dry_run_report(
            doc, {"contract_json": "not-json"}, None)


def test_document_validator_does_not_mutate_contract():
    payload, request, doc = contract_and_document()
    before = copy.deepcopy(payload)
    validate_roof_contract_document(doc, request)
    assert payload == before

