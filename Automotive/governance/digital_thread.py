# -*- coding: utf-8 -*-
"""Baselines, changements et porte de diffusion locale (étape 24)."""
from __future__ import annotations
import hashlib,json,uuid
from datetime import datetime,timezone

GOVERNANCE_TYPES={"EngineeringBaseline","EngineeringChangeRequest","ReleaseGate",
                  "PDMRepository","PDMItem","PDMMilestone","RequirementSet",
                  "Requirement","RequirementTraceLink","HomologationCase"}
ECR_TRANSITIONS={"DRAFT":{"SUBMITTED"},"SUBMITTED":{"APPROVED","REJECTED"},
                 "APPROVED":{"IMPLEMENTED"},"REJECTED":set(),"IMPLEMENTED":set()}
_UNSUPPORTED=object()

def _utc():return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00","Z")
def _add(obj,ptype,name,group,doc):
    if name not in obj.PropertiesList:obj.addProperty(ptype,name,group,doc)
def _type(obj):return str(getattr(obj,"AutomotiveType",""))
def _jsonable(value):
    if value is None or isinstance(value,(bool,int,float,str)):return value
    if hasattr(value,"Value") and isinstance(value.Value,(int,float)):return float(value.Value)
    if hasattr(value,"x") and hasattr(value,"y") and hasattr(value,"z"):return [value.x,value.y,value.z]
    if hasattr(value,"Base") and hasattr(value,"Rotation"):
        rotation=value.Rotation
        quaternion=getattr(rotation,"Q",None)
        if quaternion is None:return _UNSUPPORTED
        return {"base":_jsonable(value.Base),"quaternion":[float(v) for v in quaternion]}
    if hasattr(value,"Name") and hasattr(value,"Document"):return value.Name
    if isinstance(value,(list,tuple)):
        converted=[_jsonable(v) for v in value]
        return _UNSUPPORTED if any(v is _UNSUPPORTED for v in converted) else converted
    if isinstance(value,dict):
        converted={str(k):_jsonable(v) for k,v in value.items()}
        return _UNSUPPORTED if any(v is _UNSUPPORTED for v in converted.values()) else converted
    # Material, PropertyMap et autres wrappers C++ peuvent inclure une identité
    # Python instable dans str()/repr(). Les ignorer évite les fausses dérives.
    return _UNSUPPORTED
def artifact_objects(doc):
    return [o for o in doc.Objects if _type(o) not in GOVERNANCE_TYPES]
def object_record(obj):
    props={}
    for name in sorted(getattr(obj,"PropertiesList",[])):
        if name in {"Shape","Mesh","Proxy","ExpressionEngine"}:continue
        try:
            value=_jsonable(getattr(obj,name))
            if value is not _UNSUPPORTED:props[name]=value
        except Exception:pass
    shape=getattr(obj,"Shape",None)
    if shape is not None:
        try:props["_geometry"]={"valid":bool(shape.isValid()),"solids":len(shape.Solids),
            "faces":len(shape.Faces),"edges":len(shape.Edges),"volume":round(float(shape.Volume),6)}
        except Exception:pass
    return {"name":obj.Name,"type_id":obj.TypeId,"automotive_type":_type(obj),"properties":props}
def document_snapshot(doc):
    records=[object_record(o) for o in artifact_objects(doc)]
    records.sort(key=lambda r:r["name"]);raw=json.dumps(records,sort_keys=True,separators=(",",":"),ensure_ascii=False)
    return records,hashlib.sha256(raw.encode("utf-8")).hexdigest()

def make_baseline(doc,name="EngineeringBaseline",revision="A",description="",source_commit=""):
    records,digest=document_snapshot(doc);obj=doc.addObject("App::FeaturePython",name)
    for ptype,prop in (("App::PropertyString","AutomotiveType"),("App::PropertyString","BaselineUUID"),
        ("App::PropertyString","Revision"),("App::PropertyString","Description"),
        ("App::PropertyString","SourceCommit"),("App::PropertyString","SnapshotJSON"),
        ("App::PropertyString","SnapshotSHA256"),("App::PropertyStringList","ArtifactNames"),
        ("App::PropertyString","MaturityStatus"),("App::PropertyString","CreatedUTC"),
        ("App::PropertyString","ReleasedUTC"),("App::PropertyString","ReleaseReportJSON")):
        _add(obj,ptype,prop,"Baseline",prop)
    obj.AutomotiveType="EngineeringBaseline";obj.BaselineUUID=uuid.uuid4().hex;obj.Revision=revision
    obj.Description=description;obj.SourceCommit=source_commit;obj.SnapshotJSON=json.dumps(records,sort_keys=True,ensure_ascii=False)
    obj.SnapshotSHA256=digest;obj.ArtifactNames=[r["name"] for r in records];obj.MaturityStatus="WORKING"
    obj.CreatedUTC=_utc();obj.ReleasedUTC="";obj.ReleaseReportJSON="";obj.Label="Baseline %s"%revision
    return obj
def compare_baseline(doc,baseline):
    try:old={r["name"]:r for r in json.loads(str(baseline.SnapshotJSON))}
    except Exception as exc:raise ValueError("Snapshot baseline corrompu") from exc
    current_records,digest=document_snapshot(doc);current={r["name"]:r for r in current_records}
    # La baseline elle-même et autres objets de gouvernance sont déjà exclus.
    added=sorted(set(current)-set(old));deleted=sorted(set(old)-set(current))
    modified=sorted(name for name in set(old)&set(current) if old[name]!=current[name])
    return {"clean":not(added or deleted or modified),"added":added,"deleted":deleted,
            "modified":modified,"baseline_sha256":baseline.SnapshotSHA256,"current_sha256":digest}

