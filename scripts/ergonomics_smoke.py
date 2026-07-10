# -*- coding: utf-8 -*-
r"""Smoke test ergonomie — via FreeCADCmd :

  & "<FreeCAD>\bin\FreeCADCmd.exe" <repo>\scripts\ergonomics_smoke.py

Scénario complet : véhicule -> contexte -> ergonomie -> point H -> talon ->
mannequins -> placement -> describe -> validate -> save/reload.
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

    mans = json.loads(bridge.execute("AUTO_ListMannequins").message)["mannequins"]
    print("[2] mannequins disponibles : %d" % len(mans))
    if mans:
        rid = mans[0]["id"]
        placed = bridge.execute("AUTO_PlaceMannequin", params={"resource_id": rid})
        print("[3] placement %s : ok=%s -> %s"
              % (rid, placed.ok, placed.created_objects))
    else:
        print("[3] aucun mannequin corps valide dans ergo_data (placement saute)")

    desc = json.loads(bridge.execute("AUTO_DescribeErgonomics").message)
    val = json.loads(bridge.execute("AUTO_ValidateErgonomics").message)
    print("[4] describe: hpoint_ref=%s heel_heuristic=%s mannequins=%d"
          % (desc["reference_hpoint"], desc["heel_is_heuristic"],
             len(desc["mannequins"])))
    print("[5] validate: status=%s missing=%s" % (val["status"], val["missing_data"]))

    path = os.path.join(tempfile.gettempdir(), "ergo_smoke.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    reopened = App.openDocument(path)
    from features.vehicle_ergonomics import find_mannequin_instances
    n = len(find_mannequin_instances(reopened))
    print("[6] reload OK : %d mannequin(s) persistant(s)" % n)
    App.closeDocument(reopened.Name)

    print("\nERGO_SMOKE_OK")


main()
