"""Regression checks for mission evidence and diffuse-gray IR reporting."""

from pathlib import Path
import unittest

import numpy as np

from model import heater_control
from model.constants import SIGMA
from model.inputs import INPUTS
from reports.thermal import Snapshot
from reports.validation import check_row, workbook_panel_and_pack_limits


class ReportingTests(unittest.TestCase):
    def test_local_ir_uses_radiosity_for_directional_boundary_terms(self):
        model, hours, _, _ = heater_control.setup()
        rover = model.rover
        t = np.full(rover.size, 250.)
        s = Snapshot(model, hours[0], t, np.zeros(4))
        wheel = next(row for row in s.faces() if row["surface"] == "T_front_left_exposed")
        eps = rover.vcfg["chassis_ir_emittance"]
        area = wheel["area_m2"]
        ground, space = s.force.base_forcing.boundary_exitance
        mean_boundary = (ground+space)/2
        radiosity = eps*SIGMA*250.**4 + (1-eps)*mean_boundary
        self.assertAlmostEqual(wheel["net_IR_to_space_W"], area*(radiosity-space)/2, places=10)
        self.assertAlmostEqual(wheel["net_IR_to_ground_W"], area*(radiosity-ground)/2, places=10)
        self.assertAlmostEqual(wheel["net_IR_to_space_W"]+wheel["net_IR_to_ground_W"],
                               wheel["net_longwave_out_W"], places=10)
        s.totals(list(s.faces()))

    def test_component_screen_uses_signed_margins_and_unknown_results(self):
        for value, status in ((-50.0, "PASS"), (-50.31, "FAIL"), (None, "UNVERIFIED")):
            row = check_row("cold", "M", "survival", "TDR", "°C", minimum=value, low=-50.)
            self.assertEqual(row["status"], status)
        warm, radiator, kWh = workbook_panel_and_pack_limits(
            Path(INPUTS)/"ROVER_GEOMETRY_Peary_2028_v06.xlsx")
        self.assertEqual((warm, radiator, kWh), ((-40., 70.), (-150., 80.), 5.42))


if __name__ == "__main__":
    unittest.main()
