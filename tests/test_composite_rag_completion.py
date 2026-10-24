# -*- coding: utf-8 -*-
"""Steps 46F-46J: ingestion, end-to-end engine, grounding, eval and command."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for entry in (str(ROOT / "AutomotiveCore"), str(ROOT / "Automotive")):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from automotive_core.composite_rag import (
    CompositeIndexStore, CompositeQuery, CompositeRAGEngine, EvaluationCase,
    evaluate_engine, ingest_manifest,
)
from automotive_core.spatial_ontology import (
    Constraint, ConstraintKind, Entity, EntityKind, EvidenceStatus, Frame,
    Provenance, Relation, RelationKind, SpatialGraph,
)


def graph_payload(gfe="GFE13"):
    graph = SpatialGraph("vehicle-ingestion", "vdl-1.0")
    graph.add_frame(Frame("vehicle.VODM"))
    graph.add_entity(Entity(
        "zone.front_door.left", EntityKind.ZONE, "Porte avant gauche", "vehicle.VODM",
        {
            "gfe_code": gfe, "side": "left", "center_mm": [1000, -800, 600],
            "object_names": ["SheetBody_FrontDoorLeft"],
            "geometry_refs": ["TopoSig_FrontDoorHem"],
        }, Provenance(EvidenceStatus.IMPORTED, "cad-v18", 1.0, "cad_import", "18"),
    ))
    graph.add_entity(Entity(
        "component.front_door_seal.left", EntityKind.COMPONENT,
        "Joint de porte avant gauche", "vehicle.VODM",
        {"gfe_code": "GFE32", "side": "left", "center_mm": [1000, -805, 600]},
        Provenance(EvidenceStatus.IMPORTED, "cad-v18", 1.0, "cad_import", "18"),
    ))
    graph.add_relation(Relation(
        "zone.front_door.left", RelationKind.CONNECTED_TO,
        "component.front_door_seal.left", "vehicle.VODM",
        provenance=Provenance(EvidenceStatus.IMPORTED, "cad-v18", 1.0, "cad_import", "18"),
    ))
    graph.add_constraint(Constraint(
        "constraint.door_seal", ConstraintKind.HARD, RelationKind.CONNECTED_TO,
        "zone.front_door.left", "component.front_door_seal.left",
        "validate_door_seal", unit="boolean",
        provenance=Provenance(EvidenceStatus.IMPORTED, "cad-v18", 1.0, "cad_import", "18"),
    ))
    return graph.to_dict()


def manifest(text=None, content_path=None, gfe="GFE13"):
    document = {
        "doc_id": "front-door-section", "title": "Section porte avant GFE13",
        "source_id": "section-library-v8", "version": "8",
        "entity_ids": ["zone.front_door.left"],
        "object_names": ["SheetBody_FrontDoorLeft"],
        "constraint_ids": [],
    }
    if content_path is not None:
        document["content_path"] = content_path
    else:
        document["text"] = text or "Ourlet et section type de la porte avant gauche."
    return {
        "index_id": "vehicle-rag-production", "revision": 1,
        "created_at": "2026-08-11T18:30:00+02:00", "documents": [document],
        "graph": graph_payload(gfe), "vector_dimensions": 512,
    }


def snapshot():
    return ingest_manifest(manifest())[0]


def test_inline_manifest_builds_snapshot_and_auditable_report():
    result, report = ingest_manifest(manifest())
    assert result.index_id == "vehicle-rag-production" and result.vector_dimensions == 512
    assert report.document_count == 1 and report.entity_count == 2
    assert len(report.to_dict()["source_hashes"]["front-door-section"]) == 64


def test_manifest_reads_bounded_utf8_source_file(tmp_path):
    source = tmp_path / "door.md"
    source.write_text("Section type et ourlet de porte.", encoding="utf-8")
    result, _ = ingest_manifest(manifest(content_path="door.md"), base_dir=tmp_path)
    assert result.documents[0].text.startswith("Section type")


def test_manifest_blocks_path_traversal_and_disallowed_extensions(tmp_path):
    outside = tmp_path.parent / "outside.md"
    outside.write_text("secret", encoding="utf-8")
    binary = tmp_path / "shape.fcstd"
    binary.write_bytes(b"PK")
    for path in ("../outside.md", "shape.fcstd"):
        try:
            ingest_manifest(manifest(content_path=path), base_dir=tmp_path)
        except ValueError:
            pass
        else:
            raise AssertionError("unsafe ingestion path accepted")


def test_manifest_rejects_unknown_gfe_and_unknown_fields():
    bad_field = manifest()
    bad_field["surprise"] = True
    for payload in (manifest(gfe="GFE99"), bad_field):
        try:
            ingest_manifest(payload)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid ingestion manifest accepted")


def test_answer_query_runs_four_retrievers_and_returns_grounded_citation():
    response = CompositeRAGEngine(snapshot()).query(
        CompositeQuery("q-answer", "Explique la fonction porte GFE13", explicit_gfe=("GFE13",))
    )
    assert response.ready_for_answer and not response.ready_for_geometry
    assert response.context[0].citation_id == "C1"
    assert "section-library-v8" in response.context[0].source_ids
    assert not response.missing_required_retrievers


def test_geometry_plan_is_honestly_blocked_until_specialized_retrievers_exist():
    response = CompositeRAGEngine(snapshot()).query(
        CompositeQuery("q-geo", "Dessine la porte avant gauche", "geometry_plan")
    )
    missing = {item.value for item in response.missing_required_retrievers}
    assert response.ready_for_answer and not response.ready_for_geometry
    assert {"geometry", "parametric", "procedural", "validation"} <= missing


def test_engine_response_is_fully_serializable_and_auditable():
    response = CompositeRAGEngine(snapshot()).query(
        CompositeQuery("q-json", "porte avant gauche GFE13", explicit_gfe=("GFE13",))
    )
    encoded = json.dumps(response.to_dict(), ensure_ascii=False, sort_keys=True)
    assert '"fusion"' in encoded and '"route_plan"' in encoded and '"evidence"' in encoded


def test_evaluation_measures_recall_mrr_blocking_and_determinism():
    cases = (
        EvaluationCase(
            "answer", CompositeQuery("q1", "fonction porte GFE13", explicit_gfe=("GFE13",)),
            ("zone.front_door.left",), False,
        ),
        EvaluationCase(
            "geometry", CompositeQuery("q2", "dessine porte avant gauche", "geometry_plan"),
            ("zone.front_door.left",), True,
        ),
    )
    report = evaluate_engine(CompositeRAGEngine(snapshot()), cases)
    assert report.passed and report.recall_at_k == 1.0
    assert report.mean_reciprocal_rank == 1.0 and report.block_accuracy == 1.0


def test_evaluation_reports_missing_expected_reference():
    report = evaluate_engine(CompositeRAGEngine(snapshot()), (
        EvaluationCase("missing", CompositeQuery("q", "ourlet porte"), ("unknown",)),
    ), minimum_recall=1.0)
    assert not report.passed and any("absente" in item for item in report.failures)


def test_evaluation_rejects_empty_suite():
    try:
        evaluate_engine(CompositeRAGEngine(snapshot()), ())
    except ValueError:
        pass
    else:
        raise AssertionError("empty evaluation suite accepted")


def test_persisted_index_executes_through_read_only_command(tmp_path):
    path = tmp_path / "vehicle-index.json"
    CompositeIndexStore(path).save(snapshot())
    from section_comparison_api import QueryCompositeRAGCommand
    query = {
        "query_id": "q-command", "text": "ourlet porte GFE13",
        "requested_output": "answer", "explicit_gfe": ["GFE13"],
        "allow_inference": False,
    }
    result = QueryCompositeRAGCommand().run(None, params={
        "query_json": json.dumps(query), "index_path": str(path), "limit": 5,
    })
    payload = json.loads(result.message)
    assert result.ok and payload["ready_for_answer"]
    assert payload["context"][0]["citation_id"] == "C1"


def test_command_rejects_missing_or_tampered_index(tmp_path):
    from section_comparison_api import QueryCompositeRAGCommand
    query = json.dumps({"query_id": "q", "text": "porte"})
    for path in (tmp_path / "missing.json", tmp_path / "bad.json"):
        if path.name == "bad.json":
            path.write_text("{}", encoding="utf-8")
        result = QueryCompositeRAGCommand().run(None, params={
            "query_json": query, "index_path": str(path), "limit": 5,
        })
        assert not result.ok
