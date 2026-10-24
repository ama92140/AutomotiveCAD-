# -*- coding: utf-8 -*-
"""Step 50A-C: pilot schema, read-only FreeCAD scan and gap report."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for entry in (str(ROOT / "AutomotiveCore"), str(ROOT / "Automotive")):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from automotive_core.composite_rag import (
    PILOT_REQUIREMENTS, pilot_index_schema, scan_pilot_document,
)


class Box:
    XMin=0;YMin=-900;ZMin=100;XMax=1200;YMax=-700;ZMax=1100


class Shape:
    Faces=(1,2);Edges=(1,2,3);Solids=(1,);BoundBox=Box()
    def isNull(self):return False
    def isValid(self):return True


class Obj:
    def __init__(self,name,role="",gfe="",side="left",label=None,shape=True):
        self.Name=name;self.Label=label or name;self.TypeId="PartDesign::Feature"
        self.RAGRole=role;self.GFECode=gfe;self.Side=side;self.AutomotiveType=""
        self.InList=[];self.OutList=[]
        if shape:self.Shape=Shape()


class Doc:
    def __init__(self,objects):
        self.Name="Vehicle";self.Label="Vehicle pilot";self.Objects=list(objects)
        self.recompute_count=0;self.transaction_count=0
    def recompute(self):self.recompute_count+=1
    def openTransaction(self,_label):self.transaction_count+=1


def complete_objects():
    return [Obj(
        "Pilot_"+requirement.key, requirement.explicit_roles[0],
        requirement.expected_gfe[0], "left"
    ) for requirement in PILOT_REQUIREMENTS]


def test_pilot_schema_is_explicit_versioned_and_disables_inference():
    schema=pilot_index_schema()
    assert schema["schema"]=="automotive-pilot-index-discovery-v1"
    assert schema["scope"]=={"zone":"front_door","side":"left","primary_gfe":"GFE13"}
    assert len(schema["requirements"])==14
    assert schema["matching_policy"]["automatic_inference"] is False


def test_complete_explicit_document_finds_every_requirement():
    report=scan_pilot_document(Doc(complete_objects()))
    assert len(report.found)==len(PILOT_REQUIREMENTS)
    assert not report.ambiguous and not report.missing
    assert report.read_only_verified and report.to_dict()["summary"]["found"]==14


def test_lexical_name_match_is_always_ambiguous_not_found():
    obj=Obj("FrontDoorLeft",role="",gfe="GFE13",side="left")
    report=scan_pilot_document(Doc([obj]))
    result=next(item for item in report.results if item.requirement_key=="front_door_zone")
    assert result.status=="ambiguous"
    assert "lexicale" in result.reason and result.candidate_names==("FrontDoorLeft",)


def test_duplicate_explicit_roles_are_reported_ambiguous():
    objects=[Obj("OuterA","outer_panel","GFE13"),Obj("OuterB","outer_panel","GFE13")]
    result=next(item for item in scan_pilot_document(Doc(objects)).results
                if item.requirement_key=="outer_panel")
    assert result.status=="ambiguous" and result.candidate_names==("OuterA","OuterB")


def test_missing_gfe_or_wrong_side_cannot_be_marked_found():
    objects=[Obj("OuterNoGFE","outer_panel",""),Obj("OuterRight","outer_panel","GFE13","right")]
    result=next(item for item in scan_pilot_document(Doc(objects)).results
                if item.requirement_key=="outer_panel")
    assert result.status=="missing"


def test_inventory_contains_geometry_metrics_links_and_bbox():
    first,second=Obj("Outer","outer_panel","GFE13"),Obj("Inner","inner_panel","GFE13")
    first.OutList=[second];second.InList=[first]
    report=scan_pilot_document(Doc([first,second]))
    outer=next(item for item in report.inventory if item["name"]=="Outer")
    assert outer["shape"]["valid"] is True and outer["shape"]["face_count"]==2
    assert outer["shape"]["bbox_mm"]==[0.0,-900.0,100.0,1200.0,-700.0,1100.0]
    assert outer["out_links"]==("Inner",)


def test_scan_never_recomputes_or_opens_a_transaction():
    doc=Doc(complete_objects());scan_pilot_document(doc)
    assert doc.recompute_count==0 and doc.transaction_count==0


def test_inventory_fingerprint_is_deterministic_and_changes_with_metadata():
    doc=Doc(complete_objects())
    first=scan_pilot_document(doc).inventory_fingerprint
    assert scan_pilot_document(doc).inventory_fingerprint==first
    doc.Objects[0].Label="Changed"
    assert scan_pilot_document(doc).inventory_fingerprint!=first


def test_mutation_during_scan_is_detected():
    class TogglingShape(Shape):
        def __init__(self):self.value=False
        def isValid(self):self.value=not self.value;return self.value
    obj=Obj("Outer","outer_panel","GFE13");obj.Shape=TogglingShape()
    try:scan_pilot_document(Doc([obj]))
    except RuntimeError as exc:assert "changé" in str(exc)
    else:raise AssertionError("mutation during read-only scan accepted")


def test_report_identifies_the_50d_review_queue():
    report=scan_pilot_document(Doc([Obj("FrontDoorLeft",gfe="GFE13")]))
    assert report.ready_for_50d
    payload=report.to_dict()
    assert payload["summary"]["ambiguous"]==1
    assert payload["summary"]["missing"]==13


def test_discovery_command_returns_json_without_inventory_when_requested():
    from section_comparison_api import DiscoverCompositeRAGIndexCommand
    doc=Doc(complete_objects())
    result=DiscoverCompositeRAGIndexCommand().run(doc,params={"include_inventory":False})
    payload=json.loads(result.message)
    assert result.ok and payload["summary"]["found"]==14
    assert "inventory" not in payload and doc.transaction_count==0


def test_discovery_refuses_missing_document():
    from section_comparison_api import DiscoverCompositeRAGIndexCommand
    result=DiscoverCompositeRAGIndexCommand().run(None,params={})
    assert not result.ok
