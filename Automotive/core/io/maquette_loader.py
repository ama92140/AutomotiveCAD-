# -*- coding: utf-8 -*-
"""Lecture des fichiers Excel de synthèse TDS Renault.

Charge un classeur ``Synthèse_TDS_*.xlsm`` et en extrait les
paramètres nécessaires au tracé suspension XZ. La structure attendue
correspond à celle du gabarit ``Synthèse_TDS_T3E--D_Kmini.xlsm``
(onglets ``MENU``, ``Points``, ``MAQUETTE_DATA``, ``BDD_PNEU``,
``VBA_VAR``).

Dépendance : ``openpyxl`` (chargé en lazy import — l'import du module
ne casse pas si openpyxl est absent ; seule la fonction
``load_maquette()`` lèvera).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class MaquetteData:
    """Snapshot lisible d'un classeur TDS."""

    project: str = ""
    chassis: str = ""
    indice: str = ""
    tire_av_code: str = ""
    tire_ar_code: str = ""
    empattement: Optional[float] = None
    # Mesures sol (par rapport au centre roue de leur essieu)
    W1: Optional[float] = None
    H1: Optional[float] = None
    pK1: Optional[float] = None
    carrossage_av: Optional[float] = None
    W2: Optional[float] = None
    H2: Optional[float] = None
    pK2: Optional[float] = None
    carrossage_ar: Optional[float] = None
    # Brut pour debug / V2
    raw_menu: Dict[str, Any] = field(default_factory=dict)
    raw_maquette: Dict[str, Any] = field(default_factory=dict)
    source_path: str = ""

    def to_suspension_params(self) -> Dict[str, Any]:
        """Convertit en dict compatible ``SuspensionXZParams.from_dict``."""
        out: Dict[str, Any] = {}
        if self.empattement is not None:
            out["empattement"] = float(self.empattement)
        if self.tire_av_code:
            out["tire_av_code"] = self.tire_av_code
        if self.tire_ar_code:
            out["tire_ar_code"] = self.tire_ar_code
        for k in ("W1", "H1", "pK1", "W2", "H2", "pK2"):
            v = getattr(self, k)
            if v is not None:
                out[k] = float(v)
        if self.carrossage_av is not None:
            out["carrossage_av"] = float(self.carrossage_av)
        if self.carrossage_ar is not None:
            out["carrossage_ar"] = float(self.carrossage_ar)
        return out


def _cell(ws, coord: str) -> Any:
    try:
        return ws[coord].value
    except Exception:
        return None


def _num(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def load_maquette(path: str) -> MaquetteData:
    """Charge un classeur TDS et retourne un ``MaquetteData``.

    Lève ``ImportError`` si openpyxl n'est pas dispo, ``FileNotFoundError``
    si le fichier n'existe pas, ``ValueError`` si la structure attendue
    n'est pas trouvée.
    """
    try:
        from openpyxl import load_workbook  # type: ignore
    except ImportError as exc:
        raise ImportError(
            "openpyxl est requis pour lire les fichiers .xlsm. "
            "Installer via 'pip install openpyxl'."
        ) from exc

    wb = load_workbook(path, data_only=True, keep_vba=False)

    data = MaquetteData(source_path=path)

    # --- VBA_VAR : projet / chassis / indice ----------------------------
    if "VBA_VAR" in wb.sheetnames:
        ws = wb["VBA_VAR"]
        data.project = str(_cell(ws, "A2") or "")
        data.chassis = str(_cell(ws, "B2") or "")
        data.indice = str(_cell(ws, "C2") or "")

    # --- MENU : pneus, raideurs, etc. -----------------------------------
    if "MENU" in wb.sheetnames:
        ws = wb["MENU"]
        # E12 = Pneumatiques TAV, G12 = TAR
        data.tire_av_code = str(_cell(ws, "E12") or "").strip()
        data.tire_ar_code = str(_cell(ws, "G12") or "").strip()
        # Conserve le bloc brut en raw_menu pour debug / extension V2
        for r in range(8, 21):
            for c_letter in ("C", "E", "G"):
                v = _cell(ws, f"{c_letter}{r}")
                if v is not None:
                    data.raw_menu[f"{c_letter}{r}"] = v

    # --- MAQUETTE_DATA : empattement et cotes XZ ------------------------
    if "MAQUETTE_DATA" in wb.sheetnames:
        ws = wb["MAQUETTE_DATA"]
        # Empattement = différence X axe AV - X axe AR (lignes Z3..)
        # On essaie d'abord une lecture directe via les colonnes Z/AJ
        # (xK AVANT / xK ARRIERE) ligne 5.
        x_av = _num(_cell(ws, "Z5"))
        x_ar = _num(_cell(ws, "AJ5"))
        if x_av is not None and x_ar is not None:
            data.empattement = x_av - x_ar
        # Conserve les libellés BD/BI (paramètres saisis utilisateur)
        for r in range(5, 19):
            for c_letter in ("BD", "BE", "BI", "BJ"):
                v = _cell(ws, f"{c_letter}{r}")
                if v is not None:
                    data.raw_maquette[f"{c_letter}{r}"] = v

    return data
