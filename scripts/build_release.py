# -*- coding: utf-8 -*-
"""CLI de construction du bundle runtime FreeCAD."""

from __future__ import annotations

import argparse
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from scripts.release_bundle import ReleaseError, build_release_bundle


def main(argv=None):
    parser = argparse.ArgumentParser(description="Construit le bundle FreeCAD Automotive")
    parser.add_argument("--repo", default=_ROOT)
    parser.add_argument("--output", default=None)
    parser.add_argument("--strict", action="store_true",
                        help="Refuse un arbre Git non committe")
    args = parser.parse_args(argv)
    try:
        path = build_release_bundle(args.repo, args.output, strict=args.strict)
    except ReleaseError as exc:
        print("RELEASE_BUILD_ERROR: %s" % exc, file=sys.stderr)
        return 1
    print("RELEASE_BUNDLE_OK: %s" % path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
