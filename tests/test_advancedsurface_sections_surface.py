# -*- coding: utf-8 -*-
"""Surface par courbes (NX Through Curves) : continuités G0/G1/G2 aux sections extrêmes."""
from __future__ import annotations

import math
import sys
import uuid
from pathlib import Path

import pytest

App = pytest.importorskip("FreeCAD")
Part = pytest.importorskip("Part")

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _as_paths import prefer_repo_modules  # noqa: E402

prefer_repo_modules(REPO_ROOT)

import SectionsSurface as SS  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASSec_%s" % uuid.uuid4().hex[:8])
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def _feat(doc, name, shape):
    o = doc.addObject("Part::Feature", name)
    o.Shape = shape
    return o


def _codes(obj):
    return [d.code for d in load_diagnostics(obj).items]


def _arc(y, z, rise):
    return Part.Arc(V(0, y, z), V(5, y, z + rise), V(10, y, z)).toShape()


def _setup(doc):
    """Floor z = 0 (x, y in 0..10) ; sections at y = 10 (floor edge), 20 and 30, arched by 2, 3 and 1 mm."""
    floor = _feat(doc, "Floor", Part.Face(Part.makePolygon([V(0, 0, 0), V(10, 0, 0), V(10, 10, 0), V(0, 10, 0), V(0, 0, 0)])))
    sections = [_feat(doc, "S%d" % i, _arc(y, z, r)) for i, (y, z, r) in enumerate(((10, 0, 0.0001), (20, 4, 3), (30, 8, 1)))]
    s = SS.make_sections_surface_object(doc)
    s.Sections = [(o, [""]) for o in sections]
    return s, floor, sections


def test_g0_passes_through_every_section(doc):
    s, floor, sections = _setup(doc)
    doc.recompute()
    assert s.OperationSuccess, [d.message_fr for d in load_diagnostics(s).items]
    for o in sections:
        for t in (0.0, 0.3, 0.6, 1.0):
            e = o.Shape.Edges[0]
            p = e.valueAt(e.FirstParameter + t * (e.LastParameter - e.FirstParameter))
            assert s.Shape.distToShape(Part.Vertex(p))[0] < 0.05


def test_g1_leaves_the_first_section_tangent_to_the_floor(doc):
    s, floor, _sections = _setup(doc)
    s.FirstContinuity, s.FirstFace = "G1 (Tangence)", (floor, ["Face1"])
    doc.recompute()
    assert s.OperationSuccess, [d.message_fr for d in load_diagnostics(s).items]
    report = next(d.data for d in load_diagnostics(s).items if d.code == "AS_SECTIONS_REPORT")
    assert report["first"]["g1"] < 0.1
    face = s.Shape.Faces[0]
    surf = face.toNurbs().Faces[0].Surface
    u0, u1, v0, v1 = surf.bounds()
    bb = s.Shape.optimalBoundingBox()
    assert abs(bb.YMin - 10.0) < 0.05 and abs(bb.YMax - 30.0) < 0.05                          # between the real sections only
    # slope at the floor edge : the surface must leave horizontally
    p = V(5, 10.0, 0.0)
    u, v = surf.parameter(p)
    assert abs(surf.normal(u, v).z) > math.cos(math.radians(0.2))


def test_constraint_face_is_required_and_other_ends_stay_g0(doc):
    s, floor, _sections = _setup(doc)
    s.LastContinuity = "G1 (Tangence)"
    doc.recompute()
    assert not s.OperationSuccess and "AS_INPUT_MISSING" in _codes(s)
    s.LastContinuity = "G0 (Position)"
    s.Rebuild = "Manuel"
    doc.recompute()
    assert s.OperationSuccess and "AS_FIT_REPORT" in _codes(s)                       # the reconstruction is applied


