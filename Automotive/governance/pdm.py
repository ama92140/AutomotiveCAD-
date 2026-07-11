# -*- coding: utf-8 -*-
"""PDM/PLM léger local : articles, révisions, verrous, jalons et BOM."""
from __future__ import annotations
import hashlib,json,uuid
from datetime import datetime,timezone
from governance.digital_thread import object_record

LIFECYCLE=("IN_WORK","FROZEN","RELEASED","OBSOLETE")
MILESTONE_STATUS=("PLANNED","ACHIEVED","CANCELLED")

def _utc():return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00","Z")
def _add(obj,ptype,name,group,doc):
    if name not in obj.PropertiesList:obj.addProperty(ptype,name,group,doc)
def _history(repo,event,actor="system",details=None):
    try:items=json.loads(str(repo.HistoryJSON) or "[]")
    except Exception:items=[]
    items.append({"seq":len(items)+1,"utc":_utc(),"event":event,"actor":str(actor),"details":details or {}})
    repo.HistoryJSON=json.dumps(items,sort_keys=True,ensure_ascii=False)
def make_repository(doc,name="PDMRepository",label="PDM Automotive local"):
    obj=doc.addObject("App::FeaturePython",name)
    for ptype,prop in (("App::PropertyString","AutomotiveType"),("App::PropertyString","RepositoryUUID"),
        ("App::PropertyLinkList","Items"),("App::PropertyLinkList","Milestones"),
        ("App::PropertyString","HistoryJSON"),("App::PropertyString","StorageMode")):
        _add(obj,ptype,prop,"PDM",prop)
    obj.AutomotiveType="PDMRepository";obj.RepositoryUUID=uuid.uuid4().hex;obj.Items=[];obj.Milestones=[]
    obj.HistoryJSON="[]";obj.StorageMode="LOCAL_FCSTD";obj.Label=label;_history(obj,"REPOSITORY_CREATED");return obj
def _snapshot_target(target):
    record=object_record(target);raw=json.dumps(record,sort_keys=True,separators=(",",":"),ensure_ascii=False)
    return record,hashlib.sha256(raw.encode("utf-8")).hexdigest()
def _bom(target):
    if str(getattr(target,"AutomotiveType",""))!="Assembly":return []
    from features.assembly import build_bom
    return build_bom(target)
def register_item(doc,repo,target,item_number,revision="A",description="",actor="system",previous=None):
    if not item_number.strip():raise ValueError("Numéro d'article requis")
    for item in repo.Items:
        if item.ItemNumber==item_number and item.Revision==revision:raise ValueError("Article/révision déjà enregistré")
    record,digest=_snapshot_target(target);obj=doc.addObject("App::FeaturePython","PDMItem")
    for ptype,prop in (("App::PropertyString","AutomotiveType"),("App::PropertyString","ItemUUID"),
        ("App::PropertyString","ItemNumber"),("App::PropertyString","Revision"),
        ("App::PropertyString","Description"),("App::PropertyString","LifecycleStatus"),
        ("App::PropertyLink","TargetObject"),("App::PropertyLink","PreviousRevision"),
        ("App::PropertyString","RevisionSnapshotJSON"),("App::PropertyString","RevisionSHA256"),
        ("App::PropertyString","BOMSnapshotJSON"),("App::PropertyString","LockOwner"),
        ("App::PropertyString","LockTokenSHA256"),("App::PropertyString","LockUTC"),
        ("App::PropertyString","CreatedUTC")):
        _add(obj,ptype,prop,"PDM",prop)
    obj.AutomotiveType="PDMItem";obj.ItemUUID=uuid.uuid4().hex;obj.ItemNumber=item_number;obj.Revision=revision
    obj.Description=description;obj.LifecycleStatus="IN_WORK";obj.TargetObject=target;obj.PreviousRevision=previous
    obj.RevisionSnapshotJSON=json.dumps(record,sort_keys=True,ensure_ascii=False);obj.RevisionSHA256=digest
    obj.BOMSnapshotJSON=json.dumps(_bom(target),sort_keys=True,ensure_ascii=False)
    obj.LockOwner="";obj.LockTokenSHA256="";obj.LockUTC="";obj.CreatedUTC=_utc();obj.Label="%s rev %s"%(item_number,revision)
    repo.Items=list(repo.Items)+[obj];_history(repo,"ITEM_REGISTERED",actor,{"item":item_number,"revision":revision});return obj
