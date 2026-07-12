# -*- coding: utf-8 -*-
"""Charge les panneaux Automotive sans exiger que son workbench soit actif."""
from __future__ import annotations
import importlib.util,os,sys
import FreeCAD as App
def _roots():
    roots=[]
    try:roots.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),"Automotive"))
    except Exception:pass
    try:
        base=os.path.join(App.getUserAppDataDir(),"Mod")
        roots.extend([os.path.join(base,"Automotive"),os.path.join(base,"AutomotiveWB")])
    except Exception:pass
    for entry in list(sys.path):
        try:
            if os.path.basename(os.path.normpath(entry)) in ("Automotive","AutomotiveWB"):roots.append(entry)
        except Exception:pass
    seen=[]
    for root in roots:
        key=os.path.normcase(os.path.realpath(root))
        if key not in seen:seen.append(key);yield root
def open_automotive_panel(panel_name):
    relative=os.path.join("ui","panels",panel_name+".py")
    for root in _roots():
        path=os.path.join(root,relative)
        if not os.path.isfile(path):continue
        if root not in sys.path:sys.path.insert(0,root)
        module_name="AdvancedSurfaceAutomotivePanel_%s"%panel_name
        module=sys.modules.get(module_name)
        if module is None:
            spec=importlib.util.spec_from_file_location(module_name,path)
            module=importlib.util.module_from_spec(spec);sys.modules[module_name]=module
            try:spec.loader.exec_module(module)
            except Exception:sys.modules.pop(module_name,None);raise
        module.open_dialog();return path
    raise ImportError("panneau Automotive introuvable : %s"%relative)
