# -*- coding: utf-8 -*-
from __future__ import annotations
import json,sys
from pathlib import Path
import pytest
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from scripts.release_bundle import ReleaseError,build_release_bundle,verify_release_bundle
from scripts.windows_release import REQUIRED,_safe_destination,audit_isolated_install,file_sha256,main,prepare_isolated_install

@pytest.fixture
def bundle(tmp_path):
    path=tmp_path/"runtime.zip";build_release_bundle(ROOT,path);return path
def test_safe_destination_stays_below_root(tmp_path):
    assert _safe_destination(tmp_path,"Mod/Automotive/Init.py")==tmp_path/"Mod/Automotive/Init.py"
def test_safe_destination_rejects_traversal(tmp_path):
    for name in ("../escape","/absolute","Mod\\escape"):
        with pytest.raises(ReleaseError):_safe_destination(tmp_path,name)
def test_prepare_extracts_verified_bundle(bundle,tmp_path):
    audit=prepare_isolated_install(bundle,tmp_path/"install")
    assert audit["valid"] and audit["components"]==["Automotive","AutomotiveCore","AdvancedSurface"]
def test_install_contains_all_bootstrap_files(bundle,tmp_path):
    destination=tmp_path/"install";prepare_isolated_install(bundle,destination)
    assert all((destination/"Mod"/relative).is_file() for relative in REQUIRED)
def test_install_file_count_matches_manifest(bundle,tmp_path):
    manifest=verify_release_bundle(bundle);audit=prepare_isolated_install(bundle,tmp_path/"install")
    assert audit["file_count"]==sum(r["path"].startswith("Mod/") for r in manifest["files"])
def test_nonempty_destination_is_refused(bundle,tmp_path):
    destination=tmp_path/"install";destination.mkdir();(destination/"keep.txt").write_text("x")
    with pytest.raises(ReleaseError,match="non vide"):prepare_isolated_install(bundle,destination)
def test_clean_replaces_existing_destination(bundle,tmp_path):
    destination=tmp_path/"install";destination.mkdir();junk=destination/"junk.txt";junk.write_text("x")
    assert prepare_isolated_install(bundle,destination,clean=True)["valid"] and not junk.exists()
def test_audit_detects_missing_required_file(bundle,tmp_path):
    destination=tmp_path/"install";prepare_isolated_install(bundle,destination);(destination/"Mod/Automotive/Init.py").unlink()
    audit=audit_isolated_install(destination/"Mod");assert not audit["valid"] and "Init.py" in audit["issues"][0]
def test_sha256_is_stable(tmp_path):
    path=tmp_path/"payload";path.write_bytes(b"automotive")
    assert file_sha256(path)=="812df4136a77ca7a4ff72ab9e4a4f2deabeeb21817f6e25718582fd412d8e8e8"
def test_windows_cli_prepares_copy(bundle,tmp_path,capsys):
    destination=tmp_path/"install";assert main([str(bundle),str(destination)])==0
    output=capsys.readouterr().out;assert "WINDOWS_INSTALL_PREPARED_OK" in output
    payload=next(line for line in output.splitlines() if line.lstrip().startswith("{"))
    assert json.loads(payload)["valid"]