def test_g2_reproduces_the_curvature_of_a_cylindrical_support(doc):
    cyl = _feat(doc, "Cy", Part.makeCylinder(20.0, 10.0, V(0, 0, -20.0), V(1, 0, 0)))
    fi = [i + 1 for i, f in enumerate(cyl.Shape.Faces) if type(f.Surface).__name__ == "Cylinder"][0]
    secs = [_feat(doc, "S%d" % i, Part.makeLine(V(0, y, z), V(10, y, z))) for i, (y, z) in enumerate(((0, 0), (8, -1.6), (16, -6.5)))]
    s = SS.make_sections_surface_object(doc)
    s.Sections = [(o, [""]) for o in secs]
    s.FirstContinuity, s.FirstFace = "G2 (Courbure)", (cyl, ["Face%d" % fi])
    doc.recompute()
    assert s.OperationSuccess, [d.message_fr for d in load_diagnostics(s).items]
    report = next(d.data for d in load_diagnostics(s).items if d.code == "AS_SECTIONS_REPORT")
    assert report["first"]["g1"] < 0.1 and report["first"]["g2"] < 1e-3
    surf = s.Shape.Faces[0].toNurbs().Faces[0].Surface                                 # independent check across the first section
    u, v = surf.parameter(V(5, 0, 0))
    kmax, kmin = surf.curvature(u, v, "Max"), surf.curvature(u, v, "Min")
    dmax, _ = surf.curvatureDirections(u, v)
    c2 = dmax.normalize().dot(V(0, 1, 0)) ** 2
    assert abs(abs(kmax * c2 + kmin * (1 - c2)) - 0.05) < 0.005                          # cylinder curvature 1/20


def _circles(doc, n=3, radii=(5.0, 4.0, 6.0), heights=(0.0, 10.0, 20.0)):
    return [_feat(doc, "Ci%d" % i, Part.makeCircle(r, V(0, 0, h))) for i, (r, h) in enumerate(zip(radii[:n], heights[:n]))]


def test_alignments_distance_and_angle_on_circles(doc):
    s = SS.make_sections_surface_object(doc)
    s.Sections = [(o, [""]) for o in _circles(doc)]
    s.Alignment = "Angle"
    s.Direction, s.Point1 = V(0, 0, 1), V(0, 0, 0)
    doc.recompute()
    assert s.OperationSuccess, [d.message_fr for d in load_diagnostics(s).items]
    assert abs(s.Shape.optimalBoundingBox().ZMax - 20.0) < 0.05
    s.Alignment = "Distance"                                                          # circles are not monotone along z? they lie in planes
    s.Direction = V(1, 0, 0)
    doc.recompute()
    assert s.OperationSuccess or "AS_INPUT_INVALID" in _codes(s)
    s.Alignment = "Courbe de spine"
    doc.recompute()
    assert not s.OperationSuccess and "AS_INPUT_MISSING" in _codes(s)                      # the spine curve is required


def test_solid_body_from_closed_planar_sections(doc):
    s = SS.make_sections_surface_object(doc)
    s.Sections = [(o, [""]) for o in _circles(doc)]
    s.BodyType = "Solide"
    doc.recompute()
    assert s.OperationSuccess, [d.message_fr for d in load_diagnostics(s).items]
    assert s.Shape.ShapeType == "Solid" and s.Shape.Volume > 0 and s.Shape.isValid()
    s.BodyType = "Surface"
    doc.recompute()
    assert s.Shape.ShapeType != "Solid"


def test_normal_to_end_sections_makes_the_ends_perpendicular(doc):
    s = SS.make_sections_surface_object(doc)
    s.Sections = [(o, [""]) for o in _circles(doc)]
    s.NormalToEnds = True
    doc.recompute()
    assert s.OperationSuccess, [d.message_fr for d in load_diagnostics(s).items]
    surf = s.Shape.Faces[0].toNurbs().Faces[0].Surface
    for ang in (0.0, 1.3, 3.0):
        p = V(5.0 * math.cos(ang), 5.0 * math.sin(ang), 0.0)
        u, v = surf.parameter(p)
        d = surf.getDN(u, v, 0, 1) if False else None
        n = surf.normal(u, v)
        assert abs(n.z) < 0.15                                                          # the surface leaves the circle along z


def test_single_patch_and_degree(doc):
    s = SS.make_sections_surface_object(doc)
    s.Sections = [(o, [""]) for o in _circles(doc)]
    s.PatchType = "Unique"
    doc.recompute()
    assert s.OperationSuccess
    surf = s.Shape.Faces[0].toNurbs().Faces[0].Surface
    assert surf.VDegree == 2                                                            # one patch through 3 sections
    s.PatchType, s.Degree = "Multiple", 2
    doc.recompute()
    assert s.OperationSuccess and s.Shape.Faces[0].toNurbs().Faces[0].Surface.VDegree <= 2


