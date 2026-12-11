"""H-OP, peak-payload and H-SAFE thermal design cases."""

from __future__ import annotations

import numpy as np

from .case_support import held_case, load_state, model_with_case_properties, prescribed_sunlit_hour
from .constants import C, E
from .radiation import sunlight_projection


def build_hot_cases(model, lit, ground_emissivity, basis, level, local):
    """Apply hot workbook conditions, coating variants, and the safe-mode slope."""
    rover = model.rover
    geo = rover.base.geo
    rated = model.power_W
    hot_record = max(lit, key=lambda h: h.beam_W_m2 * (geo.area[6:10] @ sunlight_projection(
        geo, h.sun_body, rover.vcfg["chassis_solar_projection"])[6:10]))
    science = max(lit, key=lambda h: h.loads_W[E])
    drive = max(lit, key=lambda h: h.loads_W[C])
    combined = science.loads_W.copy()
    combined[C] = drive.loads_W[C]
    if not np.isclose(combined.sum(), basis["hot_W"]):
        raise ValueError("Peak traverse plus science loads disagree with H-OP in the workbook.")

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
    cases = [
        held_case("hot_operational", eol, hot, combined, "Drive", rated,
                 hot_source + " for the undusted comparison", level, eol_finish),
        held_case("hot_operational_dust", dusty, hot, combined, "Drive", rated,
                 hot_source + " with the H5 dust finish", level, dust_finish),
        held_case("hot_operational_mission_record", model, hot_record, combined, "Drive", rated,
                 "Historical strongest-radiator-Sun record and H-OP combined load", level, local),
        held_case("hot_operational_dust_mission_record", dusty, hot_record, combined, "Drive", rated,
                 "Historical strongest-radiator-Sun record and H-OP combined load with dust", level, dust_finish),
        held_case("peak_payload", dusty, hot_record, science.loads_W, "Survival standby", rated,
                 "Peak science load at the selected hot illumination with the dusty radiator", level, dust_finish),
    ]

    # The shared local slope tangent remains the ground plane in rover coordinates.
    slope_deg = basis["safe_slope_deg"]
    safe = prescribed_sunlit_hour(hot_record, prescribed["safe"], ground_albedo, ground_emissivity, slope_deg=slope_deg)
    safe_load = load_state(lit, basis["safe_W"], "H-SAFE")
    safe_case = held_case("hot_survival_slope", eol, safe, safe_load, "Survival standby", rated,
                          "Case Matrix C8:H8 with azimuth from peak recorded radiator incidence",
                          f"{slope_deg:g}° sunward slope with the rover parallel to local terrain", eol_finish)

    return cases, safe_case
