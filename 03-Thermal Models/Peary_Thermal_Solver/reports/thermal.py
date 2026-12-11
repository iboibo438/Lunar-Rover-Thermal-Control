"""Expand the algebraic states and export thermal-model evidence in engineering units."""

from collections import defaultdict
from datetime import timedelta
from math import asin, degrees, pi, sqrt
import json

import numpy as np
import scipy

from model import steady_state, transient
from model.constants import A, B, C, E, K0, NODE_NAMES, R, SIGMA, SURFACE_NAMES, W
from model.environment import without_drive_load
from model.radiation import view_rows
from model.steady_state import damped_newton, norm_inf

from . import heater_use
from .csv_output import write_csv


class Snapshot:
    """A fixed forcing and heater state, shared by temperature, face and heat-flow reports."""

    def __init__(self, model, hour, temperature, patch_W):
        self.model = model
        self.rover = model.rover
        self.hour = hour
        self.t = temperature
        self.qh = patch_W
        self.force = self.rover.forcing(hour)
        self.base_t = self.rover.base.complete_temperatures(temperature[:6], self.force.base_forcing)
        self.outer_indices = np.flatnonzero(self.rover.mask)
        self.outer = self.rover.covers_K(temperature, self.force)
        self.heaters = model.patch_temperature(temperature, patch_W)

    def temperatures(self):
        warm_names = [name.replace("M_", "MLI_W_", 1) for name in NODE_NAMES[6:]]
        outer_names = ["MLI_" + self.rover.names[i] for i in self.outer_indices]
        heater_names = ["H_patch_" + corner for corner in self.model.corners]
        return dict(zip([*self.rover.names, *warm_names, *outer_names, *heater_names],
                        np.concatenate([self.t, self.base_t[6:], self.outer, self.heaters])))

    def residuals(self):
        """Check the 22 differential and 18 reconstructed algebraic equations."""
        r = self.rover
        hardware = r.residual(self.t, self.force)
        hardware[self.model.gearboxes] += self.qh
        warm = r.base.residual(self.base_t, self.force.base_forcing)[6:]
        local = (r.k_mli[r.mask]*(self.t[r.mask]**4-self.outer**4)
                 + self.force.local_cover_input_W[r.mask] - r.k_outer[r.mask]*self.outer**4)
        patches = self.qh - (self.heaters-self.t[self.model.gearboxes])/self.model.bond_R
        return np.concatenate([hardware, warm, local, patches])

    def faces(self):
        r = self.rover
        base = r.base
        f = self.force.base_forcing
        ground, space = f.boundary_exitance
        radiosity = base.j_from_t4@(self.base_t**4) + base.j_from_boundary@f.boundary_exitance
        face_load = base.face_loads(self.base_t, f)
        for i, name in enumerate(SURFACE_NAMES):
            yield {
                "surface": name, "area_m2": float(base.areas[i]),
                "T_surface_C": float(self.base_t[base.geo.face_node[i]]-K0),
                "F_ground": float(base.ground[i]), "F_space": float(base.space[i]),
                "F_rover": float(base.peers[i].sum()),
                **{key: float(values[i]) for key, values in face_load.items()},
                "net_IR_to_space_W": float(base.areas[i]*base.space[i]*(radiosity[i]-space)),
                "net_IR_to_ground_W": float(base.areas[i]*base.ground[i]*(radiosity[i]-ground)),
            }
        for info in self.local_surface_inputs():
            name, area, alpha, eps, projection, temp = info
            term = area*eps*.5
            g, s = term*ground, term*space
            emitted = area*eps*SIGMA*temp**4
            radiosity_local = emitted/area+(1-eps)*.5*(ground+space)
            yield {
                "surface": name, "area_m2": area, "T_surface_C": temp-K0,
                "F_ground": .5, "F_space": .5, "F_rover": 0.,
                "direct_solar_abs_W": area*alpha*self.hour.beam_W_m2*projection,
                "albedo_abs_W": .5*area*alpha*self.hour.terrain_albedo_exitance_W_m2,
                "terrain_IR_abs_W": g, "space_IR_abs_W": s, "rover_IR_abs_W": 0.,
                "emitted_IR_W": emitted, "net_longwave_out_W": emitted-g-s,
                "net_IR_to_space_W": .5*area*(radiosity_local-space),
                "net_IR_to_ground_W": .5*area*(radiosity_local-ground),
            }

    def local_surface_inputs(self):
        r = self.rover
        lateral = abs(float(self.hour.sun_body[1]))
        transverse = sqrt(max(0., 1-lateral**2))
        cover_t = dict(zip(self.outer_indices, self.outer))
        for corner in r.corner_indices:
            for letter, i in corner.items():
                projection = r.vcfg["chassis_solar_projection"]
                if letter in "MG":
                    geom = r.housing["motor" if letter == "M" else "gearbox"]
                    radius, length = geom["radius_mm"]*1e-3, geom["length_mm"]*1e-3
                    silhouette = 2*radius*length*transverse + pi*radius**2*lateral
                    projection = r.gs["housing_sun_visibility"]*min(1., silhouette/(2*pi*radius*(radius+length)))
                area = float(r.exposed_area[i])
                eps = float(r.k_space[i]/(area*SIGMA))
                yield r.names[i]+"_exposed", area, float(r.alpha[i]), eps, projection, float(self.t[i])
                if i in cover_t:
                    yield ("MLI_"+r.names[i], float(r.outer_area[i]), r.gs["blanket_alpha"],
                           r.gs["blanket_outer_emissivity"], projection, float(cover_t[i]))

    def totals(self, faces):
        terms = ("direct_solar_abs_W", "albedo_abs_W", "terrain_IR_abs_W", "space_IR_abs_W",
                 "net_IR_to_space_W", "net_IR_to_ground_W")
        sums = {key: sum(row[key] for row in faces) for key in terms}
        ground_cond = sum(self.rover.groups["T-ground"]*(self.t[ii["T"]]-self.force.ground_K)
                          for ii in self.rover.corner_indices)
        source = float(self.hour.loads_W.sum())
        electric = self.force.base_forcing.electrical_export_W
        heat = float(self.qh.sum())
        net = (source + heat + sums["direct_solar_abs_W"] + sums["albedo_abs_W"] - electric
               - sums["net_IR_to_space_W"] - sums["net_IR_to_ground_W"] - ground_cond)
        diff = float(net - (self.rover.external(self.t, self.force)+heat))
        if abs(diff) > 2e-8:
            raise RuntimeError("The direct face ledger does not close against the rover-boundary equation.")
        return {
            **sums, "rover_equipment_dissipation_W": source, "heater_command_W": heat,
            "solar_array_electrical_export_W": electric, "net_conduction_to_ground_W": float(ground_cond),
            "net_heat_into_rover_W": float(net), "face_boundary_check_W": diff,
        }

    def links(self):
        r = self.rover
        base = r.base
        for name, i, j, conductance in base.fixed_links:
            yield name, r.names[i], r.names[j], conductance*(self.t[i]-self.t[j])
        yield "W-R valve", "W", "R", base.radiator_flow(self.t)[0]
        for i, coefficient in enumerate(base.mli_k, 6):
            name = NODE_NAMES[i].replace("M_", "MLI_W_", 1)
            yield "Warm-box MLI", "W", name, coefficient*(self.t[W]**4-self.base_t[i]**4)
        face_j = base.j_from_t4@(self.base_t**4) + base.j_from_boundary@self.force.base_forcing.boundary_exitance
        for pair in base.geo.pairs:
            yield ("Mutual longwave", SURFACE_NAMES[pair.cover], SURFACE_NAMES[pair.back],
                   pair.exchange_area_m2*(face_j[pair.cover]-face_j[pair.back]))
        for corner, link, i, j, conductance in r.branch_indices:
            yield link, r.names[i], r.names[j], conductance*(self.t[i]-self.t[j])
        for corner, gear, suspension, wheel, patch_T in zip(
                self.model.corners, self.model.gearboxes, self.model.suspension,
                (ii["T"] for ii in r.corner_indices), self.heaters):
            yield "Heater leads", r.names[gear], r.names[suspension], self.model.lead_G*(self.t[gear]-self.t[suspension])
            yield "Heater bond", "H_patch_"+corner, r.names[gear], (patch_T-self.t[gear])/self.model.bond_R
            yield "Wheel terrain contact", r.names[wheel], "Terrain", r.groups["T-ground"]*(self.t[wheel]-self.force.ground_K)
        for i, outer in zip(self.outer_indices, self.outer):
            yield "Housing MLI", r.names[i], "MLI_"+r.names[i], r.k_mli[i]*(self.t[i]**4-outer**4)


