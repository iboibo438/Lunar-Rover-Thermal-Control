# Peary 2028 mobility thermal design v0.5

The selected screening configuration uses localized multilayer insulation (MLI) on each motor and gearbox housing. The model predicts about 10°C of benefit for the motor and 9°C for the gearbox at terrain-shadow exit. Both housings still fall below the provisional −40°C operating floor. The comparison holds the four-corner mechanical layout, thermal masses, mounts, mission and heat loads fixed and changes the housing blankets.

## CAD and node layout

Open `Peary_2028_Rover_Mobility_v05.step` in SolidWorks. The GLB is the color-coded viewing file and the KernelCAD TypeScript is the editable geometry source. The STEP has 98 solids. Four copies of the drive layout use the existing nominal wheel centers. At each corner, the motor (M) lies inboard, the gearbox (G) lies nearer the wheel (T), and both mount through their own G-10 pads to suspension (S). The aluminum motor-to-gearbox flange, steel input shaft and clamp screws connect M to G. The gearbox drives the wheel through a separate steel output shaft. A stationary aluminum carrier and rolling bearing transfer wheel loads to the suspension. The motor exchanges heat with the wheel through the gearbox and through the suspension.

The motor and gearbox case envelopes are Ø88 × 90 mm and Ø92 × 66 mm, with 6061-T6 aluminum as the candidate case metal. The 6 mm MLI envelope represents a flexible stack of perforated aluminized polyimide film and low-conductance spacer netting. Shaft collars, feet and the harness penetration have reliefs. The 6 mm dimension is for CAD packaging. The modeled blanket properties are effective emittance 0.025 nominal and 0.05 degraded, outer-face solar absorptance 0.25 and infrared emittance 0.10. Static clearances near the side array and wheel are screened at the nominal position. Travel, shaft torque, suspension loads and blanket attachment remain open.

## Thermal paths

Each corner has four capacitated nodes. The complete rover has 22 hardware states and six retained warm-box MLI surfaces. Each of the eight local blanket outer surfaces satisfies an algebraic heat balance when installed. The areas, assumed masses and heat capacities are in tab **15. Mobility Geometry** of the v0.5 workbook. Tabs **16. Mobility Conductance** and **17. Mobility Results** give the interface calculations and the run comparison.

Each branch adds its material and interface resistances in series. Identical or alternative paths between the same nodes add in parallel. The branch register includes the conducting area, length, number of paths, material conductivity, contact coefficient and each resistance term:

`R_branch = L/(k A_bulk) + Σ [1/(h A_contact)] + R_other`

`G_pair = Σ (number of parallel copies / R_branch)`

| Pair | Equivalent G per corner, W/K | Paths |
|---|---:|---|
| C–S | 0.1575 | 6061-T6 suspension arm and root joint |
| M–S | 0.02837 | G-10 pad, two stainless fasteners and copper harness |
| G–S | 0.02725 | G-10 pad and two stainless fasteners |
| M–G | 0.3703 | 6061-T6 flange, 17-4 PH input shaft and four stainless screws |
| G–T | 0.09907 | 17-4 PH output shaft, gearbox-side equivalent contact and hub clamp |
| S–T | 0.1417 | Aluminum carrier, bearing and hub seat |
| T–regolith | 0.2000 | Effective patch contact and spreading. Four patches give the retired 0.80 W/K equivalent. |

