#!/usr/bin/env python3
"""Smoke exécuté par FreeCADCmd contre la copie Mod isolée."""
from __future__ import annotations
import os,sys
from pathlib import Path
def main():
    mod=Path(os.environ.get("AUTOMOTIVE_INSTALLED_MOD","")).resolve()
    if not mod.is_dir():raise RuntimeError("AUTOMOTIVE_INSTALLED_MOD invalide")
    for component in ("AutomotiveCore","Automotive","AdvancedSurface"):
        path=mod/component
        if not path.is_dir():raise RuntimeError("Composant absent : %s"%component)
        sys.path.insert(0,str(path))
    import FreeCAD as App
    import automotive_core,automotive_api,advanced_surface_api  # noqa
    for module in (automotive_core,automotive_api,advanced_surface_api):
        if mod not in Path(module.__file__).resolve().parents:raise RuntimeError("Module hors copie isolée : %s"%module.__file__)
    from automotive_core.command_api import CommandAPI
    doc=App.newDocument("InstalledCopySmoke")
    try:
        tools={item["name"] for item in CommandAPI(doc).list_tools()}
        required={"AUTO_CreateConstructionPoint","AUTO_CreateGeometryReference","AS_AuditSurfaceQuality"}
        if not required.issubset(tools):raise RuntimeError("Commandes absentes : %s"%sorted(required-tools))
        result=CommandAPI(doc).run_command("AUTO_CreateConstructionPoint",{"x":1,"y":2,"z":3})
        if not result.ok:raise RuntimeError(result.message)
        print("components=Automotive,AutomotiveCore,AdvancedSurface")
        print("installed_mod=%s"%mod)
        print("WINDOWS_INSTALLED_COPY_SMOKE_OK");return 0
    finally:App.closeDocument(doc.Name)
if __name__=="__main__" or any(str(a).endswith("installed_copy_smoke.py") for a in sys.argv):raise SystemExit(main())
