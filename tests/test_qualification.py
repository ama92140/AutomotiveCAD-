# -*- coding: utf-8 -*-
from __future__ import annotations
import json,sys
from pathlib import Path
import pytest
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from scripts.qualification import build_evidence,collect_markers,parse_test_summary,validate_manual_attestation
from scripts.release_candidate import evaluate_readiness,load_policy
POLICY=load_policy(ROOT)
def attestation():return {"reviewer":"Ama QA","reviewed_utc":"2026-07-12T10:00:00Z",
    "checks":{name:True for name in POLICY["required_manual_checks"]},"notes":"Vérifié sur Windows"}
def logs():return ["\n".join(POLICY["required_markers"])]
def test_parse_standard_summary():assert parse_test_summary("559 passed, 2 skipped in 30s")=={"passed_tests":559,"skipped_tests":2}
def test_parse_summary_without_skips():assert parse_test_summary("559 passed in 30s")["skipped_tests"]==0
def test_parse_uses_last_summary():assert parse_test_summary("1 passed\n559 passed, 2 skipped")["passed_tests"]==559
def test_parse_rejects_missing_summary():
    with pytest.raises(ValueError,match="introuvable"):parse_test_summary("FAILED")
def test_marker_collection_is_policy_ordered():assert collect_markers(logs(),POLICY)==POLICY["required_markers"]
def test_marker_collection_reports_only_present():assert collect_markers(["RELEASE_SMOKE_OK"],POLICY)==["RELEASE_SMOKE_OK"]
def test_markers_can_span_multiple_logs():
    parts=[[m] for m in POLICY["required_markers"]];assert collect_markers([x[0] for x in parts],POLICY)==POLICY["required_markers"]
def test_attestation_requires_exact_schema():
    data=attestation();data["extra"]=1
    with pytest.raises(ValueError,match="invalide"):validate_manual_attestation(data,POLICY)
def test_attestation_requires_named_reviewer():
    data=attestation();data["reviewer"]=""
    with pytest.raises(ValueError,match="Relecteur"):validate_manual_attestation(data,POLICY)
def test_attestation_requires_utc():
    data=attestation();data["reviewed_utc"]="2026-07-12"
    with pytest.raises(ValueError,match="UTC"):validate_manual_attestation(data,POLICY)
def test_attestation_rejects_unknown_check():
    data=attestation();data["checks"]["magic"]=True
    with pytest.raises(ValueError,match="inconnus"):validate_manual_attestation(data,POLICY)
def test_false_manual_check_is_valid_attestation_but_blocks_readiness():
    data=attestation();data["checks"]["undo_redo"]=False;validate_manual_attestation(data,POLICY)
    evidence=build_evidence("559 passed, 2 skipped",logs(),data,policy=POLICY)
    assert evaluate_readiness(evidence,POLICY)["status"]=="BLOCKED"
def test_build_evidence_copies_test_counts():
    evidence=build_evidence("559 passed, 2 skipped",logs(),attestation(),policy=POLICY)
    assert evidence["passed_tests"]==559 and evidence["skipped_tests"]==2
def test_build_evidence_copies_reviewer_and_notes():
    evidence=build_evidence("559 passed, 2 skipped",logs(),attestation(),policy=POLICY)
    assert evidence["reviewer"]=="Ama QA" and evidence["notes"]
def test_complete_collected_evidence_is_ready():
    evidence=build_evidence("559 passed, 2 skipped",logs(),attestation(),policy=POLICY)
    assert evaluate_readiness(evidence,POLICY)["status"]=="READY_FOR_RC"
def test_missing_smoke_log_blocks_readiness():
    evidence=build_evidence("559 passed, 2 skipped",[],attestation(),policy=POLICY)
    assert evaluate_readiness(evidence,POLICY)["status"]=="BLOCKED"
def test_failed_installed_copy_blocks_readiness():
    evidence=build_evidence("559 passed, 2 skipped",logs(),attestation(),installed_copy_validated=False,policy=POLICY)
    assert evaluate_readiness(evidence,POLICY)["status"]=="BLOCKED"
def test_dirty_source_blocks_readiness():
    evidence=build_evidence("559 passed, 2 skipped",logs(),attestation(),source_clean=False,policy=POLICY)
    assert evaluate_readiness(evidence,POLICY)["status"]=="BLOCKED"
def test_evidence_is_json_serializable():json.dumps(build_evidence("559 passed, 2 skipped",logs(),attestation(),policy=POLICY))
def test_template_contains_all_manual_checks():
    template=json.loads((ROOT/"release/manual-attestation.template.json").read_text(encoding="utf-8"))
    assert set(template["checks"])==set(POLICY["required_manual_checks"])
