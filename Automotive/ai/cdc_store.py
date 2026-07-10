# -*- coding: utf-8 -*-
"""Stockage léger du CDC Ergonomie / Architecture sur le véhicule actif."""

from __future__ import annotations

from typing import Dict, Optional

import FreeCAD

ARCH_DEFAULTS = {
    "L0": 4500.0,
    "Ed": 2700.0,
    "PV": 900.0,
    "PR": 900.0,
    "HT": 1450.0,
    "SolAVideZ": 0.0,
    "Brief": "",
}

ERGO_DEFAULTS = {
    "HxX": 1000.0,
    "HxY": 400.0,
    "HxZ": 280.0,
    "Rx": 980.0,
    "Ry": 350.0,
    "Rz": 300.0,
    "VisionHigh": 1180.0,
    "VisionLow": 720.0,
    "AA10": 650.0,
    "AA22": 650.0,
    "AA20": 650.0,
    "Brief": "",
}

ARCH_PROP_SPECS = {
    "CDC_Arch_L0": ("App::PropertyLength", "CDC Architecture", "Longueur hors tout"),
    "CDC_Arch_Ed": ("App::PropertyLength", "CDC Architecture", "Empattement"),
    "CDC_Arch_PV": ("App::PropertyLength", "CDC Architecture", "Porte-à-faux avant"),
    "CDC_Arch_PR": ("App::PropertyLength", "CDC Architecture", "Porte-à-faux arrière"),
    "CDC_Arch_HT": ("App::PropertyLength", "CDC Architecture", "Hauteur hors tout"),
    "CDC_Arch_SolAVideZ": ("App::PropertyLength", "CDC Architecture", "Plan sol à vide"),
    "CDC_Arch_Brief": ("App::PropertyString", "CDC Architecture", "Résumé CDC Architecture"),
    "CDC_Arch_Coherence": ("App::PropertyString", "CDC Architecture", "État de cohérence"),
}

ERGO_PROP_SPECS = {
    "CDC_Ergo_HxX": ("App::PropertyLength", "CDC Ergonomie", "Hx X"),
    "CDC_Ergo_HxY": ("App::PropertyLength", "CDC Ergonomie", "Hx Y"),
    "CDC_Ergo_HxZ": ("App::PropertyLength", "CDC Ergonomie", "Hx Z"),
    "CDC_Ergo_Rx": ("App::PropertyLength", "CDC Ergonomie", "Point R X"),
    "CDC_Ergo_Ry": ("App::PropertyLength", "CDC Ergonomie", "Point R Y"),
    "CDC_Ergo_Rz": ("App::PropertyLength", "CDC Ergonomie", "Point R Z"),
    "CDC_Ergo_VisionHigh": ("App::PropertyLength", "CDC Ergonomie", "Vision haute"),
    "CDC_Ergo_VisionLow": ("App::PropertyLength", "CDC Ergonomie", "Vision basse"),
    "CDC_Ergo_AA10": ("App::PropertyLength", "CDC Ergonomie", "AA10"),
    "CDC_Ergo_AA22": ("App::PropertyLength", "CDC Ergonomie", "AA22"),
    "CDC_Ergo_AA20": ("App::PropertyLength", "CDC Ergonomie", "AA20"),
    "CDC_Ergo_Brief": ("App::PropertyString", "CDC Ergonomie", "Résumé CDC Ergonomie"),
}

ARCH_FALLBACK = {
    "L0": ["CDC_Arch_L0", "L0", "OverallLength"],
    "Ed": ["CDC_Arch_Ed", "Ed", "Wheelbase"],
    "PV": ["CDC_Arch_PV", "PV", "FrontOverhang"],
    "PR": ["CDC_Arch_PR", "PR", "RearOverhang"],
    "HT": ["CDC_Arch_HT", "HT", "OverallHeight"],
    "SolAVideZ": ["CDC_Arch_SolAVideZ", "SolAVideZ"],
}

