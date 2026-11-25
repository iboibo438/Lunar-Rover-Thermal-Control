"""Read a physical deployment state and determine its applicable temperature checks."""

from dataclasses import dataclass

import numpy as np

import peary_heaters as active


v04 = active.v04
K0 = active.K0


@dataclass(frozen=True)
class Deployment:
    state_K: np.ndarray
    basis: str
    standby_loads_W: dict[str, float]
    limits_C: dict[str, tuple[float, float | None]]
    wheel_and_suspension_screen_source: str


def prepare(model, hours, path):
    settings = active.read_json(path)
    starts = settings["temperature_C"].copy()
    rover = model.rover
    standby = next((hour for hour in hours if hour.mode == "standby"), None)
    if standby is None:
        raise ValueError("The hour-zero battery and electronics estimates require the workbook standby loads.")

    # Both protected nodes have a single conductive path to the warm box.
    standby_loads_W = {rover.names[i]: float(standby.loads_W[i]) for i in (v04.B, v04.E)}
    for i in (v04.B, v04.E):
        name = rover.names[i]
        starts[name] = starts["W"] + standby_loads_W[name] / rover.linear[i, v04.W]
    state_K = K0 + np.asarray([starts[name.split("_", 1)[0]] for name in rover.names], dtype=float)
    if not np.all(np.isfinite(state_K)) or np.any(state_K <= 0.):
        raise ValueError("All deployment temperatures must be finite and above absolute zero.")

    limits = model.config["limits_C"]
    ref = rover.vcfg["limits_C"]
    battery_charge, battery_discharge = ref["battery_charge"], ref["battery_discharge"]
    battery_at_release = (max(battery_charge[0], battery_discharge[0]),
                          min(battery_charge[1], battery_discharge[1]))
    chassis = (limits["exposed_frame_survival_min"], None)
    drive = (limits["drive_min"], limits["drive_max"])
    mobility_ranges = settings.get("mobility_survival_ranges_C")
    if mobility_ranges is None:
        shared = settings["wheel_and_suspension_screen_C"]
        mobility_ranges = {"S": shared, "T": shared}
    bounds = {"B": battery_at_release, "E": tuple(ref["electronics"]),
              "A": tuple(ref["solar_array"]), "C": chassis, "M": drive, "G": drive,
              "S": tuple(mobility_ranges["S"]), "T": tuple(mobility_ranges["T"])}
    return Deployment(state_K, settings["basis"], standby_loads_W, bounds, settings["screen_source"])
