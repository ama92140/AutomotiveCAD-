"""Incremental implicit solver: AutoForm-faithful increment/Newton loop.

Pure Python: must import with FreeCAD absent.
"""
from . import convergence, kernel, plugins
from .base import SolverAdapter, SolverOutput
from .convergence import Status
from .history import SolverEvent, SolverHistory

# Number of load increments between the initial state and the target.
N_INCREMENTS = 4
# Base Newton relaxation per iteration (residual shrinks by 1 - this).
NEWTON_RELAX = 0.8
# Safety cap on increment attempts (successes + rollbacks); the restart
# budget already bounds rollbacks, this guards against a bad control value.
MAX_ATTEMPTS = 100000


def _sub_target(start: dict, target: dict, fraction: float) -> dict:
    """Intermediate target at ``fraction`` of the way to the final one."""
    return {k: start[k] + fraction * (target[k] - start[k])
            for k in kernel.INDICATOR_KEYS}


def _indicators(values) -> dict:
    get = values.get if isinstance(values, dict) else (
        lambda k: getattr(values, k))
    return {k: get(k) for k in kernel.INDICATOR_KEYS}


class IncrementalImplicitSolver(SolverAdapter):
    """Outer increment loop, bounded inner Newton loop, rollback on failure.

    [SOURCE_ID] [AFFormingSolver.exe:FUN_140318b2c] : restart budget plus a
    bounded Newton iteration per increment (established); the physical
    meaning of the step reduction on restart is presumed.

    ``fault`` is a test hook: ``fault(increment, iteration, restarts_used)``
    returning True forces a residual increase (divergence) at that point.
    """

    name = "IncrementalImplicit/1"

    def solve(self, data, progress=None, should_cancel=None, history=None,
              fault=None):
        controls = data.controls
        if history is None:
            history = SolverHistory(max_events=controls.max_events)
        registry = plugins.REGISTRY
        target = kernel.target_indicators(data)
        state = kernel.initial_state(data)
        start = _indicators(state)
        ctx = {"data": data, "target": target, "state": state,
               "cycle": 0, "friction": 1.0, "heat": 0.0}

        restarts = 0
        attempts = 0
        increment = 0
        reason = None
        while increment < N_INCREMENTS and reason is None:
            sub = _sub_target(start, target, (increment + 1) / N_INCREMENTS)
            if increment == N_INCREMENTS - 1:
                sub = dict(target)
            ctx["state"] = state
            ctx["cycle"] = increment
            registry.call("fc_pre_increment", ctx)
            snapshot = state
            step = 1.0  # reduced on each rollback of this increment
            converged = False
            while not converged:
                attempts += 1
                if attempts > MAX_ATTEMPTS:
                    reason = "NO_CONVERGENCE"
                    break
                trial = snapshot
                prev = None
                status = Status.ITERATING
                for iteration in range(1, controls.max_iterations + 1):
                    if should_cancel and should_cancel():
                        reason = "USER"
                        break
                    trial = kernel.advance(trial, sub, step,
                                           relax=NEWTON_RELAX)
                    res = kernel.residual(trial, sub)
                    if fault and fault(increment, iteration, restarts):
                        res = (res if prev is None else prev) + 1.0
                    status = convergence.evaluate(
                        res, prev, iteration, controls)
                    history.append(SolverEvent(
                        phase="iteration", index=increment,
                        sub_index=iteration, residual=res, dt=step,
                        decision=status.value, time=trial.time))
                    prev = res
                    if status is not Status.ITERATING:
                        break
                if reason is not None:
                    break
                if status is Status.CONVERGED:
                    state = trial
                    converged = True
                    break
                # DIVERGED / BAD_CONVERGENCE (or Newton cap): roll back.
                if restarts >= controls.restart_budget:
                    reason = "NO_CONVERGENCE"
                    break
                restarts += 1
                step *= 0.5
                state = snapshot
                history.append(SolverEvent(
                    phase="iteration", index=increment, sub_index=0,
                    residual=prev if prev is not None else 0.0, dt=step,
                    decision="rollback", time=snapshot.time))
            if not converged:
                break
            ctx["state"] = state
            registry.call("fc_post_increment", ctx)
            increment += 1
            if progress:
                progress(min(99, int(100 * increment / N_INCREMENTS)),
                         "increment %d" % increment)
        if reason is None:
            reason = "CONVERGED"

        values = target if reason == "CONVERGED" else _indicators(state)
        if progress:
            progress(100, reason)
        return SolverOutput(
            major_strain=values["major_strain"],
            minor_strain=values["minor_strain"],
            thinning_percent=values["thinning_percent"],
            fld0=values["fld0"],
            safety_margin=values["safety_margin"],
            draw_ratio=values["draw_ratio"],
            stop_reason=reason, history=history)
