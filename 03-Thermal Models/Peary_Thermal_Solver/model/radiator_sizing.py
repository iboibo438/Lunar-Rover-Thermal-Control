"""Roof-panel area, warm-box valve law, and solved radiator rejection checks."""

from .inputs import cell


def radiator_panel_areas(cad):
    """Read four panel dimensions in millimetres and return active areas in m²."""
    return [cell(cad, f"F{r}") * cell(cad, f"G{r}") / 1e6 for r in range(24, 28)]


def radiator_heat_flow(d, warm_K, radiator_K) -> tuple[float, float, float, float]:
    """Return warm-box heat flow to the radiator, both derivatives, and valve opening."""
    delta = warm_K - radiator_K
    if not d.modulating:
        return d.wr_on * delta, d.wr_on, -d.wr_on, 1.0

    span = d.valve_open_K - d.valve_closed_K
    position = (warm_K - d.valve_closed_K) / span
    opening = min(1.0, max(0.0, position))
    slope = (d.wr_on - d.wr_off) / span if 0 < position < 1 else 0.0
    forward_g = (d.wr_on - d.wr_off) * opening if delta > 0 else 0.0
    g = d.wr_off + forward_g
    return g * delta, g + slope * max(0.0, delta), -g, opening


def radiator_rejection_rows(steady_cases, thermal_links, installed_area_m2):
    """Divide solved net radiator rejection by the adopted panel area.

    At steady state the net heat rejected by the radiator equals the signed
    heat delivered from the warm box. The saved W–R link power already reflects
    the modeled solar, albedo, and infrared conditions for each case.
    """
    heat_to_radiator = {
        row["case"]: float(row["heat_from_to_W"])
        for row in thermal_links
        if row["link"] == "W-R valve"
    }
    for row in steady_cases:
        net_rejection_W = heat_to_radiator[row["case"]]
        yield {
            "steady_case": row["case"],
            "radiator_temperature_C": row["T_R_C"],
            "installed_area_m2": installed_area_m2,
            "net_rejection_W": net_rejection_W,
            "net_rejection_per_installed_m2_W_m2": net_rejection_W / installed_area_m2,
        }
