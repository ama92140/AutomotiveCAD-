# -*- coding: utf-8 -*-
"""Agents pilotes purs : ils proposent des commandes, ils ne les exécutent pas."""

from .diagnostic_agent import DiagnosticPilotAgent
from .ergonomics_runtime_agent import ErgonomicsPilotAgent

__all__ = ["DiagnosticPilotAgent", "ErgonomicsPilotAgent"]
