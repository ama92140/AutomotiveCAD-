"""Base contracts of the headless forming solver core."""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum

from .history import SolverHistory


class SolverMode(Enum):
    EXPLICIT = "explicit"
    IMPLICIT = "implicit"


@dataclass
class SolverControls:
    mode: SolverMode
    restart_budget: int = 10
    max_iterations: int = 20
    force_tol: float = 1e-3
    disp_tol: float = 1e-3
    energy_tol: float = 1e-4
    stop_time: float = 1.0
    stop_stroke: float = 0.0
    cpu_limit_s: float = 0.0
    sensor_thinning_max: float = 0.0
    dt_safety: float = 0.9
    max_events: int = 5000


@dataclass
class SolverInput:
    material: dict
    sheet: dict
    blank: dict
    tools: list
    steps: list
    drawbeads: list
    controls: SolverControls


@dataclass
class SolverOutput:
    major_strain: float
    minor_strain: float
    thinning_percent: float
    fld0: float
    safety_margin: float
    draw_ratio: float
    stop_reason: str
    history: "SolverHistory"

    def as_dict(self) -> dict:
        return {
            "MajorStrain": self.major_strain,
            "MinorStrain": self.minor_strain,
            "ThinningPercent": self.thinning_percent,
            "FLD0": self.fld0,
            "SafetyMargin": self.safety_margin,
            "DrawRatio": self.draw_ratio,
            "StopReason": self.stop_reason,
        }


class SolverAdapter(ABC):
    name: str = ""

    @abstractmethod
    def solve(self, data: SolverInput, progress=None, should_cancel=None,
              history=None) -> SolverOutput:
        """Run the solver and return its output."""
