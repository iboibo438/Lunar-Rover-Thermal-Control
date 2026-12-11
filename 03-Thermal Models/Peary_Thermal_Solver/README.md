# Peary v0.6 thermal solver

The Python files below follow the calculation order. The [saved calculation tables](calculations/) and [archived simulation results](https://github.com/iboibo438/Lunar-Rover-Thermal-Control/tree/main/05-Results/Peary_v06) can be reviewed directly.

| Step | Python source | What it does |
| --- | --- | --- |
| 1. Inputs | [Workbook and JSON readers](model/inputs.py), [mission environment](model/environment.py), [case matrix](model/mission_cases.py#L28), [initial conditions](model/initial_conditions.py) | Loads the adopted geometry, optical and thermal properties, hourly environment, initial temperatures, controls and case criteria. |
| 2. Thermal solver | [Entry point](peary_v06.py), [thermal network](model/thermal_network.py), [mobility network](model/mobility_network.py), [steady solver](model/steady_state.py), [transient solver](model/transient.py) | Assembles the node heat balances, solves equilibrium, and integrates the mission and design cases. |
| 3. Hot cases | [Hot operational and survival cases](model/hot_case.py) | Combines peak traverse and science loads, applies the design hot environment and coating variants, and evaluates the sunward slope and peak payload. |
| 4. Cold cases | [Cold operational and survival cases](model/cold_case.py) | Sets the anti-Sun heading and cold operational loads, the heater-off check, and the 40 K shadow checks at rated and reduced heater power. |
| 5. Transit / TRANS | [Terrain transition case](model/transit_case.py), [transition rate checks](reports/validation.py#L120) | Replays the surface traverse with the workbook H9 blanket sensitivity and checks temperature rates at shadow entry and exit. |
| 6. Radiator sizing | [Radiator sizing and control](model/radiator_sizing.py) | Calculates the installed panel area, warm-box valve heat flow, and net radiator rejection per square metre from the saved steady-case balances. |
| 7. Heater sizing | [Heater sizing](model/heater_sizing.py), [heater control](model/heater_control.py) | Calculates patch bond and lead heat paths and low-bus power. Evaluates preheat, thermostat and cutout behavior, and summarizes delivered shadow energy. |

## Network and governing equations

[Geometry](model/geometry.py) reads the [geometry workbook](inputs/ROVER_GEOMETRY_Peary_2028_v06.xlsx). The warm box measures 1.000 × 0.800 × 0.600 m. Its modeled MLI surface area is 3.76 m². The four radiator faces each have 0.15 m² of active area. Heat storage follows `C = m cp`. The six core capacities come from the workbook and the 16 mobility-node capacities from the [mobility inputs](inputs/mobility_inputs.json). The adopted battery capacity is 31,330 J/K.

[Interfaces](model/interfaces.py) compute bulk resistance `L/(k A)` and contact resistance `1/(h A)`. Series resistances add. Identical parallel branches contribute `n/R_branch` in W/K. The geometry and interface tables trace each input and adopted conductance. Each conductive link contributes equal and opposite heat rates to the two connected nodes.

[Radiation](model/radiation.py) calculates view factors and solar projection. The network includes absorbed sunlight, albedo and terrain infrared, emissions to space and terrain, and mutual radiation. Blanket covers and patch films have algebraic heat balances. All fourth-power temperatures use kelvins. The steady solver finds `Q_net(T) = 0` with an analytic Jacobian and checks it against a damped Newton solve. The transient solver integrates `C dT/dt = Q_net` with the sampled heater controls.

[Areas](calculations/01_surface_areas.csv) · [Capacitances](calculations/01_thermal_capacitances.csv) · [Interface resistances](calculations/02_interface_resistances.csv) · [Heat paths](calculations/03_network_paths.csv) · [Steady residuals](calculations/04_steady_state_checks.csv)

## Design cases and sizing checks

The workbook's TRANS case covers the surface traverse into and out of terrain shadow. The chronological baseline enters shadow at hour 326 and returns to sunlight at hour 336. TRANS keeps the same 360 hourly records and increases the effective warm-box blanket emittance from 0.015 to 0.030. The surface model begins at rover deployment.

The radiator uses four 500 × 300 mm panels. The 0.60 m² installed area rejects about 80.22 W net at the undusted hot equilibrium. The warm-box-to-radiator valve modulates from 0.05 to 20 W/K between 22°C and 29°C. The hot battery maximum exceeds the separate +25°C design target while meeting the +40°C discharge limit.

Four 20 W gearbox patches give an 80 W installed bank. The 40 × 45 mm patch bond and adopted material properties give 0.3528 K/W and a 7.06 K film rise at 20 W. A 24 V bus delivers about 14.69 W per patch for the fixed resistance rated at 28 V. The saved check records full-shadow energy and housing temperatures for the existing rated- and reduced-power cases.

[Adopted hardware dimensions and ratings](calculations/05_adopted_heater_and_radiator_sizing.csv) · [Radiator rejection by case](calculations/05_radiator_rejection_check.csv) · [Heater shadow energy and temperatures](calculations/05_heater_shadow_check.csv)

## Run the code

From this folder, use Python 3.12. The commands below write to `my_run/`. The GitHub checkout locates the illumination workbook in the lunar environment folder. The standalone ZIP carries the same workbook in `inputs/`.

```sh
python -m pip install -r requirements.txt
python -m unittest discover -v
python peary_v06.py --output my_run
python review_calculations.py --output my_run/calculations --results my_run
python plot_validation.py --results my_run
```

The standalone ZIP includes the original solver outputs in `results/`. To generate the sizing tables from those files, use `python review_calculations.py --output my_run/calculations --results results` from the extracted solver folder.
