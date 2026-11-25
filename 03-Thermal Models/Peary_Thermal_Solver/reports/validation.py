"""Write requirement checks, before/after comparisons and accepted-step energy evidence."""

from csv import DictReader
from pathlib import Path
import re

import numpy as np
from openpyxl import load_workbook

from model.constants import A, B, K0

from .csv_output import write_csv


def workbook_panel_and_pack_limits(path):
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        geometry = workbook["8. Rover Geometry & Nodes"]

        def numbers(sheet, address, pattern, count):
            value = str(sheet[address].value).replace("−", "-")
            matches = re.findall(pattern, value)
            if len(matches) != count:
                raise ValueError(f"Expected {count} limits at {sheet.title}!{address}.")
            return tuple(float(x) for x in matches)

        temperature = r"([+-]?\d+(?:\.\d+)?)\s*°C"
        warm = numbers(geometry, "G18", temperature, 2)
        radiator = numbers(geometry, "G19", temperature, 2)
        reference_kWh, = numbers(geometry, "B16", r"(\d+(?:\.\d+)?)\s*kWh", 1)
        return warm, radiator, reference_kWh
    finally:
        workbook.close()


def check_row(case, node, criterion, basis, unit, minimum=None, maximum=None,
              low=None, high=None, status=None, first_interval=None):
    cold = None if minimum is None or low is None else minimum-low
    hot = None if maximum is None or high is None else high-maximum
    margins = [value for value in (cold, hot) if value is not None]
    if status is None:
        status = ("PASS" if min(margins) >= 0 else "FAIL") if margins else "UNVERIFIED"
    return {
        "case": case, "component": node, "criterion": criterion, "basis": basis, "unit": unit,
        "observed_min": minimum, "observed_max": maximum,
        "lower_limit": low, "upper_limit": high, "lower_margin": cold, "upper_margin": hot,
        "status": status, "first_outside_interval_start_h": first_interval,
    }


def temperature_rows(case, trace, tests):
    for node, column, name, basis, low, high, mask in tests:
        starts = np.flatnonzero(mask)
        if not starts.size:
            continue
        mins = trace.minimum_K[starts, column]-K0
        maxs = trace.maximum_K[starts, column]-K0
        outside = (mins < (-np.inf if low is None else low)) | (maxs > (np.inf if high is None else high))
        failing = starts[outside]
        yield check_row(case.name, node, name, basis, "°C", float(mins.min()), float(maxs.max()),
                        low, high, first_interval=int(failing[0])+case.first if failing.size else None)


