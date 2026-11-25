"""Trace the model's geometry, interfaces, and design checks to their sources."""

import argparse
from contextlib import closing
from csv import DictReader
import json
from math import isclose
from pathlib import Path

from openpyxl import load_workbook

from model.constants import K0, N_HARDWARE
from model.environment import without_drive_load
from model.hardware_sizing import fixed_resistance_patch_power
from model.heater_control import heater_modes, setup
from model.initial_conditions import prepare
from model.inputs import INPUTS, ROOT, cell
from reports.csv_output import write_csv
from reports.thermal import Snapshot, view_factor_rows


def capacity_rows(rover, bom):
    """Link the core workbook capacitances and the corner m cp calculations."""
    mobility_types = dict(zip("MGST", ("motor", "gearbox", "suspension", "wheel")))
    for i, (name, capacity) in enumerate(zip(rover.names, rover.capacity)):
        if i < N_HARDWARE:
            mass_row = i + 16
            mass = cell(bom, f"C{mass_row}")
            cp = cell(bom, f"D{mass_row}")
            basis = f"{bom.title}!C{mass_row}:D{mass_row}; 10. Thermal Network!E{i+6}"
        else:
            family = mobility_types[name[0]]
            properties = rover.cfg["node_properties"][family]
            mass, cp = properties["mass_kg"], properties["cp_J_kgK"]
            basis = f"mobility_inputs.json: node_properties.{family}"
        calculated = mass*cp
        if not isclose(calculated, capacity, rel_tol=1e-12):
            raise ValueError(f"{name}: m cp disagrees with the modeled capacitance")
        yield {"node": name, "mass_kg": mass, "cp_J_kgK": cp,
               "mass_times_cp_J_K": calculated, "model_capacity_J_K": float(capacity),
               "source": basis}


def surface_rows(model, hour, initial_K, cad):
    """Report the face areas actually used by the radiation balance."""
    geometry = {
        "M_top": ("F6", "G6"),
        "M_bottom": ("F6", "G6"),
        "M_forward": ("G6", "H6"),
        "M_aft": ("G6", "H6"),
        "M_port": ("F6", "H6"),
        "M_starboard": ("F6", "H6"),
        **{f"R{i}": (f"F{r}", f"G{r}") for i, r in enumerate(range(24, 28), 1)},
        **{f"A_{side}_{face}": ("F17", "H17") for side in ("port", "starboard")
           for face in ("front", "back")},
        **{f"A_aft_{face}": ("G18", "H18") for face in ("front", "back")},
    }
    columns = ("area_m2", "solar_absorptance", "IR_emittance", "F_ground", "F_space", "F_rover_total")
    for face in view_factor_rows(model, hour, initial_K):
        name = face["surface"]
        dimensions = geometry.get(name)
        length, width = (cell(cad, ref) for ref in dimensions) if dimensions else (None, None)
        if dimensions:
            basis = f"{cad.title}!{dimensions[0]},{dimensions[1]}"
        elif name == "C_group":
            basis = "mobility_inputs.json: chassis proxy area after suspension allocation"
        else:
            basis = "mobility_inputs.json: corner geometry and exposed-area assumptions"
        yield {"surface": name, "dimension_1_mm": length, "dimension_2_mm": width,
               **{col: face[col] for col in columns}, "source": basis}


def interface_rows(model, trade):
    """Export aggregate targets and the explicit bulk and contact resistances."""
    rover = model.rover
    design = rover.base.d
    analytical_columns = ("material", "length_mm", "area_mm2", "k_W_mK", "h1_W_m2K", "h2_W_m2K",
                          "R_bulk_K_W", "R_contact_1_K_W", "R_contact_2_K_W",
                          "other_K_W", "R_branch_K_W")
    for path, conductance, row in [
        ("B-W baseplates and spacers", design.bw, 6),
        ("E-W graphite/TIM carriers", design.ew, 7),
        ("W-R bank fully open", design.wr_on, 8),
        ("W-R bank closed leakage", design.wr_off, 9),
        ("W-C mounts and bypasses", design.wc, 10),
        ("C-A array brackets", design.ca, 12),
    ]:
        yield {"scope": "whole rover", "interface": path, "branch": "adopted equivalent",
               "parallel_paths": int(cell(trade, f"E{row}")),
               **dict.fromkeys(analytical_columns),
               "R_equivalent_K_W": 1/conductance, "G_W_K": conductance,
               "basis": f"{trade.title}!D{row}:E{row}"}
    for branch in rover.records:
        g = branch["G_group_W_K"]
        yield {"scope": "per corner", "interface": branch["pair"], "branch": branch["id"],
               "parallel_paths": branch["count"],
               **{col: branch[col] for col in analytical_columns},
               "R_equivalent_K_W": 1/g, "G_W_K": g, "basis": branch["basis"]}

    patch, wire = (model.config[key] for key in ("patch", "heater_leads"))
    sized = model.patch_sizing
    yield {"scope": "per patch", "interface": "H-G patch bond", "branch": "bond layer",
           "parallel_paths": 1, "material": "Thermal bond layer on the 6061-T6 gearbox",
           "length_mm": patch["bond_thickness_mm"], "area_mm2": sized.bond_area_m2*1e6,
           "k_W_mK": patch["bond_k_W_mK"], "R_bulk_K_W": sized.bond_resistance_K_W,
           "R_branch_K_W": sized.bond_resistance_K_W,
           "R_equivalent_K_W": sized.bond_resistance_K_W,
           "G_W_K": 1/sized.bond_resistance_K_W, "basis": "heater_configuration.json: patch"}
    yield {"scope": "per patch", "interface": "G-S heater leads", "branch": "lead conductors",
           "parallel_paths": wire["conductors_per_patch"], "material": "Copper",
           "length_mm": wire["length_per_conductor_mm"], "area_mm2": wire["area_per_conductor_mm2"],
           "k_W_mK": wire["copper_k_W_mK"], "other_K_W": wire["termination_R_K_W_each"],
           "R_branch_K_W": sized.lead_resistance_each_K_W,
           "R_equivalent_K_W": 1/sized.lead_conductance_W_K,
           "G_W_K": sized.lead_conductance_W_K, "basis": "heater_configuration.json: heater_leads"}


