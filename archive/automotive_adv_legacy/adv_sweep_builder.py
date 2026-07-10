# -*- coding: utf-8 -*-
"""
Constructeurs géométriques pour le balayage avancé (Automotive Advanced Sweep).

Aucune dépendance FreeCADGui ici — uniquement FreeCAD + Part.
Chaque méthode statique prend des Part.Shape en entrée, renvoie un Part.Shape.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional, Tuple

import FreeCAD
import Part


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class ProfileType(str, Enum):
    EXPLICIT = "Explicite"
    SEGMENT  = "Segment"
    CIRCLE   = "Cercle"


class ExplicitSubType(str, Enum):
    REF_SURFACE = "Surface de référence"
    TWO_GUIDES  = "2 courbes guides"
    DIRECTION   = "Direction d'extraction"


class SegmentSubType(str, Enum):
    TWO_LIMITS      = "2 limites"
    REF_SURFACE     = "Surface de référence"
    REF_CURVE       = "Courbe de référence"
    TANGENCY        = "Surface de tangence"
    DRAFT           = "Direction de dépouille"
    TWO_TANGENCIES  = "2 surfaces de tangence"


class CircleSubType(str, Enum):
    THREE_GUIDES      = "3 courbes guides"
    TWO_GUIDES_RADIUS = "2 courbes guides + rayon"
    CENTER_RADIUS     = "Centre + rayon"


# ---------------------------------------------------------------------------
# Conteneur paramètres
# ---------------------------------------------------------------------------

@dataclass
class SweepInputs:
    """Tous les paramètres d'un balayage avancé.

    Les shapes sont des Part.Shape FreeCAD (Edge, Wire, Face, Shell…).
    Les champs non utilisés pour un sous-type donné restent None.
    """
    profile_type:     ProfileType     = ProfileType.EXPLICIT
    explicit_subtype: ExplicitSubType = ExplicitSubType.TWO_GUIDES
    segment_subtype:  SegmentSubType  = SegmentSubType.TWO_LIMITS
    circle_subtype:   CircleSubType   = CircleSubType.TWO_GUIDES_RADIUS

    # Géométries
    profile:       Optional[Part.Shape] = None
    guide1:        Optional[Part.Shape] = None
    guide2:        Optional[Part.Shape] = None
    guide3:        Optional[Part.Shape] = None
    ref_surface:   Optional[Part.Shape] = None
    tang_surface1: Optional[Part.Shape] = None
    tang_surface2: Optional[Part.Shape] = None
    ref_curve:     Optional[Part.Shape] = None
    limit1:        Optional[Part.Shape] = None
    limit2:        Optional[Part.Shape] = None
    center_curve:  Optional[Part.Shape] = None

    # Scalaires
    direction:   Optional[FreeCAD.Vector] = None
    draft_angle: float = 3.0    # degrés, pour dépouille
    radius:      float = 10.0   # mm, pour profils cercle
    seg_length:  float = 50.0   # mm, longueur de segment (contexte ref_surface, tangence)

    # Options
    n_sections: int  = 24
    make_solid: bool = False


# ---------------------------------------------------------------------------
# Utilitaires privés
# ---------------------------------------------------------------------------

def _to_wire(shape: Part.Shape) -> Part.Wire:
    """Convertit Edge / Wire / compound en Wire unique."""
    if isinstance(shape, Part.Wire):
        return shape
    if isinstance(shape, Part.Edge):
        return Part.Wire([shape])
    if shape.Wires:
        return shape.Wires[0]
    if shape.Edges:
        try:
            return Part.Wire(shape.Edges)
        except Exception:
            return Part.Wire([shape.Edges[0]])
    raise ValueError(f"Impossible de convertir {shape.ShapeType!r} en Wire")


def _sample_wire(wire: Part.Wire, n: int) -> List[FreeCAD.Vector]:
    """N points uniformément répartis sur le wire."""
    raw = wire.discretize(n)
    return [FreeCAD.Vector(p) for p in raw]


def _tangent_at_index(pts: List[FreeCAD.Vector], i: int) -> FreeCAD.Vector:
    """Tangente discrète à l'indice i de la liste de points."""
    n = len(pts)
    if n < 2:
        return FreeCAD.Vector(0, 0, 1)
    if i == 0:
        v = pts[1] - pts[0]
    elif i == n - 1:
        v = pts[n - 1] - pts[n - 2]
    else:
        v = pts[i + 1] - pts[i - 1]
    length = v.Length
    return v.normalize() if length > 1e-9 else FreeCAD.Vector(0, 0, 1)


