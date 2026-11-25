"""Peary v0.6 thermal model with four controlled gearbox patch heaters."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import timedelta
import json
from pathlib import Path
import sys

import numpy as np


HERE = Path(__file__).resolve().parent
V05 = HERE / "v05_base"
if not V05.is_dir():
    V05 = HERE.parent / "2026-11-18_mobility_housings_v05"
sys.path.insert(0, str(V05))
import mobility_network as v05

v04 = v05.v04
K0 = v04.K0


def read_json(path):
    return json.loads(path.read_text(encoding="utf8"))


def project_input(filename, section):
    """Find an input in the standalone package or the organized repository."""
    solver_root = HERE.parent
    packaged = solver_root / "inputs" / filename
    if packaged.is_file():
        return packaged
    organized = solver_root.parent.parent / section / filename
    if organized.is_file():
        return organized
    raise FileNotFoundError(f"Required input {filename!r} was not found at {packaged} or {organized}.")


def illumination_path():
    return project_input("Copy of Environment and illumination DATAA.xlsx", "02-Luner Environment")


@dataclass
class SwitchState:
    thermostat: np.ndarray
    cutout: np.ndarray
    delivered_W: np.ndarray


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


def without_drive_load(hour):
    """Retain the requested mode and all environmental and non-drive loads."""
    loads = hour.loads_W.copy()
    loads[v04.C] = 0.
    return replace(hour, loads_W=loads)


class HeaterNetwork:
    """Add four zero-storage heater nodes and lead paths to the v0.5 rover."""

    def __init__(self, config, geometry, v04_config, mobility):
        self.config = config
        self.rover = v05.Rover(geometry, v04_config, mobility,
                              mobility["screening"]["mli_eff_nominal"])
        self.corners = self.rover.corners
        self.motors = [idx["M"] for idx in self.rover.corner_indices]
        self.gearboxes = [idx["G"] for idx in self.rover.corner_indices]
        self.drive_nodes = self.motors + self.gearboxes
        limits = config["limits_C"]
        self.drive_limits_K = (K0 + limits["drive_min"], K0 + limits["drive_max"])
        self.suspension = [idx["S"] for idx in self.rover.corner_indices]
        self.wheels = [idx["T"] for idx in self.rover.corner_indices]
        self.control = config["control"]
        patch = config["patch"]
        self.power_W = float(patch["delivered_W_each"])
        self.area_m2 = patch["arc_width_mm"] * patch["axial_length_mm"] * 1e-6
        self.bond_R = patch["bond_thickness_mm"] * 1e-3 / (patch["bond_k_W_mK"] * self.area_m2)
        wire = config["heater_leads"]
        lead_R = (wire["length_per_conductor_mm"] * 1e-3 /
                  (wire["copper_k_W_mK"] * wire["area_per_conductor_mm2"] * 1e-6) +
                  wire["termination_R_K_W_each"])
        self.lead_G = wire["conductors_per_patch"] / lead_R
        for gearbox, suspension in zip(self.gearboxes, self.suspension):
            self.rover.base.add_edge(self.rover.linear, gearbox, suspension, self.lead_G)

    def thresholds(self, heater_mode):
        prefix = "survival" if heater_mode == "Survival standby" else "drive_and_shadow"
        return self.control[prefix + "_on_C"], self.control[prefix + "_off_C"]

    def initial_switch(self):
        return SwitchState(np.zeros(len(self.corners), dtype=bool),
                           np.zeros(len(self.corners), dtype=bool), np.zeros(len(self.corners)))

    def drive_temperature_eligible(self, t):
        """Require both housings at every corner to meet the drive range."""
        housing_K = t[..., self.drive_nodes]
        lower_K, upper_K = self.drive_limits_K
        return np.all((housing_K >= lower_K) & (housing_K <= upper_K), axis=-1)

    def switch(self, t, last, heater_mode, available_W_each):
        gearbox = t[self.gearboxes] - K0
        measurement = np.minimum(t[self.motors] - K0, gearbox)
        on, off = self.thresholds(heater_mode)
        demand = np.where(measurement <= on, True, np.where(measurement >= off, False, last.thermostat))
        high = np.where(gearbox >= self.control["cutout_trip_C"], True,
                        np.where(gearbox <= self.control["cutout_reset_C"], False, last.cutout))
        delivered = available_W_each * (demand & ~high)
        return SwitchState(demand, high, delivered)

    def patch_temperature(self, t, delivered_W):
        # At each zero-storage patch node, Q_elec=(T_H-T_G)/R_bond.
        return t[self.gearboxes] + delivered_W * self.bond_R


def heater_modes(hours, shadow, lead):
    drive = {i for i, hour in enumerate(hours) if hour.mode == "traverse"}
    ahead = {i for start in drive for i in range(max(0, start - lead), start)}
    result = []
    for i in range(len(hours)):
        if i in drive:
            mode = "Drive"
        elif shadow.start <= i < shadow.stop:
            mode = "Shadow hold"
        elif shadow.start - lead <= i < shadow.start:
            mode = "Shadow preheat"
        elif i in ahead:
            mode = "Drive preheat"
        else:
            mode = "Survival standby"
        result.append(mode)
    return result


def solve(model, hours, modes, shadow, initial, first=0, initial_switch=None, power=None, step=60, theta=.5):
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

            advanced = v04.damped_newton(residual, jacobian, t, hour.utc.isoformat()).state_K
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


def setup():
    source = HERE.parent / "inputs"
    config = read_json(source / "heater_configuration.json")
    mobility = read_json(source / "mobility_inputs.json")
    base_config = read_json(source / "screening_assumptions.json")
    geo = v04.read_geometry(source / "ROVER_GEOMETRY_Peary_2028_v06.xlsx", base_config)
    hours, shadow, emissivity = v04.read_environment(
        illumination_path(), geo,
    )
    model = HeaterNetwork(config, geo, base_config, mobility)
    return model, hours, shadow, emissivity


def summary(model, trace, shadow, modes):
    limits = model.config["limits_C"]
    idx = {"C": [v04.C], "M": model.motors, "G": model.gearboxes,
           "B": [v04.B], "E": [v04.E], "W": [v04.W], "A": [v04.A]}
    sl = slice(shadow.start-trace.first_hour, shadow.stop-trace.first_hour)
    drive_mask = np.asarray(modes) == "Drive"

    def minimum(indices, sample=slice(None)):
        return float(np.min(trace.minimum_K[sample, :][:, indices]) - K0)

    def maximum(indices, sample=slice(None)):
        return float(np.max(trace.maximum_K[sample, :][:, indices]) - K0)

    survival_limit = {"C": limits["exposed_frame_survival_min"], "M": limits["motor_survival_min"],
                      "G": limits["gearbox_survival_min"]}
    margins = {letter: minimum(idx[letter]) - floor for letter, floor in survival_limit.items()}
    drive_min = ({letter: minimum(idx[letter], drive_mask) for letter in "MG"} if drive_mask.any() else {})
    drive_max = ({letter: maximum(idx[letter], drive_mask) for letter in "MG"} if drive_mask.any() else {})
    patch_hours = (trace.patch_Wh.sum(axis=0)/trace.available_W_each if trace.available_W_each > 0.
                   else np.zeros(len(model.corners)))
    return {
        "first_hour": trace.first_hour, "last_hour": trace.first_hour + len(modes),
        "minimum_C": {k: minimum(v) for k,v in idx.items()},
        "maximum_C": {k: maximum(v) for k,v in idx.items()},
        "shadow_minimum_C": {k: minimum(v, sl) for k,v in idx.items()},
        "shadow_exit_C": {k: float(np.min(trace.states_K[sl.stop, v]) - K0) for k,v in idx.items()},
        "drive_minimum_C": drive_min, "drive_maximum_C": drive_max,
        "drive_intervals_h": int(drive_mask.sum()),
        "survival_cold_margins_C": margins,
        "survival_pass": {k: margin >= 0 and (k == "C" or maximum(idx[k]) <= limits["mobility_survival_max"])
                          for k, margin in margins.items()},
        "drive_pass": {k: t >= limits["drive_min"] and drive_max[k] <= limits["drive_max"]
                       for k,t in drive_min.items()},
        "heater_total_Wh": float(trace.patch_Wh.sum()),
        "heater_shadow_Wh": float(trace.patch_Wh[sl].sum()),
        "heater_shadow_preheat_Wh": float(trace.patch_Wh[
            sl.start-model.control["lead_hours"]:sl.start].sum()),
        "heater_peak_delivered_W": float(trace.bank_peak_W.max()),
        "patch_on_hours_each": dict(zip(model.corners, map(float, patch_hours))),
        "max_step_energy_discrepancy_W": trace.first_law_W,
        "integrated_energy_discrepancy_J": trace.first_law_J,
        "first_shadow_ready_hour": trace.first_shadow_ready_h,
    }


def mode_totals(modes, trace, rated_each_W):
    result = []
    for mode in ("Drive preheat", "Drive", "Shadow preheat", "Shadow hold", "Survival standby"):
        mask = np.asarray(modes) == mode
        energy = float(trace.patch_Wh[mask].sum())
        result.append({"heater_mode": mode, "scheduled_h": int(mask.sum()),
                       "bank_Wh": energy, "full_bank_equivalent_on_h": energy / (4*rated_each_W)})
    return result


def write_schedule(path, model, hours, modes, trace):
    def record(i, hour, mode):
        on, off = model.thresholds(mode)
        patch_energy = trace.patch_Wh[i]
        return {
            "elapsed_h": i, "utc_from": hour.utc.isoformat(), "rover_mode": hour.mode, "heater_mode": mode,
            "on_below_C": on, "off_at_C": off, "bank_Wh": float(patch_energy.sum()),
            **{f"on_minutes_{name}": float(e*60./model.power_W) for name,e in zip(model.corners,patch_energy)},
            "C_min_C": float(trace.minimum_K[i,v04.C]-K0),
            "M_min_C": float(np.min(trace.minimum_K[i,model.motors])-K0),
            "G_min_C": float(np.min(trace.minimum_K[i,model.gearboxes])-K0),
            "B_min_C": float(trace.minimum_K[i,v04.B]-K0),
        }
    v04.write_csv(path / "heater_schedule_360h.csv", (record(i,h,m) for i,(h,m) in enumerate(zip(hours,modes))))

    def temperature_record(i, t):
        state = trace.switch_state[i]
        if i < len(modes):
            state = model.switch(t, state, modes[i], trace.available_W_each)
        patches = model.patch_temperature(t, state.delivered_W)
        return {"elapsed_h": i, "utc": (hours[0].utc + timedelta(hours=i)).isoformat(),
                **{name+"_C": float(value-K0) for name,value in zip(model.rover.names, t)},
                **{f"H_patch_{name}_C": float(value-K0) for name,value in zip(model.corners, patches)}}

    v04.write_csv(path / "mission_temperatures_361.csv", (
        temperature_record(i, t) for i, t in enumerate(trace.states_K)
    ))
