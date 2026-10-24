# -*- coding: utf-8 -*-
"""Patch : surface B-spline ajustée sur des points, des courbes et une surface de départ."""
from __future__ import annotations

import sys
import uuid
from pathlib import Path

import numpy as np
import pytest

App = pytest.importorskip("FreeCAD")
Part = pytest.importorskip("Part")

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _as_paths import prefer_repo_modules  # noqa: E402

prefer_repo_modules(REPO_ROOT)

import PatchOps as PO  # noqa: E402
from advanced_surface_core import patch_fit as PF  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASPatch_%s" % uuid.uuid4().hex[:8])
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


def _report(obj):
    return next(d.data for d in load_diagnostics(obj).items if d.code == "AS_FIT_REPORT")


def _dome_points(count=1500, noise=0.03, seed=7):
    rng = np.random.default_rng(seed)
    xy = rng.uniform(-50, 50, (count, 2))
    z = 10 - 0.002 * (xy ** 2).sum(1) + rng.normal(0, noise, count)
    return np.column_stack([xy, z])


def _cloud(doc, pts, name="Cloud"):
    return _feat(doc, name, Part.Compound([Part.Vertex(V(*map(float, p))) for p in pts]))


# ------------------------------------------------------------------------- core
def test_plane_frame_and_parameters_of_tilted_points():
    pts = np.array([[x, y, 0.5 * x] for x in range(0, 10) for y in range(0, 6)], float)
    c, e1, e2, n = PF.plane_frame(pts)
    assert abs(np.dot(n, [0.5, 0.0, -1.0] / np.linalg.norm([0.5, 0.0, -1.0]))) == pytest.approx(1.0, abs=1e-9)
    uv, frame = PF.plane_parameters(pts)
    assert uv.min() == pytest.approx(0.0) and uv.max() == pytest.approx(1.0)
    flat = PF.plane_poles(5, 5, 3, 3, frame)
    assert flat.shape == (5, 5, 3) and np.allclose(flat[0, 0], frame[0])
    assert np.allclose(PF.plane_frame(np.array([[0.0, 0, 0], [1, 0, 0], [2, 0, 0]]))[3] @ [1, 0, 0], 0.0)           # collinear: still a plane


def test_the_patch_recovers_a_dome_and_a_big_stiffness_gives_the_mean_plane():
    pts = _dome_points()
    uv, _frame = PF.plane_parameters(pts)
    free, info = PF.fit_patch(pts, uv, 8, 8, 3, 3, 1.0)
    assert info["rms"] < 0.06 and info["max_deviation"] < 0.3
    flat, flat_info = PF.fit_patch(pts, uv, 8, 8, 3, 3, 1e6)
    assert flat_info["rms"] > 10 * info["rms"]                                       # stiff = almost planar
    assert np.ptp(flat[:, :, 2]) < 1.0 < np.ptp(free[:, :, 2])


def test_sparse_data_is_extrapolated_smoothly_and_the_start_surface_attracts_the_patch():
    pts = _dome_points()
    uv, _frame = PF.plane_parameters(pts)
    keep = np.random.default_rng(1).choice(len(pts), 40, replace=False)
    poles, info = PF.fit_patch(pts[keep], uv[keep], 8, 8, 3, 3, 1.0)
    everywhere = PF.design_matrix(uv, 8, 8, 3, 3) @ poles.reshape(64, 3)
    assert np.abs(everywhere - pts).max() < 4.0                                      # 40 points suffice for a 10 mm high dome
    x0 = PF.fit_patch(pts, uv, 8, 8, 3, 3, 1.0)[0]
    pulled, _ = PF.fit_patch(pts[keep][:8], uv[keep][:8], 8, 8, 3, 3, 1.0, x0, 50.0)
    free8, _ = PF.fit_patch(pts[keep][:8], uv[keep][:8], 8, 8, 3, 3, 1.0)
    assert np.abs(pulled - x0).max() < np.abs(free8 - x0).max()                      # the start surface keeps the missing area
    fixed = np.zeros((8, 8), bool)
    fixed[0] = fixed[-1] = fixed[:, 0] = fixed[:, -1] = True
    kept, _ = PF.fit_patch(pts, uv, 8, 8, 3, 3, 1.0, x0, 0.0, fixed)
    assert np.allclose(kept[0], x0[0]) and np.allclose(kept[:, -1], x0[:, -1])
    with pytest.raises(ValueError):
        PF.fit_patch(pts, uv, 4, 4, 3, 3, 1.0, x0, 0.0, np.ones((4, 4), bool))


