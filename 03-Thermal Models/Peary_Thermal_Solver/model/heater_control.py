"""Patch-heater scheduling, drive interlock, and assembled model setup."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .constants import K0
from .environment import read_environment
from .geometry import read_geometry
from .hardware_sizing import size_patch
from .inputs import INPUTS, illumination_path, read_json
from .mobility_network import Rover


@dataclass
class SwitchState:
    thermostat: np.ndarray
    cutout: np.ndarray
    delivered_W: np.ndarray


class HeaterNetwork:
    """Add four zero-storage heater nodes and lead paths to the rover."""

    def __init__(self, config, geometry, v04_config, mobility):
        self.config = config
        self.rover = Rover(geometry, v04_config, mobility,
                              mobility["screening"]["mli_eff_nominal"])
        self.corners = self.rover.corners
        self.motors = [idx["M"] for idx in self.rover.corner_indices]
        self.gearboxes = [idx["G"] for idx in self.rover.corner_indices]
        self.drive_nodes = self.motors + self.gearboxes
        limits = config["limits_C"]
        self.drive_limits_K = (K0 + limits["drive_min"], K0 + limits["drive_max"])
        self.suspension = [idx["S"] for idx in self.rover.corner_indices]
        self.wheels = [idx["T"] for idx in self.rover.corner_indices]
        self.control = config["control"]
        self.patch_sizing = size_patch(config)
        self.power_W = self.patch_sizing.rated_W
        self.area_m2 = self.patch_sizing.bond_area_m2
        self.bond_R = self.patch_sizing.bond_resistance_K_W
        self.lead_G = self.patch_sizing.lead_conductance_W_K
        for gearbox, suspension in zip(self.gearboxes, self.suspension):
            self.rover.base.add_edge(self.rover.linear, gearbox, suspension, self.lead_G)

    def thresholds(self, heater_mode):
        prefix = "survival" if heater_mode == "Survival standby" else "drive_and_shadow"
        return self.control[prefix + "_on_C"], self.control[prefix + "_off_C"]

    def initial_switch(self):
        return SwitchState(np.zeros(len(self.corners), dtype=bool),
                           np.zeros(len(self.corners), dtype=bool), np.zeros(len(self.corners)))

    def drive_temperature_eligible(self, t):
        """Require both housings at every corner to meet the drive range."""
        housing_K = t[..., self.drive_nodes]
        lower_K, upper_K = self.drive_limits_K
        return np.all((housing_K >= lower_K) & (housing_K <= upper_K), axis=-1)

    def switch(self, t, last, heater_mode, available_W_each):
        gearbox = t[self.gearboxes] - K0
        measurement = np.minimum(t[self.motors] - K0, gearbox)
        on, off = self.thresholds(heater_mode)
        demand = np.where(measurement <= on, True, np.where(measurement >= off, False, last.thermostat))
        high = np.where(gearbox >= self.control["cutout_trip_C"], True,
                        np.where(gearbox <= self.control["cutout_reset_C"], False, last.cutout))
        delivered = available_W_each * (demand & ~high)
        return SwitchState(demand, high, delivered)

    def patch_temperature(self, t, delivered_W):
        # At each zero-storage patch node, Q_elec=(T_H-T_G)/R_bond.
        return t[self.gearboxes] + delivered_W * self.bond_R


def heater_modes(hours, shadow, lead):
    drive = {i for i, hour in enumerate(hours) if hour.mode == "traverse"}
    ahead = {i for start in drive for i in range(max(0, start - lead), start)}
    result = []
    for i in range(len(hours)):
        if i in drive:
            mode = "Drive"
        elif shadow.start <= i < shadow.stop:
            mode = "Shadow hold"
        elif shadow.start - lead <= i < shadow.start:
            mode = "Shadow preheat"
        elif i in ahead:
            mode = "Drive preheat"
        else:
            mode = "Survival standby"
        result.append(mode)
    return result


def setup():
    config = read_json(INPUTS / "heater_configuration.json")
    mobility = read_json(INPUTS / "mobility_inputs.json")
    base_config = read_json(INPUTS / "screening_assumptions.json")
    geo = read_geometry(INPUTS / "ROVER_GEOMETRY_Peary_2028_v06.xlsx", base_config)
    hours, shadow, emissivity = read_environment(
        illumination_path(), geo,
    )
    model = HeaterNetwork(config, geo, base_config, mobility)
    return model, hours, shadow, emissivity
