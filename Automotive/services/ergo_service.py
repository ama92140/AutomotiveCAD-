# -*- coding: utf-8 -*-
"""Service de placement ergonomique — mannequin H50 + tête H95.

Sans Qt, sans FreeCADGui.  Utilise ``Part.read()`` pour charger les STEP
et crée / met à jour des ``Part::Feature`` dans le document actif.

Stratégie de placement (V1.2-fix) :
- Le Shape STEP est chargé puis **pré-translaté** vers la position cible
  (Hx + offset configurable).
- ``obj.Placement`` reste à l'identité.
- Cela garantit que la géométrie visible est à la bonne position quel
  que soit le repère interne du STEP.

Usage typique::

    from services.ergo_service import place_all
    result = place_all(vehicle)
    # result = {"ok": True, "h50": "H50_Body", "h95": "H95_HeadRef", ...}
"""

from __future__ import annotations

import traceback
from pathlib import Path

import FreeCAD

from ai import cdc_store
from ai import ergo_profiles
from core.geometry.ergonomics_placement import (
    compute_hx_point,
    compute_h50_placement,
    compute_h95_head_placement,
    compute_h95_head_top_placement,
    H50_STEP_OFFSET,
    H95_HEAD_OFFSET,
    H95_HEAD_TOP_OFFSET,
)

# Chemin de la tête H95 relative à ergo_data/
_H95_HEAD_REL = "refs/H95/tete_H95%_2015_Courbe_ZX.stp"

# Rayon du marqueur visuel H95_HeadTop_Marker (en mm).
# Artefact visuel uniquement — ne représente pas une donnée métier.
_HEAD_TOP_MARKER_RADIUS = 15.0

# Rayon du point de calibration Hx_Point (en mm).
# Sphère rouge visible, point Hx pur sans offset.
_HX_POINT_RADIUS = 20.0


# ---------------------------------------------------------------------------
# API publique
# ---------------------------------------------------------------------------


