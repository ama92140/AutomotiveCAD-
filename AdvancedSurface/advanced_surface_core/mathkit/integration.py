# -*- coding: utf-8 -*-
"""Adaptive 1-D integration (CATIA ``CATMathIntegration`` equivalent).

Rules named in the CGM: ``Romberg9``, ``TwoNewtonCotes5``, ``TwoClenshawCurtis7``,
``Lagrange3``, with ``SetMinDepth`` / ``SetMaxDepth`` and a sub-division scheme
(``CCRSubdivision``). The rule *names* and the depth controls are read from the
binary; the exact node layouts below are the textbook definitions.

* ``romberg9``      - trapezoid on 9 points (3 halvings) + Richardson extrapolation
* ``newton_cotes5`` - Boole's rule (5 points) applied on the two halves
* ``clenshaw_curtis7`` - 7-point Clenshaw-Curtis applied on the two halves
* ``lagrange3``     - 3-point (Simpson) rule
"""
from __future__ import annotations

import math
from typing import Callable

import numpy as np

__all__ = ["integrate", "RULES", "IntegrationResult"]


def _romberg9(f, a, b):
    """Trapezoid on 9 points (1, 2, 4, 8 panels) + Richardson extrapolation (order 8)."""
    n = 8
    h = (b - a) / n
    y = [f(a + i * h) for i in range(n + 1)]
    T = [0.5 * (b - a) * (y[0] + y[8])]
    T.append(0.5 * T[0] + 0.5 * (b - a) * y[4])
    T.append(0.5 * T[1] + 2.0 * h * (y[2] + y[6]))
    T.append(0.5 * T[2] + h * (y[1] + y[3] + y[5] + y[7]))
    row = T
    for k in range(1, 4):
        row = [(4 ** k * row[i + 1] - row[i]) / (4 ** k - 1) for i in range(len(row) - 1)]
    return row[0]


def _boole(f, a, b):
    h = (b - a) / 4.0
    y = [f(a + i * h) for i in range(5)]
    return 2.0 * h / 45.0 * (7 * y[0] + 32 * y[1] + 12 * y[2] + 32 * y[3] + 7 * y[4])


def _newton_cotes5_two(f, a, b):
    m = 0.5 * (a + b)
    return _boole(f, a, m) + _boole(f, m, b)


def _cc_weights(n: int) -> np.ndarray:
    """Clenshaw-Curtis weights on [-1, 1] for the n+1 nodes cos(pi*k/n) (Trefethen's clencurt)."""
    theta = np.pi * np.arange(n + 1) / n
    w = np.zeros(n + 1)
    v = np.ones(n - 1)
    if n % 2 == 0:
        w[0] = w[n] = 1.0 / (n * n - 1)
        for k in range(1, n // 2):
            v -= 2.0 * np.cos(2 * k * theta[1:-1]) / (4 * k * k - 1)
        v -= np.cos(n * theta[1:-1]) / (n * n - 1)
    else:
        w[0] = w[n] = 1.0 / (n * n)
        for k in range(1, (n - 1) // 2 + 1):
            v -= 2.0 * np.cos(2 * k * theta[1:-1]) / (4 * k * k - 1)
    w[1:-1] = 2.0 * v / n
    return w


_CC7_NODES = np.cos(np.pi * np.arange(7) / 6.0)
_CC7_W = _cc_weights(6)


def _cc7(f, a, b):
    mid, half = 0.5 * (a + b), 0.5 * (b - a)
    return half * float(sum(w * f(mid + half * x) for w, x in zip(_CC7_W, _CC7_NODES)))


def _clenshaw_curtis7_two(f, a, b):
    m = 0.5 * (a + b)
    return _cc7(f, a, m) + _cc7(f, m, b)


def _simpson(f, a, b):
    m = 0.5 * (a + b)
    return (b - a) / 6.0 * (f(a) + 4.0 * f(m) + f(b))


RULES: dict[str, Callable] = {
    "romberg9": _romberg9,
    "newton_cotes5": _newton_cotes5_two,
    "clenshaw_curtis7": _clenshaw_curtis7_two,
    "lagrange3": _simpson,
}


class IntegrationResult(float):
    """Float subclass carrying the error estimate and the work done."""

    error: float
    evaluations: int
    depth: int

    def __new__(cls, value, error, evaluations, depth):
        obj = super().__new__(cls, value)
        obj.error, obj.evaluations, obj.depth = error, evaluations, depth
        return obj


def integrate(f: Callable[[float], float], a: float, b: float, *, rule: str = "romberg9",
              tol: float = 1e-10, min_depth: int = 0, max_depth: int = 20) -> IntegrationResult:
    """Adaptive integral of ``f`` over [a, b]: an interval is accepted when the rule
    on the whole interval agrees with the sum of the rule on its two halves."""
    if rule not in RULES:
        raise ValueError("unknown rule %r (choose from %s)" % (rule, ", ".join(sorted(RULES))))
    if a == b:
        return IntegrationResult(0.0, 0.0, 0, 0)
    sign = 1.0
    if b < a:
        a, b, sign = b, a, -1.0
    r = RULES[rule]
    count = [0]

    def g(x):
        count[0] += 1
        return f(x)

    err_total = [0.0]
    depth_max = [0]

    def rec(lo, hi, whole, depth, eps):
        depth_max[0] = max(depth_max[0], depth)
        mid = 0.5 * (lo + hi)
        left, right = r(g, lo, mid), r(g, mid, hi)
        diff = left + right - whole
        if depth >= min_depth and (abs(diff) <= 15.0 * eps or depth >= max_depth):
            err_total[0] += abs(diff) / 15.0
            return left + right + diff / 15.0
        return rec(lo, mid, left, depth + 1, eps * 0.5) + rec(mid, hi, right, depth + 1, eps * 0.5)

    whole = r(g, a, b)
    value = rec(a, b, whole, 0, tol)
    return IntegrationResult(sign * value, err_total[0], count[0], depth_max[0])
