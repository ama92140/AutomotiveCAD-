#!/usr/bin/env python3
"""Smoke étape 18 : structure, BOM, masse, sauvegarde/réouverture."""
from __future__ import annotations
import sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for extra in (ROOT, ROOT / "Automotive", ROOT / "AutomotiveCore"):
    if str(extra) not in sys.path: sys.path.insert(0, str(extra))

import FreeCAD as App
from features.assembly import audit_assembly, build_bom, make_assembly, make_instance, mass_properties


def main():
    doc = App.newDocument("AssemblySmoke")
    reopened = None
    try:
        root = make_assembly(doc, "VehicleAssembly", part_number="VEH")
        axle = make_assembly(doc, "AxleModule", part_number="AXLE")
        wheel = doc.addObject("Part::Feature", "WheelDefinition")
        wheel.addProperty("App::PropertyString", "PartNumber", "Identification")
        wheel.PartNumber = "WHEEL"
        make_instance(doc, wheel, axle, "WheelPair", quantity=2, mass_kg=12.0, y=750)
        make_instance(doc, axle, root, "FrontAxle", mass_kg=40.0, x=2700)
        doc.recompute()
        bom = {row["part_number"]: row["quantity"] for row in build_bom(root)}
        if bom != {"AXLE": 1, "WHEEL": 2}: raise RuntimeError("BOM incorrecte : %r" % bom)
        if mass_properties(root)["mass_kg"] != 64.0: raise RuntimeError("Masse incorrecte")
        if audit_assembly(root)["status"] != "HEALTHY": raise RuntimeError("Audit incorrect")
        with tempfile.TemporaryDirectory(prefix="automotive-assembly-") as folder:
            path = Path(folder) / "assembly.FCStd"
            doc.saveCopy(str(path)); reopened = App.openDocument(str(path))
            if reopened.getObject("VehicleAssembly").AutomotiveType != "Assembly":
                raise RuntimeError("Assemblage non persistant")
        print("ASSEMBLY_SMOKE_OK")
        return 0
    finally:
        if reopened is not None: App.closeDocument(reopened.Name)
        App.closeDocument(doc.Name)


if __name__ == "__main__" or any(str(a).endswith("assembly_smoke.py") for a in sys.argv):
    raise SystemExit(main())
