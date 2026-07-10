# -*- coding: utf-8 -*-
r"""Smoke test ergonomie — via FreeCADCmd :

  & "<FreeCAD>\bin\FreeCADCmd.exe" <repo>\scripts\ergonomics_smoke.py

Scénario complet : véhicule -> contexte -> ergonomie -> point H -> talon ->
mannequin -> relation de confort -> point œil -> ligne de vision -> enveloppe
tête H95 -> describe -> validate -> save/reload.
Sans mannequin valide, produit un résultat explicite (pas d'invention).
"""

import os
import sys
import tempfile

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _extra in (os.path.join(_ROOT, "AutomotiveCore"),
               os.path.join(_ROOT, "Automotive"), _ROOT):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import json

import FreeCAD as App

import automotive_api  # noqa: F401
from automotive_core.agent_bridge import AgentBridge
from features.obj_vehicle import makeVehicle


def main():
    print("=" * 64)
    print("Ergonomics smoke (aucun LLM, donnees ergo_data reelles)")
    print("=" * 64)

    doc = App.newDocument("ErgoSmoke")
    App.setActiveDocument(doc.Name)
    vehicle = makeVehicle("SmokeCar", params={"name": "SmokeCar",
                                              "wheelbase_mm": 2700.0})
    vehicle.HxX, vehicle.HxY, vehicle.HxZ = 1000.0, 400.0, 280.0
    bridge = AgentBridge(doc, agent_name="ergo-smoke")

    bridge.execute("AUTO_CreateVehicleContext")
    bridge.execute("AUTO_CreateDriverErgonomics",
                   params={"percentile": "H50", "row": 1, "side": "driver"})
    bridge.execute("AUTO_SyncDriverHPoint", params={"direction": "vehicle_to_reference"})

    heel = json.loads(bridge.execute("AUTO_ComputeDriverHeelPoint").message)
    print("[1] talon %s method=%s heuristic=%s"
          % (heel["point"], heel["method"], heel["is_heuristic"]))
    bridge.execute("AUTO_SyncDriverHeelPoint")

    refs = json.loads(
        bridge.execute("AUTO_DescribeErgoReferenceGeometry").message)
    print("[2] références ergo : status=%s points=%d"
          % (refs["status"], len(refs["reference_points"])))
    comfort = json.loads(bridge.execute("AUTO_EvaluateHPointComfort").message)
    print("[3] relation confort : status=%s distance=%s heel_heuristic=%s"
          % (comfort["status"], comfort["distance_mm"],
             comfort["heel_is_heuristic"]))

    eye = bridge.execute(
        "AUTO_CreateErgoReferencePoint",
        params={"profile": "H50", "rg": 2, "kind": "Oeil"})
    if not eye.ok:
        raise RuntimeError(eye.message)
    eye_name = eye.created_objects[0]
    sight = bridge.execute(
        "AUTO_CreateVisionLine",
        params={"angle_down_deg": 0.0, "length_mm": 5000.0},
        targets=[eye_name])
    head = bridge.execute("AUTO_PlaceH95HeadEnvelope")
    print("[4] vision : eye=%s line_ok=%s head_ok=%s"
          % (eye_name, sight.ok, head.ok))

    mans = json.loads(bridge.execute("AUTO_ListMannequins").message)["mannequins"]
    print("[5] mannequins disponibles : %d" % len(mans))
    if mans:
        rid = mans[0]["id"]
        placed = bridge.execute("AUTO_PlaceMannequin", params={"resource_id": rid})
        print("[6] placement %s : ok=%s -> %s"
              % (rid, placed.ok, placed.created_objects))
    else:
        print("[6] aucun mannequin corps valide dans ergo_data (placement saute)")

    desc = json.loads(bridge.execute("AUTO_DescribeErgonomics").message)
    val = json.loads(bridge.execute("AUTO_ValidateErgonomics").message)
    print("[7] describe: hpoint_ref=%s heel_heuristic=%s mannequins=%d"
          % (desc["reference_hpoint"], desc["heel_is_heuristic"],
             len(desc["mannequins"])))
    print("[8] validate: status=%s missing=%s" % (val["status"], val["missing_data"]))

    report_dir = os.path.join(tempfile.gettempdir(), "Automotive", "ReportsSmoke")
    exported = json.loads(bridge.execute(
        "AUTO_ExportErgonomicsReport",
        params={"folder": report_dir, "basename": "ergo_smoke"}).message)
    if not (os.path.isfile(exported["files"]["json"])
            and os.path.isfile(exported["files"]["html"])):
        raise RuntimeError("bundle rapport ergonomique absent")
    print("[9] rapport : status=%s json=%s html=%s"
          % (exported["report_status"], exported["files"]["json"],
             exported["files"]["html"]))

    path = os.path.join(tempfile.gettempdir(), "ergo_smoke.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    reopened = App.openDocument(path)
    from features.vehicle_ergonomics import (
        find_ergo_offset_points,
        find_ergo_reference_shapes,
        find_mannequin_instances,
        find_vision_lines,
    )
    n = len(find_mannequin_instances(reopened))
    n_eye = len(find_ergo_offset_points(reopened))
    n_line = len(find_vision_lines(reopened))
    n_head = len(find_ergo_reference_shapes(reopened, "HeadEnvelope"))
    print("[10] reload OK : mannequins=%d points=%d lignes=%d enveloppes=%d"
          % (n, n_eye, n_line, n_head))
    App.closeDocument(reopened.Name)

    print("\nERGO_SMOKE_OK")


main()
