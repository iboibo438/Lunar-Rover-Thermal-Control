# Peary v0.6 simulation results

All modeled hardware with defined temperature ranges passed the nominal 360-hour case at the evaluated times. The coldest wheel was −114.88°C against −200°C. The coldest suspension was −110.00°C against −180°C. The gearbox had 2.85°C of survival margin.

![Hourly temperatures during the nominal mission and terrain-shadow window](thermal_mission.png)

The array temperature-change rate exceeds the workbook reference at shadow entry and exit. The 40 K cases retain array cold-limit issues, and the reduced-power motor margin depends on heater timing and preheat history. The simulation also reports charge-temperature eligibility and heater demand for follow-up electrical verification.

- [Component limits and margins](component_pass_fail.csv)
- [360-hour temperatures and forcing](mission_hourly.csv)
- [Case matrix](case_matrix.csv)
- [Hourly energy-balance residuals](energy_balance_hourly.csv)
- [Solver and results summary](summary.json)

The [solver instructions](../../03-Thermal%20Models/Peary_v06_Thermal_Solver/README.md) reproduce the full output, including the detailed per-face heat rates.