def test_tolerances_are_checked_and_validated(doc):
    s, floor, _sections = _setup(doc)
    doc.recompute()
    assert s.OperationSuccess and "AS_TOLERANCE_EXCEEDED" not in _codes(s)               # defaults : 0.01 mm
    s.TolG0 = 1e-9
    doc.recompute()
    assert s.OperationSuccess and "AS_TOLERANCE_EXCEEDED" in _codes(s)
    s.TolG0 = 0.0
    doc.recompute()
    assert not s.OperationSuccess and "AS_INPUT_INVALID" in _codes(s)


def test_alignment_by_points_starts_closed_sections_at_the_marks(doc):
    a = _feat(doc, "A", Part.makeCircle(5.0, V(0, 0, 0)))
    b = _feat(doc, "B", Part.makeCircle(5.0, V(0, 0, 10)))
    ma = _feat(doc, "MA", Part.Vertex(V(0, 5, 0)))                                      # mark on A at 90 degrees
    mb = _feat(doc, "MB", Part.Vertex(V(-5, 0, 10)))                                    # mark on B at 180 degrees
    s = SS.make_sections_surface_object(doc)
    s.Sections = [(a, [""]), (b, [""])]
    s.Alignment, s.AlignPoints = "Par points", [(ma, ["Vertex1"]), (mb, ["Vertex1"])]
    doc.recompute()
    assert s.OperationSuccess, [d.message_fr for d in load_diagnostics(s).items]
    surf = s.Shape.Faces[0].toNurbs().Faces[0].Surface
    u0, u1, v0, v1 = surf.bounds()
    if abs(surf.value(u0, v0).z - 0.0) > 1e-6 and abs(surf.value(u0, v1).z - 0.0) < 1e-6:
        v0, v1 = v1, v0
    pa, pb = surf.value(u0, v0), surf.value(u0, v1)
    assert (pa - V(0, 5, 0)).Length < 0.05 and (pb - V(-5, 0, 10)).Length < 0.05          # the iso-line joins the two marks
    s.AlignPoints = [(ma, ["Vertex1"])]
    doc.recompute()
    assert not s.OperationSuccess and "AS_INPUT_INVALID" in _codes(s)


def test_alignment_by_spine_does_not_twist_sections_with_different_start_points(doc):
    a = _feat(doc, "A", Part.makeCircle(5.0, V(0, 0, 0)))
    c = Part.makeCircle(5.0, V(0, 0, 10))
    c.rotate(V(0, 0, 10), V(0, 0, 1), 90.0)                                                # start point turned by 90 degrees
    b = _feat(doc, "B", c)
    spine = _feat(doc, "Sp", Part.makeLine(V(0, 0, -2), V(0, 0, 12)))
    s = SS.make_sections_surface_object(doc)
    s.Sections = [(a, [""]), (b, [""])]
    doc.recompute()
    plain = s.Shape.Faces[0].toNurbs().Faces[0].Surface
    u0, _u1, v0, v1 = plain.bounds()
    twisted = abs(math.atan2(plain.value(u0, v0).y, plain.value(u0, v0).x) - math.atan2(plain.value(u0, v1).y, plain.value(u0, v1).x)) > 0.5
    s.Alignment, s.SpineCurve = "Courbe de spine", (spine, ["Edge1"])
    doc.recompute()
    assert s.OperationSuccess, [d.message_fr for d in load_diagnostics(s).items]
    surf = s.Shape.Faces[0].toNurbs().Faces[0].Surface
    u0, _u1, v0, v1 = surf.bounds()
    p, q = surf.value(u0, v0), surf.value(u0, v1)
    assert twisted and abs(math.atan2(p.y, p.x) - math.atan2(q.y, q.x)) < 0.05             # the seam line is straight with the spine


