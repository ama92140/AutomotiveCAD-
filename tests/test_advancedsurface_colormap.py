# -*- coding: utf-8 -*-
"""Cartes de couleur : courbure en fausses couleurs et zébra / environnement (calcul, maillage d'affichage, scène Coin3D)."""
from __future__ import annotations

import math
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

import AnalysisOps as AO  # noqa: E402
import ColorMapView as CMV  # noqa: E402
import ZebraAnalysis as ZA  # noqa: E402
from advanced_surface_core import colormap as CM  # noqa: E402
from advanced_surface_core.persist import load_diagnostics  # noqa: E402

V = App.Vector


@pytest.fixture
def doc():
    doc = App.newDocument("ASCol_%s" % uuid.uuid4().hex[:8])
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


def _report(obj, code):
    return next(d.data for d in load_diagnostics(obj).items if d.code == code)


def _sphere_face(radius=10.0):
    return [f for f in Part.makeSphere(radius).Faces if type(f.Surface).__name__ == "Sphere"][0]


# ------------------------------------------------------------------------- numerical core
def test_curvature_scalar_modes_on_a_sphere_of_radius_ten():
    k = np.full(5, 0.1)
    assert CM.curvature_scalar(k, k, "Gaussienne") == pytest.approx(0.01)
    assert CM.curvature_scalar(k, k, "Moyenne") == pytest.approx(0.1)
    assert CM.curvature_scalar(k, k, "Courbure maximale") == pytest.approx(0.1)
    assert CM.curvature_scalar(k, k, "Rayon minimal") == pytest.approx(10.0)
    assert CM.curvature_scalar(k, k, "Rayon maximal") == pytest.approx(10.0)


def test_cylinder_has_a_finite_minimal_radius_and_an_infinite_maximal_radius():
    kmax, kmin = np.array([0.2]), np.array([0.0])
    assert CM.curvature_scalar(kmax, kmin, "Rayon minimal")[0] == pytest.approx(5.0)
    assert CM.curvature_scalar(kmax, kmin, "Rayon maximal")[0] >= 0.5 * CM.BIG_RADIUS
    assert CM.curvature_scalar(kmax, kmin, "Gaussienne")[0] == 0.0
    nan = CM.curvature_scalar(np.array([np.nan]), np.array([np.nan]), "Rayon minimal")
    assert np.isnan(nan[0])                                                         # undefined stays undefined


def test_auto_range_is_symmetric_for_the_signed_mode_and_ordered_for_radii():
    v = np.linspace(-0.02, 0.01, 200)
    blue, red = CM.auto_range(v, "Gaussienne")
    assert blue == pytest.approx(-red) and red > 0
    radii = np.linspace(2.0, 50.0, 200)
    b, r = CM.auto_range(radii, "Rayon minimal")
    assert r < b                                                                    # the smallest radius is the red end
    b, r = CM.auto_range(radii, "Rayon maximal")
    assert b < r
    assert CM.auto_range(np.array([np.nan]), "Gaussienne") == (-1.0, 1.0)


def test_ramp_colours_the_ends_and_the_middle_and_greys_undefined_values():
    rgb = CM.ramp([-1.0, 0.0, 1.0, np.nan, 5.0], -1.0, 1.0)
    assert tuple(rgb[0]) == (0.0, 0.0, 1.0) and tuple(rgb[1]) == (0.0, 1.0, 0.0) and tuple(rgb[2]) == (1.0, 0.0, 0.0)
    assert tuple(rgb[3]) == (0.5, 0.5, 0.5) and tuple(rgb[4]) == (1.0, 0.0, 0.0)  # clamped beyond the red end
    reverse = CM.ramp([2.0, 10.0], 10.0, 2.0)                                       # blue = 10, red = 2
    assert tuple(reverse[0]) == (1.0, 0.0, 0.0) and tuple(reverse[1]) == (0.0, 0.0, 1.0)
    assert CM.out_of_range_fraction([0.0, 2.0, 3.0, 0.5], 0.0, 1.0) == pytest.approx(0.5)


