# Verification findings

The nominal 360-hour run passes all 38 component-level temperature range checks, including the assessed motor and gearbox drive intervals. The [nominal component table](../component_pass_fail.csv) gives the modeled temperatures and margins. The [complete verification CSV](all_case_component_checks.csv) preserves all 473 original checks and reports the scenario, criterion, observed value, and limit for each result.

## How to read the findings

| Case or check | Verified result | Follow-up |
| --- | --- | --- |
| Nominal array temperature rate | 9.29°C/min at shadow entry and 9.41°C/min at exit, against the workbook reference of 2°C/min. Nominal array temperatures stay within their defined range. | Resolve the illumination transition below the current hourly forcing resolution and assess panel-level gradients. |
| Heater-off comparisons | At least one motor or gearbox exceeds its cold limit in each disabled-heater comparison. The 360-hour heater-off case reaches −112.41°C at the motors and −113.36°C at the gearboxes. | These runs measure reliance on active heating. Use the active run to evaluate the four-patch configuration. |
| Warm-box blanket sensitivity | With effective emittance 0.030, the battery reaches −3.79°C against the 0°C discharge floor. The nominal 0.015 case reaches +6.44°C. | Verify the installed blanket effective emittance and account for seams and penetrations. |
| Hot operation | Across the hot cases, battery maximum is +26.52 to +26.61°C against a +25°C design target. The temperatures are within the +40°C discharge limit. | Evaluate the battery-to-warm-box interface and radiator control, with a cold-case check before selecting a design change. |
| Array survival over 40 K terrain | The array minima are −161.14°C at rated patch power and −161.41°C at low bus voltage, against −150°C. | Evaluate array heat loss and a separate survival approach for this stress case. |
| Motor survival at 40 K and low bus voltage | The bank delivers 14.69 W per patch against the 20 W requirement. The motor reaches −50.31°C in the 60-second controller run, against −50°C. The rated-power case passes the motor temperature range. | Verify delivered power at minimum bus voltage and characterize controller cadence and preheat history. |
| Shadow heater energy at 40 K | The rated and low-bus cases require approximately 639 and 550 Wh of heater energy during shadow, against a 542 Wh reference allocation. | Confirm usable Peary battery energy and reserve, including other electrical loads. |

The nominal table also contains an admitted-drive operating-range assessment for each housing. Five items remain unverified in the full CSV, including actual charging, minimum-bus heater power, usable pack energy and cutoff hardware, mobility hardware qualification, and mast/drill temperatures. These items require hardware or power-system data.

The [standalone archive](../../../03-Thermal%20Models/Peary_v06_Updated_Mobility_Limits.zip) contains the full solver outputs. The [case matrix](../case_matrix.csv) records the model conditions and calculation cases.
