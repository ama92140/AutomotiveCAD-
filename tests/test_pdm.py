# -*- coding: utf-8 -*-
from __future__ import annotations
import ast,json,sys,uuid
from pathlib import Path
import pytest
App=pytest.importorskip("FreeCAD");Part=pytest.importorskip("Part")
ROOT=Path(__file__).resolve().parents[1]
for extra in (ROOT,ROOT/"Automotive",ROOT/"AutomotiveCore"):
    if str(extra) not in sys.path:sys.path.insert(0,str(extra))
import automotive_api  # noqa
from automotive_core.command_api import CommandAPI
from features.assembly import make_assembly,make_instance
from governance.digital_thread import make_baseline,release_baseline
from governance.pdm import (achieve_milestone,compare_item,create_revision,evaluate_milestone,
    lock_item,make_milestone,make_repository,register_item,transition_item,unlock_item)
pytestmark=pytest.mark.freecad
@pytest.fixture
def doc():
    d=App.newDocument("PDM_%s"%uuid.uuid4().hex[:8]);d.UndoMode=1;yield d
    try:App.closeDocument(d.Name)
    except Exception:pass
def _part(doc,name="Body"):
    o=doc.addObject("Part::Feature",name);o.Shape=Part.makeBox(10,20,30);return o
def _item(doc):
    repo=make_repository(doc);target=_part(doc);item=register_item(doc,repo,target,"VEH-BODY","A","Body","tester")
    return repo,target,item
def _release(repo,item):
    transition_item(repo,item,"FROZEN");transition_item(repo,item,"RELEASED");return item

def test_repository_has_local_storage_and_history(doc):
    repo=make_repository(doc);history=json.loads(repo.HistoryJSON)
    assert len(repo.RepositoryUUID)==32 and repo.StorageMode=="LOCAL_FCSTD"
    assert history[0]["event"]=="REPOSITORY_CREATED" and history[0]["seq"]==1
def test_register_item_captures_target_revision_and_hash(doc):
    repo,target,item=_item(doc)
    assert item.TargetObject is target and item.ItemNumber=="VEH-BODY" and item.Revision=="A"
    assert len(item.ItemUUID)==32 and len(item.RevisionSHA256)==64 and item.LifecycleStatus=="IN_WORK"
def test_duplicate_item_revision_is_rejected(doc):
    repo,target,item=_item(doc)
    with pytest.raises(ValueError,match="déjà"):register_item(doc,repo,target,"VEH-BODY","A")
def test_item_comparison_detects_clean_and_modified(doc):
    repo,target,item=_item(doc);assert compare_item(item)["clean"]
    target.Label="Modified";report=compare_item(item)
    assert not report["clean"] and "Label" in report["changed_fields"]
def test_assembly_item_captures_recursive_bom(doc):
    repo=make_repository(doc);root=make_assembly(doc,"Vehicle",part_number="VEH")
    wheel=_part(doc,"Wheel");wheel.addProperty("App::PropertyString","PartNumber");wheel.PartNumber="WHL"
    make_instance(doc,wheel,root,"Wheels",quantity=4)
    item=register_item(doc,repo,root,"VEH","A");bom=json.loads(item.BOMSnapshotJSON)
    assert {row["part_number"]:row["quantity"] for row in bom}=={"WHL":4}
def test_lock_hashes_token_and_history_never_contains_it(doc):
    repo,target,item=_item(doc);lock_item(repo,item,"alice","SUPER-SECRET")
    assert item.LockOwner=="alice" and len(item.LockTokenSHA256)==64
    assert "SUPER-SECRET" not in repo.HistoryJSON and "SUPER-SECRET" not in item.LockTokenSHA256
def test_lock_refuses_second_owner(doc):
    repo,target,item=_item(doc);lock_item(repo,item,"alice","one")
    with pytest.raises(ValueError,match="déjà"):lock_item(repo,item,"bob","two")
def test_unlock_requires_correct_token(doc):
    repo,target,item=_item(doc);lock_item(repo,item,"alice","right")
    with pytest.raises(ValueError,match="invalide"):unlock_item(repo,item,"wrong")
    unlock_item(repo,item,"right","alice");assert not item.LockOwner and not item.LockTokenSHA256
def test_item_lifecycle_happy_path(doc):
    repo,target,item=_item(doc);transition_item(repo,item,"FROZEN");transition_item(repo,item,"RELEASED")
    transition_item(repo,item,"OBSOLETE");assert item.LifecycleStatus=="OBSOLETE"
def test_item_lifecycle_rejects_skip_drift_and_locked_release(doc):
    repo,target,item=_item(doc)
    with pytest.raises(ValueError,match="interdite"):transition_item(repo,item,"RELEASED")
    transition_item(repo,item,"FROZEN");target.Label="drift"
    with pytest.raises(ValueError,match="modifié"):transition_item(repo,item,"RELEASED")
    target.Label="Body";transition_item(repo,item,"IN_WORK");lock_item(repo,item,"a","t");transition_item(repo,item,"FROZEN")
    with pytest.raises(ValueError,match="Déverrouiller"):transition_item(repo,item,"RELEASED")
