"""Independent limiting cases and physical input regressions for Peary v0.6."""

from copy import deepcopy
from dataclasses import replace
from math import pi
import unittest

import numpy as np
from scipy.integrate import quad, solve_ivp

from model import geometry, heater_control, initial_conditions, mobility_network
from model.constants import B, C, E, R, SIGMA, W
from model.inputs import INPUTS
from model.interfaces import Branch
from model.thermal_network import Network
from reports.thermal import Snapshot


class PhysicsChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model, cls.hours, cls.shadow, cls.ground_emittance = heater_control.setup()
        cls.rover = cls.model.rover
        cls.base = cls.rover.base
        cls.start = initial_conditions.prepare(
            cls.model, cls.hours, INPUTS / "deployment_temperatures.json"
        ).state_K

    def test_resistance_register_uses_si_and_parallel_branches(self):
        # 71 mm of 17-4 steel, nominal end coefficients and 14 mm radius.
        area = pi * (0.014 ** 2)
        shaft_R = 0.071 / (16 * area) + 1 / (1_500 * area) + 1 / (900 * area)
        self.assertAlmostEqual(self.rover.groups["G-T"], 1 / shaft_R, places=13)
        contact_R = 1 / (100 * 0.004) + 2.5
        self.assertAlmostEqual(self.rover.groups["T-ground"], 1 / contact_R, places=13)
        self.assertEqual(self.base.d.cg, 0)
        # Four equal explicit wheel branches replace the old single ground sink.
        self.assertAlmostEqual(4 * self.rover.groups["T-ground"], 0.8, places=13)
        leaf = Branch("example", "M-G", "synthetic", 2, 10, 100, 2, 1_000, 2_000, 4, "")
        self.assertAlmostEqual(leaf.register_row()["G_group_W_K"], 2 / (50 + 10 + 5 + 4))

    def test_invalid_branch_coefficients_never_remove_contact_or_bulk_resistance(self):
        valid = Branch("example", "M-G", "synthetic", 1, 10, 100, 2, 1_000, None, 4, "")
        for field in ("k_W_mK", "h1_W_m2K", "h2_W_m2K", "area_mm2"):
            for coefficient in (0.0, -1.0, float("nan")):
                with self.subTest(field=field, coefficient=coefficient):
                    with self.assertRaises(ValueError):
                        replace(valid, **{field: coefficient}).register_row()

    def test_invalid_capacity_and_optics_fail_early(self):
        base_geometry = self.base.geo
        cfg = self.rover.cfg
        for property_name, value in (("mass_kg", -2.), ("cp_J_kgK", float("inf"))):
            changed = deepcopy(cfg)
            changed["node_properties"]["motor"][property_name] = value
            with self.assertRaisesRegex(ValueError, "specific heat"):
                mobility_network.Rover(base_geometry, self.rover.vcfg, changed, self.rover.housing_eff)
        changed = deepcopy(cfg)
        changed["screening"]["housing_sun_visibility"] = 1.2
        with self.assertRaisesRegex(ValueError, "housing_sun_visibility"):
            mobility_network.Rover(base_geometry, self.rover.vcfg, changed, self.rover.housing_eff)
        with self.assertRaisesRegex(ValueError, "effective emittance"):
            mobility_network.Rover(base_geometry, self.rover.vcfg, cfg, float("nan"))
        optics = {**self.rover.vcfg, "array_back_absorptance": float("nan")}
        with self.assertRaisesRegex(ValueError, "Optical properties"):
            geometry.read_geometry(INPUTS / "ROVER_GEOMETRY_Peary_2028_v06.xlsx", optics)

    def test_storage_and_adiabatic_conduction(self):
        capacity = np.array([200., 300.])
        start = np.array([300., 200.])
        g = 5.
        matrix = np.zeros((2, 2))
        Network.add_edge(matrix, 0, 1, g)
        np.testing.assert_array_equal(matrix.sum(axis=0), [0., 0.])
        np.testing.assert_array_equal(matrix @ start, [-500., 500.])
        sol = solve_ivp(
            lambda _, t: (matrix @ t) / capacity, (0., 60.), start,
            method="Radau", jac=matrix / capacity[:, None], rtol=1e-10, atol=1e-10,
        )
        self.assertTrue(sol.success)
        expected_dt = 100. * np.exp(-g * np.sum(1 / capacity) * 60)
        self.assertAlmostEqual(sol.y[0, -1] - sol.y[1, -1], expected_dt, places=8)
        self.assertAlmostEqual(capacity @ (sol.y[:, -1] - start), 0., places=7)

    def test_isothermal_dark_equilibrium_and_deployment(self):
        base_config = {**self.rover.vcfg, "deep_space_K": 200.}
        rover = mobility_network.Rover(self.base.geo, base_config, self.rover.cfg, self.rover.housing_eff)
        uniform = np.full(rover.size, 200.)
        dark = self.hours[self.shadow.start]
        dark = replace(
            dark, loads_W=np.zeros_like(dark.loads_W), beam_W_m2=0.,
            terrain_K=200., terrain_ir_exitance_W_m2=SIGMA * 200. ** 4,
            terrain_albedo_exitance_W_m2=0.,
        )
        forcing = rover.forcing(dark)
        np.testing.assert_allclose(rover.residual(uniform, forcing), 0., atol=5e-12)
        np.testing.assert_allclose(rover.covers_K(uniform, forcing), 200., atol=5e-12)
        self.assertAlmostEqual(rover.external(uniform, forcing), 0., places=11)
        self.assertTrue(np.all(self.start > 0.))
        # Warm-bay components were prepared from the steady standby drops.
        self.assertAlmostEqual(self.start[B] - self.start[W], 10 / 5, places=12)
        self.assertAlmostEqual(self.start[E] - self.start[W], 40 / 15, places=12)
        np.testing.assert_allclose(
            self.model.patch_temperature(self.start, np.full(4, 20.)) - self.start[self.model.gearboxes],
            20 * (0.000127 / (0.2 * 0.040 * 0.045)), atol=1e-12,
        )

    def test_geometric_exchange_area_by_independent_diffuse_integral(self):
        areas = self.base.areas
        view = self.base.peers
        np.testing.assert_allclose(view.sum(axis=1) + self.base.ground + self.base.space, 1., atol=1e-13)
        np.testing.assert_allclose(areas[:, None] * view, (areas[:, None] * view).T, atol=1e-13)
        for pair in self.base.geo.pairs:
            w, h, p, gap = pair.width_m, pair.cover_height_m, pair.back_height_m, pair.gap_m
            # Integrate the full diffuse parallel-plate kernel over lateral offset.
            # Its independent overlap weight in vertical offset u is intersection length.
            def vertical_integrand(u):
                overlap = max(0., min(h, p - u) - max(0., -u))
                lateral_integral, _ = quad(
                    lambda x: 2 * (w - x) * (gap ** 2) / (pi * (gap ** 2 + x ** 2 + u ** 2) ** 2),
                    0., w, epsabs=1e-10,
                )
                return lateral_integral * overlap
            up, _ = quad(vertical_integrand, -h, 0., epsabs=1e-10)
            down, _ = quad(vertical_integrand, 0., p, points=[p - h], epsabs=1e-10)
            self.assertAlmostEqual(areas[pair.cover] * view[pair.cover, pair.back], up + down, places=10)
            self.assertAlmostEqual(self.base.ground[pair.cover], 0.5 - down / areas[pair.cover], places=10)
            self.assertAlmostEqual(self.base.ground[pair.back], 0.5 - up / areas[pair.back], places=10)

    def test_direct_solar_albedo_infrared_and_pv_use_separate_terms(self):
        # With the Sun at zenith, the top cover has unit projection and
        # vertical cells have zero direct irradiance.
        sample = replace(self.hours[0], sun_body=np.array([0., 0., 1.]), beam_W_m2=100.,
                         terrain_albedo_exitance_W_m2=20.)
        b = self.base.forcing(sample)
        self.assertAlmostEqual(b.shortwave_solar_W[0], 100 * self.base.alpha[0] * self.base.areas[0])
        self.assertEqual(b.shortwave_solar_W[1], 0.)
        self.assertEqual(b.electrical_export_W, 0.)
        self.assertAlmostEqual(b.shortwave_albedo_W[1], 20 * self.base.alpha[1] * self.base.areas[1])
        sun_from_west = replace(sample, sun_body=np.array([0., 1., 0.]))
        b = self.base.forcing(sun_from_west)
        expected_pv = 100 * self.base.areas[10] * self.rover.vcfg["array_incident_to_electrical_fraction"]
        self.assertAlmostEqual(b.electrical_export_W, expected_pv)
        self.assertTrue(np.all(b.shortwave_solar_W >= 0.))
        for hour in self.hours[self.shadow]:
            self.assertEqual(hour.terrain_albedo_exitance_W_m2, 0.)
            self.assertEqual(hour.beam_W_m2, 0.)
            self.assertGreater(hour.terrain_ir_exitance_W_m2, 0.)
            self.assertAlmostEqual(
                hour.terrain_ir_exitance_W_m2,
                self.ground_emittance * 5.67e-8 * hour.terrain_K ** 4, places=6,
            )

    def test_longwave_diagnostics_exclude_shortwave_and_energy_still_closes(self):
        lit = self.hours[0]
        dark = replace(lit, beam_W_m2=0., terrain_albedo_exitance_W_m2=0.)
        r = self.rover
        for hour in (lit, dark):
            forcing = r.forcing(hour)
            q = r.residual(self.start, forcing)
            self.assertAlmostEqual(float(q.sum()), r.external(self.start, forcing), places=10)
            self.assertAlmostEqual(forcing.drive_load_W.sum(), hour.loads_W[C], places=13)
            ledger = r.directed_losses(self.start, forcing)
            surfaces = {face["surface"]: face for face in Snapshot(
                self.model, hour, self.start, np.zeros(4)
            ).faces()}
            ground, space = forcing.base_forcing.boundary_exitance
            for corner, indices in zip(r.corners, r.corner_indices):
                for family in "MG":
                    i = indices[family]
                    expected = r.exposed_area[i] * r.gs["bare_MG_emissivity"] * (
                        SIGMA * self.start[i] ** 4 - 0.5 * (ground + space)
                    )
                    self.assertAlmostEqual(ledger[corner, f"{family}-bare IR out"], expected, places=12)
                    face = surfaces[r.names[i] + "_exposed"]
                    to_space, to_ground = face["net_IR_to_space_W"], face["net_IR_to_ground_W"]
                    self.assertAlmostEqual(to_space + to_ground, expected, places=12)
                    # Both boundary directions see the same outgoing radiosity.
                    # In their difference it cancels, leaving the incident fluxes.
                    self.assertAlmostEqual(
                        to_space - to_ground, 0.5 * r.exposed_area[i] * (ground - space), places=12
                    )

    def test_jacobian_on_closed_modulating_open_and_reverse_valve_branches(self):
        r = self.rover
        forcing = r.forcing(self.hours[self.shadow.start])
        steps = 0.001 * np.eye(r.size)
        for warm_K, rad_K in ((290., 230.), (298., 230.), (315., 230.), (298., 318.)):
            with self.subTest(warm_K=warm_K, rad_K=rad_K):
                t = self.start.copy()
                t[[W, R]] = [warm_K, rad_K]
                central_derivative = np.column_stack([
                    (r.residual(t + h, forcing) - r.residual(t - h, forcing)) / (2 * 0.001)
                    for h in steps
                ])
                np.testing.assert_allclose(r.jacobian(t), central_derivative, atol=1e-7, rtol=0.)


if __name__ == "__main__":
    unittest.main()
