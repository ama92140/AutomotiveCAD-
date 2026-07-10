# -*- coding: utf-8 -*-
"""Mesures géométriques simples sur des sections FreeCAD/OpenCascade."""
from __future__ import annotations

import math
from dataclasses import dataclass, asdict
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import FreeCAD as App
import Part


@dataclass
class SectionMetrics:
    edge_count: int = 0
    vertex_count: int = 0
    sample_count: int = 0
    length: float = 0.0
    bbox_x: float = 0.0
    bbox_y: float = 0.0
    bbox_z: float = 0.0
    bbox_diag: float = 0.0
    center_x: float = 0.0
    center_y: float = 0.0
    center_z: float = 0.0
    area_xy_approx: Optional[float] = None
    area_yz_approx: Optional[float] = None
    area_xz_approx: Optional[float] = None

    def to_dict(self) -> Dict[str, float]:
        return asdict(self)


def _safe_length(edge) -> float:
    try:
        return float(edge.Length)
    except Exception:
        return 0.0


def discretize_edge(edge, number: int) -> List[App.Vector]:
    """Discrétise une arête avec fallback compatible FreeCAD."""
    n = max(int(number), 2)
    try:
        return list(edge.discretize(Number=n))
    except Exception:
        try:
            return list(edge.discretize(n))
        except Exception:
            verts = getattr(edge, "Vertexes", [])
            pts = []
            for v in verts:
                try:
                    pts.append(v.Point)
                except Exception:
                    pass
            return pts


def sample_shape_points(shape: Part.Shape, total_samples: int = 600) -> List[App.Vector]:
    """
    Échantillonne une section en nuage de points.

    total_samples est réparti sur les arêtes selon leur longueur.
    """
    edges = list(getattr(shape, "Edges", []) or [])
    if not edges:
        pts = []
        for v in getattr(shape, "Vertexes", []) or []:
            try:
                pts.append(v.Point)
            except Exception:
                pass
        return pts

    lengths = [_safe_length(e) for e in edges]
    total_len = sum(lengths)
    points: List[App.Vector] = []

    if total_len <= 1e-9:
        per_edge = max(2, int(total_samples / max(len(edges), 1)))
        for e in edges:
            points.extend(discretize_edge(e, per_edge))
    else:
        for e, l in zip(edges, lengths):
            n = max(3, int(total_samples * (l / total_len)))
            points.extend(discretize_edge(e, n))

    return points


def _bbox_dims(shape: Part.Shape) -> Tuple[float, float, float, float, float, float, float]:
    try:
        bb = shape.BoundBox
        dx = float(bb.XLength)
        dy = float(bb.YLength)
        dz = float(bb.ZLength)
        diag = math.sqrt(dx * dx + dy * dy + dz * dz)
        return dx, dy, dz, diag, float(bb.Center.x), float(bb.Center.y), float(bb.Center.z)
    except Exception:
        return 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0


def polygon_area_2d(points: Sequence[App.Vector], plane: str) -> Optional[float]:
    """
    Aire polygonale approximative si les points sont à peu près ordonnés.

    plane : 'XY', 'YZ' ou 'XZ'. Cette mesure est indicative seulement pour MVP.
    """
    if points is None or len(points) < 3:
        return None
    plane = plane.upper()

    coords = []
    for p in points:
        if plane == "XY":
            coords.append((float(p.x), float(p.y)))
        elif plane == "YZ":
            coords.append((float(p.y), float(p.z)))
        elif plane == "XZ":
            coords.append((float(p.x), float(p.z)))
        else:
            return None

    # Si la courbe est très ouverte, l'aire n'est pas vraiment pertinente.
    first = App.Vector(points[0])
    last = App.Vector(points[-1])
    bb_span = max((max(c[0] for c in coords) - min(c[0] for c in coords)),
                  (max(c[1] for c in coords) - min(c[1] for c in coords)),
                  1.0)
    if (last - first).Length > 0.02 * bb_span:
        return None

    area = 0.0
    for i in range(len(coords)):
        x1, y1 = coords[i]
        x2, y2 = coords[(i + 1) % len(coords)]
        area += x1 * y2 - x2 * y1
    return abs(area) * 0.5


def compute_section_metrics(shape: Part.Shape, total_samples: int = 600) -> SectionMetrics:
    pts = sample_shape_points(shape, total_samples=total_samples)
    edges = list(getattr(shape, "Edges", []) or [])
    vertices = list(getattr(shape, "Vertexes", []) or [])
    dx, dy, dz, diag, cx, cy, cz = _bbox_dims(shape)

    length = 0.0
    for e in edges:
        length += _safe_length(e)

    return SectionMetrics(
        edge_count=len(edges),
        vertex_count=len(vertices),
        sample_count=len(pts),
        length=float(length),
        bbox_x=dx,
        bbox_y=dy,
        bbox_z=dz,
        bbox_diag=diag,
        center_x=cx,
        center_y=cy,
        center_z=cz,
        area_xy_approx=polygon_area_2d(pts, "XY"),
        area_yz_approx=polygon_area_2d(pts, "YZ"),
        area_xz_approx=polygon_area_2d(pts, "XZ"),
    )


def nearest_distance(point: App.Vector, candidates: Sequence[App.Vector]) -> float:
    best = None
    for q in candidates:
        d = (point - q).Length
        if best is None or d < best:
            best = d
    return float(best or 0.0)


def point_cloud_distances(
    points_a: Sequence[App.Vector],
    points_b: Sequence[App.Vector],
) -> Dict[str, float]:
    """
    Distances nearest-neighbor symétriques entre deux sections.

    Donne une approximation utile pour un benchmark rapide :
      - mean : écart moyen
      - rms : écart quadratique moyen
      - max : Hausdorff approximatif
    """
    if not points_a or not points_b:
        return {
            "a_to_b_mean": 0.0,
            "b_to_a_mean": 0.0,
            "mean": 0.0,
            "rms": 0.0,
            "max": 0.0,
        }

    dab = [nearest_distance(p, points_b) for p in points_a]
    dba = [nearest_distance(p, points_a) for p in points_b]
    all_d = dab + dba
    mean = sum(all_d) / max(len(all_d), 1)
    rms = math.sqrt(sum(d * d for d in all_d) / max(len(all_d), 1))
    return {
        "a_to_b_mean": sum(dab) / max(len(dab), 1),
        "b_to_a_mean": sum(dba) / max(len(dba), 1),
        "mean": mean,
        "rms": rms,
        "max": max(all_d) if all_d else 0.0,
    }
