"""Heater schedules, temperature extrema, and energy totals."""

from datetime import timedelta

import numpy as np

from model.constants import A, B, C, E, K0, W

from .csv_output import write_csv


def summary(model, trace, shadow, modes):
    limits = model.config["limits_C"]
    idx = {"C": [C], "M": model.motors, "G": model.gearboxes,
           "B": [B], "E": [E], "W": [W], "A": [A]}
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
            "C_min_C": float(trace.minimum_K[i,C]-K0),
            "M_min_C": float(np.min(trace.minimum_K[i,model.motors])-K0),
            "G_min_C": float(np.min(trace.minimum_K[i,model.gearboxes])-K0),
            "B_min_C": float(trace.minimum_K[i,B]-K0),
        }
    write_csv(path / "heater_schedule_360h.csv", (record(i,h,m) for i,(h,m) in enumerate(zip(hours,modes))))

    def temperature_record(i, t):
        state = trace.switch_state[i]
        if i < len(modes):
            state = model.switch(t, state, modes[i], trace.available_W_each)
        patches = model.patch_temperature(t, state.delivered_W)
        return {"elapsed_h": i, "utc": (hours[0].utc + timedelta(hours=i)).isoformat(),
                **{name+"_C": float(value-K0) for name,value in zip(model.rover.names, t)},
                **{f"H_patch_{name}_C": float(value-K0) for name,value in zip(model.corners, patches)}}

    write_csv(path / "mission_temperatures_361.csv", (
        temperature_record(i, t) for i, t in enumerate(trace.states_K)
    ))
