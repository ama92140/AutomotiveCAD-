"""Explicit dynamic solver: PAM-STAMP-faithful cycle loop.

Pure Python: must import with FreeCAD absent.
"""
import time

from . import kernel, plugins, stepping
from .base import SolverAdapter, SolverOutput
from .history import SolverEvent, SolverHistory

# Safety cap on the number of cycles, protects against a loop that never
# reaches a stop condition (e.g. stop_time <= 0 and no other stop active).
MAX_CYCLES = 200000
# Relaxation rate [1/time]: the kernel state reaches the target by stop_time.
RELAX_RATE = 20.0


class ExplicitDynamicSolver(SolverAdapter):
    """Cycle loop: pre-increment, forces, dt, constraints, output, advance.

    [SOURCE_ID] [libcsm_core_dp:FUN_185809eb0] : cycle order
    init -> forces -> stable dt -> constraints -> output -> advance -> stop
    check (established for the order; loop internals presumed).

    Friction/heat modifiers are computed for the hooks but do not yet feed
    the kernel.
    """

    name = "ExplicitDynamic/1"

    def solve(self, data, progress=None, should_cancel=None, history=None):
        controls = data.controls
        if history is None:
            history = SolverHistory(max_events=controls.max_events)
        registry = plugins.REGISTRY
        target = kernel.target_indicators(data)
        state = kernel.initial_state(data)
        ctx = {"data": data, "target": target, "state": state,
               "cycle": 0, "friction": 1.0, "heat": 0.0}

        registry.call("fc_init_friction", ctx)
        registry.call("fc_init_heat_transfer", ctx)
        registry.call("fc_one_element_init_post", ctx)

        # Wall time feeds only the optional CPU stop (cpu_limit_s > 0), so
        # default runs stay deterministic.
        started = time.perf_counter()
        reason = None
        cycle = 0
        while cycle < MAX_CYCLES:
            ctx["state"] = state
            ctx["cycle"] = cycle
            registry.call("fc_pre_increment", ctx)

            # Forces: lightweight friction/heat modifiers (neutral = 1.0/0.0).
            friction = 1.0
            for value in registry.call("fc_friction", ctx):
                friction *= value
            ctx["friction"] = friction
            ctx["heat"] = sum(registry.call("fc_heat_transfer", ctx))

            dt = stepping.stable_timestep(
                kernel.dt_contributions(state, controls), controls)

            # Constraints: no-op placeholder (contact/BC enforcement).

            history.append(SolverEvent(
                phase="cycle", index=cycle, sub_index=0,
                residual=kernel.residual(state, target), dt=dt,
                decision="advance", time=state.time))

            state = kernel.advance(state, target, dt, relax=RELAX_RATE)
            ctx["state"] = state
            registry.call("fc_post_increment", ctx)
            cycle += 1

            if progress and controls.stop_time > 0:
                progress(min(99, int(100 * state.time / controls.stop_time)),
                         "cycle %d" % cycle)
            reason = stepping.stop_reason(
                state, controls, time.perf_counter() - started,
                cancelled=bool(should_cancel and should_cancel()))
            if reason is not None:
                break
        if reason is None:
            reason = "MAX_CYCLES"

        registry.call("fc_one_element_finish_post", ctx, state)
        if progress:
            progress(100, reason)
        return SolverOutput(
            major_strain=target["major_strain"],
            minor_strain=target["minor_strain"],
            thinning_percent=target["thinning_percent"],
            fld0=target["fld0"],
            safety_margin=target["safety_margin"],
            draw_ratio=target["draw_ratio"],
            stop_reason=reason, history=history)