ERGO_FALLBACK = {
    "HxX": ["CDC_Ergo_HxX", "HxX"],
    "HxY": ["CDC_Ergo_HxY", "HxY"],
    "HxZ": ["CDC_Ergo_HxZ", "HxZ"],
    "Rx": ["CDC_Ergo_Rx", "RPointX", "Rx"],
    "Ry": ["CDC_Ergo_Ry", "RPointY", "Ry"],
    "Rz": ["CDC_Ergo_Rz", "RPointZ", "Rz"],
    "VisionHigh": ["CDC_Ergo_VisionHigh", "VisionHigh"],
    "VisionLow": ["CDC_Ergo_VisionLow", "VisionLow"],
    "AA10": ["CDC_Ergo_AA10", "AA10"],
    "AA22": ["CDC_Ergo_AA22", "AA22"],
    "AA20": ["CDC_Ergo_AA20", "AA20"],
}


def get_active_vehicle():
    try:
        import Automotive
        v = Automotive.getActiveVehicle()
        if v:
            return v
    except Exception:
        pass
    doc = FreeCAD.ActiveDocument
    if not doc:
        return None
    for obj in doc.Objects:
        if hasattr(obj, "AutomotiveType") and getattr(obj, "AutomotiveType") == "Vehicle":
            return obj
    return None


def _has_prop(obj, name: str) -> bool:
    return obj is not None and hasattr(obj, "PropertiesList") and name in list(obj.PropertiesList)


def _ensure_prop(obj, name: str, prop_type: str, group: str, desc: str):
    if obj is None or _has_prop(obj, name):
        return
    obj.addProperty(prop_type, name, group, desc)


def _set_length(obj, name: str, value_mm: float):
    if obj is None or not _has_prop(obj, name):
        return
    setattr(obj, name, f"{float(value_mm):.3f} mm")


def _set_string(obj, name: str, value: str):
    if obj is None or not _has_prop(obj, name):
        return
    setattr(obj, name, value)


def _as_float(value, default: float = 0.0) -> float:
    """Convertit une valeur en float (mm).

    Gère : float, int, FreeCAD.Units.Quantity (.Value), str avec suffixe mm.
    """
    if value is None:
        return default
    # FreeCAD.Units.Quantity (App::PropertyLength, etc.)
    if hasattr(value, "Value"):
        try:
            return float(value.Value)
        except Exception:
            pass
    # float / int direct
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(value)
    except Exception:
        pass
    try:
        text = str(value).strip().lower().replace("mm", "").replace(",", ".")
        return float(text)
    except Exception:
        return default


def _read_first(obj, names, default):
    for name in names:
        if hasattr(obj, name):
            try:
                return _as_float(getattr(obj, name), default)
            except Exception:
                continue
    return default


def ensure_vehicle_cdc_properties(vehicle=None):
    """Crée les propriétés CDC si absentes et les initialise.

    Logique clé : quand une propriété CDC_Ergo_* ou CDC_Arch_* vient
    d'être créée (valeur par défaut = 0), on lit **d'abord** les
    propriétés directes du véhicule (HxX, Wheelbase…) pour ne pas
    écraser les vraies valeurs avec un zéro fraîchement initialisé.
    """
    vehicle = vehicle or get_active_vehicle()
    if vehicle is None:
        return None

    # --- Création des propriétés, mémorisation des nouvelles ----------------
    newly_created = set()
    for name, (ptype, group, desc) in {**ARCH_PROP_SPECS, **ERGO_PROP_SPECS}.items():
        if not _has_prop(vehicle, name):
            _ensure_prop(vehicle, name, ptype, group, desc)
            newly_created.add(name)

    # --- Architecture -------------------------------------------------------
    for key, default in ARCH_DEFAULTS.items():
        if key == "Brief":
            if not getattr(vehicle, "CDC_Arch_Brief", ""):
                vehicle.CDC_Arch_Brief = ""
            continue
        cdc_prop = f"CDC_Arch_{key}"
        if cdc_prop in newly_created:
            # Propriété fraîche → lire les props directes d'abord (skip CDC)
            direct_names = [n for n in ARCH_FALLBACK[key] if n != cdc_prop]
            current = _read_first(vehicle, direct_names, default)
        else:
            current = _read_first(vehicle, ARCH_FALLBACK[key], default)
        _set_length(vehicle, cdc_prop, current)

    if not getattr(vehicle, "CDC_Arch_Coherence", ""):
        vehicle.CDC_Arch_Coherence = "Non vérifié"

    # --- Ergonomie ----------------------------------------------------------
    for key, default in ERGO_DEFAULTS.items():
        if key == "Brief":
            if not getattr(vehicle, "CDC_Ergo_Brief", ""):
                vehicle.CDC_Ergo_Brief = ""
            continue
        cdc_prop = f"CDC_Ergo_{key}"
        if cdc_prop in newly_created:
            # Propriété fraîche → lire les props directes d'abord (skip CDC)
            direct_names = [n for n in ERGO_FALLBACK[key] if n != cdc_prop]
            current = _read_first(vehicle, direct_names, default)
        else:
            current = _read_first(vehicle, ERGO_FALLBACK[key], default)
        _set_length(vehicle, cdc_prop, current)

    if newly_created:
        FreeCAD.Console.PrintLog(
            f"[CDC] Propriétés initialisées depuis valeurs directes : "
            f"{', '.join(sorted(newly_created))}\n"
        )

    return vehicle


