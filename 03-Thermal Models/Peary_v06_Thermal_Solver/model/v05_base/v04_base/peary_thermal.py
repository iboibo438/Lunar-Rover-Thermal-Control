"""Peary 2028 thermal network v0.4.

Temperatures are in kelvin internally and balances are in watts. The six
hardware nodes store heat. The six MLI cover temperatures are algebraic.
The class examples informed the solution and verification methods. Project
inputs come from the two workbooks and the v0.4 screening assumptions file.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from math import cos, isfinite, pi, radians, sin
from pathlib import Path

import numpy as np
from openpyxl import load_workbook


HERE = Path(__file__).resolve().parent
K0 = 273.15
SIGMA = 5.670374419e-8
B, E, W, R, C, A = range(6)
N_HARDWARE = 6
NODE_NAMES = ("B", "E", "W", "R", "C", "A", "M_top", "M_bottom", "M_forward",
              "M_aft", "M_port", "M_starboard")
N_NODES = len(NODE_NAMES)
SURFACE_NAMES = (*NODE_NAMES[6:], "R1", "R2", "R3", "R4", "A_port_front",
                 "A_starboard_front", "A_aft_front", "A_port_back",
                 "A_starboard_back", "A_aft_back", "C_group")
SOLAR_CELLS = slice(10, 13)
RESIDUAL_TOL_W = 1e-7
STEP_TOL_K = 1e-7
MAX_NEWTON = 36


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


def number(value, label: str) -> float:
    if not isinstance(value, (int, float)) or not isfinite(value):
        raise ValueError(f"Expected a finite numeric value in {label}, found {value!r}.")
    return float(value)


def cell(sheet, ref: str) -> float:
    return number(sheet[ref].value, f"{sheet.title}!{ref}")


def time_utc(value) -> datetime:
    dt = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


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
            raise ValueError("v0.4 valve or MLI inputs are outside their physical range.")

        cap = np.array([cell(net, f"E{r}") for r in range(6, 12)])
        if [net[f"A{r}"].value for r in range(6, 12)] != list(NODE_NAMES[:6]):
            raise ValueError("The Thermal Network sheet does not use the expected B,E,W,R,C,A order.")
        if np.any(cap <= 0) or min(design.bw, design.ew, design.wc, design.cg, design.ca) <= 0:
            raise ValueError("The six hardware capacitances and five fixed conductances must be positive.")

        length, width, height = (cell(cad, f"{col}6")/1000 for col in "FGH")
        side_width, side_height = (cell(cad, f"{col}17")/1000 for col in "FH")
        aft_width, aft_height = (cell(cad, f"{col}18")/1000 for col in "GH")
        if abs(side_width-length) > 1e-9 or abs(aft_width-width) > 1e-9:
            raise ValueError("The v0.4 face-pair calculation expects equal in-plane widths.")
        # The two members of a gap share top-edge elevation in the v0.4 CAD.
        if not np.allclose([cell(cad,"E17")/1000+side_height/2,
                            cell(cad,"E18")/1000+aft_height/2], height/2):
            raise ValueError("The v0.4 parallel-plate self-view model assumes aligned top edges.")

        cover_areas = [length*width]*2 + [width*height]*2 + [length*height]*2
        radiator_areas = [cell(cad, f"F{r}")*cell(cad, f"G{r}")/1e6 for r in range(24, 28)]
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
                raise ValueError(f"Expected contiguous v0.4 schedule at hour {i}.")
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
                raise ValueError(f"The v0.4 schedule and terrain shadow mask disagree at {stamp}.")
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


def pair_half_exchange(pair: FacePair) -> tuple[float,float]:
    """Return upward and downward pieces of A*F for rays from M to A."""
    nodes, weights = np.polynomial.legendre.leggauss(128)
    w, h, p, g = pair.width_m,pair.cover_height_m,pair.back_height_m,pair.gap_m
    if not (0 < g and 0 < h < p and 0 < pair.exchange_area_m2):
        raise ValueError("Invalid v0.4 aligned parallel-plate geometry.")
    # Integrate lateral separation analytically. Then integrate over vertical
    # separation, with its rectangle-overlap weight, using Gauss-Legendre.
    def integral(lower,upper,depth):
        radius=(upper-lower)/2
        u=(upper+lower)/2+radius*nodes
        distance=np.sqrt(g*g+u*u)
        kernel=g*g*w*np.arctan(w/distance)/(pi*distance**3)
        return float(radius*(weights@(depth(u)*kernel)))
    up=integral(-h,0,lambda u:h+u)
    down=integral(0,p-h,lambda u:h)+integral(p-h,p,lambda u:p-u)
    if abs(up+down-pair.exchange_area_m2)>1e-6:
        raise ValueError("The Array Radiation exchange area needs updating for this geometry.")
    return up,down


def view_factors(geo: Geometry) -> tuple[np.ndarray,np.ndarray,np.ndarray]:
    peers = np.zeros((len(geo.area),len(geo.area)))
    ground=(1-geo.normal[:,2])/2
    for pair in geo.pairs:
        m,a=pair.cover,pair.back
        up,down=pair_half_exchange(pair)
        peers[m,a]=pair.exchange_area_m2/geo.area[m]
        peers[a,m]=pair.exchange_area_m2/geo.area[a]
        ground[m]=.5-down/geo.area[m]
        ground[a]=.5-up/geo.area[a]
    space=1-ground-peers.sum(axis=1)
    exchange=geo.area[:,None]*peers
    if (np.min(ground)<0 or np.min(space)<0 or not np.allclose(exchange,exchange.T,atol=1e-12)
            or not np.allclose(ground+space+peers.sum(axis=1),1,atol=1e-12)):
        raise ValueError("Face view factors fail nonnegativity, reciprocity or closure.")
    return peers,ground,space


def sunlight_projection(geo: Geometry, sun: np.ndarray, chassis_projection: float) -> np.ndarray:
    projection=np.maximum(0,geo.normal@sun)
    for pair in geo.pairs:
        for face,height,opposite_height in [(pair.cover,pair.cover_height_m,pair.back_height_m),
                                           (pair.back,pair.back_height_m,pair.cover_height_m)]:
            mu=projection[face]
            if mu<=0:
                continue
            # Shadow of the facing plate projected onto this plate.
            distance=pair.gap_m/mu
            shift_lateral=distance*sun[pair.in_plane_axis]
            shift_up=distance*sun[2]
            overlap_w=max(0,pair.width_m-abs(shift_lateral))
            overlap_h=max(0,min(0,-shift_up)-max(-height,-opposite_height-shift_up))
            projection[face]*=1-overlap_w*overlap_h/geo.area[face]
    projection[-1]=chassis_projection
    return projection

@dataclass(frozen=True)
class Forcing:
    hour: Hour
    constant_W: np.ndarray
    shortwave_solar_W: np.ndarray
    shortwave_albedo_W: np.ndarray
    boundary_exitance: np.ndarray
    electrical_export_W: float
    external_constant_W: float


class Network:
    def __init__(self, geometry: Geometry, design: Design, cfg: dict, dusty=False):
        self.geo = geometry
        self.d = design
        self.cfg = cfg
        self.alpha = geometry.solar_alpha.copy()
        if dusty:
            self.alpha[6:10] = geometry.dusty_radiator_alpha
        self.eps=geometry.ir_eps
        self.peers,self.ground,self.space=view_factors(geometry)
        self.face_temperature = np.eye(N_NODES)[list(geometry.face_node)]
        self.areas=geometry.area
        self.boundary_view=np.column_stack([self.ground,self.space])
        # J = inv(I - diag(1-epsilon) F) *
        #     (diag(epsilon) sigma T_face**4 + diag(1-epsilon) H_boundary)
        self.reflectivity = 1-self.eps
        radiosity_system=np.eye(len(self.areas))-self.reflectivity[:,None]*self.peers
        self.j_from_t4=np.linalg.solve(radiosity_system,np.diag(self.eps*SIGMA))@self.face_temperature
        self.j_from_boundary=np.linalg.solve(radiosity_system,
                                            self.reflectivity[:,None]*self.boundary_view)
        surface_net=self.areas[:,None]*(np.eye(len(self.areas))-self.peers)
        self.lw_from_t4=surface_net@self.j_from_t4
        self.lw_from_boundary=surface_net@self.j_from_boundary-self.areas[:,None]*self.boundary_view

        # q(T) = net_T4 @ T**4 + net_T @ T + forcing, before variable W-R.
        self.net_t4=-self.face_temperature.T@self.lw_from_t4
        self.mli_k=design.mli_eff*SIGMA*self.areas[:6]
        for i,k in enumerate(self.mli_k,6):
            self.add_edge(self.net_t4,W,i,k)
        self.net_t=np.zeros((N_NODES,N_NODES))
        self.fixed_links=(("BW",B,W,design.bw),("EW",E,W,design.ew),("WC",W,C,design.wc),
                          ("CA",C,A,design.ca))
        for _,start,end,g in self.fixed_links:
            self.add_edge(self.net_t,start,end,g)
        self.net_t[C,C]-=design.cg
        # Independent whole-rover expression integrates net longwave crossing
        # the terrain/space boundary. The internal surface exchanges cancel.
        self.external_face_weight=self.areas*(self.ground+self.space)
        self.external_from_t4=-self.external_face_weight@self.j_from_t4

    @staticmethod
    def add_edge(matrix: np.ndarray,i: int,j: int,g: float) -> None:
        matrix[i,i]-=g
        matrix[j,j]-=g
        matrix[i,j]+=g
        matrix[j,i]+=g

    def forcing(self, hour: Hour) -> Forcing:
        projection=sunlight_projection(self.geo,hour.sun_body,self.cfg["chassis_solar_projection"])
        direct=hour.beam_W_m2*projection
        solar=self.areas*self.alpha*direct
        albedo=self.areas*self.alpha*self.ground*hour.terrain_albedo_exitance_W_m2
        export=self.cfg["array_incident_to_electrical_fraction"]*float(
            self.areas[SOLAR_CELLS]@direct[SOLAR_CELLS])
        boundary=np.array([hour.terrain_ir_exitance_W_m2,SIGMA*self.cfg["deep_space_K"]**4])
        constant=hour.loads_W+self.face_temperature.T@(
            solar+albedo-self.lw_from_boundary@boundary)
        constant[C]+=self.d.cg*hour.terrain_K
        constant[A]-=export
        external=float(hour.loads_W.sum()+solar.sum()+albedo.sum()-export
                       +(self.areas@self.boundary_view)@boundary
                       -self.external_face_weight@(self.j_from_boundary@boundary)
                       +self.d.cg*hour.terrain_K)
        return Forcing(hour,constant,solar,albedo,boundary,export,external)

    def radiator_flow(self, t: np.ndarray) -> tuple[float,float,float,float]:
        """Return q_WR, its derivatives by T_W and T_R, and the valve fraction."""
        d=self.d
        delta=t[W]-t[R]
        if not d.modulating:
            return d.wr_on*delta,d.wr_on,-d.wr_on,1.
        span=d.valve_open_K-d.valve_closed_K
        position=(t[W]-d.valve_closed_K)/span
        opening=min(1.,max(0.,position))
        slope=(d.wr_on-d.wr_off)/span if 0 < position < 1 else 0.
        forward_g=(d.wr_on-d.wr_off)*opening if delta>0 else 0.
        g=d.wr_off+forward_g
        return g*delta,g+slope*max(0.,delta),-g,opening

    def residual(self,t: np.ndarray,force: Forcing) -> np.ndarray:
        """Net power INTO each node. The MLI cover residuals must be zero."""
        result=self.net_t4@(t**4)+self.net_t@t+force.constant_W
        heat,*_=self.radiator_flow(t)
        result[W]-=heat
        result[R]+=heat
        return result

    def jacobian(self,t: np.ndarray) -> np.ndarray:
        """Analytic d(net heat in)/d(T), in W/K."""
        jac=self.net_t4*(4*t**3)[None,:]+self.net_t
        _,dw,dr,_=self.radiator_flow(t)
        jac[W,W]-=dw
        jac[W,R]-=dr
        jac[R,W]+=dw
        jac[R,R]+=dr
        return jac

    def complete_temperatures(self, stored_K: np.ndarray,force: Forcing) -> np.ndarray:
        """Exact algebraic cover recovery in U = T**4, used at hour boundaries."""
        rhs=-self.net_t4[6:,:6]@(stored_K**4)-force.constant_W[6:]
        covers4=np.linalg.solve(self.net_t4[6:,6:],rhs)
        if np.any(covers4<=0) or not np.all(np.isfinite(covers4)):
            raise ValueError("The MLI surface balance yielded invalid absolute temperatures.")
        return np.concatenate([stored_K,np.sqrt(np.sqrt(covers4))])

    def external_power(self,t: np.ndarray,force: Forcing) -> float:
        """Independent rover-boundary balance in watts."""
        return float(force.external_constant_W+self.external_from_t4@(t**4)-self.d.cg*t[C])

    def link_powers(self,t: np.ndarray,force: Forcing) -> dict[str,float]:
        paths={key:g*(t[i]-t[j]) for key,i,j,g in self.fixed_links}
        paths["WR"],_,_,paths["valve_open_fraction"]=self.radiator_flow(t)
        paths["C_ground"]=self.d.cg*(t[C]-force.hour.terrain_K)
        paths["MLI"]=float(self.mli_k@(t[W]**4-t[6:]**4))
        j=self.j_from_t4@(t**4)+self.j_from_boundary@force.boundary_exitance
        for pair in self.geo.pairs:
            paths[f"{SURFACE_NAMES[pair.cover]}_to_array_back"]=pair.exchange_area_m2*(j[pair.cover]-j[pair.back])
        return paths

    def face_loads(self,t: np.ndarray,force: Forcing) -> dict[str,np.ndarray]:
        j=self.j_from_t4@(t**4)+self.j_from_boundary@force.boundary_exitance
        emitted=self.areas*self.eps*SIGMA*(self.face_temperature@(t**4))
        absorbed_g=self.areas*self.eps*self.ground*force.boundary_exitance[0]
        absorbed_s=self.areas*self.eps*self.space*force.boundary_exitance[1]
        absorbed_rover=self.areas*self.eps*(self.peers@j)
        return {"direct_solar_abs_W":force.shortwave_solar_W, "albedo_abs_W":force.shortwave_albedo_W,
                "terrain_IR_abs_W":absorbed_g, "space_IR_abs_W":absorbed_s,
                "rover_IR_abs_W":absorbed_rover, "emitted_IR_W":emitted,
                "net_longwave_out_W":emitted-absorbed_g-absorbed_s-absorbed_rover}


@dataclass
class NewtonResult:
    state_K: np.ndarray
    backtracks: int
    iterations: int
    max_residual_W: float
    correction_K: float
    history: list[dict]


def norm_inf(vector: np.ndarray) -> float:
    return float(np.max(np.abs(vector)))


def damped_newton(balance, analytic_jacobian, initial_K: np.ndarray, label: str,
                  record: bool=False) -> NewtonResult:
    """Solve J delta = -r and halve the trial step until the residual decreases."""
    t=initial_K.copy()
    history=[]
    backtracks=0
    for iteration in range(MAX_NEWTON):
        residual=balance(t)
        error=norm_inf(residual)
        delta=np.linalg.solve(analytic_jacobian(t),-residual)
        correction=norm_inf(delta)
        if error<=RESIDUAL_TOL_W and correction<=STEP_TOL_K:
            if record:
                history.append(dict(iteration=iteration,residual_W=error,
                                    correction_K=correction,damping=0.))
            return NewtonResult(t,backtracks,iteration,error,correction,history)
        damping=1.
        for attempt in range(25):
            trial=t+damping*delta
            if (np.all(np.isfinite(trial)) and np.min(trial)>0 and
                    norm_inf(balance(trial))<error):
                if record:
                    history.append(dict(iteration=iteration,residual_W=error,
                                        correction_K=correction,damping=damping))
                backtracks+=attempt
                t=trial
                break
            damping*=.5
        else:
            raise RuntimeError(f"{label}: Newton line search stalled at {error:.3g} W.")
    raise RuntimeError(f"{label}: No Newton convergence within {MAX_NEWTON} iterations.")


def time_step(network: Network,force: Forcing,state: np.ndarray,dt: int,theta: float,
              label: str) -> NewtonResult:
    previous=network.residual(state,force)[:6]
    c_over_dt=network.geo.capacity/dt

    def balance(trial):
        current=network.residual(trial,force)
        current[:6]=c_over_dt*(trial[:6]-state[:6])-theta*current[:6]-(1-theta)*previous
        return current

    def jacobian(trial):
        j=network.jacobian(trial)
        j[:6]*=-theta
        j[np.arange(6),np.arange(6)]+=c_over_dt
        return j

    return damped_newton(balance,jacobian,state,label)


def rk4_hardware_step(network: Network,force: Forcing,stored_K: np.ndarray,dt: int) -> np.ndarray:
    """Independent explicit check after exact elimination of the six MLI faces."""
    def slope(temperature):
        full=network.complete_temperatures(temperature,force)
        return network.residual(full,force)[:6]/network.geo.capacity

    a=slope(stored_K)
    b=slope(stored_K+.5*dt*a)
    c=slope(stored_K+.5*dt*b)
    d=slope(stored_K+dt*c)
    return stored_K+dt/6*(a+2*b+2*c+d)


@dataclass
class Run:
    states_K: np.ndarray
    min_C: np.ndarray
    max_C: np.ndarray
    energy_change_J: float
    external_energy_J: float
    max_first_law_error_W: float
    max_step_residual_W: float
    max_newton_iterations: int
    max_branch_imbalance_W: float
    backtracks: int


def simulate(network: Network,hours: list[Hour],start_C: np.ndarray,dt: int,theta: float) -> Run:
    if dt<=0 or 3600%dt:
        raise ValueError("The internal time step must be a positive integer divisor of 3600 s.")
    if not hours:
        raise ValueError("A time-marching case requires at least one forcing interval.")
    stored=np.array(start_C,dtype=float)+K0
    if stored.shape!=(6,) or not np.all(np.isfinite(stored)) or min(stored)<=0:
        raise ValueError("Six finite, physical initial hardware temperatures are required.")
    samples=[]
    minimum=np.full(N_NODES,np.inf)
    maximum=np.full(N_NODES,-np.inf)
    energy=0.
    max_residual=max_first_law=max_iterations=backtracks=max_branch_imbalance=0
    for hour in hours:
        force=network.forcing(hour)
        # MLI is algebraic and responds to the new forcing at the hour boundary.
        # Capacitated hardware is carried through that boundary without a jump.
        state=network.complete_temperatures(stored,force)
        samples.append(state.copy())
        minimum=np.minimum(minimum,state)
        maximum=np.maximum(maximum,state)
        ext_before=network.external_power(state,force)
        max_branch_imbalance=max(max_branch_imbalance,
            abs(float(network.residual(state,force).sum())-ext_before))
        for k in range(3600//dt):
            step=time_step(network,force,state,dt,theta,f"{hour.utc.isoformat()} + {k*dt}s")
            end=step.state_K
            ext_after=network.external_power(end,force)
            external_rate=(1-theta)*ext_before+theta*ext_after
            stored_rate=float(network.geo.capacity@(end[:6]-state[:6])/dt)
            max_first_law=max(max_first_law,abs(stored_rate-external_rate))
            energy+=dt*external_rate
            max_residual=max(max_residual,step.max_residual_W)
            max_iterations=max(max_iterations,step.iterations)
            backtracks+=step.backtracks
            minimum=np.minimum(minimum,end)
            maximum=np.maximum(maximum,end)
            state=end
            ext_before=ext_after
        stored=state[:6].copy()
    samples.append(state.copy())
    change=float(network.geo.capacity@(stored-K0-start_C))
    return Run(np.array(samples),minimum-K0,maximum-K0,change,energy,max_first_law,
               max_residual,max_iterations,max_branch_imbalance,backtracks)

def secant_mli_conductance(network: Network,state: np.ndarray) -> np.ndarray:
    """Exact equivalent G for each nonlinear wall-to-cover link at this state."""
    wall,cover=state[W],state[6:]
    return network.mli_k*(wall+cover)*(wall**2+cover**2)


def verify_model(network: Network,lit: Hour,shadow: Hour,entry_C: np.ndarray) -> dict:
    worst_error=0.
    tested_modes=[]
    d=network.d
    for name,wall,radiator,hour in (
        ("closed",d.valve_closed_K-1,d.valve_closed_K-12,shadow),
        ("modulating",.5*(d.valve_closed_K+d.valve_open_K),d.valve_closed_K-12,lit),
        ("open",d.valve_open_K+1,d.valve_closed_K-12,lit),
        ("reverse solid leak",.5*(d.valve_closed_K+d.valve_open_K),d.valve_open_K+15,lit),
    ):
        force=network.forcing(hour)
        stored=entry_C+K0
        stored[W],stored[R]=wall,radiator
        state=network.complete_temperatures(stored,force)
        eps=1e-3
        columns=[]
        for perturbation in eps*np.eye(N_NODES):
            columns.append((network.residual(state+perturbation,force)-
                            network.residual(state-perturbation,force))/(2*eps))
        error=norm_inf(network.jacobian(state)-np.column_stack(columns))
        worst_error=max(worst_error,error)
        if error>1e-6:
            raise RuntimeError(f"Jacobian validation failed in {name}, error {error:.3g} W/K.")
        exchange=network.mli_k*(state[W]**4-state[6:]**4)
        reconstructed=secant_mli_conductance(network,state)*(state[W]-state[6:])
        if not np.allclose(exchange,reconstructed,rtol=1e-11,atol=1e-10):
            raise RuntimeError("MLI secant conductance failed its algebraic check.")
        if abs(network.residual(state,force).sum()-network.external_power(state,force))>1e-8:
            raise RuntimeError("Independent rover-level power balance failed.")
        tested_modes.append(name)

    dark=network.forcing(shadow)
    if norm_inf(dark.shortwave_solar_W)>0 or dark.electrical_export_W!=0:
        raise RuntimeError("Direct solar or solar electrical export is active in terrain shadow.")

    return {"max_analytic_vs_centered_difference_W_per_K":worst_error,
            "valve_derivative_regions_checked":tested_modes,
            "limit_checks":["reciprocal view factors", "closed surface view sums",
                            "exact MLI secant conductance", "zero direct Sun in the terrain shadow"]}


def shadow_rk4_check(network: Network,hours: list[Hour],initial_C: np.ndarray) -> np.ndarray:
    temp=initial_C+K0
    for hour in hours:
        force=network.forcing(hour)
        for _ in range(3600//20):
            temp=rk4_hardware_step(network,force,temp,20)
    return temp-K0


def case_stats(run: Run) -> dict:
    return {"entry_C":dict(zip(NODE_NAMES,(run.states_K[0]-K0).tolist())),
            "end_C":dict(zip(NODE_NAMES,(run.states_K[-1]-K0).tolist())),
            "min_C":dict(zip(NODE_NAMES,run.min_C.tolist())),
            "max_C":dict(zip(NODE_NAMES,run.max_C.tolist())),
            "energy_change_J":run.energy_change_J,
            "time_integrated_boundary_energy_J":run.external_energy_J,
            "energy_closure_J":run.energy_change_J-run.external_energy_J,
            "worst_newton_residual_W":run.max_step_residual_W,
            "worst_discrete_first_law_error_W":run.max_first_law_error_W,
            "worst_internal_path_cancellation_error_W":run.max_branch_imbalance_W,
            "max_newton_iterations_per_step":run.max_newton_iterations,
            "total_backtracks":run.backtracks}


def write_csv(path: Path,rows) -> None:
    iterator=iter(rows)
    first=next(iterator,None)
    if first is None:
        raise ValueError(f"No rows to export to {path}.")
    with path.open("w",encoding="utf-8-sig",newline="") as file:
        writer=csv.DictWriter(file,fieldnames=list(first))
        writer.writeheader()
        writer.writerow(first)
        writer.writerows(iterator)


def trace_rows(case: str,network: Network,hours: list[Hour],run: Run):
    for i,state in enumerate(run.states_K):
        hour=hours[min(i,len(hours)-1)]
        instant=hours[0].utc+timedelta(hours=i)
        # At the final sample, the final interval's boundary load is shown.
        force=network.forcing(hour)
        loads=network.face_loads(state,force)
        yield {"case":case,"elapsed_h":i,"utc":instant.isoformat(),
               "interval_status":"endpoint (previous forcing)" if i==len(hours) else "start",
               "mode":hour.mode,"terrain_shadow":int(hour.shadow),"terrain_K":hour.terrain_K,
               "solar_beam_W_m2":hour.beam_W_m2,
               **{f"sun_body_{axis}":float(v) for axis,v in zip("xyz",hour.sun_body)},
               "terrain_albedo_exitance_W_m2":hour.terrain_albedo_exitance_W_m2,
               "terrain_IR_exitance_W_m2":hour.terrain_ir_exitance_W_m2,
               **{f"T_{name}_C":float(state[j]-K0) for j,name in enumerate(NODE_NAMES)},
               **{f"P_{NODE_NAMES[j]}_W":float(hour.loads_W[j]) for j in (B,E,C)},
               "P_heaters_W":0.,"P_array_electric_export_W":force.electrical_export_W,
               **{f"sum_{key}":float(value.sum()) for key,value in loads.items()},
               **{f"q_{name}_W":float(value) for name,value in network.link_powers(state,force).items()
                  if name!="valve_open_fraction"},
               "valve_open_fraction":network.radiator_flow(state)[3],
               "net_rover_boundary_plus_dissipation_W":network.external_power(state,force),
               "max_MLI_balance_residual_W":norm_inf(network.residual(state,force)[6:])}


def mission_face_rows(network: Network,hours: list[Hour],run: Run):
    for i,state in enumerate(run.states_K):
        force=network.forcing(hours[min(i,len(hours)-1)])
        loads=network.face_loads(state,force)
        stamp=hours[0].utc+timedelta(hours=i)
        for j,name in enumerate(SURFACE_NAMES):
            yield {"elapsed_h":i,"utc":stamp.isoformat(),"face":name,
                   "thermal_node":NODE_NAMES[network.geo.face_node[j]],
                   "surface_temperature_C":float(state[network.geo.face_node[j]]-K0),
                   **{key:float(values[j]) for key,values in loads.items()}}


def view_rows(network: Network):
    for i,name in enumerate(SURFACE_NAMES):
        yield {"face":name,"area_m2":float(network.areas[i]),
               "solar_absorptance":float(network.alpha[i]),"IR_emittance":float(network.eps[i]),
               "F_ground":float(network.ground[i]),"F_space":float(network.space[i]),
               "F_rover_total":float(network.peers[i].sum()),
               **{f"F_to_{name}":float(network.peers[i,j]) for j,name in enumerate(SURFACE_NAMES)}}


def steady_rows(network: Network,cases: dict[str,Hour],initial_C: np.ndarray):
    temps=[]
    matrices=[]
    convergence=[]
    paths=[]
    for name,hour in cases.items():
        force=network.forcing(hour)
        initial=network.complete_temperatures(initial_C+K0,force)
        solved=damped_newton(lambda t:network.residual(t,force),network.jacobian,initial,name,record=True)
        t=solved.state_K
        r=network.residual(t,force)
        jac=network.jacobian(t)
        temps.append(dict(case=name,reference_utc=hour.utc.isoformat(),terrain_K=hour.terrain_K,
                          absorbed_solar_W=float(force.shortwave_solar_W.sum()),
                          absorbed_albedo_W=float(force.shortwave_albedo_W.sum()),
                          max_abs_nodal_residual_W=norm_inf(r),
                          whole_rover_balance_W=network.external_power(t,force),
                          **{f"T_{key}_C":float(t[i]-K0) for i,key in enumerate(NODE_NAMES)}))
        for i,key in enumerate(NODE_NAMES):
            matrices.append({"case":name,"residual_node":key,
                             **{f"dR_dT_{col}_W_K":float(jac[i,k]) for k,col in enumerate(NODE_NAMES)}})
        convergence.extend(dict(case=name,**row) for row in solved.history)
        paths.append({"case":name,**{key:float(value) for key,value in network.link_powers(t,force).items()},
                      **{f"G_secant_{key}_W_K":float(value) for key,value in
                         zip(NODE_NAMES[6:],secant_mli_conductance(network,t))}})
    return temps,matrices,convergence,paths


def colder_ground(hour: Hour,terrain_K: float,epsilon_g: float) -> Hour:
    return replace(hour,terrain_K=terrain_K,terrain_ir_exitance_W_m2=epsilon_g*SIGMA*terrain_K**4)


def repeat_hour(hour: Hour,n: int) -> list[Hour]:
    return [replace(hour,utc=hour.utc+timedelta(hours=i)) for i in range(n)]


def min_limit_margin(values,limit) -> dict:
    lo,hi=limit
    return {"lower_limit_C":lo,"upper_limit_C":hi,"cold_margin_K":float(min(values)-lo),
            "hot_margin_K":float(hi-max(values))}


def execute(args) -> dict:
    config=json.loads(args.assumptions.read_text(encoding="utf-8"))
    geo=read_geometry(args.geometry,config)
    hours,shadow_slice,ground_eps=read_environment(args.environment,geo)
    if not 0 < ground_eps <= 1:
        raise ValueError("The environment workbook's terrain emittance must be in (0,1].")
    h0,h1=shadow_slice.start,shadow_slice.stop
    shadow=hours[shadow_slice]
    cold_shadow=[colder_ground(h,config["cold_trap_K"],ground_eps) for h in shadow]
    mission_start=np.array(config["mission_initial_C"],dtype=float)
    common=np.array(config["common_shadow_initial_C"],dtype=float)
    cool=common.copy()
    cool[:3]=config["cool_shadow_entry_C"]
    network=Network(geo,geo.design,config)
    baseline=Network(geo,geo.baseline,config)
    dusty=Network(geo,geo.design,config,dusty=True)
    theta=1. if args.method=="backward-euler" else .5

    lit=[h for h in hours if not h.shadow]
    selected=max(lit,key=lambda h:h.beam_W_m2*(geo.area[6:10]@
        sunlight_projection(geo,h.sun_body,config["chassis_solar_projection"])[6:10]))
    science=max(lit,key=lambda h:h.loads_W[E])
    traverse=max(lit,key=lambda h:h.loads_W[C])
    combined=science.loads_W.copy()
    combined[C]=traverse.loads_W[C]
    if not np.isclose(combined.sum(),geo.combined_hot_W):
        raise ValueError("The combined hot load from the schedule disagrees with the v0.4 case matrix.")
    hot=replace(selected,mode="combined hot stress",loads_W=combined)
    hot_run=repeat_hour(hot,36)
    steady_cases={"hot_science":replace(selected,mode="hot science",loads_W=science.loads_W),
                  "hot_combined":hot,"cold_communication":hours[h0-2],
                  "full_shadow_equilibrium":shadow[0],
                  "40K_shadow_equilibrium":cold_shadow[0]}

    def run(model,forcing,initial):
        return simulate(model,forcing,initial,args.step_seconds,theta)

    print("Solving the 360-hour mission with v0.4 and the v0.3 comparison...",flush=True)
    mission=run(network,hours,mission_start)
    old_mission=run(baseline,hours,mission_start)
    entry=mission.states_K[h0,:6]-K0
    shadow_mission=run(network,shadow,entry)
    psr=run(network,cold_shadow,entry)
    cool_psr=run(network,cold_shadow,cool)
    hot_36h=run(network,hot_run,mission_start)
    dust_36h=run(dusty,hot_run,mission_start)
    stage_a=replace(geo.baseline,wr_on=geo.design.wr_on,wr_off=geo.design.wr_off,modulating=True)
    stage_b=replace(stage_a,wc=geo.design.wc)
    stage_c=replace(stage_b,mli_eff=geo.design.mli_eff)
    alternate=config["one_change_trade_W_per_K"]
    stages=[("v03_always_on",baseline),
            ("BW_lower_only",Network(geo,replace(geo.baseline,bw=alternate["battery_to_warm_box"]),config)),
            ("EW_lower_only",Network(geo,replace(geo.baseline,ew=alternate["electronics_to_warm_box"]),config)),
            ("WR_fixed_resistance",Network(geo,replace(geo.baseline,wr_on=alternate["fixed_radiator_link"]),config)),
            ("A_radiator_isolation",Network(geo,stage_a,config)),
            ("B_chassis_thermal_break",Network(geo,stage_b,config)),
            ("ideal_WR_cutoff",Network(geo,replace(stage_b,wr_off=0.),config)),
            ("C_blanket_improvement",Network(geo,stage_c,config)),
            ("D_battery_spacer",network)]
    common_runs=[(name,model,run(model,shadow,common)) for name,model in stages]

    print("Checking the analytic Jacobian, step convergence and energy balance...",flush=True)
    verification=verify_model(network,hot,shadow[0],common)
    explicit_end=shadow_rk4_check(network,shadow,entry)
    rk_error=norm_inf(explicit_end-(shadow_mission.states_K[-1,:6]-K0))
    verification["rk4_20s_vs_implicit_shadow_exit_max_K"]=rk_error
    divisor=args.step_seconds//2 if args.step_seconds%2==0 else None
    if divisor:
        finer=simulate(network,shadow,entry,divisor,theta)
        verification["half_step_shadow_exit_max_K"]=norm_inf(
            finer.states_K[-1,:6]-shadow_mission.states_K[-1,:6])
    verification["max_discrete_first_law_error_W"]=max(
        mission.max_first_law_error_W,old_mission.max_first_law_error_W,
        shadow_mission.max_first_law_error_W)
    if verification["max_discrete_first_law_error_W"]>1e-6:
        raise RuntimeError("The implemented whole-rover first law did not close within 1e-6 W.")

    steady,mats,newton_history,steady_paths=steady_rows(network,steady_cases,mission_start)
    recovery=np.flatnonzero(mission.states_K[h1:,B]-K0>=config["limits_C"]["battery_charge"][0])
    recovery_hour=int(recovery[0]) if recovery.size else None
    model_checks={
        "shadow_entry":entry[:2].tolist(),
        "shadow_exit":(mission.states_K[h1,:2]-K0).tolist(),
        "whole_mission_minimum":np.min(mission.states_K[:,:2]-K0,axis=0).tolist(),
        "hot_36h":(hot_36h.states_K[-1,:2]-K0).tolist(),
        "mission_entry_40K":(psr.states_K[-1,:2]-K0).tolist(),
        "cool_entry_40K":(cool_psr.states_K[-1,:2]-K0).tolist(),
    }
    model_checks.update({name:(r.states_K[-1,:2]-K0).tolist() for name,_,r in common_runs})
    comparison=[]
    for name,calculated in model_checks.items():
        for node,a,b in zip(("B","E"),calculated,geo.published[name]):
            comparison.append({"metric":name,"node":node,"solved_C":a,
                               "published_v04_C":b,"delta_K":a-b})

    checks=config["limits_C"]
    shadow_margin={"battery_discharge":min_limit_margin(
                       [shadow_mission.min_C[B],shadow_mission.max_C[B]],checks["battery_discharge"]),
                   "electronics":min_limit_margin(
                       [shadow_mission.min_C[E],shadow_mission.max_C[E]],checks["electronics"])}
    hot_margin={"battery_charge_temperature":min_limit_margin(
                        [hot_36h.min_C[B],hot_36h.max_C[B]],checks["battery_charge"]),
                "electronics":min_limit_margin(
                        [hot_36h.min_C[E],hot_36h.max_C[E]],checks["electronics"])}
    limits=[{"case":"mission shadow","component_or_mode":key,**value}
            for key,value in shadow_margin.items()]
    limits.extend({"case":"36 h hot stress","component_or_mode":key,**value}
                  for key,value in hot_margin.items())
    limits.append({"case":"360 h mission","component_or_mode":"chassis grouped proxy",
                   **min_limit_margin([mission.min_C[C],mission.max_C[C]],checks["chassis_proxy"])})

    args.output.mkdir(parents=True,exist_ok=True)
    write_csv(args.output/"mission_v04_hourly.csv",trace_rows("mission_v04",network,hours,mission))
    write_csv(args.output/"mission_v03_comparison.csv",(
        {"elapsed_h":i,"utc":(hours[0].utc+timedelta(hours=i)).isoformat(),
         **{f"T_{key}_C":float(old_mission.states_K[i,j]-K0) for j,key in enumerate(NODE_NAMES)}}
        for i in range(len(old_mission.states_K))))
    transient_sets=[("mission_entry",network,shadow,shadow_mission),("same_entry_40K",network,cold_shadow,psr),
                    ("cool_entry_40K",network,cold_shadow,cool_psr)]
    transient_sets.extend((name,model,shadow,r) for name,model,r in common_runs)
    write_csv(args.output/"shadow_cases_hourly.csv",(row for name,model,forcing,r in transient_sets
              for row in trace_rows(name,model,forcing,r)))
    write_csv(args.output/"hot_stress_hourly.csv",(row for name,model,r in
              [("clean_Eol",network,hot_36h),("dusty_Eol",dusty,dust_36h)]
              for row in trace_rows(name,model,hot_run,r)))
    write_csv(args.output/"face_heat_rates_hourly.csv",mission_face_rows(network,hours,mission))
    write_csv(args.output/"view_factors.csv",view_rows(network))
    write_csv(args.output/"steady_cases.csv",steady)
    write_csv(args.output/"steady_jacobians_W_K.csv",mats)
    write_csv(args.output/"steady_newton_iterations.csv",newton_history)
    write_csv(args.output/"steady_interface_heat_rates.csv",steady_paths)
    write_csv(args.output/"v04_reproduction.csv",comparison)
    write_csv(args.output/"temperature_margins.csv",limits)

    summary={"method":args.method,"step_seconds":args.step_seconds,"hours":len(hours),
             "runtime":{"python":sys.version.split()[0],"numpy":np.__version__},
             "solver_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
             "mission_start_utc":hours[0].utc.isoformat(),
             "mission_end_utc":(hours[-1].utc+timedelta(hours=1)).isoformat(),
             "terrain_shadow_start_utc":hours[h0].utc.isoformat(),"terrain_shadow_end_utc":hours[h1].utc.isoformat(),
             "hot_forcing_reference_utc":selected.utc.isoformat(),
             "project_inputs":{key:{"file":str(p.resolve()),"sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
                             for key,p in [("geometry",args.geometry),("illumination",args.environment),
                                           ("screening_assumptions",args.assumptions)]},
             "active_design":vars(geo.design),"hardware_capacity_J_K":dict(zip(NODE_NAMES[:6],geo.capacity.tolist())),
             "heaters_W":0.,"battery_charge_gate_first_hour_after_exit":recovery_hour,
             "shadow_entry_C":dict(zip(["B","E"],model_checks["shadow_entry"])),
             "mission":case_stats(mission),"v03_comparison":case_stats(old_mission),
             "mission_shadow":case_stats(shadow_mission),"same_entry_40K":case_stats(psr),
             "cool_entry_40K":case_stats(cool_psr),
             "common_entry_trade":{name:case_stats(r) for name,_,r in common_runs},
             "hot_36h":case_stats(hot_36h),"hot_36h_dusty":case_stats(dust_36h),
             "margin_checks":limits,"verification":verification,
             "max_360h_workbook_trace_delta_by_node_K":dict(zip(
                 NODE_NAMES[:6],np.abs(mission.states_K[:,:6]-K0-geo.published_mission_C)
                 .max(axis=0).tolist())),
             "max_v04_reference_delta_K":max(abs(row["delta_K"]) for row in comparison)}
    (args.output/"summary.json").write_text(json.dumps(summary,indent=2,ensure_ascii=False),encoding="utf-8")
    return summary


def main() -> None:
    parser=argparse.ArgumentParser(description="Peary 2028 rover v0.4 nonlinear thermal solver")
    parser.add_argument("--geometry",type=Path,default=HERE/"inputs"/"ROVER_GEOMETRY_Peary_2028_v04.xlsx")
    parser.add_argument("--environment",type=Path,default=HERE/"inputs"/"Copy of Environment and illumination DATAA.xlsx")
    parser.add_argument("--assumptions",type=Path,default=HERE/"screening_assumptions.json")
    parser.add_argument("--output",type=Path,default=HERE/"results")
    parser.add_argument("--method",choices=("trapezoid","backward-euler"),default="trapezoid")
    parser.add_argument("--step-seconds",type=int,default=20)
    args=parser.parse_args()
    if args.step_seconds<=0 or 3600%args.step_seconds:
        parser.error("--step-seconds must be a positive integer divisor of 3600.")
    results=execute(args)
    end=results["mission_shadow"]["end_C"]
    hot=results["hot_36h"]["end_C"]
    print(f"Shadow exit B={end['B']:+.2f} C, E={end['E']:+.2f} C")
    print(f"36 h hot stress B={hot['B']:+.2f} C, E={hot['E']:+.2f} C")
    print(f"Largest difference from a published v0.4 checkpoint: {results['max_v04_reference_delta_K']:.4g} K")
    print(f"Results written to {args.output.resolve()}")


if __name__=="__main__":
    main()
