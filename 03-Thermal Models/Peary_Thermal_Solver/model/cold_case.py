"""C-OP cold operation and C-SURV terrain-shadow design cases."""

from __future__ import annotations

from dataclasses import replace
from math import sqrt

import numpy as np

from .case_support import Case, held_case, load_state, model_with_case_properties, prescribed_sunlit_hour
from .environment import colder_ground
from .hardware_sizing import fixed_resistance_patch_power


def _clean_finish(finish):
    alpha, emittance = finish
    return f"BOL radiator alpha={alpha:g}, epsilon={emittance:g}"


def build_cold_operating_cases(model, lit, ground_emissivity, basis):
    """Apply the cold sunlit boundary with clean radiator and anti-Sun heading."""
    rated = model.power_W
    cold_load = load_state(lit, basis["cold_W"], "C-OP")
    cold_record = min((h for h in lit if np.array_equal(h.loads_W, cold_load)), key=lambda h: h.terrain_K)
    z = cold_record.sun_body[2]
    anti_sun_record = replace(cold_record, sun_body=np.array([-sqrt(1-z*z), 0., z]))
    cold = prescribed_sunlit_hour(cold_record, basis["sunlit_forcing"]["cold"], basis["ground_albedo"],
                                  ground_emissivity, anti_sun=True)
    clean_finish = _clean_finish(basis["bol_finish"])
    cold_mli = basis["cold_warm_box_mli_eff"]
    cold_model = model_with_case_properties(model, radiator_finish=basis["bol_finish"], warm_box_mli_eff=cold_mli)
    cold_attitude = "Level with forward axis facing away from the Sun"
    return [
        held_case("cold_operational", cold_model, cold, cold_load, "Survival standby", rated,
                 "Case Matrix C6:H6", cold_attitude, f"{clean_finish} and warm-box MLI effective emittance {cold_mli:g}"),
        replace(held_case("cold_operational_passive", cold_model, cold, cold_load, "Survival standby", rated,
                         "Case Matrix C6:I6 passive retention check with all patches off",
                         cold_attitude, clean_finish), power_W=0.),
        held_case("cold_operational_mission_record", cold_model, anti_sun_record, cold_load, "Survival standby", rated,
                 "Historical coolest lit low-power record with C-OP yaw and clean radiator",
                 cold_attitude, clean_finish),
    ]


def build_cold_survival_cases(model, hours, modes, shadow, ground_emissivity, basis, level):
    """Keep the nominal preheat history and apply the 40 K terrain sensitivity."""
    lead = model.control["lead_hours"]
    rated = model.power_W
    pre = shadow.start - lead
    dark = hours[shadow]
    if not all(np.isclose(h.loads_W.sum(), basis["shadow_W"]) for h in dark):
        raise ValueError("Terrain-shadow equipment loads disagree with C-SURV in the workbook.")
    cold_K = basis["cold_sink_K"]
    if cold_K != model.config["sensitivities"]["shadow_terrain_K"]:
        raise ValueError("The workbook and v0.6 sensitivity configuration disagree on shadow terrain temperature.")
    cold_window = hours[pre:shadow.start] + [colder_ground(h, cold_K, ground_emissivity) for h in dark]
    if (basis["shadow_sun_W_m2"] != 0 or basis["shadow_elevation_deg"] != 0
            or any(not h.shadow or h.beam_W_m2 != 0 or h.terrain_albedo_exitance_W_m2 != 0 for h in dark)):
        raise ValueError("The C-SURV case and terrain mask must suppress direct solar and albedo.")
    shadow_model = model_with_case_properties(model, radiator_finish=basis["bol_finish"])
    low_voltage = model.config["sensitivities"]
    reduced = fixed_resistance_patch_power(rated, low_voltage)
    clean_finish = _clean_finish(basis["bol_finish"])
    return [
        Case("cold_survival_40K", shadow_model, cold_window, modes[pre:shadow.stop], rated,
             "Case Matrix C7:H7 with common nominal preheat starting state and regulated heater bank",
             level, clean_finish, pre),
        Case("cold_survival_40K_low_bus", shadow_model, cold_window, modes[pre:shadow.stop], reduced,
             "Case Matrix C7:H7 with common nominal preheat starting state and fixed-resistance low bus",
             level, clean_finish, pre),
    ]