def hardware_rows(model, areas):
    """Show the existing heater rating and installed radiator geometry."""
    sized = model.patch_sizing
    design = model.rover.base.d
    for item, value, units, calculation in (
        ("Installed patch heaters", len(model.corners), "patches", "One per gearbox"),
        ("Rated heat per patch", sized.rated_W, "W", "Adopted delivered rating from heater_configuration.json"),
        ("Full bank rated heat", len(model.corners)*sized.rated_W, "W", "Patch count times rated heat"),
        ("Patch bond area", sized.bond_area_m2, "m^2", "Arc width times axial length"),
        ("Patch bond resistance", sized.bond_resistance_K_W, "K/W", "Bond thickness divided by k A"),
        ("Patch film rise at rated power", sized.rated_W*sized.bond_resistance_K_W, "K", "Patch power times bond resistance"),
        ("Reduced-bus heat per patch", fixed_resistance_patch_power(sized.rated_W, model.config["sensitivities"]),
         "W", "Rated watts times the square of the bus-voltage ratio"),
        ("Heater lead conductance", sized.lead_conductance_W_K, "W/K", "Parallel lead count divided by one lead resistance"),
        ("Installed radiator area", sum(areas), "m^2", "Sum of the CAD panel areas"),
        ("Radiator bank full-open conductance", design.wr_on, "W/K", "Conductance Trade!D8"),
        ("Radiator bank closed leakage conductance", design.wr_off, "W/K", "Conductance Trade!D9"),
        ("Radiator valve begins opening", design.valve_closed_K-K0, "degC", "Conductance Trade!D14"),
        ("Radiator valve fully open", design.valve_open_K-K0, "degC", "Conductance Trade!D15"),
    ):
        yield {"quantity": item, "value": value, "unit": units, "calculation_or_basis": calculation}


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        return list(DictReader(source))


def write_solved_checks(output, results, installed_area_m2):
    """Combine existing steady-state and mission outputs with the adopted hardware."""
    steady = read_csv(results/"steady_state_results.csv")
    columns = ("case", "terrain_K", "fixed_patch_W_each", "T_B_C", "T_W_C", "T_R_C",
               "max_node_residual_W", "numpy_newton_max_difference_K")
    write_csv(output/"04_steady_state_checks.csv", ({key: row[key] for key in columns} for row in steady))

    heat_to_radiator = {row["case"]: float(row["heat_from_to_W"])
                       for row in read_csv(results/"thermal_link_checkpoints_W.csv")
                       if row["link"] == "W-R valve"}
    write_csv(output/"05_radiator_rejection_check.csv", (
        {"steady_case": row["case"], "radiator_temperature_C": row["T_R_C"],
         "installed_area_m2": installed_area_m2,
         "net_rejection_W": heat_to_radiator[row["case"]],
         "net_rejection_per_installed_m2_W_m2": heat_to_radiator[row["case"]]/installed_area_m2}
        for row in steady
    ))

    summary = json.loads((results/"summary.json").read_text(encoding="utf-8"))
    heater_checks = []
    for label in ("nominal", "regulated_40K", "fixed_resistor_40K"):
        info = summary[label]
        heater_checks.append({
            "case": label, "shadow_heater_Wh": info["heater_shadow_Wh"],
            "shadow_min_motor_C": info["shadow_minimum_C"]["M"],
            "shadow_min_gearbox_C": info["shadow_minimum_C"]["G"],
            "peak_bank_delivered_W": info["heater_peak_delivered_W"],
        })
    write_csv(output/"05_heater_shadow_check.csv", heater_checks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT/"calculations")
    parser.add_argument("--results", type=Path, help="Existing solver output for equilibrium and hardware checks.")
    args = parser.parse_args()
    model, hours, shadow, _ = setup()
    initial = prepare(model, hours, INPUTS/"deployment_temperatures.json").state_K
    mode = heater_modes(hours, shadow, model.control["lead_hours"])[0]
    switch = model.switch(initial, model.initial_switch(), mode, model.power_W)
    hour = hours[0] if model.drive_temperature_eligible(initial) else without_drive_load(hours[0])
    snapshot = Snapshot(model, hour, initial, switch.delivered_W)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)

    with closing(load_workbook(INPUTS/"ROVER_GEOMETRY_Peary_2028_v06.xlsx",
                               read_only=True, data_only=True)) as workbook:
        write_csv(output/"01_thermal_capacitances.csv",
                  capacity_rows(model.rover, workbook["8. Rover Geometry & Nodes"]))
        write_csv(output/"01_surface_areas.csv",
                  surface_rows(model, hour, initial, workbook["9. CAD Placement"]))
        write_csv(output/"02_interface_resistances.csv",
                  interface_rows(model, workbook["12. Conductance Trade"]))

    write_csv(output/"03_network_paths.csv", (
        {"modeled_path": name, "from": sender, "to": recipient, "heat_from_to_at_h0_W": float(power)}
        for name, sender, recipient, power in snapshot.links()
    ))
    areas = model.rover.base.areas[6:10]
    write_csv(output/"05_adopted_heater_and_radiator_sizing.csv", hardware_rows(model, areas))
    if args.results:
        write_solved_checks(output, args.results, sum(areas))
    print(f"Calculation trace saved to {output}")


if __name__ == "__main__":
    main()
