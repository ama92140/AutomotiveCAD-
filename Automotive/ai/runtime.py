# -*- coding: utf-8 -*-
"""Runtime sûr : plan -> dry-run -> confirmation humaine -> exécution."""

from __future__ import annotations

import time

from ai.pilot_agents import DiagnosticPilotAgent, ErgonomicsPilotAgent
from ai.specialist_agents import default_specialists
from ai.runtime_protocol import ExecutionPlan, PlanStatus, report_to_dict


class RuntimeError(Exception):
    """Refus contrôlé du runtime (jamais une erreur FreeCAD brute)."""


class SafeAgentRuntime:
    def __init__(self, bridge, agents=None, ttl_seconds: int = 900):
        self._bridge = bridge
        defaults = (DiagnosticPilotAgent(), ErgonomicsPilotAgent(), *default_specialists())
        self._agents = {agent.name: agent for agent in (agents or defaults)}
        self._plans = {}
        self._confirmed_digests = {}
        self._ttl_seconds = max(1, int(ttl_seconds))

    def propose(self, agent_name: str, prompt: str) -> dict:
        agent = self._agents.get(str(agent_name or "").lower())
        if agent is None:
            raise RuntimeError("Agent pilote inconnu : %s" % agent_name)
        try:
            actions = agent.propose(prompt)
        except ValueError as exc:
            raise RuntimeError(str(exc))
        except Exception as exc:
            # Les adaptateurs fournisseurs garantissent des messages sans clé.
            # La frontière empêche toute exception réseau de remonter dans Qt.
            raise RuntimeError("Planificateur IA indisponible : %s" % exc)
        if not actions:
            raise RuntimeError("L'agent n'a proposé aucune action")
        for action in actions:
            if action.command not in agent.allowed_tools:
                raise RuntimeError("Outil hors liste blanche : %s" % action.command)
            planned = self._bridge.plan(action.command, action.params, action.targets)
            if not planned.get("ok"):
                raise RuntimeError("Plan refusé pour %s : %s" % (
                    action.command, "; ".join(planned.get("issues", []))))
        plan = ExecutionPlan(
            agent=agent.name, prompt=str(prompt), actions=list(actions),
            summary=(getattr(agent, "last_summary", "")
                     or "%d action(s) proposée(s) par l'agent %s" % (len(actions), agent.name)),
            metadata=dict(getattr(agent, "last_metadata", {}) or {}),
        )
        self._plans[plan.plan_id] = plan
        self._dry_run(plan)
        return plan.to_dict()

    def confirm(self, plan_id: str, digest: str) -> dict:
        plan = self._get_active(plan_id)
        if plan.status != PlanStatus.CONFIRMATION_REQUIRED:
            raise RuntimeError("Ce plan n'attend pas de confirmation")
        if digest != plan.action_digest():
            plan.status = PlanStatus.FAILED
            plan.error = "Empreinte du plan modifiée"
            raise RuntimeError(plan.error)
        self._confirmed_digests[plan.plan_id] = digest
        plan.status = PlanStatus.CONFIRMED
        return plan.to_dict()

    def execute(self, plan_id: str) -> dict:
        plan = self._get_active(plan_id)
        if plan.status != PlanStatus.CONFIRMED:
            raise RuntimeError("Confirmation humaine requise avant exécution")
        digest = self._confirmed_digests.pop(plan.plan_id, None)
        if digest != plan.action_digest():
            plan.status = PlanStatus.FAILED
            plan.error = "Le plan a changé après confirmation"
            raise RuntimeError(plan.error)
        for action in plan.actions:
            report = self._bridge.execute(action.command, action.params, action.targets)
            plan.executions.append(report_to_dict(report))
            if not report.ok:
                plan.status = PlanStatus.FAILED
                plan.error = report.message
                return plan.to_dict()
        plan.status = PlanStatus.EXECUTED
        return plan.to_dict()

    def confirm_and_execute(self, plan_id: str, digest: str) -> dict:
        self.confirm(plan_id, digest)
        return self.execute(plan_id)

    def reject(self, plan_id: str) -> dict:
        plan = self._get_active(plan_id)
        if plan.status in (PlanStatus.EXECUTED, PlanStatus.REJECTED):
            raise RuntimeError("Plan déjà terminé")
        self._confirmed_digests.pop(plan.plan_id, None)
        plan.status = PlanStatus.REJECTED
        return plan.to_dict()

    def get_plan(self, plan_id: str) -> dict:
        return self._get_active(plan_id).to_dict()

    def _dry_run(self, plan: ExecutionPlan) -> None:
        for action in plan.actions:
            report = self._bridge.dry_run(action.command, action.params, action.targets)
            plan.dry_runs.append(report_to_dict(report))
            if not report.ok:
                plan.status = PlanStatus.DRY_RUN_FAILED
                plan.error = report.message
                return
        plan.status = PlanStatus.CONFIRMATION_REQUIRED

    def _get_active(self, plan_id: str) -> ExecutionPlan:
        plan = self._plans.get(str(plan_id or ""))
        if plan is None:
            raise RuntimeError("Plan inconnu")
        if (time.time() - plan.created_at > self._ttl_seconds
                and plan.status not in (PlanStatus.EXECUTED, PlanStatus.REJECTED, PlanStatus.FAILED)):
            plan.status = PlanStatus.EXPIRED
            self._confirmed_digests.pop(plan.plan_id, None)
        if plan.status == PlanStatus.EXPIRED:
            raise RuntimeError("Plan expiré ; créez une nouvelle proposition")
        return plan
