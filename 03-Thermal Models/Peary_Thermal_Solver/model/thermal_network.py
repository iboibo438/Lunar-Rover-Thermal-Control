"""Core rover heat balances and their analytic Jacobian."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .constants import A, B, C, E, N_NODES, R, SIGMA, SOLAR_CELLS, SURFACE_NAMES, W
from .environment import Hour
from .geometry import Design, Geometry
from .hardware_sizing import radiator_heat_flow
from .radiation import sunlight_projection, view_factors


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
        return radiator_heat_flow(self.d, t[W], t[R])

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
