# -*- coding: utf-8 -*-
"""Wireframe constructions: planes, lines, circles (pure geometry, numpy only).

Sub-types follow the GSD panels / ``CATGSMPlane*``, ``CATGSMLine*``, ``CATGSMCircle*``
sources (3 points, point + normal, equation, 2 lines, offset, mean of points,
angle to a plane; point-point, point-direction, angle, bisecting, normal;
center-radius, center-point, 3 points, 2 points + radius, center-axis, bitangent
+ radius, tritangent). The CGM builds them as ``CATBasicBody*`` bodies; here
they are plain value objects, converted to FreeCAD shapes by the feature layer.

Degenerate inputs raise ``AsInputError`` with a typed code, using the CGM
resolutions of ``Tolerance`` (coincident points, parallel directions).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

import numpy as np

from advanced_surface_core.diagnostic import AsInputError
from advanced_surface_core.tolerance import Tolerance, default_tolerance

__all__ = [
    "Plane", "Line", "Circle", "vec",
    "plane_from_3_points", "plane_from_point_normal", "plane_from_equation", "plane_from_2_lines",
    "plane_from_point_line", "plane_offset", "plane_angle", "plane_mean",
    "line_point_point", "line_point_direction", "line_angle", "line_bisecting", "line_normal_to_plane",
    "line_line_intersection",
    "circle_center_radius", "circle_center_point", "circle_3_points", "circle_2_points_radius",
    "circle_center_axis", "circle_bitangent_lines_radius", "circle_tritangent",
]


def _ax2_xdir(n: np.ndarray) -> np.ndarray:
    """X direction chosen by gp_Ax2(P, N) for a unit normal N (OpenCASCADE rule)."""
    nx, ny, nz = (float(c) for c in n)
    a, b, c = abs(nx), abs(ny), abs(nz)
    if b <= a and b <= c:
        x = (-nz, 0.0, nx) if a > c else (nz, 0.0, -nx)
    elif a <= b and a <= c:
        x = (0.0, -nz, ny) if b > c else (0.0, nz, -ny)
    else:
        x = (-ny, nx, 0.0) if a > b else (ny, -nx, 0.0)
    x = np.array(x)
    return x / np.linalg.norm(x)


def vec(p: Sequence[float]) -> np.ndarray:
    a = np.asarray(p, float)
    if a.shape != (3,):
        raise ValueError("expected a 3-vector")
    return a


def _unit(v: np.ndarray, tol: Tolerance, what: str) -> np.ndarray:
    n = float(np.linalg.norm(v))
    if n <= tol.resolution_length:
        raise AsInputError("AS_INPUT_INVALID", "%s : vecteur de longueur nulle." % what,
                           location="Wireframe", data={"what": what})
    return v / n


def _invalid(msg: str, **data) -> AsInputError:
    return AsInputError("AS_INPUT_INVALID", msg, location="Wireframe", data=data)


# ----------------------------------------------------------------------- objects
@dataclass(frozen=True)
class Plane:
    origin: np.ndarray
    normal: np.ndarray            # unit

    def signed_distance(self, p) -> float:
        return float(np.dot(vec(p) - self.origin, self.normal))

    def project(self, p) -> np.ndarray:
        p = vec(p)
        return p - self.signed_distance(p) * self.normal

    def contains(self, p, tol: Tolerance | None = None) -> bool:
        return abs(self.signed_distance(p)) <= (tol or default_tolerance()).resolution_length

    def basis(self) -> tuple[np.ndarray, np.ndarray]:
        """Orthonormal (u, v) spanning the plane, right-handed with the normal.

        ``u`` follows OpenCASCADE's gp_Ax2 default X direction, so a circle or a plane built
        here has the same angle origin as the same object created in FreeCAD (normal +Z -> u = +X).
        """
        u = _ax2_xdir(self.normal)
        return u, np.cross(self.normal, u)

    @property
    def equation(self) -> tuple[float, float, float, float]:
        """(a, b, c, d) with a x + b y + c z + d = 0 and |(a, b, c)| = 1."""
        a, b, c = self.normal
        return float(a), float(b), float(c), float(-np.dot(self.normal, self.origin))


@dataclass(frozen=True)
class Line:
    origin: np.ndarray
    direction: np.ndarray         # unit

    def point_at(self, t: float) -> np.ndarray:
        return self.origin + t * self.direction

    def parameter_of(self, p) -> float:
        return float(np.dot(vec(p) - self.origin, self.direction))

    def project(self, p) -> np.ndarray:
        return self.point_at(self.parameter_of(p))

    def distance(self, p) -> float:
        return float(np.linalg.norm(vec(p) - self.project(p)))


@dataclass(frozen=True)
class Circle:
    center: np.ndarray
    normal: np.ndarray            # unit
    radius: float
    xdir: np.ndarray              # unit, in the circle plane (angle 0)

    def point_at(self, angle: float) -> np.ndarray:
        ydir = np.cross(self.normal, self.xdir)
        return self.center + self.radius * (math.cos(angle) * self.xdir + math.sin(angle) * ydir)

    def angle_of(self, p) -> float:
        d = vec(p) - self.center
        return math.atan2(float(np.dot(d, np.cross(self.normal, self.xdir))), float(np.dot(d, self.xdir)))

    @property
    def plane(self) -> Plane:
        return Plane(self.center, self.normal)


# ----------------------------------------------------------------------- planes
def plane_from_point_normal(point, normal, tol: Tolerance | None = None) -> Plane:
    tol = tol or default_tolerance()
    return Plane(vec(point), _unit(vec(normal), tol, "normale du plan"))


def plane_from_3_points(a, b, c, tol: Tolerance | None = None) -> Plane:
    tol = tol or default_tolerance()
    a, b, c = vec(a), vec(b), vec(c)
    n = np.cross(b - a, c - a)
    # area-based test: |n| = 2 * triangle area; "collinear" when the height is below the resolution
    longest = max(np.linalg.norm(b - a), np.linalg.norm(c - a), np.linalg.norm(c - b))
    if longest <= tol.resolution_length or np.linalg.norm(n) / longest <= tol.resolution_length:
        raise _invalid("Les trois points sont alignés ou confondus : plan indéterminé.")
    return Plane(a, n / np.linalg.norm(n))


def plane_from_equation(a: float, b: float, c: float, d: float, tol: Tolerance | None = None) -> Plane:
    tol = tol or default_tolerance()
    n = np.array([a, b, c], float)
    nn = float(np.linalg.norm(n))
    if nn <= tol.eps_length:
        raise _invalid("Équation de plan dégénérée (a = b = c = 0).")
    return Plane(-d / nn * (n / nn), n / nn)


def plane_from_2_lines(l1: Line, l2: Line, tol: Tolerance | None = None) -> Plane:
    """Plane containing two coplanar lines (intersecting, or parallel and distinct)."""
    tol = tol or default_tolerance()
    n = np.cross(l1.direction, l2.direction)
    if np.linalg.norm(n) > np.sin(tol.resolution_angle):          # not parallel
        gap = abs(float(np.dot(l2.origin - l1.origin, n / np.linalg.norm(n))))
        if gap > tol.resolution_length:
            raise _invalid("Les deux droites ne sont pas coplanaires (distance %g)." % gap)
        return Plane(l1.origin, n / np.linalg.norm(n))
    w = l2.origin - l1.origin
    w_perp = w - float(np.dot(w, l1.direction)) * l1.direction
    if np.linalg.norm(w_perp) <= tol.resolution_length:
        raise _invalid("Les deux droites sont confondues : plan indéterminé.")
    n = np.cross(l1.direction, w_perp)
    return Plane(l1.origin, n / np.linalg.norm(n))


def plane_from_point_line(point, line: Line, tol: Tolerance | None = None) -> Plane:
    tol = tol or default_tolerance()
    p = vec(point)
    w = p - line.origin
    w_perp = w - float(np.dot(w, line.direction)) * line.direction
    if np.linalg.norm(w_perp) <= tol.resolution_length:
        raise _invalid("Le point est sur la droite : plan indéterminé.")
    n = np.cross(line.direction, w_perp)
    return Plane(line.origin, n / np.linalg.norm(n))


def plane_offset(plane: Plane, distance: float) -> Plane:
    return Plane(plane.origin + distance * plane.normal, plane.normal)


def plane_angle(plane: Plane, axis: Line, angle_deg: float, tol: Tolerance | None = None) -> Plane:
    """Plane obtained by rotating ``plane`` by ``angle_deg`` about ``axis`` (a line lying in it)."""
    tol = tol or default_tolerance()
    if abs(float(np.dot(plane.normal, axis.direction))) > math.sin(tol.resolution_angle) \
            or not plane.contains(axis.origin, tol):
        raise _invalid("L'axe de rotation n'est pas contenu dans le plan de référence.")
    ang = math.radians(angle_deg)
    k = axis.direction
    n = plane.normal
    rotated = n * math.cos(ang) + np.cross(k, n) * math.sin(ang) + k * float(np.dot(k, n)) * (1 - math.cos(ang))
    return Plane(axis.origin, rotated / np.linalg.norm(rotated))


def plane_mean(points: Sequence[Sequence[float]], tol: Tolerance | None = None) -> tuple[Plane, float]:
    """Least-squares plane through ``points`` (>= 3) and the RMS distance to it."""
    tol = tol or default_tolerance()
    P = np.asarray(points, float)
    if P.ndim != 2 or P.shape[1] != 3 or len(P) < 3:
        raise _invalid("Au moins 3 points sont nécessaires pour un plan moyen.")
    c = P.mean(axis=0)
    _u, s, vt = np.linalg.svd(P - c)
    if s[1] <= tol.resolution_length:                              # all points on a line
        raise _invalid("Les points sont alignés : plan moyen indéterminé.")
    n = vt[-1]
    rms = float(np.sqrt(np.mean(((P - c) @ n) ** 2)))
    return Plane(c, n / np.linalg.norm(n)), rms


# ----------------------------------------------------------------------- lines
def line_point_point(a, b, tol: Tolerance | None = None) -> Line:
    tol = tol or default_tolerance()
    a, b = vec(a), vec(b)
    if np.linalg.norm(b - a) <= tol.resolution_length:
        raise _invalid("Les deux points sont confondus : droite indéterminée.")
    return Line(a, (b - a) / np.linalg.norm(b - a))


def line_point_direction(point, direction, tol: Tolerance | None = None) -> Line:
    tol = tol or default_tolerance()
    return Line(vec(point), _unit(vec(direction), tol, "direction"))


def line_angle(reference: Line, point, angle_deg: float, plane_normal=None,
               tol: Tolerance | None = None) -> Line:
    """Line through ``point`` making ``angle_deg`` with ``reference``, measured in the plane
    of normal ``plane_normal`` (default: the plane containing the reference and the point)."""
    tol = tol or default_tolerance()
    p = vec(point)
    if plane_normal is None:
        n = plane_from_point_line(p, reference, tol).normal
    else:
        n = _unit(vec(plane_normal), tol, "normale du plan de mesure")
    d = reference.direction - float(np.dot(reference.direction, n)) * n
    if np.linalg.norm(d) <= math.sin(tol.resolution_angle):
        raise _invalid("La droite de référence est perpendiculaire au plan de mesure.")
    d = d / np.linalg.norm(d)
    ang = math.radians(angle_deg)
    rot = d * math.cos(ang) + np.cross(n, d) * math.sin(ang)
    return Line(p, rot / np.linalg.norm(rot))


def line_bisecting(l1: Line, l2: Line, which: int = 0, tol: Tolerance | None = None) -> Line:
    """One of the two bisectors of two intersecting lines (``which`` = 0: acute side, 1: the other)."""
    tol = tol or default_tolerance()
    p = line_line_intersection(l1, l2, tol)
    if p is None:
        raise _invalid("Les droites sont parallèles ou non sécantes : bissectrice indéterminée.")
    d1, d2 = l1.direction, l2.direction
    if float(np.dot(d1, d2)) < 0.0:
        d2 = -d2
    bis = d1 + d2 if which == 0 else d1 - d2
    return Line(p, bis / np.linalg.norm(bis))


def line_normal_to_plane(plane: Plane, point) -> Line:
    return Line(vec(point), plane.normal)


def line_line_intersection(l1: Line, l2: Line, tol: Tolerance | None = None) -> np.ndarray | None:
    """Intersection point of two coplanar non-parallel lines, else None."""
    tol = tol or default_tolerance()
    n = np.cross(l1.direction, l2.direction)
    nn = float(np.linalg.norm(n))
    if nn <= math.sin(tol.resolution_angle):
        return None
    w = l2.origin - l1.origin
    if abs(float(np.dot(w, n / nn))) > tol.resolution_length:
        return None                                                # skew lines
    t = float(np.dot(np.cross(w, l2.direction), n) / (nn * nn))
    return l1.point_at(t)


# ----------------------------------------------------------------------- circles
def _xdir_for(normal: np.ndarray, hint: np.ndarray | None = None) -> np.ndarray:
    if hint is not None:
        h = hint - float(np.dot(hint, normal)) * normal
        if np.linalg.norm(h) > 1e-12:
            return h / np.linalg.norm(h)
    return Plane(np.zeros(3), normal).basis()[0]


def circle_center_radius(center, normal, radius: float, tol: Tolerance | None = None) -> Circle:
    tol = tol or default_tolerance()
    if radius <= tol.resolution_length:
        raise _invalid("Rayon inférieur à la résolution (%g mm)." % tol.resolution_length, radius=radius)
    n = _unit(vec(normal), tol, "normale du cercle")
    return Circle(vec(center), n, float(radius), _xdir_for(n))


def circle_center_point(center, point, normal, tol: Tolerance | None = None) -> Circle:
    tol = tol or default_tolerance()
    c, p = vec(center), vec(point)
    n = _unit(vec(normal), tol, "normale du cercle")
    d = p - c
    r = float(np.linalg.norm(d - float(np.dot(d, n)) * n))
    if r <= tol.resolution_length:
        raise _invalid("Le point est sur l'axe du cercle (rayon nul).")
    return Circle(c, n, r, _xdir_for(n, d))


def circle_3_points(a, b, c, tol: Tolerance | None = None) -> Circle:
    tol = tol or default_tolerance()
    plane = plane_from_3_points(a, b, c, tol)                     # raises when aligned
    a, b, c = vec(a), vec(b), vec(c)
    ca, cb = a - c, b - c
    w = np.cross(ca, cb)
    centre = c + np.cross(float(np.dot(ca, ca)) * cb - float(np.dot(cb, cb)) * ca, w) / (2.0 * float(np.dot(w, w)))
    return Circle(centre, plane.normal, float(np.linalg.norm(a - centre)), _xdir_for(plane.normal, a - centre))


def circle_2_points_radius(p1, p2, radius: float, normal, side: int = 1,
                           tol: Tolerance | None = None) -> Circle:
    """Circle of given radius through two points, in the plane of normal ``normal``.

    ``side`` = +1 / -1 chooses between the two solutions (center on the left / right of p1 -> p2).
    """
    tol = tol or default_tolerance()
    a, b = vec(p1), vec(p2)
    n = _unit(vec(normal), tol, "normale du cercle")
    chord = b - a
    chord = chord - float(np.dot(chord, n)) * n                    # work in the plane
    half = float(np.linalg.norm(chord)) / 2.0
    if half <= tol.resolution_length:
        raise _invalid("Les deux points sont confondus dans le plan du cercle.")
    if radius < half - tol.resolution_length:
        raise _invalid("Rayon trop petit : il faut au moins %g mm." % half, radius=radius, minimum=half)
    h = math.sqrt(max(radius * radius - half * half, 0.0))
    mid = a + (b - a) / 2.0
    left = np.cross(n, chord / np.linalg.norm(chord))
    centre = mid + (1 if side >= 0 else -1) * h * left
    return Circle(centre, n, float(radius), _xdir_for(n, a - centre))


def circle_center_axis(center_hint_point, axis: Line, tol: Tolerance | None = None) -> Circle:
    """Circle around ``axis`` passing through the given point (center = its projection on the axis)."""
    tol = tol or default_tolerance()
    p = vec(center_hint_point)
    centre = axis.project(p)
    r = float(np.linalg.norm(p - centre))
    if r <= tol.resolution_length:
        raise _invalid("Le point est sur l'axe : rayon nul.")
    return Circle(centre, axis.direction, r, _xdir_for(axis.direction, p - centre))


def circle_bitangent_lines_radius(l1: Line, l2: Line, radius: float,
                                  tol: Tolerance | None = None) -> list[Circle]:
    """All circles of the given radius tangent to two coplanar lines.

    Crossing lines: 4 solutions. Parallel lines: a solution exists only when the gap is
    2 * radius (within the resolution); the centres then lie on a whole line, and the one
    facing ``l1.origin`` is returned. Otherwise ``AsInputError``.
    """
    tol = tol or default_tolerance()
    plane = plane_from_2_lines(l1, l2, tol)
    n = plane.normal
    in1 = np.cross(n, l1.direction)                               # unit normals to each line, in the plane
    in2 = np.cross(n, l2.direction)
    out: list[Circle] = []
    seen: list[np.ndarray] = []
    for s1 in (1.0, -1.0):
        for s2 in (1.0, -1.0):
            # centre c satisfies (c - o1).in1 = s1*r and (c - o2).in2 = s2*r
            A = np.array([in1, in2, n])
            rhs = np.array([float(np.dot(l1.origin, in1)) + s1 * radius,
                            float(np.dot(l2.origin, in2)) + s2 * radius,
                            float(np.dot(l1.origin, n))])
            if abs(np.linalg.det(A)) <= math.sin(tol.resolution_angle):
                continue                                           # parallel lines: no unique centre
            c = np.linalg.solve(A, rhs)
            if not any(np.linalg.norm(c - s) <= tol.resolution_length for s in seen):
                seen.append(c)
                out.append(Circle(c, n, float(radius), _xdir_for(n, l1.origin - c)))
    if not out:
        # parallel lines: centre line half-way, only if the gap is exactly 2r (within resolution)
        gap = l1.distance(l2.origin)
        if abs(gap - 2 * radius) <= tol.resolution_length:
            mid = l1.origin + (l2.project(l1.origin) - l1.origin) / 2.0
            out.append(Circle(mid, n, float(radius), _xdir_for(n, l1.direction)))
    if not out:
        raise _invalid("Aucun cercle de rayon %g tangent aux deux droites." % radius, radius=radius)
    return out


def circle_tritangent(l1: Line, l2: Line, l3: Line, tol: Tolerance | None = None) -> list[Circle]:
    """Circles tangent to three coplanar lines forming a triangle: incircle + 3 excircles."""
    tol = tol or default_tolerance()
    p12 = line_line_intersection(l1, l2, tol)
    p23 = line_line_intersection(l2, l3, tol)
    p31 = line_line_intersection(l3, l1, tol)
    if p12 is None or p23 is None or p31 is None:
        raise _invalid("Trois droites sécantes deux à deux sont nécessaires (pas de parallèles).")
    plane = plane_from_3_points(p12, p23, p31, tol)               # also rejects concurrent lines
    # vertices: A = p23 opposite side a = |p31 - p12| ... standard incenter / excenters
    A, B, C = p23, p31, p12                                       # A opposite l2? use side lengths
    a = float(np.linalg.norm(B - C))
    b = float(np.linalg.norm(C - A))
    c = float(np.linalg.norm(A - B))
    area = 0.5 * float(np.linalg.norm(np.cross(B - A, C - A)))
    out = []
    for wa, wb, wc in ((a, b, c), (-a, b, c), (a, -b, c), (a, b, -c)):
        denom = wa + wb + wc                                       # incircle, then the 3 excircles
        centre = (wa * A + wb * B + wc * C) / denom
        r = 2.0 * area / abs(denom)
        out.append(Circle(centre, plane.normal, r, _xdir_for(plane.normal, A - centre)))
    return out
