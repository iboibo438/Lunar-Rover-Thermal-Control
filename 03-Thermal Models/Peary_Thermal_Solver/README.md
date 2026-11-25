# Peary thermal solver

This folder follows the calculation order from rover dimensions to mission temperatures. The checked-in [calculation tables](calculations/) are generated from the solver and its workbooks.

## 01 Geometry and thermal capacitance

[Geometry code](model/geometry.py) reads the adopted dimensions from the [geometry workbook](inputs/ROVER_GEOMETRY_Peary_2028_v06.xlsx). The warm box measures 1.000 × 0.800 × 0.600 m. Its modeled MLI surface area is `2(LW + LH + WH) = 3.76 m²`. The radiator has four 500 × 300 mm panels, each with 0.15 m² of active area. The array, housing, suspension, and wheel surfaces follow their documented CAD dimensions or screening-area assumptions.

For heat storage, `C = m cp`. The six core capacities come from `Thermal Network!E6:E11` and are traced back to the mass and specific heat on the geometry and nodes worksheet. The motor, gearbox, suspension, and wheel capacities are calculated from [mobility inputs](inputs/mobility_inputs.json) at each corner. The battery capacity is 31,330 J/K.

[Surface areas and geometry sources](calculations/01_surface_areas.csv) · [Mass, specific heat, and capacitance](calculations/01_thermal_capacitances.csv)

## 02 Thermal interfaces, resistance, and conductance

[Interface code](model/interfaces.py) converts millimetres and square millimetres to SI and evaluates the bulk resistance `L/(kA)` and contact resistance `1/(hA)` at each specified face. Series terms add to give branch resistance. Identical parallel branches contribute `n/R_branch` in W/K. The table shows which terms are calculated from dimensions and which core links use an adopted equivalent conductance from the workbook.

For example, the gearbox-to-wheel path uses the 71 mm steel output shaft with a 14 mm radius and two effective end contacts. The calculated conductance is about 0.0991 W/K per corner. Each wheel-to-terrain path combines 2.5 K/W contact resistance with 2.5 K/W spreading resistance, giving 0.20 W/K per wheel.

[Branch geometry, contact terms, and equivalent resistances](calculations/02_interface_resistances.csv)

## 03 Build the thermal network

[Core network](model/thermal_network.py) assembles the battery, electronics, warm box, radiator, chassis, and solar arrays. [Mobility network](model/mobility_network.py) adds a motor, gearbox, suspension, and wheel at each corner. The model stores heat in 22 hardware nodes. Warm-box blanket faces, housing blankets, and patch films have algebraic balances.

A conductive link transfers `G(T_from − T_to)` with opposite signs at its two nodes. [Radiation code](model/radiation.py) calculates view factors and solar projection. The balances include direct solar, albedo, terrain infrared, emission to space, and mutual radiation between the array backs and warm-box blanket. [Environment code](model/environment.py) loads the hourly boundary conditions and the case studies use the recorded terrain-shadow interval.

The MLI path transfers `ε_eff σ A (T_housing⁴ − T_cover⁴)` from the protected surface to its blanket cover. The cover balances this heat with its own absorbed and emitted radiation. Each wheel has a separate conduction path to the regolith as well as its radiative exchange. All fourth-power temperature terms use kelvins.

[Assembled heat paths and signed deployment heat rates](calculations/03_network_paths.csv) · [Radiating face areas and view-factor totals](calculations/01_surface_areas.csv)

## 04 Solve the steady-state balances

[Steady-state code](model/steady_state.py) solves `Q_net(T) = 0` for positive absolute temperatures. SciPy uses the analytic nodal Jacobian, and the damped Newton calculation checks the result independently. The reports contain the maximum nodal heat-balance residual for each equilibrium.

[Steady-state temperature and residual checks](calculations/04_steady_state_checks.csv) · [Full steady-state outputs](../../04-Engineering-Calculation/Peary_v06/steady_state_results.csv)

## 05 Check the heater and radiator sizing

[Hardware sizing code](model/hardware_sizing.py) evaluates the adopted patch rating, bond and lead paths, installed radiator panel area, and valve regulation law. The heater bank has four 20 W patches, one bonded to each gearbox crown per the placement coordinates on tab 18 of the geometry workbook. A 40 × 45 mm bond area and the adopted bond thickness and conductivity give 0.3528 K/W and a 7.06 K patch-film rise at 20 W. The fixed-resistance 28 V to 24 V case gives about 14.69 W per patch. The energy check integrates delivered heat over the shadow and compares the coldest motor and gearbox temperatures across the power cases. [Heater control](model/heater_control.py) applies the recorded six-hour preheat lead, thermostat, cutout, and drive limits.

The installed radiator area is 0.60 m². The W–R valve uses 0.05 W/K closed leakage and 20 W/K at full opening. Opening starts at a warm-box temperature of 22°C and finishes at 29°C. At a solved equilibrium, the radiator must reject the heat conducted from the warm box plus the environmental heat it absorbs. The net rejection is the sum over the four faces of emission minus absorbed direct solar, albedo, and lunar infrared. The rejection table reports that net heat and the flux per installed square metre. For example, hot operation with the undusted radiator transfers about 80.22 W to the radiator. These checks evaluate the adopted hardware sizes under the existing cases.

[Adopted heater and radiator dimensions and ratings](calculations/05_adopted_heater_and_radiator_sizing.csv) · [Heater shadow energy and temperatures](calculations/05_heater_shadow_check.csv) · [Radiator rejection by steady-state case](calculations/05_radiator_rejection_check.csv)

## 06 Run the hot, cold, and transient cases

[Mission cases](model/mission_cases.py) load the hot and cold boundaries from the workbook and define the nominal and sensitivity runs. [Transient code](model/transient.py) integrates `C dT/dt = Q_net` with the existing sampled heater controls and checks the energy balance. The resulting 360-hour mission, ten-hour shadow, and hot and cold comparison cases are indexed in the [results folder](../../05-Results/Peary_v06/README.md).

## Reproduce the workflow

In Visual Studio on Windows, open this folder and run the following with Python 3.12. The existing `peary_v06.py` command starts the solver.

```powershell
py -m pip install -r requirements.txt
py -m unittest discover -v
py review_calculations.py --output my_run/calculations
py peary_v06.py --output my_run
py review_calculations.py --output my_run/calculations --results my_run
py plot_validation.py --results my_run
```

The first calculation command exports the geometry, interface, initial heat-path, and hardware input tables. The second adds the steady-state and solved sizing checks to those tables. The repository layout reads the [illumination workbook](../../02-Luner%20Environment/Copy%20of%20Environment%20and%20illumination%20DATAA.xlsx) from the environment folder. The standalone download includes the workbooks and mission requirements in its `inputs/` folder.

[Heat-transfer equations and verification evidence](../../04-Engineering-Calculation/Peary_v06/PHYSICS_VERIFICATION.md)
