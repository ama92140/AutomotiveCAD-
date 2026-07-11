#!/usr/bin/env python3
"""Smoke étape 20 : règles sourcées, verdict, export et persistance."""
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
    doc = App.newDocument("SectionValidationSmoke")
    try:
        a = doc.addObject("Part::Feature", "Internal"); a.Shape = Part.makeBox(100, 80, 60)
        b = doc.addObject("Part::Feature", "Reference"); b.Shape = Part.makeBox(100, 70, 50)
        api = CommandAPI(doc)
        compared = api.run_command("AUTO_CompareSections",
            {"axis": "X", "position": 50, "plane_size": 500, "samples": 150},
            targets=[a.Name, b.Name])
        if not compared.ok: raise RuntimeError(compared.message)
        comparison = next(o for o in doc.Objects
            if getattr(o, "AutomotiveType", "") == "SectionComparison")
        rules = {"schema": "automotive-section-rules-v1", "zones": {"Bavolet": {
            "metrics": {"distances.max": {"min": 0, "max": 100,
                "warning_margin": 5, "unit": "mm"}}}}}
        made = api.run_command("AUTO_CreateSectionRuleSet", {"name": "SmokeRules",
            "label": "Smoke Rules", "source": "SMOKE-INTERNAL-001", "version": "1",
            "rules_json": json.dumps(rules)})
        if not made.ok: raise RuntimeError(made.message)
        validated = api.run_command("AUTO_ValidateSectionAgainstRules", {"zone": "Bavolet"},
            targets=[comparison.Name, "SmokeRules"])
        if not validated.ok: raise RuntimeError(validated.message)
        result = next(o for o in doc.Objects
            if getattr(o, "AutomotiveType", "") == "SectionValidation")
        if result.ValidationStatus != "PASS": raise RuntimeError("Verdict inattendu")
        with tempfile.TemporaryDirectory(prefix="automotive-section-rules-") as folder:
            exported = api.run_command("AUTO_ExportSectionValidationReport",
                {"format": "both", "directory": folder}, targets=[result.Name])
            if not exported.ok or len(list(Path(folder).iterdir())) != 2:
                raise RuntimeError("Exports manquants")
            path = Path(folder) / "validated.FCStd"; doc.saveCopy(str(path))
            reopened = App.openDocument(str(path))
            try:
                if reopened.getObject(result.Name).ValidationStatus != "PASS":
                    raise RuntimeError("Verdict non persistant")
            finally: App.closeDocument(reopened.Name)
        print("SECTION_VALIDATION_SMOKE_OK")
        return 0
    finally: App.closeDocument(doc.Name)


if __name__ == "__main__" or any(str(a).endswith("section_validation_smoke.py") for a in sys.argv):
    raise SystemExit(main())