def test_new_revision_requires_released_previous(doc):
    repo,target,item=_item(doc)
    with pytest.raises(ValueError,match="RELEASED"):create_revision(doc,repo,item,"B")
def test_new_revision_chains_previous_and_same_item_number(doc):
    repo,target,item=_item(doc);_release(repo,item);rev_b=create_revision(doc,repo,item,"B","bob")
    assert rev_b.PreviousRevision is item and rev_b.ItemNumber==item.ItemNumber
    assert rev_b.Revision=="B" and rev_b.LifecycleStatus=="IN_WORK"
def test_milestone_blocks_unreleased_or_locked_items(doc):
    repo,target,item=_item(doc);milestone=make_milestone(doc,repo,"G1","Gate 1",[item])
    report=evaluate_milestone(milestone);assert report["status"]=="BLOCKED" and "non diffusé" in report["issues"][0]
    _release(repo,item);lock_item(repo,item,"alice","t")
    assert any("verrouillé" in issue for issue in evaluate_milestone(milestone)["issues"])
def test_milestone_checks_optional_released_baseline(doc):
    repo,target,item=_item(doc);_release(repo,item);baseline=make_baseline(doc)
    milestone=make_milestone(doc,repo,"G2","Gate 2",[item],baseline)
    assert "Baseline" in evaluate_milestone(milestone)["issues"][0]
    release_baseline(doc,baseline);assert evaluate_milestone(milestone)["status"]=="READY"
def test_achieve_milestone_persists_evaluation_and_history(doc):
    repo,target,item=_item(doc);_release(repo,item);milestone=make_milestone(doc,repo,"G3","Gate 3",[item])
    achieved,report=achieve_milestone(repo,milestone,"chief")
    assert achieved.MilestoneStatus=="ACHIEVED" and achieved.AchievedUTC
    assert json.loads(achieved.EvaluationJSON)["status"]==report["status"]=="READY"
    assert json.loads(repo.HistoryJSON)[-1]["event"]=="MILESTONE_ACHIEVED"
def test_milestone_explicitly_does_not_require_step22(doc):
    repo,target,item=_item(doc);_release(repo,item);milestone=make_milestone(doc,repo,"G4","Gate",[item])
    assert evaluate_milestone(milestone)["step22_required"] is False
def test_command_api_exposes_pdm_tools(doc):
    names={tool["name"] for tool in CommandAPI(doc).list_tools()}
    expected={"AUTO_CreatePDMRepository","AUTO_RegisterPDMItem","AUTO_LockPDMItem","AUTO_UnlockPDMItem",
        "AUTO_ComparePDMItem","AUTO_TransitionPDMItem","AUTO_CreatePDMRevision","AUTO_CreatePDMMilestone",
        "AUTO_EvaluatePDMMilestone","AUTO_AchievePDMMilestone"}
    assert expected.issubset(names)
def test_command_api_register_lock_unlock_compare(doc):
    target=_part(doc);api=CommandAPI(doc)
    assert api.run_command("AUTO_CreatePDMRepository",{"name":"Repo","label":"Repo"}).ok
    assert api.run_command("AUTO_RegisterPDMItem",{"repository":"Repo","target":target.Name,"item_number":"P-1","revision":"A","description":"Part","actor":"test"}).ok
    item=next(o for o in doc.Objects if getattr(o,"AutomotiveType","")=="PDMItem")
    assert api.run_command("AUTO_LockPDMItem",{"repository":"Repo","item":item.Name,"owner":"me","token":"tok"}).ok
    assert api.run_command("AUTO_UnlockPDMItem",{"repository":"Repo","item":item.Name,"token":"tok","actor":"me"}).ok
    assert json.loads(api.run_command("AUTO_ComparePDMItem",{"item":item.Name}).message)["clean"]
def test_pdm_commands_are_undoable_and_reload(doc,tmp_path):
    target=_part(doc);api=CommandAPI(doc);api.run_command("AUTO_CreatePDMRepository",{"name":"Repo","label":"Repo"})
    report=api.run_command("AUTO_RegisterPDMItem",{"repository":"Repo","target":target.Name,"item_number":"P-1","revision":"A","description":"","actor":"test"})
    assert report.ok;name=next(o.Name for o in doc.Objects if getattr(o,"AutomotiveType","")=="PDMItem")
    doc.undo();assert doc.getObject(name) is None;doc.redo();assert doc.getObject(name) is not None
    path=tmp_path/"pdm.FCStd";doc.saveCopy(str(path));reopened=App.openDocument(str(path))
    try:assert reopened.getObject(name).ItemNumber=="P-1"
    finally:App.closeDocument(reopened.Name)
def test_pdm_core_has_no_gui_network_server_or_plaintext_secret_storage():
    path=ROOT/"Automotive/governance/pdm.py";tree=ast.parse(path.read_text(encoding="utf-8"));imports=[]
    for node in ast.walk(tree):
        if isinstance(node,ast.Import):imports.extend(a.name for a in node.names)
        elif isinstance(node,ast.ImportFrom) and node.module:imports.append(node.module)
    assert not {"FreeCADGui","requests","urllib","socket","subprocess"}.intersection(imports)
    assert "LockTokenSHA256" in path.read_text(encoding="utf-8")
