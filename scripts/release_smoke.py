# -*- coding: utf-8 -*-
"""Smoke étape 14 : build reproductible + vérification indépendante."""

import hashlib
import os
import sys
import tempfile

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from scripts.release_bundle import build_release_bundle, verify_release_bundle


def main():
    folder = tempfile.mkdtemp(prefix="automotive_release_smoke_")
    first = os.path.join(folder, "first.zip")
    second = os.path.join(folder, "second.zip")
    build_release_bundle(_ROOT, first)
    build_release_bundle(_ROOT, second)
    with open(first, "rb") as stream:
        hash_first = hashlib.sha256(stream.read()).hexdigest()
    with open(second, "rb") as stream:
        hash_second = hashlib.sha256(stream.read()).hexdigest()
    if hash_first != hash_second:
        raise RuntimeError("bundles non reproductibles")
    manifest = verify_release_bundle(first)
    print("version=%s files=%d sha256=%s" % (
        manifest["version"], len(manifest["files"]), hash_first))
    print("components=%s" % ",".join(manifest["components"]))
    print("\nRELEASE_SMOKE_OK")


main()