def component_checks(cases, traces, geometry_path, prepared, shadow, case_matrix):
    warm, radiator, reference_kWh = workbook_panel_and_pack_limits(geometry_path)
    energy_reference_Wh = 1000*reference_kWh*case_matrix["shadow_design_energy_fraction"]
    rate_limit = case_matrix["legacy_transition_rate_C_min"]
    for case in cases:
        trace = traces[case.name]
        model = case.model
        rover = model.rover
        active = model.config["limits_C"]
        generic = rover.vcfg["limits_C"]
        tdr = "Peary v0.6 requirements, §6 and TDR-02 to TDR-14"
        legacy = "Geometry & Nodes, rows 18–19, legacy screen"
        mobility_basis = prepared.wheel_and_suspension_screen_source
        matrix = "Geometry workbook, Env Design Case Matrix, design screen"
        all_hours = np.ones(len(case.hours), dtype=bool)
        shadow_hours = np.array([h.shadow for h in case.hours])
        operating = trace.drive_requested_seconds > 0
        rules = {
            "B": ("Discharge temperature", tdr, *generic["battery_discharge"]),
            "E": ("Powered electronics", tdr, *generic["electronics"]),
            "W": ("Warm panel", legacy, *warm),
            "R": ("Radiator coating", legacy, *radiator),
            "C": ("Exposed chassis survival", tdr, active["exposed_frame_survival_min"], None),
            "A": ("Array temperature screen", tdr, *generic["solar_array"]),
            "M": ("Motor survival", tdr, active["motor_survival_min"], active["mobility_survival_max"]),
            "G": ("Gearbox survival", tdr, active["gearbox_survival_min"], active["mobility_survival_max"]),
            "S": ("Suspension survival temperature", mobility_basis, *prepared.limits_C["S"]),
            "T": ("Wheel survival temperature", mobility_basis, *prepared.limits_C["T"]),
        }
        tests = [(node, i, *rules[node.split("_", 1)[0]], all_hours)
                 for i, node in enumerate(rover.names)]
        tests.extend((rover.names[i], i, "Scheduled drive temperature", tdr,
                      active["drive_min"], active["drive_max"], operating)
                     for i in model.drive_nodes)
        if case.name.startswith("hot_operational"):
            tests.extend((node, rover.index[node], "H-OP hot target", matrix, None, limit, all_hours)
                         for node, limit in case_matrix["hot_targets_C"].items())
        if case.name.startswith("cold_operational"):
            tests.extend((node, rover.index[node], "C-OP cold target", matrix, limit, None, all_hours)
                         for node, limit in case_matrix["cold_targets_C"].items())
        if case.name == "hot_survival_slope":
            tests.extend((node, i, "H-SAFE stored hardware maximum", matrix,
                          None, case_matrix["safe_design_ceiling_C"], all_hours)
                         for i, node in enumerate(rover.names))
        if case.name.startswith("cold_survival_"):
            tests.append(("B", B, "C-SURV battery cold target", matrix,
                          case_matrix["shadow_design_target_C"], None, shadow_hours))
            yield check_row(case.name, "Four-patch bank", "Shadow energy versus reference allocation",
                            "Matrix J7 and Geometry & Nodes B16 reference capacity", "Wh",
                            maximum=float(trace.patch_Wh[shadow_hours].sum()), high=energy_reference_Wh)
            yield check_row(case.name, "Four-patch bank", "Available delivered watts in this scenario",
                            tdr, "W/patch", minimum=case.power_W, low=model.power_W)
        yield from temperature_rows(case, trace, tests)

        i = shadow.start-case.first
        j = shadow.stop-case.first
        if rate_limit is not None and i >= 0 and i < len(case.hours) and case.hours[i].shadow:
            for event, index in (("entry", i), ("exit", j)):
                if 0 <= index < len(case.hours):
                    yield check_row(case.name, "A", f"Array rate at shadow {event}", matrix, "°C/min",
                                    maximum=float(trace.maximum_step_rate_K_min[index, A]),
                                    high=rate_limit, first_interval=index+case.first
                                    if trace.maximum_step_rate_K_min[index, A] > rate_limit else None)
        if operating.any() and case.enforce_drive:
            yield check_row(case.name, "Drive system", "Requested drive time inhibited by thermal interlock",
                            tdr, "h", maximum=float(trace.drive_blocked_seconds.sum()/3600), high=0)
            for column in model.drive_nodes:
                admitted = trace.drive_admitted_seconds > 0
                if admitted.any():
                    mins = trace.admitted_minimum_K[admitted, column]-K0
                    maxs = trace.admitted_maximum_K[admitted, column]-K0
                    yield check_row(case.name, rover.names[column], "Admitted interval endpoint temperature",
                                    tdr + " (includes the sample that can inhibit the next interval)", "°C",
                                    float(mins.min()), float(maxs.max()), active["drive_min"], active["drive_max"])
        if case.name == "mission_nominal":
            for component, criterion, basis, unit in [
                ("B", "Temperature compliance during actual charging", "TDR-02, charge schedule and EPS evidence pending", "°C"),
                ("Four-patch bank", "Delivered heat at minimum bus voltage", "TDR-14, minimum bus and measured heater power pending", "W/patch"),
                ("Four-patch bank", "Available pack energy and cutoff hardware", "TDR-14, Peary pack usable energy and cutoff qualification pending", "Wh"),
                ("Mobility hardware", "Wheel and suspension operation and bearing qualification",
                 "TDR-06, operating limits and hardware test evidence pending", "°C"),
                ("Mast and drill", "Hardware temperature", "Thermal Network row 29, interface/masses/limits pending", "°C"),
            ]:
                yield check_row(case.name, component, criterion, basis, unit)


def energy_rows(cases, traces):
    for case in cases:
        trace = traces[case.name]
        capacity = case.model.rover.capacity
        stored = np.diff(trace.states_K, axis=0) @ capacity
        for i, (delta, boundary) in enumerate(zip(stored, trace.integrated_boundary_heat_J)):
            yield {
                "case": case.name, "elapsed_h": case.first+i, "utc": case.hours[i].utc.isoformat(),
                "stored_change_J": float(delta), "net_boundary_and_sources_J": float(boundary),
                "signed_residual_J": float(delta-boundary),
                "max_accepted_interval_residual_W": float(trace.step_energy_residual_W[i]),
            }


def compare_rows(baseline, current, cases):
    with Path(baseline).open(encoding="utf-8-sig", newline="") as stream:
        old = list(DictReader(stream))
    for case in cases:
        original = [row for row in old if row["case"] == case.name]
        if not original:
            continue
        for key in ("min_C", "max_C"):
            before = {row["component"]: float(row[key]) for row in original
                      if row["criterion"] != "Scheduled drive"}
            after = {row["component"]: float(row[key]) for row in current
                     if row["case"] == case.name and row["criterion"] != "Scheduled drive"}
            for name, temperature in before.items():
                if name in after:
                    yield {"case": case.name, "component": name, "metric": key,
                           "before": temperature, "after": after[name], "delta": after[name]-temperature}


def write_validation(output, cases, traces, geometry_path, prepared, shadow, case_matrix, baseline=None):
    checks = component_checks(cases, traces, geometry_path, prepared, shadow, case_matrix)
    write_csv(output/"component_pass_fail.csv", checks)
    write_csv(output/"energy_balance_hourly.csv", energy_rows(cases, traces))
    if baseline:
        with (output/"temperature_margins.csv").open(encoding="utf-8-sig", newline="") as stream:
            current = list(DictReader(stream))
        write_csv(output/"before_after_temperatures.csv", compare_rows(baseline, current, cases))
