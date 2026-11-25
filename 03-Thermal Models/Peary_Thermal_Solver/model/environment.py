"""Illumination, terrain shadow, and duty-cycle heat sources."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
from openpyxl import load_workbook

from .constants import B, C, E, N_NODES, SIGMA
from .inputs import number, time_utc

if TYPE_CHECKING:
    from .geometry import Geometry


@dataclass(frozen=True)
class Hour:
    utc: datetime
    sun_body: np.ndarray
    beam_W_m2: float
    terrain_K: float
    terrain_albedo_exitance_W_m2: float
    terrain_ir_exitance_W_m2: float
    shadow: bool
    mode: str
    loads_W: np.ndarray


def loads_to_nodes(values) -> np.ndarray:
    loads = np.zeros(N_NODES)
    loads[[B, E, C]] = values
    if not np.all(np.isfinite(loads)) or np.any(loads < 0):
        raise ValueError("Mode dissipation must be finite and nonnegative.")
    return loads


def mode_name(values, phase) -> str:
    if phase == "Shadow":
        return "powered terrain shadow"
    if values[2] > 0:
        return "traverse"
    if values[1] > 50:
        return "science and sampling"
    if values == (5, 25, 0):
        return "communications / recovery"
    if values[0] > 0:
        return "standby"
    return "safe mode"


def read_environment(path: Path, geometry: Geometry) -> tuple[list[Hour], slice, float]:
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        ephemeris = wb["SOLAR ELVATION DATA"]
        mask_sheet = next(s for s in wb if s.title.strip() == "Shadow Time History")
        count = len(geometry.schedule)
        solar_rows = list(ephemeris.iter_rows(min_row=9,max_row=9+count,max_col=16,values_only=True))
        shadow_rows = list(mask_sheet.iter_rows(min_row=2,max_row=1+count,max_col=8,values_only=True))
        if len(solar_rows) != count+1 or len(shadow_rows) != count:
            raise ValueError("The mission requires 361 Sun samples and 360 one-hour exposure intervals.")
        hours = []
        for i, ((mode,loads), raw, mask) in enumerate(zip(geometry.schedule,solar_rows,shadow_rows)):
            stamp = geometry.mission_start+timedelta(hours=i)
            for value in (raw[0],mask[0]):
                if abs((time_utc(value)-stamp).total_seconds()) > .31:
                    raise ValueError(f"Illumination and duty cycle timestamps disagree at {stamp}.")
            shadow = mask[1] == 0
            if mask[1] not in (0,1) or (mode=="powered terrain shadow") != shadow:
                raise ValueError(f"The mission schedule and terrain shadow mask disagree at {stamp}.")
            if raw[6] not in (0,1):
                raise ValueError(f"Invalid raw Sun visibility at {stamp}.")
            # For a level rover pointed north, +X is north and +Y is west.
            sun = np.array([raw[13],-raw[12],raw[14]],dtype=float)
            if abs(sun@sun-1)>1e-8 or not np.all(np.isfinite(sun)):
                raise ValueError(f"Non-unit Sun vector at {stamp}.")
            beam = number(raw[5],f"direct-normal solar at {stamp}")*raw[6]*mask[1]
            ground, albedo, ir = (mask[4],mask[3],mask[5]) if shadow else raw[9:12]
            terrain = [number(v,f"terrain forcing at {stamp}") for v in (ground,albedo,ir)]
            if beam < 0 or terrain[0] <= 0 or min(terrain[1:]) < 0:
                raise ValueError(f"Unphysical environment at {stamp}.")
            if shadow and mask[6] is not None and not np.isclose(loads.sum(), mask[6]):
                raise ValueError(f"Shadow-node heat allocation disagrees at {stamp}.")
            hours.append(Hour(stamp,sun,beam,*terrain,shadow,mode,loads))
        endpoint = geometry.mission_start + timedelta(hours=count)
        if abs((time_utc(solar_rows[-1][0])-endpoint).total_seconds()) > .31:
            raise ValueError("The final Sun sample does not close the 360-hour mission.")
        indices = [i for i,hour in enumerate(hours) if hour.shadow]
        if len(indices) != 10 or indices != list(range(indices[0],indices[0]+10)):
            raise ValueError("Expected one continuous ten-hour terrain-shadow event.")
        # Spreadsheet timestamps are normalized to exact UTC hours.
        return hours, slice(indices[0],indices[-1]+1), float(ephemeris["K2"].value)
    finally:
        wb.close()


def colder_ground(hour: Hour,terrain_K: float,epsilon_g: float) -> Hour:
    return replace(hour,terrain_K=terrain_K,terrain_ir_exitance_W_m2=epsilon_g*SIGMA*terrain_K**4)


def repeat_hour(hour: Hour,n: int) -> list[Hour]:
    return [replace(hour,utc=hour.utc+timedelta(hours=i)) for i in range(n)]


def without_drive_load(hour):
    """Retain the requested mode and all environmental and non-drive loads."""
    loads = hour.loads_W.copy()
    loads[C] = 0.
    return replace(hour, loads_W=loads)
