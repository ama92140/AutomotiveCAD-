# -*- coding: utf-8 -*-
"""Step 46B: executable local retrievers sharing one evidence contract."""
import copy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for entry in (str(ROOT / "AutomotiveCore"), str(ROOT / "Automotive")):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from automotive_core.composite_rag import (
    CompositeQuery,
    AutomotiveVectorRetriever,
    LexicalBM25Retriever,
    LexicalDocument,
    LocalCompositeRetrievers,
    OntologyRetriever,
    RetrieverKind,
    SpatialRetriever,
    route_query,
    validate_evidence_payload,
)
from automotive_core.spatial_ontology import (
    Constraint,
    ConstraintKind,
    Entity,
    EntityKind,
    EvidenceStatus,
    Frame,
    Provenance,
    Relation,
    RelationKind,
    SpatialGraph,
)


def graph():
    result = SpatialGraph("vehicle-side-demo", "vdl-1.0")
    result.add_frame(Frame("vehicle.VODM"))
    provenance = Provenance(
        EvidenceStatus.IMPORTED, "vehicle-demo-v3", 0.95, "fixture_import", "3"
    )
    result.add_entity(Entity(
        "zone.front_door.left", EntityKind.ZONE, "Porte avant gauche",
        "vehicle.VODM", {
            "gfe_code": "GFE13", "zone_role": "front_door", "side": "left",
            "center_mm": [1000, -800, 600],
            "bbox_mm": [900, -900, 400, 1100, -700, 800],
            "object_names": ["SheetBody_FrontDoorLeft"],
            "geometry_refs": ["TopoSig_FrontDoorBeltLeft"],
        }, provenance,
    ))
    result.add_entity(Entity(
        "component.joint.front_door.left", EntityKind.COMPONENT,
        "Joint de porte avant gauche", "vehicle.VODM", {
            "gfe_code": "GFE32", "side": "left", "center_mm": [1010, -805, 610],
            "object_names": ["Seal_FrontDoorLeft"],
        }, provenance,
    ))
    result.add_entity(Entity(
        "zone.rear_door.right", EntityKind.ZONE, "Porte arrière droite",
        "vehicle.VODM", {
            "gfe_code": "GFE13", "zone_role": "rear_door", "side": "right",
            "center_mm": [-400, 800, 600],
            "object_names": ["SheetBody_RearDoorRight"],
        }, provenance,
    ))
    result.add_relation(Relation(
        "zone.front_door.left", RelationKind.CONNECTED_TO,
        "component.joint.front_door.left", "vehicle.VODM", provenance=provenance,
    ))
    result.add_constraint(Constraint(
        "constraint.front_door_seal", ConstraintKind.HARD,
        RelationKind.CONNECTED_TO, "zone.front_door.left",
        "component.joint.front_door.left", "validate_seal_interface",
        unit="boolean", provenance=provenance,
    ))
    return result


def corpus():
    return (
        LexicalDocument(
            "door-hem", "Ourlet de porte GFE13",
            "Construction de l'ourlet périphérique de porte avec contrôle du jeu.",
            "spec-sheet-v7", "7", ("zone.front_door.left",),
            ("SheetBody_FrontDoorLeft",), ("constraint.front_door_seal",),
        ),
        LexicalDocument(
            "roof-section", "Section de pavillon GFE11",
            "Section type du pavillon et contrôle de continuité de surface.",
            "spec-roof-v2", "2", ("zone.roof",),
        ),
    )


def vector_retriever():
    return AutomotiveVectorRetriever.from_lexical_documents(corpus())


def test_bm25_ranks_the_exact_automotive_document_first():
    query = CompositeQuery("q-bm25", "ourlet porte GFE13")
    evidence = LexicalBM25Retriever(corpus()).retrieve(query)
    assert evidence[0].record_id == "lex:door-hem"
    assert evidence[0].score == 1.0 and evidence[0].rank == 1


def test_bm25_evidence_has_traceable_source_and_content_hash():
    item = LexicalBM25Retriever(corpus()).retrieve(
        CompositeQuery("q-source", "pavillon GFE11")
    )[0]
    assert item.source_id == "spec-roof-v2"
    assert item.provenance["method"] == "bm25"
    assert len(item.provenance["sha256"]) == 64


def test_bm25_rejects_duplicate_document_identifiers():
    document = corpus()[0]
    try:
        LexicalBM25Retriever((document, document))
    except ValueError as exc:
        assert "dupliqué" in str(exc)
    else:
        raise AssertionError("duplicate lexical documents accepted")


def test_ontology_retrieval_expands_relations_and_constraints():
    item = OntologyRetriever(graph()).retrieve(
        CompositeQuery("q-onto", "interface GFE13 joint", explicit_gfe=("GFE13",))
    )[0]
    assert item.retriever == RetrieverKind.ONTOLOGY
    assert "zone.front_door.left" in item.entity_ids
    assert "component.joint.front_door.left" in item.entity_ids
    assert "constraint.front_door_seal" in item.constraint_ids


def test_spatial_words_filter_the_actual_entity_properties():
    evidence = SpatialRetriever(graph()).retrieve(
        CompositeQuery("q-space", "porte avant gauche")
    )
    by_entity = {item.entity_ids[0]: item for item in evidence}
    assert by_entity["zone.front_door.left"].score > by_entity["zone.rear_door.right"].score


def test_spatial_anchor_radius_excludes_remote_entities_and_reports_distance():
    evidence = SpatialRetriever(graph()).retrieve(
        CompositeQuery("q-radius", "porte"), anchor_mm=(1000, -800, 600), radius_mm=30
    )
    assert {item.entity_ids[0] for item in evidence} == {
        "zone.front_door.left", "component.joint.front_door.left"
    }
    assert "distance_mm=0.0" in evidence[0].content


def test_all_retrievers_emit_the_same_validated_evidence_schema():
    query = CompositeQuery("q-schema", "porte avant gauche GFE13", explicit_gfe=("GFE13",))
    retrievers = (
        LexicalBM25Retriever(corpus()), vector_retriever(),
        OntologyRetriever(graph()), SpatialRetriever(graph())
    )
    for retriever in retrievers:
        for item in retriever.retrieve(query):
            assert validate_evidence_payload(item.to_dict()) == item


def test_local_composite_executor_runs_all_available_routed_retrievers():
    query = CompositeQuery(
        "q-composite", "Dessine la porte avant gauche GFE13", "geometry_plan",
        explicit_gfe=("GFE13",),
    )
    bundle = LocalCompositeRetrievers(
        LexicalBM25Retriever(corpus()), OntologyRetriever(graph()), SpatialRetriever(graph()),
        vector_retriever(),
    )
    kinds = {item.retriever for item in bundle.retrieve(query, route_query(query))}
    assert kinds == {
        RetrieverKind.LEXICAL, RetrieverKind.VECTOR,
        RetrieverKind.ONTOLOGY, RetrieverKind.SPATIAL,
    }


def test_missing_required_local_retriever_is_a_hard_failure_and_graph_is_unchanged():
    source_graph = graph()
    before = copy.deepcopy(source_graph.to_dict())
    query = CompositeQuery("q-missing", "zone avant gauche GFE13", explicit_gfe=("GFE13",))
    try:
        LocalCompositeRetrievers(
            lexical=LexicalBM25Retriever(corpus()), vector=vector_retriever()
        ).retrieve(
            query, route_query(query)
        )
    except ValueError as exc:
        assert "ontology" in str(exc)
    else:
        raise AssertionError("required local retriever silently skipped")
    assert source_graph.to_dict() == before
