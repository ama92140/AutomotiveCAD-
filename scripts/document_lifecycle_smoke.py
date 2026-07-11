#!/usr/bin/env python3
"""Smoke étape 17 : legacy -> recovery -> migration -> réouverture."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for extra in (ROOT, ROOT / "Automotive", ROOT / "AutomotiveCore"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

import FreeCAD as App
import automotive_api  # noqa: F401
from automotive_core.command_api import CommandAPI
from document_lifecycle import audit_document_health
from features.obj_vehicle import ensure_vehicle_schema


def main():
    doc = App.newDocument("LifecycleSmoke")
    reopened = None
    try:
        vehicle = doc.addObject("App::FeaturePython", "Vehicle")
        ensure_vehicle_schema(vehicle)
        vehicle.AutomotiveType = "Vehicle"
        vehicle.ProtocolVersion = 9
        vehicle.HxX = 975.0
        with tempfile.TemporaryDirectory(prefix="automotive-recovery-") as folder:
            report = CommandAPI(doc).run_command(
                "AUTO_MigrateDocumentSchema",
                {"create_snapshot": True, "recovery_directory": folder})
            if not report.ok:
                raise RuntimeError(report.message)
            if vehicle.ProtocolVersion != 11 or abs(vehicle.HxX.Value - 975.0) > 1e-6:
                raise RuntimeError("Valeur legacy non préservée")
            if audit_document_health(doc)["status"] != "HEALTHY":
                raise RuntimeError("Document migré non sain")
            output = Path(folder) / "migrated.FCStd"
            doc.saveCopy(str(output))
            reopened = App.openDocument(str(output))
            if audit_document_health(reopened)["status"] != "HEALTHY":
                raise RuntimeError("Document rechargé non sain")
            snapshots = list(Path(folder).glob("automotive-recovery-*.FCStd"))
            if len(snapshots) != 1 or not snapshots[0].with_suffix(".FCStd.json").is_file():
                raise RuntimeError("Copie de récupération/manifeste manquant")
        print("DOCUMENT_LIFECYCLE_SMOKE_OK")
        return 0
    finally:
        if reopened is not None:
            App.closeDocument(reopened.Name)
        App.closeDocument(doc.Name)


def _direct_execution():
    if __name__ == "__main__":
        return True
    try:
        return any(Path(arg).name == Path(__file__).name for arg in sys.argv if arg.endswith(".py"))
    except Exception:
        return False


if _direct_execution():
    raise SystemExit(main())
