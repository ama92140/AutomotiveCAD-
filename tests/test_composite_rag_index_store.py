# -*- coding: utf-8 -*-
"""Step 46D: persistent, versioned and checksummed composite index."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "AutomotiveCore") not in sys.path:
    sys.path.insert(0, str(ROOT / "AutomotiveCore"))

from automotive_core.composite_rag import (
    CompositeIndexSnapshot, CompositeIndexStore, CompositeQuery,
    LexicalDocument, RetrieverKind, route_query,
)
from automotive_core.spatial_ontology import (
    Entity, EntityKind, EvidenceStatus, Frame, Provenance, SpatialGraph,
)


def graph():
    result = SpatialGraph("vehicle-production-index", "vdl-1.0")
    result.add_frame(Frame("vehicle.VODM"))
    result.add_entity(Entity(
        "zone.front_door.left", EntityKind.ZONE, "Porte avant gauche", "vehicle.VODM",
        {
            "gfe_code": "GFE13", "side": "left", "center_mm": [1000, -800, 600],
            "object_names": ["SheetBody_FrontDoorLeft"],
        },
        Provenance(EvidenceStatus.IMPORTED, "cad-release-12", 1.0, "cad_import", "12"),
    ))
    return result


def snapshot(revision=1, index_id="vehicle-rag"):
    return CompositeIndexSnapshot(
        index_id, revision, "2026-08-11T18:00:00+02:00",
        (LexicalDocument(
            "front-door", "Porte avant GFE13",
            "Ourlet et section type de la porte avant gauche.", "spec-door-v4", "4",
            ("zone.front_door.left",), ("SheetBody_FrontDoorLeft",),
        ),), graph(),
    )


def test_index_round_trip_preserves_documents_graph_and_revision(tmp_path):
    store = CompositeIndexStore(tmp_path / "composite-index.json")
    digest = store.save(snapshot())
    loaded = store.load()
    assert loaded.to_payload() == snapshot().to_payload()
    assert len(digest) == 64 and loaded.revision == 1


def test_loaded_index_builds_the_three_real_retrievers(tmp_path):
    store = CompositeIndexStore(tmp_path / "index.json")
    store.save(snapshot())
    query = CompositeQuery(
        "q", "Dessine porte avant gauche GFE13", "geometry_plan", explicit_gfe=("GFE13",)
    )
    evidence = store.load().build_retrievers().retrieve(query, route_query(query))
    assert {item.retriever for item in evidence} == {
        RetrieverKind.LEXICAL, RetrieverKind.VECTOR,
        RetrieverKind.ONTOLOGY, RetrieverKind.SPATIAL
    }


def test_payload_tampering_is_detected_by_checksum(tmp_path):
    path = tmp_path / "index.json"
    store = CompositeIndexStore(path)
    store.save(snapshot())
    envelope = json.loads(path.read_text(encoding="utf-8"))
    envelope["payload"]["revision"] = 99
    path.write_text(json.dumps(envelope), encoding="utf-8")
    try:
        store.load()
    except ValueError as exc:
        assert "checksum" in str(exc)
    else:
        raise AssertionError("tampered index accepted")


def test_update_requires_expected_current_revision(tmp_path):
    store = CompositeIndexStore(tmp_path / "index.json")
    store.save(snapshot())
    try:
        store.save(snapshot(2))
    except ValueError as exc:
        assert "revision" in str(exc)
    else:
        raise AssertionError("unguarded index update accepted")


def test_guarded_revision_update_succeeds(tmp_path):
    store = CompositeIndexStore(tmp_path / "index.json")
    store.save(snapshot())
    store.save(snapshot(2), expected_revision=1)
    assert store.load().revision == 2


def test_revision_must_increase_and_index_identity_cannot_change(tmp_path):
    for candidate, expected in ((snapshot(1), "supérieure"), (snapshot(2, "other"), "index_id")):
        path = tmp_path / ("index-" + expected + ".json")
        store = CompositeIndexStore(path)
        store.save(snapshot())
        try:
            store.save(candidate, expected_revision=1)
        except ValueError as exc:
            assert expected in str(exc)
        else:
            raise AssertionError("unsafe index replacement accepted")


def test_new_store_rejects_nonzero_expected_revision(tmp_path):
    try:
        CompositeIndexStore(tmp_path / "missing.json").save(snapshot(), expected_revision=3)
    except ValueError as exc:
        assert "absente" in str(exc)
    else:
        raise AssertionError("nonexistent revision accepted")


def test_unknown_envelope_fields_and_format_are_rejected(tmp_path):
    path = tmp_path / "bad.json"
    for payload in (
        {"format": "wrong", "format_version": "1", "checksum_sha256": "x", "payload": {}},
        {"format": "automotive-composite-index", "format_version": "1", "checksum_sha256": "x", "payload": {}, "extra": True},
    ):
        path.write_text(json.dumps(payload), encoding="utf-8")
        try:
            CompositeIndexStore(path).load()
        except ValueError:
            pass
        else:
            raise AssertionError("invalid index envelope accepted")


def test_atomic_save_leaves_no_temporary_file(tmp_path):
    path = tmp_path / "index.json"
    CompositeIndexStore(path).save(snapshot())
    assert [item.name for item in tmp_path.iterdir()] == ["index.json"]


def test_empty_snapshot_is_rejected():
    try:
        CompositeIndexSnapshot("id", 1, "now", (), graph())
    except ValueError as exc:
        assert "documents" in str(exc)
    else:
        raise AssertionError("empty snapshot accepted")
