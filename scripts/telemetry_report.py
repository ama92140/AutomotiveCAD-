# -*- coding: utf-8 -*-
"""Génère un rapport agrégé depuis la télémétrie locale anonymisée."""

from __future__ import annotations

import argparse
import json
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_CORE = os.path.join(_ROOT, "AutomotiveCore")
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)

from automotive_core.telemetry import analyze_telemetry, default_telemetry_dir


def main(argv=None):
    parser = argparse.ArgumentParser(description="Rapport de performances Automotive local")
    parser.add_argument("--folder", default=str(default_telemetry_dir()))
    parser.add_argument("--output", default="")
    args = parser.parse_args(argv)
    report = analyze_telemetry(args.folder)
    text = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.output:
        with open(args.output, "w", encoding="utf-8") as stream:
            stream.write(text)
        print("TELEMETRY_REPORT_OK: %s" % args.output)
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