def verify_jacobian(model, initial):
    rover = model.rover
    # Place W–R on each smooth branch of the valve law before differentiating.
    d = rover.base.d
    check = [
        ("closed", d.valve_closed_K-2, d.valve_closed_K-15),
        ("modulating", (d.valve_closed_K+d.valve_open_K)/2, d.valve_closed_K-15),
        ("open", d.valve_open_K+2, d.valve_closed_K-15),
        ("reverse", d.valve_open_K+2, d.valve_open_K+12),
    ]
    direction = np.eye(rover.size)*1e-3
    # Any constant boundary term cancels in the centered difference. Compare the
    # temperature-dependent part with an independently assembled finite difference.
    def net(t):
        q = rover.linear@t + rover.fourth@(t**4)
        wr = rover.base.radiator_flow(t)[0]
        q[W] -= wr
        q[R] += wr
        return q

    errors = {}
    for name,w,r in check:
        t = initial.copy()
        t[W], t[R] = w,r
        numerical = np.column_stack([(net(t+dt)-net(t-dt))/(2e-3) for dt in direction])
        errors[name] = float(np.max(np.abs(numerical-rover.jacobian(t))))
    if max(errors.values()) > 1e-6:
        raise RuntimeError("The analytic Jacobian disagrees with centered finite differences.")
    patch = model.config["patch"]
    expected_K = (20*patch["bond_thickness_mm"]*1e3 /
                  (patch["bond_k_W_mK"]*patch["arc_width_mm"]*patch["axial_length_mm"]))
    model_K = model.patch_temperature(initial, np.full(4,20.)) - initial[model.gearboxes]
    error = norm_inf(model_K-expected_K)
    if error > 1e-9:
        raise RuntimeError("Heater bond fails the independent t/(kA) check.")
    return {"jacobian_fd_max_error_W_K_by_valve_region": errors, "patch_bond_drop_at_20W_K": expected_K,
            "patch_bond_first_principles_error_K": error}


