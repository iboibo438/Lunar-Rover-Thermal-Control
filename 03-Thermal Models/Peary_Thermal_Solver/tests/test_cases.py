"""Regression checks for Peary's declared and historical forcing cases."""

from math import asin, degrees, pi, sin
import unittest

import numpy as np

from model import heater_control, initial_conditions, mission_cases
from model.inputs import INPUTS


class CaseForcingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        model, cls.hours, cls.shadow, cls.ground_emissivity = heater_control.setup()
        cls.basis = mission_cases.read_case_matrix()
        cls.cases = {
            case.name: case for case in
            mission_cases.build_cases(model, cls.hours, cls.shadow, cls.ground_emissivity, cls.basis)
        }

    def assert_optics(self, case, alpha, epsilon):
        base = self.cases[case].model.rover.base
        np.testing.assert_allclose(base.alpha[6:10], alpha)
        np.testing.assert_allclose(base.eps[6:10], epsilon)

    def test_matrix_operating_cases_use_prescribed_forcing(self):
        # Numeric values independently transcribed from Case Matrix rows 5, 6 and 8.
        prescribed = {
            "hot_operational": (1353., 2.14, 169.7, 124.),
            "hot_operational_dust": (1353., 2.14, 169.7, 124.),
            "cold_operational": (1332.6, 1.48, 154.1, 50.),
            "hot_survival_slope": (1353., 2.14+15., 301., 30.),
        }
        for name, (beam, elevation, terrain, load) in prescribed.items():
            with self.subTest(case=name):
                case = self.cases[name]
                self.assertEqual(len(case.hours), 36)
                for hour in case.hours:
                    self.assertFalse(hour.shadow)
                    self.assertEqual(hour.beam_W_m2, beam)
                    self.assertAlmostEqual(degrees(asin(hour.sun_body[2])), elevation, places=10)
                    self.assertAlmostEqual(float(hour.sun_body @ hour.sun_body), 1.)
                    self.assertEqual(hour.terrain_K, terrain)
                    self.assertEqual(hour.loads_W.sum(), load)
                    self.assertAlmostEqual(hour.terrain_ir_exitance_W_m2, .95*5.670374419e-8*terrain**4)
                    self.assertAlmostEqual(hour.terrain_albedo_exitance_W_m2, .12*beam*sin(elevation*pi/180))
        self.assert_optics("hot_operational", .20, .86)
        self.assert_optics("hot_operational_dust", .30, .86)
        self.assert_optics("cold_operational", .14, .91)
        self.assert_optics("hot_survival_slope", .20, .86)
        cold = self.cases["cold_operational"]
        self.assertLess(cold.hours[0].sun_body[0], 0.)
        self.assertEqual(cold.hours[0].sun_body[1], 0.)
        passive_cold = self.cases["cold_operational_passive"]
        self.assertIs(passive_cold.model, cold.model)
        self.assertEqual(passive_cold.hours[0].utc, cold.hours[0].utc)
        self.assertEqual(passive_cold.hours[0].beam_W_m2, cold.hours[0].beam_W_m2)
        self.assertEqual(passive_cold.power_W, 0.)

    def test_historical_record_variants_remain_distinct(self):
        by_time = {hour.utc: hour for hour in self.hours}
        for name in ("hot_operational", "hot_operational_dust", "cold_operational"):
            matrix = self.cases[name]
            record = self.cases[name+"_mission_record"]
            reference = by_time[record.hours[0].utc]
            with self.subTest(case=name):
                self.assertEqual(record.hours[0].beam_W_m2, reference.beam_W_m2)
                self.assertEqual(record.hours[0].terrain_K, reference.terrain_K)
                self.assertEqual(record.hours[0].terrain_ir_exitance_W_m2, reference.terrain_ir_exitance_W_m2)
                self.assertNotEqual(matrix.hours[0].terrain_K, record.hours[0].terrain_K)
                np.testing.assert_array_equal(matrix.hours[0].loads_W, record.hours[0].loads_W)

    def test_nominal_and_transition_sensitivity_share_unchanged_chronology(self):
        mission = self.cases["mission_nominal"]
        trans = self.cases["mission_trans_mli_sensitivity"]
        passive = self.cases["mission_passive"]
        self.assertEqual(len(self.hours), 360)
        self.assertEqual(self.shadow, slice(326, 336))
        self.assertIs(mission.hours, self.hours)
        self.assertIs(trans.hours, self.hours)
        self.assertIs(passive.hours, self.hours)
        self.assertEqual(passive.power_W, 0.)
        self.assertFalse(passive.enforce_drive)
        self.assertEqual(mission.model.rover.base.d.mli_eff, .015)
        self.assertEqual(trans.model.rover.base.d.mli_eff, .030)
        np.testing.assert_array_equal(mission.model.rover.base.alpha, trans.model.rover.base.alpha)
        np.testing.assert_array_equal(mission.model.rover.base.eps, trans.model.rover.base.eps)

    def test_shadow_changes_only_the_intended_case_inputs(self):
        rated = self.cases["cold_survival_40K"]
        reduced = self.cases["cold_survival_40K_low_bus"]
        self.assertEqual(rated.first, 320)
        self.assertEqual(rated.hours[:6], self.hours[320:326])
        self.assertEqual(len(rated.hours), 16)
        self.assertIs(rated.hours, reduced.hours)
        self.assertIs(rated.model, reduced.model)
        self.assertEqual(rated.power_W, 20.)
        resistance_ohm = 28.**2/20.
        self.assertAlmostEqual(reduced.power_W, 24.**2/resistance_ohm)
        self.assert_optics(rated.name, .14, .91)
        for i, hour in enumerate(rated.hours[6:], 326):
            self.assertEqual(hour.utc, self.hours[i].utc)
            self.assertTrue(hour.shadow)
            self.assertEqual(hour.loads_W.sum(), 5.)
            self.assertEqual(hour.terrain_K, 40.)
            self.assertEqual(hour.beam_W_m2, 0.)
            self.assertEqual(hour.terrain_albedo_exitance_W_m2, 0.)
            self.assertAlmostEqual(hour.terrain_ir_exitance_W_m2, .95*5.670374419e-8*40.**4)

    def test_design_criteria_parsed_independently_of_mission_limits(self):
        self.assertEqual(self.basis["hot_targets_C"], {"B": 25., "E": 55.})
        self.assertEqual(self.basis["cold_targets_C"], {"B": 5., "E": -15.})
        self.assertEqual(self.basis["shadow_design_target_C"], 0.)
        self.assertEqual(self.basis["shadow_design_energy_fraction"], .10)
        self.assertEqual(self.basis["safe_design_ceiling_C"], 85.)
        self.assertEqual(self.basis["legacy_transition_rate_C_min"], 2.)

    def test_wheel_and_suspension_use_separate_survival_floors(self):
        nominal = self.cases["mission_nominal"]
        prepared = initial_conditions.prepare(nominal.model, self.hours, INPUTS/"deployment_temperatures.json")
        self.assertEqual(prepared.limits_C["T"], (-200., 120.))
        self.assertEqual(prepared.limits_C["S"], (-180., 120.))


if __name__ == "__main__":
    unittest.main()
