// Peary 2028 exterior CAD, v0.1. Units: millimetres. Right-handed, Z up.
// Origin: warm-box centre. +X forward (drill), +Y rover-left, +Z upward.
// Image-aligned conceptual assembly, not a fabrication-ready rover.
// Thermal masses/capacitances stay in the separate thermal_group_register.csv.
// No CAD density is used to replace the workbook's assembly thermal inventory.

const L = param('WarmBoxLength_mm',1000,{min:900,max:1100,unit:'mm',description:'Existing geometry: X length'});
const W = param('WarmBoxWidth_mm',800,{min:700,max:900,unit:'mm',description:'Existing geometry: Y width'});
const H = param('WarmBoxHeight_mm',600,{min:500,max:700,unit:'mm',description:'Existing geometry: Z height'});
const wheelR = param('WheelRadius_mm',250,{min:220,max:280,unit:'mm',description:'Reference wheel diameter 500 mm'});
const wheelWidth = param('WheelWidth_mm',200,{min:160,max:220,unit:'mm',description:'Inherited reference geometry; confirm actual wheel'});
const radiatorTilt = param('RadiatorTilt_deg',15,{min:0,max:25,unit:'deg',description:'NEW editable illustrative top-panel cant, not selected thermal layout'});
const wall = param('EnvelopeWallProxy_mm',20,{min:10,max:30,unit:'mm',description:'NEW hollow-envelope proxy, not actual honeycomb construction'});
const blanketT = param('BlanketDisplayThickness_mm',1,{min:0.2,max:2,unit:'mm',description:'NEW display skin only; not installed MLI stack thickness'});
const panelT = param('ArrayEnvelopeThickness_mm',12,{min:6,max:20,unit:'mm',description:'NEW visual array thickness'});
const arrayArea = param('ArrayFrontAreaEach_mm2',800000,{min:600000,max:1000000,unit:'mm2',description:'Inherited total 2.4 m2 divided equally across three panels'});
const radL = param('RadiatorLength_mm',500,{min:450,max:550,unit:'mm',description:'Existing candidate area geometry'});
const radW = param('RadiatorWidth_mm',300,{min:250,max:350,unit:'mm',description:'Existing candidate area geometry'});
const radT = param('RadiatorThicknessProxy_mm',8,{min:4,max:15,unit:'mm',description:'NEW display plate thickness; no actual core specified'});
const mastHeight = param('MastHeightAboveRoof_mm',700,{min:500,max:900,unit:'mm',description:'NEW image-based height assumption'});
const mastRadius = param('MastRadius_mm',18,{min:12,max:25,unit:'mm',description:'NEW image-based tube envelope'});
const dishR = param('DishRadius_mm',120,{min:90,max:160,unit:'mm',description:'NEW reference-image DTE dish size'});
const dishDepth = param('DishDepth_mm',40,{min:20,max:60,unit:'mm',description:'NEW shallow parabolic dish proxy'});
const dishT = param('DishWallProxy_mm',4,{min:2,max:6,unit:'mm',description:'NEW dish shell proxy'});

// Remaining named placement assumptions are editable source constants.
const wheelX=380, wheelY=620, wheelZ=-550;
const chassisL=900, chassisW=740, chassisZ=-380, chassisH=80;
const arrayGap=18, rearArrayGap=20;
const mastX=150, mastY=0;
const cameraZ=H.divide(2).add(mastHeight.multiply(0.76));
const dishZ=H.divide(2).add(mastHeight).add(20);
const radZ=H.divide(2).add(65);
const grey='#bfc5cb', dark='#454b52', gold='#a88942', blue='#164b98', gridColour='#0b1a35';
const rover=assembly('Peary 2028 exterior assembly - image aligned v0.1');
const named={};
let linkIndex=0;
// Parts are authored in common assembly coordinates. Contact registration points
// below are numeric for the checked default dimensions. Recheck them after edits.
// These frames do not define bolt sizing or thermal contact conductances.
function frame(p,n,at){p.connector(n,{type:'frame',origin:{kind:'vec3',value:at}});}
function rigid(name,shape,parent,at,overlay=false){
  const p=rover.part(name,shape,overlay?{overlay:true}:{});named[name]=p;
  const c='interface_'+(++linkIndex);
  frame(p,c,at);frame(named[parent],c,at);
  rover.mate('fixed_'+name,name+'.'+c,parent+'.'+c,'fastened');
  return p;
}
function rod(a,b,r,colour){
  const d=[b[0]-a[0],b[1]-a[1],b[2]-a[2]];
  const h=Math.sqrt(d[0]*d[0]+d[1]*d[1]+d[2]*d[2]);
  return cylinder(h,r).alongAxis(d).translate(a[0],a[1],a[2]).color(colour);
}