The motor pad contributes 0.02065 W/K. It has 38.749 K/W of G-10 bulk resistance and 4.844 K/W per contact face. At each motor, the two fasteners add 0.00661 W/K and the suspension-anchored harness adds 0.00112 W/K. The gearbox output shaft branch has 7.207 K/W in the steel and 1.083 + 1.804 K/W at the equivalent gearbox and hub interfaces. These are screening contact coefficients and material properties. The values need validation at the installed preload and cold temperature. [NIST cryogenic material property data](https://trc.nist.gov/cryogenics/materials/materialproperties.htm), [ATI 17-4 PH data sheet](https://www.atimaterials.com/Products/Documents/datasheets/stainless-specialty-steel/precipitationhardening/ati_17-4_tds_en_v2.pdf), [NASA spacecraft thermal-control chapter](https://www.nasa.gov/smallsat-institute/sst-soa/thermal-control/).

For every solid node, the change in stored heat equals the internal dissipation plus net conduction and radiation. Conduction from node i toward j is `G_ij × (T_i − T_j)`. For a covered housing, `Q_MLI = ε* σ A_covered × (T_case⁴ − T_outer⁴)` with temperatures in kelvins. The model solves the blanket outer temperature from its net absorbed direct Sun, reflected sunlight, terrain IR and its emitted IR. At shadow exit the case-to-cover secant conductance is about 0.000649 W/K for the motor and 0.000529 W/K for the gearbox. Bare collars and cutouts retain their own environmental exchange. External wheel and suspension optics use the legacy screening properties. New local longwave views use 0.5 terrain and 0.5 space. A 0.10 housing solar visibility multiplier and the cylindrical projected area approximate rover shading. The array–warm-box exchange stays in the base model. NASA's VIPER design used flexible mobility blankets in conjunction with heaters. [NASA VIPER mobility dust mitigation paper](https://ntrs.nasa.gov/api/citations/20250005201/downloads/DustMitigationfortheVIPERMobilitySystem_finalv2.pdf).

## Mission results

The actual v0.4 north-pole environment and duty cycle supply 360 one-hour intervals and 361 hourly output boundaries. The 10-hour terrain shadow is May 4, 2028, 09:00–19:00 UTC. All hardware starts at +20°C. The 24 W mobility dissipation during traverse is allocated as 4 W per motor and 2 W per gearbox. The simulations use zero housing heater power. Shadow and the 24-hour recovery segment have no driving heat. There is no scheduled wheel restart in recovery.

| Housing metric | Bare °C | Nominal MLI °C | Degraded MLI °C |
|---|---:|---:|---:|
| Motor at shadow exit | −120.2 | −110.0 | −110.2 |
| Gearbox at shadow exit | −121.5 | −112.5 | −112.7 |
| Motor minimum during traverse | −95.0 | −82.7 | −82.5 |
| Gearbox minimum during traverse | −94.5 | −83.5 | −83.3 |
| Motor entire mission minimum | −121.0 | −112.4 | −112.4 |
| Gearbox entire mission minimum | −121.7 | −113.3 | −113.4 |

At shadow exit the net motor radiation loss falls from 0.383 to 0.041 W per corner. Gearbox radiation falls from 0.303 to 0.034 W. At that instant the motor sends 0.94 W into the gearbox, and the gearbox sends 1.39 W into the wheel through the output shaft. The cold wheel still receives about 1.66 W from the nominal regolith patch at that instant. Heat follows the temperature differences, so these signs can change.

Reducing the shaft conductance from 0.0991 to 0.0248 W/K in an isolated shadow run warms the gearbox another 11.1°C and the motor another 10.0°C by exit. The temperatures remain −101.4°C and −100.0°C respectively. This is a thermal sensitivity target. A shaft redesign would require torque and deflection analysis. Starting from nominal wrapped shadow entry with 40 K terrain instead cools the motor to −135.9°C and the gearbox to −142.0°C. The nominal wrapped chassis, suspension and wheel reach roughly −130.9°C, −126.2°C and −126.6°C, respectively. None of the sampled recovery temperatures puts all motors and gearboxes inside the provisional operating band. Component-specific survival needs hardware limits and cold-vacuum validation.

The thermal model uses a 60 s implicit trapezoidal step and damped Newton with an analytic Jacobian. Maximum Jacobian discrepancy against central differences was 3.46 × 10⁻¹⁰ W/K. Halving the shadow time step to 30 s changed the exit state by at most 0.00014 K. The whole-rover time-step heat balance closed within 0.9 µW in all three mission runs. These checks verify the numerical solution of the assumed network.

## Rerun in Visual Studio

1. Extract the ZIP. In Visual Studio choose **File → Open → Folder** and select the extracted folder with `mobility_network.py` and `v04_base`.
2. Open a PowerShell terminal in that folder using **View → Terminal**. Use the Python 3 interpreter you used for the v0.4 model.
3. Install the two dependencies and run the thermal cases.

```powershell
py -m pip install -r requirements.txt
py mobility_network.py --output run
```

Open the `run` folder to find the three mission traces, calculated conductance register, signed shadow heat-path table and JSON summary. `mobility_inputs.json` contains the trial mechanical and insulation inputs. The supplied v0.4 workbook and illumination inputs load from `v04_base/inputs`. In the shared workspace, the solver can also load those files from the sibling v0.4 solver directory. The Excel workbook is the review copy of the v0.5 geometry and calculations.
