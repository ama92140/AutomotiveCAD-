#!/usr/bin/env python3
"""Smoke étape 21 : BREP + STL, provenance, audit et persistance."""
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
    doc = App.newDocument("CADInteroperabilitySmoke")
    try:
        with tempfile.TemporaryDirectory(prefix="automotive-cad-import-") as folder:
            folder = Path(folder); brep = folder / "box.brep"; stl = folder / "box.stl"
            shape = Part.makeBox(10, 20, 30); shape.exportBrep(str(brep)); shape.exportStl(str(stl))
            api = CommandAPI(doc)
            for path, name in ((brep, "ImportedBREP"), (stl, "ImportedSTL")):
                report = api.run_command("AUTO_ImportCADFile", {"path": str(path),
                    "name": name, "max_size_mb": 10})
                if not report.ok: raise RuntimeError(report.message)
                audit = api.run_command("AUTO_AuditImportedGeometry", targets=[name])
                if not audit.ok or not json.loads(audit.message)["valid"]:
                    raise RuntimeError("Audit invalide : %s" % name)
            native = folder / "imports.FCStd"; doc.saveCopy(str(native))
            reopened = App.openDocument(str(native))
            try:
                if reopened.getObject("ImportedBREP").SourceFileName != "box.brep":
                    raise RuntimeError("Provenance non persistante")
            finally: App.closeDocument(reopened.Name)
        print("CAD_INTEROPERABILITY_SMOKE_OK")
        return 0
    finally: App.closeDocument(doc.Name)


if __name__ == "__main__" or any(str(a).endswith("cad_interoperability_smoke.py") for a in sys.argv):
    raise SystemExit(main())
