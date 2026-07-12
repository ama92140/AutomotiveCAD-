# -*- coding: utf-8 -*-
"""SBOM et verdict de readiness d'une release candidate (étape 31)."""
from __future__ import annotations
import argparse,hashlib,json,sys,uuid
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from scripts.release_bundle import collect_runtime_files,load_release_config,verify_release_bundle
def _utc():return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00","Z")
def load_policy(root=ROOT):
    data=json.loads((Path(root)/"release/readiness.json").read_text(encoding="utf-8"))
    required={"schema","target_version","minimum_passed_tests","maximum_skipped_tests","required_markers","required_manual_checks"}
    if set(data)!=required or data["schema"]!="freecad-automotive-readiness-v1":raise ValueError("Politique readiness invalide")
    if len(data["required_markers"])!=len(set(data["required_markers"])):raise ValueError("Marqueur readiness dupliqué")
    return data
def build_sbom(root=ROOT):
    root=Path(root);cfg=load_release_config(root);components=[]
    for path,arcname in collect_runtime_files(root,cfg):
        data=path.read_bytes();components.append({"type":"file","name":arcname,"size":len(data),"sha256":hashlib.sha256(data).hexdigest()})
    return {"bomFormat":"CycloneDX","specVersion":"1.5","serialNumber":"urn:uuid:%s"%uuid.uuid4(),"version":1,
        "metadata":{"timestamp":_utc(),"component":{"type":"application","name":"freecad-automotive","version":cfg["version"]}},
        "components":components}
def evaluate_readiness(evidence,policy=None):
    policy=policy or load_policy();issues=[]
    if not isinstance(evidence,dict):raise ValueError("Preuves readiness invalides")
    passed=int(evidence.get("passed_tests",0));skipped=int(evidence.get("skipped_tests",999999))
    if passed<policy["minimum_passed_tests"]:issues.append("Tests réussis insuffisants : %d/%d"%(passed,policy["minimum_passed_tests"]))
    if skipped>policy["maximum_skipped_tests"]:issues.append("Trop de tests ignorés : %d"%skipped)
    markers=set(evidence.get("markers",[]));missing=[m for m in policy["required_markers"] if m not in markers]
    if missing:issues.append("Marqueurs manquants : %s"%", ".join(missing))
    manual=evidence.get("manual_checks",{})
    missing_manual=[name for name in policy["required_manual_checks"] if manual.get(name) is not True]
    if missing_manual:issues.append("Contrôles manuels manquants : %s"%", ".join(missing_manual))
    if not str(evidence.get("reviewer","")).strip():issues.append("Relecteur humain non renseigné")
    for key,label in (("bundle_verified","Bundle non vérifié"),("installed_copy_validated","Copie installée non validée"),("source_clean","Arbre source non propre")):
        if evidence.get(key) is not True:issues.append(label)
    return {"schema":"freecad-automotive-readiness-report-v1","status":"READY_FOR_RC" if not issues else "BLOCKED",
        "target_version":policy["target_version"],"issues":issues,"evidence":evidence,"evaluated_utc":_utc(),
        "disclaimer":"READY_FOR_RC autorise une revue de release candidate, pas la publication automatique de v1.0.0."}
def build_candidate_report(bundle,evidence,root=ROOT):
    manifest=verify_release_bundle(bundle);report=evaluate_readiness(evidence);report["bundle"]={"version":manifest["version"],
        "source_commit":manifest.get("source_commit"),"source_dirty":manifest.get("source_dirty"),"files":len(manifest["files"])}
    if manifest.get("source_dirty") is not False:
        report["issues"].append("Manifest bundle issu d'un arbre modifié");report["status"]="BLOCKED"
    report["sbom"]=build_sbom(root);return report
def main(argv=None):
    parser=argparse.ArgumentParser(description="Évalue la readiness d'une release candidate")
    parser.add_argument("bundle");parser.add_argument("evidence");parser.add_argument("--output",required=True);args=parser.parse_args(argv)
    try:
        evidence=json.loads(Path(args.evidence).read_text(encoding="utf-8"));report=build_candidate_report(args.bundle,evidence)
        Path(args.output).write_text(json.dumps(report,indent=2,sort_keys=True,ensure_ascii=False)+"\n",encoding="utf-8")
    except Exception as exc:print("RELEASE_CANDIDATE_ERROR: %s"%exc,file=sys.stderr);return 1
    print("RELEASE_CANDIDATE_%s: %s"%(report["status"],args.output));return 0 if report["status"]=="READY_FOR_RC" else 2
if __name__=="__main__":raise SystemExit(main())
