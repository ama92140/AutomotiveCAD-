# -*- coding: utf-8 -*-
"""Exigences, preuves et dossier d'homologation traçable (étape 29)."""
from __future__ import annotations
import hashlib,json,uuid
from datetime import datetime,timezone

ROLES=("GEOMETRY","CALCULATION","EVIDENCE","REPORT")
STATUSES=("DRAFT","APPROVED","RETIRED")
VERIFICATION_METHODS=("ANALYSIS","TEST","INSPECTION","DEMONSTRATION")
DISCLAIMER=("Dossier interne de traçabilité ; aucun agrément réglementaire ni "
            "certificat d'homologation officiel n'est produit automatiquement.")
def _utc():return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00","Z")
def _add(obj,ptype,name,group,doc):
    if name not in obj.PropertiesList:obj.addProperty(ptype,name,group,doc)
def _objects(owner,property_name):
    values=list(getattr(owner,property_name,[]) or []);result=[]
    for value in values:
        if isinstance(value,str):value=owner.Document.getObject(value)
        if value is not None:result.append(value)
    return result
def make_requirement_set(doc,name="RequirementSet",label="Exigences véhicule",source="",version="1",scope=""):
    if not source.strip():raise ValueError("Source documentaire requise")
    obj=doc.addObject("App::FeaturePython",name)
    for ptype,prop in (("App::PropertyString","AutomotiveType"),("App::PropertyString","RequirementSetUUID"),
        ("App::PropertyString","SourceDocument"),("App::PropertyString","RuleVersion"),("App::PropertyString","Scope"),
        ("App::PropertyStringList","Requirements"),("App::PropertyString","CreatedUTC"),("App::PropertyString","Disclaimer")):
        _add(obj,ptype,prop,"Requirements",prop)
    obj.AutomotiveType="RequirementSet";obj.RequirementSetUUID=uuid.uuid4().hex;obj.SourceDocument=source
    obj.RuleVersion=version;obj.Scope=scope;obj.Requirements=[];obj.CreatedUTC=_utc();obj.Disclaimer=DISCLAIMER;obj.Label=label;return obj
def make_requirement(doc,requirement_set,identifier,title,text,category="REGULATORY",criticality="HIGH",method="ANALYSIS",criterion=""):
    if not identifier.strip() or not title.strip() or not text.strip():raise ValueError("Identifiant, titre et texte requis")
    if method not in VERIFICATION_METHODS:raise ValueError("Méthode de vérification inconnue")
    if any(r.RequirementID==identifier for r in _objects(requirement_set,"Requirements")):raise ValueError("Identifiant d'exigence déjà utilisé")
    obj=doc.addObject("App::FeaturePython","Requirement")
    for ptype,prop in (("App::PropertyString","AutomotiveType"),("App::PropertyString","RequirementUUID"),
        ("App::PropertyString","RequirementID"),("App::PropertyString","Title"),("App::PropertyString","RequirementText"),
        ("App::PropertyString","Category"),("App::PropertyString","Criticality"),("App::PropertyString","VerificationMethod"),
        ("App::PropertyString","AcceptanceCriterion"),("App::PropertyString","RequirementStatus"),
        ("App::PropertyLink","RequirementSet"),("App::PropertyStringList","TraceLinks"),("App::PropertyString","CreatedUTC")):
        _add(obj,ptype,prop,"Requirement",prop)
    obj.AutomotiveType="Requirement";obj.RequirementUUID=uuid.uuid4().hex;obj.RequirementID=identifier;obj.Title=title
    obj.RequirementText=text;obj.Category=category;obj.Criticality=criticality;obj.VerificationMethod=method
    obj.AcceptanceCriterion=criterion;obj.RequirementStatus="DRAFT";obj.RequirementSet=requirement_set;obj.TraceLinks=[]
    obj.CreatedUTC=_utc();obj.Label="%s — %s"%(identifier,title)
    requirement_set.Requirements=list(requirement_set.Requirements)+[obj.Name];return obj
def transition_requirement(requirement,status):
    allowed={"DRAFT":{"APPROVED","RETIRED"},"APPROVED":{"RETIRED"},"RETIRED":set()}
    if status not in STATUSES or status not in allowed.get(requirement.RequirementStatus,set()):raise ValueError("Transition d'exigence interdite")
    if status=="APPROVED" and not requirement.AcceptanceCriterion.strip():raise ValueError("Critère d'acceptation requis")
    requirement.RequirementStatus=status;return requirement
