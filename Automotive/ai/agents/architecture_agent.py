# -*- coding: utf-8 -*-
"""ArchitectureAgent — agent IA en charge du gabarit architectural véhicule.

Référentiel : document interne Renault DPC, "Définition des caractéristiques
dimensionnelles des véhicules" (8e édition 2014), rubrique
CARACTERISTIQUES GENERALES (p.11-18).

Périmètre V1
------------
- Gabarit longitudinal : LO (longueur HT), ED (empattement), PV (porte-à-faux
  AV), PR (porte-à-faux AR), XA (axe roue AV → point accélérateur), LA (largeur
  HT), HT (hauteur HT).
- Largeurs aux coudes / aux épaules : W1 AV, W4 AR.
- Habitabilité totale H0 et ses corrigées H1/H2/H3 (pour l'ergo).
- Catégories supportées : B, C, SUV, K (break).
- Cotes © officielles (p.159-160) implémentées : AX, FP, FX, HF10, HF12,
  H1, H2, H3, RP, RX, PA, PX, XP, IE01, IG02.
- Cohérence fondamentale : LO = PV + ED + PR.

L'agent est *pur* : il ne touche pas l'API FreeCAD. La partie "helpers
legacy" en bas du fichier conserve les fonctions rule-based utilisées
par la couche UI / `core/` pour synchroniser un objet véhicule FreeCAD
(snapshot / coherence / solve / apply_value).

Statut : SQUELETTE V1 — défauts plausibles, formules officielles, pas
encore entraîné. Méthode `from_prompt` prévue pour le V2.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any, Dict, List, Mapping, Optional, Tuple


# =============================================================================
# Constantes
# =============================================================================


class VehicleCategory(str, Enum):
    """Catégories Renault (partagées avec l'ErgonomicsAgent)."""

    B = "B"
    C = "C"
    SUV = "SUV"
    K = "K"


ARCHI_RUBRICS_V1 = ("GEN",)  # Caractéristiques générales


# =============================================================================
# Dataclasses I/O
# =============================================================================


@dataclass
class ArchInputs:
    """Entrées UI/ingénieur pour l'agent architecture."""

    category: VehicleCategory = VehicleCategory.C
    LO: Optional[float] = None   # longueur hors tout (mm)
    ED: Optional[float] = None   # empattement (mm)
    PV: Optional[float] = None   # porte-à-faux avant (mm)
    PR: Optional[float] = None   # porte-à-faux arrière (mm)
    LA: Optional[float] = None   # largeur hors tout (mm)
    HT: Optional[float] = None   # hauteur hors tout (mm)
    XA: Optional[float] = None   # axe roue AV → pt accélérateur (mm)
    # Paramètres de dossier (pour H1/H2/H3)
    SR20: Optional[float] = None  # inclinaison dossier AR (degrés)


@dataclass
class ArchCDC:
    """Cahier des charges architectural structuré."""

    category: str
    general: Dict[str, float] = field(default_factory=dict)  # cotes mesurées
    derived: Dict[str, float] = field(default_factory=dict)  # cotes ©
    validation: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# =============================================================================
# Valeurs plausibles par catégorie (V1)
# =============================================================================
#
# Toutes les cotes sont en millimètres (sauf SR20 en degrés).
# Ordres de grandeur cohérents, à remplacer par datasets réels.

_DEFAULT_GEN: Dict[str, Dict[str, float]] = {
    "B":   {"LO": 4050, "ED": 2490, "PV": 820, "PR": 740,
            "LA": 1730, "HT": 1460, "XA": 680,
            "W1": 1370, "W4": 1340, "W7": 1200,
            "H0": 880, "HV01": 260, "HV07": 900,
            "HR01": 260, "HR07": 880, "HR12": 720,
            "SR20": 25, "HF02": 100, "HF20": 22,
            "VA": 350, "HV02": 250},
    "C":   {"LO": 4360, "ED": 2670, "PV": 890, "PR": 800,
            "LA": 1790, "HT": 1470, "XA": 700,
            "W1": 1420, "W4": 1390, "W7": 1240,
            "H0": 900, "HV01": 270, "HV07": 915,
            "HR01": 270, "HR07": 895, "HR12": 740,
            "SR20": 25, "HF02": 105, "HF20": 22,
            "VA": 380, "HV02": 260},
    "SUV": {"LO": 4550, "ED": 2720, "PV": 920, "PR": 910,
            "LA": 1850, "HT": 1680, "XA": 720,
            "W1": 1470, "W4": 1450, "W7": 1300,
            "H0": 940, "HV01": 330, "HV07": 960,
            "HR01": 320, "HR07": 935, "HR12": 780,
            "SR20": 24, "HF02": 110, "HF20": 22,
            "VA": 500, "HV02": 270},
    "K":   {"LO": 4620, "ED": 2720, "PV": 900, "PR": 1000,
            "LA": 1800, "HT": 1510, "XA": 705,
            "W1": 1430, "W4": 1400, "W7": 1260,
            "H0": 910, "HV01": 280, "HV07": 920,
            "HR01": 280, "HR07": 900, "HR12": 745,
            "SR20": 25, "HF02": 105, "HF20": 22,
            "VA": 560, "HV02": 265},
}


# =============================================================================
# Helpers de calcul des cotes © (formules officielles, p.159-160)
# =============================================================================


def _sin(x_deg: float) -> float:
    return math.sin(math.radians(x_deg))


def _get(d: Mapping[str, float], key: str) -> Optional[float]:
    v = d.get(key)
    return float(v) if v is not None else None


def _try(fn):
    try:
        return fn()
    except (TypeError, KeyError, ValueError, ZeroDivisionError):
        return None


def _gen_derived(d: Mapping[str, float]) -> Dict[str, float]:
    """Cotes © de la rubrique Caractéristiques Générales (p.159-160).

    Formules officielles transcrites :
        AX   = HV25 + HV12 - HV01
        FP   = FX + PR
        FX   = ED - (XA + HF10)
        HF10 = H0 + HF02
        HF12 = HF10 + (457 * SIN(HF20))
        H1   = H0 - H3
        H2   = H0 + 457 * SIN(SR20)
        H3   = 457 * SIN(25) - 457 * SIN(SR20)      si SR20 < 25
             = 0                                     si SR20 >= 25
        RP   = RX + PR
        RX   = ED - (XA + H0)
        PA   = PV + XA
        PX   = PA + HV02
        XP   = LO - PX
        IE01 = ((H2 * 0.25 * (HV01+HV07+HR01+HR07) * (W1+W4)) / 1_000_000) + VA
        IG02 = 0.5 * (HV01+HV07+HR01+HR07)
               * ((0.5 * H0 * (W1+W4)) + 2 * W4 * (HR12 + 700))
               / 1_000_000
        Cohérence : LO = PV + ED + PR.
    """
    g = lambda k: _get(d, k)
    out: Dict[str, float] = {}

    # HF10, HF12 (d'abord car FX en dépend)
    v = _try(lambda: g("H0") + g("HF02"))
    if v is not None: out["HF10"] = v

    hf10 = out.get("HF10", g("HF10"))
    v = _try(lambda: hf10 + (457 * _sin(g("HF20"))))
    if v is not None: out["HF12"] = v

    # FX, FP
    v = _try(lambda: g("ED") - (g("XA") + (out.get("HF10") or g("HF10"))))
    if v is not None: out["FX"] = v

    v = _try(lambda: (out.get("FX") or g("FX")) + g("PR"))
    if v is not None: out["FP"] = v

    # H2, H3, H1
    v = _try(lambda: g("H0") + 457 * _sin(g("SR20")))
    if v is not None: out["H2"] = v

    def _h3():
        sr20 = g("SR20")
        if sr20 is None:
            return None
        if sr20 >= 25:
            return 0.0
        return 457 * _sin(25) - 457 * _sin(sr20)
    v = _try(_h3)
    if v is not None: out["H3"] = v

    v = _try(lambda: g("H0") - (out.get("H3") if "H3" in out else g("H3")))
    if v is not None: out["H1"] = v

    # RX, RP
    v = _try(lambda: g("ED") - (g("XA") + g("H0")))
    if v is not None: out["RX"] = v

    v = _try(lambda: (out.get("RX") or g("RX")) + g("PR"))
    if v is not None: out["RP"] = v

    # PA, PX, XP
    v = _try(lambda: g("PV") + g("XA"))
    if v is not None: out["PA"] = v

    v = _try(lambda: (out.get("PA") or g("PA")) + g("HV02"))
    if v is not None: out["PX"] = v

    v = _try(lambda: g("LO") - (out.get("PX") or g("PX")))
    if v is not None: out["XP"] = v

    # AX (dépend de HV12, HV25 de l'ergo — sauté si absent)
    v = _try(lambda: g("HV25") + g("HV12") - g("HV01"))
    if v is not None: out["AX"] = v

    # IE01, IG02 (indices de volume / habitabilité)
    def _ie01():
        h2 = out.get("H2") or g("H2")
        return ((h2 * 0.25 * (g("HV01") + g("HV07") + g("HR01") + g("HR07"))
                 * (g("W1") + g("W4"))) / 1_000_000) + g("VA")
    v = _try(_ie01)
    if v is not None: out["IE01"] = v

    def _ig02():
        return (0.5
                * (g("HV01") + g("HV07") + g("HR01") + g("HR07"))
                * ((0.5 * g("H0") * (g("W1") + g("W4")))
                   + 2 * g("W4") * (g("HR12") + 700))
                / 1_000_000)
    v = _try(_ig02)
    if v is not None: out["IG02"] = v

    return out


# =============================================================================
# Validation
# =============================================================================


def _validate_cdc(cdc: ArchCDC, tolerance_mm: float = 1.0) -> Dict[str, Any]:
    """Vérifie la cohérence fondamentale LO = PV + ED + PR + signes positifs."""
    errors: List[str] = []
    warnings: List[str] = []

    g = cdc.general
    lo, pv, ed, pr = g.get("LO"), g.get("PV"), g.get("ED"), g.get("PR")
    if None not in (lo, pv, ed, pr):
        delta = lo - (pv + ed + pr)
        if abs(delta) > tolerance_mm:
            errors.append(
                f"Cohérence LO = PV + ED + PR violée: écart {delta:+.1f} mm"
            )

    for k, v in g.items():
        if v is None:
            continue
        if k == "SR20":
            if not (0 <= v <= 45):
                warnings.append(f"{k}: angle {v}° hors plage [0, 45]")
            continue
        if v < 0:
            errors.append(f"{k}: valeur négative ({v})")
        if v > 6000:
            warnings.append(f"{k}: valeur > 6000 mm ({v})")

    return {"ok": not errors, "errors": errors, "warnings": warnings}


# =============================================================================
# Agent
# =============================================================================


class ArchitectureAgent:
    """Agent IA dédié au gabarit architectural (rubrique CARACT. GENERALES).

    Agent *pur* : ne touche pas FreeCAD. Consomme un `ArchInputs`,
    produit un `ArchCDC` avec cotes mesurées + cotes © dérivées. La
    couche `core/` ou les panneaux UI sont responsables d'appliquer
    le résultat sur un document FreeCAD (voir helpers legacy en bas
    de module).
    """

    name: str = "architecture"
    version: str = "0.1.0-skeleton"
    rubrics: Tuple[str, ...] = ARCHI_RUBRICS_V1

    # ---- API publique haut niveau ----------------------------------------

    def load_defaults(self, category: VehicleCategory) -> Dict[str, float]:
        """Retourne les valeurs plausibles par défaut pour une catégorie."""
        cat = VehicleCategory(category).value
        return dict(_DEFAULT_GEN[cat])

    def generate_cdc(self, inputs: ArchInputs) -> ArchCDC:
        """Génère un CDC architectural complet."""
        cat = VehicleCategory(inputs.category).value
        gen = self.load_defaults(inputs.category)

        # Surcharge par les inputs utilisateur (seulement si non-None)
        for key in ("LO", "ED", "PV", "PR", "LA", "HT", "XA", "SR20"):
            val = getattr(inputs, key, None)
            if val is not None:
                gen[key] = float(val)

        cdc = ArchCDC(category=cat, general=gen)
        cdc.derived = self.compute_derived(cdc)
        cdc.validation = _validate_cdc(cdc)
        return cdc

    def compute_derived(self, cdc: ArchCDC) -> Dict[str, float]:
        """Calcule les cotes © à partir des cotes générales.

        Point fixe itératif : certaines dérivées en dépendent d'autres
        (p.ex. FP = FX + PR où FX est ©).
        """
        merged: Dict[str, float] = dict(cdc.general)
        derived: Dict[str, float] = {}
        for _ in range(5):
            new = _gen_derived(merged)
            if new == derived:
                break
            derived = new
            for k, v in derived.items():
                merged.setdefault(k, v)
        return derived

    def validate(self, cdc: ArchCDC) -> Dict[str, Any]:
        """Valide un CDC architectural existant."""
        return _validate_cdc(cdc)

    def solve(self, cdc: ArchCDC, target: str) -> Optional[float]:
        """Résout un des 4 paramètres longitudinaux à partir des 3 autres.

        target ∈ {"LO", "ED", "PV", "PR"}.
        """
        g = cdc.general
        t = (target or "").upper()
        try:
            if t == "LO":
                return g["PV"] + g["ED"] + g["PR"]
            if t == "ED":
                return g["LO"] - g["PV"] - g["PR"]
            if t == "PV":
                return g["LO"] - g["ED"] - g["PR"]
            if t == "PR":
                return g["LO"] - g["PV"] - g["ED"]
        except KeyError:
            return None
        return None

    # ---- Placeholder LLM (V2+) -------------------------------------------

    def from_prompt(self, prompt: str, inputs: Optional[ArchInputs] = None) -> ArchCDC:
        """À terme : génère un CDC archi depuis une demande ingénieur."""
        cat = VehicleCategory.C
        pl = (prompt or "").lower()
        for c in VehicleCategory:
            if c.value.lower() in pl:
                cat = c
                break
        ins = inputs or ArchInputs(category=cat)
        ins.category = cat
        return self.generate_cdc(ins)

    # ---- Dispatch protocole ----------------------------------------------

    def handle(self, action: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Point d'entrée appelé par l'orchestrateur via AgentRequest."""
        if action == "load_defaults":
            cat = VehicleCategory(payload.get("category", "C"))
            return {"defaults": self.load_defaults(cat)}

        if action == "generate_cdc":
            ins = ArchInputs(**payload)
            return {"cdc": self.generate_cdc(ins).to_dict()}

        if action == "compute_derived":
            cdc = ArchCDC(**payload)
            return {"derived": self.compute_derived(cdc)}

        if action == "validate":
            cdc = ArchCDC(**payload)
            return {"validation": self.validate(cdc)}

        if action == "solve":
            cdc = ArchCDC(**payload.get("cdc", {}))
            return {"value": self.solve(cdc, payload.get("target", ""))}

        raise ValueError(f"ArchitectureAgent: action inconnue '{action}'")


# =============================================================================
# Legacy helpers — rule-based, couplés à un objet véhicule FreeCAD
# =============================================================================
#
# Conservés pour la couche UI / `core/` qui synchronise les propriétés
# App::PropertyLength (L0, Ed, PV, PR, HT, SolAVideZ) d'un objet
# `AutomotiveVehicle`. L'agent lui-même n'en dépend pas.


def _mm(value, default=0.0):
    try:
        return float(value.Value) if hasattr(value, "Value") else float(value)
    except Exception:
        return float(default)


def _set_length(obj, attr, value_mm):
    setattr(obj, attr, f"{float(value_mm):.3f} mm")


def snapshot(vehicle):
    return {
        "L0": _mm(getattr(vehicle, "L0", getattr(vehicle, "OverallLength", 4482.0)), 4482.0),
        "Ed": _mm(getattr(vehicle, "Ed", getattr(vehicle, "Wheelbase", 2700.0)), 2700.0),
        "PV": _mm(getattr(vehicle, "PV", getattr(vehicle, "FrontOverhang", 900.0)), 900.0),
        "PR": _mm(getattr(vehicle, "PR", getattr(vehicle, "RearOverhang", 882.0)), 882.0),
        "HT": _mm(getattr(vehicle, "HT", getattr(vehicle, "OverallHeight", 1390.0)), 1390.0),
        "SolAVideZ": _mm(getattr(vehicle, "SolAVideZ", 0.0), 0.0),
    }


def sync_from_geometry(vehicle):
    data = snapshot(vehicle)
    try:
        _set_length(vehicle, "L0", _mm(getattr(vehicle, "OverallLength", data["L0"]), data["L0"]))
        _set_length(vehicle, "Ed", _mm(getattr(vehicle, "Wheelbase", data["Ed"]), data["Ed"]))
        _set_length(vehicle, "PV", _mm(getattr(vehicle, "FrontOverhang", data["PV"]), data["PV"]))
        _set_length(vehicle, "PR", _mm(getattr(vehicle, "RearOverhang", data["PR"]), data["PR"]))
        _set_length(vehicle, "HT", _mm(getattr(vehicle, "OverallHeight", data["HT"]), data["HT"]))
    except Exception:
        pass
    return snapshot(vehicle)


def sync_to_geometry(vehicle):
    data = snapshot(vehicle)
    try:
        _set_length(vehicle, "OverallLength", data["L0"])
        _set_length(vehicle, "Wheelbase", data["Ed"])
        _set_length(vehicle, "FrontOverhang", data["PV"])
        _set_length(vehicle, "RearOverhang", data["PR"])
        _set_length(vehicle, "OverallHeight", data["HT"])
    except Exception:
        pass
    return snapshot(vehicle)


def coherence(vehicle, tolerance_mm=1.0):
    data = snapshot(vehicle)
    delta = data["L0"] - (data["PV"] + data["Ed"] + data["PR"])
    ok = abs(delta) <= float(tolerance_mm)
    message = (
        "OK — L0 = PV + Ed + PR" if ok
        else f"Écart {delta:+.1f} mm sur la relation L0 = PV + Ed + PR"
    )
    return {"ok": ok, "delta_mm": delta, "message": message, "data": data}


def solve_legacy(vehicle, target):
    data = snapshot(vehicle)
    target = str(target or "").upper()
    if target == "PR":
        return data["L0"] - data["PV"] - data["Ed"]
    if target == "PV":
        return data["L0"] - data["PR"] - data["Ed"]
    if target == "ED":
        return data["L0"] - data["PV"] - data["PR"]
    if target == "L0":
        return data["PV"] + data["PR"] + data["Ed"]
    return None


def apply_value(vehicle, key, value_mm):
    key = str(key or "").upper()
    mapping = {
        "L0": "L0", "ED": "Ed", "PV": "PV", "PR": "PR",
        "HT": "HT", "SOLAVIDEZ": "SolAVideZ",
    }
    attr = mapping.get(key)
    if attr is None:
        raise KeyError(key)
    _set_length(vehicle, attr, value_mm)
    if key in {"L0", "ED", "PV", "PR", "HT"}:
        sync_to_geometry(vehicle)
    return snapshot(vehicle)