// W: a hollow closed envelope. Individual honeycomb skins/cores are not inferred.
const web=box(L,W,H,true).subtract(box(L.subtract(wall.multiply(2)),W.subtract(wall.multiply(2)),H.subtract(wall.multiply(2)),true)).color('#aeb6be');
named['W_warm_box']=rover.part('W_warm_box',web);
// M is an explicit cosmetic insulation skin. Its display geometry is not a thermal blanket model.
let mli=box(L.add(blanketT.multiply(2)),W.add(blanketT.multiply(2)),H.add(blanketT.multiply(2)),true).subtract(box(L,W,H,true));
// Display cut-outs leave clearance around the exterior hardware penetrations.
for(const sx of [-1,1])for(const sy of [-1,1]){
  mli=mli.subtract(cylinder(42,11).translate(sx*350,sy*350,-341));
  mli=mli.subtract(cylinder(68,15).translate(sx*260,sy*170,299));
}
mli=mli.subtract(cylinder(50,19).translate(150,0,299));
for(const sy of [-1,1])mli=mli.subtract(box(62,20,42,true).translate(300,sy*406,100));
mli=mli.subtract(box(20,62,42,true).translate(-507,200,100));
mli=mli.subtract(box(22,172,132,true).translate(510,0,-220)).color('#d4d7da');
rigid('M_MLI_display_envelope',mli,'W_warm_box',[500,0,0]);

// C: hollow perimeter frame and bottom deck, with a real empty central cavity.
let frameShape=box(chassisL,chassisW,chassisH,true).translate(0,0,chassisZ)
  .subtract(box(chassisL-80,chassisW-80,chassisH+2,true).translate(0,0,chassisZ)).color(gold);
const deck=box(chassisL,chassisW,8,true).translate(0,0,chassisZ-chassisH/2-3.9).color(gold);
frameShape=frameShape.union(deck);
// Four stand-offs represent only the inherited 40 mm support length, not structural qualification.
for(const sx of [-1,1])for(const sy of [-1,1]){
  const n='C_isolator_'+(sx>0?'F':'R')+(sy>0?'L':'R');
  const s=cylinder(40,10).hole('top',{u:0,v:0,diameter:6,depth:'through'}).translate(sx*350,sy*350,-340).color('#8d816b');
  rigid(n,s,'W_warm_box',[sx*350+5,sy*350,-300]);
}
rigid('C_chassis_frame',frameShape,'C_isolator_FL',[355,350,-340]);

// Wheel prototype is a rim, perforated web and hub fused into one connected body.
function wheel(){
  const rim=cylinder(wheelWidth,wheelR).hole('top',{u:0,v:0,diameter:440,depth:'through'}).translate(0,0,wheelWidth.divide(-2)).color(dark);
  const holes=[];
  for(let k=0;k<6;k++){const t=k*Math.PI/3;holes.push({u:145*Math.cos(t),v:145*Math.sin(t)});}
  const disk=cylinder(12,235).holes('top',{positions:holes,diameter:80,depth:'through'}).translate(0,0,-6).color(dark);
  const hub=cylinder(90,65).translate(0,0,-45).color(grey);
  return rim.union(disk,hub).rotateX(90);
}
for(const sx of [-1,1])for(const sy of [-1,1]){
  const corner=(sx>0?'front':'rear')+'_'+(sy>0?'left':'right');
  const a=[sx*350,sy*350,-427.9],e=[sx*350,sy*350,-570];
  const b=[sx*wheelX,sy*520,wheelZ],c=[sx*wheelX,sy*575,wheelZ];
  const arm='C_suspension_and_axle_'+corner;
  // Route beneath the array skirt; no suspension travel is represented.
  const leg=rod(a,e,20,gold).union(rod(e,b,20,gold),rod(b,c,24,gold));
  rigid(arm,leg,'C_chassis_frame',a);
  rigid('T_wheel_'+corner,wheel().translate(sx*wheelX,sy*wheelY,wheelZ),arm,c);
}

// A: each panel retains 0.8 m2 gross front area. Side/rear heights follow that area.
// Grid is a separate connected face lattice for readable CAD, not individual cells.
function lattice(w,h){
  let s=box(w,h,1,true).subtract(box(w.subtract(16),h.subtract(16),3,true)).color(gridColour);
  for(let i=1;i<8;i++)s=s.union(box(3,h.subtract(14),1,true).translate(w.multiply(i/8-0.5),0,0).color(gridColour));
  for(let j=1;j<6;j++)s=s.union(box(w.subtract(14),3,1,true).translate(0,h.multiply(j/6-0.5),0).color(gridColour));
  return s;
}
for(const side of [-1,1]){
  const name='A_array_'+(side>0?'left':'right');
  const h=arrayArea.divide(L),y=W.divide(2).add(arrayGap).multiply(side),z=H.divide(2).subtract(h.divide(2));
  const angle=side>0?-90:90;
  const panel=box(L,h,panelT,true).rotateX(angle).translate(0,y,z).color(blue);
  // Bracket passes through a clearance window in the MLI display skin.
  const bracket=box(60,12,40,true).translate(300,W.divide(2).add(6).multiply(side),100).color(grey);
  rigid(name+'_bracket',bracket,'W_warm_box',[300,400*side,100]);
  rigid(name,panel,name+'_bracket',[300,412*side,100]);
  const grille=lattice(L,h).translate(0,0,panelT.divide(2).add(0.5)).rotateX(angle).translate(0,y,z);
  rigid(name+'_cell_grid',grille,name,[0,424*side,-100]);
}
const rearH=arrayArea.divide(W),rearX=L.divide(-2).subtract(rearArrayGap),rearZ=H.divide(2).subtract(rearH.divide(2));
const rearPanel=box(W,rearH,panelT,true).rotateX(90).rotateZ(-90).translate(rearX,0,rearZ).color(blue);
const rearBracket=box(14,60,40,true).translate(L.divide(-2).subtract(7),200,100).color(grey);
rigid('A_array_rear_bracket',rearBracket,'W_warm_box',[-500,200,100]);
rigid('A_array_rear',rearPanel,'A_array_rear_bracket',[-514,200,100]);
const rearGrid=lattice(W,rearH).translate(0,0,panelT.divide(2).add(0.5)).rotateX(90).rotateZ(-90).translate(rearX,0,rearZ);
rigid('A_array_rear_cell_grid',rearGrid,'A_array_rear',[-526,0,-200]);