def test_alignment_by_segments_matches_corners(doc):
    a = _feat(doc, "A", Part.makePolygon([V(0, 0, 0), V(10, 0, 0), V(10, 10, 0)]))
    b = _feat(doc, "B", Part.makePolygon([V(0, 0, 10), V(2, 0, 10), V(2, 10, 10)]))       # corner at 20 percent instead of 50
    s = SS.make_sections_surface_object(doc)
    s.Sections = [(a, [""]), (b, [""])]
    s.Alignment = "Par segments"
    doc.recompute()
    assert s.OperationSuccess, [d.message_fr for d in load_diagnostics(s).items]
    surf = s.Shape.Faces[0].toNurbs().Faces[0].Surface
    ua = surf.parameter(V(10, 0, 0))
    ub = surf.parameter(V(2, 0, 10))
    along = 0 if abs(ua[0] - ub[0]) < abs(ua[1] - ub[1]) else 1
    assert abs(ua[along] - ub[along]) < 0.02                                               # both corners on the same iso-line
    c = _feat(doc, "C", Part.makeLine(V(0, 0, 20), V(5, 0, 20)))
    s.Sections = [(a, [""]), (c, [""])]
    doc.recompute()
    assert not s.OperationSuccess and "AS_INPUT_INVALID" in _codes(s)


# ------------------------------------------------------------------------- Rhino styles and reconstruction
def _fit(s):
    return next(d.data for d in load_diagnostics(s).items if d.code == "AS_FIT_REPORT")


def test_manual_and_automatic_rebuild_set_the_pole_count_along_the_sections(doc):
    s, _floor, sections = _setup(doc)
    s.Rebuild, s.RebuildPoints = "Manuel", 9
    doc.recompute()
    assert s.OperationSuccess, _codes(s)
    surf = s.Shape.Faces[0].Surface
    assert _fit(s)["poles"] == [9] and surf.NbUPoles == 9 and _fit(s)["max_deviation"] < 0.1
    s.RebuildPoints = 6
    doc.recompute()
    assert s.Shape.Faces[0].Surface.NbUPoles == 6
    s.Rebuild, s.TolG0 = "Automatique", 0.05
    doc.recompute()
    assert s.OperationSuccess and 4 <= s.Shape.Faces[0].Surface.NbUPoles <= 12


def test_loose_construction_uses_the_section_poles_and_approaches_the_middle_section(doc):
    s, _floor, sections = _setup(doc)
    doc.recompute()
    exact = s.Shape.Faces[0].Area
    s.Construction = "Points de spline"
    s.Rebuild, s.RebuildPoints = "Manuel", 7
    doc.recompute()
    assert s.OperationSuccess, _codes(s)
    surf = s.Shape.Faces[0].Surface
    assert surf.NbUPoles == 7 and surf.NbVPoles == 3                                    # the poles of the three sections
    assert s.Shape.Faces[0].Area == pytest.approx(exact, rel=0.15) and s.Shape.Faces[0].Area < exact       # loose : pulled under the arches
    assert "AS_OPTION_NOT_APPLIED" not in _codes(s)


def test_straight_construction_is_degree_one_across_and_passes_through_every_section(doc):
    s, _floor, sections = _setup(doc)
    s.Construction = "Sections droites"
    doc.recompute()
    assert s.OperationSuccess, _codes(s)
    surf = s.Shape.Faces[0].Surface
    assert surf.VDegree == 1 and surf.NbVPoles == 3
    for o in sections:
        e = o.Shape.Edges[0]
        for t in (0.0, 0.5, 1.0):
            p = e.valueAt(e.FirstParameter + t * (e.LastParameter - e.FirstParameter))
            assert s.Shape.distToShape(Part.Vertex(p))[0] < 0.05


def test_simple_construction_uses_few_poles_and_conflicts_with_constraints_are_reported(doc):
    s, floor, _sections = _setup(doc)
    s.Construction = "Simple"
    doc.recompute()
    assert s.OperationSuccess, _codes(s)
    assert s.Shape.Faces[0].Surface.NbUPoles < 30
    s.FirstContinuity, s.FirstFace = "G1 (Tangence)", (floor, ["Face1"])
    doc.recompute()
    assert s.OperationSuccess and "AS_OPTION_NOT_APPLIED" in _codes(s)               # styles need free ends: G1 wins, with a warning
