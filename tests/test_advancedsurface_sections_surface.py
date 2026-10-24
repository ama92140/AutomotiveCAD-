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
    s.PreserveShape = True
    doc.recompute()
    assert s.OperationSuccess and "AS_OPTION_NOT_APPLIED" in _codes(s)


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
