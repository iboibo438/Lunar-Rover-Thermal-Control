"""Transient heat storage, sampled controls, and integration cross-checks."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.integrate import solve_ivp

from .constants import B, C, K0
from .environment import without_drive_load
from .heater_control import SwitchState
from .steady_state import damped_newton, norm_inf


RTOL = 2e-8
TEMPERATURE_ATOL_K = 1e-7
ENERGY_ATOL_J = 1e-4
MAX_INTERNAL_STEP_S = 300.


@dataclass
class Trace:
    first_hour: int
    states_K: np.ndarray
    switch_state: list[SwitchState]
    minimum_K: np.ndarray
    maximum_K: np.ndarray
    patch_Wh: np.ndarray
    bank_peak_W: np.ndarray
    first_law_W: float
    first_law_J: float
    first_shadow_ready_h: float | None
    available_W_each: float
    maximum_step_rate_K_min: np.ndarray
    solver_counts: dict[str, int] | None = None
    drive_requested_seconds: np.ndarray | None = None
    drive_admitted_seconds: np.ndarray | None = None
    drive_blocked_seconds: np.ndarray | None = None
    drive_dissipation_Wh: np.ndarray | None = None
    starting_drive_admitted: np.ndarray | None = None
    ending_drive_admitted: np.ndarray | None = None
    admitted_minimum_K: np.ndarray | None = None
    admitted_maximum_K: np.ndarray | None = None
    charge_eligible_seconds: np.ndarray | None = None
    first_charge_eligible_hour_after_shadow: float | None = None
    step_energy_residual_W: np.ndarray | None = None
    integrated_boundary_heat_J: np.ndarray | None = None


def trajectory(model, hours, modes, shadow, initial_K, *, first=0, initial_switch=None,
               power=None, step=60, method="Radau", enforce_drive=True):
    """Integrate heat and assess the drive interlock on the controller grid.

    Allow open-loop mobility dissipation only for prescribed-load comparisons.
    """
    if not np.isfinite(step) or step <= 0 or step != int(step) or 3600 % step:
        raise ValueError("The controller interval must be a positive integer divisor of 3600 seconds.")
    step = int(step)
    if not hours or len(hours) != len(modes):
        raise ValueError("Provide one heater mode for every forcing hour.")

    rover = model.rover
    available_W = model.power_W if power is None else power
    if not np.isfinite(available_W) or available_W < 0.:
        raise ValueError("Available patch power must be finite and nonnegative.")
    temperature_K = np.asarray(initial_K, dtype=float).copy()
    if (temperature_K.shape != (rover.size,) or not np.all(np.isfinite(temperature_K))
            or np.any(temperature_K <= 0.)):
        raise ValueError("Provide one finite positive kelvin temperature per stored node.")
    initial_K = temperature_K.copy()
    state = model.initial_switch() if initial_switch is None else initial_switch
    samples, switches = [temperature_K.copy()], [state]
    minima, maxima, patch_Wh, bank_peaks, step_rates = [], [], [], [], []
    hour_residuals_W, integrated_hour_J = [], []
    drive_requested_s, drive_admitted_s, drive_Wh = [], [], []
    initial_drive, final_drive, drive_minima, drive_maxima = [], [], [], []
    charge_eligible_s = []
    steps = 3600 // step
    clock_s = np.arange(steps+1)*float(step)
    inverse_capacity = 1. / rover.capacity
    atol = np.r_[np.full(rover.size, TEMPERATURE_ATOL_K), ENERGY_ATOL_J]
    max_energy_error_W = integrated_boundary_J = 0.
    first_ready_hour = None
    first_charge_hour = None
    charge_min_K, charge_max_K = K0 + np.array(rover.vcfg["limits_C"]["battery_charge"])
    lead_start = shadow.start-model.control["lead_hours"]
    counts = {"scipy_segments": 0, "scipy_rhs_evaluations": 0,
              "scipy_jacobian_evaluations": 0, "scipy_lu_factorizations": 0}

    for index, (hour, mode) in enumerate(zip(hours, modes), first):
        drive_power_W = float(hour.loads_W[C])
        if not np.isfinite(drive_power_W) or drive_power_W < 0.:
            raise ValueError(f"{hour.utc.isoformat()}: scheduled drive heat must be finite and nonnegative.")
        drive_requested = drive_power_W > 0.
        check_drive = enforce_drive and drive_requested
        requested_boundary = rover.forcing(hour)
        blocked_boundary = rover.forcing(without_drive_load(hour)) if check_drive else requested_boundary
        allowed_boundaries = (requested_boundary, blocked_boundary) if check_drive else (requested_boundary,)
        for boundary in allowed_boundaries:
            if abs(rover.residual(temperature_K, boundary).sum()
                   - rover.external(temperature_K, boundary)) > 1e-8:
                raise RuntimeError(f"{hour.utc.isoformat()}: internal fluxes do not cancel in the boundary ledger.")
        temperature = np.empty((steps+1, rover.size))
        temperature[0] = temperature_K
        boundary_J = np.zeros(steps+1)
        heat_W = np.zeros(rover.size)
        energy_Wh = np.zeros(len(model.corners))
        bank_W = peak_W = 0.
        applied_drive = np.zeros(steps, dtype=bool)

        def rhs(_, y):
            t = y[:-1]
            dt_K_s = (rover.residual(t, boundary)+heat_W) * inverse_capacity
            return np.r_[dt_K_s, rover.external(t, boundary)+bank_W]

        def jacobian(_, y):
            dq_dT = rover.jacobian(y[:-1])
            matrix = np.zeros((rover.size+1, rover.size+1))
            matrix[:-1, :-1] = dq_dT * inverse_capacity[:, None]
            # The temperature derivatives of all internal exchanges sum to zero.
            matrix[-1, :-1] = dq_dT.sum(axis=0)
            return matrix

        cursor = 0
        while cursor < steps:
            state = model.switch(temperature[cursor], state, mode, available_W)
            drive_enabled = drive_requested and (
                not check_drive or model.drive_temperature_eligible(temperature[cursor])
            )
            boundary = requested_boundary if drive_enabled else blocked_boundary
            heat_W[model.gearboxes] = state.delivered_W
            bank_W = float(state.delivered_W.sum())
            peak_W = max(peak_W, bank_W)
            sol = solve_ivp(
                rhs, (clock_s[cursor], clock_s[-1]), np.r_[temperature[cursor], 0.],
                method=method, jac=jacobian, t_eval=clock_s[cursor+1:],
                rtol=RTOL, atol=atol, max_step=MAX_INTERNAL_STEP_S,
            )
            if not sol.success:
                raise RuntimeError(f"{hour.utc.isoformat()} at {clock_s[cursor]:g} s: {sol.message}")
            counts["scipy_segments"] += 1
            counts["scipy_rhs_evaluations"] += sol.nfev
            counts["scipy_jacobian_evaluations"] += sol.njev
            counts["scipy_lu_factorizations"] += sol.nlu

            # Accept the segment up to the first thermostat, cutout or drive change.
            stop = steps
            predicted_drive = model.drive_temperature_eligible(sol.y[:-1].T) if check_drive else None
            for sample in range(cursor+1, steps):
                ahead = sample-cursor-1
                if check_drive and predicted_drive[ahead] != drive_enabled:
                    stop = sample
                    break
                next_state = model.switch(sol.y[:-1, ahead], state, mode, available_W)
                if (not np.array_equal(next_state.thermostat, state.thermostat)
                        or not np.array_equal(next_state.cutout, state.cutout)):
                    stop = sample
                    break
            accepted = stop-cursor
            temperature[cursor+1:stop+1] = sol.y[:-1, :accepted].T
            boundary_J[cursor+1:stop+1] = boundary_J[cursor] + sol.y[-1, :accepted]
            energy_Wh += state.delivered_W * accepted * step / 3600.
            applied_drive[cursor:stop] = drive_enabled
            cursor = stop

        if not np.all(np.isfinite(temperature)) or np.any(temperature <= 0.):
            raise RuntimeError(f"{hour.utc.isoformat()}: the integrator returned an invalid kelvin temperature.")
        delta_K = np.diff(temperature, axis=0)
        errors_W = (delta_K @ rover.capacity - np.diff(boundary_J)) / step
        hour_residuals_W.append(norm_inf(errors_W))
        max_energy_error_W = max(max_energy_error_W, hour_residuals_W[-1])
        integrated_hour_J.append(float(boundary_J[-1]))
        integrated_boundary_J += boundary_J[-1]
        temperature_K = temperature[-1].copy()
        samples.append(temperature_K)
        switches.append(state)
        minima.append(temperature.min(axis=0))
        maxima.append(temperature.max(axis=0))
        patch_Wh.append(energy_Wh)
        bank_peaks.append(peak_W)
        step_rates.append(np.max(np.abs(delta_K), axis=0)*60./step)

        # Keep both endpoints of every admitted step, including a sample that
        # can trigger drive denial for the interval immediately following it.
        drive_seconds = int(np.count_nonzero(applied_drive))*step
        drive_requested_s.append(3600 if drive_requested else 0)
        drive_admitted_s.append(drive_seconds)
        drive_Wh.append(drive_power_W * drive_seconds / 3600.)
        initial_drive.append(applied_drive[0])
        final_drive.append(applied_drive[-1])
        drive_samples = temperature[np.r_[applied_drive, False] | np.r_[False, applied_drive]]
        drive_minima.append(drive_samples.min(axis=0) if drive_seconds else np.full(rover.size, np.nan))
        drive_maxima.append(drive_samples.max(axis=0) if drive_seconds else np.full(rover.size, np.nan))

        # Charge eligibility uses the start of each lit control interval.
        # Actual charging also requires electrical surplus and available capacity.
        battery_K = temperature[:-1, B]
        can_charge = np.flatnonzero(
            (battery_K >= charge_min_K) & (battery_K <= charge_max_K)
            & (hour.beam_W_m2 > 0.) & (not hour.shadow)
        )
        charge_eligible_s.append(can_charge.size*step)
        if first_charge_hour is None and index >= shadow.stop and can_charge.size:
            first_charge_hour = index + clock_s[can_charge[0]]/3600.

        if first_ready_hour is None and lead_start <= index < shadow.start:
            ready = np.flatnonzero(model.drive_temperature_eligible(temperature[:-1]))
            if ready.size:
                first_ready_hour = index + clock_s[ready[0]]/3600.

    if max_energy_error_W > 1.25e-6:
        raise RuntimeError(f"Whole-rover boundary energy discrepancy {max_energy_error_W:.3e} W.")
    energy_error_J = float(rover.capacity @ (temperature_K-initial_K) - integrated_boundary_J)
    return Trace(
        first, np.asarray(samples), switches, np.asarray(minima), np.asarray(maxima),
        np.asarray(patch_Wh), np.asarray(bank_peaks), max_energy_error_W, energy_error_J,
        first_ready_hour, available_W, np.asarray(step_rates), counts,
        drive_requested_seconds=np.asarray(drive_requested_s),
        drive_admitted_seconds=np.asarray(drive_admitted_s),
        drive_blocked_seconds=np.asarray(drive_requested_s)-np.asarray(drive_admitted_s),
        drive_dissipation_Wh=np.asarray(drive_Wh),
        starting_drive_admitted=np.asarray(initial_drive),
        ending_drive_admitted=np.asarray(final_drive),
        admitted_minimum_K=np.asarray(drive_minima),
        admitted_maximum_K=np.asarray(drive_maxima),
        charge_eligible_seconds=np.asarray(charge_eligible_s),
        first_charge_eligible_hour_after_shadow=first_charge_hour,
        step_energy_residual_W=np.asarray(hour_residuals_W),
        integrated_boundary_heat_J=np.asarray(integrated_hour_J),
    )


def trapezoid_reference(model, hours, modes, shadow, initial, first=0, initial_switch=None, power=None, step=60, theta=.5):
    if step <= 0 or 3600 % step:
        raise ValueError("Use a time step that divides one hour.")
    if len(hours) != len(modes):
        raise ValueError("The duty cycle and heater schedule have different lengths.")
    if theta not in (.5, 1.):
        raise ValueError("Use theta=0.5 for trapezoidal integration or theta=1 for backward Euler.")
    rover = model.rover
    available = model.power_W if power is None else power
    t = initial.copy()
    state = model.initial_switch() if initial_switch is None else initial_switch
    samples, switches = [t.copy()], [state]
    minimum, maximum, energies, peaks, max_step_rates = [], [], [], [], []
    indices = np.diag_indices(rover.size)
    cap_over_dt = rover.capacity / step
    heat = np.zeros(rover.size)
    closure = integrated = 0.
    shadow_ready = None
    lead_start = shadow.start - model.control["lead_hours"]

    for i, (hour, mode) in enumerate(zip(hours, modes), first):
        boundary = rover.forcing(hour)
        rates = rover.residual(t, boundary)
        external = rover.external(t, boundary)
        if abs(rates.sum() - external) > 1e-8:
            raise RuntimeError("Internal heat flows must sum to zero over the rover.")
        hour_min, hour_max = t.copy(), t.copy()
        energy = np.zeros(len(model.corners))
        bank_peak = 0.
        max_step_rate = np.zeros(rover.size)
        for substep in range(3600 // step):
            state = model.switch(t, state, mode, available)
            heat[model.gearboxes] = state.delivered_W

            def residual(next_t):
                return (cap_over_dt * (next_t-t) - (1-theta)*rates
                        - theta*rover.residual(next_t, boundary) - heat)

            def jacobian(next_t):
                slope = -theta * rover.jacobian(next_t)
                slope[indices] += cap_over_dt
                return slope

            advanced = damped_newton(residual, jacobian, t, hour.utc.isoformat()).state_K
            next_external = rover.external(advanced, boundary)
            next_rates = rover.residual(advanced, boundary)
            bank_W = float(state.delivered_W.sum())
            boundary_work_J = ((1-theta)*external + theta*next_external + bank_W) * step
            stored_J = float(rover.capacity @ (advanced - t))
            closure = max(closure, abs(stored_J - boundary_work_J) / step)
            integrated += boundary_work_J
            energy += state.delivered_W * (step / 3600.)
            bank_peak = max(bank_peak, bank_W)
            max_step_rate = np.maximum(max_step_rate, np.abs(advanced-t)*60./step)
            if shadow_ready is None and lead_start <= i < shadow.start and model.drive_temperature_eligible(t):
                shadow_ready = i + substep * step / 3600.
            t, external = advanced, next_external
            rates = next_rates
            hour_min = np.minimum(hour_min, t)
            hour_max = np.maximum(hour_max, t)

        samples.append(t.copy())
        switches.append(state)
        minimum.append(hour_min)
        maximum.append(hour_max)
        energies.append(energy)
        peaks.append(bank_peak)
        max_step_rates.append(max_step_rate)
    if closure > 1.25e-6:
        raise RuntimeError(f"Whole-rover discrete energy discrepancy {closure:.3e} W.")
    net = float(rover.capacity @ (t-initial)) - integrated
    return Trace(first, np.asarray(samples), switches, np.asarray(minimum), np.asarray(maximum),
                 np.asarray(energies), np.asarray(peaks), closure, net, shadow_ready, available,
                 np.asarray(max_step_rates))


def rk4_without_heaters(model, hours, initial_K):
    """Independent 20 s RK4 spot check at identical fixed heat input (zero heater watts)."""
    rover = model.rover
    step = 20.
    t = initial_K.copy()
    for hour in hours:
        force = rover.forcing(hour)

        def rhs(temperature):
            return rover.residual(temperature, force) / rover.capacity

        for _ in range(180):
            k1 = rhs(t)
            k2 = rhs(t+step*k1/2)
            k3 = rhs(t+step*k2/2)
            k4 = rhs(t+step*k3)
            t += step*(k1+2*k2+2*k3+k4)/6
    return t


def verify_integration(cases, traces, shadow, step, method):
    case = cases[0]
    trace = traces[case.name]
    model = case.model
    dark = case.hours[shadow]
    modes = case.modes[shadow]
    entry = trace.states_K[shadow.start]
    zeropower = trajectory(model, dark, modes, shadow, entry,
                                    first=shadow.start, power=0., step=step, method=method)
    explicit = rk4_without_heaters(model, dark, entry)
    rk_delta = norm_inf(explicit - zeropower.states_K[-1])
    if rk_delta > .005:
        raise RuntimeError(f"Independent RK4 and SciPy shadow checks differ by {rk_delta:.3g} K.")
    pre = shadow.start - model.control["lead_hours"]
    sl = slice(pre, shadow.stop)
    initial = trace.states_K[pre]
    switch = trace.switch_state[pre]
    refined = trajectory(
        model, case.hours[sl], case.modes[sl], shadow, initial, first=pre, initial_switch=switch,
        step=step//2, method=method,
    )
    trapezoid = trapezoid_reference(
        model, case.hours[sl], case.modes[sl], shadow, initial, first=pre, initial_switch=switch, step=step,
    )
    low_bus = next(case for case in cases if case.name == "cold_survival_40K_low_bus")
    refined_low_bus = trajectory(
        low_bus.model, low_bus.hours, low_bus.modes, shadow, initial, first=pre, initial_switch=switch,
        power=low_bus.power_W, step=step//2, method=method,
    )
    low_bus_motor_C = float(refined_low_bus.minimum_K[:, model.motors].min()-K0)
    finer_min = refined.minimum_K[shadow.start-pre:].min(axis=0)
    base_min = trace.minimum_K[shadow].min(axis=0)
    near_floor = np.array(model.motors + model.gearboxes)
    legacy_min = trapezoid.minimum_K[shadow.start-pre:].min(axis=0)
    return {
        "rk4_20s_vs_scipy_passive_shadow_exit_difference_K": rk_delta,
        "halved_control_interval_shadow_MG_minimum_difference_K": norm_inf((finer_min-base_min)[near_floor]),
        "halved_control_interval_preheat_and_shadow_energy_delta_Wh": float(
            refined.patch_Wh.sum()-trace.patch_Wh[sl].sum()),
        "numpy_trapezoid_vs_scipy_shadow_MG_minimum_difference_K": norm_inf((legacy_min-base_min)[near_floor]),
        "numpy_trapezoid_minus_scipy_preheat_and_shadow_energy_Wh": float(
            trapezoid.patch_Wh.sum()-trace.patch_Wh[sl].sum()),
        "40K_low_bus_motor_minimum_at_halved_control_interval_C": low_bus_motor_C,
        "40K_low_bus_motor_cold_margin_at_halved_control_interval_C": (
            low_bus_motor_C-model.config["limits_C"]["motor_survival_min"]),
    }
