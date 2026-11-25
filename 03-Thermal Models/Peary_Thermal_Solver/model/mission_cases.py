"""Chronological mission and fixed hot, cold, and shadow design cases."""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass, replace
from math import cos, radians, sin, sqrt
import re

import numpy as np
from openpyxl import load_workbook

from .constants import C, E
from .environment import colder_ground, repeat_hour
from .hardware_sizing import fixed_resistance_patch_power
from .heater_control import HeaterNetwork, heater_modes
from .inputs import INPUTS, cell, illumination_path
from .radiation import sunlight_projection


@dataclass(frozen=True)
class Case:
    name: str
    model: HeaterNetwork
    hours: list
    modes: list[str]
    power_W: float
    source: str
    attitude: str
    optics: str
    first: int = 0
    enforce_drive: bool = True


def embedded_number(sheet, address, pattern):
    """Read a scalar embedded in the case matrix's documented text."""
    value = str(sheet[address].value).replace("−", "-").replace("≤", "<=").replace("≥", ">=")
    match = re.search(pattern, value)
    if match is None:
        raise ValueError(f"Missing expected numeric value in {sheet.title}!{address}.")
    return float(match.group(1))


def read_case_matrix():
    """Read the v0.6 workbook's stress-case inputs and reference results."""
    geometry_file = INPUTS / "ROVER_GEOMETRY_Peary_2028_v06.xlsx"
    environment_file = illumination_path()
    with (
        closing(load_workbook(geometry_file, read_only=True, data_only=True)) as book,
        closing(load_workbook(environment_file, read_only=True, data_only=True)) as environment,
    ):
        matrix = book["7. Env Design Case Matrix"]
        active_limits = book["19. Active Limits and Control"]
        placement = book["18. Active Heater Geometry"]
        ground_albedo = cell(environment["SOLAR ELVATION DATA"], "K1")
        if not 0 <= ground_albedo <= 1:
            raise ValueError("Illumination workbook ground albedo must be in [0, 1].")
        scalar = r"([+-]?\d+(?:\.\d+)?)"

        def in_text(address, prefix, suffix=""):
            return embedded_number(matrix, address, prefix + scalar + suffix)

        sunlit = {name: tuple(cell(matrix, f"{col}{row}") for col in "CDE")
                  for name, row in (("hot", 5), ("cold", 6), ("safe", 8))}
        return {
            "sunlit_forcing": sunlit,
            "ground_albedo": ground_albedo,
            "hot_W": cell(matrix, "G5"),
            "cold_W": cell(matrix, "G6"),
            "shadow_sun_W_m2": cell(matrix, "C7"),
            "shadow_elevation_deg": cell(matrix, "D7"),
            "cold_sink_K": cell(matrix, "E7"),
            "shadow_W": cell(matrix, "G7"),
            "safe_W": cell(matrix, "G8"),
            "safe_slope_deg": in_text("F8", r"", r"° slope"),
            "eol_finish": (in_text("H5", r"alpha="), in_text("H5", r"eps=")),
            "dust_alpha": in_text("H5", r"dust \(alpha="),
            "bol_finish": (in_text("H6", r"alpha="), in_text("H6", r"eps=")),
            "cold_warm_box_mli_eff": in_text("H6", r"eps\*="),
            "transition_warm_box_mli_eff": in_text("H9", r"eps\*="),
            "case_criteria": {matrix[f"A{row}"].value: str(matrix[f"J{row}"].value)
                              for row in range(5, 10)},
            "hot_targets_C": {"B": in_text("J5", r"Battery <=\s*", "°C"),
                              "E": in_text("J5", r"Electronics <=\s*", "°C")},
            "cold_targets_C": {"B": in_text("J6", r"Battery >=\s*", "°C"),
                               "E": in_text("J6", r"Electronics >=\s*", "°C")},
            "shadow_design_target_C": in_text("J7", r"Battery >=\s*", "°C"),
            "shadow_design_energy_fraction": in_text("J7", r"heater energy <=\s*", "%") / 100.,
            "safe_design_ceiling_C": in_text("J8", r"max \(", "°C"),
            "reference_limits": [cell(active_limits, f"B{i}") for i in (6, 7, 8)],
            "reference_minima": [cell(active_limits, f"C{i}") for i in (6, 7, 8)],
            "reference_total_kWh": cell(active_limits, "E19"),
            "patch_W": [cell(placement, f"I{i}") for i in range(6, 10)],
            "patch_bond_R_K_W": cell(placement, "J6"),
            "drive_minima": [cell(active_limits, f"F{i}") for i in (7, 8)],
            "switch_points": [cell(active_limits, f"{col}{row}")
                              for row in (12, 16) for col in "CD"],
            "legacy_transition_rate_C_min": in_text("J9", r">\s*", "°C/min"),
        }


