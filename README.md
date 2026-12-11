# Peary 2028 Lunar Rover Thermal Control

**ME4550 Spacecraft Thermal Control | Cal Poly Pomona**

This project models a proposed 360-hour surface exploration and sampling mission near Peary Crater at the lunar north pole. The v0.6 thermal design uses multilayer insulation, a valve-controlled radiator, and four gearbox patch heaters.

- **Final report** [PDF](05-Results/Peary_v06/Peary_2028_v06_Thermal_Design_Report.pdf) · [Word](05-Results/Peary_v06/Peary_2028_v06_Thermal_Design_Report.docx)
- **Solver** [Python workflow and run instructions](03-Thermal%20Models/Peary_Thermal_Solver/README.md) · [Standalone solver and saved outputs](03-Thermal%20Models/Peary_Thermal_Solver.zip)

## Python calculation order

| Step | Source |
| --- | --- |
| 1. Inputs | [Input readers](03-Thermal%20Models/Peary_Thermal_Solver/model/inputs.py), [environment](03-Thermal%20Models/Peary_Thermal_Solver/model/environment.py), [case matrix](03-Thermal%20Models/Peary_Thermal_Solver/model/mission_cases.py) |
| 2. Thermal solver | [Main program](03-Thermal%20Models/Peary_Thermal_Solver/peary_v06.py), [heat balances](03-Thermal%20Models/Peary_Thermal_Solver/model/thermal_network.py), [steady state](03-Thermal%20Models/Peary_Thermal_Solver/model/steady_state.py), [transient integration](03-Thermal%20Models/Peary_Thermal_Solver/model/transient.py) |
| 3. Hot cases | [Operational, dust, peak payload, and sunward-slope cases](03-Thermal%20Models/Peary_Thermal_Solver/model/hot_case.py) |
| 4. Cold cases | [Cold operation, passive comparison, and 40 K terrain shadow](03-Thermal%20Models/Peary_Thermal_Solver/model/cold_case.py) |
| 5. Transit / TRANS | [Lunar surface shadow entry and recovery](03-Thermal%20Models/Peary_Thermal_Solver/model/transit_case.py) |
| 6. Radiator sizing | [Installed area, valve, and heat rejection](03-Thermal%20Models/Peary_Thermal_Solver/model/radiator_sizing.py) |
| 7. Heater sizing | [Patch sizing and bus-power checks](03-Thermal%20Models/Peary_Thermal_Solver/model/heater_sizing.py), [heater controls](03-Thermal%20Models/Peary_Thermal_Solver/model/heater_control.py) |

## Results

The nominal mission passes all 38 modeled component temperature range checks. The solar array exceeds the workbook's 2°C/min rate reference at shadow entry and exit. Stress cases retain 40 K cold-margin issues, and the hot battery exceeds its separate +25°C design target. The saved results give the individual margins and their criteria.

[Mission requirements](01-Mission%20Definition/README.md) · [Lunar environment](02-Luner%20Environment/README.md) · [Engineering calculations](04-Engineering-Calculation/Peary_v06/README.md) · [Results and verification findings](05-Results/Peary_v06/README.md) · [References](06-Refrences/README.md)

## Project development

| Branch | Archived milestone |
| --- | --- |
| [v01](https://github.com/iboibo438/Lunar-Rover-Thermal-Control/tree/v01) | Thermal input register and preliminary rover geometry |
| [v02](https://github.com/iboibo438/Lunar-Rover-Thermal-Control/tree/v02) | Thermal layout and geometry refinement |
| [v03](https://github.com/iboibo438/Lunar-Rover-Thermal-Control/tree/v03) | Solar-array radiation and view-factor model |
| [v04](https://github.com/iboibo438/Lunar-Rover-Thermal-Control/tree/v04) | Conductance trade and first packaged thermal solver |
| [v05](https://github.com/iboibo438/Lunar-Rover-Thermal-Control/tree/v05) | Mobility housings and expanded thermal network |

Each branch records the original project files recovered for that milestone and their provenance.
