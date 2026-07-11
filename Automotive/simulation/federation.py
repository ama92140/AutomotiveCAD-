# -*- coding: utf-8 -*-
"""Modèle persistant de fédération MBD/FEM/CFD/système, sans solveur caché."""
from __future__ import annotations
import json, uuid

DOMAINS = ("MBD", "FEM", "CFD", "SYSTEM", "CONTROL")


def _add(obj, ptype, name, group, doc):
    if name not in obj.PropertiesList: obj.addProperty(ptype, name, group, doc)


def make_study(doc, name="SimulationStudy", label="Simulation fédérée",
               start_time=0.0, stop_time=10.0, step_size=0.01):
    if stop_time <= start_time or step_size <= 0: raise ValueError("Horizon temporel invalide")
    obj = doc.addObject("App::FeaturePython", name)
    for ptype, prop in (("App::PropertyString", "AutomotiveType"),
                        ("App::PropertyString", "StudyUUID"),
                        ("App::PropertyFloat", "StartTime"),
                        ("App::PropertyFloat", "StopTime"),
                        ("App::PropertyFloat", "StepSize"),
                        ("App::PropertyLinkList", "Participants"),
                        ("App::PropertyLinkList", "Couplings"),
                        ("App::PropertyString", "Status")):
        _add(obj, ptype, prop, "Federation", prop)
    obj.AutomotiveType = "SimulationStudy"; obj.StudyUUID = uuid.uuid4().hex
    obj.StartTime = start_time; obj.StopTime = stop_time; obj.StepSize = step_size
    obj.Participants = []; obj.Couplings = []; obj.Status = "DRAFT"; obj.Label = label
    return obj


def make_participant(doc, study, name, domain, backend, model_path="",
                     inputs=None, outputs=None, cad_reference=None):
    if domain not in DOMAINS: raise ValueError("Domaine inconnu : %s" % domain)
    metadata = None
    if model_path:
        from simulation.fmu import inspect_fmu
        metadata = inspect_fmu(model_path)
        inputs = metadata["inputs"]; outputs = metadata["outputs"]
    obj = doc.addObject("App::FeaturePython", name)
    for ptype, prop in (("App::PropertyString", "AutomotiveType"),
                        ("App::PropertyString", "ParticipantUUID"),
                        ("App::PropertyString", "Domain"),
                        ("App::PropertyString", "Backend"),
                        ("App::PropertyString", "ModelFileName"),
                        ("App::PropertyString", "ModelSHA256"),
                        ("App::PropertyString", "FMIMetadataJSON"),
                        ("App::PropertyString", "InputsJSON"),
                        ("App::PropertyString", "OutputsJSON"),
                        ("App::PropertyLink", "CADReference"),
                        ("App::PropertyString", "Status")):
        _add(obj, ptype, prop, "Federation", prop)
    obj.AutomotiveType = "SimulationParticipant"; obj.ParticipantUUID = uuid.uuid4().hex
    obj.Domain = domain; obj.Backend = backend; obj.ModelFileName = metadata["file_name"] if metadata else ""
    obj.ModelSHA256 = metadata["sha256"] if metadata else ""
    obj.FMIMetadataJSON = json.dumps(metadata or {}, sort_keys=True)
    obj.InputsJSON = json.dumps(inputs or [], sort_keys=True)
    obj.OutputsJSON = json.dumps(outputs or [], sort_keys=True)
    obj.CADReference = cad_reference; obj.Status = "DESCRIBED"; obj.Label = name
    study.Participants = list(study.Participants) + [obj]
    return obj


