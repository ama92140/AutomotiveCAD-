# -*- coding: utf-8 -*-
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "AdvancedSurface") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "AdvancedSurface"))

from advanced_surface_core import propagation as P  # noqa: E402


def _chain(n):
    """e0 - e1 - ... - e(n-1), junction j_i between e_i and e_(i+1)."""
    links = {i: [] for i in range(n)}
    for i in range(n - 1):
        links[i].append((("j", i), i + 1))
        links[i + 1].append((("j", i), i))
    return links


def test_propagation_walks_the_whole_chain_in_both_directions():
    assert sorted(P.propagate([2], _chain(6))) == [0, 1, 2, 3, 4, 5]
    assert P.propagate([2], _chain(6))[0] == 2


def test_closed_loops_are_walked_once():
    links = _chain(5)
    links[4].append((("j", 4), 0))
    links[0].append((("j", 4), 4))
    assert sorted(P.propagate([0], links)) == [0, 1, 2, 3, 4]


def test_continuity_test_stops_the_walk():
    accept = lambda a, b, j: not (min(a, b) == 2 and max(a, b) == 3)                  # noqa: E731
    assert sorted(P.propagate([0], _chain(6), accept)) == [0, 1, 2]
    assert sorted(P.propagate([5], _chain(6), accept)) == [3, 4, 5]


def test_branch_junctions_are_not_crossed():
    links = _chain(3)                                           # 0-1-2 and a third element meets e1/e2 at the same junction
    links[3] = [(("j", 1), 1), (("j", 1), 2)]
    links[1].append((("j", 1), 3))
    links[2].append((("j", 1), 3))
    assert sorted(P.propagate([0], links)) == [0, 1]                                  # junction ("j", 1) has 3 elements: stop
    assert sorted(P.propagate([0], links, stop_at_branches=False)) == [0, 1, 2, 3]


def test_several_starts_and_complement():
    assert sorted(P.propagate([0, 5], _chain(6), lambda a, b, j: False)) == [0, 5]
    assert P.complement(range(6), [1, 3]) == [0, 2, 4, 5]


def test_curvature_continuity_test_follows_the_catia_formula():
    straight, arc = np.zeros(3), np.array([0.1, 0, 0])
    assert P.curvature_continuous(straight, straight, 0.98)
    assert not P.curvature_continuous(straight, arc, 0.98)
    assert P.curvature_continuous(arc, arc * 1.01, 0.98)                              # 1 % jump < (1 - 0.98) / 0.98 = 2.04 %
    assert not P.curvature_continuous(arc, arc * 1.05, 0.98)
    assert P.curvature_continuous(arc, arc * 1.5, 0.5)                                # r = 0.5 tolerates (1 - r)/r = 100 %
    assert P.curvature_continuous(arc, arc, 1.0) and not P.curvature_continuous(arc, arc * 1.001, 1.0)
