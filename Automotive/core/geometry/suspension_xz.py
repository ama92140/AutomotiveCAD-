# -*- coding: utf-8 -*-
"""Construction du tracé suspension dans le plan XZ.

Reproduit la vue latérale standard utilisée dans les outils de
synthèse TDS Renault : 2 cercles roues (AV / AR), axe roues, points
K (pK1 / pK2), points de mesure sol (W1/H1, W2/H2), profil sol et
cotation empattement.

Repère :
    X = 0 : axe roue AR (X positif vers l'avant)
    Z = 0 : centre des roues AR (référence) — toutes les cotes
            verticales sont relatives au centre roue de leur essieu.
    Y = 0 : plan de tracé (vue latérale).

Ce module est *pur* : il ne touche pas FreeCAD côté UI. Il importe
``Part`` mais reste utilisable hors GUI à condition que ``Part`` soit
disponible (FreeCAD lancé).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Tuple

import FreeCAD
import Part


# =============================================================================
# Parser code pneumatique
# =============================================================================

_TIRE_RE = re.compile(
    r"^\s*(?P<w>\d{3})\s*/\s*(?P<ar>\d{2,3})\s*R\s*(?P<rim>\d{1,2}(?:\.\d+)?)\s*$",
    re.IGNORECASE,
)


def parse_tire_code(code: str) -> Tuple[float, float, float]:
    """Parse un code pneumatique européen ``WWW/AR R DD``.

    Exemples :
        "245/35 R20"  -> (245.0, 35.0, 20.0)
        "275/35R19"   -> (275.0, 35.0, 19.0)

    Returns
    -------
    (largeur_mm, ratio_pct, jante_pouces)

    Raises
    ------
    ValueError si le code n'est pas reconnu.
    """
    if not code:
        raise ValueError("Code pneumatique vide")
    m = _TIRE_RE.match(code)
    if not m:
        raise ValueError(f"Code pneumatique invalide: '{code}'")
    return float(m.group("w")), float(m.group("ar")), float(m.group("rim"))


def tire_static_radius(width_mm: float, ar_pct: float, rim_in: float) -> float:
    """Rayon statique mm = jante_in × 25.4 / 2 + largeur × ratio / 100."""
    return float(rim_in) * 25.4 / 2.0 + float(width_mm) * float(ar_pct) / 100.0


def tire_loaded_radius(width_mm: float, ar_pct: float, rim_in: float,
                       deflection: float = 0.12) -> float:
    """Rayon sous charge mm (12% d'écrasement par défaut)."""
    sw = float(width_mm) * float(ar_pct) / 100.0
    return tire_static_radius(width_mm, ar_pct, rim_in) - sw * float(deflection)


def radius_from_tire_code(code: str, loaded: bool = True) -> float:
    """Raccourci : code pneumatique → rayon (mm)."""
    w, ar, rim = parse_tire_code(code)
    return tire_loaded_radius(w, ar, rim) if loaded else tire_static_radius(w, ar, rim)


# =============================================================================
# Paramètres du tracé
# =============================================================================


@dataclass
class SuspensionXZParams:
    """Paramètres complets de la vue suspension XZ.

    Toutes les distances en mm, tous les angles en degrés.
    Les cotes ``H1``, ``H2``, ``pK1``, ``pK2`` sont mesurées par rapport
    au **centre roue** de leur essieu (positif = au-dessus, négatif =
    en-dessous, conformément à la convention du document Renault).
    """

    # --- Géométrie globale ----------------------------------------------
    empattement: float = 2570.23

    # --- Pneumatiques (code OU triplet w/ar/rim) ------------------------
    tire_av_code: str = "245/35 R20"
    tire_ar_code: str = "275/35 R20"
    use_loaded_radius: bool = True

    # --- Mesures sol AV (par rapport au centre roue AV) -----------------
    W1: float = 150.31     # distance X axe roue AV → point de mesure sol
    H1: float = -140.11    # ΔZ centre roue AV → point de mesure sol
    pK1: float = 175.0     # ΔZ centre roue AV → point K AV
    carrossage_av: float = 0.0

    # --- Mesures sol AR (par rapport au centre roue AR) -----------------
    W2: float = 156.57
    H2: float = -156.57
    pK2: float = 192.0
    carrossage_ar: float = 0.0

    # --- Dispersions (V2) ------------------------------------------------
    dispersion_h: float = 0.0      # +/- mm sur H1 ou H2 seul
    dispersion_assiette: float = 0.0  # +/- mm sur H1 et H2 simultanés

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "SuspensionXZParams":
        kwargs = {k: v for k, v in (d or {}).items() if k in cls.__annotations__}
        return cls(**kwargs)


# =============================================================================
# Calcul des points + construction Part shapes
# =============================================================================


@dataclass
class _ResolvedGeometry:
    r_av: float
    r_ar: float
    x_av: float
    x_ar: float
    z_av: float       # centre roue AV
    z_ar: float       # centre roue AR
    pts: Dict[str, FreeCAD.Vector] = field(default_factory=dict)


def resolve_geometry(p: SuspensionXZParams) -> _ResolvedGeometry:
    """Calcule les rayons + positions des points caractéristiques."""
    r_av = radius_from_tire_code(p.tire_av_code, loaded=p.use_loaded_radius)
    r_ar = radius_from_tire_code(p.tire_ar_code, loaded=p.use_loaded_radius)
    x_ar = 0.0
    x_av = float(p.empattement)
    # Origine Z = sol → centres roues à leur rayon
    z_ar = r_ar
    z_av = r_av

    pts = {
        "axle_av": FreeCAD.Vector(x_av, 0.0, z_av),
        "axle_ar": FreeCAD.Vector(x_ar, 0.0, z_ar),
        # Points K (au-dessus / en-dessous du centre roue selon signe pK)
        "K_av": FreeCAD.Vector(x_av, 0.0, z_av + p.pK1),
        "K_ar": FreeCAD.Vector(x_ar, 0.0, z_ar + p.pK2),
        # Points de mesure sol — paire symétrique en X (-W, +W)
        "sol_av_arr": FreeCAD.Vector(x_av - p.W1, 0.0, z_av + p.H1),
        "sol_av_avt": FreeCAD.Vector(x_av + p.W1, 0.0, z_av + p.H1),
        "sol_ar_arr": FreeCAD.Vector(x_ar - p.W2, 0.0, z_ar + p.H2),
        "sol_ar_avt": FreeCAD.Vector(x_ar + p.W2, 0.0, z_ar + p.H2),
    }
    return _ResolvedGeometry(
        r_av=r_av, r_ar=r_ar,
        x_av=x_av, x_ar=x_ar, z_av=z_av, z_ar=z_ar, pts=pts,
    )


def _circle_xz(center: FreeCAD.Vector, radius: float) -> Part.Shape:
    """Cercle dans le plan XZ (normale = Y)."""
    return Part.makeCircle(radius, center, FreeCAD.Vector(0, 1, 0))


def build_shapes(p: SuspensionXZParams) -> Tuple[Part.Shape, _ResolvedGeometry]:
    """Construit le compound de toutes les entités du tracé.

    Returns
    -------
    (compound_shape, resolved_geometry)
    """
    g = resolve_geometry(p)
    shapes: List[Part.Shape] = []

    # --- Cercles roues --------------------------------------------------
    shapes.append(_circle_xz(g.pts["axle_av"], g.r_av))
    shapes.append(_circle_xz(g.pts["axle_ar"], g.r_ar))

    # --- Axe roues (ligne horizontale Z = max(z_av, z_ar)) --------------
    # Si rayons différents, on trace deux segments à leur Z propre.
    shapes.append(Part.makeLine(g.pts["axle_ar"], g.pts["axle_av"]))

    # --- Verticales axe (passant par K) ---------------------------------
    shapes.append(Part.makeLine(g.pts["axle_av"], g.pts["K_av"]))
    shapes.append(Part.makeLine(g.pts["axle_ar"], g.pts["K_ar"]))

    # --- Profil sol (polyligne reliant les 4 points de mesure) ----------
    sol_chain = [
        g.pts["sol_ar_arr"],
        g.pts["sol_ar_avt"],
        g.pts["sol_av_arr"],
        g.pts["sol_av_avt"],
    ]
    shapes.append(Part.makePolygon(sol_chain))

    # --- Lignes de cotation W (axe roue → points sol) -------------------
    for axle_key, sa, sv in (
        ("axle_av", "sol_av_arr", "sol_av_avt"),
        ("axle_ar", "sol_ar_arr", "sol_ar_avt"),
    ):
        shapes.append(Part.makeLine(g.pts[axle_key], g.pts[sa]))
        shapes.append(Part.makeLine(g.pts[axle_key], g.pts[sv]))

    # --- Marqueurs : petits cercles aux points caractéristiques ---------
    marker_r = max(g.r_av, g.r_ar) * 0.04
    for key in ("K_av", "K_ar", "sol_av_arr", "sol_av_avt", "sol_ar_arr", "sol_ar_avt"):
        shapes.append(_circle_xz(g.pts[key], marker_r))

    return Part.makeCompound(shapes), g