def model_with_case_properties(model, *, radiator_finish=None, warm_box_mli_eff=None):
    """Change only the optical properties explicitly identified for a case."""
    rover = model.rover
    geometry = rover.base.geo
    if radiator_finish is not None:
        alpha, emissivity = radiator_finish
        if not 0 <= alpha <= 1 or not 0 < emissivity <= 1:
            raise ValueError("Case radiator requires a physical absorptance and emittance.")
        solar_alpha = geometry.solar_alpha.copy()
        ir_eps = geometry.ir_eps.copy()
        solar_alpha[6:10] = alpha
        ir_eps[6:10] = emissivity
        geometry = replace(geometry, solar_alpha=solar_alpha, ir_eps=ir_eps)
    if warm_box_mli_eff is not None:
        if not 0 < warm_box_mli_eff <= 1:
            raise ValueError("Case warm-box MLI effective emittance must be in (0, 1].")
        geometry = replace(geometry, design=replace(geometry.design, mli_eff=warm_box_mli_eff))
    return HeaterNetwork(model.config, geometry, rover.vcfg, rover.cfg)


def prescribed_sunlit_hour(reference, forcing, ground_albedo, ground_emissivity, *, slope_deg=0., anti_sun=False):
    """Apply matrix irradiance, terrain and yaw using a recorded azimuth when needed."""
    beam, elevation_deg, terrain_K = forcing
    elevation_deg += slope_deg
    if beam <= 0 or terrain_K <= 0 or not 0 < elevation_deg < 90:
        raise ValueError("A prescribed sunlit case requires positive beam and terrain and a nonvertical Sun.")
    if anti_sun:
        azimuth = np.array([-1., 0.])
    else:
        horizontal = reference.sun_body[:2]
        length = np.linalg.norm(horizontal)
        if length <= np.finfo(float).eps:
            raise ValueError("The vertical reference Sun has no azimuth for the requested case.")
        azimuth = horizontal / length
    elevation = radians(elevation_deg)
    sun = np.r_[azimuth*cos(elevation), sin(elevation)]
    return replace(colder_ground(reference, terrain_K, ground_emissivity),
                   beam_W_m2=beam, sun_body=sun,
                   terrain_albedo_exitance_W_m2=ground_albedo*beam*sun[2])


def load_state(hours, total_W, label):
    matches = {tuple(hour.loads_W) for hour in hours if np.isclose(hour.loads_W.sum(), total_W)}
    if len(matches) != 1:
        raise ValueError(f"{label}: expected one {total_W:g} W node allocation, found {len(matches)}.")
    return np.array(matches.pop())


