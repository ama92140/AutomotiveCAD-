# -*- coding: utf-8 -*-
"""Benchmark smoke CommandAPI/OCCT avec télémétrie locale temporaire."""

import json
import os
import sys
import tempfile

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _extra in (os.path.join(_ROOT, "AutomotiveCore"),
               os.path.join(_ROOT, "AdvancedSurface"),
               os.path.join(_ROOT, "Automotive"), _ROOT):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import FreeCAD as App
import Part

import advanced_surface_api  # noqa: F401
import automotive_api  # noqa: F401
from automotive_core.agent_bridge import AgentBridge
from automotive_core.telemetry import analyze_telemetry, get_telemetry


def main():
    folder = tempfile.mkdtemp(prefix="automotive_perf_")
    recorder = get_telemetry()
    recorder.configure(enabled=True, directory=folder, max_bytes=1024 * 1024)
    doc = App.newDocument("PerformanceSmoke")
    bridge = AgentBridge(doc, agent_name="performance-smoke")

    for _index in range(5):
        assert bridge.execute("AUTO_AuditErgoData").ok
    for _index in range(3):
        assert bridge.execute("AUTO_BuildErgonomicsReport").ok
    assert bridge.dry_run(
        "AUTO_CreateConstructionPoint", params={"x": 10.0}).ok
    assert bridge.execute(
        "AUTO_CreateConstructionPoint", params={"x": 10.0}).ok

    for name, radius, z_value in (("PerfC1", 10.0, 0.0),
                                  ("PerfC2", 7.0, 40.0)):
        obj = doc.addObject("Part::Feature", name)
        obj.Shape = Part.Wire([Part.makeCircle(
            radius, App.Vector(0, 0, z_value), App.Vector(0, 0, 1))])
    assert bridge.execute("AS_CreateLoft", targets=["PerfC1", "PerfC2"]).ok

    report = analyze_telemetry(folder)
    required = {
        "AUTO_AuditErgoData", "AUTO_BuildErgonomicsReport",
        "AUTO_CreateConstructionPoint", "AS_CreateLoft",
    }
    if not required <= set(report["commands"]):
        raise RuntimeError("commandes absentes du rapport performance")
    if report["valid_events"] < 11:
        raise RuntimeError("échantillons performance insuffisants")
    raw = recorder.path.read_text(encoding="utf-8")
    for forbidden in ("PerformanceSmoke", "PerfC1", "PerfC2", "x\":10", "params", "targets"):
        if forbidden in raw:
            raise RuntimeError("donnée sensible trouvée dans la télémétrie : %s" % forbidden)
    report_path = os.path.join(folder, "performance-report.json")
    with open(report_path, "w", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2, sort_keys=True)
    print("events=%d commands=%d report=%s" % (
        report["valid_events"], len(report["commands"]), report_path))
    for command, stats in sorted(report["commands"].items()):
        print("%-36s n=%d p50=%8.3fms p95=%8.3fms ok=%.1f%%" % (
            command, stats["samples"], stats["p50_ms"], stats["p95_ms"],
            stats["success_rate"] * 100.0))
    App.closeDocument(doc.Name)
    recorder.reset_configuration()
    print("\nPERFORMANCE_SMOKE_OK")


main()
