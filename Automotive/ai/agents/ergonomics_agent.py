# -*- coding: utf-8 -*-
"""ErgonomicsAgent — agent IA en charge des cotes ergonomiques véhicule.

Référentiel : document interne Renault DPC, "Définition des caractéristiques
dimensionnelles des véhicules" (8e édition, 2014, ~520 variables).

Repère officiel
---------------
- X = 0 : axe de la roue avant (positif vers l'arrière)
- Y = 0 : axe de caisse (positif vers la droite conducteur)
- Z = 0 : point dur sous caisse (positif vers le haut)
- Véhicule à vide, en position de référence sol.

Point HX (point H conducteur) :
- ouverture tronc/cuisse 97°
- ouverture cuisse/jambe (genou) 132° (référence)
- cheville 86°
- buste à 25° de la verticale.

Périmètre V1
------------
- Rubriques : Accessibilité Avant (AA), Accessibilité Arrière (AR),
  Habitabilité Avant (HV), Habitabilité Arrière (HR).
- Catégories supportées : B, C, SUV, K (break).
- Mannequin : H50 corps + H95 tête, fourni en STEP, simplement *placé*
  par l'agent (l'agent ne touche pas l'API FreeCAD : il retourne un
  descripteur consommé par la couche `core/`).
- Cotes © : uniquement les formules officielles du document Renault
  (pages 153-156). Aucune formule inventée.

Hors périmètre V1
-----------------
Sièges (HV90+, HR90+ ...), Pédalier, Volant, LV, FM-BR, Vision (CB-OE-VI),
Accessoires, Coffre, Boucles, 3e rangée (HF*), F5%.

Statut : SQUELETTE V1 — défauts plausibles, dérivées officielles non
encore figées (helpers retournent {}), pas encore connecté à un LLM. Une
méthode `from_prompt` est prévue pour la phase d'entraînement future.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any, Dict, List, Mapping, Optional, Tuple


# Toutes les fonctions trigonométriques du document Renault travaillent en
# degrés. On expose des wrappers locaux pour coller à la notation du PDF
# (SIN(x) ⇒ sin degrés, ATAN(x) ⇒ atan en degrés, etc.) et rester fidèle
# à la transcription des équations p.159-162.

def _sin(x_deg: float) -> float:
    return math.sin(math.radians(x_deg))

def _cos(x_deg: float) -> float:
    return math.cos(math.radians(x_deg))

def _tan(x_deg: float) -> float:
    return math.tan(math.radians(x_deg))

def _atan(x: float) -> float:
    return math.degrees(math.atan(x))


def _get(d: Mapping[str, float], key: str) -> Optional[float]:
    v = d.get(key)
    return float(v) if v is not None else None


# =============================================================================
# Constantes
# =============================================================================


class VehicleCategory(str, Enum):
    """Catégories Renault supportées en V1."""

    B = "B"        # citadine polyvalente
    C = "C"        # compacte
    SUV = "SUV"    # SUV / crossover
    K = "K"        # break


ERGO_RUBRICS_V1 = ("AA", "AR", "HV", "HR")

OUT_OF_SCOPE_V1 = (
    "HF", "SIEGES", "PEDALIER", "VOLANT", "LV", "FM_BR",
    "VISION", "ACCESSOIRES", "COFFRE", "BOUCLES",
)


# =============================================================================
# Dataclasses I/O
# =============================================================================


@dataclass
class MannequinPlacement:
    """Descripteur de placement d'un mannequin STEP.

    L'agent ne touche pas FreeCAD : il décrit *où* placer le STEP.
    La couche `core/` consomme ce descripteur pour l'instancier.
    """

    name: str
    step_path: str
    x: float
    y: float
    z: float
    rx_deg: float = 0.0
    ry_deg: float = 0.0
    rz_deg: float = 0.0
    notes: str = ""


@dataclass
class ErgoInputs:
    """Entrées attendues par l'agent (issues de l'Architecture Agent + UI)."""

    category: VehicleCategory = VehicleCategory.C
    wheelbase: Optional[float] = None
    front_overhang: Optional[float] = None
    rear_overhang: Optional[float] = None
    overall_width: Optional[float] = None
    overall_height: Optional[float] = None
    hx_driver: Tuple[float, float, float] = (1500.0, 360.0, 270.0)
    hx_rear: Tuple[float, float, float] = (2400.0, 360.0, 290.0)


@dataclass
class ErgoCDC:
    """Cahier des charges ergonomique structuré."""

    category: str
    accessibility_av: Dict[str, float] = field(default_factory=dict)  # AAxx
    accessibility_ar: Dict[str, float] = field(default_factory=dict)  # ARxx
    habitability_av: Dict[str, float] = field(default_factory=dict)   # HVxx
    habitability_ar: Dict[str, float] = field(default_factory=dict)   # HRxx
    derived: Dict[str, float] = field(default_factory=dict)           # cotes ©
    inputs_from_architecture: Dict[str, Any] = field(default_factory=dict)
    out_of_scope_v1: Tuple[str, ...] = OUT_OF_SCOPE_V1
    validation: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["out_of_scope_v1"] = list(self.out_of_scope_v1)
        return d


# =============================================================================
# Valeurs plausibles par catégorie (V1)
# =============================================================================
#
# Toutes les cotes sont en millimètres. Ordres de grandeur cohérents avec
# le segment, destinés à être remplacés par des datasets réels.

# Accessibilité AV — inclut les cotes mesurées nécessaires aux formules ©
# Calage :
#   AA05 = hauteur HX / sol → positionné plus haut que HV01 pour que
#          AA27 reste positif.
#   AA26 = talon → snap'on bavolet (vertical) → petit (bavolet bas).
_DEFAULT_AA: Dict[str, Dict[str, float]] = {
    "B":   {"AA02": 67, "AA05": 400, "AA10": 300, "AA11": 420, "AA17": 620,
            "AA18": 420, "AA20": 610, "AA26": 90, "AA40": 1100},
    "C":   {"AA02": 68, "AA05": 420, "AA10": 310, "AA11": 435, "AA17": 640,
            "AA18": 430, "AA20": 630, "AA26": 100, "AA40": 1130},
    "SUV": {"AA02": 70, "AA05": 520, "AA10": 340, "AA11": 460, "AA17": 720,
            "AA18": 455, "AA20": 660, "AA26": 120, "AA40": 1170},
    "K":   {"AA02": 68, "AA05": 430, "AA10": 315, "AA11": 440, "AA17": 650,
            "AA18": 435, "AA20": 635, "AA26": 105, "AA40": 1140},
}

# Accessibilité AR
_DEFAULT_AR: Dict[str, Dict[str, float]] = {
    "B":   {"AR02": 70, "AR05": 340, "AR06": 560, "AR10": 240, "AR17": 80},
    "C":   {"AR02": 72, "AR05": 360, "AR06": 580, "AR10": 255, "AR17": 85},
    "SUV": {"AR02": 72, "AR05": 430, "AR06": 620, "AR10": 290, "AR17": 100},
    "K":   {"AR02": 72, "AR05": 370, "AR06": 590, "AR10": 260, "AR17": 90},
}

# Habitabilité AV
_DEFAULT_HV: Dict[str, Dict[str, float]] = {
    "B":   {"HV01": 260, "HV03": 120, "HV04": 110, "HV06": 900, "HV07": 880,
            "HV11": 180, "HV20": 130, "HV25": 275, "HV29": 640, "HV39": 95},
    "C":   {"HV01": 270, "HV03": 125, "HV04": 115, "HV06": 920, "HV07": 895,
            "HV11": 185, "HV20": 140, "HV25": 285, "HV29": 655, "HV39": 100},
    "SUV": {"HV01": 330, "HV03": 130, "HV04": 115, "HV06": 960, "HV07": 930,
            "HV11": 200, "HV20": 160, "HV25": 345, "HV29": 695, "HV39": 110},
    "K":   {"HV01": 280, "HV03": 125, "HV04": 115, "HV06": 930, "HV07": 900,
            "HV11": 190, "HV20": 145, "HV25": 295, "HV29": 665, "HV39": 100},
}

# Habitabilité AR
_DEFAULT_HR: Dict[str, Dict[str, float]] = {
    "B":   {"HR01": 260, "HR02": 630, "HR03": 10, "HR05": 220, "HR06": 880,
            "HR07": 855, "HR11": 700, "HR19": 140, "HR20": 160, "HR21": 70,
            "HR39": 1380},
    "C":   {"HR01": 270, "HR02": 650, "HR03": 15, "HR05": 230, "HR06": 895,
            "HR07": 870, "HR11": 720, "HR19": 145, "HR20": 165, "HR21": 75,
            "HR39": 1410},
    "SUV": {"HR01": 320, "HR02": 680, "HR03": 20, "HR05": 260, "HR06": 935,
            "HR07": 905, "HR11": 750, "HR19": 160, "HR20": 175, "HR21": 85,
            "HR39": 1460},
    "K":   {"HR01": 280, "HR02": 660, "HR03": 15, "HR05": 235, "HR06": 910,
            "HR07": 880, "HR11": 725, "HR19": 150, "HR20": 168, "HR21": 78,
            "HR39": 1430},
}

# Cotes issues d'autres rubriques (Architecture, Sièges AV/AR, Volant,
# Vision) indispensables aux formules © du périmètre V1 ergo. L'agent
# les injecte dans la vue fusionnée `compute_derived` via
# `cdc.inputs_from_architecture` (puits commun en V1 pour toutes les
# dépendances transverses).
_DEFAULT_SHARED: Dict[str, Dict[str, float]] = {
    "B":   {"H0": 880, "H3": 0.0, "XA": 680, "LA": 1730, "W1": 1370,
            "SA01": 340, "SA11": 220, "SA16": 24, "SA73": 120,
            "SR01": 340, "SR06": 220, "VI20": 25, "VO12": 420},
    "C":   {"H0": 900, "H3": 0.0, "XA": 700, "LA": 1790, "W1": 1420,
            "SA01": 350, "SA11": 240, "SA16": 24, "SA73": 125,
            "SR01": 350, "SR06": 230, "VI20": 25, "VO12": 430},
    "SUV": {"H0": 940, "H3": 0.0, "XA": 720, "LA": 1850, "W1": 1470,
            "SA01": 365, "SA11": 240, "SA16": 24, "SA73": 130,
            "SR01": 365, "SR06": 260, "VI20": 25, "VO12": 450},
    "K":   {"H0": 910, "H3": 0.0, "XA": 705, "LA": 1800, "W1": 1430,
            "SA01": 355, "SA11": 240, "SA16": 24, "SA73": 127,
            "SR01": 355, "SR06": 235, "VI20": 25, "VO12": 435},
}


# =============================================================================
# Helpers de calcul des cotes © (formules officielles uniquement)
# =============================================================================
#
# Les cotes © sont définies pages 153-156 du document Renault DPC.
# Les fonctions ci-dessous sont volontairement vides : tant que la
# correspondance code→équation n'a pas été figée avec l'utilisateur,
# nous refusons de produire des chiffres faux. Chaque docstring porte
# le périmètre attendu et la page source.


#
# Les formules ci-dessous sont la transcription littérale des équations
# du document Renault DPC, pages 159-162 ("EQUATIONS DES COTES CALCULEES").
# Toute cote © non présente dans ces pages n'est PAS calculée par l'agent
# (elle reste une mesure d'entrée).
#
# Chaque helper accepte une vue unique `d` (fusion des rubriques AA/AR/HV/HR
# + cotes d'autres rubriques référencées par les formules : HV01..HV30,
# SA01, SA11, SA16, SA73, SR01, SR06, VI20, H0, H3, XA, LA, W1, HR01..HR21).
# Les cotes manquantes en entrée ⇒ la dérivée correspondante est sautée
# (pas d'erreur, pas de valeur fausse).


def _try(fn):
    """Exécute fn() et retourne None si une dépendance manque (TypeError)."""
    try:
        return fn()
    except (TypeError, KeyError, ValueError, ZeroDivisionError):
        return None


def _aa_derived(d: Mapping[str, float]) -> Dict[str, float]:
    """Cotes © de la rubrique Accessibilité AV (doc Renault, p.159).

    Formules officielles transcrites :
        AA01 = AA10 + AA15
        AA09 = AA10 / SIN(ATAN(AA10/AA11))
        AA12 = AA05 + AA10
        AA15 = HV01 - AA26
        AA27 = AA05 - HV01 - ((HV02 - HV11) * TAN(VI20))
        AA71 = AA05 - SA73 - SIN(SA16 - VI20) * HV04         si HV04 < 120
             = AA05 - SA73 - SIN(SA16 - VI20) * 120          si HV04 > 120
    """
    g = lambda k: _get(d, k)
    out: Dict[str, float] = {}

    v = _try(lambda: g("AA10") + g("AA15"))
    if v is not None: out["AA01"] = v

    v = _try(lambda: g("AA10") / _sin(_atan(g("AA10") / g("AA11"))))
    if v is not None: out["AA09"] = v

    v = _try(lambda: g("AA05") + g("AA10"))
    if v is not None: out["AA12"] = v

    v = _try(lambda: g("HV01") - g("AA26"))
    if v is not None: out["AA15"] = v

    v = _try(lambda: g("AA05") - g("HV01") - ((g("HV02") - g("HV11")) * _tan(g("VI20"))))
    if v is not None: out["AA27"] = v

    def _aa71():
        hv04 = g("HV04")
        base = g("AA05") - g("SA73") - _sin(g("SA16") - g("VI20"))
        eff = hv04 if hv04 is not None and hv04 <= 120 else 120
        return g("AA05") - g("SA73") - _sin(g("SA16") - g("VI20")) * eff
    v = _try(_aa71)
    if v is not None: out["AA71"] = v

    return out


def _ar_derived(d: Mapping[str, float]) -> Dict[str, float]:
    """Cotes © de la rubrique Accessibilité AR (p.159).

    Formules officielles transcrites :
        AR01 = AR06 + HR01 - AR19
        AR15 = AR10 + SR06
        AR19 = HR01 - AR30
        AR28 = AA18 + (SA01 - SR01)
        AR30 = AR05 - (TAN(VI20) * SR06) - AR17
    """
    g = lambda k: _get(d, k)
    out: Dict[str, float] = {}

    v = _try(lambda: g("AR06") + g("HR01") - g("AR19"))
    if v is not None: out["AR01"] = v

    v = _try(lambda: g("AR10") + g("SR06"))
    if v is not None: out["AR15"] = v

    v = _try(lambda: g("HR01") - g("AR30"))
    if v is not None: out["AR19"] = v

    v = _try(lambda: g("AA18") + (g("SA01") - g("SR01")))
    if v is not None: out["AR28"] = v

    v = _try(lambda: g("AR05") - (_tan(g("VI20")) * g("SR06")) - g("AR17"))
    if v is not None: out["AR30"] = v

    return out


def _hv_derived(d: Mapping[str, float]) -> Dict[str, float]:
    """Cotes © de la rubrique Habitabilité AV (p.159-160).

    Formules officielles transcrites :
        HV02 = H0 - HR02
        HV10 = HV01 + HV06
        HV13 = XA + HV02
        HV21 = HV20 + AA05
        HV23 = 0.5 * (LA - W1)
        HV30 = HV29 - 19
        HV37 = HV30 + (SA11 / 2)
        HV38 = HV39 + (SA11 / 2)
        HV70 = HV01 - SA73
        HV71 = HV70 - (HV04 * SIN(SA16))                     si HV04 < 120
             = HV70 - (120  * SIN(SA16))                     si HV04 > 120
    """
    g = lambda k: _get(d, k)
    out: Dict[str, float] = {}

    v = _try(lambda: g("H0") - g("HR02"))
    if v is not None: out["HV02"] = v

    v = _try(lambda: g("HV01") + g("HV06"))
    if v is not None: out["HV10"] = v

    v = _try(lambda: g("XA") + g("HV02"))
    if v is not None: out["HV13"] = v

    v = _try(lambda: g("HV20") + g("AA05"))
    if v is not None: out["HV21"] = v

    v = _try(lambda: 0.5 * (g("LA") - g("W1")))
    if v is not None: out["HV23"] = v

    v = _try(lambda: g("HV29") - 19)
    if v is not None: out["HV30"] = v

    v = _try(lambda: g("HV30") + (g("SA11") / 2))
    if v is not None: out["HV37"] = v

    v = _try(lambda: g("HV39") + (g("SA11") / 2))
    if v is not None: out["HV38"] = v

    v = _try(lambda: g("HV01") - g("SA73"))
    if v is not None: out["HV70"] = v

    def _hv71():
        hv04 = g("HV04")
        eff = hv04 if hv04 is not None and hv04 <= 120 else 120
        return g("HV70") - (eff * _sin(g("SA16")))
    v = _try(_hv71)
    if v is not None: out["HV71"] = v

    return out


def _hr_derived(d: Mapping[str, float]) -> Dict[str, float]:
    """Cotes © de la rubrique Habitabilité AR (p.159).

    Formules officielles transcrites :
        HR09 = HR11 + (VO12 - 430)           si VO12 > 430
             = HR11                           si VO12 <= 430
        HR10 = HR01 + HR06
        HR12 = HR11 - H3
        HR13 = ATAN((HR19 + HR03 - HV20) / HR02)
        HR14 = AR05 + HR19
        HR24 = HR02 - HR05 + HR21 - HR20
        HR25 = HR09 - H3
        HR32 = HR05 - HR21
        HR65 = HR39 / 2 - SR01 - 80
    """
    g = lambda k: _get(d, k)
    out: Dict[str, float] = {}

    def _hr09():
        vo12 = g("VO12")
        hr11 = g("HR11")
        if hr11 is None:
            return None
        if vo12 is None or vo12 <= 430:
            return hr11
        return hr11 + (vo12 - 430)
    v = _try(_hr09)
    if v is not None: out["HR09"] = v

    v = _try(lambda: g("HR01") + g("HR06"))
    if v is not None: out["HR10"] = v

    v = _try(lambda: g("HR11") - g("H3"))
    if v is not None: out["HR12"] = v

    v = _try(lambda: _atan((g("HR19") + g("HR03") - g("HV20")) / g("HR02")))
    if v is not None: out["HR13"] = v

    v = _try(lambda: g("AR05") + g("HR19"))
    if v is not None: out["HR14"] = v

    v = _try(lambda: g("HR02") - g("HR05") + g("HR21") - g("HR20"))
    if v is not None: out["HR24"] = v

    v = _try(lambda: (out.get("HR09") if "HR09" in out else g("HR09")) - g("H3"))
    if v is not None: out["HR25"] = v

    v = _try(lambda: g("HR05") - g("HR21"))
    if v is not None: out["HR32"] = v

    v = _try(lambda: g("HR39") / 2 - g("SR01") - 80)
    if v is not None: out["HR65"] = v

    return out


# =============================================================================
# Validation
# =============================================================================


def _validate_cdc(cdc: ErgoCDC) -> Dict[str, Any]:
    """Sanity-checks basiques sur le CDC ergonomique."""
    errors: List[str] = []
    warnings: List[str] = []

    for _, rubric in (
        ("AA", cdc.accessibility_av),
        ("AR", cdc.accessibility_ar),
        ("HV", cdc.habitability_av),
        ("HR", cdc.habitability_ar),
    ):
        for code, value in rubric.items():
            if value is None:
                errors.append(f"{code}: valeur manquante")
                continue
            if value < 0:
                errors.append(f"{code}: valeur négative ({value})")
            if value > 3000:
                warnings.append(f"{code}: valeur > 3000 mm ({value})")

    return {"ok": not errors, "errors": errors, "warnings": warnings}


# =============================================================================
# Agent
# =============================================================================


class ErgonomicsAgent:
    """Agent IA dédié aux cotes ergonomiques (rubriques AA/AR/HV/HR).

    Cet agent est *pur* : il ne touche pas l'API FreeCAD. Il consomme un
    `ErgoInputs` et produit un `ErgoCDC` + des descripteurs de placement
    de mannequins. La couche `core/` est responsable de matérialiser ces
    descripteurs dans le document FreeCAD.
    """

    name: str = "ergonomics"
    version: str = "0.1.0-skeleton"
    rubrics: Tuple[str, ...] = ERGO_RUBRICS_V1

    # ---- API publique haut niveau ----------------------------------------

    def load_defaults(self, category: VehicleCategory) -> Dict[str, Dict[str, float]]:
        """Retourne les valeurs plausibles par défaut pour une catégorie."""
        cat = VehicleCategory(category).value
        return {
            "AA": dict(_DEFAULT_AA[cat]),
            "AR": dict(_DEFAULT_AR[cat]),
            "HV": dict(_DEFAULT_HV[cat]),
            "HR": dict(_DEFAULT_HR[cat]),
        }

    def generate_cdc(self, inputs: ErgoInputs) -> ErgoCDC:
        """Génère un CDC ergonomique complet à partir des inputs archi."""
        cat = VehicleCategory(inputs.category).value
        defaults = self.load_defaults(inputs.category)

        cdc = ErgoCDC(
            category=cat,
            accessibility_av=defaults["AA"],
            accessibility_ar=defaults["AR"],
            habitability_av=defaults["HV"],
            habitability_ar=defaults["HR"],
            inputs_from_architecture={
                "wheelbase": inputs.wheelbase,
                "front_overhang": inputs.front_overhang,
                "rear_overhang": inputs.rear_overhang,
                "overall_width": inputs.overall_width,
                "overall_height": inputs.overall_height,
                "hx_driver": list(inputs.hx_driver),
                "hx_rear": list(inputs.hx_rear),
                # Cotes transverses (Archi / Sièges / Volant / Vision)
                # utilisées par les formules © ergo V1.
                **_DEFAULT_SHARED[cat],
            },
        )
        cdc.derived = self.compute_derived(cdc)
        cdc.validation = _validate_cdc(cdc)
        return cdc

    def compute_derived(self, cdc: ErgoCDC) -> Dict[str, float]:
        """Calcule les cotes © à partir des cotes mesurées.

        Les formules du doc Renault (p.159-162) croisent les rubriques
        (p.ex. AA15 = HV01 - AA26). On construit donc une vue fusionnée
        de toutes les cotes disponibles, enrichie des inputs archi
        nécessaires (H0, H3, XA, LA, W1, SR01, SR06, SA01, SA11, SA16,
        SA73, VI20, VO12, HR02, HR11, HR19, etc.). Les cotes manquantes
        sont tolérées : la dérivée concernée est simplement omise.
        """
        merged: Dict[str, float] = {}
        merged.update(cdc.accessibility_av)
        merged.update(cdc.accessibility_ar)
        merged.update(cdc.habitability_av)
        merged.update(cdc.habitability_ar)
        # inputs archi éventuels (H0, XA, LA, W1, ...)
        arch = cdc.inputs_from_architecture or {}
        for k, v in arch.items():
            if isinstance(v, (int, float)):
                merged.setdefault(k, float(v))

        # Point fixe : certaines cotes © dépendent d'autres cotes © (p.ex.
        # AA01 = AA10 + AA15 où AA15 est elle-même ©). On itère jusqu'à
        # stabilisation (max 5 passes, largement suffisant vu le DAG).
        derived: Dict[str, float] = {}
        for _ in range(5):
            new: Dict[str, float] = {}
            new.update(_aa_derived(merged))
            new.update(_ar_derived(merged))
            new.update(_hv_derived(merged))
            new.update(_hr_derived(merged))
            if new == derived:
                break
            derived = new
            # Propage les dérivées dans la vue fusionnée (sans écraser
            # les mesures d'entrée existantes).
            for k, v in derived.items():
                merged.setdefault(k, v)
        return derived

    def validate(self, cdc: ErgoCDC) -> Dict[str, Any]:
        """Valide un CDC ergonomique existant."""
        return _validate_cdc(cdc)

    # ---- Mannequins ------------------------------------------------------

    def place_mannequin(
        self,
        seat: str,
        hx: Tuple[float, float, float],
        step_path: str = "resources/mannequins/H50_H95head.step",
    ) -> MannequinPlacement:
        """Retourne un descripteur de placement pour un mannequin H50+H95tête.

        Le mannequin est positionné de telle sorte que son point H coïncide
        avec ``hx`` (repère véhicule). Orientation par défaut : axe X
        véhicule (mannequin face à la route).

        Parameters
        ----------
        seat : "driver" | "passenger_av" | "rear_left" | "rear_center" | "rear_right"
        hx : (x, y, z) en mm dans le repère véhicule
        step_path : chemin du STEP à instancier
        """
        x, y, z = hx
        return MannequinPlacement(
            name=f"H50_{seat}",
            step_path=step_path,
            x=x,
            y=y,
            z=z,
            notes="V1: H50 corps + H95 tête, point H aligné sur HX.",
        )

    # ---- Placeholder LLM (V2+) -------------------------------------------

    def from_prompt(self, prompt: str, inputs: Optional[ErgoInputs] = None) -> ErgoCDC:
        """À terme : génère un CDC ergonomique depuis une demande ingénieur.

        Phase actuelle : non entraîné. Détecte la catégorie dans le prompt
        et retombe sur les défauts. La signature est figée pour que
        l'orchestrateur puisse déjà router l'appel.
        """
        cat = VehicleCategory.C
        prompt_low = (prompt or "").lower()
        for c in VehicleCategory:
            if c.value.lower() in prompt_low:
                cat = c
                break
        ins = inputs or ErgoInputs(category=cat)
        ins.category = cat
        return self.generate_cdc(ins)

    # ---- Dispatch protocole ----------------------------------------------

    def handle(self, action: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Point d'entrée appelé par l'orchestrateur via AgentRequest."""
        if action == "load_defaults":
            cat = VehicleCategory(payload.get("category", "C"))
            return {"defaults": self.load_defaults(cat)}

        if action == "generate_cdc":
            ins = ErgoInputs(**payload)
            return {"cdc": self.generate_cdc(ins).to_dict()}

        if action == "compute_derived":
            cdc = ErgoCDC(**payload)
            return {"derived": self.compute_derived(cdc)}

        if action == "validate":
            cdc = ErgoCDC(**payload)
            return {"validation": self.validate(cdc)}

        if action == "place_mannequin":
            seat = payload.get("seat", "driver")
            hx = tuple(payload.get("hx", (1500.0, 360.0, 270.0)))
            step_path = payload.get(
                "step_path", "resources/mannequins/H50_H95head.step"
            )
            return {"placement": asdict(self.place_mannequin(seat, hx, step_path))}

        raise ValueError(f"ErgonomicsAgent: action inconnue '{action}'")
