# -*- coding: utf-8 -*-
"""1-D root finding (CATIA ``CATMathSolveX`` equivalent).

Methods (names from the CGM): ``newton`` (safeguarded), ``dichotomy``,
``monotone`` (derivative of constant sign on the interval), ``polynomial``,
``trigonometric`` (a*cos x + b*sin x + c) and ``adaptive`` (recursive
sub-division, ``Solve_MaxDepth`` / ``AdaptativeSubSolve``).

Provenance: method list, tolerance sources (eps_relative) and the 0.02 / 0.98
interval margins are read from the CGM; the way they are combined here
(hybrid Newton / bisection, "never lose a bracketed root") is an engineering
choice, not decompiled logic.
"""
from __future__ import annotations

import math
from typing import Callable, Sequence

import numpy as np

from advanced_surface_core.tolerance import Tolerance, default_tolerance

__all__ = ["solve_roots", "newton_bracketed", "bisect", "polynomial_roots", "trigonometric_roots"]

#: Newton iterates are kept inside [lo + MARGIN*w, hi - MARGIN*w] (CGM constants 0.02 / 0.98).
NEWTON_MARGIN = 0.02


def bisect(f: Callable[[float], float], lo: float, hi: float, tol: float, max_iter: int = 200) -> float:
    """Root of ``f`` in a bracket ``[lo, hi]`` with f(lo)*f(hi) <= 0."""
    flo, fhi = f(lo), f(hi)
    if flo == 0.0:
        return lo
    if fhi == 0.0:
        return hi
    if flo * fhi > 0.0:
        raise ValueError("bisect: interval does not bracket a root")
    for _ in range(max_iter):
        mid = 0.5 * (lo + hi)
        fm = f(mid)
        if fm == 0.0 or (hi - lo) * 0.5 < tol:
            return mid
        if flo * fm < 0.0:
            hi = mid
        else:
            lo, flo = mid, fm
    return 0.5 * (lo + hi)


def newton_bracketed(f: Callable[[float], float], df: Callable[[float], float], lo: float, hi: float,
                     tol: float, max_iter: int = 60) -> float | None:
    """Safeguarded Newton inside a sign-change bracket.

    A Newton step that leaves the bracket (shrunk by ``NEWTON_MARGIN``) or that
    does not shrink it enough is replaced by a bisection step, so a bracketed
    root is never lost. Returns None if the interval has no sign change.
    """
    flo, fhi = f(lo), f(hi)
    if flo == 0.0:
        return lo
    if fhi == 0.0:
        return hi
    if flo * fhi > 0.0:
        return None
    x = 0.5 * (lo + hi)
    for _ in range(max_iter):
        fx = f(x)
        if fx == 0.0:
            return x
        if flo * fx < 0.0:
            hi = x
        else:
            lo, flo = x, fx
        if hi - lo < tol:
            return 0.5 * (lo + hi)
        d = df(x)
        w = hi - lo
        x_new = x - fx / d if d != 0.0 and math.isfinite(d) else None
        if x_new is None or not (lo + NEWTON_MARGIN * w <= x_new <= hi - NEWTON_MARGIN * w):
            x_new = 0.5 * (lo + hi)
        if abs(x_new - x) < tol * 0.5:
            return x_new
        x = x_new
    return 0.5 * (lo + hi)


def polynomial_roots(coeffs: Sequence[float], lo: float, hi: float, tol: float | None = None) -> list[float]:
    """Real roots in [lo, hi] of sum(coeffs[i] * x**i) (ascending coefficients)."""
    tol = default_tolerance().resolution_length * 1e-3 if tol is None else tol
    c = list(coeffs)
    while c and c[-1] == 0.0:
        c.pop()
    if len(c) < 2:
        return []
    roots = np.roots(c[::-1])
    out = []
    scale = max(1.0, abs(lo), abs(hi))
    for r in roots:
        if abs(r.imag) <= 1e-9 * scale and lo - tol <= r.real <= hi + tol:
            out.append(min(max(float(r.real), lo), hi))
    return _unique_sorted(out, tol)


def trigonometric_roots(a: float, b: float, c: float, lo: float, hi: float, tol: float | None = None) -> list[float]:
    """Roots in [lo, hi] of a*cos(x) + b*sin(x) + c = 0 (closed form)."""
    tol = default_tolerance().resolution_length * 1e-3 if tol is None else tol
    r = math.hypot(a, b)
    if r == 0.0:
        return []
    ratio = -c / r
    if ratio > 1.0 + 1e-12 or ratio < -1.0 - 1e-12:
        return []
    ratio = max(-1.0, min(1.0, ratio))
    phi = math.atan2(b, a)
    delta = math.acos(ratio)
    out = []
    for base in (phi + delta, phi - delta):
        k0 = math.floor((lo - base) / (2 * math.pi)) - 1
        k1 = math.ceil((hi - base) / (2 * math.pi)) + 1
        for k in range(int(k0), int(k1) + 1):
            x = base + 2 * math.pi * k
            if lo - tol <= x <= hi + tol:
                out.append(min(max(x, lo), hi))
    return _unique_sorted(out, tol)


