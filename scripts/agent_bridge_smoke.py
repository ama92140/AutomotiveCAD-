# -*- coding: utf-8 -*-
r"""Smoke test AgentBridge — à lancer via FreeCADCmd :

  & "<FreeCAD>\bin\FreeCADCmd.exe" <repo>\scripts\agent_bridge_smoke.py

Simule le cycle complet d'un futur agent (sans LLM) : découverte des
tools, dry-run, exécution, journal JSONL.
"""

import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _extra in (os.path.join(_ROOT, "AutomotiveCore"),
               os.path.join(_ROOT, "AdvancedSurface"),
               os.path.join(_ROOT, "Automotive"),
               _ROOT):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import FreeCAD as App
import Part

import advanced_surface_api  # noqa: F401 — enregistre AS_*
import automotive_api  # noqa: F401 — enregistre AUTO_*
from automotive_core.agent_bridge import AgentBridge


def main():
    print("=" * 64)
    print("AgentBridge — smoke test (aucun LLM branché)")
    print("=" * 64)

    # 1. Document de travail.
    doc = App.newDocument("AgentSmoke")
    bridge = AgentBridge(doc, agent_name="smoke-agent",
                        metadata={"but": "validation étape 5"})

    # 2. Découverte des tools.
    tools = bridge.list_tools()
    print("\n[1] %d tools headless :" % len(tools))
    for tool in tools:
        print("    - %-30s (%s) tags=%s" % (
            tool["name"], tool["workbench"], ",".join(tool["tags"])))

    # 3. Dry-run point de construction.
    report = bridge.dry_run("AUTO_CreateConstructionPoint",
                            params={"x": 50.0, "y": 0.0, "z": 120.0})
    print("\n[2] dry-run AUTO_CreateConstructionPoint : ok=%s, créerait %s"
          % (report.ok, report.would_create))
    assert report.ok and len(doc.Objects) == 0, "le dry-run ne doit rien créer"

    # 4. Exécution réelle.
    report = bridge.execute("AUTO_CreateConstructionPoint",
                            params={"x": 50.0, "y": 0.0, "z": 120.0})
    print("[3] exécution : ok=%s, créés=%s, undo=%s"
          % (report.ok, report.created_objects, list(doc.UndoNames)))
    assert report.ok

    # 5. Dry-run AdvancedSurface (loft sur 2 cercles).
    for name, radius, z in (("C1", 10, 0), ("C2", 6, 30)):
        obj = doc.addObject("Part::Feature", name)
        obj.Shape = Part.Wire([Part.makeCircle(radius, App.Vector(0, 0, z),
                                               App.Vector(0, 0, 1))])
    report = bridge.dry_run("AS_CreateLoft", targets=["C1", "C2"])
    print("[4] dry-run AS_CreateLoft : ok=%s, créerait %s"
          % (report.ok, report.would_create))

    # 6. Refus d'une commande GUI-only.
    refused = bridge.execute("AdvancedSurface_Loft")
    print("[5] refus GUI-only : ok=%s — %s" % (refused.ok, refused.message))
    assert not refused.ok

    # 7. Export du journal (dans le dossier temporaire : pas de pollution
    # du dépôt ; '->' ASCII : la console Windows n'encode pas U+2192).
    import tempfile
    journal_path = os.path.join(tempfile.gettempdir(), "agent_smoke_journal.jsonl")
    bridge.end_session("smoke test terminé")
    bridge.export_journal(journal_path)
    events = bridge.get_journal()
    print("\n[6] journal : %d evenements -> %s" % (len(events), journal_path))

    App.closeDocument(doc.Name)
    print("\nSMOKE_OK — cycle agent complet validé (découverte, dry-run,")
    print("exécution transactionnelle, refus GUI-only, journal JSONL).")


main()
