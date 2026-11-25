# Lunar Rover Thermal Control System

**Cal Poly Pomona | Mechanical Engineering | Thermal System Design**

## Project overview

This project models thermal control for a proposed Peary Crater rover mission at the lunar north pole in 2028. The 15-Earth-day scenario covers surface exploration and sample collection. The current v0.6 model combines insulation and radiator control with four gearbox patch heaters.

## Repository guide

| Folder | Contents |
| --- | --- |
| [01 Mission definition](01-Mission%20Definition/) | Mission requirements and updated cold survival limits |
| [02 Lunar environment](02-Luner%20Environment/) | Illumination, terrain shadow, albedo, and lunar infrared inputs |
| [03 Thermal models](03-Thermal%20Models/Peary_v06_Thermal_Solver/) | Python solver, geometry workbook, configuration, and tests |
| [04 Engineering calculations](04-Engineering-Calculation/Peary_v06/) | Governing equations, view factors, node inventory, and steady balances |
| [05 Results](05-Results/Peary_v06/) | Nominal mission plot, temperature margins, and energy-balance data |
| [06 References](06-Refrences/) | Sources for the thermal methods, radiative environment, and material properties |

## Current result

All modeled hardware with defined temperature ranges passed during the nominal 360-hour case. The array temperature-change rate exceeds the workbook reference at terrain-shadow entry and exit. The 40 K array and reduced-power motor cases retain cold-margin issues.

Start with the [solver instructions](03-Thermal%20Models/Peary_v06_Thermal_Solver/README.md) to reproduce the analysis or the [results overview](05-Results/Peary_v06/README.md) to review the margins.

## Project team

Mechanical Engineering student team at California State Polytechnic University, Pomona.

**Team size:** 8 students.
