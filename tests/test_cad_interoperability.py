# -*- coding: utf-8 -*-
"""Étape 21 : détection, import et audit des fichiers CAO."""
from __future__ import annotations
import ast, hashlib, json, sys, uuid
from pathlib import Path

import pytest
App = pytest.importorskip("FreeCAD")
Part = pytest.importorskip("Part")
pytest.importorskip("Mesh")
ROOT = Path(__file__).resolve().parents[1]
for extra in (ROOT, ROOT / "Automotive", ROOT / "AutomotiveCore"):
    if str(extra) not in sys.path: sys.path.insert(0, str(extra))

import automotive_api  # noqa: F401
from automotive_core.command_api import CommandAPI
from automotive_core.transactions import TransactionGuard
from core.io.cad_import import (
    audit_imported_object, format_catalog, import_cad_file, probe_cad_file,
)

pytestmark = pytest.mark.freecad


@pytest.fixture
def doc():
    value = App.newDocument("Import_%s" % uuid.uuid4().hex[:8]); value.UndoMode = 1
    yield value
    try: App.closeDocument(value.Name)
    except Exception: pass


def _brep(path):
    shape = Part.makeBox(10, 20, 30); shape.exportBrep(str(path)); return shape


def _step(doc, path):
    obj = doc.addObject("Part::Feature", "StepSource"); obj.Shape = Part.makeCylinder(5, 20)
    Part.export([obj], str(path)); return obj


def _stl(path):
    Part.makeBox(10, 20, 30).exportStl(str(path))


def test_catalog_covers_neutral_mesh_native_and_proprietary():
    rows = {row["extension"]: row for row in format_catalog()}
    assert rows[".step"]["status"] == "SUPPORTED"
    assert rows[".stl"]["status"] == "SUPPORTED"
    assert rows[".fcstd"]["status"] == "OPEN_ONLY"
    assert rows[".catpart"]["status"] == "EXTERNAL_TRANSLATOR_REQUIRED"


def test_catalog_declares_common_proprietary_formats_honestly():
    rows = {row["extension"] for row in format_catalog()
            if row["status"] == "EXTERNAL_TRANSLATOR_REQUIRED"}
    assert {".catpart", ".catproduct", ".sldprt", ".sldasm", ".prt",
            ".x_t", ".x_b", ".jt", ".3dxml"}.issubset(rows)


