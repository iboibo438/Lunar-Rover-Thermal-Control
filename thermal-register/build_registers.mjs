import fs from 'node:fs/promises';
import path from 'node:path';
import { Workbook, SpreadsheetFile } from '@oai/artifact-tool';

const out=path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/,'$1'));
const data=JSON.parse(await fs.readFile(path.join(out,'register_data.json'),'utf8'));
const wb=Workbook.create();
const names=['Overview','Nodes','Parts','Geometry','Interfaces','Loads and limits','Open items','Source inputs'];
const sheets=Object.fromEntries(names.map(n=>[n,wb.worksheets.add(n)]));
const lastCol=n=>{let s='';while(n){n--;s=String.fromCharCode(65+n%26)+s;n=Math.floor(n/26);}return s;};
function write(sheet,row,rows){
  const n=Math.max(...rows.map(r=>r.length));
  sheet.getRange(`A${row}:${lastCol(n)}${row+rows.length-1}`).values=rows.map(r=>Array.from({length:n},(_,i)=>typeof r[i]==='string'&&r[i].startsWith('=')?null:(r[i]??null)));
  rows.forEach((r,i)=>r.forEach((v,j)=>{if(typeof v==='string'&&v.startsWith('='))sheet.getCell(row+i-1,j).formulas=[[v]];}));
}
function table(name,title,headers,rows,widths){
  const sh=sheets[name];const end=4+rows.length;
  sh.showGridLines=false;
  sh.getRange(`A1:${lastCol(headers.length)}${end}`).format.font={name:'Arial',size:11,color:'#182B3A'};
  sh.getRange(`A1:${lastCol(headers.length)}${end}`).format.verticalAlignment='center';
  sh.getRange('A2').values=[[title]];sh.getRange('A2').format.font={name:'Arial',size:16,bold:true,color:'#182B3A'};
  sh.getRange('A2').format.rowHeight=28;
  write(sh,4,[headers]);write(sh,5,rows);
  const head=sh.getRange(`A4:${lastCol(headers.length)}4`);
  head.format={fill:'#28475E',font:{name:'Arial',size:11,bold:true,color:'#FFFFFF'},wrapText:true,horizontalAlignment:'center',rowHeight:42};
  sh.getRange(`A5:${lastCol(headers.length)}${end}`).format.rowHeight=34;
  sh.getRange(`A5:${lastCol(headers.length)}${end}`).format.wrapText=true;
  sh.getRange(`A5:${lastCol(headers.length)}${end}`).setNumberFormat('0.000');
  widths.forEach((w,i)=>sh.getRange(`${lastCol(i+1)}1:${lastCol(i+1)}${end}`).format.columnWidth=w);
  for(let r=5;r<=end;r++)if(r%2===0)sh.getRange(`A${r}:${lastCol(headers.length)}${r}`).format.fill='#F1F5F8';
  sh.freezePanes.freezeRows(4);sh.freezePanes.freezeColumns(name==='Source inputs'?2:1);
  return sh;
}
table('Source inputs','Traceable source inputs', ['Input ID','Input','Value','Units','Evidence status','Source file','Sheet or section','Cell or locator','Qualification'],data.sources,[10,40,18,17,32,64,34,30,65]);
sheets['Source inputs'].getRange(`A5:I${4+data.sources.length}`).format.rowHeight=58;
sheets['Source inputs'].getRange(`C5:C${4+data.sources.length}`).format.fill='#FFF5D6';
data.sources.forEach((r,i)=>{if(typeof r[2]==='number'&&r[2]!==0&&Math.abs(r[2])<0.001)sheets['Source inputs'].getRange(`C${i+5}`).setNumberFormat('0.000E+00');});
table('Parts','Part inventory and heat storage',['Part ID','State','Part','Quantity','Unit mass (kg)','cp (J/kg K)','Total mass (kg)','C (J/K)','Status','Original source','Qualification'],data.parts,[10,10,35,12,18,18,20,20,33,65,70]);
sheets.Parts.getRange('A5:K29').format.rowHeight=64;
sheets.Parts.getRange('E11').format.fill='#FFF5D6';
sheets.Parts.getRange('G5:H29').conditionalFormats.add('containsText',{text:'Missing',format:{fill:'#FCE3DD',font:{color:'#9C2F20'}}});
table('Geometry','Surface geometry in warm-box body coordinates',['Surface ID','State','Edge 1 (m)','Edge 2 (m)','Area (m2)','nx','ny','nz','Center x (m)','Center y (m)','Center z (m)','F ground','F space','Bare area (m2)','MLI area (m2)','View-weighted area (m2)','Normal length','Area meaning','Status','Original source','Qualification'],data.geometry,[19,10,14,14,17,11,11,11,17,17,17,13,13,18,18,22,17,43,36,64,70]);
sheets.Geometry.getRange('A5:U23').format.rowHeight=66;
sheets.Geometry.getRange('F11:N23').format.fill='#FFF5D6';
sheets.Geometry.getRange('F5:Q10').setNumberFormat('0.000');
write(sheets.Geometry,22,[['Component','Group','Length (m)','Width (m)','Height (m)','Center x (m)','Center y (m)','Center z (m)','Mount area (m2)','Path length (m)','Status / source required']]);
write(sheets.Geometry,23,['B1','B2','IAU','SEPIA','IMU','RCE','SCI','RADIO'].map(id=>[id,id.startsWith('B')?'B':(['IAU','SEPIA','IMU','RCE'].includes(id)?'E':id),null,null,null,null,null,null,null,null,'Missing verified dimensions and mount geometry']));
sheets.Geometry.getRange('A22:K22').format={fill:'#28475E',font:{name:'Arial',size:11,bold:true,color:'#FFFFFF'},wrapText:true,rowHeight:48};
sheets.Geometry.getRange('A23:K30').format={font:{name:'Arial',size:11},wrapText:true,rowHeight:58,verticalAlignment:'center'};
sheets.Geometry.getRange('C23:J30').format.fill='#FFF5D6';
table('Interfaces','Conductance calculations for the copper-strap candidate',['Link ID','From','To','Parallel count','G (W/K)','Bulk R each (K/W)','Contact 1 R (K/W)','Contact 2 R (K/W)','Physical route','Ideal bulk G (W/K)','Status','Missing evidence'],data.interfaces,[12,12,12,15,18,20,20,20,38,22,35,67]);
const ish=sheets.Interfaces;
ish.getRange('E5:H13').setNumberFormat('0.000000');
write(ish,16,[['Parallel warm-box/chassis paths','', '', '', '=SUM(E8:E10)',null,null,null,'G04 + G05 + G06. These bypasses coexist in this candidate.']]);
ish.getRange('A16:L16').format.font={name:'Arial',size:11,bold:true};
ish.getRange('A16:L16').format.rowHeight=32;
write(ish,19,[['Resistance rules: add bulk and contacts in series; add independent paths in parallel.']]);
write(ish,20,[['Ideal contact is an explicit screening assumption. A missing h never means a good contact.']]);
write(ish,22,[['Link ID','k (W/m K)','Bulk A each (m2)','Bulk L each (m)','Contact 1 type','h1 (W/m2 K)','Contact A1 (m2)','Contact 2 type','h2 (W/m2 K)','Contact A2 (m2)','Original source','Qualification']]);
write(ish,23,data.hardware);
ish.getRange('A22:L22').format={fill:'#28475E',font:{name:'Arial',size:11,bold:true,color:'#FFFFFF'},wrapText:true,rowHeight:46,horizontalAlignment:'center'};
ish.getRange('A23:L31').format={font:{name:'Arial',size:11},rowHeight:70,verticalAlignment:'center',wrapText:true};
ish.getRange('B23:D31').setNumberFormat('0.000000');ish.getRange('F23:J31').setNumberFormat('0.000000');
for(const col of ['E','H'])ish.getRange(`${col}23:${col}31`).dataValidation={rule:{type:'list',values:['Finite','Ideal']}};
ish.getRange('E23:E31').format.fill='#FFF5D6';ish.getRange('H23:H31').format.fill='#FFF5D6';
write(ish,34,[['Seam m2',data.blanket.seamArea],['eps*',data.blanket.epsEff]]);
ish.getRange('I34').values=[['Seam-affected blanket area (m2)']];ish.getRange('I35').values=[['Installed blanket effective emittance']];
ish.getRange('A34:B35').format.font={name:'Arial',size:11,bold:true};ish.getRange('A34:B35').format.rowHeight=30;
write(ish,37,[['Radiative link','From','To','Area (m2)','K (W/K4)','Coefficient eps','Physical path','How to use','Qualification']]);
write(ish,38,data.radiation);
ish.getRange('A37:L37').format={fill:'#28475E',font:{name:'Arial',size:11,bold:true,color:'#FFFFFF'},wrapText:true,rowHeight:44};
ish.getRange('A38:L53').format={font:{name:'Arial',size:11},wrapText:true,rowHeight:84,verticalAlignment:'center'};
ish.getRange('D38:D53').setNumberFormat('0.000');ish.getRange('E38:E53').setNumberFormat('0.000E+00');ish.getRange('F38:F53').setNumberFormat('0.0000');
write(ish,55,[['Q outward = K*(T_from^4 - T_to^4). Use kelvin. K becomes G only after temperature-dependent linearization.']]);
write(ish,56,[['For an external face: Qout = eps*sigma*A*Fspace*(T^4-Tspace^4) + eps*A*Fground*(sigma*T^4-Jground). Add rover views where present.']]);
write(ish,57,[['Seam area remains part of MLI coverage. Fabrication overlap area is for blanket mass and adds no exposed surface area.']]);
write(ish,60,[['Unresolved link','From','To','Count','G (W/K)','Geometry needed','Contact needed','Purpose or condition']]);
const openEdges=[['U01','B','W',null,null,'Battery restraints and base contact','Pad/fastener area and preload','Additional parallel routes only if physically present.'],['U02','Avionics','W',null,null,'Individual flanges and pad thickness','Per-box contacts','Replace E-W if individual box temperatures differ.'],['U03','SCI','W',null,null,'Payload heads and mounts','Mount or selected pipe interfaces','30 W alone does not define a heat path.'],['U04','RADIO','W',null,null,'Radio flange and RF harness','Mount and harness endpoints','Radio heat is inside the communication total.'],['U05','MAST','C/W',null,null,'Mast tube, hinge and wires','Joints and cable anchoring','Warm boundary crossing.'],['U06','DRILL','C/W',null,null,'Mechanism mount and wires','Joints and terrain contact','Stowed, deployed and drilling states.'],['U07','MOB','C/T/W',null,null,'Motor, gearbox and driver locations','Bearings and mounts','Assign traverse heat to actual units.'],['U08','W','Spreader',null,null,'Skins, core, inserts and path length','Panel joints','Gradient check before using one W state.'],['U09','W','Exterior',null,null,'Blanket penetrations and grounding','Uncounted attachments','Avoid counting leakage in both eps* and an extra edge.'],['U10','W','R via LHP',null,null,'Evaporator, condenser, lines, valve','End interfaces and spreading','Alternative; need G_on/off, Qmax and startup/restart.']];
write(ish,61,openEdges);
ish.getRange('A60:L60').format={fill:'#28475E',font:{name:'Arial',size:11,bold:true,color:'#FFFFFF'},wrapText:true,rowHeight:42};
ish.getRange('A61:L70').format={font:{name:'Arial',size:11},wrapText:true,rowHeight:94,verticalAlignment:'center'};
ish.getRange('D61:G70').format.fill='#FFF5D6';
ish.getRange('A1:A70').format.columnWidth=16;
table('Nodes','Core states with unresolved hardware kept visible',['State ID','Thermal group','Component mass (kg)','Attached mass (kg)','Known assembly mass (kg)','Component C (J/K)','Attached C (J/K)','Known assembly C (J/K)','Effective cp (J/kg K)','Status','What remains'],data.nodes,[12,39,22,21,24,22,22,24,24,43,83]);
sheets.Nodes.getRange('A5:K16').format.rowHeight=74;
sheets.Nodes.getRange('C5:I12').setNumberFormat('0.000');
sheets.Nodes.getRange('C6').formulas=[["=SUM('Parts'!G8:G11)"]];
sheets.Nodes.getRange('F6').formulas=[["=SUM('Parts'!H8:H11)"]];
sheets.Nodes.getRange('J6').formulas=[["=IF(ISNUMBER('Parts'!G11),\"RCE mass assigned; verify overlap and mounts\",\"Known subtotal; RCE unresolved\")"]];
sheets.Nodes.getRange('J5:K16').conditionalFormats.add('containsText',{text:'unresolved',format:{fill:'#FFF0CD',font:{color:'#845800'}}});
const load=table('Loads and limits','Heat loads and state-specific temperature limits',['Mode','Protected E (W)','Science SCI (W)','Battery B (W)','Mobility MOB (W)','Total heat (W)','Hours per day','Thermal energy (Wh)','Allocation rule'],data.modes,[27,21,21,21,23,22,21,24,100]);
load.getRange('A5:I10').format.rowHeight=56;
write(load,12,[['Daily scheduled heat (Wh)',null,null,null,null,null,null,'=SUM(H5:H9)'],['Daily hours',null,null,null,null,null,'=SUM(G5:G9)'],['Average scheduled heat (W)',null,null,null,null,'=H12/G13']]);
load.getRange('A12:I14').format.font={name:'Arial',size:11,bold:true};
write(load,17,[['State','Condition','Lower (deg C)','Upper (deg C)','Basis','Source','Qualification']]);
write(load,18,data.limits);
load.getRange('A17:I17').format={fill:'#28475E',font:{name:'Arial',size:11,bold:true,color:'#FFFFFF'},wrapText:true,rowHeight:42};
load.getRange('A18:I23').format={font:{name:'Arial',size:11},wrapText:true,rowHeight:78,verticalAlignment:'center'};
write(load,25,[['Cold margin = predicted minimum - lower limit. Hot margin = upper limit - predicted maximum. Use temperature differences in K.']]);
table('Open items','Conflicts and information needed before simulation',['Issue ID','Topic','Conflicting inputs','Working treatment','Information or action needed','Status','Source locator','Course guideline'],data.issues,[12,30,71,79,91,14,100,27]);
sheets['Open items'].getRange('A5:H24').format.rowHeight=92;
const overviewRows=[
['Mission duration',360,'h','20 Apr 2028 19:00 to 5 May 2028 19:00 UTC'],
['Accepted area input','='+data.acceptedArearef,'m2','Value preserved; whole-rover versus warm-box meaning is open.'],
['Combined battery packs C','='+data.acceptedCref+'/1000','kJ/K','Accepted provisional pack-only input.'],
['Six-face warm-box area',"=SUM('Geometry'!E5:E10)",'m2','1.0 x 0.8 x 0.6 m screening box.'],
['Known inventory subtotal',"=SUM('Parts'!G5:G29)",'kg','Excludes unresolved RCE and other unlisted hardware.'],
['Old 8-node modeled mass',data.stats.source_legacy_total_mass_kg,'kg','Historical subtotal includes an assumed 3 kg RCE.'],
['Scheduled average heat',"='Loads and limits'!F14",'W','Illustrative daily schedule, not electrical power.'],
['Box-to-chassis candidate G',"=SUM('Interfaces'!E8:E10)",'W/K','G10 mounts + stainless bolts + copper wires.'],
['Radiator candidate area',"=SUM('Geometry'!E11:E14)",'m2','4 separate 0.15 m2 panels; positions and normals unresolved.'],
['Known capacitance subtotal',"=SUM('Nodes'!H5:H12)/1000",'kJ/K','Partial inventory only. MLI surface mass distribution unresolved.'],
];
const ov=table('Overview','Peary 2028 thermal geometry and interface register',['Baseline or calculation','Value','Units','Meaning'],overviewRows,[44,24,16,106]);
ov.tabColor='#28475E';ov.getRange('A5:D14').format.rowHeight=44;
ov.getRange('B12').setNumberFormat('0.000000');
ov.getRange('A16').values=[['Current state: registers extended; hardware and temperature compliance remain open.']];
ov.getRange('A17').values=[['Original source files remain untouched. All numerical values retain an evidence class and source locator.']];
ov.getRange('A19').values=[['Start with these decisions']];ov.getRange('A19').format.font={name:'Arial',size:13,bold:true};
write(ov,21,[['Decision',null,null,'Current treatment'],['RCE / IAU mass',null,null,'Known avionics subtotal is 9.75 kg. RCE unit mass is blank in Parts.'],['Heat transport',null,null,'Copper calculations are a candidate. LHP/TCV performance remains a separate unresolved architecture.'],['Area scope',null,null,'Keep 3.76 m2. The geometry defines it as warm-box area; external appendages are additional surfaces.'],['Radiator geometry',null,null,'Keep 0.6 m2 candidate area without inventing panel positions or sun/terrain views.'],['Passive baseline',null,null,'Electrical heater power is 0 W. Earlier heater and PCM branches are not selected by this register.']]);
ov.getRange('A21:D21').format={fill:'#28475E',font:{name:'Arial',size:11,bold:true,color:'#FFFFFF'},rowHeight:30};
ov.getRange('A22:D26').format={font:{name:'Arial',size:11},rowHeight:48,wrapText:true,verticalAlignment:'center'};
ov.freezePanes.unfreeze();

