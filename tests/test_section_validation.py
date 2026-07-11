# -*- coding: utf-8 -*-
"""Étape 20 : règles métier sourcées et verdicts de sections."""
from __future__ import annotations
import ast, json, sys, uuid
from pathlib import Path

import pytest
App = pytest.importorskip("FreeCAD")
Part = pytest.importorskip("Part")
ROOT = Path(__file__).resolve().parents[1]
for extra in (ROOT, ROOT / "Automotive", ROOT / "AutomotiveCore"):
    if str(extra) not in sys.path: sys.path.insert(0, str(extra))

import automotive_api  # noqa: F401
from automotive_core.command_api import CommandAPI
from core.geometry.section_compare import build_section_comparison
from core.geometry.section_validation import (
    DISCLAIMER, ZONES, build_section_validation, evaluate_section_rules, make_section_rule_set,
    parse_rules, result_from_validation_object, validate_rule_document,
    write_validation_html, write_validation_json,
)

pytestmark = pytest.mark.freecad


@pytest.fixture
def doc():
    value = App.newDocument("SectionRules_%s" % uuid.uuid4().hex[:8]); value.UndoMode = 1
    yield value
    try: App.closeDocument(value.Name)
    except Exception: pass


def _rules(metric="distances.max", low=0, high=20, margin=5, zone="Bavolet"):
    return {"schema": "automotive-section-rules-v1", "zones": {zone: {
        "metrics": {metric: {"min": low, "max": high,
                              "warning_margin": margin, "unit": "mm"}}}}}


def _comparison_data(value=10):
    return {"metrics_internal": {}, "metrics_competitor": {}, "deltas": {},
            "distances": {"mean": value / 2, "rms": value * 0.75, "max": value}}


def _comparison(doc):
    a = doc.addObject("Part::Feature", "Internal"); a.Shape = Part.makeBox(100, 80, 60)
    b = doc.addObject("Part::Feature", "Reference"); b.Shape = Part.makeBox(100, 70, 50)
    return build_section_comparison(doc, a, b, "X", 50, 500, 100)[0]


def test_zone_catalog_matches_architecture_laterale():
    assert len(ZONES) == 11
    assert {"Bavolet", "PiedA_P1", "PiedB_P1", "ZoneHaute",
            "PorteAvant", "PorteArriere"}.issubset(ZONES)


def test_valid_rule_document_roundtrip():
    data = _rules()
    assert validate_rule_document(data) is data
    assert parse_rules(json.dumps(data))["zones"]["Bavolet"]


def test_rule_schema_and_unknown_zone_are_rejected():
    with pytest.raises(ValueError, match="Schéma"):
        validate_rule_document({"zones": {}})
    with pytest.raises(ValueError, match="Zone inconnue"):
        validate_rule_document(_rules(zone="ChassisMagique"))


def test_unknown_metric_is_rejected():
    with pytest.raises(ValueError, match="Métrique"):
        validate_rule_document(_rules(metric="secret.value"))


def test_inverted_bounds_and_negative_margin_are_rejected():
    with pytest.raises(ValueError, match="min supérieur"):
        validate_rule_document(_rules(low=20, high=10))
    with pytest.raises(ValueError, match="positif"):
        validate_rule_document(_rules(margin=-1))


def test_pass_verdict():
    result = evaluate_section_rules(_comparison_data(10), _rules(), "Bavolet")
    assert result["status"] == "PASS" and result["summary"] == {"pass": 1, "warn": 0, "fail": 0}


def test_warn_verdict_near_limit():
    result = evaluate_section_rules(_comparison_data(18), _rules(), "Bavolet")
    assert result["status"] == "WARN" and result["checks"][0]["status"] == "WARN"


def test_fail_verdict_outside_limit():
    result = evaluate_section_rules(_comparison_data(25), _rules(), "Bavolet")
    assert result["status"] == "FAIL" and result["summary"]["fail"] == 1


def test_missing_zone_is_incomplete_not_pass():
    result = evaluate_section_rules(_comparison_data(), _rules(zone="PiedA_P1"), "Bavolet")
    assert result["status"] == "INCOMPLETE" and result["missing_data"]


def test_missing_metric_is_incomplete():
    result = evaluate_section_rules({}, _rules(), "Bavolet")
    assert result["status"] == "INCOMPLETE" and result["missing_data"] == ["distances.max"]


def test_rule_set_requires_explicit_source(doc):
    with pytest.raises(ValueError, match="source"):
        make_section_rule_set(doc, "Rules", "Rules", "", "1", _rules())


def test_rule_set_persists_version_source_and_disclaimer(doc):
    rules = make_section_rule_set(doc, "Rules", "Règles", "STD-INT-42", "3", _rules())
    assert rules.AutomotiveType == "SectionRuleSet" and len(rules.RuleSetUUID) == 32
    assert rules.RuleSource == "STD-INT-42" and rules.RuleSetVersion == "3"
    assert "aucune conformité" in rules.Disclaimer