def lock_item(repo,item,owner,token):
    if not owner.strip() or not token:raise ValueError("Propriétaire et jeton requis")
    if item.LockTokenSHA256:raise ValueError("Article déjà verrouillé")
    item.LockOwner=owner;item.LockTokenSHA256=hashlib.sha256(token.encode("utf-8")).hexdigest();item.LockUTC=_utc()
    _history(repo,"ITEM_LOCKED",owner,{"item":item.ItemNumber,"revision":item.Revision});return item
def unlock_item(repo,item,token,actor="system"):
    if not item.LockTokenSHA256:raise ValueError("Article non verrouillé")
    if not token or hashlib.sha256(token.encode("utf-8")).hexdigest()!=item.LockTokenSHA256:
        raise ValueError("Jeton de verrouillage invalide")
    item.LockOwner="";item.LockTokenSHA256="";item.LockUTC="";_history(repo,"ITEM_UNLOCKED",actor,{"item":item.ItemNumber});return item
def compare_item(item):
    old=json.loads(str(item.RevisionSnapshotJSON));current,digest=_snapshot_target(item.TargetObject)
    return {"clean":old==current,"item_number":item.ItemNumber,"revision":item.Revision,
            "revision_sha256":item.RevisionSHA256,"current_sha256":digest,
            "changed_fields":sorted(k for k in set(old.get("properties",{}))|set(current.get("properties",{}))
                if old.get("properties",{}).get(k)!=current.get("properties",{}).get(k))}
def transition_item(repo,item,status,actor="system"):
    allowed={"IN_WORK":{"FROZEN"},"FROZEN":{"IN_WORK","RELEASED"},"RELEASED":{"OBSOLETE"},"OBSOLETE":set()}
    if status not in LIFECYCLE or status not in allowed[item.LifecycleStatus]:raise ValueError("Transition article interdite")
    if item.LockTokenSHA256 and status in ("RELEASED","OBSOLETE"):raise ValueError("Déverrouiller avant transition")
    if status=="RELEASED" and not compare_item(item)["clean"]:raise ValueError("Article modifié depuis sa révision")
    item.LifecycleStatus=status;_history(repo,"ITEM_STATUS",actor,{"item":item.ItemNumber,"status":status});return item
def create_revision(doc,repo,item,new_revision,actor="system"):
    if item.LifecycleStatus!="RELEASED":raise ValueError("La révision précédente doit être RELEASED")
    return register_item(doc,repo,item.TargetObject,item.ItemNumber,new_revision,item.Description,actor,item)
def make_milestone(doc,repo,code,label,required_items=None,baseline=None):
    if not code.strip():raise ValueError("Code jalon requis")
    obj=doc.addObject("App::FeaturePython","PDMMilestone")
    for ptype,prop in (("App::PropertyString","AutomotiveType"),("App::PropertyString","MilestoneUUID"),
        ("App::PropertyString","Code"),("App::PropertyString","MilestoneStatus"),
        ("App::PropertyLinkList","RequiredItems"),("App::PropertyLink","Baseline"),
        ("App::PropertyString","EvaluationJSON"),("App::PropertyString","AchievedUTC")):
        _add(obj,ptype,prop,"PDM",prop)
    obj.AutomotiveType="PDMMilestone";obj.MilestoneUUID=uuid.uuid4().hex;obj.Code=code
    obj.MilestoneStatus="PLANNED";obj.RequiredItems=list(required_items or []);obj.Baseline=baseline
    obj.EvaluationJSON="";obj.AchievedUTC="";obj.Label=label or code;repo.Milestones=list(repo.Milestones)+[obj]
    _history(repo,"MILESTONE_CREATED","system",{"code":code});return obj
def evaluate_milestone(milestone):
    issues=[]
    for item in milestone.RequiredItems:
        if item.LifecycleStatus!="RELEASED":issues.append("Article non diffusé : %s rev %s"%(item.ItemNumber,item.Revision))
        if item.LockTokenSHA256:issues.append("Article verrouillé : %s"%item.ItemNumber)
    if milestone.Baseline is not None and milestone.Baseline.MaturityStatus!="RELEASED":issues.append("Baseline non diffusée")
    return {"status":"READY" if not issues else "BLOCKED","issues":issues,"code":milestone.Code,
            "items":len(milestone.RequiredItems),"evaluated_utc":_utc(),"step22_required":False}
def achieve_milestone(repo,milestone,actor="system"):
    report=evaluate_milestone(milestone)
    if report["status"]!="READY":raise ValueError("Jalon bloqué : %s"%"; ".join(report["issues"]))
    milestone.MilestoneStatus="ACHIEVED";milestone.AchievedUTC=_utc()
    milestone.EvaluationJSON=json.dumps(report,sort_keys=True,ensure_ascii=False)
    _history(repo,"MILESTONE_ACHIEVED",actor,{"code":milestone.Code});return milestone,report
