# -*- coding: utf-8 -*-
"""Propagation of an extraction along connected elements (CATIA « Extract », propagation types).

Elements (edges of a wire, faces of a shell) are nodes; two nodes meet at a *junction* (a vertex, a shared edge). A propagation
walks from the selected nodes through junctions where the continuity test passes. At a junction shared by more than two
elements the walk stops: CATIA computes "several possible solutions" and stops at the junction point.
"""
from __future__ import annotations

from typing import Callable, Hashable, Iterable, Mapping, Sequence

Node = Hashable
Junction = Hashable


def junction_degrees(links: Mapping[Node, Sequence[tuple[Junction, Node]]]) -> dict:
    """Number of distinct nodes meeting at each junction."""
    members: dict = {}
    for node, joins in links.items():
        for junction, _other in joins:
            members.setdefault(junction, set()).add(node)
    return {j: len(m) for j, m in members.items()}


def propagate(starts: Iterable[Node], links: Mapping[Node, Sequence[tuple[Junction, Node]]],
              accept: Callable[[Node, Node, Junction], bool] | None = None, stop_at_branches: bool = True) -> list:
    """All nodes reached from ``starts`` (in discovery order, starts first).

    ``links[node]`` lists ``(junction, neighbour)`` pairs. ``accept(a, b, junction)`` is the continuity test (default: always).
    A junction with more than two nodes is not crossed when ``stop_at_branches``."""
    degree = junction_degrees(links)
    order: list = []
    seen = set()
    queue = []
    for s in starts:
        if s not in seen:
            seen.add(s)
            order.append(s)
            queue.append(s)
    while queue:
        node = queue.pop(0)
        for junction, other in links.get(node, ()):
            if other in seen:
                continue
            if stop_at_branches and degree.get(junction, 0) > 2:
                continue
            if accept is not None and not accept(node, other, junction):
                continue
            seen.add(other)
            order.append(other)
            queue.append(other)
    return order


def complement(all_nodes: Iterable[Node], chosen: Iterable[Node]) -> list:
    """Nodes of ``all_nodes`` not in ``chosen`` (the « complementary mode »), keeping their order."""
    taken = set(chosen)
    return [n for n in all_nodes if n not in taken]


def curvature_continuous(rho1, rho2, ratio: float) -> bool:
    """CATIA test: the discontinuity is smoothed when ||rho1 - rho2|| / max(||rho1||, ||rho2||) < (1 - r) / r."""
    import numpy as np
    a, b = np.asarray(rho1, float), np.asarray(rho2, float)
    scale = max(float(np.linalg.norm(a)), float(np.linalg.norm(b)))
    if scale <= 1e-12:
        return True                                    # both straight
    if ratio <= 0.0:
        return True
    return float(np.linalg.norm(a - b)) / scale < (1.0 - ratio) / ratio if ratio < 1.0 else float(np.linalg.norm(a - b)) / scale < 1e-9
