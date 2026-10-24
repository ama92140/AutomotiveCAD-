# -*- coding: utf-8 -*-
"""Step 46E: local automotive vector encoding and retrieval."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "AutomotiveCore") not in sys.path:
    sys.path.insert(0, str(ROOT / "AutomotiveCore"))

from automotive_core.composite_rag import (
    AutomotiveHashingEncoder, AutomotiveVectorRetriever, CompositeQuery,
    LexicalDocument, RetrieverKind, VectorDocument, fuse_evidence,
)


def documents():
    return (
        VectorDocument(
            "door-hem", "Ourlet de porte", "Repli périphérique de l'ouvrant GFE13.",
            "door-spec-v5", "5", ("zone.front_door.left",),
            ("SheetBody_FrontDoorLeft",), ("TopoSig_Hem",),
        ),
        VectorDocument(
            "roof", "Pavillon", "Tôlerie emboutie GFE11 et continuité du panneau.",
            "roof-spec-v2", "2", ("zone.roof",), ("SheetBody_Roof",),
        ),
        VectorDocument(
            "seal", "Lécheur de vitre", "Garniture d'étanchéité GFE32 du vitrage.",
            "seal-spec-v3", "3", ("component.belt_seal",), ("Seal_Belt",),
        ),
    )


def test_semantic_automotive_aliases_retrieve_hem_without_exact_keyword():
    result = AutomotiveVectorRetriever(documents()).retrieve(
        CompositeQuery("q", "sertissage de l'ouvrant")
    )
    assert result[0].record_id == "vector:door-hem"


def test_gfe_family_guides_vector_ranking():
    result = AutomotiveVectorRetriever(documents()).retrieve(
        CompositeQuery("q", "fonction tôlerie", explicit_gfe=("GFE11",))
    )
    assert result[0].record_id == "vector:roof"


def test_seal_and_glazing_concepts_cross_the_vocabulary_gap():
    result = AutomotiveVectorRetriever(documents()).retrieve(
        CompositeQuery("q", "joint de vitre")
    )
    assert result[0].record_id == "vector:seal"


def test_vector_evidence_preserves_cad_references_and_encoder_provenance():
    item = AutomotiveVectorRetriever(documents()).retrieve(
        CompositeQuery("q", "ourlet porte")
    )[0]
    assert item.retriever == RetrieverKind.VECTOR
    assert item.geometry_refs == ("TopoSig_Hem",)
    assert item.provenance["method"] == "cosine_sparse_hashing"
    assert item.provenance["version"] == AutomotiveHashingEncoder.version
    assert len(item.provenance["sha256"]) == 64


def test_vector_scores_are_normalized_and_order_is_deterministic():
    retriever = AutomotiveVectorRetriever(documents())
    query = CompositeQuery("q", "porte ouvrant section")
    first = retriever.retrieve(query)
    second = retriever.retrieve(query)
    assert first == second and first[0].score == 1.0
    assert all(0 < item.score <= 1 for item in first)


def test_encoder_produces_normalized_sparse_vectors():
    vector = AutomotiveHashingEncoder(256).encode("Porte avant gauche GFE13")
    norm = sum(value * value for value in vector.values()) ** 0.5
    assert abs(norm - 1.0) < 1e-12
    assert len(vector) < 256


def test_encoder_is_accent_and_case_stable():
    encoder = AutomotiveHashingEncoder()
    assert encoder.encode("ÉTANCHÉITÉ") == encoder.encode("etancheite")


def test_vector_and_lexical_evidence_fuse_through_entity_reference():
    lexical = LexicalDocument(
        "door", "Porte", "Ourlet", "spec", entity_ids=("zone.front_door.left",)
    )
    vector = AutomotiveVectorRetriever.from_lexical_documents((lexical,)).retrieve(
        CompositeQuery("q", "sertissage ouvrant")
    )[0]
    from automotive_core.composite_rag import LexicalBM25Retriever
    lexical_evidence = LexicalBM25Retriever((lexical,)).retrieve(
        CompositeQuery("q2", "ourlet")
    )[0]
    fused = fuse_evidence((vector, lexical_evidence))
    assert len(fused.ranked) == 1 and fused.ranked[0].corroboration_count == 2


def test_from_lexical_documents_preserves_identity_and_constraints():
    lexical = LexicalDocument(
        "d", "Titre", "Section porte", "source", "7", ("entity",),
        ("Body",), ("constraint",),
    )
    item = AutomotiveVectorRetriever.from_lexical_documents((lexical,)).documents[0]
    assert item.entity_ids == ("entity",) and item.constraint_ids == ("constraint",)
    assert item.version == "7"


def test_invalid_vector_inputs_are_rejected():
    operations = (
        lambda: AutomotiveHashingEncoder(64),
        lambda: AutomotiveVectorRetriever(()),
        lambda: AutomotiveVectorRetriever((documents()[0], documents()[0])),
        lambda: AutomotiveHashingEncoder().encode(" "),
    )
    for operation in operations:
        try:
            operation()
        except ValueError:
            pass
        else:
            raise AssertionError("invalid vector input accepted")
