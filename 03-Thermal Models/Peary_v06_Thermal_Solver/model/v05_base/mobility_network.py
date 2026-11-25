"""v0.5 Peary mobility subnetwork, coupled to the v0.4 mission solver.

The 22 hardware temperatures are solved with the same damped Newton method.
Warm-box and local MLI covers satisfy a zero-storage balance in T**4. Separate
calendar forcing is retained for every one of the 360 v0.4 mission intervals.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, replace
from datetime import timedelta
import json
from math import pi, sqrt
from pathlib import Path
import sys

import numpy as np

from conductance import build_branches, exposed_geometry

HERE=Path(__file__).resolve().parent
V04=HERE/"v04_base"
if not V04.is_dir():
    V04=HERE.parent/"2026-11-17_rover_thermal_solver_v04"
sys.path.insert(0,str(V04))
import peary_thermal as v04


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
        self.base=v04.Network(replace(geo,area=area),replace(geo.design,cg=0.),vcfg)
        self.base_cover_left=self.base.net_t4[6:,6:]
        transform=np.vstack([np.eye(6),-np.linalg.solve(self.base_cover_left,self.base.net_t4[6:,:6])])
        self.base_cover_t4=transform[6:,:]
        self.names=(*v04.NODE_NAMES[:6],*(f"{letter}_{corner}" for corner in self.corners for letter in "MGST"))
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
                if not all(np.isfinite(properties[field]) and properties[field] > 0
                           for field in ("mass_kg", "cp_J_kgK")):
                    raise ValueError(f"{key} mass and specific heat must be finite and positive.")
                self.capacity[i]=properties["mass_kg"]*properties["cp_J_kgK"]
                if letter in "MG":
                    dims=self.housing[key]
                    exposed = dims["bare_opening_m2"] if blanket_eff else dims["metal_area_m2"]
                    emissivity=self.gs["bare_MG_emissivity"]
                    absorptance=self.gs["bare_MG_alpha"]
                    if blanket_eff:
                        self.outer_area[i]=dims["blanket_outer_m2"]
                        self.k_mli[i]=blanket_eff*v04.SIGMA*dims["covered_metal_m2"]
                        self.k_outer[i]=self.gs["blanket_outer_emissivity"]*v04.SIGMA*self.outer_area[i]
                else:
                    exposed=self.S_area if letter=="S" else self.gs["radiation_area_wheel_m2"]
                    emissivity=vcfg["chassis_ir_emittance"]
                    absorptance=vcfg["chassis_absorptance"]
                if not np.isfinite(exposed) or exposed <= 0:
                    raise ValueError(f"The exposed {key} surface area must be finite and positive.")
                self.exposed_area[i]=exposed
                self.k_space[i]=emissivity*v04.SIGMA*exposed
                self.alpha[i]=absorptance
                self.fourth[i,i]-=self.k_space[i]
                if self.k_mli[i]:
                    self.fourth[i,i]-=self.k_mli[i]*self.k_outer[i]/(self.k_mli[i]+self.k_outer[i])
            for name,i,j in [
                ("C-S",v04.C,ii["S"]),("M-S",ii["M"],ii["S"]),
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
        drive_heat=float(hour.loads_W[v04.C])
        base_loads=hour.loads_W.copy()
        base_loads[v04.C]=0.
        bf=self.base.forcing(replace(hour,loads_W=base_loads))
        cover_bias=-np.linalg.solve(self.base_cover_left,bf.constant_W[6:])
        source=np.zeros(self.size)
        source[:6]=bf.constant_W[:6]+self.base.net_t4[:6,6:]@cover_bias
        drive_load=np.zeros(self.size)
        local_solarIR=np.zeros(self.size)
        local_cover_input=np.zeros(self.size)
        sky=self.vcfg["deep_space_K"]
        sky_or_ground=.5*(hour.terrain_ir_exitance_W_m2+v04.SIGMA*sky**4)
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
                local_solarIR[i]=self.exposed_area[i]*self.alpha[i]*incident+self.k_space[i]/v04.SIGMA*sky_or_ground
                local_cover_input[i]=(self.outer_area[i]*self.gs["blanket_alpha"]*incident
                    +self.k_outer[i]/v04.SIGMA*sky_or_ground)
            source[ii["T"]]+=self.groups["T-ground"]*hour.terrain_K
        if not np.isclose(drive_load.sum(),drive_heat):
            raise RuntimeError("Mobility heat allocation does not match the supplied rover schedule.")
        source+=drive_load+local_solarIR
        source[self.mask]+=self.k_mli[self.mask]*local_cover_input[self.mask]/self.denominator
        return Boundary(bf,cover_bias,source,local_solarIR,self.k_space,drive_load,local_cover_input,hour.terrain_K)

    def residual(self,t,force):
        q=self.linear@t+self.fourth@(t**4)+force.constant
        wr,*_=self.base.radiator_flow(t)
        q[v04.W]-=wr
        q[v04.R]+=wr
        return q

    def jacobian(self,t):
        jac=self.linear+self.fourth*(4*t**3)[None,:]
        _,dwr_dW,dwr_dR,_=self.base.radiator_flow(t)
        jac[v04.W,v04.W]-=dwr_dW
        jac[v04.W,v04.R]-=dwr_dR
        jac[v04.R,v04.W]+=dwr_dW
        jac[v04.R,v04.R]+=dwr_dR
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
        incident_blackbody_t4=force.base_forcing.boundary_exitance.mean()/v04.SIGMA
        for corner,ii in zip(self.corners,self.corner_indices):
            paths[corner,"T-ground"]=float(self.groups["T-ground"]*(t[ii["T"]]-force.ground_K))
            for letter in "MG":
                i=ii[letter]
                paths[corner,letter+"-bare IR out"]=float(self.k_space[i]*(t[i]**4-incident_blackbody_t4))
                if self.k_mli[i]:
                    outer4=(self.k_mli[i]*t[i]**4+force.local_cover_input_W[i])/(self.k_mli[i]+self.k_outer[i])
                    paths[corner,letter+"-MLI"]=float(self.k_mli[i]*(t[i]**4-outer4))
        return paths


@dataclass
class Trace:
    states_K: np.ndarray
    minimum_C: np.ndarray
    maximum_C: np.ndarray
    driving_min_C: np.ndarray
    first_law_W: float
    first_law_J: float


def simulate(model,hours,initial_K,dt):
    if dt<1 or 3600%dt:
        raise ValueError("The internal time step must divide 3600 s.")
    t=initial_K.copy()
    samples=[t.copy()]
    minimum=t.copy()
    maximum=t.copy()
    driving_min=np.full(t.size,np.inf)
    integrated=0.
    error=0.
    cap=model.capacity/dt
    indices=np.diag_indices(t.size)
    for hour in hours:
        f=model.forcing(hour)
        ext_prev=model.external(t,f)
        residual_prev=model.residual(t,f)
        if abs(residual_prev.sum()-ext_prev)>1e-8:
            raise RuntimeError("Internal paths do not cancel in the whole-rover heat balance.")
        driving=hour.mode=="traverse"
        if driving:
            driving_min=np.minimum(driving_min,t)
        for _ in range(3600//dt):
            pt=t
            pr=residual_prev
            def residual(new):
                return cap*(new-pt)-.5*(pr+model.residual(new,f))
            def jacobian(new):
                j=-.5*model.jacobian(new)
                j[indices]+=cap
                return j
            solved=v04.damped_newton(residual,jacobian,pt,hour.utc.isoformat())
            t=solved.state_K
            ext=model.external(t,f)
            ext_mean=.5*(ext_prev+ext)
            dE=model.capacity@(t-pt)
            error=max(error,abs(dE/dt-ext_mean))
            integrated+=dt*ext_mean
            ext_prev=ext
            residual_prev=model.residual(t,f)
            minimum=np.minimum(minimum,t)
            maximum=np.maximum(maximum,t)
            if driving:
                driving_min=np.minimum(driving_min,t)
        samples.append(t.copy())
    difference=float(model.capacity@(t-initial_K)-integrated)
    if error>1.2e-6:
        raise RuntimeError("Implicit step failed the discrete whole-rover energy balance.")
    return Trace(np.array(samples),minimum-v04.K0,maximum-v04.K0,driving_min-v04.K0,error,difference)


def check_jacobian(model,t,force):
    eps=1e-3
    vector=np.eye(model.size)*eps
    numeric=np.column_stack([(model.residual(t+u,force)-model.residual(t-u,force))/(2*eps) for u in vector])
    error=float(np.abs(numeric-model.jacobian(t)).max())
    if error>1e-6:
        raise RuntimeError("Analytic Jacobian differs from central finite differences.")
    return error


def summarise(name,model,t,shadow_index):
    focus={}
    for letter in "MGST":
        indices=[ii[letter] for ii in model.corner_indices]
        focus[letter]={"min_C":float(t.minimum_C[indices].min()),"max_C":float(t.maximum_C[indices].max()),
                       "min_traverse_C":float(t.driving_min_C[indices].min()) if np.all(np.isfinite(t.driving_min_C[indices])) else None,
                       "shadow_exit_min_C":float((t.states_K[shadow_index,indices]-v04.K0).min())}
    for i,key in [(v04.B,"B"),(v04.E,"E"),(v04.C,"C")]:
        focus[key]={"min_C":float(t.minimum_C[i]),"max_C":float(t.maximum_C[i]),
                    "shadow_exit_min_C":float(t.states_K[shadow_index,i]-v04.K0)}
    return {"case":name,"nodes":focus,"power_balance_error_W":t.first_law_W,"integrated_closure_J":t.first_law_J}


def output_trace(path,model,trace,start):
    rows=({"utc":(start+timedelta(hours=i)).isoformat(),"elapsed_h":i,
           **{name+"_C":float(val-v04.K0) for name,val in zip(model.names,state)}} for i,state in enumerate(trace.states_K))
    v04.write_csv(path,rows)


def run():
    p=argparse.ArgumentParser(description="Peary v0.5 motor and gearbox insulation trade")
    p.add_argument("--output",type=Path,default=HERE)
    p.add_argument("--step",type=int,default=60)
    args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    cfg=json.loads((HERE/"mobility_inputs.json").read_text(encoding="utf8"))
    vcfg=json.loads((V04/"screening_assumptions.json").read_text(encoding="utf8"))
    geo=v04.read_geometry(V04/"inputs"/"ROVER_GEOMETRY_Peary_2028_v04.xlsx",vcfg)
    hours,shadow,emissivity=v04.read_environment(V04/"inputs"/"Copy of Environment and illumination DATAA.xlsx",geo)
    bare=Rover(geo,vcfg,cfg)
    nominal=Rover(geo,vcfg,cfg,cfg["screening"]["mli_eff_nominal"])
    worn=Rover(geo,vcfg,cfg,cfg["screening"]["mli_eff_degraded"])
    initial=np.full(nominal.size,20.+v04.K0)
    initial[:6]=np.array(vcfg["mission_initial_C"])+v04.K0
    traces={}
    summary={}
    for name,model in [("bare",bare),("MLI_nominal",nominal),("MLI_degraded",worn)]:
        print(f"Solving {name} across {len(hours)} h...",flush=True)
        this=simulate(model,hours,initial,args.step)
        traces[name]=this
        summary[name]=summarise(name,model,this,shadow.stop)
        output_trace(args.output/f"mission_{name}.csv",model,this,hours[0].utc)
        print(summary[name]["nodes"]["M"],summary[name]["nodes"]["G"],flush=True)

    entry=traces["MLI_nominal"].states_K[shadow.start]
    window=hours[shadow]
    last=traces["MLI_nominal"].states_K[shadow.stop]
    f_end=nominal.forcing(window[-1])
    jerror=check_jacobian(nominal,last,f_end)
    if args.step%2==0:
        convergence=simulate(nominal,window,entry,args.step//2)
        step_error=float(np.abs(convergence.states_K[-1]-last).max())
        if step_error>.10:
            raise RuntimeError("Refining the shadow solver changed the exit state by more than 0.10 K.")
    else:
        step_error=None
    scenarios={}
    for name,model,forces in [
        ("40K_terrain",nominal,[v04.colder_ground(h,vcfg["cold_trap_K"],emissivity) for h in window]),
        ("contact_h_half",Rover(geo,vcfg,cfg,cfg["screening"]["mli_eff_nominal"],.5),window),
        ("contact_h_double",Rover(geo,vcfg,cfg,cfg["screening"]["mli_eff_nominal"],2.),window),
        ("output_shaft_G_quarter",Rover(geo,vcfg,cfg,cfg["screening"]["mli_eff_nominal"],shaft_scale=.25),window),
    ]:
        tr=simulate(model,forces,entry,args.step)
        scenarios[name]=summarise(name,model,tr,len(forces))
    h0=max((h for h in hours if not h.shadow),key=lambda h:h.beam_W_m2*
        (geo.area[6:10]@v04.sunlight_projection(geo,h.sun_body,vcfg["chassis_solar_projection"])[6:10]))
    sci=max(hours,key=lambda h:h.loads_W[v04.E]).loads_W.copy()
    sci[v04.C]=max(h.loads_W[v04.C] for h in hours)
    assert np.isclose(sci.sum(),geo.combined_hot_W)
    hot=v04.repeat_hour(replace(h0,mode="combined hot stress",loads_W=sci),36)
    hot_summary={}
    for name,model in [("bare",bare),("MLI_nominal",nominal)]:
        tr=simulate(model,hot,initial,args.step)
        hot_summary[name]=summarise(name,model,tr,len(hot))

    ledgers={}
    for name,model in [("bare",bare),("MLI_nominal",nominal)]:
        state=traces[name].states_K[shadow.stop]
        force=model.forcing(window[-1])
        directed=model.directed_losses(state,force)
        ledgers[name]={edge:power for (corner,edge),power in directed.items() if corner=="front_right"}
    cover_report={}
    for ii in nominal.corner_indices[:1]:
        for letter,key in [("M","motor"),("G","gearbox")]:
            i=ii[letter]
            th=last[i]
            tc=((nominal.k_mli[i]*th**4+f_end.local_cover_input_W[i])/
                (nominal.k_mli[i]+nominal.k_outer[i]))**.25
            cover_report[key]={"case_C":float(th-v04.K0),"cover_C":float(tc-v04.K0),
                "MLI_secant_G_W_K":float(nominal.k_mli[i]*(th+tc)*(th*th+tc*tc)),
                "MLI_loss_W":float(nominal.k_mli[i]*(th**4-tc**4))}
    # Sampled first return to the provisional operating threshold under v0.4 recovery loads.
    low=cfg["screening"]["mobility_limit_C"][0]
    post=traces["MLI_nominal"].states_K[shadow.stop:]-v04.K0
    mg=[ii[letter] for ii in nominal.corner_indices for letter in "MG"]
    ready=np.flatnonzero(np.all(post[:,mg]>=low,axis=1))
    # Instantaneous requirement at the operating boundary from the cold
    # nominal shadow-exit sink temperatures. This is a diagnostic load only.
    target=last.copy()
    target[mg]=low+v04.K0
    cold_hold=-nominal.residual(target,f_end)
    outputs={"mission_start_utc":hours[0].utc.isoformat(),
             "mission_end_utc":(hours[-1].utc+timedelta(hours=1)).isoformat(),
             "shadow_start_utc":window[0].utc.isoformat(),
             "shadow_end_utc":(window[-1].utc+timedelta(hours=1)).isoformat(),
             "mission_hours":len(hours),"time_step_s":args.step,
             "conductance_group_W_K_per_corner":nominal.groups,
             "chassis_surface_proxy_m2":nominal.C_area,"suspension_surface_proxy_m2_each":nominal.S_area,
             "housing_geometry_each":nominal.housing,
             "by_case":summary,"end_shadow_flux_W_front_right":ledgers,
             "shadow_entry_MG_C":{name:{
                 key:float((tr.states_K[shadow.start,[ii[key] for ii in nominal.corner_indices]]-v04.K0).min())
                 for key in "MG"} for name,tr in traces.items()},
             "instantaneous_40C_below_zero_hold_load_W_per_corner":{
                 key:float(cold_hold[nominal.corner_indices[0][key]]) for key in "MG"},
             "cover_conductance_at_shadow_end_front_corner":cover_report,
             "shadow_sensitivities_from_nominal_entry":scenarios,
             "hot_36h_cases":hot_summary,"substep_energy_audit_W":max(v.first_law_W for v in traces.values()),
             "jacobian_check_W_K":jerror,"shadow_exit_half_step_difference_K":step_error,
             "first_all_housings_above_limit_hour_after_shadow":int(ready[0]) if ready.size else None}
    (args.output/"mobility_results.json").write_text(json.dumps(outputs,indent=2,ensure_ascii=False),encoding="utf8")
    v04.write_csv(args.output/"conductance_register.csv",nominal.records)
    v04.write_csv(args.output/"shadow_heat_paths.csv",(
        {"case":name,"positive_direction":edge,"W_per_corner":flux}
        for name,rows in ledgers.items() for edge,flux in rows.items()))
    print(json.dumps({k:outputs[k] for k in ["conductance_group_W_K_per_corner",
          "end_shadow_flux_W_front_right","jacobian_check_W_K","shadow_exit_half_step_difference_K",
          "first_all_housings_above_limit_hour_after_shadow"]},indent=2),flush=True)


if __name__=="__main__":
    run()