def jacobian_rows(label, rover, matrix, derivative="dR_dT", units="W_K"):
    for i, row in enumerate(matrix):
        yield {"case": label, "residual_node": rover.names[i],
               **{f"{derivative}_{name}_{units}": float(value) for name,value in zip(rover.names,row)}}


def link_rows(label, snapshot, i):
    return ({"case": label, "elapsed_h": i, "link": link, "from": start, "to": end,
             "heat_from_to_W": float(q)} for link,start,end,q in snapshot.links())


def write_steady_cases(output, cases, traces, shadow, initial_K, guess_C=None):
    by_name = {case.name:case for case in cases}
    mission = by_name["mission_nominal"]
    plans = [(case.name+"_fixed_off", case, case.hours[0], 0.) for case in cases
             if not case.name.startswith(("mission", "cold_survival"))
             and case.name != "cold_operational_passive"]
    plans.append(("nominal_terrain_shadow_equilibrium_off", mission, mission.hours[shadow.start], 0.))
    cold = by_name["cold_survival_40K"]
    cold_forcing = cold.hours[shadow.start-cold.first]
    plans += [("40K_equilibrium_off", cold, cold_forcing, 0.),
              ("40K_equilibrium_held_on", cold, cold_forcing, cold.power_W)]
    temperatures, matrices, history, links, balances = [], [], [], [], []
    for name, case, hour, watts_each in plans:
        model = case.model
        r = model.rover
        force = r.forcing(hour)
        heat = np.zeros(r.size)
        heat[model.gearboxes] = watts_each

        def balance(t):
            return r.residual(t,force)+heat

        starting = initial_K
        seed_label = "per-node deployment temperatures"
        if guess_C is not None:
            starting = np.full(r.size, guess_C+K0)
            seed_label = "requested uniform equilibrium guess"
        try:
            solution, evaluations = steady_state.equilibrium(balance, r.jacobian, starting, name)
        except (RuntimeError,np.linalg.LinAlgError):
            # Use the transient endpoint as a second seed if the equilibrium solver stalls.
            starting = traces[case.name].states_K[-1]
            seed_label = "transient endpoint after the initial guess stalled"
            solution, evaluations = steady_state.equilibrium(balance, r.jacobian, starting, name)
        reference = damped_newton(balance, r.jacobian, initial_K, name)
        reference_delta_K = norm_inf(solution.x-reference.state_K)
        if reference_delta_K > 1e-4:
            raise RuntimeError(f"{name}: SciPy and the independent Newton solve differ by {reference_delta_K:.3g} K.")
        s = Snapshot(model,hour,solution.x,np.full(4,watts_each))
        node_residuals = s.residuals()
        residual = norm_inf(node_residuals)
        if residual > steady_state.STEADY_BALANCE_TOL_W:
            raise RuntimeError(f"{name}: one of the full network balances exceeds the residual tolerance.")
        temperatures.append({
            "case": name, "boundary_reference_utc": hour.utc.isoformat(), "terrain_K": hour.terrain_K,
            "fixed_patch_W_each": watts_each, "requested_guess_C": guess_C, "seed_used": seed_label,
            "scipy_evaluations": solution.nfev, "scipy_jacobian_evaluations": solution.njev,
            "scipy_status": solution.status, "max_node_residual_W": residual,
            "numpy_newton_max_difference_K": reference_delta_K,
            **{f"T_{n}_C": float(t-K0) for n,t in s.temperatures().items()}, **s.totals(list(s.faces())),
        })
        matrices.extend(jacobian_rows(name,r,r.jacobian(solution.x)))
        history.extend({"case": name, "seed": seed_label, **h} for h in evaluations)
        links.extend(link_rows(name,s,0))
        balances.extend({"case": name, "node": node, "temperature_C": float(t-K0),
                         "net_node_residual_W": float(q)}
                        for (node,t),q in zip(s.temperatures().items(),node_residuals))
    write_csv(output/"steady_state_results.csv",temperatures)
    write_csv(output/"steady_jacobian_W_K.csv",matrices)
    write_csv(output/"steady_solver_evaluations.csv",history)
    write_csv(output/"steady_node_balances.csv",balances)
    return temperatures, links


