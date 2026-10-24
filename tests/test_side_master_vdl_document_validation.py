# -*- coding: utf-8 -*-
"""Step 39: read-only Side Master VDL to document validation."""

import copy
import json
import sys
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
for extra in (str(ROOT), str(ROOT / "Automotive"), str(ROOT / "AutomotiveCore"),
              str(ROOT / "tests")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

from automotive_core.spatial_ontology import validate_side_master_payload  # noqa: E402
from core.geometry.side_master_vdl_validation import (  # noqa: E402
    validate_side_master_contract_document,
)
from test_automotive_core_side_master_vdl import valid_side_master_payload  # noqa: E402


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
        self.Name = "SideMasterVDLTest"
        self._objects = {item.Name: item for item in objects}

    def getObject(self, name):
        return self._objects.get(name)


def _loop(center_x, center_z, radius, y=-800.0):
    return [
        (center_x - radius, y, center_z),
        (center_x, y, center_z + radius),
        (center_x + radius, y, center_z),
        (center_x, y, center_z - radius),
        (center_x - radius, y, center_z),
    ]


def _door(x1, x2, y=-800.0):
    return [(x1, y, 250), (x1, y, 800), (x1, y, 1200),
            (x2, y, 1200), (x2, y, 800), (x2, y, 250), (x1, y, 250)]


def contract_and_document():
    payload = valid_side_master_payload()
    points_by_role = {
        "roof_centerline_y0": [(300, 0, 1500), (2700, 0, 1500)],
        "windshield_boundary": [(500, -800, 1400), (850, -800, 800)],
        "backlight_boundary": [(2350, -800, 1300), (2700, -800, 800)],
        "beltline": [(0, -800, 800), (900, -800, 800), (1600, -800, 800),
                     (2200, -800, 800), (3000, -800, 800)],
        "rocker": [(0, -800, 200), (3000, -800, 200)],
        "front_wheel_opening": _loop(650, 500, 300),
        "rear_wheel_opening": _loop(2450, 500, 300),
        "front_door_aperture": _door(900, 1600),
        "rear_door_aperture": _door(1650, 2200),
    }
    objects = []
    for item in payload["curves"]:
        points = points_by_role[item["role"]]
        objects.append(SimpleNamespace(
            Name=item["curve"]["object_name"], Shape=Shape(Edge(points))))
    validated = validate_side_master_payload(payload)
    assert validated.ok, validated.issues
    return payload, validated.request, Document(objects)


class _Raises:
    def __init__(self, exception, text):
        self.exception, self.text = exception, text

    def __enter__(self):
        return self

    def __exit__(self, kind, value, traceback):
        assert kind is not None and issubclass(kind, self.exception)
        assert self.text in str(value)
        return True


def test_side_master_document_match_is_read_only_and_auditable():
    _payload, request, doc = contract_and_document()
    before = dict(doc._objects)
    report = validate_side_master_contract_document(doc, request)
    assert report["status"] == "MATCH"
    assert report["mutated"] is False
    assert report["would_create"] == [] and report["would_modify"] == []
    assert len(report["curves"]) == 9
    assert len(report["interfaces"]) == 11
    assert len(report["relations"]) == 2
    assert doc._objects == before


def test_missing_curve_reference_is_blocking():
    _payload, request, doc = contract_and_document()
    del doc._objects[request.curves[2].curve.object_name]
    with _Raises(ValueError, "introuvable"):
        validate_side_master_contract_document(doc, request)


def test_curve_outside_lateral_plane_is_blocking():
    _payload, request, doc = contract_and_document()
    target = doc.getObject(request.curves[3].curve.object_name)
    target.Shape._edge._points[2].y += 2.0
    with _Raises(ValueError, "hors plan latéral"):
        validate_side_master_contract_document(doc, request)


def test_declared_closed_opening_must_really_close():
    _payload, request, doc = contract_and_document()
    target = doc.getObject(request.curves[5].curve.object_name)
    target.Shape._edge._points[-1].x += 10.0
    with _Raises(ValueError, "non jointe"):
        validate_side_master_contract_document(doc, request)


def test_declared_open_character_line_must_not_be_closed():
    _payload, request, doc = contract_and_document()
    target = doc.getObject(request.curves[4].curve.object_name)
    target.Shape._edge._points[-1].x = target.Shape._edge._points[0].x
    target.Shape._edge._points[-1].z = target.Shape._edge._points[0].z
    with _Raises(ValueError, "mesurée fermée"):
        validate_side_master_contract_document(doc, request)


def test_unsatisfied_intersection_relation_is_blocking():
    _payload, request, doc = contract_and_document()
    beltline = doc.getObject(request.curves[3].curve.object_name)
    for point in beltline.Shape._edge._points:
        point.z += 100.0
    with _Raises(ValueError, "Relation rel_belt_front_door non satisfaite"):
        validate_side_master_contract_document(doc, request)


def test_wrong_longitudinal_order_is_blocking():
    payload, _request, doc = contract_and_document()
    # Isolate the longitudinal relation so the deliberately moved door does
    # not fail the independent beltline-intersection check first.
    payload["relations"] = [payload["relations"][1]]
    validated = validate_side_master_payload(payload)
    assert validated.ok, validated.issues
    request = validated.request
    front_door = doc.getObject(request.curves[7].curve.object_name)
    for point in front_door.Shape._edge._points:
        point.x += 2000.0
    with _Raises(ValueError, "ordre longitudinal X"):
        validate_side_master_contract_document(doc, request)


def test_command_dry_run_validates_and_creates_nothing():
    payload, _request, doc = contract_and_document()
    from section_comparison_api import ValidateSideMasterContractCommand

    command = ValidateSideMasterContractCommand()
    params = {"contract_json": json.dumps(payload)}
    assert command.dry_run_report(doc, command.validate_params(params), None) == {
        "would_create": [], "would_modify": []}


def test_command_rejects_invalid_json_before_document_validation():
    _payload, _request, doc = contract_and_document()
    from automotive_core import errors
    from section_comparison_api import ValidateSideMasterContractCommand

    with _Raises(errors.UserInputError, "contract_json"):
        ValidateSideMasterContractCommand().dry_run_report(
            doc, {"contract_json": "not-json"}, None)


def test_validator_never_mutates_contract_payload():
    payload, request, doc = contract_and_document()
    before = copy.deepcopy(payload)
    validate_side_master_contract_document(doc, request)
    assert payload == before