def _safe_normal(tangent: FreeCAD.Vector) -> FreeCAD.Vector:
    """Vecteur non colinéaire à tangent (pour construire un repère)."""
    if abs(tangent.z) < 0.9:
        return FreeCAD.Vector(0, 0, 1)
    return FreeCAD.Vector(1, 0, 0)


def _segment_wire(p1: FreeCAD.Vector, p2: FreeCAD.Vector) -> Part.Wire:
    return Part.Wire([Part.makeLine(p1, p2)])


def _circle_wire_at(center: FreeCAD.Vector,
                    normal: FreeCAD.Vector,
                    radius: float) -> Part.Wire:
    """Fil circulaire de rayon `radius` centré en `center`, normal `normal`."""
    if radius < 1e-9:
        raise ValueError(f"Rayon nul ou négatif : {radius}")
    n = normal.normalize()
    edge = Part.makeCircle(radius, center, n)
    return Part.Wire([edge])


def _similarity_matrix(src_a: FreeCAD.Vector, src_b: FreeCAD.Vector,
                        dst_a: FreeCAD.Vector, dst_b: FreeCAD.Vector) -> FreeCAD.Matrix:
    """
    Matrice 4×4 qui mappe src_a→dst_a et src_b→dst_b.
    Transformée de similarité : translation + rotation + scale uniforme.
    """
    src_v = src_b - src_a
    dst_v = dst_b - dst_a
    src_len = src_v.Length
    dst_len = dst_v.Length

    if src_len < 1e-9:
        raise ValueError("Profil dégénéré : sommets source confondus")

    scale = dst_len / src_len if dst_len > 1e-9 else 0.0

    src_n = src_v.normalize()
    dst_n = dst_v.normalize() if dst_len > 1e-9 else src_n

    cos_a = min(1.0, max(-1.0, src_n.dot(dst_n)))

    if abs(cos_a - 1.0) < 1e-9:
        rot_mat = FreeCAD.Matrix()  # identité
    elif abs(cos_a + 1.0) < 1e-9:
        perp = FreeCAD.Vector(0, 0, 1) if abs(src_n.z) < 0.9 else FreeCAD.Vector(0, 1, 0)
        ax = src_n.cross(perp).normalize()
        rot_mat = FreeCAD.Rotation(ax, 180).toMatrix()
    else:
        ax = src_n.cross(dst_n).normalize()
        angle = math.degrees(math.acos(cos_a))
        rot_mat = FreeCAD.Rotation(ax, angle).toMatrix()

    s = scale
    r11, r12, r13 = rot_mat.A11, rot_mat.A12, rot_mat.A13
    r21, r22, r23 = rot_mat.A21, rot_mat.A22, rot_mat.A23
    r31, r32, r33 = rot_mat.A31, rot_mat.A32, rot_mat.A33

    m11 = s * r11; m12 = s * r12; m13 = s * r13
    m21 = s * r21; m22 = s * r22; m23 = s * r23
    m31 = s * r31; m32 = s * r32; m33 = s * r33

    tx = dst_a.x - (m11 * src_a.x + m12 * src_a.y + m13 * src_a.z)
    ty = dst_a.y - (m21 * src_a.x + m22 * src_a.y + m23 * src_a.z)
    tz = dst_a.z - (m31 * src_a.x + m32 * src_a.y + m33 * src_a.z)

    mat = FreeCAD.Matrix()
    mat.A11 = m11; mat.A12 = m12; mat.A13 = m13; mat.A14 = tx
    mat.A21 = m21; mat.A22 = m22; mat.A23 = m23; mat.A24 = ty
    mat.A31 = m31; mat.A32 = m32; mat.A33 = m33; mat.A34 = tz
    return mat


