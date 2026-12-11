import fs from "node:fs/promises";
import { createRequire } from "node:module";
import { pathToFileURL, fileURLToPath } from "node:url";

const resolvePackage = createRequire("C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1116-1220-0_26.1116.1220.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/@oai/artifact-tool/package.json");
const { FileBlob, SpreadsheetFile } = await import(pathToFileURL(resolvePackage.resolve("@oai/artifact-tool")).href);
const input = fileURLToPath(new URL("../../2026-11-17_rover_thermal_layout_v02/_work/ROVER_GEOMETRY_original.xlsx", import.meta.url));
const result = fileURLToPath(new URL("../ROVER_GEOMETRY_Peary_2028_v03.xlsx", import.meta.url));
const workbook = await SpreadsheetFile.importXlsx(await FileBlob.load(input));
const geo = "'8. Rover Geometry & Nodes'";
const colors = { title:"#162E42", section:"#284D63", text:"#172D3D", soft:"#E9F1F4", alternate:"#F4F7F9", white:"#FFFFFF", formula:"#005646", input:"#1A54A2", caution:"#FFF1D7" };

function tab(name, widths, lastRow) {
  const sheet = workbook.worksheets.add(name);
  sheet.showGridLines = false;
  const last = String.fromCharCode(64 + widths.length);
  const body = sheet.getRange(`A1:${last}${lastRow}`);
  body.format.font = { name:"Aptos", size:11, color:colors.text };
  body.format.verticalAlignment = "center";
  body.format.wrapText = true;
  body.format.rowHeightPx = 31;
  for (const [idx, width] of widths.entries()) {
    const col = String.fromCharCode(65 + idx);
    sheet.getRange(`${col}1:${col}${lastRow}`).format.columnWidthPx = width;
  }
  return sheet;
}

function line(sheet, row, end, value, kind) {
  const range = sheet.getRange(`A${row}:${end}${row}`);
  range.merge();
  sheet.getRange(`A${row}`).values = [[value]];
  if (kind === "title" || kind === "section") {
    range.format.fill = colors[kind];
    range.format.font = { name:"Aptos", bold:true, size:kind === "title" ? 19 : 11, color:colors.white };
    range.format.rowHeightPx = kind === "title" ? 42 : 27;
  } else {
    range.format.fill = kind === "caution" ? colors.caution : colors.soft;
    range.format.rowHeightPx = kind === "caution" ? 36 : 28;
  }
}

function table(sheet, top, headers, rows, rowHeight) {
  const end = String.fromCharCode(64 + headers.length);
  const header = sheet.getRange(`A${top}:${end}${top}`);
  header.values = [headers];
  header.format.fill = colors.soft;
  header.format.font = { name:"Aptos", bold:true, size:10, color:colors.title };
  header.format.rowHeightPx = 32;
  rows.forEach((row, index) => {
    const r = top + index + 1;
    const band = sheet.getRange(`A${r}:${end}${r}`);
    if (index % 2 === 1) band.format.fill = colors.alternate;
    band.format.rowHeightPx = rowHeight;
    band.values = [row.map(value => typeof value === "string" && value.startsWith("=") ? null : value)];
    row.forEach((value, col) => {
      const cell = sheet.getCell(r-1, col);
      if (typeof value === "string" && value.startsWith("=")) {
        cell.formulas = [[value]];
        cell.format.font.color = colors.formula;
      } else if (typeof value === "number") {
        cell.format.font.color = colors.input;
      }
    });
  });
}

