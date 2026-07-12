# -*- coding: utf-8 -*-
"""CommandAPI exigences et homologation interne (étape 29)."""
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
class CreateRequirementSetCommand(BaseCommand):
    name="AUTO_CreateRequirementSet";description="Crée un jeu d'exigences versionné et sourcé";transaction_label="Créer jeu d'exigences"
    params_schema={"name":{"type":"str","default":"RequirementSet"},"label":{"type":"str","default":"Exigences véhicule"},
        "source":{"type":"str","default":""},"version":{"type":"str","default":"1"},"scope":{"type":"str","default":""}}
    def predict_created(self,p,s):return[p["name"]]
    def build(self,doc,sel,p):
        from governance.compliance import make_requirement_set
        return make_requirement_set(doc,p["name"],p["label"],p["source"],p["version"],p["scope"])
class CreateRequirementCommand(BaseCommand):
    name="AUTO_CreateRequirement";description="Ajoute une exigence avec critère de vérification";transaction_label="Créer exigence"
    params_schema={"requirement_set":{"type":"str","default":"RequirementSet"},"identifier":{"type":"str","default":"REQ-001"},
        "title":{"type":"str","default":"Exigence"},"text":{"type":"str","default":""},"category":{"type":"str","default":"REGULATORY"},
        "criticality":{"type":"str","default":"HIGH"},"method":{"type":"str","default":"ANALYSIS"},"criterion":{"type":"str","default":""}}
    predicted_created=("Requirement",)
    def build(self,doc,sel,p):
        from governance.compliance import make_requirement
        return make_requirement(doc,_obj(doc,p["requirement_set"],"Jeu d'exigences"),p["identifier"],p["title"],p["text"],p["category"],p["criticality"],p["method"],p["criterion"])
class TransitionRequirementCommand(BaseCommand):
    name="AUTO_TransitionRequirement";description="Approuve ou retire une exigence";transaction_label="Transition exigence"
    params_schema={"requirement":{"type":"str","default":"Requirement"},"status":{"type":"str","default":"APPROVED"}}
    def build(self,doc,sel,p):
        from governance.compliance import transition_requirement
        return transition_requirement(_obj(doc,p["requirement"],"Exigence"),p["status"])
class LinkRequirementArtifactCommand(BaseCommand):
    name="AUTO_LinkRequirementArtifact";description="Lie exigence et géométrie/calcul/preuve/rapport";transaction_label="Lier preuve d'exigence"
    params_schema={"requirement":{"type":"str","default":"Requirement"},"artifact":{"type":"str","default":""},
        "role":{"type":"str","default":"EVIDENCE"},"rationale":{"type":"str","default":""}}
    predicted_created=("RequirementTraceLink",)
    def build(self,doc,sel,p):
        from governance.compliance import link_requirement_artifact
        return link_requirement_artifact(doc,_obj(doc,p["requirement"],"Exigence"),_obj(doc,p["artifact"],"Artefact"),p["role"],p["rationale"])
class DescribeTraceabilityMatrixCommand(BaseCommand):
    name="AUTO_DescribeTraceabilityMatrix";description="Retourne la matrice de traçabilité — lecture seule"
    params_schema={"requirement_set":{"type":"str","default":"RequirementSet"}}
    def run(self,doc,sel=None,params=None):
        try:
            p=self.validate_params(params);from governance.compliance import traceability_matrix
            return Result(True,[],json.dumps(traceability_matrix(_obj(doc,p["requirement_set"],"Jeu d'exigences")),ensure_ascii=False))
        except Exception as exc:return Result(False,[],errors.handle(exc).message)
class CreateHomologationCaseCommand(BaseCommand):
    name="AUTO_CreateHomologationCase";description="Crée un dossier interne de conformité";transaction_label="Créer dossier d'homologation"
    params_schema={"name":{"type":"str","default":"HomologationCase"},"label":{"type":"str","default":"Dossier d'homologation interne"},
        "sets_json":{"type":"str","default":"[]"},"market":{"type":"str","default":""},"programme":{"type":"str","default":""}}
    def validate_params(self,p):
        v=super().validate_params(p)
        try:v["sets"]=json.loads(v["sets_json"])
        except Exception as exc:raise errors.UserInputError("sets_json invalide") from exc
        if not isinstance(v["sets"],list) or not all(isinstance(n,str) for n in v["sets"]):
            raise errors.UserInputError("sets_json doit être une liste de noms")
        return v
    def predict_created(self,p,s):return[p["name"]]
    def build(self,doc,sel,p):
        from governance.compliance import make_homologation_case
        return make_homologation_case(doc,p["name"],p["label"],[_obj(doc,n,"Jeu d'exigences") for n in p["sets"]],p["market"],p["programme"])
class EvaluateHomologationCaseCommand(BaseCommand):
    name="AUTO_EvaluateHomologationCase";description="Évalue et persiste le dossier d'homologation";transaction_label="Évaluer homologation"
    params_schema={"case":{"type":"str","default":"HomologationCase"}}
    def build(self,doc,sel,p):
        from governance.compliance import evaluate_homologation_case
        case=_obj(doc,p["case"],"Dossier");evaluate_homologation_case(case);return case
def register():
    if not _CORE_OK:return
    for command in (CreateRequirementSetCommand(),CreateRequirementCommand(),TransitionRequirementCommand(),LinkRequirementArtifactCommand(),
        DescribeTraceabilityMatrixCommand(),CreateHomologationCaseCommand(),EvaluateHomologationCaseCommand()):
        if not command_registry.is_registered(command.name):command_registry.register_headless(command,workbench=WORKBENCH,
            tags=("requirements","traceability","homologation"),risks=("dossier interne ; aucune certification réglementaire automatique",))
register()
