"""Run the Peary v0.6 equilibrium and mission cases with NumPy and SciPy."""

import argparse
from math import isfinite
from pathlib import Path

from model import heater_control, initial_conditions, transient
from model.constants import K0
from model.inputs import INPUTS, ROOT
from model.mission_cases import build_cases, read_case_matrix
from reports import thermal as report, validation


def run(args):
    model, hours, shadow, eps = heater_control.setup()
    if not 0 < eps <= 1:
        raise ValueError("The terrain emittance from the illumination file must be in (0, 1].")
    matrix = read_case_matrix()
    cases = build_cases(model, hours, shadow, eps, matrix)
    prepared = initial_conditions.prepare(model, hours, INPUTS/"deployment_temperatures.json")
    traces = {}
    for case in cases:
        initial_K, switch = prepared.state_K, None
        if case.first:
            nominal = traces["mission_nominal"]
            initial_K = nominal.states_K[case.first]
            switch = nominal.switch_state[case.first]
        print(f"Solving {case.name} ({len(case.hours)} h, {args.method})", flush=True)
        traces[case.name] = transient.trajectory(
            case.model, case.hours, case.modes, shadow, initial_K, first=case.first, initial_switch=switch,
            power=case.power_W, step=args.step_seconds, method=args.method, enforce_drive=case.enforce_drive,
        )

    nominal = traces["mission_nominal"]
    audit = transient.verify_integration(cases, traces, shadow, args.step_seconds, args.method)
    audit.update(report.verify_jacobian(model, nominal.states_K[shadow.start]))
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    steady, links = report.write_steady_cases(out, cases, traces, shadow, prepared.state_K, args.steady_guess_c)
    audit["steady_network_max_nodal_residual_W"] = max(r["max_node_residual_W"] for r in steady)
    audit["steady_max_difference_from_numpy_newton_K"] = max(r["numpy_newton_max_difference_K"] for r in steady)
    audit["max_step_energy_residual_W"] = max(t.first_law_W for t in traces.values())
    report.write_outputs(out, args, cases, traces, shadow, matrix, audit, links, prepared)
    validation.write_validation(
        out, cases, traces, INPUTS/"ROVER_GEOMETRY_Peary_2028_v06.xlsx", prepared,
        shadow, matrix, args.baseline_margins,
    )
    print(f"Completed. Results saved to {out}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT/"run")
    parser.add_argument("--baseline-margins", type=Path,
                        help="Optional earlier temperature_margins.csv for a before/after comparison.")
    parser.add_argument("--method", choices=("Radau", "BDF"), default="Radau")
    parser.add_argument("--step-seconds", type=int, choices=(20, 30, 60), default=60,
                        help="Thermostat and temperature sample interval. SciPy adapts its internal steps.")
    parser.add_argument("--steady-guess-c", type=float,
                        help="Optional uniform override for the steady solver seed (default: per-node h0 vector).")
    args = parser.parse_args()
    if args.steady_guess_c is not None and (not isfinite(args.steady_guess_c) or args.steady_guess_c <= -K0):
        parser.error("The steady-state Newton guess must be above absolute zero.")
    run(args)


if __name__ == "__main__":
    main()
