"""Stable timestep and stop reasons of the headless forming solver.

Pure Python: must import with FreeCAD absent.
"""


def stable_timestep(contribs: dict, controls) -> float:
    """Return the safety-scaled minimum of the timestep contributions.

    [SOURCE_ID] wiki/pamstamp/30_solver_pipeline.md : the stable step is the
    minimum over element, contact, mass-scaling and thermal contributions
    (established).
    """
    return controls.dt_safety * min(contribs.values())


def stop_reason(state, controls, elapsed_s: float, cancelled: bool):
    """Return the first active stop reason, or None to keep running.

    Priority: USER, CPU, END_TIME, STROKE, SENSOR. A control <= 0 disables
    the matching stop.

    [SOURCE_ID] wiki/pamstamp/30_solver_pipeline.md : STOP/QUIT/EXIT stop
    words (decode established, meaning presumed).
    """
    if cancelled:
        return "USER"
    if controls.cpu_limit_s > 0 and elapsed_s >= controls.cpu_limit_s:
        return "CPU"
    if controls.stop_time > 0 and state.time >= controls.stop_time:
        return "END_TIME"
    if (controls.stop_stroke > 0
            and getattr(state, "stroke", 0.0) >= controls.stop_stroke):
        return "STROKE"
    if (controls.sensor_thinning_max > 0
            and state.thinning_percent >= controls.sensor_thinning_max):
        return "SENSOR"
    return None