def get_architecture_data(vehicle=None) -> Dict[str, object]:
    vehicle = ensure_vehicle_cdc_properties(vehicle)
    if vehicle is None:
        return dict(ARCH_DEFAULTS)
    data = {k: _read_first(vehicle, ARCH_FALLBACK[k], v) for k, v in ARCH_DEFAULTS.items() if k != "Brief"}
    data["Brief"] = getattr(vehicle, "CDC_Arch_Brief", "")
    data["Coherence"] = getattr(vehicle, "CDC_Arch_Coherence", "Non vérifié")
    return data


def get_ergonomie_data(vehicle=None) -> Dict[str, object]:
    vehicle = ensure_vehicle_cdc_properties(vehicle)
    if vehicle is None:
        return dict(ERGO_DEFAULTS)
    data = {k: _read_first(vehicle, ERGO_FALLBACK[k], v) for k, v in ERGO_DEFAULTS.items() if k != "Brief"}
    data["Brief"] = getattr(vehicle, "CDC_Ergo_Brief", "")
    return data


def architecture_coherence(data: Dict[str, float]) -> str:
    l0 = float(data.get("L0", 0.0))
    ed = float(data.get("Ed", 0.0))
    pv = float(data.get("PV", 0.0))
    pr = float(data.get("PR", 0.0))
    delta = l0 - (pv + ed + pr)
    if abs(delta) <= 0.5:
        return "OK — L0 = PV + Ed + PR"
    return f"Écart {delta:.1f} mm — attendu L0 = PV + Ed + PR"


def solve_architecture(data: Dict[str, Optional[float]], target: Optional[str] = None) -> Dict[str, float]:
    solved = {k: (_as_float(v, None) if v is not None else None) for k, v in data.items() if k in {"L0", "Ed", "PV", "PR", "HT", "SolAVideZ"}}
    keys = ["L0", "Ed", "PV", "PR"]
    missing = [k for k in keys if solved.get(k) is None]
    if target and target in keys:
        missing = [target]
    if len(missing) == 1:
        miss = missing[0]
        if miss == "L0" and all(solved.get(k) is not None for k in ["Ed", "PV", "PR"]):
            solved[miss] = solved["Ed"] + solved["PV"] + solved["PR"]
        elif miss == "Ed" and all(solved.get(k) is not None for k in ["L0", "PV", "PR"]):
            solved[miss] = solved["L0"] - solved["PV"] - solved["PR"]
        elif miss == "PV" and all(solved.get(k) is not None for k in ["L0", "Ed", "PR"]):
            solved[miss] = solved["L0"] - solved["Ed"] - solved["PR"]
        elif miss == "PR" and all(solved.get(k) is not None for k in ["L0", "Ed", "PV"]):
            solved[miss] = solved["L0"] - solved["Ed"] - solved["PV"]
    return solved