def make_change_request(doc,title,rationale,severity="MEDIUM",affected=None):
    if severity not in ("LOW","MEDIUM","HIGH","CRITICAL"):raise ValueError("Sévérité inconnue")
    obj=doc.addObject("App::FeaturePython","EngineeringChangeRequest")
    for ptype,prop in (("App::PropertyString","AutomotiveType"),("App::PropertyString","ECRUUID"),
        ("App::PropertyString","Title"),("App::PropertyString","Rationale"),
        ("App::PropertyString","Severity"),("App::PropertyString","ChangeStatus"),
        ("App::PropertyLinkList","AffectedObjects"),("App::PropertyString","Decision"),
        ("App::PropertyString","CreatedUTC"),("App::PropertyString","UpdatedUTC")):
        _add(obj,ptype,prop,"Change",prop)
    obj.AutomotiveType="EngineeringChangeRequest";obj.ECRUUID=uuid.uuid4().hex;obj.Title=title
    obj.Rationale=rationale;obj.Severity=severity;obj.ChangeStatus="DRAFT";obj.AffectedObjects=list(affected or [])
    obj.Decision="";obj.CreatedUTC=_utc();obj.UpdatedUTC=obj.CreatedUTC;obj.Label="ECR — %s"%title;return obj
def transition_change(ecr,new_status,decision=""):
    current=str(ecr.ChangeStatus)
    if new_status not in ECR_TRANSITIONS.get(current,set()):raise ValueError("Transition ECR interdite : %s -> %s"%(current,new_status))
    if new_status in ("APPROVED","REJECTED") and not decision.strip():raise ValueError("Décision obligatoire")
    ecr.ChangeStatus=new_status
    if decision.strip():ecr.Decision=decision
    ecr.UpdatedUTC=_utc();return ecr

def evaluate_release_gate(doc,baseline):
    issues=[];warnings=[];drift=compare_baseline(doc,baseline)
    if not drift["clean"]:issues.append("Dérive depuis la baseline")
    if any(_type(obj)=="DocumentInfo" for obj in doc.Objects):
        try:
            from document_lifecycle import audit_document_health
            health=audit_document_health(doc)
            if health["status"]!="HEALTHY":issues.append("Document non sain : %s"%health["status"])
        except Exception as exc:warnings.append("Audit document impossible : %s"%exc)
    for obj in doc.Objects:
        typ=_type(obj)
        if typ=="EngineeringChangeRequest" and obj.ChangeStatus in ("DRAFT","SUBMITTED","APPROVED"):
            issues.append("ECR non clôturée : %s"%obj.Name)
        elif typ=="SectionValidation" and obj.ValidationStatus in ("FAIL","INCOMPLETE"):
            issues.append("Validation section bloquante : %s"%obj.Name)
        elif typ=="SurfaceQualityReport" and obj.QualityStatus!="PASS":
            issues.append("Qualité surface bloquante : %s"%obj.Name)
        elif typ=="GeometryRegressionReport" and obj.RegressionStatus=="FAIL":
            issues.append("Régression géométrique bloquante : %s"%obj.Name)
        elif typ=="GeometryRegressionSuite" and obj.SuiteStatus=="FAIL":
            issues.append("Suite de régression géométrique bloquante : %s"%obj.Name)
        elif typ=="HomologationCase" and obj.ComplianceStatus!="PASS":
            issues.append("Dossier d'homologation incomplet : %s"%obj.Name)
        elif typ=="SimulationStudy":
            try:
                from simulation.federation import audit_study
                if audit_study(obj)["status"]!="READY":issues.append("Fédération non prête : %s"%obj.Name)
            except Exception as exc:warnings.append("Audit simulation impossible : %s"%exc)
        elif typ=="Assembly":
            try:
                from features.assembly import audit_assembly
                if audit_assembly(obj)["status"]!="HEALTHY":issues.append("Assemblage invalide : %s"%obj.Name)
            except Exception as exc:warnings.append("Audit assemblage impossible : %s"%exc)
        if "SourceSHA256" in getattr(obj,"PropertiesList",[]):
            try:
                from core.io.cad_import import audit_imported_object
                if not audit_imported_object(obj)["valid"]:issues.append("Import invalide : %s"%obj.Name)
            except Exception as exc:warnings.append("Audit import impossible : %s"%exc)
    return {"status":"BLOCKED" if issues else "READY","issues":issues,"warnings":warnings,
            "drift":drift,"baseline_uuid":baseline.BaselineUUID,"evaluated_utc":_utc(),
            "techdraw_required":False,"step22_deferred":True}
def release_baseline(doc,baseline):
    if baseline.MaturityStatus=="RELEASED":raise ValueError("Baseline déjà diffusée")
    report=evaluate_release_gate(doc,baseline)
    if report["status"]!="READY":raise ValueError("Diffusion bloquée : %s"%"; ".join(report["issues"]))
    baseline.MaturityStatus="RELEASED";baseline.ReleasedUTC=_utc()
    baseline.ReleaseReportJSON=json.dumps(report,sort_keys=True,ensure_ascii=False);return baseline,report
