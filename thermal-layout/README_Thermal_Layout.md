# Peary 2028 rover thermal packaging v0.2

Open the STEP for the solid assembly or the GLB for its colored geometry. The kernelCAD source is editable. Open tabs **9. CAD Placement** and **10. Thermal Network** in the geometry workbook for the corresponding coordinates, node inventory and interfaces.

## Placement

Local coordinates are in millimetres from the warm-box center. +X points forward toward the sampling head, +Y is rover-left, and +Z is up.

| Node | Placement |
|---|---|
| E · protected electronics | One 420 × 350 × 160 mm enclosure centered at (180, 0, 156). It represents IAU, SEPIA, IMU, RCE, power electronics and the protected communications and science electronics. Two graphite-strap and interface-pad envelopes bridge the enclosure to the warm roof. |
| B · batteries | Two 300 × 200 × 150 mm packs at (−190, −145, −187) and (−190, +145, −187). They sit on conductive baseplate envelopes at the aft floor and share the 31.33 kJ/K battery node. |
| W · warm box | 1000 × 800 × 600 mm outer envelope and 960 × 760 × 560 mm inner cavity. The roof spreader and right service panel are selectable parts. MLI wraps the outside as a display skin. |
| R · radiator bank | Four 500 × 300 mm plates on the roof, centered at (±260, ±170, 365). Left and right panels cant outward 15°. The four top faces provide 0.60 m² total. Each loop-heat-pipe envelope links an evaporator below the roof to a radiator underside through a sleeved bore. |
| C · cold chassis | Four isolators bridge 40 mm from the warm floor to the cold frame. The chassis carries the deck, suspension, wheels, and three solar-array brackets. |
| A · solar arrays | Two side panels and one aft panel, with 2.4 m² gross active front area. The bracket connections are on the cold chassis. |

The placement follows the geometry worksheet branch with constant-conductance heat pipes and baseplates at B–W, graphite straps and thermal interface pads at E–W, and a four-branch loop-heat-pipe assembly at W–R. The workbook links to the existing screening values, including 20 W/K for the entire radiator connection. Model the chassis-to-array transport in both node balances and chassis-to-regolith transport through the four wheel contacts as one equivalent edge. The separately developed copper-strap candidate has its own conductance basis.

## Inspecting the interior

Hide `M_MLI_display_envelope`, `W_roof_spreader_panel`, `W_right_service_panel`, and the three `A_array_right*` parts. Temporarily hide `R_radiator_1` and `R_radiator_3` for a clearer view from the front right. The included annotated cutaway also hides the mast and dish for visibility.

## Checks and assumptions

- The kernelCAD build and assembly solve passed. The STEP contains 58 valid solids. Fixed mates record static placement.
- At nominal dimensions the pack-to-pack gap is 90 mm, the electronics-to-roof space is 44 mm at the interface carriers, and the electronics clears the nearby evaporator envelopes by 28 mm.
- Electronics dimensions and all internal coordinates are packaging assumptions. Battery dimensions use the project’s handwritten envelope as a preliminary lead. CCHP, graphite/TIM and loop-heat-pipe shapes reserve assembly space. Detailed contacts, pipe routing, harness clearances, fasteners and service access remain open.
- The 3.76 m² gross warm-box area is retained. Radiator area is additional. Actual MLI coverage requires seam and penetration accounting. The radiator mass in the source workbook needs reconciliation with the placed 0.60 m².
- The layout excludes optional PCM and heater hardware. The exterior mast, sampling head and antenna remain in the assembly. Their thermal connections and masses require allocation. The RCE mass allocation and the one-temperature approximation for each hardware group require thermal verification.

## Project sources

- [ROVER_GEOMETRY.xlsx](https://drive.google.com/file/d/1RR38NmJPXz3UvYYRjv7f_-8c5qDwSa2v/view), tabs 6 and 8 for the network and geometry. The working copy includes two new tabs and retains the original nine worksheets.
- [Peary exterior CAD v0.1](../2026-11-17_rover_CAD_v01/README_CAD.md) for the body frame, outer assembly and candidate radiator geometry.
- [Thermal register review](../2026-11-12_thermal_register_v01/BASELINE_REVIEW_AND_NEXT_STEPS.md) for the alternate network, preliminary equipment inventory and limits of the available dimensional evidence.
- [Course guideline checklist](../2026-11-17_reference_update_v01/REFERENCE_PRIORITY_AND_GUIDELINE_CHECKLIST.md), pages 11–18 and deliverables 7–10 for the geometry, thermal architecture, node grouping and interfaces.
