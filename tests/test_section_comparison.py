# -*- coding: utf-8 -*-
"""Étape 19 : extraction et benchmark de sections automobiles."""
from __future__ import annotations

import ast
import json
import sys
import uuid
from pathlib import Path

import pytest

App = pytest.importorskip("FreeCAD")
Part = pytest.importorskip("Part")
ROOT = Path(__file__).resolve().parents[1]
for extra in (ROOT, ROOT / "Automotive", ROOT / "AutomotiveCore"):
    if str(extra) not in sys.path: sys.path.insert(0, str(extra))

import automotive_api  # noqa: F401
from automotive_core.command_api import CommandAPI
from core.geometry.section_compare import (
    build_section_comparison, compare_section_shapes, result_from_comparison_object,
    write_html_report, write_json_report,
)
from core.geometry.section_extractor import (
    SectionPlaneSpec, extract_section_shape, make_section_feature,
    normal_from_axis, origin_from_axis_position,
)
from core.geometry.section_metrics import (
    compute_section_metrics, point_cloud_distances, polygon_area_2d,
)

pytestmark = pytest.mark.freecad


@pytest.fixture
def doc():
    value = App.newDocument("Sections_%s" % uuid.uuid4().hex[:8])
    value.UndoMode = 1
    yield value
    try: App.closeDocument(value.Name)
    except Exception: pass


def _box(doc, name, length=100, width=80, height=60):
    obj = doc.addObject("Part::Feature", name)
    obj.Shape = Part.makeBox(length, width, height)
    return obj


def test_axis_normals():
    for axis, expected in (("X", (1, 0, 0)), ("Y", (0, 1, 0)), ("Z", (0, 0, 1))):
        assert tuple(normal_from_axis(axis)) == pytest.approx(expected)


def test_invalid_axis_is_rejected():
    with pytest.raises(ValueError, match="X.*Y.*Z"):
        SectionPlaneSpec("Q").normalized_axis()


def test_axis_position_defines_plane_origin():
    assert tuple(origin_from_axis_position("X", 42.5)) == pytest.approx((42.5, 0, 0))
    assert tuple(origin_from_axis_position("Y", -7)) == pytest.approx((0, -7, 0))


def test_extract_box_section_has_expected_bounds():
    section, plane = extract_section_shape(Part.makeBox(100, 80, 60),
                                           SectionPlaneSpec("X", 50, 500))
    assert len(section.Edges) == 4 and not plane.isNull()
    assert section.BoundBox.YLength == pytest.approx(80)
    assert section.BoundBox.ZLength == pytest.approx(60)


def test_feature_refuses_plane_outside_source(doc):
    source = _box(doc, "Source")
    with pytest.raises(ValueError, match="ne coupe pas"):
        make_section_feature("Outside", source, SectionPlaneSpec("X", 500, 1000), doc=doc)
    assert doc.getObject("Outside") is None


def test_section_feature_persists_source_and_cut_metadata(doc):
    source = _box(doc, "Source")
    section = make_section_feature("Cut", source, SectionPlaneSpec("Z", 30, 500), doc=doc)
    assert section.AutomotiveType == "Section" and section.SourceObject is source
    assert section.SectionAxis == "Z" and section.SectionPosition == pytest.approx(30)


def test_section_metrics_measure_rectangle():
    section, _ = extract_section_shape(Part.makeBox(100, 80, 60),
                                       SectionPlaneSpec("X", 50, 500))
    metrics = compute_section_metrics(section, 200)
    assert metrics.edge_count == 4
    assert metrics.length == pytest.approx(280, rel=1e-5)
    assert metrics.bbox_diag == pytest.approx(100, rel=1e-5)


def test_polygon_area_for_closed_ordered_points():
    points = [App.Vector(0, 0, 0), App.Vector(10, 0, 0),
              App.Vector(10, 5, 0), App.Vector(0, 5, 0), App.Vector(0, 0, 0)]
    assert polygon_area_2d(points, "XY") == pytest.approx(50)


def test_identical_point_clouds_have_zero_distance():
    points = [App.Vector(0, 0, 0), App.Vector(10, 0, 0)]
    report = point_cloud_distances(points, points)
    assert report == {"a_to_b_mean": 0.0, "b_to_a_mean": 0.0,
                      "mean": 0.0, "rms": 0.0, "max": 0.0}


def test_point_cloud_distance_is_symmetric():
    a = [App.Vector(0, 0, 0)]
    b = [App.Vector(3, 4, 0)]
    report = point_cloud_distances(a, b)
    assert report["mean"] == 5 and report["rms"] == 5 and report["max"] == 5


def test_shape_comparison_returns_metrics_deltas_and_distances():
    a, _ = extract_section_shape(Part.makeBox(100, 80, 60), SectionPlaneSpec("X", 50, 500))
    b, _ = extract_section_shape(Part.makeBox(100, 70, 50), SectionPlaneSpec("X", 50, 500))
    ma, mb, deltas, distances = compare_section_shapes(a, b, 200)
    assert ma["length"] > mb["length"]
    assert deltas["bbox_diag"] > 0 and distances["max"] > 0


def test_builder_creates_persistent_comparison_and_two_sections(doc):
    internal, reference = _box(doc, "Internal"), _box(doc, "Reference", 100, 70, 50)
    comparison, first, second, result = build_section_comparison(
        doc, internal, reference, axis="X", position=50, samples=200)
    assert comparison.AutomotiveType == "SectionComparison"
    assert comparison.InternalSection is first and comparison.ReferenceSection is second
    assert result.axis == "X" and comparison.Status == "VALID"