const place = tab("9. CAD Placement",[62,218,75,75,75,75,75,75,413],40);
line(place,1,"I","Peary 2028 | CAD placement","title");
line(place,2,"I","Warm-box center is (0, 0, 0). +X forward toward drill, +Y rover-left, +Z up. All coordinates and dimensions below are in mm.");
line(place,4,"I","Component envelopes","section");
table(place,5,["Node","CAD part / group","X","Y","Z","X size","Y size","Z size","Placement and basis"],[
  ["W","Warm-box assembly",0,0,0,`=${geo}!B7*1000`,`=${geo}!C7*1000`,`=${geo}!D7*1000`,"CAD exterior v0.1. Split roof and right wall for inspection."],
  ["W","Clear cavity",0,0,0,"=F6-2*F20","=G6-2*F20","=H6-2*F20","Rectangular cavity inside the wall proxy."],
  ["E","Protected electronics box",180,0,156,420,350,160,"One envelope and one node for all protected electronics. Package dimensions assumed."],
  ["B","B1 right battery pack",-190,-145,-187,300,200,150,"Aft floor, above B1 baseplate. Envelope from handwritten dimensions lead."],
  ["B","B2 left battery pack",-190,145,-187,300,200,150,"Same envelope and thermal state as B1."],
  ["B–W","Two CCHP/baseplate carriers",-190,"±145",-271,300,200,18,"One below each pack. Full footprint is a CAD envelope."],
  ["E–W","Two PGS/TIM clamp carriers","110, 250",0,258,56,100,44,"Above the electronics box, attached to the roof underside."],
  ["W–R","Four evaporator carriers","±260","±170",272,75,70,16,"Contact the roof underside. Ø16 riser through each Ø22 roof bore and Ø20 support bore."],
  ["C","Chassis frame + cold deck",0,0,-383.95,900,740,87.9,"Deck and frame below the warm floor. Dimensions exclude wheels and suspension."],
  ["W–C","Four isolators","±350","±350",-320,20,20,40,"Outside warm box, between warm floor and cold chassis. Ø6 bolt bore in each."],
  ["T / C","Four wheel hubs","±380","±620",-550,500,200,500,"4 wheels, Ø500 × 200. Wheel-ground interface is lumped into C."],
  ["A","Left and right array panels",0,"±418",-100,1000,12,800,"Two side faces. Each bracket reaches the chassis under the warm box."],
  ["A","Aft array panel",-520,0,-200,12,800,1000,"Rear face. Chassis bracket at y=200, z=−385 mm."],
  ["M","MLI display skin",0,0,0,"=F6+2","=G6+2","=H6+2","1 mm display thickness. The warm-box area is 3.76 m² before penetrations."],
  ["W","Warm-box wall proxy",null,null,null,20,null,null,"Uniform wall thickness for packaging. Actual honeycomb construction is open."]
],39);
place.getRange("C6:H20").setNumberFormat("0.##");
line(place,22,"I","Radiator active faces","section");
table(place,23,["ID","CAD part","X","Y","Z","X face","Y face","Tilt (°)","Active-side normal and basis"],[
  ["R1","Aft starboard",-260,-170,365,500,300,15,"(0, −sin tilt, cos tilt)"],
  ["R2","Aft port",-260,170,365,500,300,15,"(0, +sin tilt, cos tilt)"],
  ["R3","Forward starboard",260,-170,365,500,300,15,"(0, −sin tilt, cos tilt)"],
  ["R4","Forward port",260,170,365,500,300,15,"(0, +sin tilt, cos tilt)"]
],29);
line(place,29,"I","Placement checks at nominal CAD dimensions","section");
table(place,30,["Group","Check","Result","Unit",null,null,null,null,"Interpretation"],[
  ["B","Battery side-to-side gap","=D10-D9-(G9+G10)/2","mm",null,null,null,null,"Allows separation between the two pack envelopes."],
  ["E","Box to inner roof gap","=H7/2-(E8+H8/2)","mm",null,null,null,null,"Occupied locally by both E–W clamp carriers."],
  ["E/R","Box to evap. carrier gap","=(E13-H13/2)-(E8+H8/2)","mm",null,null,null,null,"Vertical clearance where electronics and forward evaporator footprints overlap."],
  ["W/C","Warm floor to chassis top","=-H6/2-(E14+H14/2)","mm",null,null,null,null,"Four isolators span this warm-to-cold gap."],
  ["R","Total active front area","=SUMPRODUCT(F24:F27,G24:G27)/1000000","m²",null,null,null,null,"Four separate radiator plates. 0.324 m² in the reference envelope is an older basis."],
  ["R","Ground view at 15°","=(1-COS(RADIANS(H24)))/2","–",null,null,null,null,"Unobstructed flat terrain. Rover structure and local terrain can change the view."],
  ["R","Space view at 15°","=1-C36","–",null,null,null,null,"Complement for unobstructed flat terrain."],
  ["W","Gross warm-box area","=2*(F6*G6+F6*H6+G6*H6)/1000000","m²",null,null,null,null,"Roof radiator faces are additional area. Penetrations and MLI seams need closure."]
],37);
place.getRange("C31:C34").setNumberFormat("0.##");
place.getRange("C35:C38").setNumberFormat("0.0000");
line(place,40,"I","PCM and heater remain optional. The floor forward of the batteries is available for packaging trades. Fasteners, harness clearances and thermal qualification are open.","caution");

