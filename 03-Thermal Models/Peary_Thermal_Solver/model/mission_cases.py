"""Read the workbook case matrix and assemble cases in reporting order."""

from __future__ import annotations

from contextlib import closing
import re

import numpy as np
from openpyxl import load_workbook

from .case_support import Case
from .cold_case import build_cold_operating_cases, build_cold_survival_cases
from .heater_control import heater_modes
from .hot_case import build_hot_cases
from .inputs import INPUTS, cell, illumination_path
from .transit_case import build_transition_case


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
    cases.append(build_transition_case(model, hours, modes, basis, level))
    lit = [hour for hour in hours if not hour.shadow and hour.beam_W_m2 > 0]
    hot_cases, hot_survival = build_hot_cases(model, lit, ground_emissivity, basis, level, local)
    cases.extend(hot_cases)
    cases.extend(build_cold_operating_cases(model, lit, ground_emissivity, basis))
    cases.append(hot_survival)
    cases.extend(build_cold_survival_cases(model, hours, modes, shadow, ground_emissivity, basis, level))
    return cases
