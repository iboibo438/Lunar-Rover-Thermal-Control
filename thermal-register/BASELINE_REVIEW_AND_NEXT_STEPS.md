# Peary 2028 thermal model continuation

Prepared 12 November 2026. This continues Ibrahim Ibrahim's existing ME4550 project. The original handoff folder has not been edited. This review and the companion workbook are new working files.

The useful next step is to finish one consistent description of the parts and their heat paths. The available files support several geometry and conductance calculations. They do not yet establish a complete hardware design or validated mission temperatures.

## What was inspected

All five requested handoff documents were read: AGENTS.md, README.md, PROJECT_STATE.md, CHAT_HISTORY_SUMMARY.md and RESOURCE_INDEX.md. The inspection also covered the recovered workbook sheet inventories, detailed geometry/component/material/interface sheets, the requirements DOCX, the requirements presentation PDF, the network audit, the audit ZIP and its recovered files, and relevant course guideline pages.

Three read-only Drive snapshots were recovered separately: ROVER_GEOMETRY.xlsx, Electronics and Components Specification, and the handwritten thermal-node PDF. They are saved under `source_extracts`. The Drive geometry and component compilations were last modified on 5 November 2026. They supplement the package and do not supersede newer requirements automatically. No cloud file was changed.

The three recovered Mission Definition and Thermal Requirements DOCX variants are byte-identical. A suffix such as `(2)` does not establish a different revision in this package. The mission definition in that recovered set is the working requirements basis.

The new workbook contains 209 source-input records with units, evidence status and source locators, a 25-line part inventory, eight inherited core groups, four additional unresolved equipment groups, surface geometry, nine recalculated conductive links, sixteen radiative relationships, ten unresolved physical connections, mode loads, temperature limits and twenty open issues. A blank input means unknown, not zero.

## Baseline to preserve

| Item | Working basis | Qualification |
|---|---|---|
| Mission | 20 April 2028 19:00 UTC to 5 May 2028 19:00 UTC | 360 h, or 1,296,000 s, of surface operations |
| Candidate site | 89.36727 N, 128.14213 E | Candidate aim point, not a confirmed landing location |
| Protected initial temperature | 20 degrees C | Preliminary initial condition; exterior nodes need their own basis |
| External-area input | 3.76 m2 | Preserve the accepted number; reconcile its meaning below |
| Two battery packs' thermal capacitance | 31.33 kJ/K | Preserve the accepted provisional pack-only input |
| Electrical battery energy | 5,420 Wh | VIPER reference electrical storage; separate from thermal capacitance |
| Electrical heaters | 0 W in the passive baseline | Earlier heater, PCM and switch proposals are separate branches |
| Terrain-shadow case | 4 May 2028, 09:00 to 19:00 UTC | Ten-hour imposed scenario, not a demonstrated site maximum |
| Reference rover | VIPER, 447 kg roving reference | Reference data do not define Peary component masses or dimensions |

Sources: PROJECT_STATE.md baseline table; requirements DOCX Sections 2, 5, 6 and 7; requirements presentation PDF pages 2, 7 and 11. Workbook source rows identify the numerical inputs used in the new calculations.

The battery limits depend on what the battery is doing:

| Battery condition | Working temperature band |
|---|---:|
| Charging | +10 to +35 degrees C |
| Discharging | 0 to +40 degrees C |
| Completely switched off | -30 to +50 degrees C, a preliminary pack survival assumption |

A battery feeding safe-mode equipment is discharging. Its lower limit remains 0 degrees C in the shadow case. Returning sunlight does not by itself permit charging below +10 degrees C.

