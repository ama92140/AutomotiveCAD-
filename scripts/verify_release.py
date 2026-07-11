# -*- coding: utf-8 -*-
"""CLI de vérification indépendante d'un bundle runtime."""

from __future__ import annotations

import argparse
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from scripts.release_bundle import ReleaseError, verify_release_bundle


def main(argv=None):
    parser = argparse.ArgumentParser(description="Vérifie un bundle FreeCAD Automotive")
    parser.add_argument("bundle")
    args = parser.parse_args(argv)
    try:
        manifest = verify_release_bundle(args.bundle)
    except ReleaseError as exc:
        print("RELEASE_VERIFY_ERROR: %s" % exc, file=sys.stderr)
        return 1
    print("RELEASE_VERIFY_OK: version=%s files=%d commit=%s dirty=%s" % (
        manifest["version"], len(manifest["files"]),
        manifest.get("source_commit") or "unknown", manifest.get("source_dirty")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
