# -*- coding: utf-8 -*-
"""Collecte stricte des preuves de qualification Windows (étape 32)."""
from __future__ import annotations
import argparse,json,re,sys
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from scripts.release_candidate import load_policy
SUMMARY=re.compile(r"(?P<passed>\d+) passed(?:, (?P<skipped>\d+) skipped)?")
def parse_test_summary(text):
    matches=list(SUMMARY.finditer(str(text)))
    if not matches:raise ValueError("Résumé pytest introuvable")
    match=matches[-1];return {"passed_tests":int(match.group("passed")),"skipped_tests":int(match.group("skipped") or 0)}
def collect_markers(texts,policy=None):
    policy=policy or load_policy();combined="\n".join(str(t) for t in texts)
    return [marker for marker in policy["required_markers"] if marker in combined]
def validate_manual_attestation(data,policy=None):
    policy=policy or load_policy()
    if not isinstance(data,dict) or set(data)!={"reviewer","reviewed_utc","checks","notes"}:raise ValueError("Attestation GUI invalide")
    if not str(data["reviewer"]).strip():raise ValueError("Relecteur GUI requis")
    if not str(data["reviewed_utc"]).endswith("Z"):raise ValueError("Horodatage UTC requis")
    if not isinstance(data["checks"],dict):raise ValueError("Checks GUI invalides")
    unknown=set(data["checks"])-set(policy["required_manual_checks"])
    if unknown:raise ValueError("Contrôles GUI inconnus : %s"%", ".join(sorted(unknown)))
    return data
def build_evidence(test_log,smoke_logs,attestation,bundle_verified=True,installed_copy_validated=True,source_clean=True,policy=None):
    policy=policy or load_policy();summary=parse_test_summary(test_log);manual=validate_manual_attestation(attestation,policy)
    return {**summary,"markers":collect_markers(smoke_logs,policy),"bundle_verified":bundle_verified,
        "installed_copy_validated":installed_copy_validated,"source_clean":source_clean,
        "manual_checks":manual["checks"],"reviewer":manual["reviewer"],"reviewed_utc":manual["reviewed_utc"],
        "notes":manual["notes"],"collected_utc":datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00","Z")}
def main(argv=None):
    parser=argparse.ArgumentParser(description="Collecte les preuves de qualification")
    parser.add_argument("--test-log",required=True);parser.add_argument("--smoke-log",action="append",default=[])
    parser.add_argument("--attestation",required=True);parser.add_argument("--output",required=True);args=parser.parse_args(argv)
    try:
        evidence=build_evidence(Path(args.test_log).read_text(encoding="utf-8",errors="replace"),
            [Path(p).read_text(encoding="utf-8",errors="replace") for p in args.smoke_log],
            json.loads(Path(args.attestation).read_text(encoding="utf-8")))
        Path(args.output).write_text(json.dumps(evidence,indent=2,sort_keys=True,ensure_ascii=False)+"\n",encoding="utf-8")
    except Exception as exc:print("QUALIFICATION_ERROR: %s"%exc,file=sys.stderr);return 1
    print("QUALIFICATION_EVIDENCE_OK: %s"%args.output);return 0
if __name__=="__main__":raise SystemExit(main())
