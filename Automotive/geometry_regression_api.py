# -*- coding: utf-8 -*-
"""CommandAPI des golden masters géométriques (étape 27)."""
from __future__ import annotations
import json
try:
    from automotive_core import command_registry,errors
    from automotive_core.commands import BaseCommand,Result
    _CORE_OK=True
except ImportError:_CORE_OK=False
WORKBENCH="Automotive"
def _obj(doc,name,label):
    obj=doc.getObject(name)
    if obj is None:raise errors.UserInputError("%s introuvable : %s"%(label,name))
    return obj
def _target(doc,sel,name=""):
    if name:return _obj(doc,name,"Cible")
    if sel:return sel[0][0]
    raise errors.SelectionError("Une cible géométrique est requise")
def _tolerances(p):return {"linear_tolerance_mm":p["linear_tolerance_mm"],
    "area_relative_tolerance":p["area_relative_tolerance"],
    "volume_relative_tolerance":p["volume_relative_tolerance"],
    "center_tolerance_mm":p["center_tolerance_mm"]}
TOLERANCES={"linear_tolerance_mm":{"type":"float","default":.01,"min":0},
    "area_relative_tolerance":{"type":"float","default":1e-5,"min":0},
    "volume_relative_tolerance":{"type":"float","default":1e-5,"min":0},
    "center_tolerance_mm":{"type":"float","default":.01,"min":0}}
class CreateGeometryReferenceCommand(BaseCommand):
    name="AUTO_CreateGeometryReference";description="Capture une signature géométrique golden master";transaction_label="Créer référence géométrique"
    params_schema={"name":{"type":"str","default":"GeometryReference"},"target":{"type":"str","default":""},
        "revision":{"type":"str","default":"A"},"description":{"type":"str","default":""}}
    def predict_created(self,p,s):return[p["name"]]
    def build(self,doc,sel,p):
        from quality.geometry_regression import make_geometry_reference
        return make_geometry_reference(doc,_target(doc,sel,p["target"]),p["name"],p["revision"],p["description"])
class EvaluateGeometryReferenceCommand(BaseCommand):
    name="AUTO_EvaluateGeometryReference";description="Compare une Shape à sa référence et crée un rapport";transaction_label="Évaluer référence géométrique"
    params_schema={"reference":{"type":"str","default":"GeometryReference"},**TOLERANCES};predicted_created=("GeometryRegressionReport",)
    def build(self,doc,sel,p):
        from quality.geometry_regression import evaluate_reference,make_regression_report
        ref=_obj(doc,p["reference"],"Référence");return make_regression_report(doc,ref,evaluate_reference(ref,**_tolerances(p)))
class DescribeGeometryRegressionReportCommand(BaseCommand):
    name="AUTO_DescribeGeometryRegressionReport";description="Retourne le rapport de régression — lecture seule"
    params_schema={"report":{"type":"str","default":"GeometryRegressionReport"}}
    def run(self,doc,sel=None,params=None):
        try:
            p=self.validate_params(params);from quality.geometry_regression import result_from_report
            return Result(True,[],json.dumps(result_from_report(_obj(doc,p["report"],"Rapport")),ensure_ascii=False))
        except Exception as exc:return Result(False,[],errors.handle(exc).message)
class CreateGeometryRegressionSuiteCommand(BaseCommand):
    name="AUTO_CreateGeometryRegressionSuite";description="Crée une suite de références géométriques";transaction_label="Créer suite géométrique"
    params_schema={"name":{"type":"str","default":"GeometryRegressionSuite"},"label":{"type":"str","default":"Suite géométrique"}}
    def predict_created(self,p,s):return[p["name"]]
    def build(self,doc,sel,p):
        from quality.geometry_regression import make_regression_suite
        return make_regression_suite(doc,p["name"],p["label"])
class AddGeometryReferenceToSuiteCommand(BaseCommand):
    name="AUTO_AddGeometryReferenceToSuite";description="Ajoute une référence à une suite";transaction_label="Ajouter référence à la suite"
    params_schema={"suite":{"type":"str","default":"GeometryRegressionSuite"},"reference":{"type":"str","default":"GeometryReference"}}
    def build(self,doc,sel,p):
        from quality.geometry_regression import add_reference_to_suite
        return add_reference_to_suite(_obj(doc,p["suite"],"Suite"),_obj(doc,p["reference"],"Référence"))
class RunGeometryRegressionSuiteCommand(BaseCommand):
    name="AUTO_RunGeometryRegressionSuite";description="Exécute une suite et persiste son verdict";transaction_label="Exécuter suite géométrique"
    params_schema={"suite":{"type":"str","default":"GeometryRegressionSuite"},**TOLERANCES}
    def build(self,doc,sel,p):
        from quality.geometry_regression import run_suite
        suite=_obj(doc,p["suite"],"Suite");run_suite(suite,**_tolerances(p));return suite
def register():
    if not _CORE_OK:return
    commands=(CreateGeometryReferenceCommand(),EvaluateGeometryReferenceCommand(),DescribeGeometryRegressionReportCommand(),
        CreateGeometryRegressionSuiteCommand(),AddGeometryReferenceToSuiteCommand(),RunGeometryRegressionSuiteCommand())
    for command in commands:
        if not command_registry.is_registered(command.name):command_registry.register_headless(command,workbench=WORKBENCH,
            tags=("quality","geometry","regression"),risks=("comparaison locale tolérancée ; valider les tolérances métier",))
register()