def build_cases(model, hours, shadow, ground_emissivity, basis):
    config_limits = model.config["limits_C"]
    user_limits = [config_limits[key] for key in ("exposed_frame_survival_min", "motor_survival_min",
                                                  "gearbox_survival_min")]
    if user_limits != basis["reference_limits"]:
        raise ValueError("The active v0.6 worksheet and heater configuration disagree on the three survival limits.")
    setpoints = [model.control[name] for name in ("drive_and_shadow_on_C", "drive_and_shadow_off_C",
                                                 "survival_on_C", "survival_off_C")]
    if (basis["switch_points"] != setpoints or basis["drive_minima"] != [config_limits["drive_min"]]*2
            or basis["patch_W"] != [model.power_W]*4
            or not np.isclose(basis["patch_bond_R_K_W"], model.bond_R, rtol=1e-10)):
        raise ValueError("Patch power, bond resistance, drive limit or thermostat points disagree with the v0.6 sheet.")

    r = model.rover
    geo = r.base.geo
    lead = model.control["lead_hours"]
    modes = heater_modes(hours, shadow, lead)
    rated = model.power_W
    local = "v0.6 surface finishes"
    level = "Level rover facing north"
    cases = [
        Case("mission_nominal", model, hours, modes, rated, "360 hourly records and their terrain mask", level, local),
        Case("mission_passive", model, hours, modes, 0.,
             "Same forcing and deployment, prescribed loads, patch bank off from h0",
             level, local, enforce_drive=False),
    ]
    trans_mli = basis["transition_warm_box_mli_eff"]
    cases.append(Case("mission_trans_mli_sensitivity", model_with_case_properties(model, warm_box_mli_eff=trans_mli),
                      hours, modes, rated, "Same 360 mission records with blanket emittance from Case Matrix H9",
                      level, f"Nominal surfaces with warm-box MLI effective emittance {trans_mli:g}"))

    lit = [h for h in hours if not h.shadow and h.beam_W_m2 > 0]
    hot_record = max(lit, key=lambda h: h.beam_W_m2 * (geo.area[6:10] @ sunlight_projection(
        geo, h.sun_body, r.vcfg["chassis_solar_projection"])[6:10]))
    science = max(lit, key=lambda h: h.loads_W[E])
    drive = max(lit, key=lambda h: h.loads_W[C])
    combined = science.loads_W.copy()
    combined[C] = drive.loads_W[C]
    if not np.isclose(combined.sum(), basis["hot_W"]):
        raise ValueError("Peak traverse plus science loads disagree with H-OP in the workbook.")

    def repeated(name, current, hour, loads, mode, source, attitude, optics):
        held = repeat_hour(replace(hour, mode=name, loads_W=loads), 36)
        return Case(name, current, held, [mode]*len(held), rated, source, attitude, optics)

    eol_alpha, eol_eps = basis["eol_finish"]
    dust_alpha = basis["dust_alpha"]
    if not np.isclose(dust_alpha, geo.dusty_radiator_alpha):
        raise ValueError("H-OP dust absorptance disagrees with the radiator coating table.")
    eol = model_with_case_properties(model, radiator_finish=basis["eol_finish"])
    dusty = model_with_case_properties(model, radiator_finish=(dust_alpha, eol_eps))
    eol_finish = f"EOL radiator alpha={eol_alpha:g}, epsilon={eol_eps:g}"
    dust_finish = f"Dusty EOL radiator alpha={dust_alpha:g}, epsilon={eol_eps:g}"
    ground_albedo = basis["ground_albedo"]
    prescribed = basis["sunlit_forcing"]
    hot = prescribed_sunlit_hour(hot_record, prescribed["hot"], ground_albedo, ground_emissivity)
    hot_source = "Case Matrix C5:E5 and G5 with azimuth from peak recorded radiator incidence"
    cases.extend([
        repeated("hot_operational", eol, hot, combined, "Drive",
                 hot_source + " for the undusted comparison", level, eol_finish),
        repeated("hot_operational_dust", dusty, hot, combined, "Drive",
                 hot_source + " with the H5 dust finish", level, dust_finish),
        repeated("hot_operational_mission_record", model, hot_record, combined, "Drive",
                 "Historical strongest-radiator-Sun record and H-OP combined load", level, local),
        repeated("hot_operational_dust_mission_record", dusty, hot_record, combined, "Drive",
                 "Historical strongest-radiator-Sun record and H-OP combined load with dust", level, dust_finish),
        repeated("peak_payload", dusty, hot_record, science.loads_W, "Survival standby",
                 "Peak science load at the selected hot illumination with the dusty radiator", level, dust_finish),
    ])

    cold_load = load_state(lit, basis["cold_W"], "C-OP")
    cold_record = min((h for h in lit if np.array_equal(h.loads_W, cold_load)), key=lambda h: h.terrain_K)
    z = cold_record.sun_body[2]
    anti_sun_record = replace(cold_record, sun_body=np.array([-sqrt(1-z*z), 0., z]))
    cold = prescribed_sunlit_hour(cold_record, prescribed["cold"], ground_albedo, ground_emissivity, anti_sun=True)
    clean_alpha, clean_eps = basis["bol_finish"]
    clean_finish = f"BOL radiator alpha={clean_alpha:g}, epsilon={clean_eps:g}"
    cold_mli = basis["cold_warm_box_mli_eff"]
    cold_model = model_with_case_properties(model, radiator_finish=basis["bol_finish"], warm_box_mli_eff=cold_mli)
    cold_attitude = "Level with forward axis facing away from the Sun"
    cases.extend([
        repeated("cold_operational", cold_model, cold, cold_load, "Survival standby",
                 "Case Matrix C6:H6", cold_attitude, f"{clean_finish} and warm-box MLI effective emittance {cold_mli:g}"),
        replace(repeated("cold_operational_passive", cold_model, cold, cold_load, "Survival standby",
                         "Case Matrix C6:I6 passive retention check with all patches off",
                         cold_attitude, clean_finish), power_W=0.),
        repeated("cold_operational_mission_record", cold_model, anti_sun_record, cold_load, "Survival standby",
                 "Historical coolest lit low-power record with C-OP yaw and clean radiator",
                 cold_attitude, clean_finish),
    ])

    # The shared local slope tangent remains the ground plane in rover coordinates.
    slope_deg = basis["safe_slope_deg"]
    safe = prescribed_sunlit_hour(hot_record, prescribed["safe"], ground_albedo, ground_emissivity, slope_deg=slope_deg)
    safe_load = load_state(lit, basis["safe_W"], "H-SAFE")
    cases.append(repeated("hot_survival_slope", eol, safe, safe_load, "Survival standby",
                          "Case Matrix C8:H8 with azimuth from peak recorded radiator incidence",
                          f"{slope_deg:g}° sunward slope with the rover parallel to local terrain", eol_finish))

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
    cases.extend([
        Case("cold_survival_40K", shadow_model, cold_window, modes[pre:shadow.stop], rated,
             "Case Matrix C7:H7 with common nominal preheat starting state and regulated heater bank",
             level, clean_finish, pre),
        Case("cold_survival_40K_low_bus", shadow_model, cold_window, modes[pre:shadow.stop], reduced,
             "Case Matrix C7:H7 with common nominal preheat starting state and fixed-resistance low bus",
             level, clean_finish, pre),
    ])
    return cases
