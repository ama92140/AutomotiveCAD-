#!/usr/bin/env python3
"""Smoke exécuté par FreeCADCmd contre la copie Mod isolée."""
from __future__ import annotations
import os,sys
from pathlib import Path
def _purge_source_modules(repo):
    """Retire les modules préchargés depuis le checkout par FreeCAD startup."""
    removed=[]
    for name,module in list(sys.modules.items()):
        filename=getattr(module,"__file__",None)
        if not filename:continue
        try:path=Path(filename).resolve()
        except Exception:continue
        if repo in path.parents and name not in {"__main__"}:
            sys.modules.pop(name,None);removed.append(name)
    return removed
def main():
    mod=Path(os.environ.get("AUTOMOTIVE_INSTALLED_MOD","")).resolve()
    if not mod.is_dir():raise RuntimeError("AUTOMOTIVE_INSTALLED_MOD invalide")
    repo=Path(__file__).resolve().parents[1]
    _purge_source_modules(repo)
    sys.path[:]=[entry for entry in sys.path if not _inside(entry,repo)]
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
        stamp=os.environ.get("AUTOMOTIVE_SMOKE_STAMP","")
        if stamp:
            Path(stamp).write_text("WINDOWS_INSTALLED_COPY_SMOKE_OK\n",encoding="utf-8")
        print("components=Automotive,AutomotiveCore,AdvancedSurface")
        print("installed_mod=%s"%mod)
        print("WINDOWS_INSTALLED_COPY_SMOKE_OK");return 0
    finally:App.closeDocument(doc.Name)
def _inside(entry,root):
    try:
        path=Path(entry or ".").resolve()
        return path==root or root in path.parents
    except Exception:return False
# FreeCADCmd intercepte SystemExit et peut perdre la sortie Python. Ce module
# est un smoke dédié, jamais une bibliothèque : appel direct, comme release_smoke.
main()
