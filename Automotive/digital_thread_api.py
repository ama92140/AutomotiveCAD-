# -*- coding: utf-8 -*-
"""CommandAPI du fil numérique et de la gestion de configuration (étape 24)."""
from __future__ import annotations
import json
try:
    from automotive_core import command_registry,errors
    from automotive_core.commands import BaseCommand,Result
    _CORE_OK=True
except ImportError:_CORE_OK=False
WORKBENCH="Automotive"
def _obj(doc,name,typ):
    obj=doc.getObject(name)
    if obj is None:raise errors.UserInputError("%s introuvable : %s"%(typ,name))
    return obj

class CreateEngineeringBaselineCommand(BaseCommand):
    name="AUTO_CreateEngineeringBaseline";description="Capture une baseline révisionnée du document"
    transaction_label="Créer baseline d'ingénierie"
    params_schema={"name":{"type":"str","default":"EngineeringBaseline"},"revision":{"type":"str","default":"A"},
        "description":{"type":"str","default":""},"source_commit":{"type":"str","default":""}}
    def predict_created(self,p,s):return[p["name"]]
    def build(self,doc,sel,p):
        from governance.digital_thread import make_baseline
        return make_baseline(doc,p["name"],p["revision"],p["description"],p["source_commit"])

class CompareEngineeringBaselineCommand(BaseCommand):
    name="AUTO_CompareEngineeringBaseline";description="Détecte ajouts, suppressions et modifications — lecture seule"
    params_schema={"baseline":{"type":"str","default":"EngineeringBaseline"}}
    def run(self,doc,sel=None,params=None):
        try:
            p=self.validate_params(params);from governance.digital_thread import compare_baseline
            return Result(True,[],json.dumps(compare_baseline(doc,_obj(doc,p["baseline"],"Baseline")),ensure_ascii=False))
        except Exception as exc:return Result(False,[],errors.handle(exc).message)

class CreateEngineeringChangeRequestCommand(BaseCommand):
    name="AUTO_CreateEngineeringChangeRequest";description="Crée une demande de modification liée aux cibles"
    transaction_label="Créer demande de modification"
    params_schema={"title":{"type":"str","default":"Modification"},"rationale":{"type":"str","default":""},
                   "severity":{"type":"str","default":"MEDIUM"}}
    predicted_created=("EngineeringChangeRequest",)
    def build(self,doc,sel,p):
        from governance.digital_thread import make_change_request
        return make_change_request(doc,p["title"],p["rationale"],p["severity"],[o for o,_sub in sel or []])

class TransitionEngineeringChangeCommand(BaseCommand):
    name="AUTO_TransitionEngineeringChange";description="Applique une transition contrôlée DRAFT/SUBMITTED/APPROVED/REJECTED/IMPLEMENTED"
    transaction_label="Transition demande de modification"
    params_schema={"ecr":{"type":"str","default":"EngineeringChangeRequest"},
                   "status":{"type":"str","default":"SUBMITTED"},"decision":{"type":"str","default":""}}
    def build(self,doc,sel,p):
        from governance.digital_thread import transition_change
        return transition_change(_obj(doc,p["ecr"],"ECR"),p["status"],p["decision"])

class EvaluateReleaseGateCommand(BaseCommand):
    name="AUTO_EvaluateReleaseGate";description="Évalue la porte de diffusion sans modifier le document"
    params_schema={"baseline":{"type":"str","default":"EngineeringBaseline"}}
    def run(self,doc,sel=None,params=None):
        try:
            p=self.validate_params(params);from governance.digital_thread import evaluate_release_gate
            return Result(True,[],json.dumps(evaluate_release_gate(doc,_obj(doc,p["baseline"],"Baseline")),ensure_ascii=False))
        except Exception as exc:return Result(False,[],errors.handle(exc).message)

class ReleaseEngineeringBaselineCommand(BaseCommand):
    name="AUTO_ReleaseEngineeringBaseline";description="Diffuse une baseline uniquement si la porte est READY"
    transaction_label="Diffuser baseline d'ingénierie"
    params_schema={"baseline":{"type":"str","default":"EngineeringBaseline"}}
    def build(self,doc,sel,p):
        from governance.digital_thread import release_baseline
        baseline,_report=release_baseline(doc,_obj(doc,p["baseline"],"Baseline"));return baseline

def register():
    if not _CORE_OK:return
    for command in (CreateEngineeringBaselineCommand(),CompareEngineeringBaselineCommand(),
        CreateEngineeringChangeRequestCommand(),TransitionEngineeringChangeCommand(),
        EvaluateReleaseGateCommand(),ReleaseEngineeringBaselineCommand()):
        if not command_registry.is_registered(command.name):command_registry.register_headless(
            command,workbench=WORKBENCH,tags=("governance","baseline","digital-thread"),
            risks=("diffusion locale descriptive ; aucune écriture PLM externe",))
register()