# ------------------------------------------------------------------------- feature
def test_patch_from_a_point_cloud(doc):
    p = PO.make_patch_object(doc)
    p.Points = [(_cloud(doc, _dome_points(800)), [""])]
    p.SegmentsU = p.SegmentsV = 5
    doc.recompute()
    assert p.OperationSuccess, _codes(p)
    r = _report(p)
    assert r["poles"] == [8, 8] and r["rms"] < 0.1 and len(p.Shape.Faces) == 1
    face = p.Shape.Faces[0]
    u0, u1, v0, v1 = face.ParameterRange
    centre = face.valueAt(0.5 * (u0 + u1), 0.5 * (v0 + v1))
    assert 9.0 < centre.z < 10.5                                                      # the top of the dome
    p.Stiffness = 1e6
    doc.recompute()
    assert p.OperationSuccess and _report(p)["rms"] > 1.0


def test_patch_from_curves_and_trimming_to_a_closed_contour(doc):
    pts = [V(x, 0, 0) for x in (0, 20, 40, 60)]
    circle = _feat(doc, "Ring", Part.makeCircle(30.0, V(0, 0, 0)))
    arc_hump = _feat(doc, "Hump", Part.makeCircle(10.0, V(0, 0, 5)))
    p = PO.make_patch_object(doc)
    p.Curves = [(circle, ["Edge1"]), (arc_hump, ["Edge1"])]
    p.SegmentsU = p.SegmentsV = 4
    doc.recompute()
    assert p.OperationSuccess, _codes(p)
    untrimmed = p.Shape.Faces[0].Area
    p.AutoTrim = True
    doc.recompute()
    assert p.OperationSuccess and _report(p)["trimmed"] is True, _codes(p)
    trimmed = p.Shape.Faces[0]
    assert trimmed.isValid() and trimmed.Area == pytest.approx(3.14159 * 30.0 ** 2, rel=0.08) and trimmed.Area < untrimmed
    assert len(pts) == 4                                                              # (the unused list only documents the data)


def test_patch_with_a_start_surface_and_validation(doc):
    pts = _dome_points(600)
    start = _feat(doc, "Start", Part.makePlane(100, 100, V(-50, -50, 10), V(0, 0, 1)))
    p = PO.make_patch_object(doc)
    p.Points = [(_cloud(doc, pts), [""])]
    p.StartSurface = (start, ["Face1"])
    p.KeepEdges, p.Attraction = True, 5.0
    p.SegmentsU = p.SegmentsV = 4
    doc.recompute()
    assert p.OperationSuccess, _codes(p)
    assert _report(p)["start"] is True
    p.Stiffness = -1.0
    doc.recompute()
    assert not p.OperationSuccess and "AS_INPUT_INVALID" in _codes(p)
    q = PO.make_patch_object(doc, "Q")
    doc.recompute()
    assert not q.OperationSuccess and "AS_INPUT_MISSING" in _codes(q)
    r = PO.make_patch_object(doc, "R")
    r.Points = [(_cloud(doc, pts[:50], "Few"), [""])]
    r.KeepEdges = True                                                                # no start surface: ignored with a warning
    doc.recompute()
    assert r.OperationSuccess and "AS_OPTION_NOT_APPLIED" in _codes(r)
