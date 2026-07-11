#!/usr/bin/env python3
"""Smoke étape 19 : coupe, comparaison, rapports et persistance."""
from __future__ import annotations
import json, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for extra in (ROOT, ROOT / "Automotive", ROOT / "AutomotiveCore"):
    if str(extra) not in sys.path: sys.path.insert(0, str(extra))

import FreeCAD as App
import Part
import automotive_api  # noqa: F401
from automotive_core.command_api import CommandAPI


def main():
    doc = App.newDocument("SectionComparisonSmoke")
    try:
        a = doc.addObject("Part::Feature", "InternalBody"); a.Shape = Part.makeBox(100, 80, 60)
        b = doc.addObject("Part::Feature", "ReferenceBody"); b.Shape = Part.makeBox(100, 70, 50)
        api = CommandAPI(doc)
        report = api.run_command("AUTO_CompareSections",
            {"axis": "X", "position": 50, "plane_size": 500, "samples": 200},
            targets=[a.Name, b.Name])
        if not report.ok: raise RuntimeError(report.message)
        comparison = next(obj for obj in doc.Objects
            if getattr(obj, "AutomotiveType", "") == "SectionComparison")
        data = json.loads(api.run_command(
            "AUTO_DescribeSectionComparison", targets=[comparison.Name]).message)
        if data["distances"]["max"] <= 0: raise RuntimeError("Distances invalides")
        with tempfile.TemporaryDirectory(prefix="automotive-sections-") as folder:
            exported = api.run_command("AUTO_ExportSectionComparisonReport",
                {"format": "both", "directory": folder}, targets=[comparison.Name])
            if not exported.ok: raise RuntimeError(exported.message)
            if len(list(Path(folder).iterdir())) != 2: raise RuntimeError("Rapports manquants")
            path = Path(folder) / "comparison.FCStd"; doc.saveCopy(str(path))
            reopened = App.openDocument(str(path))
            try:
                if reopened.getObject(comparison.Name).Status != "VALID":
                    raise RuntimeError("Résultat non persistant")
            finally: App.closeDocument(reopened.Name)
        print("SECTION_COMPARISON_SMOKE_OK")
        return 0
    finally: App.closeDocument(doc.Name)


if __name__ == "__main__" or any(str(a).endswith("section_comparison_smoke.py") for a in sys.argv):
    raise SystemExit(main())