def test_persistent_result_round_trips_json(doc):
    a, b = _box(doc, "A"), _box(doc, "B", 100, 70, 50)
    comparison, _x, _y, result = build_section_comparison(doc, a, b, "X", 50, samples=100)
    restored = result_from_comparison_object(comparison)
    assert restored.to_dict() == result.to_dict()


def test_json_and_html_reports_are_written(doc, tmp_path):
    a, b = _box(doc, "A"), _box(doc, "B", 100, 70, 50)
    _comparison, _x, _y, result = build_section_comparison(doc, a, b, "X", 50, samples=100)
    json_path = Path(write_json_report(result, str(tmp_path)))
    html_path = Path(write_html_report(result, str(tmp_path)))
    assert json.loads(json_path.read_text(encoding="utf-8"))["axis"] == "X"
    assert "Comparaison de sections Automotive" in html_path.read_text(encoding="utf-8")


def test_html_report_escapes_object_labels(doc, tmp_path):
    a, b = _box(doc, "A"), _box(doc, "B")
    a.Label = "<script>alert(1)</script>"
    _comparison, _x, _y, result = build_section_comparison(doc, a, b, "X", 50, samples=50)
    content = Path(write_html_report(result, str(tmp_path))).read_text(encoding="utf-8")
    assert "<script>alert" not in content and "&lt;script&gt;" in content


def test_command_api_exposes_step19_commands(doc):
    names = {tool["name"] for tool in CommandAPI(doc).list_tools()}
    assert {"AUTO_ExtractSection", "AUTO_CompareSections",
            "AUTO_DescribeSectionComparison",
            "AUTO_ExportSectionComparisonReport",
            "AUTO_ValidateRoofSectionContract",
            "AUTO_ValidateSideMasterContract",
            "AUTO_GenerateSideMasterSurface",
            "AUTO_ValidateSemanticSplitContract"}.issubset(names)


def test_command_api_compare_describe_and_export(doc, tmp_path):
    a, b = _box(doc, "A"), _box(doc, "B", 100, 70, 50)
    api = CommandAPI(doc)
    created = api.run_command("AUTO_CompareSections",
        {"axis": "X", "position": 50, "plane_size": 500, "samples": 100},
        targets=[a.Name, b.Name])
    assert created.ok and len(created.created_objects) == 3
    comparison = next(obj for obj in doc.Objects
                      if getattr(obj, "AutomotiveType", "") == "SectionComparison")
    described = api.run_command("AUTO_DescribeSectionComparison", targets=[comparison.Name])
    assert described.ok and json.loads(described.message)["axis"] == "X"
    exported = api.run_command("AUTO_ExportSectionComparisonReport",
        {"format": "both", "directory": str(tmp_path)}, targets=[comparison.Name])
    paths = json.loads(exported.message)
    assert exported.ok and Path(paths["json"]).is_file() and Path(paths["html"]).is_file()


def test_dry_run_and_validation_never_modify_document(doc):
    a, b = _box(doc, "A"), _box(doc, "B")
    before = [obj.Name for obj in doc.Objects]
    report = CommandAPI(doc).run_command("AUTO_CompareSections",
        {"axis": "Y", "position": 40, "plane_size": 500, "samples": 100},
        targets=[a.Name, b.Name], dry_run=True)
    assert report.ok and [obj.Name for obj in doc.Objects] == before
    bad = CommandAPI(doc).run_command("AUTO_CompareSections",
        {"axis": "Q", "position": 0, "plane_size": 500, "samples": 100},
        targets=[a.Name, b.Name])
    assert not bad.ok and [obj.Name for obj in doc.Objects] == before


def test_comparison_transaction_is_undoable_and_persists_on_reload(doc, tmp_path):
    a, b = _box(doc, "A"), _box(doc, "B", 100, 70, 50)
    report = CommandAPI(doc).run_command("AUTO_CompareSections",
        {"axis": "X", "position": 50, "plane_size": 500, "samples": 100},
        targets=[a.Name, b.Name])
    assert report.ok
    comparison_name = next(obj.Name for obj in doc.Objects
                           if getattr(obj, "AutomotiveType", "") == "SectionComparison")
    doc.undo(); assert doc.getObject(comparison_name) is None
    doc.redo(); assert doc.getObject(comparison_name) is not None
    path = tmp_path / "sections.FCStd"; doc.saveCopy(str(path))
    reopened = App.openDocument(str(path))
    try:
        restored = reopened.getObject(comparison_name)
        assert result_from_comparison_object(restored).axis == "X"
    finally: App.closeDocument(reopened.Name)


def test_section_core_has_no_gui_or_network_imports():
    paths = [ROOT / "Automotive/core/geometry/section_extractor.py",
             ROOT / "Automotive/core/geometry/section_metrics.py",
             ROOT / "Automotive/core/geometry/section_compare.py",
             ROOT / "Automotive/core/geometry/section_vdl_validation.py",
             ROOT / "Automotive/core/geometry/side_master_vdl_validation.py",
             ROOT / "Automotive/core/geometry/side_master_surface.py",
             ROOT / "Automotive/section_comparison_api.py"]
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imports = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import): imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module: imports.append(node.module)
        assert not {"FreeCADGui", "requests", "urllib", "socket"}.intersection(imports)