def margin_rows(case, trace, deployment_limits_C):
    model = case.model
    r = model.rover
    limits = model.config["limits_C"]
    reference_limits = r.vcfg["limits_C"]
    full = np.full(len(case.hours), True)
    drive = np.asarray(case.modes) == "Drive"
    tests = [
        ("C exposed chassis", [C], limits["exposed_frame_survival_min"], None, full, "Survival"),
        ("M motors", model.motors, limits["motor_survival_min"], limits["mobility_survival_max"], full, "Survival"),
        ("G gearboxes", model.gearboxes, limits["gearbox_survival_min"], limits["mobility_survival_max"], full, "Survival"),
        ("B battery", [B], *reference_limits["battery_discharge"], full, "Discharge thermal screen"),
        ("E protected electronics", [E], *reference_limits["electronics"], full, "Powered"),
        ("A solar arrays", [A], *reference_limits["solar_array"], full, "Array screening range"),
        ("S suspensions", model.suspension, *deployment_limits_C["S"], full, "Suspension survival"),
        ("T wheels", model.wheels, *deployment_limits_C["T"], full, "Wheel survival"),
    ]
    if drive.any():
        tests.extend((label, ids, limits["drive_min"], limits["drive_max"], drive, "Scheduled drive")
                     for label,ids in (("M motors",model.motors),("G gearboxes",model.gearboxes)))
    for label, ids, low, high, mask, mode in tests:
        minimum = float(trace.minimum_K[mask][:,ids].min()-K0)
        maximum = float(trace.maximum_K[mask][:,ids].max()-K0)
        cold, hot = minimum-low, None if high is None else high-maximum
        yield {
            "case": case.name, "component": label, "criterion": mode,
            "hours_checked": int(mask.sum()), "min_C": minimum, "max_C": maximum,
            "lower_C": low, "upper_C": high, "cold_margin_K": cold, "hot_margin_K": hot,
            "passes_temperature_screen": cold >= 0 and (hot is None or hot >= 0),
        }


