# -*- coding: utf-8 -*-
"""Step 47: specialized retrievers and final geometry readiness gate."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for entry in (str(ROOT / "AutomotiveCore"), str(ROOT / "Automotive")):
    if entry not in sys.path:
        sys.path.insert(0, entry)
if str(ROOT / "tests") not in sys.path:
    sys.path.insert(0, str(ROOT / "tests"))

from automotive_core.composite_rag import (
    CompositeIndexStore, CompositeQuery, CompositeRAGEngine, GeometryRetriever,
    GeometrySource, GraphRetriever, ParametricRetriever, ParametricSource,
    ProcedureSource, ProceduralRetriever, RetrieverKind, ValidationRetriever,
    ValidationSource, ingest_manifest,
)
from test_composite_rag_completion import manifest


def full_manifest(validation_passed=True):
    payload = manifest()
    common = {
        "source_id": "door-industrial-release-21", "version": "21",
        "entity_ids": ["zone.front_door.left"],
    }
    payload["geometry_sources"] = [{
        **common, "source_key": "door-master-surface", "title": "Géométrie porte avant gauche",
        "description": "Surface section ourlet de la porte avant gauche GFE13",
        "object_names": ["SheetBody_FrontDoorLeft"],
        "geometry_refs": ["TopoSig_FrontDoorHem"],
        "metrics": {"valid_brep": True, "solid_count": 1},
    }]
    payload["parametric_sources"] = [{
        **common, "source_key": "door-parameters", "title": "Paramètres porte avant gauche",
        "description": "Dimensions rayon jeu épaisseur section ourlet porte avant gauche",
        "constraint_ids": ["constraint.door_seal"],
        "parameters": {"sheet_thickness_mm": 0.7, "hem_radius_mm": 1.2, "seal_gap_mm": 4.0},
    }]
    payload["procedure_sources"] = [{
        **common, "source_key": "door-procedure", "title": "Procédure porte avant gauche",
        "description": "Dessine et génère la section puis la géométrie ourlet porte avant gauche",
        "commands": ["AUTO_CreateSheetConstructionSpecs", "AUTO_GenerateSheetBodies",
                     "AUTO_CreateSheetEdgeFrames", "AUTO_CreateSheetEdgeLaws",
                     "AUTO_GenerateSheetHems", "AUTO_CreateTopologySignatures"],
        "approved": True,
        "command_params": {
            command: {"contract_json": "{}", "output_prefix": "RAG_" + str(index)}
            for index, command in enumerate([
                "AUTO_CreateSheetConstructionSpecs", "AUTO_GenerateSheetBodies",
                "AUTO_CreateSheetEdgeFrames", "AUTO_CreateSheetEdgeLaws",
                "AUTO_GenerateSheetHems", "AUTO_CreateTopologySignatures"
            ], 1)
        },
        "command_targets": {},
    }]
    payload["validation_sources"] = [{
        **common, "source_key": "door-validation", "title": "Validation porte avant gauche",
        "description": "Valide contrôle BOP collision section ourlet porte avant gauche",
        "constraint_ids": ["constraint.door_seal"],
        "checks": ["BRepCheck_Analyzer", "zero_self_intersection", "topology_signature_unique"],
        "passed": validation_passed,
    }]
    return payload


def specialized_sources(validation_passed=True):
    snapshot, _ = ingest_manifest(full_manifest(validation_passed))
    return snapshot


def geometry_query(text="Dessine la section et l'ourlet de la porte avant gauche GFE13"):
    return CompositeQuery("q-geometry", text, "geometry_plan", explicit_gfe=("GFE13",))


def test_geometry_retriever_returns_real_objects_signatures_and_metrics():
    source = specialized_sources().geometry_sources[0]
    item = GeometryRetriever((source,)).retrieve(geometry_query())[0]
    assert item.object_names == ("SheetBody_FrontDoorLeft",)
    assert item.geometry_refs == ("TopoSig_FrontDoorHem",)
    assert item.provenance["claims"]["geometry.valid_brep"] is True


def test_parametric_retriever_publishes_critical_dimension_claims():
    item = ParametricRetriever((specialized_sources().parametric_sources[0],)).retrieve(
        geometry_query("rayon jeu épaisseur porte avant gauche")
    )[0]
    assert item.provenance["claims"]["dimension.sheet_thickness_mm"] == 0.7
    assert "constraint.door_seal" in item.constraint_ids


def test_procedural_retriever_only_exposes_allowlisted_approved_commands():
    source = specialized_sources().procedure_sources[0]
    item = ProceduralRetriever((source,)).retrieve(geometry_query())[0]
    assert item.provenance["approved"] is True
    assert "AUTO_GenerateSheetHems" in item.provenance["commands"]


def test_unknown_command_and_unapproved_procedure_are_rejected():
    base = dict(
        source_key="p", title="p", description="p", source_id="s", version="1",
        entity_ids=("e",), commands=("AUTO_Unknown",), approved=True,
    )
    for changes in ({}, {"commands": ("AUTO_GenerateSheetBodies",), "approved": False}):
        values = dict(base); values.update(changes)
        try:
            ProcedureSource(**values)
        except ValueError:
            pass
        else:
            raise AssertionError("unsafe procedure accepted")


def test_validation_retriever_preserves_checks_and_verdict():
    item = ValidationRetriever((specialized_sources().validation_sources[0],)).retrieve(
        geometry_query("valide contrôle collision porte avant gauche")
    )[0]
    assert item.status == "validated"
    assert item.provenance["validation_passed"] is True
    assert "BRepCheck_Analyzer" in item.provenance["checks"]


def test_graph_retriever_returns_real_interface_relation_and_constraint():
    graph = specialized_sources().graph
    item = GraphRetriever(graph).retrieve(
        CompositeQuery("q-interface", "interface connectée joint porte")
    )[0]
    assert item.retriever == RetrieverKind.GRAPH
    assert set(item.entity_ids) == {
        "zone.front_door.left", "component.front_door_seal.left"
    }
    assert item.constraint_ids == ("constraint.door_seal",)


def test_complete_specialized_index_unlocks_ready_for_geometry():
    response = CompositeRAGEngine(specialized_sources()).query(geometry_query())
    kinds = {item.retriever for item in response.evidence}
    assert {RetrieverKind.GEOMETRY, RetrieverKind.PARAMETRIC,
            RetrieverKind.PROCEDURAL, RetrieverKind.VALIDATION} <= kinds
    assert not response.missing_required_retrievers
    assert not response.safety_failures and response.ready_for_geometry


def test_interface_geometry_query_also_executes_graph_retriever():
    response = CompositeRAGEngine(specialized_sources()).query(
        geometry_query("Dessine interface joint porte avant gauche GFE13")
    )
    assert RetrieverKind.GRAPH in {item.retriever for item in response.evidence}
    assert response.ready_for_geometry


def test_failed_validation_keeps_geometry_blocked():
    response = CompositeRAGEngine(specialized_sources(False)).query(geometry_query())
    assert not response.ready_for_geometry
    assert "validation spécialisée en échec" in response.safety_failures


def test_specialized_sources_survive_persistent_index_round_trip(tmp_path):
    path = tmp_path / "full-index.json"
    store = CompositeIndexStore(path); store.save(specialized_sources())
    loaded = store.load()
    assert len(loaded.geometry_sources) == len(loaded.parametric_sources) == 1
    assert len(loaded.procedure_sources) == len(loaded.validation_sources) == 1
    assert CompositeRAGEngine(loaded).query(geometry_query()).ready_for_geometry


def test_freecad_command_returns_geometry_ready_only_for_complete_index(tmp_path):
    path = tmp_path / "full-index.json"
    CompositeIndexStore(path).save(specialized_sources())
    from section_comparison_api import QueryCompositeRAGCommand
    query = {
        "query_id": "q-command-geometry", "text": geometry_query().text,
        "requested_output": "geometry_plan", "explicit_gfe": ["GFE13"],
        "allow_inference": False,
    }
    result = QueryCompositeRAGCommand().run(None, params={
        "query_json": json.dumps(query), "index_path": str(path), "limit": 10,
    })
    assert result.ok and json.loads(result.message)["ready_for_geometry"]


def test_duplicate_specialized_source_keys_are_rejected():
    source = specialized_sources().geometry_sources[0]
    try:
        GeometryRetriever((source, source))
    except ValueError as exc:
        assert "dupliqué" in str(exc)
    else:
        raise AssertionError("duplicate geometry source accepted")