def test_build_validation_links_inputs_and_persists_result(doc):
    comparison = _comparison(doc)
    rules = make_section_rule_set(doc, "Rules", "Rules", "TEST-SOURCE", "1", _rules(high=100))
    obj, result = build_section_validation(doc, comparison, rules, "Bavolet")
    assert obj.Comparison is comparison and obj.RuleSet is rules
    assert obj.ValidationStatus == result["status"]
    assert result_from_validation_object(obj) == result


def test_result_records_rule_traceability_and_disclaimer(doc):
    comparison = _comparison(doc)
    rules = make_section_rule_set(doc, "Rules", "Rules", "INTERNAL-2026", "A", _rules(high=100))
    _obj, result = build_section_validation(doc, comparison, rules, "Bavolet")
    assert result["rule_set_uuid"] == rules.RuleSetUUID
    assert result["rule_source"] == "INTERNAL-2026" and result["disclaimer"] == DISCLAIMER


def test_json_and_html_validation_reports(doc, tmp_path):
    comparison = _comparison(doc)
    rules = make_section_rule_set(doc, "Rules", "Rules", "SOURCE<&>", "1", _rules(high=100))
    _obj, result = build_section_validation(doc, comparison, rules, "Bavolet")
    json_path = Path(write_validation_json(result, str(tmp_path)))
    html_path = Path(write_validation_html(result, str(tmp_path)))
    assert json.loads(json_path.read_text(encoding="utf-8"))["zone"] == "Bavolet"
    content = html_path.read_text(encoding="utf-8")
    assert "Validation métier de section" in content and "SOURCE&lt;&amp;&gt;" in content


def test_command_api_exposes_step20_commands(doc):
    names = {tool["name"] for tool in CommandAPI(doc).list_tools()}
    assert {"AUTO_ListSectionZones", "AUTO_CreateSectionRuleSet",
            "AUTO_ValidateSectionAgainstRules", "AUTO_DescribeSectionValidation",
            "AUTO_ExportSectionValidationReport"}.issubset(names)


def test_command_api_lists_zones_without_modification(doc):
    before = list(doc.Objects)
    report = CommandAPI(doc).run_command("AUTO_ListSectionZones")
    assert report.ok and len(json.loads(report.message)["zones"]) == 11
    assert list(doc.Objects) == before


def test_command_api_full_validation_and_export(doc, tmp_path):
    comparison = _comparison(doc); api = CommandAPI(doc)
    raw = json.dumps(_rules(high=100))
    created = api.run_command("AUTO_CreateSectionRuleSet", {"name": "RulesAPI",
        "label": "Rules", "source": "TEST-API", "version": "1", "rules_json": raw})
    assert created.ok
    validated = api.run_command("AUTO_ValidateSectionAgainstRules", {"zone": "Bavolet"},
        targets=[comparison.Name, "RulesAPI"])
    assert validated.ok
    obj = next(o for o in doc.Objects if getattr(o, "AutomotiveType", "") == "SectionValidation")
    described = api.run_command("AUTO_DescribeSectionValidation", targets=[obj.Name])
    assert described.ok and json.loads(described.message)["rule_source"] == "TEST-API"
    exported = api.run_command("AUTO_ExportSectionValidationReport",
        {"format": "both", "directory": str(tmp_path)}, targets=[obj.Name])
    paths = json.loads(exported.message)
    assert exported.ok and Path(paths["json"]).is_file() and Path(paths["html"]).is_file()


def test_validation_is_undoable_and_persists_on_reload(doc, tmp_path):
    comparison = _comparison(doc)
    rules = make_section_rule_set(doc, "Rules", "Rules", "TEST", "1", _rules(high=100))
    result = CommandAPI(doc).run_command("AUTO_ValidateSectionAgainstRules",
        {"zone": "Bavolet"}, targets=[comparison.Name, rules.Name])
    assert result.ok
    name = next(o.Name for o in doc.Objects if getattr(o, "AutomotiveType", "") == "SectionValidation")
    doc.undo(); assert doc.getObject(name) is None
    doc.redo(); assert doc.getObject(name) is not None
    path = tmp_path / "validation.FCStd"; doc.saveCopy(str(path))
    reopened = App.openDocument(str(path))
    try: assert reopened.getObject(name).ValidationStatus in ("PASS", "WARN", "FAIL")
    finally: App.closeDocument(reopened.Name)


def test_validation_core_has_no_gui_network_or_normative_defaults():
    path = ROOT / "Automotive/core/geometry/section_validation.py"
    tree = ast.parse(path.read_text(encoding="utf-8")); imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import): imports.extend(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module: imports.append(node.module)
    assert not {"FreeCADGui", "requests", "urllib", "socket"}.intersection(imports)
    source = path.read_text(encoding="utf-8")
    assert "automotive-section-rules-v1" in source and "aucune conformité" in source
