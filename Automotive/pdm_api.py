# -*- coding: utf-8 -*-
"""CommandAPI PDM/PLM léger local (étape 25)."""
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
class CreatePDMRepositoryCommand(BaseCommand):
    name="AUTO_CreatePDMRepository";description="Crée le référentiel PDM local du document";transaction_label="Créer référentiel PDM"
    params_schema={"name":{"type":"str","default":"PDMRepository"},"label":{"type":"str","default":"PDM Automotive local"}}
    def predict_created(self,p,s):return[p["name"]]
    def build(self,doc,sel,p):
        from governance.pdm import make_repository
        return make_repository(doc,p["name"],p["label"])
class RegisterPDMItemCommand(BaseCommand):
    name="AUTO_RegisterPDMItem";description="Enregistre une cible comme article/révision PDM";transaction_label="Enregistrer article PDM"
    params_schema={"repository":{"type":"str","default":"PDMRepository"},"target":{"type":"str","default":""},
        "item_number":{"type":"str","default":""},"revision":{"type":"str","default":"A"},
        "description":{"type":"str","default":""},"actor":{"type":"str","default":"system"}}
    predicted_created=("PDMItem",)
    def build(self,doc,sel,p):
        from governance.pdm import register_item
        return register_item(doc,_obj(doc,p["repository"],"Référentiel"),_obj(doc,p["target"],"Cible"),
            p["item_number"],p["revision"],p["description"],p["actor"])
class LockPDMItemCommand(BaseCommand):
    name="AUTO_LockPDMItem";description="Pose un verrou local ; seul le SHA-256 du jeton est conservé";transaction_label="Verrouiller article PDM"
    params_schema={"repository":{"type":"str","default":"PDMRepository"},"item":{"type":"str","default":"PDMItem"},
                   "owner":{"type":"str","default":""},"token":{"type":"str","default":""}}
    def build(self,doc,sel,p):
        from governance.pdm import lock_item
        return lock_item(_obj(doc,p["repository"],"Référentiel"),_obj(doc,p["item"],"Article"),p["owner"],p["token"])
class UnlockPDMItemCommand(BaseCommand):
    name="AUTO_UnlockPDMItem";description="Retire un verrou après vérification du jeton";transaction_label="Déverrouiller article PDM"
    params_schema={"repository":{"type":"str","default":"PDMRepository"},"item":{"type":"str","default":"PDMItem"},
                   "token":{"type":"str","default":""},"actor":{"type":"str","default":"system"}}
    def build(self,doc,sel,p):
        from governance.pdm import unlock_item
        return unlock_item(_obj(doc,p["repository"],"Référentiel"),_obj(doc,p["item"],"Article"),p["token"],p["actor"])
class ComparePDMItemCommand(BaseCommand):
    name="AUTO_ComparePDMItem";description="Compare l'article courant à son snapshot de révision — lecture seule"
    params_schema={"item":{"type":"str","default":"PDMItem"}}
    def run(self,doc,sel=None,params=None):
        try:
            p=self.validate_params(params);from governance.pdm import compare_item
            return Result(True,[],json.dumps(compare_item(_obj(doc,p["item"],"Article")),ensure_ascii=False))
        except Exception as exc:return Result(False,[],errors.handle(exc).message)
class TransitionPDMItemCommand(BaseCommand):
    name="AUTO_TransitionPDMItem";description="Change le statut IN_WORK/FROZEN/RELEASED/OBSOLETE";transaction_label="Transition article PDM"
    params_schema={"repository":{"type":"str","default":"PDMRepository"},"item":{"type":"str","default":"PDMItem"},
                   "status":{"type":"str","default":"FROZEN"},"actor":{"type":"str","default":"system"}}
    def build(self,doc,sel,p):
        from governance.pdm import transition_item
        return transition_item(_obj(doc,p["repository"],"Référentiel"),_obj(doc,p["item"],"Article"),p["status"],p["actor"])
class CreatePDMRevisionCommand(BaseCommand):
    name="AUTO_CreatePDMRevision";description="Crée une nouvelle révision reliée à la précédente diffusée";transaction_label="Créer révision PDM"
    params_schema={"repository":{"type":"str","default":"PDMRepository"},"item":{"type":"str","default":"PDMItem"},
                   "revision":{"type":"str","default":"B"},"actor":{"type":"str","default":"system"}}
    predicted_created=("PDMItem",)
    def build(self,doc,sel,p):
        from governance.pdm import create_revision
        return create_revision(doc,_obj(doc,p["repository"],"Référentiel"),_obj(doc,p["item"],"Article"),p["revision"],p["actor"])
class CreatePDMMilestoneCommand(BaseCommand):
    name="AUTO_CreatePDMMilestone";description="Crée un jalon avec articles requis et baseline optionnelle";transaction_label="Créer jalon PDM"
    params_schema={"repository":{"type":"str","default":"PDMRepository"},"code":{"type":"str","default":"M1"},
        "label":{"type":"str","default":"Jalon"},"items_json":{"type":"str","default":"[]"},"baseline":{"type":"str","default":""}}
    def validate_params(self,p):
        v=super().validate_params(p)
        try:v["items"]=json.loads(v["items_json"])
        except Exception as exc:raise errors.UserInputError("items_json invalide") from exc
        return v
    predicted_created=("PDMMilestone",)
    def build(self,doc,sel,p):
        from governance.pdm import make_milestone
        items=[_obj(doc,n,"Article") for n in p["items"]];baseline=_obj(doc,p["baseline"],"Baseline") if p["baseline"] else None
        return make_milestone(doc,_obj(doc,p["repository"],"Référentiel"),p["code"],p["label"],items,baseline)
class EvaluatePDMMilestoneCommand(BaseCommand):
    name="AUTO_EvaluatePDMMilestone";description="Évalue un jalon sans modifier le document"
    params_schema={"milestone":{"type":"str","default":"PDMMilestone"}}
    def run(self,doc,sel=None,params=None):
        try:
            p=self.validate_params(params);from governance.pdm import evaluate_milestone
            return Result(True,[],json.dumps(evaluate_milestone(_obj(doc,p["milestone"],"Jalon")),ensure_ascii=False))
        except Exception as exc:return Result(False,[],errors.handle(exc).message)
class AchievePDMMilestoneCommand(BaseCommand):
    name="AUTO_AchievePDMMilestone";description="Clôture un jalon uniquement si son évaluation est READY";transaction_label="Atteindre jalon PDM"
    params_schema={"repository":{"type":"str","default":"PDMRepository"},"milestone":{"type":"str","default":"PDMMilestone"},
                   "actor":{"type":"str","default":"system"}}
    def build(self,doc,sel,p):
        from governance.pdm import achieve_milestone
        milestone,_report=achieve_milestone(_obj(doc,p["repository"],"Référentiel"),_obj(doc,p["milestone"],"Jalon"),p["actor"]);return milestone
def register():
    if not _CORE_OK:return
    commands=(CreatePDMRepositoryCommand(),RegisterPDMItemCommand(),LockPDMItemCommand(),UnlockPDMItemCommand(),
        ComparePDMItemCommand(),TransitionPDMItemCommand(),CreatePDMRevisionCommand(),CreatePDMMilestoneCommand(),
        EvaluatePDMMilestoneCommand(),AchievePDMMilestoneCommand())
    for command in commands:
        if not command_registry.is_registered(command.name):command_registry.register_headless(command,workbench=WORKBENCH,
            tags=("pdm","plm","configuration"),risks=("référentiel local FCStd ; aucun verrou distribué ni serveur PLM",))
register()
