# -*- coding: utf-8 -*-
"""Agent orchestrateur V2 pour Automotive.

Lot 14:
- reconnaissance de prompts véhicules Catégorie B / Catégorie C / SUV
- génération automatique des CDC Architecture + Ergonomie
- overrides par nombres explicites dans le prompt
"""

from __future__ import annotations

import re

from ai import cdc_store, vehicle_prompt_library


class OrchestratorAgent:
    def __init__(self):
        self.name = "AutomotiveOrchestrator"

    def route_prompt(self, domain_name: str, prompt: str, vehicle=None):
        vehicle = vehicle or cdc_store.get_active_vehicle()
        if vehicle is None:
            return {"message": "[Orchestrateur] Aucun véhicule actif.", "refresh_architecture": False, "refresh_ergonomie": False}

        text = str(prompt or "").strip()
        if not text:
            return {"message": "", "refresh_architecture": False, "refresh_ergonomie": False}

        category_result = self._handle_vehicle_category_prompt(vehicle, text)
        if category_result is not None:
            return category_result

        domain = vehicle_prompt_library.normalize_text(domain_name)
        norm_text = vehicle_prompt_library.normalize_text(text)

        if domain == "architecture":
            return self._handle_architecture(vehicle, text)
        if domain == "ergonomie":
            return self._handle_ergonomie(vehicle, text)

        if any(k in norm_text for k in ["empattement", "porte a faux", "l0", "sol a vide", "ht", "hauteur"]):
            return self._handle_architecture(vehicle, text)
        if any(k in norm_text for k in ["hx", "point r", "vision", "aa10", "aa22", "aa20"]):
            return self._handle_ergonomie(vehicle, text)

        return {
            "message": f"[Orchestrateur] Domaine '{domain_name}' compris. Le routage expert complet arrive au prochain lot.",
            "refresh_architecture": False,
            "refresh_ergonomie": False,
        }

    def _handle_vehicle_category_prompt(self, vehicle, text: str):
        recipe = vehicle_prompt_library.recipe_from_prompt(text)
        if recipe is None:
            return None

        arch_data = dict(recipe.get("architecture", {}))
        ergo_data = dict(recipe.get("ergonomie", {}))
        meta = dict(recipe.get("meta", {}))

        self._apply_text_overrides(text, arch_data, ergo_data, meta)
        self._apply_vehicle_meta(vehicle, recipe, meta)

        arch_status = cdc_store.apply_architecture_cdc(vehicle, arch_data)
        ergo_status = cdc_store.apply_ergonomie_cdc(vehicle, ergo_data)

        category = meta.get("segment", recipe.get("label", "Concept"))
        profile = meta.get("profile", "H50")
        compromise = meta.get("compromise", "—")
        objective = meta.get("objective", "")

        message = (
            f"[Orchestrateur] Concept {category} appliqué. "
            f"Architecture: {arch_status}. Ergonomie: {ergo_status}. "
            f"Profil mannequin: {profile}. Compromis: {compromise}."
        )
        if objective:
            message += f" Objectif: {objective}."

        return {
            "message": message,
            "refresh_architecture": True,
            "refresh_ergonomie": True,
        }

    def _apply_text_overrides(self, text: str, arch_data: dict, ergo_data: dict, meta: dict):
        norm = vehicle_prompt_library.normalize_text(text)

        mapping = [
            ("L0", ["l0", "longueur hors tout", "longueur"]),
            ("Ed", ["ed", "empattement"]),
            ("PV", ["pv", "porte a faux avant", "porte-a-faux avant"]),
            ("PR", ["pr", "porte a faux arriere", "porte-a-faux arriere", "porte a faux ar", "porte-a-faux ar"]),
            ("HT", ["ht", "hauteur hors tout", "hauteur"]),
            ("SolAVideZ", ["sol a vide", "sol"]),
        ]
        for key, aliases in mapping:
            value = _extract_value_after_aliases(norm, aliases)
            if value is not None:
                arch_data[key] = value

        hx = _extract_triplet_after(norm, ["hx"])
        if hx is not None:
            ergo_data["HxX"], ergo_data["HxY"], ergo_data["HxZ"] = hx

        point_r = _extract_triplet_after(norm, ["point r", "pointr"])
        if point_r is not None:
            ergo_data["Rx"], ergo_data["Ry"], ergo_data["Rz"] = point_r

        for key, aliases in [
            ("VisionHigh", ["vision haute"]),
            ("VisionLow", ["vision basse"]),
            ("AA10", ["aa10"]),
            ("AA22", ["aa22"]),
            ("AA20", ["aa20"]),
        ]:
            value = _extract_value_after_aliases(norm, aliases)
            if value is not None:
                ergo_data[key] = value

        compromise = _extract_value_after_aliases(norm, ["compromis", "coefficient de compromis"])
        if compromise is not None:
            meta["compromise"] = compromise

        for profile in ["f05", "h50", "h95"]:
            if profile in norm:
                meta["profile"] = profile.upper()

    def _apply_vehicle_meta(self, vehicle, recipe: dict, meta: dict):
        values = {
            "VehicleSegment": meta.get("segment", ""),
            "TargetPopulation": meta.get("profile", ""),
            "ConceptName": recipe.get("label", ""),
            "CompromiseCoefficient": meta.get("compromise", 0.0),
        }
        for name, value in values.items():
            try:
                if hasattr(vehicle, "PropertiesList") and name not in list(vehicle.PropertiesList):
                    if isinstance(value, (int, float)):
                        vehicle.addProperty("App::PropertyFloat", name, "Concept", name)
                    else:
                        vehicle.addProperty("App::PropertyString", name, "Concept", name)
                setattr(vehicle, name, value)
            except Exception:
                pass
        profile = meta.get("profile")
        if profile:
            for name in ["ActiveMannequinProfile"]:
                try:
                    if hasattr(vehicle, name):
                        setattr(vehicle, name, profile)
                except Exception:
                    pass

    def _handle_architecture(self, vehicle, text: str):
        norm = vehicle_prompt_library.normalize_text(text)
        data = cdc_store.get_architecture_data(vehicle)

        if "coherence" in norm or "coherence archi" in norm:
            status = cdc_store.architecture_coherence(data)
            try:
                vehicle.CDC_Arch_Coherence = status
            except Exception:
                pass
            return {"message": f"[ArchitectureAgent] {status}", "refresh_architecture": True, "refresh_ergonomie": False}

        if "calcule" in norm:
            target = None
            for key, aliases in {
                "L0": ["l0", "longueur"],
                "Ed": ["ed", "empattement"],
                "PV": ["pv", "porte a faux avant", "porte-a-faux avant"],
                "PR": ["pr", "porte a faux arriere", "porte-a-faux arriere", "porte a faux ar"],
            }.items():
                if any(a in norm for a in aliases):
                    target = key
                    break
            solved = cdc_store.solve_architecture(data, target)
            status = cdc_store.apply_architecture_cdc(vehicle, solved)
            return {"message": f"[ArchitectureAgent] Calcul effectué — {status}", "refresh_architecture": True, "refresh_ergonomie": False}

        for key, aliases in [
            ("L0", ["l0", "longueur"]),
            ("Ed", ["ed", "empattement"]),
            ("PV", ["pv", "porte a faux avant", "porte-a-faux avant"]),
            ("PR", ["pr", "porte a faux arriere", "porte-a-faux arriere"]),
            ("HT", ["ht", "hauteur"]),
            ("SolAVideZ", ["sol a vide"]),
        ]:
            value = _extract_value_after_aliases(norm, aliases)
            if value is not None:
                data[key] = value
                status = cdc_store.apply_architecture_cdc(vehicle, data)
                return {"message": f"[ArchitectureAgent] {key} mis à jour à {value:.1f} mm — {status}", "refresh_architecture": True, "refresh_ergonomie": False}

        return {"message": "[ArchitectureAgent] Prompt non reconnu.", "refresh_architecture": False, "refresh_ergonomie": False}

    def _handle_ergonomie(self, vehicle, text: str):
        norm = vehicle_prompt_library.normalize_text(text)
        data = cdc_store.get_ergonomie_data(vehicle)

        hx = _extract_triplet_after(norm, ["hx"])
        if hx is not None:
            data["HxX"], data["HxY"], data["HxZ"] = hx
            status = cdc_store.apply_ergonomie_cdc(vehicle, data)
            return {"message": f"[ErgonomieAgent] Hx mis à jour — {status}", "refresh_architecture": False, "refresh_ergonomie": True}

        point_r = _extract_triplet_after(norm, ["point r", "pointr"])
        if point_r is not None:
            data["Rx"], data["Ry"], data["Rz"] = point_r
            status = cdc_store.apply_ergonomie_cdc(vehicle, data)
            return {"message": f"[ErgonomieAgent] Point R mis à jour — {status}", "refresh_architecture": False, "refresh_ergonomie": True}

        for key, aliases in [
            ("VisionHigh", ["vision haute"]),
            ("VisionLow", ["vision basse"]),
            ("AA10", ["aa10"]),
            ("AA22", ["aa22"]),
            ("AA20", ["aa20"]),
        ]:
            value = _extract_value_after_aliases(norm, aliases)
            if value is not None:
                data[key] = value
                status = cdc_store.apply_ergonomie_cdc(vehicle, data)
                return {"message": f"[ErgonomieAgent] {key} mis à jour à {value:.1f} mm — {status}", "refresh_architecture": False, "refresh_ergonomie": True}

        if "maj cdc" in norm or "mise a jour cdc" in norm:
            status = cdc_store.apply_ergonomie_cdc(vehicle, data)
            return {"message": f"[ErgonomieAgent] CDC resynchronisé — {status}", "refresh_architecture": False, "refresh_ergonomie": True}

        return {"message": "[ErgonomieAgent] Prompt non reconnu.", "refresh_architecture": False, "refresh_ergonomie": False}


_NUMBER_RE = re.compile(r"[-+]?\d+(?:[\.,]\d+)?")


def _extract_numbers(text: str):
    return [float(x.replace(",", ".")) for x in _NUMBER_RE.findall(text)]


def _extract_triplet_after(text: str, aliases):
    for alias in aliases:
        idx = text.find(alias)
        if idx >= 0:
            tail = text[idx + len(alias):]
            nums = _extract_numbers(tail)
            if len(nums) >= 3:
                return nums[0], nums[1], nums[2]
    return None


def _extract_value_after_aliases(text: str, aliases):
    for alias in aliases:
        idx = text.find(alias)
        if idx >= 0:
            tail = text[idx + len(alias):]
            nums = _extract_numbers(tail)
            if nums:
                return nums[0]
    return None