// R: four rectangular candidates, 500x300 mm each. Top placement/cant are NEW assumptions.
let ri=0;
for(const sx of [-1,1])for(const sy of [-1,1]){
  const id=++ri,x=radL.divide(2).add(10).multiply(sx),y=radW.divide(2).add(20).multiply(sy);
  const plate=box(radL,radW,radT,true).rotateX(radiatorTilt.multiply(-sy)).translate(x,y,radZ).color('#f0f1ed');
  const pad=cylinder(65,14).translate(x,y,H.divide(2)).subtract(plate).color(grey);
  rigid('R_support_'+id,pad,'W_warm_box',[sx*260,sy*170,300]);
  rigid('R_radiator_'+id,plate,'R_support_'+id,[sx*260,sy*170,365-4/Math.cos(Math.PI/12)]);
}

// Mast/camera/dish: image-based reference envelopes, mass and capacitance unallocated.
let profile=path().moveTo(0,0);
for(let i=1;i<=12;i++){const f=i/12;profile=profile.lineTo(dishR.multiply(f),dishDepth.multiply(f*f));}
for(let i=12;i>=0;i--){const f=i/12;profile=profile.lineTo(dishR.multiply(f),dishDepth.multiply(f*f).add(dishT));}
const dish=profile.close().revolve().rotateY(90).translate(mastX,0,dishZ).color('#d8dde0');
// Remove the dish and its entire forward cavity from the support. Cutting only
// the thin shell would leave a disconnected cap on the front side of the bowl.
let keepoutProfile=path().moveTo(0,0);
for(let i=1;i<=12;i++){const f=i/12;keepoutProfile=keepoutProfile.lineTo(dishR.multiply(f),dishDepth.multiply(f*f));}
const dishKeepout=keepoutProfile.lineTo(dishR,200).lineTo(0,200).close().revolve().rotateY(90).translate(mastX,0,dishZ);
const feed=cylinder(70,6).rotateY(90).translate(mastX+4,0,dishZ).subtract(dish).color('#8c949d');
const pedestal=cylinder(40,22).translate(mastX,0,H.divide(2).add(mastHeight).subtract(20));
const mast=cylinder(mastHeight,mastRadius).translate(mastX,mastY,H.divide(2)).union(pedestal).subtract(dishKeepout).color(grey);
rigid('MAST_navigation_tube',mast,'W_warm_box',[150,0,300]);
const crossbar=box(50,190,45,true).hole('top',{u:0,v:0,diameter:36,depth:'through'}).translate(mastX,0,cameraZ).color('#90979f');
rigid('MAST_camera_crossbar',crossbar,'MAST_navigation_tube',[168,0,832]);
for(const sy of [-1,1]){
  const lens=cylinder(35,18).rotateY(90).translate(mastX+25,sy*65,cameraZ).color('#121820');
  rigid('MAST_camera_lens_'+(sy>0?'left':'right'),lens,'MAST_camera_crossbar',[175,sy*65,832]);
}
rigid('DTE_parabolic_dish',dish,'MAST_navigation_tube',[150,0,1020]);
rigid('DTE_feed',feed,'DTE_parabolic_dish',[154,0,1020]);

// Front sampling hardware: reference envelope, not a selected drill design.
const mount=box(20,170,130,true).translate(L.divide(2).add(10),0,-220).color(grey);
rigid('SCI_sampling_mount',mount,'W_warm_box',[500,0,-220]);
const sampling=box(140,160,180,true).translate(L.divide(2).add(90),0,-250).color('#b99330');
rigid('SCI_sampling_head',sampling,'SCI_sampling_mount',[520,0,-250]);
const drill=cylinder(420,17).translate(L.divide(2).add(110),0,-760).color('#9dabb5');
rigid('SCI_sampling_shaft',drill,'SCI_sampling_head',[610,0,-340]);

setCameraTarget(0,0,150);
return rover.model();