def view_factor_rows(model, hour, initial):
    s = Snapshot(model,hour,initial,np.zeros(4))
    base_r = model.rover.base
    peers = [f"F_to_{name}" for name in SURFACE_NAMES]
    for row in view_rows(base_r):
        yield {"surface": row["face"], "model": "reciprocal face radiosity", "area_m2": row["area_m2"],
               "solar_absorptance": row["solar_absorptance"], "IR_emittance": row["IR_emittance"],
               "F_ground": row["F_ground"], "F_space": row["F_space"], "F_rover_total": row["F_rover_total"],
               **{label: row[label] for label in peers}}
    for name,area,alpha,eps,_,_ in s.local_surface_inputs():
        yield {"surface": name, "model": "mobility surface screening proxy", "area_m2": area,
               "solar_absorptance": alpha, "IR_emittance": eps,
               "F_ground": .5, "F_space": .5, "F_rover_total": 0.,
               **dict.fromkeys(peers,0.)}


def trace_row(case, trace, index, sample, surface_totals):
    finished = index == len(case.hours)
    following = min(index,len(case.hours)-1)
    h = sample.hour
    base = case.model.rover.base
    requested_W = float(case.hours[following].loads_W[C])
    on, off = case.model.thresholds(case.modes[following])
    bank_Wh = None if finished else float(trace.patch_Wh[index].sum())
    delivered_minutes = ([None]*4 if finished else
        [float(e*60/case.power_W) if case.power_W else 0. for e in trace.patch_Wh[index]])
    return {
        "case": case.name, "elapsed_h": case.first+index,
        "utc": (case.hours[0].utc+timedelta(hours=index)).isoformat(),
        "forcing_reference": "last interval at endpoint" if finished else "following hour",
        "terrain_shadow": int(h.shadow), "equipment_mode": h.mode,
        "requested_drive_W": requested_W, "applied_drive_W": float(h.loads_W[C]),
        "next_hour_drive_admitted_min": None if finished else float(trace.drive_admitted_seconds[index]/60),
        "next_hour_drive_blocked_min": None if finished else float(trace.drive_blocked_seconds[index]/60),
        "next_hour_drive_heat_Wh": None if finished else float(trace.drive_dissipation_Wh[index]),
        "next_hour_charge_temperature_eligible_min": (
            None if finished else float(trace.charge_eligible_seconds[index]/60)),
        "heater_mode": case.modes[following], "heater_on_C": on, "heater_off_C": off,
        "terrain_K": h.terrain_K, "direct_sun_W_m2": h.beam_W_m2,
        "terrain_albedo_W_m2": h.terrain_albedo_exitance_W_m2,
        "terrain_IR_W_m2": h.terrain_ir_exitance_W_m2,
        **{f"sun_{axis}": float(value) for axis,value in zip("XYZ",h.sun_body)},
        **{f"T_{name}_C": float(value-K0) for name,value in sample.temperatures().items()},
        **{f"heater_{corner}_command_W": float(value) for corner,value in zip(case.model.corners,sample.qh)},
        **{f"heater_{corner}_on_min": value for corner,value in zip(case.model.corners,delivered_minutes)},
        "next_hour_delivered_Wh": bank_Wh, "valve_fraction": base.radiator_flow(sample.t)[3],
        **surface_totals,
    }


