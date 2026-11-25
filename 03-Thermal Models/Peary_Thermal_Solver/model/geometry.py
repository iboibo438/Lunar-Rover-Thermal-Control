"""CAD areas and lumped thermal capacitances."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from math import cos, dist, pi, radians, sin
from pathlib import Path

import numpy as np
from openpyxl import load_workbook

from .constants import A, C, K0, NODE_NAMES, R, SOLAR_CELLS
from .environment import loads_to_nodes, mode_name
from .hardware_sizing import radiator_panel_areas
from .inputs import cell, number, time_utc


@dataclass(frozen=True)
class Design:
    bw: float
    ew: float
    wr_on: float
    wr_off: float
    wc: float
    cg: float
    ca: float
    mli_eff: float
    valve_closed_K: float
    valve_open_K: float
    modulating: bool = True


@dataclass(frozen=True)
class FacePair:
    cover: int
    back: int
    width_m: float
    cover_height_m: float
    back_height_m: float
    gap_m: float
    in_plane_axis: int
    exchange_area_m2: float


@dataclass(frozen=True)
class Geometry:
    capacity: np.ndarray
    area: np.ndarray
    normal: np.ndarray
    face_node: tuple[int, ...]
    pairs: tuple[FacePair, ...]
    solar_alpha: np.ndarray
    ir_eps: np.ndarray
    dusty_radiator_alpha: float
    design: Design
    baseline: Design
    mission_start: datetime
    schedule: tuple[tuple[str, np.ndarray], ...]
    combined_hot_W: float
    published: dict[str, list[float]]
    published_mission_C: np.ndarray


def read_geometry(path: Path, cfg: dict) -> Geometry:
    wb = load_workbook(path, data_only=True)
    try:
        trade = wb["12. Conductance Trade"]
        net = wb["10. Thermal Network"]
        cad = wb["9. CAD Placement"]
        optical = wb["5. Absorbed Albedo & IR"]
        pair_sheet = wb["11. Array Radiation"]
        mission = wb["14. Mission Trace"]

        targets = [cell(trade, f"D{r}") for r in range(6, 16)]
        design = Design(*targets[:8], K0+targets[8], K0+targets[9])
        baseline = Design(*(cell(trade, f"B{r}") for r in range(6, 14)),
                          K0+targets[8], K0+targets[9], modulating=False)
        if not (0 <= design.wr_off <= design.wr_on and
                design.valve_closed_K < design.valve_open_K and 0 < design.mli_eff <= 1):
            raise ValueError("Radiator valve or MLI inputs are outside their physical range.")

        cap = np.array([cell(net, f"E{r}") for r in range(6, 12)])
        if [net[f"A{r}"].value for r in range(6, 12)] != list(NODE_NAMES[:6]):
            raise ValueError("The Thermal Network sheet does not use the expected B,E,W,R,C,A order.")
        if np.any(cap <= 0) or min(design.bw, design.ew, design.wc, design.cg, design.ca) <= 0:
            raise ValueError("The six hardware capacitances and five fixed conductances must be positive.")

        length, width, height = (cell(cad, f"{col}6")/1000 for col in "FGH")
        side_width, side_height = (cell(cad, f"{col}17")/1000 for col in "FH")
        aft_width, aft_height = (cell(cad, f"{col}18")/1000 for col in "GH")
        if abs(side_width-length) > 1e-9 or abs(aft_width-width) > 1e-9:
            raise ValueError("The face-pair calculation expects equal in-plane widths.")
        # The two members of a gap share top-edge elevation in the CAD.
        if not np.allclose([cell(cad,"E17")/1000+side_height/2,
                            cell(cad,"E18")/1000+aft_height/2], height/2):
            raise ValueError("The parallel-plate self-view model assumes aligned top edges.")

        cover_areas = [length*width]*2 + [width*height]*2 + [length*height]*2
        radiator_areas = radiator_panel_areas(cad)
        array_areas = [side_width*side_height]*2 + [aft_width*aft_height]
        area = np.array(cover_areas + radiator_areas + array_areas*2
                        + [cfg["chassis_proxy_area_m2"]])
        if np.any(area <= 0) or not np.all(np.isfinite(area)):
            raise ValueError("All face areas must be positive.")
        normal = [[0,0,1], [0,0,-1], [1,0,0], [-1,0,0], [0,1,0], [0,-1,0]]
        for r in range(24, 28):
            tilt = radians(cell(cad, f"H{r}"))
            side = 1 if cell(cad, f"D{r}") > 0 else -1
            normal.append([0, side*sin(tilt), cos(tilt)])
        # The last face is a chassis proxy with isotropic flat-ground views.
        normal.extend([[0,1,0], [0,-1,0], [-1,0,0], [0,-1,0], [0,1,0], [1,0,0], [0,0,0]])
        face_node = (*range(6,12), R,R,R,R, A,A,A,A,A,A, C)

        pairs = tuple(
            FacePair(cover, back, lateral_width, height, panel_height,
                     cell(pair_sheet,f"B{r}")/1000, axis, cell(pair_sheet,f"F{r}"))
            for r, cover, back, lateral_width, panel_height, axis in
            [(6, 4, 13, side_width, side_height, 0),
             (7, 5, 14, side_width, side_height, 0),
             (8, 3, 15, aft_width, aft_height, 1)]
        )
        alpha = np.array([cell(optical,"C25")]*2+[cell(optical,"C24")]*4
                         +[cell(optical,"C19")]*4+[cfg["array_front_absorptance"]]*3
                         +[cfg["array_back_absorptance"]]*3+[cfg["chassis_absorptance"]])
        eps = np.array([cell(optical,"D25")]*2+[cell(optical,"D24")]*4
                       +[cell(optical,"D19")]*4+[cfg["array_ir_emittance"]]*6
                       +[cfg["chassis_ir_emittance"]])
        efficiency = cfg["array_incident_to_electrical_fraction"]
        dusty_alpha = cell(optical,"C18")
        if (not np.all(np.isfinite(alpha)) or not np.all(np.isfinite(eps))
                or np.any(alpha < 0) or np.any(alpha > 1) or np.any(eps <= 0) or np.any(eps > 1)
                or not 0 <= efficiency <= np.min(alpha[SOLAR_CELLS])
                or not 0 <= dusty_alpha <= 1 or not 0 <= cfg["chassis_solar_projection"] <= 1):
            raise ValueError("Optical properties, chassis projection, or array electrical conversion fraction are invalid.")
        schedule = []
        mission_start = time_utc(mission["B5"].value)
        for i, row in enumerate(mission.iter_rows(min_row=5,max_row=364,max_col=8,values_only=True)):
            stamp = mission_start + timedelta(hours=i)
            if row[0] != i or time_utc(row[1]) != stamp or row[2] not in {"Lit","Shadow"}:
                raise ValueError(f"Expected contiguous mission schedule at hour {i}.")
            values = tuple(number(v, f"Mission Trace at hour {i}") for v in row[5:8])
            schedule.append((mode_name(values,row[2]), loads_to_nodes(values)))
        checkpoint_rows = {
            "shadow_entry":31,"shadow_exit":32,"whole_mission_minimum":34,
            "hot_36h":35,"mission_entry_40K":36,"cool_entry_40K":37,
            "v03_always_on":19,"BW_lower_only":20,"EW_lower_only":21,"WR_fixed_resistance":22,
            "A_radiator_isolation":23,"B_chassis_thermal_break":24,"ideal_WR_cutoff":25,
            "C_blanket_improvement":26,"D_battery_spacer":27,
        }
        published = {
            name:[cell(trade,f"C{r}"), cell(trade,f"D{r}")]
            for name,r in checkpoint_rows.items()
        }
        published_mission = np.array([
            [cell(mission,f"{col}{r}") for col in "KLMNOP"] for r in range(5,366)
        ])
        return Geometry(cap, area, np.array(normal), face_node, pairs, alpha, eps,
                        dusty_alpha, design, baseline, mission_start, tuple(schedule),
                        cell(wb["7. Env Design Case Matrix"],"G5"), published,published_mission)
    finally:
        wb.close()


def exposed_geometry(cfg):
    """Make the optics assumptions explicit and use the same metal area in both cases."""
    g=cfg["geometry_mm"]
    s=cfg["screening"]
    mm_to_m2=1e-6
    arm_points=[[g["pivot_x"],g["pivot_z"]],*g["arm_waypoints_xz"]]
    arm_length=sum(dist(a,b) for a,b in zip(arm_points,arm_points[1:]))
    bar=g["support_bar_y"][1]-g["support_bar_y"][0]
    bw,bh=g["support_bar_width"],g["support_bar_height"]
    carrier_length=g["wheel_bearing_y"][1]-g["carrier_y"][0]
    # Gross local suspension silhouette area proxy, distributed out of legacy 2 m² C + S area.
    a_s=(2*pi*g["arm_radius"]*arm_length+2*(bar*bw+bar*bh+bw*bh)
         +2*pi*g["carrier_outer_radius"]*carrier_length+2*24*53)*mm_to_m2
    a_c=s["legacy_chassis_and_suspension_area_m2"]-4*a_s

    housing={}
    for family,end_a,end_b,occupied_a,occupied_b in [
        ("motor",g["motor_inner_cap_open_radius"],g["coupling_cap_open_radius"],0.,g["coupling_outer_radius"]),
        ("gearbox",g["coupling_cap_open_radius"],g["gear_output_cap_open_radius"],
         g["coupling_outer_radius"],g["drive_output_radius"]),
    ]:
        r=g[family+"_radius"]
        lo,hi=g[family+"_y"]
        length=hi-lo
        thick=g["blanket_display_thickness"]
        metal_area=(2*pi*r*length+2*pi*r*r-pi*(occupied_a*occupied_a+occupied_b*occupied_b))*mm_to_m2
        opening=(g["foot_opening_width"]*g["foot_opening_length"]
                 +pi*(end_a**2-occupied_a**2+end_b**2-occupied_b**2))*mm_to_m2
        outer_radius=r+thick
        area_outer=(2*pi*outer_radius*(length+2*thick)+2*pi*outer_radius**2
                    -pi*(end_a**2+end_b**2)-g["foot_opening_width"]*g["foot_opening_length"])*mm_to_m2
        if not 0<opening<metal_area:
            raise ValueError("Invalid housing blanket coverage")
        housing[family]={"metal_area_m2":metal_area,"bare_opening_m2":opening,
                         "covered_metal_m2":metal_area-opening,"blanket_outer_m2":area_outer,
                         "radius_mm":r,"length_mm":length}
    return a_c,a_s,housing


def mobility_thermal_capacitance(properties, component):
    """Calculate C = m cp for a motor, gearbox, suspension or wheel."""
    if not all(np.isfinite(properties[field]) and properties[field] > 0
               for field in ("mass_kg", "cp_J_kgK")):
        raise ValueError(f"{component} mass and specific heat must be finite and positive.")
    return properties["mass_kg"]*properties["cp_J_kgK"]
