# -*- coding: utf-8 -*-
"""Étape 14 : packaging runtime reproductible et vérifiable."""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import zipfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.release_bundle import (
    FIXED_ZIP_DATE,
    ReleaseError,
    _validate_archive_names,
    build_release_bundle,
    collect_runtime_files,
    load_release_config,
    validate_package_metadata,
    validate_version_consistency,
    verify_release_bundle,
)


def test_release_config_has_exact_runtime_components():
    config = load_release_config(REPO_ROOT)
    assert config["version"] == "0.1.0"
    assert config["freecad_min"] == "1.1.0"
    assert config["components"] == ["Automotive", "AutomotiveCore", "AdvancedSurface"]
    assert config["license"] == "LGPL-2.1-or-later"
    assert config["repository"] == "https://github.com/ama92140/AutomotiveCAD-"


def test_all_public_versions_are_consistent():
    checked = validate_version_consistency(REPO_ROOT)
    assert checked == [
        "AdvancedSurface/package.xml", "Automotive/Automotive.py",
        "Automotive/package.xml", "AutomotiveCore/automotive_core/__init__.py",
    ]


def test_package_metadata_matches_release_contract():
    assert validate_package_metadata(REPO_ROOT) == [
        "Automotive/package.xml", "AdvancedSurface/package.xml"]


def test_version_mismatch_is_rejected(tmp_path):
    for relative in (
        "release/release.json", "Automotive/package.xml",
        "AdvancedSurface/package.xml", "Automotive/Automotive.py",
        "AutomotiveCore/automotive_core/__init__.py",
    ):
        source = REPO_ROOT / relative
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    text = (tmp_path / "Automotive/package.xml").read_text(encoding="utf-8")
    (tmp_path / "Automotive/package.xml").write_text(
        text.replace("<version>0.1.0</version>", "<version>9.9.9</version>"),
        encoding="utf-8")
    with pytest.raises(ReleaseError, match="Versions incohérentes"):
        validate_version_consistency(tmp_path)


def test_runtime_collection_excludes_dev_and_legacy_content():
    names = [name for _path, name in collect_runtime_files(REPO_ROOT)]
    assert "Mod/Automotive/Init.py" in names
    assert "Mod/AutomotiveCore/automotive_core/agent_bridge.py" in names
    assert "Mod/AdvancedSurface/InitGui.py" in names
    assert not any("/tests/" in name or "/docs/" in name for name in names)
    assert not any("_legacy" in name or "legacy_automotive" in name for name in names)
    assert not any("ColumnAIWorkbench" in name for name in names)
    assert not any("__pycache__" in name or name.endswith(".pyc") for name in names)


def test_dangerous_archive_paths_and_secret_names_are_rejected():
    for name in ("../escape.py", "/absolute.py", "Mod\\bad.py",
                 "Mod/Automotive/.env", "Mod/Automotive/api_key.txt"):
        with pytest.raises(ReleaseError):
            _validate_archive_names(["release-manifest.json", name])


@pytest.fixture
def bundle(tmp_path):
    path = tmp_path / "runtime.zip"
    build_release_bundle(REPO_ROOT, path)
    return path


def test_bundle_verifies_and_contains_required_components(bundle):
    manifest = verify_release_bundle(bundle)
    assert manifest["schema"] == "freecad-automotive-bundle"
    assert manifest["version"] == "0.1.0"
    assert manifest["components"] == ["Automotive", "AutomotiveCore", "AdvancedSurface"]
    assert len(manifest["files"]) > 100
    assert len(manifest["source_commit"]) == 40
    assert isinstance(manifest["source_dirty"], bool)


def test_manifest_hashes_every_payload(bundle):
    with zipfile.ZipFile(bundle) as archive:
        manifest = json.loads(archive.read("release-manifest.json"))
        for record in manifest["files"]:
            data = archive.read(record["path"])
            assert record["size"] == len(data)
            assert record["sha256"] == hashlib.sha256(data).hexdigest()


def test_zip_metadata_is_reproducible(bundle):
    with zipfile.ZipFile(bundle) as archive:
        assert all(info.date_time == FIXED_ZIP_DATE for info in archive.infolist())
        assert archive.namelist() == ["release-manifest.json"] + sorted(
            archive.namelist()[1:])


def test_two_bundles_from_same_tree_are_byte_identical(tmp_path):
    first, second = tmp_path / "one.zip", tmp_path / "two.zip"
    build_release_bundle(REPO_ROOT, first)
    build_release_bundle(REPO_ROOT, second)
    assert first.read_bytes() == second.read_bytes()


def test_strict_release_refuses_dirty_git_tree(tmp_path, monkeypatch):
    import scripts.release_bundle as module
    monkeypatch.setattr(module, "_git_state", lambda root: ("a" * 40, True))
    with pytest.raises(ReleaseError, match="Arbre Git modifié"):
        build_release_bundle(REPO_ROOT, tmp_path / "strict.zip", strict=True)


def test_tampered_payload_is_detected(bundle, tmp_path):
    tampered = tmp_path / "tampered.zip"
    with zipfile.ZipFile(bundle, "r") as source, zipfile.ZipFile(tampered, "w") as target:
        for info in source.infolist():
            data = source.read(info.filename)
            if info.filename == "Mod/Automotive/Init.py":
                data += b"\n# tampered\n"
            target.writestr(info, data)
    with pytest.raises(ReleaseError, match="Taille invalide|Empreinte invalide"):
        verify_release_bundle(tampered)


def test_bundle_contains_no_environment_or_test_secret(bundle):
    with zipfile.ZipFile(bundle) as archive:
        names = archive.namelist()
        assert not any(Path(name).name.startswith(".env") for name in names)
        combined = b"".join(
            archive.read(name) for name in names
            if name.endswith((".py", ".json", ".md", ".xml", ".txt")))
        assert b"DUMMY_ANTHROPIC_TEST_VALUE" not in combined
        assert b"DUMMY_DEEPSEEK_TEST_VALUE" not in combined


def test_license_is_shipped_at_bundle_root(bundle):
    with zipfile.ZipFile(bundle) as archive:
        text = archive.read("LICENSE").decode("utf-8")
    assert "LGPL-2.1-or-later" in text
