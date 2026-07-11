# -*- coding: utf-8 -*-
"""Construction et vérification d'une archive runtime FreeCAD reproductible."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import zipfile
from pathlib import Path, PurePosixPath

SCHEMA = "freecad-automotive-bundle"
SCHEMA_VERSION = 1
FIXED_ZIP_DATE = (2026, 1, 1, 0, 0, 0)

EXCLUDED_DIRS = {
    ".git", ".github", ".claude", ".idea", ".vscode", "__pycache__",
    "_legacy", "legacy_automotive", "tests", "docs", "App", "Gui",
    "Scripts", "build", "dist",
}
EXCLUDED_NAMES = {
    "CLAUDE.md", "install.sh", "CMakeLists.txt", ".env", ".env.local",
}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".bak", ".tmp", ".log", ".pdb", ".ilk"}
SECRET_NAME_RE = re.compile(
    r"(^|[._-])(secret|credentials?|api[_-]?key|private[_-]?key)([._-]|$)", re.I)


class ReleaseError(Exception):
    pass


def load_release_config(repo_root) -> dict:
    root = Path(repo_root).resolve()
    path = root / "release" / "release.json"
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ReleaseError("Configuration release illisible : %s" % exc)
    required = {"schema", "schema_version", "version", "freecad_min",
                "components", "bundle_prefix", "license", "repository"}
    if set(config) != required:
        raise ReleaseError("Clés release.json inattendues ou manquantes")
    if config["schema"] != "freecad-automotive-release" or config["schema_version"] != 1:
        raise ReleaseError("Schéma release.json non supporté")
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?", config["version"]):
        raise ReleaseError("Version sémantique invalide")
    if config["components"] != ["Automotive", "AutomotiveCore", "AdvancedSurface"]:
        raise ReleaseError("Composants runtime inattendus")
    return config


def validate_version_consistency(repo_root, config=None) -> list:
    root = Path(repo_root).resolve()
    cfg = config or load_release_config(root)
    expected = cfg["version"]
    found = {}
    for component in ("Automotive", "AdvancedSurface"):
        text = (root / component / "package.xml").read_text(encoding="utf-8")
        match = re.search(r"<version>([^<]+)</version>", text)
        found[component + "/package.xml"] = match.group(1).strip() if match else ""
    automotive_py = (root / "Automotive" / "Automotive.py").read_text(encoding="utf-8")
    match = re.search(r'^AUTOMOTIVE_VERSION\s*=\s*["\']([^"\']+)', automotive_py, re.M)
    found["Automotive/Automotive.py"] = match.group(1) if match else ""
    core_py = (root / "AutomotiveCore" / "automotive_core" / "__init__.py").read_text(
        encoding="utf-8")
    match = re.search(r'^__version__\s*=\s*["\']([^"\']+)', core_py, re.M)
    found["AutomotiveCore/automotive_core/__init__.py"] = match.group(1) if match else ""
    mismatches = ["%s=%s" % item for item in found.items() if item[1] != expected]
    if mismatches:
        raise ReleaseError("Versions incohérentes (attendu %s) : %s" % (
            expected, ", ".join(mismatches)))
    return sorted(found)


def validate_package_metadata(repo_root, config=None) -> list:
    root = Path(repo_root).resolve()
    cfg = config or load_release_config(root)
    checked = []
    for component in ("Automotive", "AdvancedSurface"):
        relative = "%s/package.xml" % component
        text = (root / relative).read_text(encoding="utf-8")
        expected = {
            "version": cfg["version"], "freecadmin": cfg["freecad_min"],
            "license": cfg["license"],
        }
        for tag, value in expected.items():
            if not re.search(r"<%s>%s</%s>" % (
                    tag, re.escape(value), tag), text):
                raise ReleaseError("Métadonnée %s incohérente dans %s" % (tag, relative))
        if ('<url type="repository">%s</url>' % cfg["repository"]) not in text:
            raise ReleaseError("URL repository incohérente dans %s" % relative)
        checked.append(relative)
    return checked


def collect_runtime_files(repo_root, config=None) -> list:
    root = Path(repo_root).resolve()
    cfg = config or load_release_config(root)
    entries = []
    for component in cfg["components"]:
        base = root / component
        if not base.is_dir():
            raise ReleaseError("Composant absent : %s" % component)
        for path in sorted(base.rglob("*")):
            if not path.is_file() or path.is_symlink():
                continue
            relative = path.relative_to(root)
            if any(part in EXCLUDED_DIRS for part in relative.parts):
                continue
            if path.name in EXCLUDED_NAMES or path.suffix.lower() in EXCLUDED_SUFFIXES:
                continue
            if SECRET_NAME_RE.search(path.name):
                raise ReleaseError("Nom de fichier sensible refusé : %s" % relative)
            arcname = PurePosixPath(cfg["bundle_prefix"], *relative.parts).as_posix()
            entries.append((path, arcname))
    license_path = root / "LICENSE"
    if not license_path.is_file():
        raise ReleaseError("Fichier LICENSE absent")
    entries.append((license_path, "LICENSE"))
    arcnames = [arcname for _path, arcname in entries]
    if len(arcnames) != len(set(arcnames)):
        raise ReleaseError("Collision de chemins dans le bundle")
    return sorted(entries, key=lambda item: item[1])


def build_release_bundle(repo_root, output_path=None, strict: bool = False) -> str:
    root = Path(repo_root).resolve()
    config = load_release_config(root)
    validate_version_consistency(root, config)
    validate_package_metadata(root, config)
    entries = collect_runtime_files(root, config)
    output = (Path(output_path).resolve() if output_path else
              root / "dist" / ("freecad-automotive-%s.zip" % config["version"]))
    output.parent.mkdir(parents=True, exist_ok=True)
    file_records = []
    payloads = []
    for path, arcname in entries:
        data = path.read_bytes()
        payloads.append((arcname, data))
        file_records.append({
            "path": arcname, "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        })
    source_commit, source_dirty = _git_state(root)
    if strict and source_dirty:
        raise ReleaseError("Arbre Git modifié : commit requis avant un bundle strict")
    manifest = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "version": config["version"],
        "freecad_min": config["freecad_min"],
        "license": config["license"],
        "repository": config["repository"],
        "components": list(config["components"]),
        "source_commit": source_commit,
        "source_dirty": source_dirty,
        "files": file_records,
    }
    manifest_bytes = (json.dumps(manifest, ensure_ascii=False, indent=2,
                                 sort_keys=True) + "\n").encode("utf-8")
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED,
                         compresslevel=9) as archive:
        _write_entry(archive, "release-manifest.json", manifest_bytes)
        for arcname, data in payloads:
            _write_entry(archive, arcname, data)
    verify_release_bundle(output)
    return str(output)


def verify_release_bundle(path) -> dict:
    bundle = Path(path).resolve()
    try:
        with zipfile.ZipFile(bundle, "r") as archive:
            names = archive.namelist()
            _validate_archive_names(names)
            manifest = json.loads(archive.read("release-manifest.json").decode("utf-8"))
            if manifest.get("schema") != SCHEMA or manifest.get("schema_version") != SCHEMA_VERSION:
                raise ReleaseError("Manifest bundle non supporté")
            records = manifest.get("files")
            if not isinstance(records, list):
                raise ReleaseError("Liste files absente du manifest")
            expected_names = {"release-manifest.json"}
            for record in records:
                name = record.get("path", "")
                expected_names.add(name)
                data = archive.read(name)
                if len(data) != record.get("size"):
                    raise ReleaseError("Taille invalide : %s" % name)
                if hashlib.sha256(data).hexdigest() != record.get("sha256"):
                    raise ReleaseError("Empreinte invalide : %s" % name)
            if set(names) != expected_names:
                raise ReleaseError("Contenu archive différent du manifest")
            for required in (
                "Mod/Automotive/Init.py", "Mod/Automotive/InitGui.py",
                "Mod/Automotive/package.xml",
                "Mod/AutomotiveCore/automotive_core/__init__.py",
                "Mod/AdvancedSurface/Init.py", "Mod/AdvancedSurface/InitGui.py",
                "Mod/AdvancedSurface/package.xml", "LICENSE",
            ):
                if required not in names:
                    raise ReleaseError("Fichier runtime requis absent : %s" % required)
            return manifest
    except ReleaseError:
        raise
    except Exception as exc:
        raise ReleaseError("Bundle illisible : %s" % exc)


def _validate_archive_names(names) -> None:
    if len(names) != len(set(names)):
        raise ReleaseError("Entrées dupliquées dans l'archive")
    for name in names:
        pure = PurePosixPath(name)
        if pure.is_absolute() or ".." in pure.parts or "\\" in name:
            raise ReleaseError("Chemin archive dangereux : %s" % name)
        if any(part in EXCLUDED_DIRS for part in pure.parts):
            raise ReleaseError("Répertoire interdit dans l'archive : %s" % name)
        if SECRET_NAME_RE.search(pure.name) or pure.name in EXCLUDED_NAMES:
            raise ReleaseError("Fichier sensible/interdit dans l'archive : %s" % name)


def _write_entry(archive, name: str, data: bytes) -> None:
    info = zipfile.ZipInfo(name, FIXED_ZIP_DATE)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o100644 << 16
    archive.writestr(info, data)


def _git_state(root: Path) -> tuple:
    try:
        value = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=str(root),
            stderr=subprocess.DEVNULL, text=True, timeout=3).strip()
        commit = value if re.fullmatch(r"[0-9a-f]{40}", value) else ""
        status = subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=str(root),
            stderr=subprocess.DEVNULL, text=True, timeout=3)
        return commit, bool(status.strip())
    except Exception:
        return "", None
