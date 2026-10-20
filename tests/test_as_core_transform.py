# -*- coding: utf-8 -*-
import math
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "AdvancedSurface") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "AdvancedSurface"))

from advanced_surface_core import transform as T  # noqa: E402


def test_translation_and_distance_along_a_direction():
    assert np.allclose(T.apply(T.translation([1, 2, 3]), [[0, 0, 0], [1, 1, 1]]), [[1, 2, 3], [2, 3, 4]])
    assert np.allclose(T.apply(T.translation_distance([0, 3, 4], 10.0), [[0, 0, 0]]), [[0, 6, 8]])
    with pytest.raises(T.TransformError):
        T.translation_distance([0, 0, 0], 5)


def test_rotation_about_an_axis_not_through_the_origin():
    m = T.rotation_about_axis([1, 0, 0], [0, 0, 1], 90.0)
    assert np.allclose(T.apply(m, [[2, 0, 0], [1, 0, 5]]), [[1, 1, 0], [1, 0, 5]])           # the axis stays fixed
    back = T.rotation_about_axis([1, 0, 0], [0, 0, 1], -90.0)
    assert np.allclose(back @ m, np.eye(4))


def test_three_points_rotation_axis_and_angle():
    centre, axis, angle = T.three_points_rotation([1, 0, 0], [0, 0, 0], [0, 1, 0])
    assert np.allclose(centre, 0) and np.allclose(axis, [0, 0, 1]) and angle == pytest.approx(90.0)
    with pytest.raises(T.TransformError):
        T.three_points_rotation([0, 0, 0], [1, 0, 0], [2, 0, 0])


@pytest.mark.parametrize("first,second,expected", [
    (("point", [2, 0, 0]), ("point", [0, 3, 0]), 90.0),
    (("point", [2, 0, 0]), ("line", [1, 1, 0]), 45.0),
    (("point", [2, 0, 0]), ("plane", [0, 1, 0]), 90.0),
    (("line", [1, 0, 0]), ("line", [0, -1, 0]), -90.0),
    (("line", [1, 0, 0]), ("plane", [-1, 0, 0]), 180.0),
    (("plane", [1, 0, 0]), ("plane", [1, 1, 0]), 45.0),
])
def test_two_element_rotation_angles_about_the_z_axis(first, second, expected):
    assert abs(T.angle_from_elements([0, 0, 0], [0, 0, 1], first, second)) == pytest.approx(abs(expected), abs=1e-9)
    if abs(expected) not in (180.0,):
        assert T.angle_from_elements([0, 0, 0], [0, 0, 1], first, second) == pytest.approx(expected, abs=1e-9)


def test_two_element_rotation_ignores_the_axial_component_and_rejects_parallel_elements():
    a = T.angle_from_elements([0, 0, 0], [0, 0, 1], ("point", [1, 0, 7]), ("point", [0, 1, -3]))
    assert a == pytest.approx(90.0)
    with pytest.raises(T.TransformError):
        T.angle_from_elements([0, 0, 0], [0, 0, 1], ("line", [0, 0, 1]), ("point", [1, 0, 0]))


def test_symmetries_are_involutions_with_the_right_fixed_sets():
    p = [[3, 4, 5]]
    for m in (T.symmetry_point([1, 1, 1]), T.symmetry_line([0, 0, 0], [0, 0, 1]), T.symmetry_plane([0, 0, 2], [0, 0, 1])):
        assert np.allclose(m @ m, np.eye(4), atol=1e-12)
    assert np.allclose(T.apply(T.symmetry_point([1, 1, 1]), p), [[-1, -2, -3]])
    assert np.allclose(T.apply(T.symmetry_line([0, 0, 0], [0, 0, 1]), p), [[-3, -4, 5]])
    assert np.allclose(T.apply(T.symmetry_plane([0, 0, 2], [0, 0, 1]), p), [[3, 4, -1]])
    assert np.linalg.det(T.symmetry_plane([0, 0, 2], [0, 0, 1])[:3, :3]) == pytest.approx(-1.0)


def test_scaling_about_a_point_keeps_it_fixed():
    m = T.scaling_about_point([1, 1, 1], 2.0)
    assert np.allclose(T.apply(m, [[1, 1, 1], [2, 1, 1]]), [[1, 1, 1], [3, 1, 1]])
    with pytest.raises(T.TransformError):
        T.scaling_about_point([0, 0, 0], 0.0)


def test_affinity_scales_along_the_local_axes():
    # frame rotated 90 deg about z: local X is global Y
    m = T.affinity([0, 0, 0], [0, 1, 0], [0, 0, 1], 2.0, 1.0, 3.0)
    assert np.allclose(T.apply(m, [[0, 1, 0], [1, 0, 0], [0, 0, 1]]), [[0, 2, 0], [1, 0, 0], [0, 0, 3]])
    off = T.affinity([5, 0, 0], [1, 0, 0], [0, 0, 1], 2.0, 1.0, 1.0)
    assert np.allclose(T.apply(off, [[6, 0, 0], [5, 3, 0]]), [[7, 0, 0], [5, 3, 0]])             # origin fixed
    with pytest.raises(T.TransformError):
        T.affinity([0, 0, 0], [0, 0, 1], [0, 0, 1], 1, 1, 1)


def test_axis_to_axis_maps_the_reference_frame_onto_the_target():
    ref = T.frame([1, 0, 0], [1, 0, 0], [0, 0, 1])
    target = T.frame([0, 5, 0], [0, 1, 0], [0, 0, 1])
    m = T.axis_to_axis(ref, target)
    assert np.allclose(T.apply(m, [[1, 0, 0]]), [[0, 5, 0]])                                      # origin to origin
    assert np.allclose(T.apply(m, [[2, 0, 0]]), [[0, 6, 0]])                                      # reference X axis to target X axis
    assert np.allclose(T.axis_to_axis(ref, ref), np.eye(4))


def test_similarity_detection():
    assert T.is_similarity(T.rotation_about_axis([0, 0, 0], [1, 1, 0], 33.0))
    assert T.is_similarity(T.symmetry_plane([0, 0, 0], [0, 1, 0])) and T.is_similarity(T.scaling_about_point([1, 2, 3], 2.5))
    assert not T.is_similarity(T.affinity([0, 0, 0], [1, 0, 0], [0, 0, 1], 2, 1, 1))


def test_compose_applies_the_last_matrix_first():
    m = T.compose(T.translation([10, 0, 0]), T.rotation_about_axis([0, 0, 0], [0, 0, 1], 90))
    assert np.allclose(T.apply(m, [[1, 0, 0]]), [[10, 1, 0]])
