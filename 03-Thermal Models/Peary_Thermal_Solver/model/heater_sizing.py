"""Gearbox patch-heater rating, bond and lead paths, and shadow sizing checks."""

from dataclasses import dataclass


@dataclass(frozen=True)
class PatchSizing:
    rated_W: float
    bond_area_m2: float
    bond_resistance_K_W: float
    lead_resistance_each_K_W: float
    lead_conductance_W_K: float


def size_patch(config):
    """Calculate bond resistance and parallel lead conductance for the adopted rating."""
    patch = config["patch"]
    rated_W = float(patch["delivered_W_each"])
    area_m2 = patch["arc_width_mm"] * patch["axial_length_mm"] * 1e-6
    bond_R = patch["bond_thickness_mm"] * 1e-3 / (patch["bond_k_W_mK"] * area_m2)

    wire = config["heater_leads"]
    lead_R = (
        wire["length_per_conductor_mm"] * 1e-3
        / (wire["copper_k_W_mK"] * wire["area_per_conductor_mm2"] * 1e-6)
        + wire["termination_R_K_W_each"]
    )
    lead_G = wire["conductors_per_patch"] / lead_R
    return PatchSizing(rated_W, area_m2, bond_R, lead_R, lead_G)


def fixed_resistance_patch_power(rated_W, bus):
    """Scale delivered power by the voltage ratio squared at fixed resistance."""
    return rated_W * (bus["illustrative_low_bus_V"] / bus["illustrative_nominal_bus_V"]) ** 2


def heater_shadow_rows(summary):
    """Read delivered heat, peak power, and housing minima from solved shadow cases."""
    for label in ("nominal", "regulated_40K", "fixed_resistor_40K"):
        info = summary[label]
        yield {
            "case": label,
            "shadow_heater_Wh": info["heater_shadow_Wh"],
            "shadow_min_motor_C": info["shadow_minimum_C"]["M"],
            "shadow_min_gearbox_C": info["shadow_minimum_C"]["G"],
            "peak_bank_delivered_W": info["heater_peak_delivered_W"],
        }
