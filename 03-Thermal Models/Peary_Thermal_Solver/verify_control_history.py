"""Separate thermostat cadence in the prior mission and the 40 K low-bus trial."""

import csv
from pathlib import Path

import numpy as np

from model import heater_control, initial_conditions, mission_cases, transient
from model.constants import K0
from model.inputs import INPUTS


def minimum_c(state, nodes):
    return float(np.min(state[..., nodes])-K0)


def latch_vector(values):
    return "".join("1" if value else "0" for value in values)


def compare_cadences():
    model, hours, shadow, emittance = heater_control.setup()
    basis = mission_cases.read_case_matrix()
    cases = {case.name: case for case in mission_cases.build_cases(model, hours, shadow, emittance, basis)}
    mission = cases["mission_nominal"]
    low_bus = cases["cold_survival_40K_low_bus"]
    state_K = initial_conditions.prepare(model, hours, INPUTS/"deployment_temperatures.json").state_K
    first = low_bus.first
    shadow_entry = shadow.start-first
    lead = slice(0, shadow_entry)
    exposure = slice(shadow_entry, shadow.stop-first)
    nodes = model.rover.corner_indices[0]
    rows = []
    print(f"Replaying nominal history through h{first}", flush=True)
    for history_s in (60, 30):
        history = transient.trajectory(
            mission.model, mission.hours[:first], mission.modes[:first], shadow, state_K,
            power=mission.power_W, step=history_s, enforce_drive=mission.enforce_drive
        )
        initial = history.states_K[-1]
        latch = history.switch_state[-1]
        command = model.switch(initial, latch, low_bus.modes[0], low_bus.power_W)
        print(f"{history_s} s history h{first}: M {minimum_c(initial, model.motors):.6f} C, "
              f"G {minimum_c(initial, model.gearboxes):.6f} C, T {minimum_c(initial, model.wheels):.6f} C, "
              f"prior latch {latch_vector(latch.thermostat)}", flush=True)
        for stress_s in (60, 30, 15):
            stress = transient.trajectory(
                low_bus.model, low_bus.hours, low_bus.modes, shadow, initial,
                first=first, initial_switch=latch, power=low_bus.power_W, step=stress_s,
                enforce_drive=low_bus.enforce_drive
            )
            entry_K = stress.states_K[shadow_entry]
            entry_latch = stress.switch_state[shadow_entry]
            shadow_bank_Wh = stress.patch_Wh[exposure].sum(axis=1)
            full_bank_W = low_bus.power_W*len(model.corners)
            less_than_full = np.flatnonzero(shadow_bank_Wh < full_bank_W-1e-9)
            full_suffix_start = int(less_than_full[-1])+1 if less_than_full.size else 0
            shadow_worst = stress.minimum_K[exposure][:, model.motors].min(axis=1)
            motor_min_C = float(shadow_worst.min()-K0)
            print(f"{history_s:>2} s history, {stress_s:>2} s stress: h{shadow.start} "
                  f"M/G {minimum_c(entry_K, model.motors):.4f}/"
                  f"{minimum_c(entry_K, model.gearboxes):.4f} C, motor minimum {motor_min_C:.6f} C, "
                  f"shadow Wh {stress.patch_Wh[exposure].sum():.4f}", flush=True)
            rows.append({
                "history_controller_s": history_s,
                "stress_controller_s": stress_s,
                "history_end_mission_h": first,
                "rated_W_each": mission.power_W,
                "stress_W_each": low_bus.power_W,
                "ground_in_shadow_K": low_bus.hours[shadow_entry].terrain_K,
                "history_total_heater_Wh": float(history.patch_Wh.sum()),
                "h320_motor_min_C": minimum_c(initial, model.motors),
                "h320_gearbox_min_C": minimum_c(initial, model.gearboxes),
                "h320_wheel_min_C": minimum_c(initial, model.wheels),
                "h320_suspension_min_C": minimum_c(initial, model.suspension),
                "h320_inherited_thermostat_by_corner": latch_vector(latch.thermostat),
                "h320_inherited_cutout_by_corner": latch_vector(latch.cutout),
                "h320_updated_preheat_demand_by_corner": latch_vector(command.thermostat),
                "preheat_heater_Wh": float(stress.patch_Wh[lead].sum()),
                "h326_motor_min_C": minimum_c(entry_K, model.motors),
                "h326_gearbox_min_C": minimum_c(entry_K, model.gearboxes),
                "h326_wheel_min_C": minimum_c(entry_K, model.wheels),
                "h326_suspension_min_C": minimum_c(entry_K, model.suspension),
                "h326_inherited_thermostat_by_corner": latch_vector(entry_latch.thermostat),
                "last_preheat_hour_heater_Wh": float(stress.patch_Wh[shadow_entry-1].sum()),
                "first_shadow_hour_heater_Wh": float(shadow_bank_Wh[0]),
                "second_shadow_hour_heater_Wh": float(shadow_bank_Wh[1]),
                "third_shadow_hour_heater_Wh": float(shadow_bank_Wh[2]),
                "full_bank_on_until_exit_from_h": (shadow.start+full_suffix_start
                    if full_suffix_start < len(shadow_bank_Wh) else None),
                "shadow_heater_Wh": float(shadow_bank_Wh.sum()),
                "shadow_motor_min_C": motor_min_C,
                "shadow_gearbox_min_C": minimum_c(stress.minimum_K[exposure], model.gearboxes),
                "first_shadow_hour_containing_motor_min": shadow.start+int(shadow_worst.argmin()),
                "h336_front_left_motor_C": float(stress.states_K[-1, nodes["M"]]-K0),
                "h336_front_left_gearbox_C": float(stress.states_K[-1, nodes["G"]]-K0),
                "largest_step_energy_residual_W": stress.first_law_W,
            })
    return rows


if __name__ == "__main__":
    results = Path(__file__).resolve().parent/"results"
    results.mkdir(parents=True, exist_ok=True)
    rows = compare_cadences()
    with (results/"control_history_sensitivity.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
