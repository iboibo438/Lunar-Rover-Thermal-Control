"""Heater bond and lead calculations and radiator sizing inputs."""

from dataclasses import dataclass

from .inputs import cell


@dataclass(frozen=True)
class PatchSizing:
    rated_W: float
    bond_area_m2: float
    bond_resistance_K_W: float
    lead_resistance_each_K_W: float
    lead_conductance_W_K: float


def size_patch(config):
    """Calculate the bond and wire paths for the adopted heater rating."""
    patch = config["patch"]
    rated_W = float(patch["delivered_W_each"])
    area_m2 = patch["arc_width_mm"] * patch["axial_length_mm"] * 1e-6
    bond_R = patch["bond_thickness_mm"] * 1e-3 / (patch["bond_k_W_mK"] * area_m2)
    wire = config["heater_leads"]
    lead_R = (wire["length_per_conductor_mm"] * 1e-3 /
              (wire["copper_k_W_mK"] * wire["area_per_conductor_mm2"] * 1e-6) +
              wire["termination_R_K_W_each"])
    lead_G = wire["conductors_per_patch"] / lead_R
    return PatchSizing(rated_W, area_m2, bond_R, lead_R, lead_G)


def fixed_resistance_patch_power(rated_W, bus):
    """Evaluate the existing reduced-voltage case for a fixed heater resistance."""
    return rated_W * (bus["illustrative_low_bus_V"]/bus["illustrative_nominal_bus_V"])**2


def radiator_panel_areas(cad):
    """Calculate the exposed area of each installed radiator panel from its CAD dimensions."""
    return [cell(cad, f"F{r}")*cell(cad, f"G{r}")/1e6 for r in range(24, 28)]


def radiator_heat_flow(d, warm_K, radiator_K) -> tuple[float,float,float,float]:
    """Return q_WR, its derivatives by T_W and T_R, and the valve fraction."""
    delta=warm_K-radiator_K
    if not d.modulating:
        return d.wr_on*delta,d.wr_on,-d.wr_on,1.
    span=d.valve_open_K-d.valve_closed_K
    position=(warm_K-d.valve_closed_K)/span
    opening=min(1.,max(0.,position))
    slope=(d.wr_on-d.wr_off)/span if 0 < position < 1 else 0.
    forward_g=(d.wr_on-d.wr_off)*opening if delta>0 else 0.
    g=d.wr_off+forward_g
    return g*delta,g+slope*max(0.,delta),-g,opening