def test_zebra_phase_of_a_flat_face_seen_head_on_is_zero_and_changes_with_the_tilt():
    flat = np.array([[0.0, 0.0, 1.0]])
    assert CM.zebra_phase(flat, (0, 0, -1), (0, 1, 0), 4.0)[0] == pytest.approx(0.0, abs=1e-9)
    tilt = math.radians(5.0)
    tilted = np.array([[math.sin(tilt), 0.0, math.cos(tilt)]])
    # the reflected ray turns by twice the tilt: 10 degrees, i.e. 2.5 stripes of 4 degrees
    assert abs(CM.zebra_phase(tilted, (0, 0, -1), (0, 1, 0), 4.0)[0]) == pytest.approx(2.5, abs=1e-6)


def test_stripe_sphere_map_has_both_colours_a_grey_corner_and_the_requested_orientation():
    img = CM.stripe_sphere_map(128, 0.0, 10.0, 0.5)
    assert img.shape == (128, 128) and img.dtype == np.uint8
    assert img[0, 0] == 128 and img[-1, -1] == 128                                  # outside the disc
    inside = img[(np.hypot(*np.meshgrid(np.linspace(-1, 1, 128), np.linspace(-1, 1, 128))) < 0.9)]
    assert (inside < 40).any() and (inside > 215).any()
    centre = img[64]                                                                # vertical stripes: the value varies along x
    assert len(set(centre[40:90].tolist())) > 1
    horizontal = CM.stripe_sphere_map(128, 90.0, 10.0, 0.5)                        # stripes turned by 90 degrees
    assert not np.array_equal(img, horizontal)


def test_inventor_texture_text_describes_the_image():
    text = CM.inventor_texture(np.arange(12, dtype=np.uint8).reshape(3, 4))
    assert "Texture2 { image 4 3 1 " in text and "0x0b" in text
    rgb = CM.inventor_texture(np.zeros((2, 2, 3), np.uint8) + 255)
    assert "image 2 2 3 0xffffff" in rgb


# ------------------------------------------------------------------------- display mesh
def test_sampling_a_sphere_gives_unit_outward_normals_and_the_exact_curvature():
    face = _sphere_face()
    sample = CMV.sample_faces([face], 0.05, True)
    p, n = sample["points"], sample["normals"]
    assert np.allclose(np.linalg.norm(n, axis=1), 1.0, atol=1e-6)
    assert np.mean(np.sum(p * n, axis=1) / np.linalg.norm(p, axis=1)) == pytest.approx(1.0, abs=1e-3) \
        or np.mean(np.sum(p * n, axis=1) / np.linalg.norm(p, axis=1)) == pytest.approx(-1.0, abs=1e-3)
    ok = np.isfinite(sample["kmax"])
    assert ok.mean() > 0.9 and np.allclose(np.abs(sample["kmax"][ok]), 0.1, atol=1e-6)
    assert sample["tris"].max() < len(p) and sample["tris"].shape[1] == 3


def test_sampling_is_cached_for_the_same_faces():
    face = _sphere_face()
    first = CMV.sample_faces([face], 0.05, True)
    assert CMV.sample_faces([face], 0.05, True) is first


def test_coin_scenes_are_built_for_colours_and_for_environment_maps():
    coin = pytest.importorskip("pivy.coin")
    sample = CMV.sample_faces([_sphere_face()], 0.1, True)
    colours = CMV.scene_with_colors(sample, CM.ramp(CM.curvature_scalar(sample["kmax"], sample["kmin"], "Gaussienne"), -0.01, 0.01))
    assert isinstance(colours, coin.SoSeparator) and colours.getNumChildren() >= 6
    env = CMV.scene_with_environment(sample, CM.stripe_sphere_map(512))                # the size used on screen
    kinds = [type(env.getChild(i)).__name__ for i in range(env.getNumChildren())]
    assert "SoTexture2" in kinds and "SoTextureCoordinateEnvironment" in kinds and kinds[-1] == "SoIndexedFaceSet"


