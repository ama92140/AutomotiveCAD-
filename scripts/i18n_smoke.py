# -*- coding: utf-8 -*-
"""Smoke headless FR/EN de l'infrastructure i18n."""

import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_AUTOMOTIVE = os.path.join(_ROOT, "Automotive")
if _AUTOMOTIVE not in sys.path:
    sys.path.insert(0, _AUTOMOTIVE)

import i18n


def main():
    i18n.set_language_override("fr")
    assert i18n.tr("AIDomainDock", "Envoyer") == "Envoyer"
    i18n.set_language_override("en")
    assert i18n.tr("AIDomainDock", "Envoyer") == "Send"
    assert i18n.tr("AIDomainDock", "Confirmer et exécuter") == "Confirm and execute"
    text = i18n.tr(
        "AIDomainDock",
        "[Fournisseur] {provider} — modèle {model}",
        provider="deepseek", model="deepseek-v4-flash")
    assert text == "[Provider] deepseek — model deepseek-v4-flash"
    fr = i18n.load_catalog("fr")["messages"]["AIDomainDock"]
    en = i18n.load_catalog("en")["messages"]["AIDomainDock"]
    assert set(fr) == set(en)
    i18n.set_language_override(None)
    print("languages=%s messages=%d" % (",".join(i18n.available_languages()), len(fr)))
    print("\nI18N_SMOKE_OK")


main()