def _unique_sorted(values: list[float], tol: float) -> list[float]:
    out: list[float] = []
    for v in sorted(values):
        if not out or abs(v - out[-1]) > tol:
            out.append(v)
    return out


def solve_roots(f: Callable[[float], float], lo: float, hi: float, *,
                df: Callable[[float], float] | None = None, method: str = "adaptive",
                tol: Tolerance | None = None, samples: int = 64, max_depth: int = 12) -> list[float]:
    """All roots of ``f`` in [lo, hi] (sorted, deduplicated).

    ``method``: ``newton`` / ``dichotomy`` use a regular scan of ``samples`` cells
    to find sign changes then refine each bracket; ``monotone`` assumes a single
    sign change; ``adaptive`` also subdivides recursively (up to ``max_depth``)
    around cells where |f| is small without a sign change, to catch double roots
    and tangential zeros.
    """
    if hi < lo:
        lo, hi = hi, lo
    t = tol or default_tolerance()
    # abscissa tolerance: 100 x eps_relative, scaled by the interval magnitude (~1e-10 for unit intervals)
    x_tol = t.eps_relative * 100.0 * max(1.0, abs(lo), abs(hi))
    if method not in ("newton", "dichotomy", "monotone", "adaptive"):
        raise ValueError("unknown method %r" % method)
    if df is None:
        def df(x, f=f, h=1e-7 * max(1.0, abs(lo), abs(hi))):
            return (f(x + h) - f(x - h)) / (2 * h)

    def refine(a: float, b: float) -> float | None:
        if method == "dichotomy" or method == "monotone":
            fa, fb = f(a), f(b)
            if fa * fb > 0:
                return None
            return bisect(f, a, b, x_tol)
        return newton_bracketed(f, df, a, b, x_tol)

    if method == "monotone":
        r = refine(lo, hi)
        return [] if r is None else [r]

    xs = np.linspace(lo, hi, max(2, samples) + 1)
    fs = [f(float(x)) for x in xs]
    roots: list[float] = []
    for i in range(len(xs) - 1):
        a, b, fa, fb = float(xs[i]), float(xs[i + 1]), fs[i], fs[i + 1]
        if fa == 0.0:
            roots.append(a)
        elif fa * fb < 0.0:
            r = refine(a, b)
            if r is not None:
                roots.append(r)
        elif method == "adaptive" and fa != 0.0 and fb != 0.0:
            roots.extend(_subsolve(f, df, a, b, fa, fb, x_tol, 1, max_depth))
    if fs[-1] == 0.0:
        roots.append(float(xs[-1]))
    return _unique_sorted(roots, max(x_tol, 1e-9 * max(1.0, abs(hi - lo))))


def _subsolve(f, df, a, b, fa, fb, x_tol, depth, max_depth) -> list[float]:
    """Look for roots inside a cell without sign change (even-multiplicity zeros).

    A cell where f' keeps one sign (at a, m, b) is monotone: no root without a sign
    change. Otherwise the stationary point is located and f is tested there.
    """
    if depth > max_depth or b - a < x_tol:
        return []
    m = 0.5 * (a + b)
    fm = f(m)
    if fa * fm < 0.0:
        return [bisect(f, a, m, x_tol)]
    if fm * fb < 0.0:
        return [bisect(f, m, b, x_tol)]
    da, dm, db = df(a), df(m), df(b)
    if da * dm > 0.0 and dm * db > 0.0:
        return []
    out: list[float] = []
    for (lo, hi, flo, fhi, dlo, dhi) in ((a, m, fa, fm, da, dm), (m, b, fm, fb, dm, db)):
        if dlo * dhi < 0.0:
            xe = bisect(df, lo, hi, x_tol)
            fe = f(xe)
            if abs(fe) <= 1e-9 * max(1.0, abs(fa), abs(fb)):
                out.append(xe)
            elif flo * fe < 0.0:
                out.append(bisect(f, lo, xe, x_tol))
            elif fe * fhi < 0.0:
                out.append(bisect(f, xe, hi, x_tol))
        else:
            out.extend(_subsolve(f, df, lo, hi, flo, fhi, x_tol, depth + 1, max_depth))
    return out