const net = tab("10. Thermal Network",[66,78,310,91,95,96,394],38);
line(net,1,"G","Peary 2028 | Thermal network","title");
line(net,2,"G","Geometry-sheet CCHP / PGS / LHP candidate. Use CAD part names and the placement tab to locate each physical path.");
line(net,4,"G","Six core thermal states","section");
table(net,5,["Node","CAD tag","Lumped hardware","Mass (kg)","C (J/K)","Heat (W)¹","Inventory basis / qualification"],[
  ["B","B1 + B2","Two batteries, one shared temperature",`=${geo}!C16`,`=${geo}!E16`,`=${geo}!F16`,"Pack-only heat capacity. Baseplate mass and contacts need allocation."],
  ["E","E","One protected electronics enclosure",`=${geo}!C17`,`=${geo}!E17`,`=${geo}!F17`,"Includes packaged IAU, SEPIA, IMU, RCE and protected electronics. RCE mass allocation remains open."],
  ["W","W","Warm shell, floor, removable roof and side panel",`=${geo}!C18`,`=${geo}!E18`,`=${geo}!F18`,"One W state assumes adequate panel spreading."],
  ["R","R1–R4","Four roof radiator faces",`=${geo}!C19`,`=${geo}!E19`,`=${geo}!F19`,"Legacy radiator mass basis. Reconcile with the placed 0.60 m² and split R states if loading differs significantly."],
  ["C","C / T","Cold frame, deck, suspension and wheels",`=${geo}!C20`,`=${geo}!E20`,`=${geo}!F20`,"The source mass covers frame and deck. Wheel and mount masses need reconciliation."],
  ["A","A","Three exterior arrays",`=${geo}!C21`,`=${geo}!E21`,`=${geo}!F21`,"Solar absorption, electric export and external radiation are boundary terms."],
  ["Total",null,"Six core states only","=SUM(D6:D11)","=SUM(E6:E11)","=SUM(F6:F11)","¹ Nominal traverse allocation from source geometry. Use mode-specific requirements for other cases."]
],44);
net.getRange("D6:D12").setNumberFormat("0.00");
net.getRange("E6:E12").setNumberFormat("#,##0.0");
line(net,14,"G","Conductive and transport edges","section");
table(net,15,["From","To","Route in the CAD","Branches","G total (W/K)","R equiv. (K/W)","Screening inputs and open hardware data"],[
  ["B","W","Two CCHP/baseplate carriers to warm floor",2,`=${geo}!D27`,"=1/E16","Whole B–W connection. Confirm contacts and CCHP operating envelope."],
  ["E","W","Two PGS/TIM carriers from box top to warm roof",2,`=${geo}!D28`,"=1/E17","Whole E–W connection. Confirm strap layup, TIM and clamp preload."],
  ["W","R","Four evaporators under roof, LHP risers to radiator backs",4,`=${geo}!D29`,"=1/E18","20 W/K is system-level. Each riser is a routing envelope. LHP hardware and operating limits are open."],
  ["W","C","Four isolators at warm/cold boundary",4,`=${geo}!D30`,"=1/E19","Total assumed. Resolve isolators, bolt/harness bypass and joint resistances."],
  ["C","Ground","Suspension, hubs and four wheel-ground contacts",4,`=${geo}!D31`,"=1/E20","Equivalent link with C and wheels lumped. Resolve regolith and footprint."],
  ["C","A","Three chassis-mounted array brackets",3,`=${geo}!D32`,"=1/E21","Total assumed. Brackets are static envelopes for interface geometry."]
],43);
net.getRange("E16:E21").setNumberFormat("0.00");
net.getRange("F16:F21").setNumberFormat("0.000");
line(net,23,"G","Blanket and environment connections","section");
table(net,24,["From","To","Exchange","Branches",null,null,"Model interpretation"],[
  ["W","M","Installed MLI effective exchange",6,null,null,"One outer face temperature per exposure if resolving the blanket. Effective emittance includes the modeled blanket leakage."],
  ["M","Space / terrain","Long-wave radiation; solar and albedo absorbed",6,null,null,"Allocate each cover’s view among visible rover surfaces, space and terrain. Include the array back in the view-factor sum for each facing cover."],
  ["R","Space / terrain","Radiator front-face thermal radiation",4,null,null,"Evaluate each tilted normal and obstruction; include absorbed sunlight, albedo and terrain IR."],
  ["C, A","Space / terrain","Exterior radiation and absorbed environment",null,null,null,"Array balance also subtracts exported electrical power."],
  ["W","Mast / drill","External assemblies remain in the CAD",null,null,null,"Thermal links and masses remain open. Allocate their own heat paths if they are included in the solver."],
  ["M","A","Long-wave radiation across the gap to each array back",3,null,null,"Port, starboard and aft MLI covers. Use reciprocal view factors and the optical properties of both exposed surfaces. See tab 11."]
],43);
line(net,31,"G","Node balance convention","section");
line(net,32,"G","For each link use Qᵢⱼ = Gᵢⱼ(Tᵢ − Tⱼ). Subtract Qᵢⱼ at the sending node and add it at the receiving node. Use kelvin in radiative terms.");
line(net,33,"G","E and B exchange heat through W. Include C–A in both balances and C–ground once. Apply the W–R conductance once to the four-branch group.");
line(net,34,"G","Apply equal and opposite heat flows to the cover and array for each radiation pair. See tab 11.");
line(net,35,"G","Source geometry workbook §§6 and 8, thermal assembly CAD v0.2, node geometry audit §Conductance_Audit. The copper-strap register describes a separate candidate.");
line(net,36,"G","Capacitances here follow the source BOM values in §8 where the rounded §6 narrative differs. PCM appears in the old BOM subtotal and is excluded here.","caution");
line(net,37,"G","Conductance and mass inputs are screening values. RCE mass, LHP performance, blanket penetrations and enclosure temperature uniformity remain open.","caution");


