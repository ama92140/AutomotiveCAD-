# -*- coding: utf-8 -*-
"""Étape 15 : infrastructure i18n FR/EN du dock IA."""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
AUTOMOTIVE_ROOT = REPO_ROOT / "Automotive"
if str(AUTOMOTIVE_ROOT) not in sys.path:
    sys.path.insert(0, str(AUTOMOTIVE_ROOT))

import i18n


@pytest.fixture(autouse=True)
def _reset_language():
    i18n.set_language_override(None)
    i18n._CACHE.clear()
    yield
    i18n.set_language_override(None)
    i18n._CACHE.clear()


def test_available_languages_are_french_and_english():
    assert i18n.available_languages() == ["en", "fr"]


def test_catalog_schemas_and_source_keys_match():
    fr = i18n.load_catalog("fr")
    en = i18n.load_catalog("en")
    assert fr["schema"] == en["schema"] == "automotive-i18n"
    assert fr["schema_version"] == en["schema_version"] == 1
    assert set(fr["messages"]) == set(en["messages"]) == {"AIDomainDock"}
    assert set(fr["messages"]["AIDomainDock"]) == set(en["messages"]["AIDomainDock"])


def test_french_is_source_language():
    i18n.set_language_override("fr")
    assert i18n.tr("AIDomainDock", "Envoyer") == "Envoyer"
    assert i18n.tr("AIDomainDock", "Ergonomie") == "Ergonomie"


def test_english_translation_and_placeholders():
    i18n.set_language_override("en-US")
    assert i18n.tr("AIDomainDock", "Envoyer") == "Send"
    text = i18n.tr(
        "AIDomainDock",
        "Document : {document} | Véhicule : {vehicle} | Domaine actif : {domain}",
        document="Doc", vehicle="Car", domain="Ergonomics")
    assert text == "Document: Doc | Vehicle: Car | Active domain: Ergonomics"


def test_unknown_message_falls_back_to_source():
    i18n.set_language_override("en")
    assert i18n.tr("Unknown", "Texte métier non traduit") == "Texte métier non traduit"


def test_invalid_or_unavailable_language_is_rejected():
    with pytest.raises(i18n.TranslationError):
        i18n.set_language_override("../../evil")
    with pytest.raises(i18n.TranslationError, match="non disponible"):
        i18n.set_language_override("de")


def test_environment_override_is_supported(monkeypatch):
    monkeypatch.setenv("AUTOMOTIVE_LANGUAGE", "en_GB")
    assert i18n.current_language() == "en"


def test_every_literal_dock_translation_exists_in_both_catalogs():
    path = AUTOMOTIVE_ROOT / "ui" / "docks" / "ai_domain_dock.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    sources = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
            continue
        if node.func.id != "tr" or len(node.args) < 2:
            continue
        context, source = node.args[:2]
        if (isinstance(context, ast.Constant) and context.value == "AIDomainDock"
                and isinstance(source, ast.Constant) and isinstance(source.value, str)):
            sources.add(source.value)
    assert len(sources) >= 45
    for language in ("fr", "en"):
        messages = i18n.load_catalog(language)["messages"]["AIDomainDock"]
        assert sources <= set(messages), sorted(sources - set(messages))


def test_i18n_module_has_no_freecad_or_gui_dependency():
    path = AUTOMOTIVE_ROOT / "i18n.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.append(node.module)
    assert "FreeCAD" not in imports and "FreeCADGui" not in imports


def test_catalogs_are_packaged_by_cmake_and_release_bundle(tmp_path):
    cmake = (AUTOMOTIVE_ROOT / "CMakeLists.txt").read_text(encoding="utf-8")
    assert "translations" in cmake
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    from scripts.release_bundle import build_release_bundle
    import zipfile
    bundle = tmp_path / "i18n.zip"
    build_release_bundle(REPO_ROOT, bundle)
    with zipfile.ZipFile(bundle) as archive:
        names = set(archive.namelist())
    assert "Mod/Automotive/translations/Automotive_fr.json" in names
    assert "Mod/Automotive/translations/Automotive_en.json" in names


def test_initgui_registers_translation_path_before_locale_update():
    text = (AUTOMOTIVE_ROOT / "InitGui.py").read_text(encoding="utf-8")
    assert "Gui.addLanguagePath(_translations_dir)" in text
    assert text.index("Gui.addLanguagePath(_translations_dir)") < text.index("Gui.updateLocale()")
