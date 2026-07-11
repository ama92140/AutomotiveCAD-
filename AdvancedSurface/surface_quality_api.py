# -*- coding: utf-8 -*-
"""CommandAPI qualité/continuité des surfaces (étape 26)."""
from __future__ import annotations
import json,os
try:
    from automotive_core import command_registry,errors
    from automotive_core.commands import BaseCommand,Result
    _CORE_OK=True
except ImportError:_CORE_OK=False
WORKBENCH="AdvancedSurface"
def _face(obj,sub):
    if not sub or not sub.startswith("Face"):raise errors.SelectionError("Chaque cible doit être une face")
    try:return obj.Shape.getElement(sub)
    except Exception as exc:raise errors.SelectionError("Face introuvable : %s.%s"%(obj.Name,sub)) from exc
class AnalyzeSurfaceContinuityCommand(BaseCommand):
    name="AS_AnalyzeSurfaceContinuity";description="Mesure G0/G1/G2 entre deux faces et persiste le rapport"
    transaction_label="Analyser continuité surfaces";predicted_created=("SurfaceQualityReport",)
    params_schema={"samples":{"type":"int","default":21,"min":3,"max":501},
        "gap_tolerance_mm":{"type":"float","default":.05,"min":0.0},
        "angle_tolerance_deg":{"type":"float","default":1.0,"min":0.0,"max":90.0},
        "curvature_tolerance_inv_mm":{"type":"float","default":.01,"min":0.0}}
    def check_targets(self,sel):
        if not sel or len(sel)!=2:raise errors.SelectionError("Deux faces sont requises")
        for obj,sub in sel:_face(obj,sub)
    def build(self,doc,sel,p):
        from advanced_surface_core.continuity import analyze_face_continuity,make_quality_report
        result=analyze_face_continuity(_face(*sel[0]),_face(*sel[1]),p["samples"],p["gap_tolerance_mm"],
            p["angle_tolerance_deg"],p["curvature_tolerance_inv_mm"])
        return make_quality_report(doc,sel[0][0],sel[0][1],sel[1][0],sel[1][1],result)
class AuditSurfaceQualityCommand(BaseCommand):
    name="AS_AuditSurfaceQuality";description="Audite B-Rep, petites arêtes et faces minuscules — lecture seule"
    params_schema={"small_edge_mm":{"type":"float","default":.1,"min":0.0},
                   "tiny_face_mm2":{"type":"float","default":.01,"min":0.0}}
    def run(self,doc,sel=None,params=None):
        try:
            p=self.validate_params(params)
            if not sel or len(sel)!=1:raise errors.SelectionError("Un objet Shape est requis")
            from advanced_surface_core.continuity import audit_shape_quality
            return Result(True,[],json.dumps(audit_shape_quality(sel[0][0].Shape,p["small_edge_mm"],p["tiny_face_mm2"]),ensure_ascii=False))
        except Exception as exc:return Result(False,[],errors.handle(exc).message)
class DescribeSurfaceQualityReportCommand(BaseCommand):
    name="AS_DescribeSurfaceQualityReport";description="Retourne le rapport de continuité persistant — lecture seule";params_schema={}
    def run(self,doc,sel=None,params=None):
        try:
            self.validate_params(params)
            if not sel or len(sel)!=1:raise errors.SelectionError("Un rapport qualité est requis")
            from advanced_surface_core.continuity import result_from_report
            return Result(True,[],json.dumps(result_from_report(sel[0][0]),ensure_ascii=False))
        except Exception as exc:return Result(False,[],errors.handle(exc).message)
class ExportSurfaceQualityReportCommand(BaseCommand):
    name="AS_ExportSurfaceQualityReport";description="Exporte le rapport qualité en JSON et HTML"
    params_schema={"directory":{"type":"str","default":""}}
    def run(self,doc,sel=None,params=None):
        try:
            p=self.validate_params(params)
            if not sel or len(sel)!=1:raise errors.SelectionError("Un rapport qualité est requis")
            from advanced_surface_core.continuity import result_from_report,write_reports
            paths=write_reports(result_from_report(sel[0][0]),p["directory"] or os.getcwd())
            return Result(True,[],json.dumps(paths,ensure_ascii=False))
        except Exception as exc:return Result(False,[],errors.handle(exc).message)
def register():
    if not _CORE_OK:return
    for command,risks in ((AnalyzeSurfaceContinuityCommand(),("analyse échantillonnée ; G2 dépend des dérivées OCCT",)),
        (AuditSurfaceQualityCommand(),("lecture seule",)),(DescribeSurfaceQualityReportCommand(),("lecture seule",)),
        (ExportSurfaceQualityReportCommand(),("écrit des fichiers locaux",))):
        if not command_registry.is_registered(command.name):command_registry.register_headless(command,
            workbench=WORKBENCH,tags=("surface","quality","continuity"),risks=risks)
register()
