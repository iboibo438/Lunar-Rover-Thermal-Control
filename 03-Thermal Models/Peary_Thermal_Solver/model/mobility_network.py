"""Wheel, suspension and drive-housing network assembly."""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import pi, sqrt

import numpy as np

from .constants import C, NODE_NAMES, R, SIGMA, W
from .geometry import exposed_geometry, mobility_thermal_capacitance
from .interfaces import build_branches
from .thermal_network import Network


@dataclass
class Boundary:
    base_forcing: object
    warm_covers_bias: np.ndarray
    constant: np.ndarray
    local_solar_IR_W: np.ndarray
    local_emission_coefficient: np.ndarray
    drive_load_W: np.ndarray
    local_cover_input_W: np.ndarray
    ground_K: float


class Rover:
    """The base rover supplies B,E,W,R,C,A. Add M,G,S,T at each corner."""
    def __init__(self, geo, vcfg, cfg, blanket_eff=None, contact_scale=1., shaft_scale=1.):
        self.cfg=cfg
        self.vcfg=vcfg
        self.gs=cfg["screening"]
        self.corners=cfg["corners"]
        self.housing_eff=blanket_eff
        if blanket_eff is not None and not 0 <= blanket_eff <= 1:
            raise ValueError("Housing blanket effective emittance must be in [0, 1].")
        for name in ("bare_MG_alpha", "bare_MG_emissivity", "blanket_alpha",
                     "blanket_outer_emissivity", "housing_sun_visibility",
                     "motor_fraction_of_mobility_heat"):
            if not 0 <= self.gs[name] <= 1:
                raise ValueError(f"{name} must be in [0, 1].")
        branches=build_branches(cfg,contact_scale)
        if not 0.<shaft_scale<=1.:
            raise ValueError("Shaft conductance scale must be in (0,1].")
        if shaft_scale<1.:
            branches=[
                replace(b,other_K_W=b.other_K_W+(1/shaft_scale-1)*b.register_row()["R_branch_K_W"])
                if b.id=="GT_output" else b for b in branches
            ]
        self.records=[b.register_row() for b in branches]
        self.groups={}
        for row in self.records:
            pair=row["pair"]
            self.groups[pair]=self.groups.get(pair,0.)+row["G_group_W_K"]

        self.C_area,self.S_area,self.housing=exposed_geometry(cfg)
        if self.C_area<=0:
            raise ValueError("Invalid chassis and suspension area allocation.")
        area=geo.area.copy()
        area[-1]=self.C_area
        # Four explicit T-ground paths replace the old C-ground equivalent.
        self.base=Network(replace(geo,area=area),replace(geo.design,cg=0.),vcfg)
        self.base_cover_left=self.base.net_t4[6:,6:]
        transform=np.vstack([np.eye(6),-np.linalg.solve(self.base_cover_left,self.base.net_t4[6:,:6])])
        self.base_cover_t4=transform[6:,:]
        self.names=(*NODE_NAMES[:6],*(f"{letter}_{corner}" for corner in self.corners for letter in "MGST"))
        self.index={name:i for i,name in enumerate(self.names)}
        self.size=len(self.names)
        self.capacity=np.zeros(self.size)
        self.capacity[:6]=geo.capacity
        self.linear=np.zeros((self.size,self.size))
        self.linear[:6,:6]=self.base.net_t[:6,:6]
        self.fourth=np.zeros_like(self.linear)
        self.fourth[:6,:6]=self.base.net_t4[:6,:]@transform
        self.corner_indices=[]
        self.branch_indices=[]
        self.alpha=np.zeros(self.size)
        self.k_space=np.zeros(self.size)
        self.outer_area=np.zeros(self.size)
        self.k_mli=np.zeros(self.size)
        self.k_outer=np.zeros(self.size)
        self.exposed_area=np.zeros(self.size)

        for corner in self.corners:
            ii={letter:self.index[f"{letter}_{corner}"] for letter in "MGST"}
            self.corner_indices.append(ii)
            for key,letter in [("motor","M"),("gearbox","G"),("suspension","S"),("wheel","T")]:
                i=ii[letter]
                properties=cfg["node_properties"][key]
                self.capacity[i]=mobility_thermal_capacitance(properties,key)
                if letter in "MG":
                    dims=self.housing[key]
                    exposed = dims["bare_opening_m2"] if blanket_eff else dims["metal_area_m2"]
                    emissivity=self.gs["bare_MG_emissivity"]
                    absorptance=self.gs["bare_MG_alpha"]
                    if blanket_eff:
                        self.outer_area[i]=dims["blanket_outer_m2"]
                        self.k_mli[i]=blanket_eff*SIGMA*dims["covered_metal_m2"]
                        self.k_outer[i]=self.gs["blanket_outer_emissivity"]*SIGMA*self.outer_area[i]
                else:
                    exposed=self.S_area if letter=="S" else self.gs["radiation_area_wheel_m2"]
                    emissivity=vcfg["chassis_ir_emittance"]
                    absorptance=vcfg["chassis_absorptance"]
                if not np.isfinite(exposed) or exposed <= 0:
                    raise ValueError(f"The exposed {key} surface area must be finite and positive.")
                self.exposed_area[i]=exposed
                self.k_space[i]=emissivity*SIGMA*exposed
                self.alpha[i]=absorptance
                self.fourth[i,i]-=self.k_space[i]
                if self.k_mli[i]:
                    self.fourth[i,i]-=self.k_mli[i]*self.k_outer[i]/(self.k_mli[i]+self.k_outer[i])
            for name,i,j in [
                ("C-S",C,ii["S"]),("M-S",ii["M"],ii["S"]),
                ("G-S",ii["G"],ii["S"]),("M-G",ii["M"],ii["G"]),
                ("G-T",ii["G"],ii["T"]),("S-T",ii["S"],ii["T"]),
            ]:
                self.base.add_edge(self.linear,i,j,self.groups[name])
                self.branch_indices.append((corner,name,i,j,self.groups[name]))
            self.linear[ii["T"],ii["T"]]-=self.groups["T-ground"]

        if not np.all(np.isfinite(self.capacity)) or np.any(self.capacity <= 0):
            raise ValueError("Hardware thermal capacitances must be finite and positive.")
        self.mask=self.k_mli>0
        self.denominator=self.k_mli[self.mask]+self.k_outer[self.mask]

    def forcing(self,hour):
        drive_heat=float(hour.loads_W[C])
        base_loads=hour.loads_W.copy()
        base_loads[C]=0.
        bf=self.base.forcing(replace(hour,loads_W=base_loads))
        cover_bias=-np.linalg.solve(self.base_cover_left,bf.constant_W[6:])
        source=np.zeros(self.size)
        source[:6]=bf.constant_W[:6]+self.base.net_t4[:6,6:]@cover_bias
        drive_load=np.zeros(self.size)
        local_solarIR=np.zeros(self.size)
        local_cover_input=np.zeros(self.size)
        sky=self.vcfg["deep_space_K"]
        sky_or_ground=.5*(hour.terrain_ir_exitance_W_m2+SIGMA*sky**4)
        albedo=.5*hour.terrain_albedo_exitance_W_m2
        lateral=abs(float(hour.sun_body[1]))
        transverse=sqrt(max(0.,1-lateral**2))

        for ii in self.corner_indices:
            motor_share=self.gs["motor_fraction_of_mobility_heat"]
            drive_load[ii["M"]]=drive_heat*motor_share/4
            drive_load[ii["G"]]=drive_heat*(1-motor_share)/4
            for letter,i in ii.items():
                if letter in "MG":
                    key="motor" if letter=="M" else "gearbox"
                    dims=self.housing[key]
                    r=dims["radius_mm"]*1e-3
                    length=dims["length_mm"]*1e-3
                    silhouette=2*r*length*transverse+pi*r*r*lateral
                    projection=self.gs["housing_sun_visibility"]*min(1.,silhouette/(2*pi*r*(r+length)))
                else:
                    projection=self.vcfg["chassis_solar_projection"]
                incident=hour.beam_W_m2*projection+albedo
                local_solarIR[i]=self.exposed_area[i]*self.alpha[i]*incident+self.k_space[i]/SIGMA*sky_or_ground
                local_cover_input[i]=(self.outer_area[i]*self.gs["blanket_alpha"]*incident
                    +self.k_outer[i]/SIGMA*sky_or_ground)
            source[ii["T"]]+=self.groups["T-ground"]*hour.terrain_K
        if not np.isclose(drive_load.sum(),drive_heat):
            raise RuntimeError("Mobility heat allocation does not match the supplied rover schedule.")
        source+=drive_load+local_solarIR
        source[self.mask]+=self.k_mli[self.mask]*local_cover_input[self.mask]/self.denominator
        return Boundary(bf,cover_bias,source,local_solarIR,self.k_space,drive_load,local_cover_input,hour.terrain_K)

    def residual(self,t,force):
        q=self.linear@t+self.fourth@(t**4)+force.constant
        wr,*_=self.base.radiator_flow(t)
        q[W]-=wr
        q[R]+=wr
        return q

    def jacobian(self,t):
        jac=self.linear+self.fourth*(4*t**3)[None,:]
        _,dwr_dW,dwr_dR,_=self.base.radiator_flow(t)
        jac[W,W]-=dwr_dW
        jac[W,R]-=dwr_dR
        jac[R,W]+=dwr_dW
        jac[R,R]+=dwr_dR
        return jac

    def covers_K(self,t,force):
        u=(self.k_mli[self.mask]*t[self.mask]**4+
           force.local_cover_input_W[self.mask])/self.denominator
        return u**.25

    def external(self,t,force):
        # Independently sum energy passing through the system's boundary.
        cover4=self.base_cover_t4@(t[:6]**4)+force.warm_covers_bias
        b4=np.concatenate([t[:6]**4,cover4])
        base_external=force.base_forcing.external_constant_W+self.base.external_from_t4@b4
        local_out=force.local_solar_IR_W.sum()-force.local_emission_coefficient@(t**4)
        cover4=self.covers_K(t,force)**4
        cover_out=force.local_cover_input_W[self.mask].sum()-self.k_outer[self.mask]@cover4
        wheel_ground=sum(self.groups["T-ground"]*(t[ii["T"]]-force.ground_K) for ii in self.corner_indices)
        return float(base_external+local_out+cover_out+force.drive_load_W.sum()-wheel_ground)

    def directed_losses(self,t,force):
        paths={(corner,pair):float(g*(t[i]-t[j])) for corner,pair,i,j,g in self.branch_indices}
        # Local faces see equal fractions of terrain and space in longwave.
        incident_blackbody_t4=force.base_forcing.boundary_exitance.mean()/SIGMA
        for corner,ii in zip(self.corners,self.corner_indices):
            paths[corner,"T-ground"]=float(self.groups["T-ground"]*(t[ii["T"]]-force.ground_K))
            for letter in "MG":
                i=ii[letter]
                paths[corner,letter+"-bare IR out"]=float(self.k_space[i]*(t[i]**4-incident_blackbody_t4))
                if self.k_mli[i]:
                    outer4=(self.k_mli[i]*t[i]**4+force.local_cover_input_W[i])/(self.k_mli[i]+self.k_outer[i])
                    paths[corner,letter+"-MLI"]=float(self.k_mli[i]*(t[i]**4-outer4))
        return paths