# ------------------------------------------------------------------------- features
def test_curvature_map_modes_and_report(doc):
    o = _feat(doc, "S", _sphere_face())
    k = AO.make_curvature_object(doc)
    k.Elements = [(o, ["Face1"])]
    doc.recompute()
    assert k.OperationSuccess, _codes(k)
    d = _report(k, "AS_CURVATURE_REPORT")
    assert d["mode"] == "Gaussienne" and abs(d["gauss_max"] - 0.01) < 1e-4 and d["developable_fraction"] == 0.0
    assert d["blue"] == pytest.approx(-d["red"]) and d["red"] > 0
    assert len(k.Shape.Faces) == 1
    k.Mode = "Rayon minimal"
    doc.recompute()
    d = _report(k, "AS_CURVATURE_REPORT")
    assert k.OperationSuccess and d["mode"] == "Rayon minimal" and d["blue"] >= d["red"] > 0
    k.AutoRange, k.BlueValue, k.RedValue = False, 20.0, 5.0
    doc.recompute()
    d = _report(k, "AS_CURVATURE_REPORT")
    assert (d["blue"], d["red"]) == (20.0, 5.0) and d["out_of_range"] == pytest.approx(0.0, abs=0.05)


def test_curvature_map_of_a_plane_and_of_a_missing_face(doc):
    flat = _feat(doc, "P", Part.makePlane(10, 10))
    k = AO.make_curvature_object(doc)
    k.Elements = [(flat, ["Face1"])]
    doc.recompute()
    assert k.OperationSuccess and _report(k, "AS_CURVATURE_REPORT")["developable_fraction"] == 1.0
    empty = AO.make_curvature_object(doc, "E")
    doc.recompute()
    assert not empty.OperationSuccess and "AS_INPUT_MISSING" in _codes(empty)


def test_zebra_feature_reports_the_display_mesh_and_validates_its_inputs(doc):
    o = _feat(doc, "S", _sphere_face())
    z = ZA.make_zebra_object(doc)
    z.Elements = [(o, ["Face1"])]
    doc.recompute()
    assert z.OperationSuccess, _codes(z)
    r = _report(z, "AS_ZEBRA_REPORT")
    assert r["faces"] == 1 and r["vertices"] > 100 and len(z.Shape.Faces) == 1
    z.StripeWidth = 0.0
    doc.recompute()
    assert not z.OperationSuccess and "AS_INPUT_INVALID" in _codes(z)
    z.StripeWidth, z.Mode, z.ImageFile = 8.0, "Environnement", str(REPO_ROOT / "no_such_image.png")
    doc.recompute()
    assert not z.OperationSuccess and "AS_INPUT_INVALID" in _codes(z)
    z.ImageFile = ""
    doc.recompute()
    assert z.OperationSuccess                                                       # no image: the stripes are used


def test_zebra_has_a_rhino_icon_declared():
    import FeatureCatalog as FC
    assert FC.rhino_icon_for_command("AdvancedSurface_Zebra") == "zebra"
    assert FC.rhino_icon_for_command("AdvancedSurface_Loft") == ""


def test_refined_mesh_is_conforming_and_respects_the_normal_angle():
    pts = [[V(x * 30, y * 30, math.sin(x / 2.5) * 15) for y in range(5)] for x in range(10)]
    bs = Part.BSplineSurface()
    bs.interpolate(pts)
    face = bs.toShape().Faces[0]
    coarse = CMV.sample_faces([face], CMV.deflection_for([face], "Rapide"), False)
    fine = CMV.sample_faces([face], CMV.deflection_for([face], "Rapide"), False, CMV.refinement_for([face], "Rapide"))
    assert len(fine["points"]) > 10 * len(coarse["points"])
    tris = fine["tris"]
    edges = {}
    for t in tris:
        for k in range(3):
            e = tuple(sorted((int(t[k]), int(t[(k + 1) % 3]))))
            edges[e] = edges.get(e, 0) + 1
    assert max(edges.values()) <= 2                                                 # no hanging node, no overlapping triangles
    n = fine["normals"]
    angles = np.degrees(np.arccos(np.clip(np.sum(n[tris[:, 0]] * n[tris[:, 1]], 1), -1, 1)))
    assert angles.max() <= 2.0 + 1e-6