def stats_row(case, trace):
    rover = case.model.rover
    return {
        "case": case.name, "source": case.source, "attitude": case.attitude, "optics": case.optics,
        "time_in_case_h": len(case.hours), "first_project_hour": case.first,
        "environment_reference_utc": case.hours[0].utc.isoformat(),
        "initial_sun_elevation_local_deg": degrees(asin(float(case.hours[0].sun_body[2]))),
        "maximum_solar_beam_W_m2": float(max(h.beam_W_m2 for h in case.hours)),
        "min_terrain_K": float(min(h.terrain_K for h in case.hours)),
        "max_terrain_K": float(max(h.terrain_K for h in case.hours)),
        "available_power_per_patch_W": case.power_W,
        "drive_interlock_enforced": case.enforce_drive,
        "drive_requested_h": float(trace.drive_requested_seconds.sum()/3600),
        "drive_blocked_h": float(trace.drive_blocked_seconds.sum()/3600),
        "drive_heat_Wh": float(trace.drive_dissipation_Wh.sum()),
        "heater_Wh": float(trace.patch_Wh.sum()), "peak_heater_W": float(trace.bank_peak_W.max()),
        "max_energy_balance_error_W": trace.first_law_W, "integrated_energy_residual_J": trace.first_law_J,
        **(trace.solver_counts or {}),
        "min_C": {name: float(t-K0) for name,t in zip(rover.names,trace.minimum_K.min(axis=0))},
        "max_C": {name: float(t-K0) for name,t in zip(rover.names,trace.maximum_K.max(axis=0))},
    }


def write_deployment(output, mission, nominal, prepared):
    model = mission.model
    initial = nominal.states_K[0]
    switch = model.switch(initial, nominal.switch_state[0], mission.modes[0], mission.power_W)
    hour = mission.hours[0]
    if not nominal.starting_drive_admitted[0]:
        hour = without_drive_load(hour)
    snapshot = Snapshot(model, hour, initial, switch.delivered_W)
    temperatures_C = {name: float(value-K0) for name, value in snapshot.temperatures().items()}
    net_W = snapshot.residuals()
    initial_rows = []
    for i, (name, temperature_C) in enumerate(temperatures_C.items()):
        bounds = prepared.limits_C.get(name.split("_", 1)[0])
        low, high = bounds if bounds is not None else (None, None)
        passes = None if low is None else low <= temperature_C and (high is None or temperature_C <= high)
        initial_rows.append({
            "node": name, "temperature_C": temperature_C,
            "minimum_C": low, "maximum_C": high, "passes_h0_temperature_screen": passes,
            "net_heat_into_node_W": float(net_W[i]),
        })
    write_csv(output/"initial_node_temperatures.csv", initial_rows)
    def initial_links():
        for name, a, b, q in snapshot.links():
            start, end = (a, b) if q >= 0. else (b, a)
            if q == 0.:
                start = end = ""
            yield {"link": name, "positive_from": a, "positive_to": b, "signed_heat_W": float(q),
                   "actual_from": start, "actual_to": end, "magnitude_W": float(abs(q))}

    write_csv(output/"initial_heat_flows_W.csv", initial_links())

    failed = [row["node"] for row in initial_rows if row["passes_h0_temperature_screen"] is False]
    return {
        "state_basis": prepared.basis,
        "standby_loads_for_initial_protected_gradient_W": prepared.standby_loads_W,
        "wheel_and_suspension_screen_source": prepared.wheel_and_suspension_screen_source,
        "h0_failed_temperature_screens": failed,
        "h0_initial_patch_power_W_each": dict(zip(model.corners, map(float, switch.delivered_W))),
        "first_hour_minimum_C_by_stored_node": {
            name: float(t-K0) for name, t in zip(model.rover.names, nominal.minimum_K[0])
        },
        "initial_C_by_node": temperatures_C,
    }


