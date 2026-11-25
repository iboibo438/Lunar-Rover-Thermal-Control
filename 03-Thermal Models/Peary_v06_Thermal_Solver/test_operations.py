"""Regression tests for the Peary drive interlock and sampled controls."""

from dataclasses import replace
from pathlib import Path
import sys
import unittest

import numpy as np
from numpy.testing import assert_allclose
from scipy.integrate import solve_ivp

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/"model"))
import peary_heaters as active
import scipy_solver

import deployment


class MissionControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model, hours, _, _ = active.setup()
        cls.hour = next(hour for hour in hours if hour.loads_W[active.v04.C] > 0.)
        cls.start = deployment.prepare(
            cls.model, hours, ROOT/"inputs"/"deployment_temperatures.json"
        ).state_K
        # A future shadow places this hour inside the shadow-preheat window.
        cls.shadow = slice(1, 2)

    def simulate(self, initial, *, hour=None, power=None, enforce_drive=True, first=0):
        selected_hour = self.hour if hour is None else hour
        return scipy_solver.trajectory(
            self.model, [selected_hour], ["Drive"], self.shadow, initial,
            first=first, power=power, enforce_drive=enforce_drive,
        )

    def test_all_eight_housings_qualify_independently_and_limits_are_inclusive(self):
        lower_K, upper_K = self.model.drive_limits_K
        at_limits = self.start.copy()
        at_limits[self.model.motors] = lower_K
        at_limits[self.model.gearboxes] = upper_K
        self.assertTrue(self.model.drive_temperature_eligible(at_limits))
        for corner, node in enumerate(self.model.drive_nodes):
            with self.subTest(housing=corner):
                cold, hot = at_limits.copy(), at_limits.copy()
                cold[node] = lower_K-0.01
                hot[node] = upper_K+0.01
                np.testing.assert_array_equal(
                    self.model.drive_temperature_eligible(np.stack([cold, hot, at_limits])),
                    [False, False, True],
                )

    def test_blocked_drive_removes_only_drive_heat(self):
        request_W = self.hour.loads_W[active.v04.C]
        cold = self.start.copy()
        cold[self.model.drive_nodes] = active.K0-60.
        blocked = self.simulate(cold, power=0.)
        direct_zero = self.simulate(cold, hour=active.without_drive_load(self.hour), power=0.)
        comparator = self.simulate(cold, power=0., enforce_drive=False)
        self.assertEqual(blocked.drive_requested_seconds[0], 3600)
        self.assertEqual(blocked.drive_blocked_seconds[0], 3600)
        self.assertEqual(blocked.drive_dissipation_Wh[0], 0.)
        self.assertTrue(np.isnan(blocked.admitted_minimum_K[0]).all())
        self.assertIsNone(blocked.first_shadow_ready_h)
        self.assertEqual(comparator.drive_dissipation_Wh[0], request_W)
        self.assertGreater(comparator.states_K[-1, self.model.motors[0]],
                           blocked.states_K[-1, self.model.motors[0]])
        assert_allclose(blocked.states_K, direct_zero.states_K, rtol=0., atol=1e-10)
        assert_allclose(blocked.integrated_boundary_heat_J, direct_zero.integrated_boundary_heat_J,
                        rtol=0., atol=1e-8)

    def test_startup_recovers_and_matches_individual_60_second_integrations(self):
        # Warm three corners and all gearboxes. Start only one motor below the
        # command range, with the drive thermostat commanding its patch on.
        cold = self.start.copy()
        cold[self.model.drive_nodes] = active.K0-30.
        cold[self.model.motors[0]] = active.K0-45.
        result = self.simulate(cold)
        self.assertFalse(result.starting_drive_admitted[0])
        self.assertTrue(result.ending_drive_admitted[0])
        self.assertGreater(result.drive_admitted_seconds[0], 0)
        self.assertLess(result.drive_admitted_seconds[0], 3600)

        # Reference integration evaluates command and both balances separately
        # each minute. It does not predict the rest of the hour in one segment.
        rover = self.model.rover
        drive_boundary = rover.forcing(self.hour)
        blocked_boundary = rover.forcing(active.without_drive_load(self.hour))
        lower_K, upper_K = self.model.drive_limits_K
        stored = cold.copy()
        latch = self.model.initial_switch()
        drive_intervals = 0
        first_ready = None
        heater_J = np.zeros(len(self.model.gearboxes))
        boundary_J = 0.
        for minute in range(60):
            limits = stored[self.model.drive_nodes]
            allowed = bool(np.all(limits >= lower_K) and np.all(limits <= upper_K))
            drive_intervals += int(allowed)
            if allowed and first_ready is None:
                first_ready = minute/60.
            boundary = drive_boundary if allowed else blocked_boundary
            latch = self.model.switch(stored, latch, "Drive", self.model.power_W)
            heater_J += latch.delivered_W*60.

            def rhs(_, state):
                temperatures = state[:-1]
                heat_W = rover.residual(temperatures, boundary)
                heat_W[self.model.gearboxes] += latch.delivered_W
                external_W = rover.external(temperatures, boundary)+latch.delivered_W.sum()
                return np.r_[heat_W/rover.capacity, external_W]

            segment = solve_ivp(rhs, (0., 60.), np.r_[stored, 0.], method="DOP853",
                                rtol=2e-10, atol=1e-8)
            self.assertTrue(segment.success)
            stored = segment.y[:-1,-1]
            boundary_J += segment.y[-1,-1]

        self.assertEqual(result.drive_admitted_seconds[0], 60*drive_intervals)
        self.assertEqual(result.first_shadow_ready_h, first_ready)
        self.assertEqual(result.drive_blocked_seconds[0]+result.drive_admitted_seconds[0], 3600)
        self.assertAlmostEqual(result.drive_dissipation_Wh[0],
                               self.hour.loads_W[active.v04.C]*drive_intervals/60.)
        assert_allclose(result.states_K[-1], stored, rtol=0., atol=1e-5)
        assert_allclose(result.patch_Wh[0], heater_J/3600., rtol=0., atol=1e-10)
        self.assertAlmostEqual(result.integrated_boundary_heat_J[0], boundary_J, delta=0.05)
        self.assertLess(result.step_energy_residual_W[0], 1e-6)

    def test_drive_is_withdrawn_when_a_housing_cools_below_its_limit(self):
        initial = self.start.copy()
        initial[self.model.drive_nodes] = active.K0-39.
        initial[self.model.suspension+self.model.wheels] = active.K0-100.
        result = self.simulate(initial, power=0.)
        self.assertTrue(result.starting_drive_admitted[0])
        self.assertFalse(result.ending_drive_admitted[0])
        self.assertGreater(result.drive_admitted_seconds[0], 0)
        self.assertGreater(result.drive_blocked_seconds[0], 0)
        self.assertLess(result.step_energy_residual_W[0], 1e-6)

    def test_independent_thermostat_and_gearbox_cutout_latches(self):
        t = self.start.copy()
        t[self.model.drive_nodes] = active.K0-35.
        t[self.model.motors[:2]] = active.K0-38.
        t[self.model.gearboxes[0]] = active.K0+46.
        tripped = self.model.switch(t, self.model.initial_switch(), "Drive", self.model.power_W)
        assert_allclose(tripped.delivered_W, [0., self.model.power_W, 0., 0.])
        self.assertTrue(tripped.cutout[0])
        t[self.model.motors[:2]] = active.K0-35.
        t[self.model.gearboxes[0]] = active.K0+40.
        hysteretic = self.model.switch(t, tripped, "Drive", self.model.power_W)
        self.assertTrue(hysteretic.cutout[0])
        self.assertTrue(hysteretic.thermostat[1])
        t[self.model.gearboxes[0]] = active.K0+34.
        t[self.model.motors[1]] = active.K0-30.
        t[self.model.gearboxes[1]] = active.K0-30.
        reset = self.model.switch(t, hysteretic, "Drive", self.model.power_W)
        self.assertFalse(reset.cutout[0])
        self.assertFalse(reset.thermostat[1])
        assert_allclose(reset.delivered_W, [self.model.power_W, 0., 0., 0.])

    def test_charge_eligibility_uses_both_temperature_limits_and_sunlight(self):
        post_shadow_hour = self.shadow.stop
        day = self.simulate(self.start.copy(), first=post_shadow_hour)
        self.assertEqual(day.first_charge_eligible_hour_after_shadow, post_shadow_hour)
        self.assertEqual(day.charge_eligible_seconds[0], 3600)

        dark_forcing = replace(self.hour, beam_W_m2=0., shadow=True)
        dark = self.simulate(self.start.copy(), hour=dark_forcing, first=post_shadow_hour)
        self.assertEqual(dark.charge_eligible_seconds[0], 0)
        self.assertIsNone(dark.first_charge_eligible_hour_after_shadow)

        for temperature_C in (-10., 55.):
            with self.subTest(temperature_C=temperature_C):
                outside = self.start.copy()
                outside[active.v04.B] = active.K0+temperature_C
                invalid = self.simulate(outside, first=post_shadow_hour)
                self.assertEqual(invalid.charge_eligible_seconds[0], 0)
                self.assertIsNone(invalid.first_charge_eligible_hour_after_shadow)

    def test_rejects_invalid_state_and_power_before_integration(self):
        bad = self.start.copy()
        bad[0] = float("nan")
        with self.assertRaisesRegex(ValueError, "finite positive kelvin"):
            self.simulate(bad)
        with self.assertRaisesRegex(ValueError, "nonnegative"):
            self.simulate(self.start, power=-1.)
        with self.assertRaisesRegex(ValueError, "integer divisor"):
            scipy_solver.trajectory(self.model, [self.hour], ["Drive"], self.shadow,
                                    self.start, step=0.5)


if __name__ == "__main__":
    unittest.main()