def make_coupling(doc, study, source, source_variable, target, target_variable,
                  scale=1.0, offset=0.0, sample_time=0.01):
    if source is target: raise ValueError("Auto-couplage interdit")
    if source not in study.Participants or target not in study.Participants:
        raise ValueError("Participants hors étude")
    if sample_time <= 0: raise ValueError("sample_time doit être positif")
    obj = doc.addObject("App::FeaturePython", "SimulationCoupling")
    for ptype, prop in (("App::PropertyString", "AutomotiveType"),
                        ("App::PropertyString", "CouplingUUID"),
                        ("App::PropertyLink", "SourceParticipant"),
                        ("App::PropertyString", "SourceVariable"),
                        ("App::PropertyLink", "TargetParticipant"),
                        ("App::PropertyString", "TargetVariable"),
                        ("App::PropertyFloat", "Scale"), ("App::PropertyFloat", "Offset"),
                        ("App::PropertyFloat", "SampleTime"),
                        ("App::PropertyString", "Status")):
        _add(obj, ptype, prop, "Coupling", prop)
    obj.AutomotiveType = "SimulationCoupling"; obj.CouplingUUID = uuid.uuid4().hex
    obj.SourceParticipant = source; obj.SourceVariable = source_variable
    obj.TargetParticipant = target; obj.TargetVariable = target_variable
    obj.Scale = scale; obj.Offset = offset; obj.SampleTime = sample_time; obj.Status = "DECLARED"
    study.Couplings = list(study.Couplings) + [obj]
    return obj


def _vars(obj, prop):
    try: return {v["name"]: v for v in json.loads(str(getattr(obj, prop)))}
    except Exception: return {}


def audit_study(study):
    participants = list(study.Participants); couplings = list(study.Couplings)
    issues, warnings, edges = [], [], []
    if len(participants) < 2: issues.append("Au moins deux participants sont requis")
    uuids = [p.ParticipantUUID for p in participants]
    if len(set(uuids)) != len(uuids): issues.append("UUID participant dupliqué")
    for c in couplings:
        source, target = c.SourceParticipant, c.TargetParticipant
        if source not in participants or target not in participants:
            issues.append("Couplage hors étude : %s" % c.Name); continue
        outputs, inputs = _vars(source, "OutputsJSON"), _vars(target, "InputsJSON")
        if c.SourceVariable not in outputs: issues.append("Sortie inconnue : %s" % c.SourceVariable)
        if c.TargetVariable not in inputs: issues.append("Entrée inconnue : %s" % c.TargetVariable)
        if c.SourceVariable in outputs and c.TargetVariable in inputs:
            su, tu = outputs[c.SourceVariable].get("unit", ""), inputs[c.TargetVariable].get("unit", "")
            if su and tu and su != tu: warnings.append("Unités différentes %s -> %s" % (su, tu))
        edges.append((source.Name, target.Name))
    # Tri topologique ; un cycle reste possible mais exige un master itératif.
    names = [p.Name for p in participants]; incoming = {n: 0 for n in names}
    graph = {n: [] for n in names}
    for a, b in edges: graph[a].append(b); incoming[b] += 1
    queue = sorted(n for n in names if incoming[n] == 0); order = []
    while queue:
        n = queue.pop(0); order.append(n)
        for nxt in graph[n]:
            incoming[nxt] -= 1
            if incoming[nxt] == 0: queue.append(nxt); queue.sort()
    cyclic = len(order) != len(names)
    if cyclic: warnings.append("Boucle de couplage : master itératif requis")
    status = "INVALID" if issues else ("INCOMPLETE" if not couplings else "READY")
    return {"status": status, "issues": issues, "warnings": warnings,
            "participants": len(participants), "couplings": len(couplings),
            "execution_order": order if not cyclic else [], "iterative_master_required": cyclic,
            "start_time": float(study.StartTime), "stop_time": float(study.StopTime),
            "step_size": float(study.StepSize), "executes_solvers": False}


def federation_manifest(study):
    audit = audit_study(study)
    return {"schema": "automotive-federation-v1", "study_uuid": study.StudyUUID,
            "audit": audit,
            "participants": [{"id": p.Name, "uuid": p.ParticipantUUID, "domain": p.Domain,
                "backend": p.Backend, "model_file": p.ModelFileName, "sha256": p.ModelSHA256,
                "inputs": json.loads(p.InputsJSON), "outputs": json.loads(p.OutputsJSON)}
                for p in study.Participants],
            "couplings": [{"source": c.SourceParticipant.Name, "source_variable": c.SourceVariable,
                "target": c.TargetParticipant.Name, "target_variable": c.TargetVariable,
                "scale": float(c.Scale), "offset": float(c.Offset),
                "sample_time": float(c.SampleTime)} for c in study.Couplings]}
