"""Shared inputs and boundaries for thermal design cases."""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import cos, radians, sin

import numpy as np

from .environment import colder_ground, repeat_hour
from .heater_control import HeaterNetwork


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


def held_case(name, model, hour, loads, mode, power_W, source, attitude, optics):
    """Hold a workbook design condition for the existing 36-hour comparison."""
    held = repeat_hour(replace(hour, mode=name, loads_W=loads), 36)
    return Case(name, model, held, [mode]*len(held), power_W, source, attitude, optics)