The charge/discharge bands match the manufacturer-indexed [Saft VES16 datasheet](https://saft4u.saft.com/en/download_file/0161cebe-24b5-4e32-9a12-ca5c2a130d19/English). The manufacturer download returned a retrieval error during this session, so the included requirements document remains the local working source. These are reference-cell bands, not proof of a selected Peary pack's qualification.

The current protected-electronics band is -20 to +60 degrees C, provisionally. The VIPER AFPP draft lists different individual-unit bands, including IAU -25 to +57 degrees C. That reference difference is recorded for later component selection rather than silently substituted into the project requirements.

## Main conflicts and how they were handled

| Conflict | Finding and treatment |
|---|---|
| Meaning of 3.76 m2 | The preliminary model's Geometry MLI sheet uses it as the complete six-face area of a 1.0 x 0.8 x 0.6 m warm box. The handoff also calls it total rover external area. Both descriptions cannot cover the added radiator, arrays, wheels and chassis. The number is preserved; its scope remains an explicit open issue. |
| 22.78 m2 envelope | The environment workbook uses the VIPER 1.7 x 1.7 x 2.5 m envelope. That is a bounding-box calculation. It is not a replacement for the accepted 3.76 m2 input or a measured exposed rover area. |
| Battery heat storage | The two packs give 31,330 J/K. Adding half the copper straps and four screws gives another 72.232 J/K. The assembled screening group is therefore 31,402.232 J/K. Both are shown separately. The later 43,612 J/K cell-energy estimate is a different branch and is not adopted. |
| Avionics mass | IAU 8.3 kg + SEPIA 0.7 kg + IMU 0.75 kg = 9.75 kg. A table that also names RCE without adding mass is ambiguous. The later 3 kg RCE estimate is not silently adopted. RCE mass is blank until its inclusion in IAU is clarified. |
| Radiator | Files use 0.324, about 0.477 and 0.6 m2, with flat, canted and vertical arrangements. The geometry candidate is retained as four 0.15 m2 panels. Final orientation, placement, active sides and obstruction remain open. |
| Heat transport | The eight-node workbook uses always-connected copper straps. Other files describe loop heat pipes and passive valves. Their conductances are alternatives, not links to add together. No transport architecture was newly selected. |
| Support material | G10 plus stainless bolts and copper wires differs from Ultem/Ti alternatives. The new arithmetic follows the fully described G10 candidate, with its bypasses counted. |
| Panel heat capacity | Earlier sheets use cp = 940 J/(kg K); the detailed eight-node workbook uses 900 for the aluminum parts. The new part calculations use the latter consistently and keep it labeled as a constant-property assumption. |
| Heater claim | The Model Inputs & Sources workbook claims a 30 W heater design and PASS results. This conflicts with the passive-first instruction and uses different capacitances and interfaces. It is retained as historical contingency work, not an accepted baseline. |
| Thermal loads | Science mode is 50 W protected electronics + 30 W science + 20 W battery = 100 W. The 124 W screen adds 24 W mobility and requires credible simultaneous driving/science. The 30 W science load must not be added twice. |
| Reference mass | The 447 kg roving reference differs from the AFPP draft's 490 +/- 10 kg total mass. Mission phase and hardware revision matter. Neither is a target to reach by inventing extra warm-box mass. |
| MLI and coatings | Installed blanket eps* values, outer-cover optics and radiator coating optics vary across branches. They are different physical properties and remain separate inputs. |

The workbook's Open items sheet gives individual source cells, actions and relevant rubric pages for these conflicts.

## Geometry that can be calculated now

Use a body frame centered on the warm box: X along its 1.0 m length, Y along its 0.8 m width, and Z upward. This is a bookkeeping convention for the thermal geometry. It does not establish the rover's heading or height above terrain.

| Face | Area (m2) | Outward normal (X,Y,Z) | Center (m) |
|---|---:|---|---|
| Top | 0.80 | (0,0,+1) | (0,0,+0.30) |
| Bottom | 0.80 | (0,0,-1) | (0,0,-0.30) |
| +X | 0.48 | (+1,0,0) | (+0.50,0,0) |
| -X | 0.48 | (-1,0,0) | (-0.50,0,0) |
| +Y | 0.60 | (0,+1,0) | (0,+0.40,0) |
| -Y | 0.60 | (0,-1,0) | (0,-0.40,0) |
| Total | 3.76 | | |

Source: preliminary Geometry MLI!B4:B6 and rows 12:17. Areas and centers are recalculated. Normals have unit length. Under the inherited flat, unobstructed terrain assumption, top/bottom/side ground views are 0/1/0.5 respectively. Terrain slopes, rover self-view and radiator obstruction may change them.

The current radiator polygon formula is `(a+b)*height/2` for each of four panels. With a = b = 0.5 m and height = 0.3 m, each area is 0.15 m2. Equal parallel edges make this candidate a rectangle. These dimensions establish area, not a physical panel location.

The arrays retain 2.4 m2 of front collecting area, or 0.8 m2 each under an equal-area split. Their back surfaces also radiate and require separate surface treatment. The chassis's 2.0 m2 and wheels' 2.4 m2 are equivalent screening areas, not detailed shapes. An earlier four-wheel tread-area calculation gives only 1.2566 m2; tread area is not complete wheel surface area.

A separate radiator appendage does not cut a hole in the warm box. Subtract radiator area from a warm-box face only if the physical design actually replaces part of that face. Seams remain within blanket coverage. The 10 percent fabrication allowance gives 4.136 m2 of blanket material for mass estimation, not 4.136 m2 of exposed rover area.

## Masses and thermal capacitances

Thermal capacitance tells us how much heat is needed to change a part's temperature by one degree:

`C = mass * specific heat`

For example, `31.33 kg * 1000 J/(kg K) = 31,330 J/K`. That is thermal energy per degree. The battery's 5,420 Wh electrical storage is a different quantity.

| Group | Known mass (kg) | Known C (kJ/K) | Meaning |
|---|---:|---:|---|
| Battery packs alone | 31.330 | 31.330 | Accepted provisional input |
| Battery attached hardware | 0.184 | 0.072 | Half-straps and four screws, additional inventory |
| IAU + SEPIA + IMU | 9.750 | 8.775 | RCE unresolved; not a complete electronics inventory |
| Warm-box skins + core | 17.672 | 15.905 | At assumed cp = 900; no inserts or attached hardware yet |
| Warm box with rails and allocated hardware | 20.501 | 18.034 | Inherited eight-node inventory convention |
| Complete MLI blanket | 1.185 | 1.185 | Material inventory; outer-face mass distribution unresolved |
| Four radiator assemblies | 3.441 | 2.783 | Panels plus allocated strap and screw mass |
| Chassis and allocated hardware | 31.698 | 27.885 | Equivalent structure; not every mobility unit |
| Three arrays | 6.240 | 5.616 | Assembly mass/cp assumptions |
| Four wheels | 32.000 | 28.800 | Equivalent wheel mass/cp assumptions |

The known inventory subtotal is 136.330 kg and 124.479 kJ/K. It excludes the unresolved RCE and other unlisted equipment. Adding the historical assumed 3 kg RCE would reproduce the old 139.330 kg and 127.179 kJ/K subtotals. Neither subtotal is a complete rover BOM.

The panel mass calculation is transparent: skins `3.76*0.001*2700 = 10.152 kg`; core `3.76*2 = 7.520 kg`. Core thickness is still unknown. The other branch's 25 mm core and density 49.7 kg/m3 would imply only 1.2425 kg/m2, so it cannot describe the same 2 kg/m2 core without further explanation.

Fixed material properties are retained for screening, not validated over extreme cold. NIST provides temperature-dependent [6061-T6 data](https://trc.nist.gov/cryogenics/materials/6061%20Aluminum/6061_T6Aluminum_rev.htm) and separate normal/warp-direction [G10-CR data](https://trc.nist.gov/cryogenics/materials/G-10%20CR%20Fiberglass%20Epoxy/G10CRFiberglassEpoxy_rev.htm). These checks do not certify the selected laminate, alloy condition or assembly cp.

## Conductive interfaces

Conductance G tells us how easily heat crosses a connection. Heat flowing across it is:

`Q = G * (T_hot - T_cold)`

For each physical path, add its resistances in series. For several independent paths between the same nodes, add their conductances in parallel:

`G_total = N / [L/(k*A_bulk) + 1/(h1*A_contact1) + 1/(h2*A_contact2)]`

N is the number of identical paths, k the material conductivity, A the relevant cross-section or contact area, L the heat-flow length, and h the contact coefficient. Bulk area and clamp area are often different.

| ID | Path | Recalculated G (W/K) |
|---|---|---:|
| G01 | Battery to warm box, two copper straps | 1.247806 |
| G02 | Electronics to warm box, equivalent TIM and contacts | 4.500000 |
| G03 | Warm box to radiators, four copper straps | 4.088496 |
| G04 | Warm box to chassis, four G10 standoffs | 0.008327 |
| G05 | Warm box to chassis, stainless bolt bypasses | 0.017734 |
| G06 | Warm box to chassis, copper-wire bypass | 0.007700 |
| G07 | Chassis to wheels, equivalent axle/bearing paths | 0.110474 |
| G08 | Chassis to arrays, equivalent hinges | 0.585822 |
| G09 | Four wheels to ground | 0.002386 |
| Combined G04+G05+G06 | Three parallel warm-boundary routes | 0.033760 |

Source: preliminary Thermal links!B4:I12; corresponding Materials entries. All are geometry/contact screening candidates, not measured Peary conductances. The workbook keeps every bulk resistance and each contact resistance visible. Its contact selector explicitly distinguishes an ideal contact from a finite one. Missing contact data do not silently become zero resistance.

Worked battery-strap example: each strap has bulk area 0.000192 m2, length 0.10 m and k = 385 W/(m K). Its bulk resistance is 1.352814 K/W. Each end adds 0.125 K/W. Two such paths give `2/(1.352814+0.125+0.125) = 1.247806 W/K`.

At a steady 20 W battery heat flow through those straps alone, the battery-to-box difference would be about 16.0 K. At 50 W through the 4.5 W/K electronics connection, the difference would be 11.1 K. These are interface-drop illustrations, not predicted mission temperatures. A chosen 10 K electronics-interface budget would require at least 5 W/K including all series contacts and spreading. Per-box heat loads and limits are still needed to set the real budget.

## Radiation and insulation interfaces

The workbook separates two different steps:

1. Heat crosses the installed MLI from the warm wall to its outer cover using effective emittance eps*.
2. The outer cover absorbs sunlight and exchanges infrared radiation with terrain, space and any visible rover surfaces using its own optical properties.

The inherited seam calculation is `9.4 m * 0.02 m = 0.188 m2`. Weighting the assumed seam-free eps* = 0.02 and seam-region eps* = 0.15 over the 3.76 m2 coverage gives 0.0265. The radiative register provisionally smears that effective value across the six faces because a face-by-face seam layout is absent. This preserves the old approximation explicitly; it is not a newly verified blanket design.

For the wall-to-cover link:

`Q = eps_eff * sigma * A * (T_wall^4 - T_cover^4)`

The coefficient `K = eps_eff*sigma*A` has units W/K4. It must not be treated as a fixed W/K conductance. Temperatures in this equation must be in kelvin. The six cover temperatures should respond to their own illumination; the complete blanket mass must not automatically be assigned to one common outer temperature.

External cover/radiator coefficients are listed separately, but panel view factors and incident solar loads still need actual attitudes. The solar arrays, chassis, wheels and other exterior equipment need their corresponding surface balances too. General diffuse-gray enclosure exchange needs radiosity/view-factor treatment rather than treating nearby hardware as black deep space.

## Environment and operating cases

The actual included solar series has 361 samples across 360 hourly intervals. Solar elevation is 1.48226 to 2.13989 degrees; the Sun-vector squared length stays within about 1.3e-10 of one using the stored values. That is a numerical normalization check, not independent verification of the ephemeris.

Its normal solar irradiance is fixed at 1361 W/m2, giving horizontal direct flux 35.2056 to 50.8189 W/m2. The requirements also cite distance-adjusted 1333 to 1353 W/m2 values. Keep those series/bases distinct. The new register does not replace the project environment with a generic lunar day/night cycle.

All raw solar visibility samples are one. The separate Shadow Time History sheet has ten zero-visibility samples in the imposed May 4 window. Use the dated shadow definition to define ten one-hour intervals; do not mistake 361 sample points for 361 hours. Terrain shadow is separate from an Earth-caused lunar eclipse. The no-eclipse claim is preserved as a project source claim and was not independently reverified here.

The recent presentation uses a fixed 154.86 K shadow terrain assumption, whereas earlier geometry cases use 40 K or 18-50 K alternatives. None establishes the temperature of all terrain seen by the rover. Do not make ground infrared zero just because direct solar is zero.

Some workbook summaries and stored values need care. For example, Hourly Envromental Data!D5:E5 references its reflected-flux column while labeling the result solar elevation. The shadow sheet also contains suspicious stored values that need recalculation before use. Raw face powers use the 22.78 m2 envelope geometry and must be recalculated for the selected physical faces. This task did not repair the historical files or accept their stored temperature results.

The illustrative 24 h modes give 1,349 Wh of generated heat, averaging 56.208 W. That is not an electrical energy budget. Apply each mode's instantaneous heat to the appropriate physical nodes; allocate radio within its existing protected-electronics total, and place mobility losses where the actual motors/drivers are mounted.

## Information still required to finish the model

| Needed item | Minimum useful information |
|---|---|
| Avionics inventory | Whether RCE is included in IAU; dimensions, mass, heat and limits of each separate box |
| Battery packaging | Confirm each pack's dimensions and location, restraints, strap/clamp geometry, pack cp and charge/discharge loss basis |
| Warm-box construction | Core grade/thickness/density, directional conductivity, inserts, edge joints and heat-spreader paths |
| Interface evidence | Fastener count/material/root area and length; pad material/thickness; contact footprint, preload and reasonable low/high h bounds |
| Radiator design | Architecture, panel area/active sides, centers/normals, coating, backside insulation and source-to-panel routing |
| MLI installation | Face coverage, seam positions, penetrations and which leakage is already included in installed eps* |
| Exterior equipment | Selected science instruments, antenna/mast, sampling system, motors/drivers; inventory and every warm-boundary crossing |
| Mission timeline | Mode order and charge state over 360 h, rover attitude, terrain shadow mask, and terrain temperatures seen by each face |

The handwritten PDF text suggests assumed battery dimensions of 0.30 x 0.20 x 0.15 m each. OCR is visibly imperfect. Those numbers were recorded as a lead, not promoted into verified geometry. The new Geometry table has blank fields for pack and avionics dimensions, locations, mount areas and path lengths so the team can enter the actual design.

## Course guideline check

The included term-project guideline requires a defensible thermal architecture and model, not just temperature output. Pages 11-12 require heat sources, sinks and paths. Pages 14-19 require justified nodes, capacitances, conduction/contact resistance, radiation, material properties, heat loads and traceable inputs. Pages 20-21 require energy-balance and first-principles verification.

This package advances those items by supplying a common register and checked arithmetic. The unresolved geometry, unit properties, interface evidence and external hardware keep those sections open. No rubric score or full compliance is claimed.

Before accepting a simulation, require a common node/edge map, a complete or explicitly bounded inventory, credible hot/cold/state cases, justified initial conditions, and conservation of energy. Internal heat exchanged between two nodes must enter one with exactly the opposite sign to the other. For a transient, compare generated plus absorbed minus rejected energy with the change in stored internal energy. Check time-step/tolerance sensitivity and report excursions and duration against the applicable battery state.

## How to continue from these files

Start with the RCE/IAU inclusion decision and the copper-versus-LHP architecture decision. They affect the inventory and interface network directly. Keep both architectures as candidates while that remains unresolved. Do not add their conductances together.

Then fill the component/mount geometry fields in Geometry, update the corresponding source records and part masses, and close the unresolved connections in Interfaces. Select realistic contact/property bounds and check the source-to-box and box-to-radiator temperature-drop budgets. Refine separate box, radiator, wheel or solar-array states where unequal heating or resistance makes a shared temperature inaccurate.

The workbook's input cells are a local working snapshot, not live links to Drive or the original workbooks. Enter justified revised values with updated source/status notes. An input change can invalidate an older status or selected architecture; update those descriptive fields as part of the engineering review. Do not regard a recalculated subtotal as proof that every part has been included.

After those choices are consistent, run the heater-free 360 h mission sequence and full ten-hour shadow entry/exit case. A heater or PCM trade can follow if a named requirement fails. Keep the chosen 31.33 kJ/K battery-pack baseline visible throughout that process.

## Checks performed on the new work

All nine conductances were independently recomputed and compared with the workbook. The six-face area, battery pack capacitance, known mass subtotal, MLI effective emittance and daily heat total were checked. Lowering a strap contact coefficient reduced its calculated conductance; blanking it produced an explicit missing-input result. The original formula was then restored. The final spreadsheet formula scan found no Excel error values.

Every worksheet was visually reviewed in rendered previews. The XLSX is a new local workbook. Recalculation and rendering used the bundled spreadsheet engine; no native Microsoft Excel application check or temperature simulation was performed.

SHA-256 hashes of all original package files were recorded before analysis and checked again afterward. The originals remain byte-for-byte unchanged. Support extracts, snapshots, calculations and checks are kept alongside these new deliverables for traceability.
