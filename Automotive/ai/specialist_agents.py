# -*- coding: utf-8 -*-
"""Agents métier structurés, sans import FreeCAD ni exécution directe."""
from __future__ import annotations
import json
from ai.runtime_protocol import PlannedAction

DOMAIN_TOOLS={
    "architecture":frozenset({"AUTO_DescribeVehicleArchitecture","AUTO_CompareVehicleModels","AUTO_DescribeAssembly","AUTO_CompareSections"}),
    "surfaces":frozenset({"AS_AuditSurfaceQuality","AS_AnalyzeSurfaceContinuity","AS_DescribeSurfaceQualityReport"}),
    "simulation":frozenset({"AUTO_AuditSimulationFederation","AUTO_ExportSimulationManifest","AUTO_ProbeFMU"}),
    "homologation":frozenset({"AUTO_DescribeTraceabilityMatrix","AUTO_EvaluateHomologationCase","AUTO_EvaluateReleaseGate",
        "AUTO_DescribeSectionValidation","AUTO_DescribeGeometryRegressionReport"}),
}
READ_ONLY=frozenset({"AUTO_DescribeVehicleArchitecture","AUTO_CompareVehicleModels","AUTO_DescribeAssembly","AUTO_CompareSections",
    "AS_AuditSurfaceQuality","AS_DescribeSurfaceQualityReport","AUTO_AuditSimulationFederation","AUTO_ProbeFMU",
    "AUTO_DescribeTraceabilityMatrix","AUTO_EvaluateReleaseGate","AUTO_DescribeSectionValidation","AUTO_DescribeGeometryRegressionReport"})
class SpecialistAgent:
    def __init__(self,domain):
        if domain not in DOMAIN_TOOLS:raise ValueError("Domaine agent inconnu : %s"%domain)
        self.name=domain;self.allowed_tools=DOMAIN_TOOLS[domain];self.last_summary="";self.last_metadata={}
    def propose(self,prompt):
        try:data=json.loads(str(prompt))
        except Exception as exc:raise ValueError("Demande spécialiste : JSON structuré requis") from exc
        if not isinstance(data,dict) or set(data)!={"command","params","targets","reason"}:raise ValueError("Demande spécialiste : clés command, params, targets, reason requises")
        command=data["command"]
        if command not in self.allowed_tools:raise ValueError("Outil hors domaine %s : %s"%(self.name,command))
        if not isinstance(data["params"],dict) or not isinstance(data["targets"],list):raise ValueError("params objet et targets liste requis")
        if not isinstance(data["reason"],str) or not data["reason"].strip():raise ValueError("Justification métier requise")
        self.last_summary="%s : %s"%(self.name,data["reason"].strip())
        self.last_metadata={"domain":self.name,"read_only":command in READ_ONLY,"structured_request":True}
        return [PlannedAction(command,dict(data["params"]),list(data["targets"]),data["reason"].strip())]
def default_specialists():return [SpecialistAgent(name) for name in ("architecture","surfaces","simulation","homologation")]
