# Peary 2028 image-aligned exterior CAD v0.1

This is a separate CAD deliverable for the existing ME4550 thermal project. The user explicitly requested it. Original project files and the thermal workbook are preserved.

Open **Peary_2028_Rover_Exterior.step** in a CAD program to inspect the solid geometry. Open **Peary_2028_Rover_Exterior.glb** in a 3-D viewer for the colored model. **Peary_2028_Rover_Exterior.kcad.ts** is the editable kernelCAD source with named components and 18 size parameters. These files are the final local deliverables; the earlier online review copy is not the final source revision.

The model follows the supplied component-map image: a pale insulated front body, blue arrays on the sides and rear, four wheels below, a camera mast and DTE dish above, and gold sampling hardware at the front. The blanket is shown as a smooth skin. The photograph is a reference illustration, not a measured Peary engineering drawing.

## Coordinates and size

Units are millimetres. The origin is the warm-box centre. **+X is forward toward the sampling hardware; +Y is rover-left; +Z is upward.** The frame is right-handed.

The warm box is 1000 X × 800 Y × 600 Z mm. Overall model size is approximately 1290 X × 1440 Y × 1940 Z mm. The wheel-ground plane is about Z = -800 mm.

The isometric preview looks from the front-right (+X, -Y, +Z). The file named Right Elevation looks from -Y, with forward toward screen-right. The top view has +X toward screen-right and +Y toward screen-up.

## What comes from the project, and what remains assumed

| Component | Current geometry | Basis |
|---|---|---|
| W warm box | 1000 × 800 × 600 mm | Existing screening geometry; six faces total 3.76 m² |
| M insulation | 1 mm display shell with hardware clearance windows | NEW display thickness; not the real blanket stack |
| T wheels | Four, 500 mm diameter × 200 mm width | Inherited reference geometry, not confirmed Peary hardware |
| A solar arrays | Two side panels 1000 × 800 mm; rear 800 × 1000 mm | Retains three 0.80 m² gross front faces; placement and 12 mm thickness are NEW assumptions |
| R radiators | Four 500 × 300 mm faces, 0.60 m² total | Existing area candidate; upper placement, 15° cant, 8 mm thickness and posts are NEW |
| C chassis | 900 × 740 × 80 mm perimeter frame and a deck | NEW packaging proxy, not a structural design |
| Mast/cameras | Mast 700 mm above roof; 36 mm nominal diameter | NEW image-based envelopes |
| DTE antenna | 240 mm dish diameter, 40 mm depth | NEW image-based envelope; faceted parabola proxy |
| Sampling hardware | Front mount, head and vertical shaft | NEW image-based envelopes; no mechanism selected |

The body is hollow with a 20 mm wall proxy. Real honeycomb skins, core thickness, bolts, bearings, wheel tread, cable routing and internal battery/avionics geometry are unresolved. No internal layouts have been invented.

The solar area assumption makes the panels extend below the warm box. Suspension supports are routed below their skirts to avoid solid collisions. Their travel, strength, steering and drive mechanisms are not designed.

Radiator positions remain candidates. Showing them here does not select the thermal layout. Thermal blanket area, optical properties, view factors, thermal interfaces and conductances must still be established in the thermal model.

## Mass and heat capacity

See **thermal_group_register.csv** for workbook values and sheet/cell references. C_th means thermal capacitance: how much energy raises a component temperature by one kelvin. It is reported in J/K.

CAD volumes are geometry proxies. Do not apply solid aluminum density to this model and substitute the result for the workbook's assembly mass or thermal capacitance. The existing 3.76 m² assumption and accepted 31.33 kJ/K battery-pack capacitance remain unchanged. Mast, exposed communication hardware and sampling hardware still need inventory allocation.

## Editing and checks

Edit the named parameters near the top of the native source, then rebuild and recheck. Static connector registration points and hardware cut-outs are numeric for the default dimensions; they do not automatically follow every parameter change. Update them as needed. This is an editable concept model, not a fully constrained production assembly.

All wheel poses are fixed. Mates record static connections; they do not prove a moving suspension, a bolted joint, or a thermal conductance.

Final checks are recorded in **verification_summary.json**, **evaluation_final.json** and **step_inspection_final.json**. Previews were inspected from three directions. Earlier evaluation files are iteration history and include faults fixed in the final source.

Sources: the supplied annotated rover image (copied here as Reference_Component_Map.png), the unchanged Peary_2028_Thermal_Registers_v01.xlsx workbook, original project handoff documents, and the term-project guideline. The guideline controls course deliverables; it does not make this CAD concept a completed thermal analysis.

Created with the kernelCAD design-loop and export skills. CAD Converter was not installed; kernelCAD produced the STEP and GLB directly. No paid manufacturing job or plugin installation was needed.

