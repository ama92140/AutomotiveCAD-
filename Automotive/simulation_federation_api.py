# -*- coding: utf-8 -*-
"""CommandAPI de simulation fédérée (étape 23, indépendante de TechDraw)."""
from __future__ import annotations
import json, os
try:
    from automotive_core import command_registry, errors
    from automotive_core.commands import BaseCommand, Result
    _CORE_OK = True
except ImportError: _CORE_OK = False
WORKBENCH = "Automotive"

def _obj(doc, name, kind):
    obj = doc.getObject(name)
    if obj is None: raise errors.UserInputError("%s introuvable : %s" % (kind, name))
    return obj

class ProbeFMUCommand(BaseCommand):
    name="AUTO_ProbeFMU"; description="Inspecte modelDescription.xml sans charger les binaires";
    params_schema={"path":{"type":"str","default":""}}
    def run(self,doc,sel=None,params=None):
        try:
            values=self.validate_params(params); from simulation.fmu import inspect_fmu
            return Result(True,[],json.dumps(inspect_fmu(values["path"]),ensure_ascii=False))
        except Exception as exc:return Result(False,[],errors.handle(exc).message)

class CreateSimulationStudyCommand(BaseCommand):
    name="AUTO_CreateSimulationStudy"; description="Crée une étude de fédération multi-domaines"
    transaction_label="Créer étude de simulation fédérée"
    params_schema={"name":{"type":"str","default":"SimulationStudy"},
        "label":{"type":"str","default":"Simulation fédérée"},
        "start_time":{"type":"float","default":0.0},"stop_time":{"type":"float","default":10.0},
        "step_size":{"type":"float","default":0.01,"min":0.000001}}
    def predict_created(self,p,s):return[p["name"]]
    def build(self,doc,sel,p):
        from simulation.federation import make_study
        return make_study(doc,p["name"],p["label"],p["start_time"],p["stop_time"],p["step_size"])

class AddSimulationParticipantCommand(BaseCommand):
    name="AUTO_AddSimulationParticipant"; description="Ajoute un participant MBD/FEM/CFD/SYSTEM/CONTROL ou FMU"
    transaction_label="Ajouter participant de simulation"
    params_schema={"study":{"type":"str","default":"SimulationStudy"},"name":{"type":"str","default":"Participant"},
        "domain":{"type":"str","default":"SYSTEM"},"backend":{"type":"str","default":"described"},
        "model_path":{"type":"str","default":""},"inputs_json":{"type":"str","default":"[]"},
        "outputs_json":{"type":"str","default":"[]"},"cad_reference":{"type":"str","default":""}}
    def validate_params(self,p):
        v=super().validate_params(p)
        try:v["inputs"]=json.loads(v["inputs_json"]);v["outputs"]=json.loads(v["outputs_json"])
        except Exception as exc:raise errors.UserInputError("Variables JSON invalides") from exc
        return v
    def predict_created(self,p,s):return[p["name"]]
    def build(self,doc,sel,p):
        from simulation.federation import make_participant
        ref=_obj(doc,p["cad_reference"],"Référence CAO") if p["cad_reference"] else None
        return make_participant(doc,_obj(doc,p["study"],"Étude"),p["name"],p["domain"],p["backend"],
            p["model_path"],p["inputs"],p["outputs"],ref)

class ConnectSimulationSignalsCommand(BaseCommand):
    name="AUTO_ConnectSimulationSignals";description="Connecte une sortie participant à une entrée"
    transaction_label="Connecter signaux de simulation"
    params_schema={"study":{"type":"str","default":"SimulationStudy"},"source":{"type":"str","default":""},
        "source_variable":{"type":"str","default":""},"target":{"type":"str","default":""},
        "target_variable":{"type":"str","default":""},"scale":{"type":"float","default":1.0},
        "offset":{"type":"float","default":0.0},"sample_time":{"type":"float","default":0.01,"min":0.000001}}
    predicted_created=("SimulationCoupling",)
    def build(self,doc,sel,p):
        from simulation.federation import make_coupling
        return make_coupling(doc,_obj(doc,p["study"],"Étude"),_obj(doc,p["source"],"Source"),
            p["source_variable"],_obj(doc,p["target"],"Cible"),p["target_variable"],
            p["scale"],p["offset"],p["sample_time"])

class AuditSimulationFederationCommand(BaseCommand):
    name="AUTO_AuditSimulationFederation";description="Audite participants, variables, unités et cycles — lecture seule"
    params_schema={"study":{"type":"str","default":"SimulationStudy"}}
    def run(self,doc,sel=None,params=None):
        try:
            p=self.validate_params(params);from simulation.federation import audit_study
            return Result(True,[],json.dumps(audit_study(_obj(doc,p["study"],"Étude")),ensure_ascii=False))
        except Exception as exc:return Result(False,[],errors.handle(exc).message)

class ExportSimulationManifestCommand(BaseCommand):
    name="AUTO_ExportSimulationManifest";description="Exporte le contrat de fédération JSON sans exécuter de solveur"
    params_schema={"study":{"type":"str","default":"SimulationStudy"},"directory":{"type":"str","default":""}}
    def run(self,doc,sel=None,params=None):
        try:
            p=self.validate_params(params);from simulation.federation import federation_manifest
            data=federation_manifest(_obj(doc,p["study"],"Étude"));folder=p["directory"] or os.getcwd()
            os.makedirs(folder,exist_ok=True);path=os.path.join(folder,"simulation_federation.json")
            with open(path,"w",encoding="utf-8") as stream:json.dump(data,stream,indent=2,sort_keys=True,ensure_ascii=False)
            return Result(True,[],json.dumps({"path":path,"audit":data["audit"]},ensure_ascii=False))
        except Exception as exc:return Result(False,[],errors.handle(exc).message)

def register():
    if not _CORE_OK:return
    for c in (ProbeFMUCommand(),CreateSimulationStudyCommand(),AddSimulationParticipantCommand(),
              ConnectSimulationSignalsCommand(),AuditSimulationFederationCommand(),ExportSimulationManifestCommand()):
        if not command_registry.is_registered(c.name):command_registry.register_headless(
            c,workbench=WORKBENCH,tags=("simulation","fmi","federation"),
            risks=("socle descriptif : aucun solveur ni binaire FMU exécuté",))
register()