def link_requirement_artifact(doc,requirement,artifact,role,rationale=""):
    role=str(role).upper()
    if role not in ROLES:raise ValueError("Rôle de traçabilité inconnu")
    for link in _objects(requirement,"TraceLinks"):
        if link.Artifact is artifact and link.TraceRole==role:return link
    obj=doc.addObject("App::FeaturePython","RequirementTraceLink")
    for ptype,prop in (("App::PropertyString","AutomotiveType"),("App::PropertyString","TraceUUID"),
        ("App::PropertyLink","Requirement"),("App::PropertyLink","Artifact"),("App::PropertyString","TraceRole"),
        ("App::PropertyString","Rationale"),("App::PropertyString","ArtifactSHA256"),("App::PropertyString","CreatedUTC")):
        _add(obj,ptype,prop,"Traceability",prop)
    from governance.digital_thread import object_record
    raw=json.dumps(object_record(artifact),sort_keys=True,separators=(",",":"),ensure_ascii=False)
    obj.AutomotiveType="RequirementTraceLink";obj.TraceUUID=uuid.uuid4().hex;obj.Requirement=requirement;obj.Artifact=artifact
    obj.TraceRole=role;obj.Rationale=rationale;obj.ArtifactSHA256=hashlib.sha256(raw.encode("utf-8")).hexdigest();obj.CreatedUTC=_utc()
    obj.Label="%s → %s"%(requirement.RequirementID,role)
    requirement.TraceLinks=list(requirement.TraceLinks)+[obj.Name];return obj
def traceability_matrix(requirement_set):
    rows=[];issues=[]
    for req in _objects(requirement_set,"Requirements"):
        links=_objects(req,"TraceLinks")
        roles=sorted({link.TraceRole for link in links if link.Artifact is not None})
        stale=[]
        from governance.digital_thread import object_record
        for link in links:
            if link.Artifact is None:continue
            raw=json.dumps(object_record(link.Artifact),sort_keys=True,separators=(",",":"),ensure_ascii=False)
            if hashlib.sha256(raw.encode("utf-8")).hexdigest()!=link.ArtifactSHA256:stale.append(link.TraceRole)
        stale=sorted(set(stale))
        missing=[role for role in ROLES if role not in roles]
        row={"id":req.RequirementID,"title":req.Title,"status":req.RequirementStatus,"criticality":req.Criticality,
            "method":req.VerificationMethod,"roles":roles,"missing_roles":missing,"stale_roles":stale,
            "complete":req.RequirementStatus=="APPROVED" and not missing and not stale}
        if req.RequirementStatus!="APPROVED":issues.append("Exigence non approuvée : %s"%req.RequirementID)
        if missing:issues.append("Traçabilité incomplète %s : %s"%(req.RequirementID,", ".join(missing)))
        if stale:issues.append("Artefact modifié %s : %s"%(req.RequirementID,", ".join(stale)))
        rows.append(row)
    if not rows:issues.append("Aucune exigence")
    return {"status":"PASS" if not issues else "INCOMPLETE","issues":issues,"rows":rows,"count":len(rows),
        "source":requirement_set.SourceDocument,"version":requirement_set.RuleVersion,"evaluated_utc":_utc(),"disclaimer":DISCLAIMER}
def make_homologation_case(doc,name="HomologationCase",label="Dossier d'homologation interne",sets=None,market="",programme=""):
    obj=doc.addObject("App::FeaturePython",name)
    for ptype,prop in (("App::PropertyString","AutomotiveType"),("App::PropertyString","CaseUUID"),
        ("App::PropertyString","Market"),("App::PropertyString","Programme"),("App::PropertyLinkList","RequirementSets"),
        ("App::PropertyString","ComplianceStatus"),("App::PropertyString","EvaluationJSON"),
        ("App::PropertyString","EvaluatedUTC"),("App::PropertyString","Disclaimer")):
        _add(obj,ptype,prop,"Homologation",prop)
    obj.AutomotiveType="HomologationCase";obj.CaseUUID=uuid.uuid4().hex;obj.Market=market;obj.Programme=programme
    obj.RequirementSets=list(sets or []);obj.ComplianceStatus="NOT_EVALUATED";obj.EvaluationJSON="";obj.EvaluatedUTC=""
    obj.Disclaimer=DISCLAIMER;obj.Label=label;return obj
def evaluate_homologation_case(case):
    matrices=[traceability_matrix(s) for s in case.RequirementSets];issues=[]
    for requirement_set,matrix in zip(case.RequirementSets,matrices):
        issues.extend("%s: %s"%(requirement_set.Label,item) for item in matrix["issues"])
    if not matrices:issues.append("Aucun jeu d'exigences")
    result={"status":"PASS" if not issues else "BLOCKED","issues":issues,"matrices":matrices,
        "case_uuid":case.CaseUUID,"market":case.Market,"programme":case.Programme,"evaluated_utc":_utc(),"disclaimer":DISCLAIMER}
    case.ComplianceStatus=result["status"];case.EvaluationJSON=json.dumps(result,sort_keys=True,ensure_ascii=False)
    case.EvaluatedUTC=result["evaluated_utc"];return result
