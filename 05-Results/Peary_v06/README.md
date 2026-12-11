# Peary v0.6 simulation results

[Final thermal design report (PDF)](Peary_2028_v06_Thermal_Design_Report.pdf) · [Editable report (Word)](Peary_2028_v06_Thermal_Design_Report.docx)

**Nominal 360-hour component temperatures pass.** The solver meets all 38 modeled component-level temperature range checks. Wheel and suspension survival use the updated floors.

| Component | Coldest modeled temperature | Survival minimum | Cold margin |
| --- | ---: | ---: | ---: |
| Wheels | −114.88°C | −200°C | 85.12°C |
| Suspension | −110.00°C | −180°C | 70.00°C |
| Gearboxes | −47.15°C | −50°C | 2.85°C |

- [Nominal component pass/fail and temperature margins](component_pass_fail.csv)
- [Nominal subsystem summary](nominal_temperature_margins.csv)
- [Nominal mission temperatures and forcing](mission_hourly.csv)

![Hourly temperatures during the nominal mission and terrain-shadow window](thermal_mission.png)

## Hot, cold, and transient case analysis

- [Hot cases](case_analysis/README.md#hot-cases)
- [Cold cases](case_analysis/README.md#cold-cases)
- [Terrain-shadow transient](case_analysis/README.md#terrain-shadow-transient)

## Verification findings for review

The nominal array temperature stays within its range. Its modeled rate of change is 9.29°C/min at shadow entry and 9.41°C/min at exit against the workbook’s 2°C/min reference. The 40 K cases, hot battery design target, and electrical qualification checks also have open items.

- [Verification findings and follow-up](verification/README.md)
- [Complete pass/fail table, including heater-off and stress cases](verification/all_case_component_checks.csv)
- [Case definitions](case_matrix.csv) and [solver summary](summary.json)
- [Hourly energy-balance residuals](energy_balance_hourly.csv)

The [updated solver ZIP](../../03-Thermal%20Models/Peary_Thermal_Solver.zip) includes the full generated outputs. The [solver instructions](../../03-Thermal%20Models/Peary_Thermal_Solver/README.md) reproduce them.
