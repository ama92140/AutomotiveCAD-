# -*- coding: utf-8 -*-
from __future__ import annotations
import copy,json,sys
from pathlib import Path
import pytest
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from scripts.release_candidate import build_sbom,evaluate_readiness,load_policy
POLICY=load_policy(ROOT)
def evidence():return {"passed_tests":559,"skipped_tests":2,"markers":list(POLICY["required_markers"]),
    "manual_checks":{name:True for name in POLICY["required_manual_checks"]},"reviewer":"QA",
    "bundle_verified":True,"installed_copy_validated":True,"source_clean":True}
def test_policy_schema():assert POLICY["schema"]=="freecad-automotive-readiness-v1"
def test_target_is_v1_without_changing_current_version():
    assert POLICY["target_version"]=="1.0.0" and json.loads((ROOT/"release/release.json").read_text())["version"]=="0.1.0"
def test_policy_requires_current_test_total():assert POLICY["minimum_passed_tests"]==559
def test_markers_are_unique():assert len(POLICY["required_markers"])==len(set(POLICY["required_markers"]))
def test_complete_evidence_is_ready():assert evaluate_readiness(evidence(),POLICY)["status"]=="READY_FOR_RC"
def test_test_shortfall_blocks():
    e=evidence();e["passed_tests"]=558;assert evaluate_readiness(e,POLICY)["status"]=="BLOCKED"
def test_extra_skip_blocks():
    e=evidence();e["skipped_tests"]=3;assert "ignorés" in evaluate_readiness(e,POLICY)["issues"][0]
def test_each_missing_marker_blocks():
    for marker in POLICY["required_markers"]:
        e=evidence();e["markers"].remove(marker);assert marker in evaluate_readiness(e,POLICY)["issues"][0]
def test_unverified_bundle_blocks():
    e=evidence();e["bundle_verified"]=False;assert "Bundle" in evaluate_readiness(e,POLICY)["issues"][0]
def test_unvalidated_install_blocks():
    e=evidence();e["installed_copy_validated"]=False;assert "Copie" in evaluate_readiness(e,POLICY)["issues"][0]
def test_dirty_source_blocks():
    e=evidence();e["source_clean"]=False;assert "source" in evaluate_readiness(e,POLICY)["issues"][0]
def test_report_never_claims_final_publication():assert "pas la publication" in evaluate_readiness(evidence(),POLICY)["disclaimer"]
def test_sbom_uses_cyclonedx_shape():
    sbom=build_sbom(ROOT);assert sbom["bomFormat"]=="CycloneDX" and sbom["specVersion"]=="1.5"
def test_sbom_lists_runtime_files_with_hashes():
    files=build_sbom(ROOT)["components"];assert len(files)>100 and all(len(f["sha256"])==64 for f in files)
def test_sbom_contains_three_runtime_components():
    names={f["name"].split("/")[1] for f in build_sbom(ROOT)["components"] if f["name"].startswith("Mod/")}
    assert names=={"Automotive","AutomotiveCore","AdvancedSurface"}
def test_sbom_excludes_tests_docs_and_secrets():
    names=[f["name"] for f in build_sbom(ROOT)["components"]]
    assert not any("/tests/" in n or "/docs/" in n or ".env" in n for n in names)
def test_empty_evidence_is_blocked():assert evaluate_readiness({},POLICY)["status"]=="BLOCKED"
def test_bad_evidence_type_is_rejected():
    with pytest.raises(ValueError):evaluate_readiness([],POLICY)
def test_readiness_report_is_json_serializable():json.dumps(evaluate_readiness(evidence(),POLICY))
def test_sbom_serial_is_uuid_urn():assert build_sbom(ROOT)["serialNumber"].startswith("urn:uuid:")