def write_outputs(output, args, cases, traces, shadow, matrix, audit, steady_links, prepared):
    mission = cases[0]
    nominal = traces[mission.name]
    model = mission.model
    startup = write_deployment(output, mission, nominal, prepared)
    start = shadow.start - model.control["lead_hours"]
    nominal_rows, comparison_rows, all_faces, links, margins, cases_summary = [], [], [], [], [], []
    nominal_heat_flows = []
    for case in cases:
        trace = traces[case.name]
        margins.extend(margin_rows(case, trace, prepared.limits_C))
        cases_summary.append(stats_row(case,trace))
        row_store = nominal_rows if case.name == mission.name else comparison_rows
        milestones = {0,len(case.hours),shadow.start-case.first,shadow.stop-case.first}
        for i,t in enumerate(trace.states_K):
            at = min(i,len(case.hours)-1)
            h = case.hours[at]
            switch = trace.switch_state[i]
            if i < len(case.hours):
                switch = case.model.switch(t,switch,case.modes[i],case.power_W)
                drive_admitted = trace.starting_drive_admitted[i]
            else:
                drive_admitted = trace.ending_drive_admitted[-1]
            if not drive_admitted:
                h = without_drive_load(h)
            s = Snapshot(case.model,h,t,switch.delivered_W)
            surfaces = list(s.faces())
            row = trace_row(case,trace,i,s,s.totals(surfaces))
            row_store.append(row)
            if case.name == mission.name:
                link_totals = defaultdict(float)
                for link, _, _, signed_W in s.links():
                    link_totals[link] += signed_W
                nominal_heat_flows.append({
                    "elapsed_h": case.first+i, "utc": row["utc"],
                    **{f"{link}_W": value for link,value in link_totals.items()},
                })
            all_faces.extend({"case":case.name,"elapsed_h":case.first+i,"utc":row["utc"],**face}
                             for face in surfaces)
            if i in milestones:
                links.extend(link_rows(case.name,s,case.first+i))

    write_csv(output/"mission_hourly.csv",nominal_rows)
    write_csv(output/"other_cases_hourly.csv",comparison_rows)
    write_csv(output/"terrain_shadow_and_recovery.csv",nominal_rows[start:])
    write_csv(output/"face_heat_rates_hourly.csv",all_faces)
    write_csv(output/"thermal_link_checkpoints_W.csv",[*links,*steady_links])
    write_csv(output/"nominal_signed_links_hourly.csv",nominal_heat_flows)
    write_csv(output/"nominal_view_factors.csv",view_factor_rows(model,mission.hours[0],nominal.states_K[0]))
    write_csv(output/"temperature_margins.csv",margins)
    write_csv(output/"case_matrix.csv",(
        {key:value for key,value in case.items() if key not in ("min_C","max_C")} for case in cases_summary
    ))
    write_csv(output/"heater_mode_hours.csv",heater_use.mode_totals(mission.modes,nominal,model.power_W))
    heater_use.write_schedule(output,model,mission.hours,mission.modes,nominal)
    first_snapshot = Snapshot(model,mission.hours[0],nominal.states_K[0],np.zeros(4))
    names = list(first_snapshot.temperatures())
    write_csv(output/"node_inventory.csv",(
        {"node": name, "heat_capacity_J_K": float(model.rover.capacity[i]) if i < model.rover.size else 0.,
         "temperature_unknown": "stored" if i < model.rover.size else "algebraic"}
        for i,name in enumerate(names)))
    rates = nominal.maximum_step_rate_K_min[shadow.start:shadow.stop+1]
    rate_limit = matrix["legacy_transition_rate_C_min"]
    max_rates = []
    for i,name in enumerate(model.rover.names):
        hour_index = shadow.start+int(rates[:,i].argmax())
        speed = float(nominal.maximum_step_rate_K_min[hour_index,i])
        max_rates.append({"node": name, "peak_substep_rate_C_min": speed,
                          "hour_of_peak": hour_index, "hour_utc": mission.hours[hour_index].utc.isoformat(),
                          "legacy_reference_rate_C_min": rate_limit,
                          "exceeds_legacy_rate": None if rate_limit is None else speed>rate_limit})
    write_csv(output/"terrain_transition_rates.csv",max_rates)
    rover = model.rover
    rhs_jac = rover.jacobian(nominal.states_K[shadow.start]) / rover.capacity[:, None]
    write_csv(output/"transient_shadow_entry_jacobian_per_s.csv",
                  jacobian_rows("temperature RHS at terrain entry", rover, rhs_jac, "dTdot_dT", "per_s"))

    q = model.config["limits_C"]
    actual = [float(np.min(nominal.minimum_K[:,ids])-K0) for ids in ([C],model.motors,model.gearboxes)]
    charge_low,charge_high = model.rover.vcfg["limits_C"]["battery_charge"]
    warm_enough = [row["elapsed_h"] for row in nominal_rows[shadow.stop:-1]
                   if row["direct_sun_W_m2"] > 0 and charge_low <= row["T_B_C"] <= charge_high]
    stats = {
        "revision": "v0.6 repair with updated mobility survival limits", "method": args.method, "step_s": args.step_seconds,
        "solvers": {
            "numpy_version": np.__version__, "scipy_version": scipy.__version__,
            "equilibrium": "scipy.optimize.least_squares (trf)",
            "transient": f"scipy.integrate.solve_ivp ({args.method})",
            "thermostat_and_temperature_sample_interval_s": args.step_seconds,
            "maximum_internal_time_step_s": transient.MAX_INTERNAL_STEP_S,
            "relative_tolerance": transient.RTOL,
            "absolute_temperature_tolerance_K": transient.TEMPERATURE_ATOL_K,
            "absolute_energy_tolerance_J": transient.ENERGY_ATOL_J,
        },
        "steady_initial_guess_C": args.steady_guess_c,
        "mission_hours": len(mission.hours), "physical_temperature_nodes": model.rover.size,
        "algebraic_temperature_nodes": 6+int(model.rover.mask.sum())+len(model.corners),
        "deployment": startup,
        "nominal_failed_temperature_screens": [
            row["component"] for row in margins
            if row["case"] == mission.name and not row["passes_temperature_screen"]
        ],
        "start_utc": mission.hours[0].utc.isoformat(),
        "end_utc": (mission.hours[-1].utc+timedelta(hours=1)).isoformat(),
        "shadow_hours": [shadow.start,shadow.stop], "shadow_start_utc": mission.hours[shadow.start].utc.isoformat(),
        "shadow_end_utc": mission.hours[shadow.stop].utc.isoformat(),
        "preheat_start_utc": mission.hours[start].utc.isoformat(),
        "nominal": heater_use.summary(model,nominal,shadow,mission.modes),
        **{
            key: heater_use.summary(case.model,traces[case.name],shadow,case.modes)
            for key, name in (("regulated_40K", "cold_survival_40K"),
                              ("fixed_resistor_40K", "cold_survival_40K_low_bus"))
            for case in cases if case.name == name
        },
        "nominal_first_charge_temperature_eligible_hour_after_shadow": warm_enough[0]-shadow.stop if warm_enough else None,
        "nominal_first_charge_eligible_mission_hour_on_control_grid": nominal.first_charge_eligible_hour_after_shadow,
        "nominal_terrain_window_peak_substep_rate_C_min_by_node": {
            row["node"]: row["peak_substep_rate_C_min"] for row in max_rates},
        "largest_terrain_transition_rate": max(max_rates,key=lambda row:row["peak_substep_rate_C_min"]),
        "workbook_reference_comparison": {
            "reference": "Cached v0.6 results with uniform +20 C initialization",
            "C_M_G_minimum_delta_K": [a-b for a,b in zip(actual,matrix["reference_minima"])],
            "total_heater_delta_Wh": float(nominal.patch_Wh.sum()-1000*matrix["reference_total_kWh"]),
        },
        "verification": audit, "cases": cases_summary,
        "limits_C": {**q, "wheel_survival_range": prepared.limits_C["T"],
                     "suspension_survival_range": prepared.limits_C["S"]},
    }
    (output/"summary.json").write_text(json.dumps(stats,indent=2,allow_nan=False),encoding="utf8")