def apply_architecture_cdc(vehicle, data: Dict[str, object]) -> str:
    vehicle = ensure_vehicle_cdc_properties(vehicle)
    if vehicle is None:
        return "Aucun véhicule actif."

    solved = solve_architecture(data)
    for key in ["L0", "Ed", "PV", "PR", "HT", "SolAVideZ"]:
        value = solved.get(key, data.get(key, ARCH_DEFAULTS.get(key, 0.0)))
        if value is None:
            value = ARCH_DEFAULTS.get(key, 0.0)
        _set_length(vehicle, f"CDC_Arch_{key}", value)
    _set_string(vehicle, "CDC_Arch_Brief", str(data.get("Brief", "")))

    mapping = {
        "L0": ["L0", "OverallLength"],
        "Ed": ["Ed", "Wheelbase"],
        "PV": ["PV", "FrontOverhang"],
        "PR": ["PR", "RearOverhang"],
        "HT": ["HT", "OverallHeight"],
        "SolAVideZ": ["SolAVideZ"],
    }
    for key, prop_names in mapping.items():
        value = solved.get(key, data.get(key))
        if value is None:
            continue
        for prop in prop_names:
            if hasattr(vehicle, prop):
                try:
                    setattr(vehicle, prop, f"{float(value):.3f} mm")
                except Exception:
                    pass

    status = architecture_coherence({k: float(solved.get(k, data.get(k, 0.0)) or 0.0) for k in ["L0", "Ed", "PV", "PR"]})
    vehicle.CDC_Arch_Coherence = status
    if FreeCAD.ActiveDocument:
        FreeCAD.ActiveDocument.recompute()
    return status


def apply_ergonomie_cdc(vehicle, data: Dict[str, object]) -> str:
    vehicle = ensure_vehicle_cdc_properties(vehicle)
    if vehicle is None:
        return "Aucun véhicule actif."

    _ERGO_KEYS = ["HxX", "HxY", "HxZ", "Rx", "Ry", "Rz",
                   "VisionHigh", "VisionLow", "AA10", "AA22", "AA20"]

    # --- Trace entrée --------------------------------------------------------
    FreeCAD.Console.PrintMessage("[CDC Ergo] Données d'entrée :\n")
    for key in _ERGO_KEYS:
        raw = data.get(key, "—")
        FreeCAD.Console.PrintMessage(f"  {key} = {raw}\n")

    # --- Écriture CDC_Ergo_* -------------------------------------------------
    written = {}
    for key in _ERGO_KEYS:
        value = _as_float(data.get(key), ERGO_DEFAULTS[key])
        _set_length(vehicle, f"CDC_Ergo_{key}", value)
        written[key] = value
    _set_string(vehicle, "CDC_Ergo_Brief", str(data.get("Brief", "")))

    # --- Trace valeurs écrites -----------------------------------------------
    FreeCAD.Console.PrintMessage("[CDC Ergo] Valeurs écrites sur CDC_Ergo_* :\n")
    for key, val in written.items():
        FreeCAD.Console.PrintMessage(f"  CDC_Ergo_{key} = {val:.1f} mm\n")

    # --- Miroir vers propriétés directes du véhicule -------------------------
    mirror = {
        "HxX": ["HxX"],
        "HxY": ["HxY"],
        "HxZ": ["HxZ"],
        "Rx": ["RPointX", "Rx"],
        "Ry": ["RPointY", "Ry"],
        "Rz": ["RPointZ", "Rz"],
        "VisionHigh": ["VisionHigh"],
        "VisionLow": ["VisionLow"],
        "AA10": ["AA10"],
        "AA22": ["AA22"],
        "AA20": ["AA20"],
    }
    mirrored = []
    for key, prop_names in mirror.items():
        value = written[key]
        for prop in prop_names:
            if hasattr(vehicle, prop):
                try:
                    setattr(vehicle, prop, f"{float(value):.3f} mm")
                    mirrored.append(f"{prop}={value:.1f}")
                except Exception:
                    FreeCAD.Console.PrintWarning(
                        f"[CDC Ergo] Échec miroir {prop} = {value}\n"
                    )

    FreeCAD.Console.PrintMessage(
        f"[CDC Ergo] Miroir vers props directes : {', '.join(mirrored) or 'aucun'}\n"
    )

    if FreeCAD.ActiveDocument:
        FreeCAD.ActiveDocument.recompute()

    summary = f"Hx=({written['HxX']:.0f}, {written['HxY']:.0f}, {written['HxZ']:.0f})"
    status = f"CDC Ergonomie mis à jour — {summary}"
    FreeCAD.Console.PrintMessage(f"[CDC Ergo] {status}\n")
    return status
