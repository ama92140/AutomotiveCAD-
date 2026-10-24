# -*- coding: utf-8 -*-
"""Step 46C: deterministic fusion, corroboration and contradiction gates."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "AutomotiveCore") not in sys.path:
    sys.path.insert(0, str(ROOT / "AutomotiveCore"))

from automotive_core.composite_rag import (
    EvidenceRecord, FusionConfig, RetrieverKind, fuse_evidence,
)


def evidence(record_id, kind, source, rank=1, confidence=1.0, score=1.0,
             entities=("zone.front_door.left",), claims=None, critical=()):
    provenance = {"method": "test", "version": "1"}
    if claims is not None:
        provenance["claims"] = claims
    if critical:
        provenance["critical_claims"] = critical
    return EvidenceRecord(
        record_id, kind, source, "preuve " + record_id, score, rank, confidence,
        tuple(entities), (), (), (), provenance,
    )


def test_three_modalities_with_the_same_entity_are_fused_and_corroborated():
    result = fuse_evidence((
        evidence("lex", RetrieverKind.LEXICAL, "spec"),
        evidence("onto", RetrieverKind.ONTOLOGY, "graph"),
        evidence("space", RetrieverKind.SPATIAL, "geometry"),
    ))
    assert len(result.ranked) == 1
    assert result.ranked[0].corroboration_count == 3
    assert set(result.ranked[0].retrievers) == {
        RetrieverKind.LEXICAL, RetrieverKind.ONTOLOGY, RetrieverKind.SPATIAL
    }


def test_reference_union_is_transitive_across_evidence():
    first = EvidenceRecord(
        "a", RetrieverKind.LEXICAL, "a", "a", 1, 1, 1,
        ("entity.a",), ("object.bridge",), provenance={"method": "x", "version": "1"}
    )
    second = EvidenceRecord(
        "b", RetrieverKind.GEOMETRY, "b", "b", 1, 1, 1,
        (), ("object.bridge",), ("geometry.c",), provenance={"method": "x", "version": "1"}
    )
    third = EvidenceRecord(
        "c", RetrieverKind.VALIDATION, "c", "c", 1, 1, 1,
        (), (), ("geometry.c",), provenance={"method": "x", "version": "1"}
    )
    assert len(fuse_evidence((first, second, third)).ranked) == 1


def test_identical_record_ids_are_deduplicated():
    item = evidence("same", RetrieverKind.LEXICAL, "spec")
    result = fuse_evidence((item, item))
    assert result.input_count == 2 and result.unique_count == 1
    assert not result.contradictions


def test_conflicting_reuse_of_record_id_is_critical_and_blocks():
    result = fuse_evidence((
        evidence("same", RetrieverKind.LEXICAL, "spec"),
        evidence("same", RetrieverKind.SPATIAL, "graph"),
    ))
    assert result.blocked and result.contradictions[0].critical
    assert result.contradictions[0].claim_key == "record_id:same"


def test_noncritical_claim_disagreement_is_reported_without_blocking():
    result = fuse_evidence((
        evidence("a", RetrieverKind.LEXICAL, "spec", claims={"finish.color": "blue"}),
        evidence("b", RetrieverKind.ONTOLOGY, "graph", claims={"finish.color": "red"}),
    ))
    assert len(result.contradictions) == 1
    assert not result.contradictions[0].critical and not result.blocked


def test_dimension_disagreement_blocks_geometry_generation():
    result = fuse_evidence((
        evidence("a", RetrieverKind.PARAMETRIC, "spec", claims={"dimension.gap_mm": 4.0}),
        evidence("b", RetrieverKind.GEOMETRY, "cad", claims={"dimension.gap_mm": 5.0}),
    ))
    assert result.blocked and result.contradictions[0].critical


def test_explicit_critical_claim_also_blocks():
    result = fuse_evidence((
        evidence("a", RetrieverKind.LEXICAL, "spec", claims={"material.grade": "A"}, critical=("material.grade",)),
        evidence("b", RetrieverKind.ONTOLOGY, "graph", claims={"material.grade": "B"}),
    ))
    assert result.blocked


def test_fusion_is_deterministic_and_serializable():
    items = (
        evidence("z", RetrieverKind.LEXICAL, "z", entities=("z",)),
        evidence("a", RetrieverKind.LEXICAL, "a", entities=("a",)),
    )
    first = fuse_evidence(items).to_dict()
    second = fuse_evidence(tuple(reversed(items))).to_dict()
    assert first == second
    assert first["method"] == "weighted_rrf_reference_union_v1"


def test_invalid_fusion_configuration_and_limit_are_rejected():
    for operation in (
        lambda: FusionConfig(rrf_k=0),
        lambda: fuse_evidence((), limit=0),
    ):
        try:
            operation()
        except ValueError:
            pass
        else:
            raise AssertionError("invalid fusion setting accepted")
