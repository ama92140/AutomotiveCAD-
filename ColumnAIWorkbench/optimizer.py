import math
import os
import random
import sys


def _ensure_module_dir_on_syspath():
    module_dir = os.path.dirname(os.path.abspath(__file__))
    if module_dir not in sys.path:
        sys.path.insert(0, module_dir)
    return module_dir


_ensure_module_dir_on_syspath()
from fem_analysis import run_fem_analysis


def evaluate_design(length, diameter, thickness):
    deformation = run_fem_analysis(force=1000)
    weight = math.pi * length * ((diameter / 2) ** 2 - ((diameter / 2) - thickness) ** 2)
    cost = weight * 0.5
    eco_score = 1 / thickness

    return {
        "length": length,
        "diameter": diameter,
        "thickness": thickness,
        "weight": weight,
        "deformation": deformation,
        "cost": cost,
        "eco_score": eco_score,
    }


def optimize_design(iterations=20):
    designs = []
    for _ in range(iterations):
        length = random.randint(450, 550)
        diameter = random.randint(35, 45)
        thickness = random.uniform(2.5, 4.5)
        design = evaluate_design(length, diameter, thickness)
        designs.append(design)
    return designs


def get_best_design(designs, strategy):
    if strategy == "sécurité":
        return min(designs, key=lambda d: d["deformation"])
    if strategy == "économie":
        return min(designs, key=lambda d: d["cost"])
    if strategy == "écologie":
        return max(designs, key=lambda d: d["eco_score"])
    if strategy == "légèreté":
        return min(designs, key=lambda d: d["weight"])
    raise ValueError("Stratégie non reconnue")
