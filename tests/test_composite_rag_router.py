# -*- coding: utf-8 -*-
"""Step 46A: common evidence schema and deterministic Composite RAG router."""
import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
for e in (str(ROOT/"AutomotiveCore"),str(ROOT/"Automotive")):
 if e not in sys.path:sys.path.insert(0,e)
from automotive_core.composite_rag import CompositeQuery,RetrieverKind,route_query,validate_evidence_payload
def kinds(plan):return {x.retriever for x in plan.decisions}
def test_minimal_question_routes_lexical_and_vector_only():
 p=route_query(CompositeQuery("q1","Explique la définition du pavillon"));assert kinds(p)=={RetrieverKind.LEXICAL,RetrieverKind.VECTOR} and p.deterministic and not p.llm_router_used
def test_geometry_plan_forces_all_safety_critical_retrievers():
 p=route_query(CompositeQuery("q2","Dessine la porte avant gauche","geometry_plan"));required={RetrieverKind.LEXICAL,RetrieverKind.VECTOR,RetrieverKind.ONTOLOGY,RetrieverKind.SPATIAL,RetrieverKind.GEOMETRY,RetrieverKind.PARAMETRIC,RetrieverKind.PROCEDURAL,RetrieverKind.VALIDATION};assert required<=kinds(p)
def test_gfe_and_interface_activate_ontology_and_graph():
 p=route_query(CompositeQuery("q3","Interface GFE13 compatible avec GFE32"));assert {RetrieverKind.ONTOLOGY,RetrieverKind.GRAPH}<=kinds(p)
def test_dimensions_collision_and_precedent_are_routed_independently():
 p=route_query(CompositeQuery("q4","Cherche un précédent similaire avec rayon, jeu et contrôle collision"));assert {RetrieverKind.PARAMETRIC,RetrieverKind.PRECEDENT,RetrieverKind.VALIDATION}<=kinds(p)
def test_explicit_object_forces_geometry_retrieval():
 p=route_query(CompositeQuery("q5","Décris cet objet",explicit_objects=("SheetBody_FrontDoor",)));assert RetrieverKind.GEOMETRY in kinds(p)
def test_query_refuses_inference_and_unknown_outputs():
 for kwargs in ({"allow_inference":True},{"requested_output":"shape"}):
  try:CompositeQuery("q","x",**kwargs)
  except ValueError:pass
  else:raise AssertionError("unsafe query accepted")
def evidence():return {"record_id":"r1","retriever":"geometry","source_id":"FCSTD:door","content":"Edge signature UNIQUE","score":.9,"rank":1,"confidence":1.,"entity_ids":["front_door"],"object_names":["SheetBody_FrontDoor"],"geometry_refs":["TopoSig_FrontDoorBelt"],"constraint_ids":["edge_unique"],"provenance":{"method":"freecad_document","version":"1"},"status":"validated"}
def test_common_evidence_round_trip_is_typed_and_provenanced():
 e=validate_evidence_payload(evidence());assert e.retriever==RetrieverKind.GEOMETRY and e.to_dict()==evidence()
def test_evidence_rejects_unknown_fields_missing_provenance_and_bad_scores():
 for mutate in (lambda p:p.update(extra=True),lambda p:p.update(provenance={}),lambda p:p.update(score=2)):
  p=evidence();mutate(p)
  try:validate_evidence_payload(p)
  except ValueError:pass
  else:raise AssertionError("invalid evidence accepted")
def test_registered_command_is_read_only_and_returns_route_json():
 from section_comparison_api import RouteCompositeRAGQueryCommand
 q={"query_id":"q6","text":"Dessine une zone GFE13","requested_output":"geometry_plan","allow_inference":False};r=RouteCompositeRAGQueryCommand().run(None,params={"query_json":json.dumps(q)});data=json.loads(r.message);assert r.ok and data["deterministic"] and data["llm_router_used"] is False