// Recalculate, then independently check key values and the missing-data behavior.
wb.recalculate();
const findings=[];
function close(label,got,want,tol=1e-8){
  if(typeof got!=='number'||Math.abs(got-want)>tol*Math.max(1,Math.abs(want)))throw new Error(`${label}: ${got} != ${want}`);
  findings.push({check:label,value:got,expected:want});
}
for(let i=0;i<data.calculations.length;i++)close(data.calculations[i].id,ish.getRange(`E${i+5}`).values[0][0],data.calculations[i].G_W_K);
close('Accepted battery capacitance',sheets.Nodes.getRange('F5').values[0][0],31330);
close('Warm-box area',ov.getRange('B8').values[0][0],3.76);
close('Known inventory subtotal',ov.getRange('B9').values[0][0],data.stats.known_inventory_subtotal_without_RCE_kg);
close('Daily heat',load.getRange('H12').values[0][0],1349);
close('Installed blanket eps',ish.getRange('B35').values[0][0],0.0265);
if(sheets.Parts.getRange('G11').values[0][0]!=='Missing mass')throw new Error('Missing RCE mass was hidden');
const originalContact=ish.getRange('F23').formulas;
ish.getRange('F23').values=[[1000]];wb.recalculate();
const reduced=ish.getRange('E5').values[0][0];
if(!(reduced<data.calculations[0].G_W_K))throw new Error('Contact h edit did not reduce G');
ish.getRange('F23').values=[[null]];wb.recalculate();
if(ish.getRange('E5').values[0][0]!=='Missing contact input')throw new Error('Missing contact h was hidden');
ish.getRange('F23').formulas=originalContact;wb.recalculate();
close('Restored contact h',ish.getRange('E5').values[0][0],data.calculations[0].G_W_K);
const errors=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:100},summary:'Final formula error scan',maxChars:4000});
await fs.writeFile(path.join(out,'workbook_verification.json'),JSON.stringify({findings,errorScan:errors.ndjson,contact_change_test:'Lower h reduced G; blank h exposed missing input; original formulas restored.'},null,2));
console.log(errors.ndjson);
await fs.mkdir(path.join(out,'previews'),{recursive:true});
const previews=[['Overview','A1:D26'],['Nodes','A1:K16'],['Parts','A1:K15'],['Parts','A16:K29'],['Geometry','A1:Q19'],['Geometry','R4:U19'],['Interfaces','A1:L16'],['Interfaces','A19:L31'],['Loads and limits','A1:I25'],['Open items','A1:F14'],['Open items','A15:H24'],['Source inputs','A1:I10'],['Interfaces','A34:I53'],['Interfaces','A60:H70'],['Geometry','A22:K30']];
for(let i=0;i<previews.length;i++){
  const [sheetName,range]=previews[i];
  const img=await wb.render({sheetName,range,scale:1,format:'png'});
  await fs.writeFile(path.join(out,'previews',`${String(i+1).padStart(2,'0')}_${sheetName.replaceAll(' ','_')}.png`),new Uint8Array(await img.arrayBuffer()));
}
const book=await SpreadsheetFile.exportXlsx(wb);
await book.save(path.join(out,'Peary_2028_Thermal_Registers_v01.xlsx'));
console.log(JSON.stringify({output:path.join(out,'Peary_2028_Thermal_Registers_v01.xlsx'),sheets:names,sourceInputs:data.sources.length,calculatedInterfaces:data.interfaces.length,verification:findings}));