def place_all(vehicle=None) -> dict:
    """Place le mannequin H50 et la tête H95 dans le document actif.

    Parameters
    ----------
    vehicle : FreeCAD DocumentObject or None
        Si ``None``, utilise le véhicule actif.

    Returns
    -------
    dict
        ``{ok, h50, h95, h95_top, h95_top_marker, errors}``
    """
    errors: list[str] = []

    # --- Résolution véhicule -------------------------------------------------
    if vehicle is None:
        vehicle = cdc_store.get_active_vehicle()
    if vehicle is None:
        return {"ok": False, "hx_point": None, "h50": None, "h95": None,
                "h95_top": None, "h95_top_marker": None, "hx": None, "errors": ["Aucun véhicule actif."]}

    doc = getattr(vehicle, "Document", None) or FreeCAD.ActiveDocument
    if doc is None:
        return {"ok": False, "hx_point": None, "h50": None, "h95": None,
                "h95_top": None, "h95_top_marker": None, "hx": None, "errors": ["Aucun document ouvert."]}

    # --- Sécuriser les propriétés CDC ----------------------------------------
    try:
        cdc_store.ensure_vehicle_cdc_properties(vehicle)
    except Exception as exc:
        FreeCAD.Console.PrintWarning(
            f"[Ergo] ensure_vehicle_cdc_properties : {exc}\n"
        )

    # --- Lecture Hx (robuste Quantity / float / str) --------------------------
    hx = _read_hx(vehicle)
    FreeCAD.Console.PrintMessage(
        f"[Ergo] Hx lu : ({hx[0]:.1f}, {hx[1]:.1f}, {hx[2]:.1f})\n"
    )

    # --- Logs offsets configurés (aide à la calibration) ---------------------
    _log_offset("H50_Body", hx, H50_STEP_OFFSET)
    _log_offset("H95_HeadRef", hx, H95_HEAD_OFFSET)
    _log_offset("H95_HeadTop", hx, H95_HEAD_TOP_OFFSET)

    # --- Résolution assets STEP -----------------------------------------------
    ergo_root = ergo_profiles.get_ergo_data_root()
    assets_h50 = ergo_profiles.resolve_profile_assets("H50")
    assets_h95 = ergo_profiles.resolve_profile_assets("H95")
    h50_step = assets_h50.get("mannequin_path")
    h95_head_step = ergo_root / _H95_HEAD_REL
    h95_top_step = assets_h95.get("references", {}).get("head_top_point")

    h50_name = None
    h95_name = None
    h95_top_name = None

    # --- Placement H50 Body --------------------------------------------------
    # Convention : le STEP H50 a son point H à l'origine (0,0,0).
    # Translation = Hx + H50_STEP_OFFSET. Pas de repère STEP intermédiaire.
    if h50_step and Path(h50_step).exists():
        try:
            placement = compute_h50_placement(hx)
            FreeCAD.Console.PrintMessage(
                f"[Ergo] H50_Body : Hx({hx[0]:.1f}, {hx[1]:.1f}, {hx[2]:.1f}) "
                f"+ offset({H50_STEP_OFFSET[0]:.1f}, {H50_STEP_OFFSET[1]:.1f}, {H50_STEP_OFFSET[2]:.1f}) "
                f"= translation({placement.x:.1f}, {placement.y:.1f}, {placement.z:.1f})\n"
            )
            obj = _place_step(doc, "H50_Body", str(h50_step), placement)
            h50_name = obj.Name
            FreeCAD.Console.PrintMessage(f"[Ergo] {h50_name} placé.\n")
        except Exception:
            msg = f"Échec placement H50 : {traceback.format_exc()}"
            FreeCAD.Console.PrintError(f"[Ergo] {msg}\n")
            errors.append(msg)
    else:
        errors.append(
            f"STEP mannequin H50 introuvable : {h50_step or 'non résolu'}"
        )

    # --- Objet debug H50_HxRef -----------------------------------------------
    # Toujours créé pour servir de repère de calibration visuelle.
    # Position = Hx + offset = là où le point H du mannequin DOIT être.
    try:
        hx_target = FreeCAD.Vector(
            hx[0] + H50_STEP_OFFSET[0],
            hx[1] + H50_STEP_OFFSET[1],
            hx[2] + H50_STEP_OFFSET[2],
        )
        _place_sphere_marker(doc, "H50_HxRef", hx_target, 12.0)
        FreeCAD.Console.PrintMessage(
            f"[Ergo] H50_HxRef placé — point H cible "
            f"({hx_target.x:.1f}, {hx_target.y:.1f}, {hx_target.z:.1f})\n"
        )
    except Exception:
        FreeCAD.Console.PrintWarning(
            f"[Ergo] Échec H50_HxRef : {traceback.format_exc()}\n"
        )

    # --- Placement H95 HeadRef ------------------------------------------------
    if h95_head_step.exists():
        try:
            placement = compute_h95_head_placement(hx)
            obj = _place_step(doc, "H95_HeadRef", str(h95_head_step), placement)
            h95_name = obj.Name
            FreeCAD.Console.PrintMessage(f"[Ergo] {h95_name} placé.\n")
        except Exception:
            msg = f"Échec placement tête H95 : {traceback.format_exc()}"
            FreeCAD.Console.PrintError(f"[Ergo] {msg}\n")
            errors.append(msg)
    else:
        errors.append(
            f"STEP tête H95 introuvable : {h95_head_step}"
        )

    # --- Placement H95 HeadTop (point métier sommet de tête) -----------------
    if h95_top_step and Path(h95_top_step).exists():
        try:
            placement = compute_h95_head_top_placement(hx)
            obj = _place_step(doc, "H95_HeadTop", str(h95_top_step), placement)
            h95_top_name = obj.Name
            FreeCAD.Console.PrintMessage(
                f"[Ergo] {h95_top_name} placé (point métier sommet de tête).\n"
            )
        except Exception:
            msg = f"Échec placement H95 HeadTop : {traceback.format_exc()}"
            FreeCAD.Console.PrintError(f"[Ergo] {msg}\n")
            errors.append(msg)
    else:
        errors.append(
            f"STEP sommet tête H95 introuvable : {h95_top_step or 'non résolu'}"
        )

    # --- Point de calibration Hx_Point ----------------------------------------
    hx_point_name = None
    try:
        hx_desc = compute_hx_point(hx)
        hx_pos = FreeCAD.Vector(hx_desc.x, hx_desc.y, hx_desc.z)
        hx_point_name = _place_sphere_marker(
            doc, "Hx_Point", hx_pos, _HX_POINT_RADIUS,
        )
        FreeCAD.Console.PrintMessage(
            f"[Ergo] {hx_point_name} placé — repère calibration "
            f"({hx_pos.x:.1f}, {hx_pos.y:.1f}, {hx_pos.z:.1f}), "
            f"r={_HX_POINT_RADIUS} mm.\n"
        )
    except Exception:
        msg = f"Échec point Hx_Point : {traceback.format_exc()}"
        FreeCAD.Console.PrintError(f"[Ergo] {msg}\n")
        errors.append(msg)

    # --- Marqueur visuel H95_HeadTop_Marker -----------------------------------
    h95_top_marker_name = None
    if h95_top_name is not None:
        try:
            target = FreeCAD.Vector(
                compute_h95_head_top_placement(hx).x,
                compute_h95_head_top_placement(hx).y,
                compute_h95_head_top_placement(hx).z,
            )
            h95_top_marker_name = _place_sphere_marker(
                doc, "H95_HeadTop_Marker", target, _HEAD_TOP_MARKER_RADIUS,
            )
            FreeCAD.Console.PrintMessage(
                f"[Ergo] {h95_top_marker_name} placé (marqueur visuel, "
                f"r={_HEAD_TOP_MARKER_RADIUS} mm).\n"
            )
        except Exception:
            msg = f"Échec marqueur H95_HeadTop : {traceback.format_exc()}"
            FreeCAD.Console.PrintError(f"[Ergo] {msg}\n")
            errors.append(msg)

    # --- Mise à jour statut véhicule -----------------------------------------
    _update_mannequin_status(vehicle, h50_name, h95_name, h95_top_name)
    doc.recompute()

    ok = h50_name is not None or h95_name is not None or h95_top_name is not None
    return {
        "ok": ok,
        "hx_point": hx_point_name,
        "h50": h50_name,
        "h95": h95_name,
        "h95_top": h95_top_name,
        "h95_top_marker": h95_top_marker_name,
        "hx": hx,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Helpers internes
# ---------------------------------------------------------------------------


def _log_offset(
    label: str,
    hx: tuple[float, float, float],
    offset: tuple[float, float, float],
) -> None:
    """Trace la décomposition Hx + offset = cible dans la console."""
    cx = hx[0] + offset[0]
    cy = hx[1] + offset[1]
    cz = hx[2] + offset[2]
    FreeCAD.Console.PrintMessage(
        f"[Ergo] {label} : "
        f"Hx({hx[0]:.1f}, {hx[1]:.1f}, {hx[2]:.1f}) "
        f"+ offset({offset[0]:.1f}, {offset[1]:.1f}, {offset[2]:.1f}) "
        f"= cible({cx:.1f}, {cy:.1f}, {cz:.1f})\n"
    )


def _safe_quantity_to_float(value, default: float = 0.0) -> float:
    """Convertit une valeur FreeCAD en float (mm).

    Gère :
    - ``float`` / ``int`` → retour direct
    - ``FreeCAD.Units.Quantity`` → ``.Value`` (toujours en mm pour les Length)
    - ``str`` avec suffixe ``mm`` → parsing
    - tout autre cas → *default*
    """
    if value is None:
        return default
    # float / int direct
    if isinstance(value, (int, float)):
        return float(value)
    # FreeCAD.Units.Quantity (App::PropertyLength, etc.)
    if hasattr(value, "Value"):
        try:
            return float(value.Value)
        except Exception:
            pass
    # str
    try:
        txt = str(value).strip().lower().replace("mm", "").replace(",", ".")
        if txt:
            return float(txt)
    except Exception:
        pass
    return default


def _read_hx(vehicle) -> tuple[float, float, float]:
    """Lit les coordonnées Hx depuis le véhicule.

    Ordre de résolution pour chaque axe :
    1. ``CDC_Ergo_HxX`` (propriété CDC si elle existe)
    2. ``HxX`` (propriété directe du schéma Vehicle)
    3. Défaut ``cdc_store.ERGO_DEFAULTS``

    Chaque valeur est convertie de façon robuste via
    ``_safe_quantity_to_float`` pour gérer les ``Quantity`` FreeCAD.
    """
    # Utilise get_ergonomie_data qui gère le fallback CDC → direct → default
    data = cdc_store.get_ergonomie_data(vehicle)

    # Double sécurité : si get_ergonomie_data retourne des Quantity,
    # _safe_quantity_to_float les convertit correctement.
    defaults = cdc_store.ERGO_DEFAULTS
    return (
        _safe_quantity_to_float(data.get("HxX"), defaults["HxX"]),
        _safe_quantity_to_float(data.get("HxY"), defaults["HxY"]),
        _safe_quantity_to_float(data.get("HxZ"), defaults["HxZ"]),
    )


def _load_step_shape(step_path: str):
    """Charge un fichier STEP et retourne un ``Part.Shape``.

    Lève ``RuntimeError`` si le chargement échoue.
    """
    import Part

    shape = Part.read(step_path)
    if shape.isNull():
        raise RuntimeError(f"Part.read a retourné un Shape nul pour {step_path}")
    return shape


def _ensure_part_feature(doc, name: str):
    """Récupère ou crée un ``Part::Feature`` dans le document.

    Si l'objet existe déjà, il est réutilisé (pas de duplication).
    """
    obj = doc.getObject(name)
    if obj is not None:
        return obj
    return doc.addObject("Part::Feature", name)


def _place_step(doc, obj_name, step_path, placement):
    """Charge un STEP, pré-translate le Shape et l'affecte à l'objet.

    Convention : le STEP a son point H à l'origine (0, 0, 0).

    Stratégie :
    1. Charger le Shape brut via ``Part.read()``.
    2. Logger sa BoundBox d'origine (diagnostic).
    3. Pré-translater une **copie** du Shape vers la position cible
       (Hx + offset).
    4. Affecter le Shape translaté à l'objet.
    5. Laisser ``obj.Placement`` à l'identité.

    Parameters
    ----------
    doc : FreeCAD.Document
    obj_name : str
    step_path : str
    placement : MannequinPlacement
        Descripteur avec x, y, z (position cible en mm, repère véhicule).

    Returns
    -------
    FreeCAD DocumentObject
    """
    shape = _load_step_shape(step_path)

    # --- Diagnostic BoundBox d'origine ---------------------------------------
    bb = shape.BoundBox
    FreeCAD.Console.PrintMessage(
        f"[Ergo] {obj_name} STEP BoundBox brut : "
        f"X[{bb.XMin:.1f}..{bb.XMax:.1f}] "
        f"Y[{bb.YMin:.1f}..{bb.YMax:.1f}] "
        f"Z[{bb.ZMin:.1f}..{bb.ZMax:.1f}]\n"
    )

    # --- Pré-translation du Shape --------------------------------------------
    # Le point H du STEP est à l'origine (0,0,0).
    # On translate directement vers la position cible (Hx + offset).
    target = FreeCAD.Vector(placement.x, placement.y, placement.z)

    translated = shape.copy()
    translated.translate(target)

    FreeCAD.Console.PrintMessage(
        f"[Ergo] {obj_name} translaté (0,0,0) → "
        f"({target.x:.1f}, {target.y:.1f}, {target.z:.1f})\n"
    )

    # --- Affectation à l'objet FreeCAD (Placement = identité) ----------------
    obj = _ensure_part_feature(doc, obj_name)
    obj.Shape = translated
    obj.Label = placement.name
    obj.Placement = FreeCAD.Placement()  # identité

    return obj


def _place_sphere_marker(doc, name: str, position, radius: float) -> str:
    """Crée ou met à jour une sphère marqueur à *position*.

    Artefact visuel uniquement — ne représente pas une donnée métier.
    La sphère est pré-translatée (Shape), Placement = identité.

    Parameters
    ----------
    doc : FreeCAD.Document
    name : str
    position : FreeCAD.Vector
        Centre de la sphère.
    radius : float
        Rayon en mm.

    Returns
    -------
    str
        Nom interne de l'objet créé / mis à jour.
    """
    import Part

    sphere = Part.makeSphere(radius)
    sphere.translate(position)

    obj = _ensure_part_feature(doc, name)
    obj.Shape = sphere
    obj.Label = name
    obj.Placement = FreeCAD.Placement()  # identité
    return obj.Name


# ---------------------------------------------------------------------------
# Diagnostic visuel H50
# ---------------------------------------------------------------------------

# Couleurs RGBA (R, G, B) — valeurs normalisées [0..1].
_COLOR_ORIGIN = (1.0, 0.5, 0.0)   # orange
_COLOR_HX = (0.0, 0.8, 0.2)       # vert


def debug_place_h50(vehicle=None) -> dict:
    """Diagnostic visuel : place le mannequin H50 à l'origine ET au point Hx.

    Crée deux objets ``Part::Feature`` :

    - **H50_AtOrigin** — STEP H50 brut à (0, 0, 0), couleur orange.
    - **H50_AtHx** — STEP H50 translaté vers (HxX, HxY, HxZ), couleur verte.

    Ne touche PAS aux objets ``H50_Body``, ``H95_HeadRef``, etc.

    Parameters
    ----------
    vehicle : FreeCAD DocumentObject or None
        Si ``None``, utilise le véhicule actif.

    Returns
    -------
    dict
        ``{ok, h50_origin, h50_hx, hx, step_path, errors}``
    """
    errors: list[str] = []

    # --- Résolution véhicule --------------------------------------------------
    if vehicle is None:
        vehicle = cdc_store.get_active_vehicle()
    if vehicle is None:
        return {"ok": False, "h50_origin": None, "h50_hx": None,
                "hx": None, "step_path": None,
                "errors": ["Aucun véhicule actif."]}

    doc = getattr(vehicle, "Document", None) or FreeCAD.ActiveDocument
    if doc is None:
        return {"ok": False, "h50_origin": None, "h50_hx": None,
                "hx": None, "step_path": None,
                "errors": ["Aucun document ouvert."]}

    # --- Sécuriser les propriétés CDC -----------------------------------------
    try:
        cdc_store.ensure_vehicle_cdc_properties(vehicle)
    except Exception as exc:
        FreeCAD.Console.PrintWarning(
            f"[DebugH50] ensure_vehicle_cdc_properties : {exc}\n"
        )

    # --- Lecture Hx ------------------------------------------------------------
    hx = _read_hx(vehicle)
    FreeCAD.Console.PrintMessage(
        f"[DebugH50] Hx lu : ({hx[0]:.1f}, {hx[1]:.1f}, {hx[2]:.1f})\n"
    )

    # --- Résolution STEP H50 --------------------------------------------------
    assets = ergo_profiles.resolve_profile_assets("H50")
    h50_step = assets.get("mannequin_path")
    if h50_step is None or not Path(h50_step).exists():
        msg = f"STEP mannequin H50 introuvable : {h50_step or 'non résolu'}"
        FreeCAD.Console.PrintError(f"[DebugH50] {msg}\n")
        return {"ok": False, "h50_origin": None, "h50_hx": None,
                "hx": hx, "step_path": None, "errors": [msg]}

    step_path_str = str(h50_step)
    FreeCAD.Console.PrintMessage(
        f"[DebugH50] STEP utilisé : {step_path_str}\n"
    )

    h50_origin_name = None
    h50_hx_name = None

    # --- H50_AtOrigin (shape brut à 0,0,0) ------------------------------------
    try:
        shape = _load_step_shape(step_path_str)
        obj = _ensure_part_feature(doc, "H50_AtOrigin")
        obj.Shape = shape
        obj.Label = "H50_AtOrigin"
        obj.Placement = FreeCAD.Placement()
        _set_shape_color(obj, _COLOR_ORIGIN)
        h50_origin_name = obj.Name
        FreeCAD.Console.PrintMessage(
            f"[DebugH50] {h50_origin_name} placé à (0, 0, 0) — orange\n"
        )
    except Exception:
        msg = f"Échec H50_AtOrigin : {traceback.format_exc()}"
        FreeCAD.Console.PrintError(f"[DebugH50] {msg}\n")
        errors.append(msg)

    # --- H50_AtHx (shape translaté vers Hx) -----------------------------------
    try:
        shape = _load_step_shape(step_path_str)
        target = FreeCAD.Vector(hx[0], hx[1], hx[2])
        translated = shape.copy()
        translated.translate(target)

        obj = _ensure_part_feature(doc, "H50_AtHx")
        obj.Shape = translated
        obj.Label = "H50_AtHx"
        obj.Placement = FreeCAD.Placement()
        _set_shape_color(obj, _COLOR_HX)
        h50_hx_name = obj.Name
        FreeCAD.Console.PrintMessage(
            f"[DebugH50] {h50_hx_name} translaté (0,0,0) → "
            f"({target.x:.1f}, {target.y:.1f}, {target.z:.1f}) — vert\n"
        )
    except Exception:
        msg = f"Échec H50_AtHx : {traceback.format_exc()}"
        FreeCAD.Console.PrintError(f"[DebugH50] {msg}\n")
        errors.append(msg)

    doc.recompute()

    ok = h50_origin_name is not None or h50_hx_name is not None
    return {
        "ok": ok,
        "h50_origin": h50_origin_name,
        "h50_hx": h50_hx_name,
        "hx": hx,
        "step_path": step_path_str,
        "errors": errors,
    }


def _set_shape_color(obj, color: tuple[float, float, float]) -> None:
    """Applique ShapeColor sur le ViewObject si disponible (GUI)."""
    try:
        vo = getattr(obj, "ViewObject", None)
        if vo is not None and hasattr(vo, "ShapeColor"):
            vo.ShapeColor = color
    except Exception:
        pass


def _update_mannequin_status(vehicle, h50_name, h95_name, h95_top_name=None):
    """Met à jour la propriété MannequinStatus du véhicule."""
    parts = []
    if h50_name:
        parts.append("H50 placé")
    if h95_name:
        parts.append("tête H95 placée")
    if h95_top_name:
        parts.append("sommet tête H95 placé")
    status = ", ".join(parts) if parts else "non placé"
    try:
        vehicle.MannequinStatus = status
    except AttributeError:
        pass