def _mat_vec(mat: FreeCAD.Matrix, v: FreeCAD.Vector) -> FreeCAD.Vector:
    """Applique une matrice 4×4 à un vecteur 3D (coordonnées homogènes)."""
    x = mat.A11 * v.x + mat.A12 * v.y + mat.A13 * v.z + mat.A14
    y = mat.A21 * v.x + mat.A22 * v.y + mat.A23 * v.z + mat.A24
    z = mat.A31 * v.x + mat.A32 * v.y + mat.A33 * v.z + mat.A34
    return FreeCAD.Vector(x, y, z)


def _apply_matrix(wire: Part.Wire, mat: FreeCAD.Matrix) -> Part.Wire:
    sh = wire.copy()
    sh.transformShape(mat)
    return Part.Wire(sh.Edges)


def _loft_sections(sections: List[Part.Wire], ruled: bool = False) -> Part.Shape:
    """Loft à travers une liste de wires. Filtre les sections dégénérées."""
    valid = [s for s in sections if s is not None and len(s.Edges) > 0]
    if len(valid) < 2:
        raise ValueError(f"Loft nécessite ≥ 2 sections valides (reçu {len(valid)})")
    return Part.makeLoft(valid, False, ruled, False)


def _circumscribed_circle(p1: FreeCAD.Vector,
                           p2: FreeCAD.Vector,
                           p3: FreeCAD.Vector) -> Tuple[FreeCAD.Vector, float, FreeCAD.Vector]:
    """
    Retourne (centre, rayon, normale) du cercle passant par 3 points.
    Lève ValueError si les points sont colinéaires.
    """
    d12 = (p2 - p1).normalize()
    d23 = (p3 - p2).normalize()

    n = d12.cross(d23)
    n_len = n.Length
    if n_len < 1e-9:
        raise ValueError("3 points guides colinéaires : impossible de définir un cercle")
    n = n.normalize()

    m12 = (p1 + p2) * 0.5
    m23 = (p2 + p3) * 0.5

    b12 = n.cross(d12).normalize()
    b23 = n.cross(d23).normalize()

    b12xb23 = b12.cross(b23)
    denom = b12xb23.dot(b12xb23)
    if abs(denom) < 1e-12:
        raise ValueError("Bissectrices parallèles : points guides trop proches ou colinéaires")

    diff = m23 - m12
    t = diff.cross(b23).dot(b12xb23) / denom
    center = m12 + b12 * t
    radius = (center - p1).Length
    return center, radius, n


def _surface_normal_at(face: Part.Face, point: FreeCAD.Vector) -> FreeCAD.Vector:
    """Normale à la surface face au point le plus proche de `point`."""
    u, v = face.Surface.parameter(point.x, point.y, point.z)
    try:
        normal = face.normalAt(u, v)
        return FreeCAD.Vector(normal).normalize()
    except Exception:
        return FreeCAD.Vector(0, 0, 1)


def _nearest_face(shape: Part.Shape) -> Optional[Part.Face]:
    """Retourne la première face d'un shape."""
    faces = shape.Faces
    return faces[0] if faces else None


# ---------------------------------------------------------------------------
# Constructeur principal
# ---------------------------------------------------------------------------

