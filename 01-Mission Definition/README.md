# Mission definition

The proposed Peary 2028 rover mission spans 15 Earth days. The nominal solver timeline runs from April 20, 2028 at 19:00 UTC to May 5, 2028 at 19:00 UTC. It includes a ten-hour terrain shadow on May 4.

The [v0.6 mission requirements](Peary_2028_Mission_Definition_and_Thermal_Requirements_v06.docx) establish the modeled mission and thermal criteria. The current project update provides these minimum cold survival temperatures for the mobility screens.

| Component | Minimum survival temperature |
| --- | ---: |
| Exposed chassis | −180°C |
| Motor housing | −50°C |
| Gearbox housing | −50°C |
| Wheel | −200°C |
| Suspension | −180°C |

The wheel and suspension values are recorded in the [solver configuration](../03-Thermal%20Models/Peary_v06_Thermal_Solver/inputs/deployment_temperatures.json). They apply to the survival screens. The drive interlock checks both motor and gearbox housings from −40°C to +120°C.
