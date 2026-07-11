# -*- coding: utf-8 -*-
"""Traduction UI Automotive : Qt d'abord, catalogue JSON de repli ensuite."""

from __future__ import annotations

import json
import locale
import os
import re
from pathlib import Path

_ROOT = Path(__file__).resolve().parent
TRANSLATIONS_DIR = _ROOT / "translations"
_LANGUAGE_OVERRIDE = None
_CACHE = {}
_LANG_RE = re.compile(r"^[a-z]{2}(?:_[A-Z]{2})?$")


class TranslationError(Exception):
    pass


def set_language_override(language=None) -> None:
    """Surcharge de session/tests. None rend le choix à Qt/OS."""
    global _LANGUAGE_OVERRIDE
    if language is None or str(language).strip() == "":
        _LANGUAGE_OVERRIDE = None
        return
    value = _normalise_language(language)
    if value not in available_languages():
        raise TranslationError("Langue Automotive non disponible : %s" % language)
    _LANGUAGE_OVERRIDE = value


def available_languages() -> list:
    return sorted(path.stem.split("_", 1)[1] for path in TRANSLATIONS_DIR.glob("Automotive_*.json"))


def current_language() -> str:
    if _LANGUAGE_OVERRIDE:
        return _LANGUAGE_OVERRIDE
    env = os.environ.get("AUTOMOTIVE_LANGUAGE", "").strip()
    if env:
        value = _normalise_language(env)
        if value in available_languages():
            return value
    try:
        from PySide6 import QtCore
    except Exception:
        try:
            from PySide2 import QtCore  # type: ignore
        except Exception:
            QtCore = None
    if QtCore is not None:
        try:
            value = _normalise_language(QtCore.QLocale().name())
            if value in available_languages():
                return value
        except Exception:
            pass
    try:
        value = _normalise_language(locale.getlocale()[0] or "fr")
    except Exception:
        value = "fr"
    return value if value in available_languages() else "fr"


def tr(context: str, source: str, **values) -> str:
    """Traduit sans jamais empêcher le chargement du workbench."""
    forced = bool(_LANGUAGE_OVERRIDE or os.environ.get("AUTOMOTIVE_LANGUAGE", "").strip())
    translated = source if forced else _qt_translate(context, source)
    if not translated or translated == source:
        translated = _catalog_message(current_language(), context, source) or source
    try:
        return translated.format(**values) if values else translated
    except Exception:
        return translated


def load_catalog(language: str) -> dict:
    lang = _normalise_language(language)
    if lang in _CACHE:
        return _CACHE[lang]
    path = TRANSLATIONS_DIR / ("Automotive_%s.json" % lang)
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise TranslationError("Catalogue %s illisible : %s" % (lang, exc))
    if set(value) != {"schema", "schema_version", "language", "messages"}:
        raise TranslationError("Schéma catalogue %s invalide" % lang)
    if value["schema"] != "automotive-i18n" or value["schema_version"] != 1:
        raise TranslationError("Version catalogue %s non supportée" % lang)
    if value["language"] != lang or not isinstance(value["messages"], dict):
        raise TranslationError("Langue catalogue incohérente : %s" % lang)
    _CACHE[lang] = value
    return value


def _catalog_message(language: str, context: str, source: str) -> str:
    try:
        messages = load_catalog(language)["messages"]
        context_messages = messages.get(context, {})
        value = context_messages.get(source)
        return value if isinstance(value, str) else ""
    except Exception:
        return ""


def _qt_translate(context: str, source: str) -> str:
    try:
        from PySide6 import QtCore
    except Exception:
        try:
            from PySide2 import QtCore  # type: ignore
        except Exception:
            return source
    try:
        return str(QtCore.QCoreApplication.translate(context, source))
    except Exception:
        return source


def _normalise_language(language) -> str:
    value = str(language or "").replace("-", "_")
    parts = value.split("_", 1)
    value = parts[0].lower()
    if len(parts) == 2 and parts[1]:
        value += "_" + parts[1].upper()
    if not _LANG_RE.fullmatch(value):
        raise TranslationError("Code langue invalide : %s" % language)
    base = value.split("_", 1)[0]
    return base