class AdvSweepBuilder:
    """
    Dispatch vers le bon algorithme selon le type de profil et sous-type.
    Chaque méthode statique retourne un Part.Shape prêt à affecter à obj.Shape.
    """

    @staticmethod
    def build(inp: SweepInputs) -> Part.Shape:
        """Point d'entrée unique. Valide puis dispatch."""
        if inp.profile_type == ProfileType.EXPLICIT:
            return AdvSweepBuilder._build_explicit(inp)
        if inp.profile_type == ProfileType.SEGMENT:
            return AdvSweepBuilder._build_segment(inp)
        if inp.profile_type == ProfileType.CIRCLE:
            return AdvSweepBuilder._build_circle(inp)
        raise ValueError(f"Type de profil inconnu : {inp.profile_type!r}")

    # ------------------------------------------------------------------
    # 1. PROFIL EXPLICITE
    # ------------------------------------------------------------------

    @staticmethod
    def _build_explicit(inp: SweepInputs) -> Part.Shape:
        if inp.profile is None:
            raise ValueError("Profil explicite manquant")
        st = inp.explicit_subtype

        if st == ExplicitSubType.REF_SURFACE:
            return AdvSweepBuilder._explicit_ref_surface(inp)
        if st == ExplicitSubType.TWO_GUIDES:
            return AdvSweepBuilder._explicit_two_guides(inp)
        if st == ExplicitSubType.DIRECTION:
            return AdvSweepBuilder._explicit_direction(inp)
        raise ValueError(f"Sous-type explicite inconnu : {st!r}")

    @staticmethod
    def _explicit_ref_surface(inp: SweepInputs) -> Part.Shape:
        """
        Profil explicite + surface de référence.
        La surface pilote l'orientation de la section (binormale = normale surface).
        Algorithme : discrétise guide1, à chaque point calcule la normale de ref_surface,
        construit le repère local et transporte le profil, puis loft.
        Fallback si pas de ref_surface : makePipeShell standard (Corrected Frenet).
        """
        if inp.guide1 is None:
            raise ValueError("Guide1 requis pour Explicite + Surface de référence")

        spine = _to_wire(inp.guide1)
        profile = _to_wire(inp.profile)

        if inp.ref_surface is None:
            # Fallback : sweep Frenet corrigé
            return spine.makePipeShell([profile], inp.make_solid, False)

        face = _nearest_face(inp.ref_surface)
        if face is None:
            return spine.makePipeShell([profile], inp.make_solid, False)

        pts = _sample_wire(spine, inp.n_sections)

        # Extrémités du profil (pour construire le repère de référence)
        prof_verts = profile.Vertexes
        if len(prof_verts) < 2:
            # Profil fermé ou point : fallback
            return spine.makePipeShell([profile], inp.make_solid, False)

        src_a = prof_verts[0].Point
        src_b = prof_verts[-1].Point

        sections: List[Part.Wire] = []
        for i, pt in enumerate(pts):
            tang = _tangent_at_index(pts, i)
            # Binormale = normale de la surface de référence au point courant
            surf_norm = _surface_normal_at(face, pt)
            # Normal de section = surf_norm projeté perpendiculairement à tang
            dot = surf_norm.dot(tang)
            sect_norm = (surf_norm - tang * dot)
            if sect_norm.Length < 1e-9:
                sect_norm = _safe_normal(tang).cross(tang).normalize()
            else:
                sect_norm = sect_norm.normalize()
            binorm = tang.cross(sect_norm).normalize()

            # Matrice de frame : colonnes = (sect_norm, binorm, tang), origine = pt
            fmat = FreeCAD.Matrix()
            fmat.A11 = sect_norm.x; fmat.A12 = binorm.x; fmat.A13 = tang.x; fmat.A14 = pt.x
            fmat.A21 = sect_norm.y; fmat.A22 = binorm.y; fmat.A23 = tang.y; fmat.A24 = pt.y
            fmat.A31 = sect_norm.z; fmat.A32 = binorm.z; fmat.A33 = tang.z; fmat.A34 = pt.z
            # Image des extrémités du profil dans le repère local
            dst_a_h = _mat_vec(fmat, src_a)
            dst_b_h = _mat_vec(fmat, src_b)
            # Utilise la similarité pour transformer le profil
            try:
                sim = _similarity_matrix(src_a, src_b, dst_a_h, dst_b_h)
                sections.append(_apply_matrix(profile, sim))
            except ValueError:
                continue

        return _loft_sections(sections)

    @staticmethod
    def _explicit_two_guides(inp: SweepInputs) -> Part.Shape:
        """
        Profil explicite + 2 courbes guides.
        Le profil est transformé à chaque section pour relier guide1[i] à guide2[i].
        Similitude : scale + rotation pour faire coïncider les extrémités du profil
        avec les points des 2 guides.
        """
        if inp.guide1 is None or inp.guide2 is None:
            raise ValueError("Guide1 et Guide2 requis pour Explicite + 2 courbes guides")

        profile = _to_wire(inp.profile)
        prof_verts = profile.Vertexes
        if len(prof_verts) < 2:
            raise ValueError("Le profil doit avoir au moins 2 sommets pour le mode 2 guides")

        src_a = prof_verts[0].Point
        src_b = prof_verts[-1].Point

        g1_pts = _sample_wire(_to_wire(inp.guide1), inp.n_sections)
        g2_pts = _sample_wire(_to_wire(inp.guide2), inp.n_sections)

        sections: List[Part.Wire] = []
        for g1p, g2p in zip(g1_pts, g2_pts):
            try:
                mat = _similarity_matrix(src_a, src_b, g1p, g2p)
                sections.append(_apply_matrix(profile, mat))
            except ValueError:
                continue

        return _loft_sections(sections)

    @staticmethod
    def _explicit_direction(inp: SweepInputs) -> Part.Shape:
        """
        Profil explicite + direction d'extraction.
        Si guide1 fourni : sweep avec orientation fixée par direction.
        Sinon : extrusion pure du profil dans la direction.
        """
        if inp.direction is None:
            raise ValueError("Direction requise pour Explicite + Direction d'extraction")

        profile = _to_wire(inp.profile)
        direction = inp.direction.normalize()

        if inp.guide1 is None:
            # Extrusion simple : on extrud le profil d'une distance = longueur de la bbox
            bbox = profile.BoundBox
            diag = max(bbox.XLength, bbox.YLength, bbox.ZLength, inp.seg_length)
            extruded = profile.extrude(direction * diag)
            return extruded

        # Sweep avec repère orienté par la direction
        spine = _to_wire(inp.guide1)
        pts = _sample_wire(spine, inp.n_sections)

        prof_verts = profile.Vertexes
        if len(prof_verts) < 2:
            # Profil fermé : sweep avec orientation fixée
            # Le profil est déplacé perpendiculairement à la direction
            # On utilise makePipeShell avec transition = 0
            return spine.makePipeShell([profile], inp.make_solid, False)

        src_a = prof_verts[0].Point
        src_b = prof_verts[-1].Point

        sections: List[Part.Wire] = []
        for i, pt in enumerate(pts):
            tang = _tangent_at_index(pts, i)
            # La direction d'extraction contraigne la normale de la section
            # Section normale = direction (fixe) → profil reste "dans le plan direction"
            # Binormale = tang × direction
            dot = direction.dot(tang)
            if abs(abs(dot) - 1.0) < 0.01:
                # Direction colinéaire à tangente : cas dégénéré
                continue
            binorm = tang.cross(direction).normalize()
            sect_norm = binorm.cross(tang).normalize()

            fmat = FreeCAD.Matrix()
            fmat.A11 = sect_norm.x; fmat.A12 = binorm.x; fmat.A13 = tang.x; fmat.A14 = pt.x
            fmat.A21 = sect_norm.y; fmat.A22 = binorm.y; fmat.A23 = tang.y; fmat.A24 = pt.y
            fmat.A31 = sect_norm.z; fmat.A32 = binorm.z; fmat.A33 = tang.z; fmat.A34 = pt.z
            dst_a_h = _mat_vec(fmat, src_a)
            dst_b_h = _mat_vec(fmat, src_b)
            try:
                sim = _similarity_matrix(src_a, src_b, dst_a_h, dst_b_h)
                sections.append(_apply_matrix(profile, sim))
            except ValueError:
                continue

        return _loft_sections(sections)

    # ------------------------------------------------------------------
    # 2. PROFIL SEGMENT
    # ------------------------------------------------------------------

    @staticmethod
    def _build_segment(inp: SweepInputs) -> Part.Shape:
        if inp.guide1 is None:
            raise ValueError("Guide1 requis pour tous les sous-types Segment")
        st = inp.segment_subtype

        if st == SegmentSubType.TWO_LIMITS:
            return AdvSweepBuilder._segment_two_limits(inp)
        if st == SegmentSubType.REF_SURFACE:
            return AdvSweepBuilder._segment_ref_surface(inp)
        if st == SegmentSubType.REF_CURVE:
            return AdvSweepBuilder._segment_ref_curve(inp)
        if st == SegmentSubType.TANGENCY:
            return AdvSweepBuilder._segment_tangency(inp)
        if st == SegmentSubType.DRAFT:
            return AdvSweepBuilder._segment_draft(inp)
        if st == SegmentSubType.TWO_TANGENCIES:
            return AdvSweepBuilder._segment_two_tangencies(inp)
        raise ValueError(f"Sous-type segment inconnu : {st!r}")

    @staticmethod
    def _segment_two_limits(inp: SweepInputs) -> Part.Shape:
        """
        Guide + 2 limites (courbes).
        Le segment relie le point de limit1 au point de limit2 à chaque section.
        Surface réglée entre limit1 et limit2 guidée par guide1.
        """
        if inp.limit1 is None or inp.limit2 is None:
            raise ValueError("Limite1 et Limite2 requises pour Segment + 2 limites")

        l1_pts = _sample_wire(_to_wire(inp.limit1), inp.n_sections)
        l2_pts = _sample_wire(_to_wire(inp.limit2), inp.n_sections)

        sections = [_segment_wire(p1, p2) for p1, p2 in zip(l1_pts, l2_pts)]
        return _loft_sections(sections, ruled=True)

    @staticmethod
    def _segment_ref_surface(inp: SweepInputs) -> Part.Shape:
        """
        Guide + surface de référence.
        À chaque point du guide : segment de longueur seg_length centré sur le guide,
        orienté dans le plan tangent de la surface au point projeté.
        """
        if inp.ref_surface is None:
            raise ValueError("Surface de référence requise pour Segment + Surface de référence")

        face = _nearest_face(inp.ref_surface)
        if face is None:
            raise ValueError("La surface de référence ne contient aucune face")

        spine_pts = _sample_wire(_to_wire(inp.guide1), inp.n_sections)
        half = inp.seg_length / 2.0

        sections: List[Part.Wire] = []
        for i, pt in enumerate(spine_pts):
            tang = _tangent_at_index(spine_pts, i)
            surf_norm = _surface_normal_at(face, pt)
            # Direction du segment = tangente locale projetée sur la surface
            dot = tang.dot(surf_norm)
            seg_dir = (tang - surf_norm * dot)
            if seg_dir.Length < 1e-9:
                seg_dir = _safe_normal(surf_norm)
            seg_dir = seg_dir.normalize()
            p1 = pt - seg_dir * half
            p2 = pt + seg_dir * half
            sections.append(_segment_wire(p1, p2))

        return _loft_sections(sections, ruled=True)

    @staticmethod
    def _segment_ref_curve(inp: SweepInputs) -> Part.Shape:
        """
        Guide + courbe de référence.
        Surface réglée entre guide1 et ref_curve — chaque segment relie guide1[i] à ref_curve[i].
        """
        if inp.ref_curve is None:
            raise ValueError("Courbe de référence requise pour Segment + Courbe de référence")

        g1_pts = _sample_wire(_to_wire(inp.guide1), inp.n_sections)
        rc_pts = _sample_wire(_to_wire(inp.ref_curve), inp.n_sections)

        sections = [_segment_wire(p1, p2) for p1, p2 in zip(g1_pts, rc_pts)]
        return _loft_sections(sections, ruled=True)

    @staticmethod
    def _segment_tangency(inp: SweepInputs) -> Part.Shape:
        """
        Guide + surface de tangence.
        La surface résultante doit être tangente à tang_surface1 le long du guide.
        À chaque point : segment centré sur le guide dans la direction perpendiculaire
        à la normale de la surface de tangence (c'est-à-dire dans la surface).
        La longueur du segment = seg_length.
        NOTE : tangence G1 exacte nécessiterait une optimisation ; ici tangence approximée.
        """
        if inp.tang_surface1 is None:
            raise ValueError("Surface de tangence requise pour Segment + Surface de tangence")

        face = _nearest_face(inp.tang_surface1)
        if face is None:
            raise ValueError("La surface de tangence ne contient aucune face")

        spine_pts = _sample_wire(_to_wire(inp.guide1), inp.n_sections)
        half = inp.seg_length / 2.0

        sections: List[Part.Wire] = []
        for i, pt in enumerate(spine_pts):
            tang_spine = _tangent_at_index(spine_pts, i)
            surf_norm = _surface_normal_at(face, pt)
            # Le segment est dans le plan tangent de la surface
            # et perpendiculaire à la tangente de la spine
            seg_dir = surf_norm.cross(tang_spine)
            if seg_dir.Length < 1e-9:
                seg_dir = _safe_normal(tang_spine)
            seg_dir = seg_dir.normalize()
            p1 = pt - seg_dir * half
            p2 = pt + seg_dir * half
            sections.append(_segment_wire(p1, p2))

        return _loft_sections(sections, ruled=True)

    @staticmethod
    def _segment_draft(inp: SweepInputs) -> Part.Shape:
        """
        Guide + direction de dépouille + angle.
        À chaque point du guide : segment incliné à draft_angle par rapport à la direction,
        centré sur le point du guide, longueur = seg_length.
        """
        if inp.direction is None:
            raise ValueError("Direction requise pour Segment + Direction de dépouille")

        draft_dir = inp.direction.normalize()
        angle_rad = math.radians(inp.draft_angle)
        spine_pts = _sample_wire(_to_wire(inp.guide1), inp.n_sections)
        half = inp.seg_length / 2.0

        sections: List[Part.Wire] = []
        for i, pt in enumerate(spine_pts):
            tang = _tangent_at_index(spine_pts, i)
            # Axe de rotation = tang × draft_dir (perpendiculaire au plan tang-draft)
            rot_axis = tang.cross(draft_dir)
            if rot_axis.Length < 1e-9:
                # draft_dir colinéaire à tang : dépouille nulle, segment dans n'importe quelle direction
                perp = _safe_normal(tang)
                seg_dir = tang.cross(perp).normalize()
            else:
                rot_axis = rot_axis.normalize()
                # Rotation de draft_dir autour de rot_axis de angle_rad
                # Rodrigues : v_rot = v*cos + (k×v)*sin + k*(k·v)*(1-cos)
                v = draft_dir
                k = rot_axis
                seg_dir = (v * math.cos(angle_rad)
                           + k.cross(v) * math.sin(angle_rad)
                           + k * (k.dot(v) * (1.0 - math.cos(angle_rad))))
                seg_dir = seg_dir.normalize()
            p1 = pt - seg_dir * half
            p2 = pt + seg_dir * half
            sections.append(_segment_wire(p1, p2))

        return _loft_sections(sections, ruled=True)

    @staticmethod
    def _segment_two_tangencies(inp: SweepInputs) -> Part.Shape:
        """
        Guide + 2 surfaces de tangence.
        À chaque point du guide : segment dont la direction est la médiane
        des 2 normales de surface (approximation de la tangence double).
        NOTE : tangence G1 exacte demanderait une optimisation Newton ;
               ici c'est une approximation linéaire acceptable pour usage CAO.
        """
        if inp.tang_surface1 is None or inp.tang_surface2 is None:
            raise ValueError("2 surfaces de tangence requises")

        f1 = _nearest_face(inp.tang_surface1)
        f2 = _nearest_face(inp.tang_surface2)
        if f1 is None or f2 is None:
            raise ValueError("Les surfaces de tangence ne contiennent aucune face")

        spine_pts = _sample_wire(_to_wire(inp.guide1), inp.n_sections)
        half = inp.seg_length / 2.0

        sections: List[Part.Wire] = []
        for i, pt in enumerate(spine_pts):
            tang = _tangent_at_index(spine_pts, i)
            n1 = _surface_normal_at(f1, pt)
            n2 = _surface_normal_at(f2, pt)
            # Médiane des normales (dans le plan perpendiculaire à tang)
            median = (n1 + n2)
            if median.Length < 1e-9:
                median = _safe_normal(tang)
            # Projeter perpendiculairement à tang
            dot = median.dot(tang)
            seg_dir = (median - tang * dot)
            if seg_dir.Length < 1e-9:
                seg_dir = n1.cross(tang)
            if seg_dir.Length < 1e-9:
                continue
            seg_dir = seg_dir.normalize()
            p1 = pt - seg_dir * half
            p2 = pt + seg_dir * half
            sections.append(_segment_wire(p1, p2))

        return _loft_sections(sections, ruled=True)

    # ------------------------------------------------------------------
    # 3. PROFIL CERCLE
    # ------------------------------------------------------------------

    @staticmethod
    def _build_circle(inp: SweepInputs) -> Part.Shape:
        st = inp.circle_subtype

        if st == CircleSubType.THREE_GUIDES:
            return AdvSweepBuilder._circle_three_guides(inp)
        if st == CircleSubType.TWO_GUIDES_RADIUS:
            return AdvSweepBuilder._circle_two_guides_radius(inp)
        if st == CircleSubType.CENTER_RADIUS:
            return AdvSweepBuilder._circle_center_radius(inp)
        raise ValueError(f"Sous-type cercle inconnu : {st!r}")

    @staticmethod
    def _circle_three_guides(inp: SweepInputs) -> Part.Shape:
        """
        3 courbes guides → à chaque t, cercle circonscrit aux 3 points.
        """
        if inp.guide1 is None or inp.guide2 is None or inp.guide3 is None:
            raise ValueError("3 courbes guides requises pour Cercle + 3 guides")

        g1 = _sample_wire(_to_wire(inp.guide1), inp.n_sections)
        g2 = _sample_wire(_to_wire(inp.guide2), inp.n_sections)
        g3 = _sample_wire(_to_wire(inp.guide3), inp.n_sections)

        sections: List[Part.Wire] = []
        for p1, p2, p3 in zip(g1, g2, g3):
            try:
                center, radius, normal = _circumscribed_circle(p1, p2, p3)
                if radius < 1e-9 or radius > 1e6:
                    continue
                sections.append(_circle_wire_at(center, normal, radius))
            except ValueError:
                continue

        return _loft_sections(sections)

    @staticmethod
    def _circle_two_guides_radius(inp: SweepInputs) -> Part.Shape:
        """
        2 courbes guides + rayon imposé.
        Les 2 guides définissent une corde du cercle.
        Le centre est sur la médiatrice de cette corde, à distance calculée
        pour que le rayon imposé soit respecté.
        """
        if inp.guide1 is None or inp.guide2 is None:
            raise ValueError("Guide1 et Guide2 requis pour Cercle + 2 guides + rayon")
        if inp.radius <= 0:
            raise ValueError(f"Rayon invalide : {inp.radius}")

        g1 = _sample_wire(_to_wire(inp.guide1), inp.n_sections)
        g2 = _sample_wire(_to_wire(inp.guide2), inp.n_sections)
        R = inp.radius

        sections: List[Part.Wire] = []
        for i, (p1, p2) in enumerate(zip(g1, g2)):
            chord = (p2 - p1)
            chord_len = chord.Length
            half_chord = chord_len / 2.0

            if half_chord > R:
                # Corde plus grande que diamètre : impossible
                continue
            if chord_len < 1e-9:
                continue

            # Normale au plan de la section = tangente du guide1 au point i
            # (perpendiculaire à la direction d'avancement)
            if i < len(g1) - 1:
                spine_tang = (g1[i + 1] - g1[i])
            elif i > 0:
                spine_tang = (g1[i] - g1[i - 1])
            else:
                continue
            if spine_tang.Length < 1e-9:
                continue
            normal = spine_tang.normalize()

            # Médiatrice de la corde, perpendiculaire à chord et à normal
            chord_dir = chord.normalize()
            bis_dir = normal.cross(chord_dir)
            if bis_dir.Length < 1e-9:
                continue
            bis_dir = bis_dir.normalize()

            # Distance du milieu de la corde au centre
            mid = (p1 + p2) * 0.5
            dist = math.sqrt(max(0.0, R * R - half_chord * half_chord))
            # 2 solutions : on prend celle du côté du guide (dist positif)
            center = mid + bis_dir * dist

            try:
                sections.append(_circle_wire_at(center, normal, R))
            except ValueError:
                continue

        return _loft_sections(sections)

    @staticmethod
    def _circle_center_radius(inp: SweepInputs) -> Part.Shape:
        """
        Courbe centre + rayon.
        À chaque point de la courbe centre : cercle de rayon donné,
        plan perpendiculaire à la tangente de la courbe.
        """
        if inp.center_curve is None:
            raise ValueError("Courbe centre requise pour Cercle + Centre + Rayon")
        if inp.radius <= 0:
            raise ValueError(f"Rayon invalide : {inp.radius}")

        center_pts = _sample_wire(_to_wire(inp.center_curve), inp.n_sections)
        R = inp.radius

        sections: List[Part.Wire] = []
        for i, pt in enumerate(center_pts):
            tang = _tangent_at_index(center_pts, i)
            try:
                sections.append(_circle_wire_at(pt, tang, R))
            except ValueError:
                continue

        return _loft_sections(sections)
