# Hot, cold, and transient case analysis

This page summarizes the Peary v0.6 solver cases using the updated wheel and suspension survival limits. The [case matrix](../case_matrix.csv) records the forcing, duration, and heater settings for each run. The [full check ledger](../verification/all_case_component_checks.csv) gives the criterion and limit for each output.

![Battery, electronics, warm-box, motor and array temperatures for hot operation, cold operation and 40 K terrain](thermal_design_cases.png)

## Hot cases

The hot operational runs apply the workbook’s 1,353 W/m² solar irradiance, 2.14° solar elevation, 169.7 K terrain, and 124 W combined equipment load. The dust comparison changes the radiator’s solar absorptance from 0.20 to 0.30.

| Case | Maximum battery temperature | Maximum electronics temperature | Result |
| --- | ---: | ---: | --- |
| Hot operation, undusted EOL radiator | +26.53°C | +27.87°C | Battery exceeds the +25°C hot design target |
| Hot operation, dusty radiator | +26.61°C | +27.95°C | Battery exceeds the +25°C hot design target |
| Hot survival on the sunward slope | +23.12°C | +23.78°C | Passes the stored-hardware hot survival screen |

The hot operational battery temperature meets its +40°C discharge upper limit. The +25°C target is a separate heat-rejection goal. The sunward-slope run checks survival with 301 K terrain and a 15° tilt toward the Sun. The hot histories CSV also includes the peak-payload and historical forcing comparisons. [Hot-case hourly temperatures](hot_case_temperatures.csv)

## Cold cases

The cold operational case uses 1,332.6 W/m² solar irradiance, a 1.48° solar elevation, 154.1 K terrain, and an anti-sun heading. The 40 K cases start from the nominal six-hour preheat window and impose a colder terrain temperature during the ten-hour shadow.

| Case | Minimum motor temperature | Minimum gearbox temperature | Key result |
| --- | ---: | ---: | --- |
| Cold operation, heaters active | −43.11°C | −47.15°C | Both above −50°C |
| Cold operation, heaters off | −88.40°C | −88.97°C | Both below −50°C |
| 40 K terrain shadow, 20 W per patch | −35.38°C | −37.21°C | Housings pass during shadow. Array reaches −161.14°C. |
| 40 K terrain shadow, 14.69 W per patch | −50.31°C | −46.54°C | Motor falls below −50°C in the 60-second run. Array reaches −161.41°C. |

The cold-operation rows show minima over the full fixed-case dwell. The 40 K rows show minima during shadow. Both 40 K cases put the array below its −150°C screen. The reduced-power motor result is sensitive to thermostat cadence and preheat history. [Cold-case hourly temperatures](cold_case_temperatures.csv) · [Verification findings](../verification/README.md)

## Terrain-shadow transient

The nominal run follows the chronological illumination and terrain-shadow data through the entire 360-hour mission. Preheat starts at mission hour 320. Terrain shadow begins at hour 326 and sunlight returns at hour 336.

| Check | Nominal result |
| --- | --- |
| Minimum motor and gearbox temperatures during shadow | −33.92°C and −37.29°C against −50°C |
| Minimum array temperature | −133.47°C against −150°C |
| Battery at shadow exit and minimum during recovery | +6.98°C and +6.44°C against the 0°C discharge floor |
| First temperature eligibility for charging in sunlight | h343:33, 7 h 33 min after shadow exit |
| Array temperature-change rate at shadow entry and exit | 9.29°C/min and 9.41°C/min against the workbook reference of 2°C/min |

The workbook’s TRANS sensitivity keeps the same 360-hour surface chronology and uses a warm-box blanket effective emittance of 0.030. The archived minimum battery temperature is −3.79°C against the 0°C discharge floor. [TRANS Python code](../../../03-Thermal%20Models/Peary_Thermal_Solver/model/transit_case.py) · [Saved node transition rates](../terrain_transition_rates.csv)

The model switches the solar forcing using hourly observations. The rate exceedance identifies a need for finer illumination timing and panel-level temperature verification. The charging flag checks the modeled temperature and available sunlight. [Preheat, shadow, and recovery data](terrain_shadow_and_recovery.csv) · [Full 360-hour traverse and thermal log](../mission_hourly.csv)

![Signed solar, infrared, heater and conductive heat flows through preheat, shadow and sunlight recovery](thermal_heat_flows.png)

The CSVs on this page report hourly snapshots. The extrema in the tables use the solver’s finer sampling grid. The [standalone ZIP](../../../03-Thermal%20Models/Peary_Thermal_Solver.zip) includes the complete raw results.