const rad = tab("11. Array Radiation",[133,80,107,107,104,111,100,100,215],22);
line(rad,1,"I","Peary 2028 | Array-to-blanket radiation","title");
line(rad,2,"I","Screening view factors from CAD v0.2. The inward panel backs face the exterior MLI cover.");
line(rad,4,"I","Three facing pairs","section");
const cad = "'9. CAD Placement'";
const side = [11,`=${cad}!F6*${cad}!H6/1000000`,`=${cad}!F17*${cad}!H17/1000000`];
const rear = [13,`=${cad}!G6*${cad}!H6/1000000`,`=${cad}!G18*${cad}!H18/1000000`];
table(rad,5,["Facing pair","Gap (mm)","Cover area (m²)","Back area (m²)","Overlap (m²)","Area × F (m²)","F cover → back","F back → cover","Basis"],[
  ["Port (+Y)",...side,"=C6",0.588088868197,"=F6/C6","=F6/D6","Back extends 200 mm below warm-box floor."],
  ["Starboard (−Y)",...side,"=C7",0.588088868197,"=F7/C7","=F7/D7","Same nominal geometry as port."],
  ["Aft (−X)",...rear,"=C8",0.467329907120,"=F8/C8","=F8/D8","Back extends 400 mm below warm-box floor."]
],43);
rad.getRange("C6:H8").setNumberFormat("0.000");
line(rad,10,"I","How to use the radiative link","section");
line(rad,11,"I","Model W ↔ M with installed MLI effective emittance. For M ↔ A use the exterior MLI cover and array-back infrared emittances.");
line(rad,12,"I","Use the same array temperature for both faces if A is lumped. Assign front and back their own radiation properties and views.");
line(rad,13,"I","For diffuse-gray surfaces, Q(cover → back) = (area × F) × (J_cover − J_back). J is radiosity in W/m². Use kelvin for emission.");
line(rad,14,"I","Add Q to the array and subtract it from the cover. The shared area × F enforces reciprocity in both directions.");
line(rad,15,"I","Close each surface’s view-factor sum to 1 across all visible rover surfaces, space and terrain. Account for the array blocking the cover’s view.");
line(rad,17,"I","Screening geometry","section");
line(rad,18,"I","Parallel rectangular faces use the nominal gross wall dimensions and array back dimensions. Their top edges are aligned.");
line(rad,19,"I","Area × F comes from integrating the diffuse geometric kernel over each pair. Two numerical integrations agreed.");
line(rad,20,"I","The estimate omits mounts, cutouts, blanket edge thickness and other occlusion. Recompute the factors when geometry changes.","caution");
line(rad,21,"I","Sources include thermal assembly CAD v0.2, the CAD Placement tab and ME4550 Week 4 on view-factor reciprocity.");

const output = await SpreadsheetFile.exportXlsx(workbook);
await output.save(result);
const preview = await workbook.render({sheetName:rad.name,range:"A1:I21",scale:1,format:"png"});
await fs.writeFile(new URL("array_radiation_sheet.png",import.meta.url),new Uint8Array(await preview.arrayBuffer()));