def test_probe_returns_hash_size_and_basename(tmp_path):
    path = tmp_path / "part.brep"; _brep(path)
    report = probe_cad_file(path)
    assert report["format"] == "BREP" and report["importable"]
    assert report["file_name"] == "part.brep" and report["size_bytes"] > 0
    assert report["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()


def test_probe_is_case_insensitive(tmp_path):
    path = tmp_path / "BODY.BRP"; _brep(path)
    assert probe_cad_file(path)["format"] == "BREP"


def test_probe_rejects_url_and_missing_file(tmp_path):
    with pytest.raises(ValueError, match="URL"):
        probe_cad_file("https://example.com/model.step")
    with pytest.raises(FileNotFoundError):
        probe_cad_file(tmp_path / "missing.step")


def test_probe_enforces_size_limit(tmp_path):
    path = tmp_path / "large.brep"; _brep(path)
    with pytest.raises(ValueError, match="limite"):
        probe_cad_file(path, max_size_mb=0.000001)


def test_unknown_format_is_detected_not_importable(tmp_path):
    path = tmp_path / "model.xyzcad"; path.write_text("unknown", encoding="utf-8")
    report = probe_cad_file(path)
    assert report["status"] == "UNSUPPORTED" and not report["importable"]


def test_proprietary_native_file_requires_external_translator(doc, tmp_path):
    path = tmp_path / "body.CATPart"; path.write_bytes(b"dummy")
    assert probe_cad_file(path)["status"] == "EXTERNAL_TRANSLATOR_REQUIRED"
    with pytest.raises(ValueError, match="licencié"):
        import_cad_file(doc, path)
    dry = CommandAPI(doc).run_command("AUTO_ImportCADFile", {"path": str(path),
        "name": "Forbidden", "max_size_mb": 10}, dry_run=True)
    assert not dry.ok and doc.getObject("Forbidden") is None


def test_fcstd_is_open_only_not_merged(doc, tmp_path):
    path = tmp_path / "native.FCStd"; doc.saveCopy(str(path))
    assert probe_cad_file(path)["status"] == "OPEN_ONLY"
    with pytest.raises(ValueError, match="ouvert"):
        import_cad_file(doc, path)


def test_import_brep_creates_exact_shape_with_provenance(doc, tmp_path):
    path = tmp_path / "box.brep"; _brep(path)
    obj = import_cad_file(doc, path, "ImportedBox")
    assert obj.TypeId == "Part::Feature" and obj.Shape.Volume == pytest.approx(6000)
    assert obj.ImportFormat == "BREP" and obj.SourceFileName == "box.brep"
    assert len(obj.SourceSHA256) == 64


def test_import_never_persists_full_source_path(doc, tmp_path):
    secret = tmp_path / "ClientSecret"; secret.mkdir()
    path = secret / "part.brep"; _brep(path)
    obj = import_cad_file(doc, path)
    values = " ".join(str(getattr(obj, name, "")) for name in obj.PropertiesList)
    assert str(secret) not in values and obj.SourceFileName == "part.brep"


def test_import_step_geometry(doc, tmp_path):
    path = tmp_path / "cylinder.step"; _step(doc, path)
    imported = import_cad_file(doc, path, "ImportedSTEP")
    assert imported.ImportFormat == "STEP" and imported.Shape.Volume > 1500


def test_import_stl_as_mesh(doc, tmp_path):
    path = tmp_path / "box.stl"; _stl(path)
    imported = import_cad_file(doc, path, "ImportedMesh")
    assert imported.TypeId == "Mesh::Feature" and imported.Mesh.CountFacets > 0
    assert imported.ImportFormat == "STL"


def test_brep_audit_reports_topology_and_volume(doc, tmp_path):
    path = tmp_path / "box.brep"; _brep(path)
    report = audit_imported_object(import_cad_file(doc, path))
    assert report["valid"] and report["representation"] == "brep"
    assert report["metrics"]["solids"] == 1 and report["metrics"]["faces"] == 6
    assert report["metrics"]["volume_mm3"] == pytest.approx(6000)


def test_mesh_audit_reports_facets_and_points(doc, tmp_path):
    path = tmp_path / "box.stl"; _stl(path)
    report = audit_imported_object(import_cad_file(doc, path))
    assert report["valid"] and report["representation"] == "mesh"
    assert report["metrics"]["facets"] > 0 and report["metrics"]["points"] > 0


def test_audit_rejects_object_without_import_provenance(doc):
    obj = doc.addObject("Part::Feature", "Native"); obj.Shape = Part.makeBox(1, 1, 1)
    with pytest.raises(ValueError, match="passerelle"):
        audit_imported_object(obj)


def test_command_api_exposes_step21_commands(doc):
    names = {tool["name"] for tool in CommandAPI(doc).list_tools()}
    assert {"AUTO_ListCADFormats", "AUTO_ProbeCADFile", "AUTO_ImportCADFile",
            "AUTO_AuditImportedGeometry"}.issubset(names)


def test_command_api_probe_dry_run_import_and_audit(doc, tmp_path):
    path = tmp_path / "box.brep"; _brep(path); api = CommandAPI(doc)
    probe = api.run_command("AUTO_ProbeCADFile", {"path": str(path), "max_size_mb": 10})
    assert probe.ok and json.loads(probe.message)["format"] == "BREP"
    before = len(doc.Objects)
    dry = api.run_command("AUTO_ImportCADFile", {"path": str(path),
        "name": "Imported", "max_size_mb": 10}, dry_run=True)
    assert dry.ok and dry.would_create == ["Imported"] and len(doc.Objects) == before
    imported = api.run_command("AUTO_ImportCADFile", {"path": str(path),
        "name": "Imported", "max_size_mb": 10})
    assert imported.ok
    audit = api.run_command("AUTO_AuditImportedGeometry", targets=["Imported"])
    assert audit.ok and json.loads(audit.message)["valid"]


def test_import_command_is_undoable_and_persists_on_reload(doc, tmp_path):
    path = tmp_path / "box.brep"; _brep(path)
    report = CommandAPI(doc).run_command("AUTO_ImportCADFile", {"path": str(path),
        "name": "Imported", "max_size_mb": 10})
    assert report.ok and doc.getObject("Imported") is not None
    doc.undo(); assert doc.getObject("Imported") is None
    doc.redo(); assert doc.getObject("Imported") is not None
    saved = tmp_path / "imported.FCStd"; doc.saveCopy(str(saved))
    reopened = App.openDocument(str(saved))
    try: assert reopened.getObject("Imported").SourceFileName == "box.brep"
    finally: App.closeDocument(reopened.Name)


def test_import_core_has_no_gui_network_or_external_process():
    path = ROOT / "Automotive/core/io/cad_import.py"
    tree = ast.parse(path.read_text(encoding="utf-8")); imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import): imports.extend(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module: imports.append(node.module)
    assert not {"FreeCADGui", "requests", "urllib", "socket", "subprocess"}.intersection(imports)
