#!/usr/bin/env python3
from __future__ import annotations
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from scripts.release_candidate import build_sbom,evaluate_readiness,load_policy
def main():
    policy=load_policy(ROOT);evidence={"passed_tests":policy["minimum_passed_tests"],"skipped_tests":policy["maximum_skipped_tests"],
        "markers":policy["required_markers"],"bundle_verified":True,"installed_copy_validated":True,"source_clean":True}
    evidence["manual_checks"]={name:True for name in policy["required_manual_checks"]};evidence["reviewer"]="smoke"
    if evaluate_readiness(evidence,policy)["status"]!="READY_FOR_RC":raise RuntimeError("readiness")
    if len(build_sbom(ROOT)["components"])<100:raise RuntimeError("sbom")
    print("RELEASE_CANDIDATE_SMOKE_OK");return 0
if __name__=="__main__":raise SystemExit(main())
