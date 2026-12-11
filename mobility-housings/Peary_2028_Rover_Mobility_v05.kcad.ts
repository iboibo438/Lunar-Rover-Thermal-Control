// Peary 2028 rover thermal packaging, v0.2. Millimetres, right-handed Z up.
// Origin: warm-box centre. +X forward (drill), +Y rover-left.
// ROVER_GEOMETRY.xlsx §6 and §8 topology; see the accompanying placement workbook.
// Concept envelopes and interface carriers. Thermal inventory comes from the workbook.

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
const floorZ=H.divide(-2).add(wall);
const ceilingZ=H.divide(2).subtract(wall);
const radCenterX=radL.divide(2).add(10);
const radCenterY=radW.divide(2).add(20);
const mastX=150, mastY=0;
const cameraZ=H.divide(2).add(mastHeight.multiply(0.76));
const dishZ=H.divide(2).add(mastHeight).add(20);
const radZ=H.divide(2).add(65);
const grey='#bfc5cb', dark='#454b52', gold='#a88942', blue='#164b98', gridColour='#0b1a35';
const rover=assembly('Peary 2028 rover - mobility housings v0.5');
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

// W: hollow envelope with individually selectable roof and right service panel.
const insideH=H.subtract(wall.multiply(2));
const roofBlank=box(L,W,wall,true).translate(0,0,H.divide(2).subtract(wall.divide(2)));
const sidePanel=box(L,wall,insideH,true).translate(0,W.divide(-2).add(wall.divide(2)),0);
const web=box(L,W,H,true)
  .subtract(box(L.subtract(wall.multiply(2)),W.subtract(wall.multiply(2)),insideH,true))
  .subtract(roofBlank).subtract(sidePanel).color('#aeb6be');
named['W_warm_box']=rover.part('W_warm_box',web);
let roof=roofBlank;
for(const sx of [-1,1])for(const sy of [-1,1]){
  const passThrough=cylinder(wall.add(2),11).translate(radCenterX.multiply(sx),radCenterY.multiply(sy),ceilingZ.subtract(1));
  roof=roof.subtract(passThrough);
}
rigid('W_roof_spreader_panel',roof.color('#aeb6be'),'W_warm_box',[490,0,280]);
rigid('W_right_service_panel',sidePanel.color('#aeb6be'),'W_warm_box',[0,-390,-280]);

// B: both aft packs use the same thermal state. Each rests on a floor-mounted
// CCHP and baseplate interface envelope. The transport mechanism is conceptual.
const batteryX=-190;
for(const side of [-1,1]){
  const id=side<0?'B1_right':'B2_left';
  const y=side*145;
  const base='BW_CCHP_baseplate_'+id;
  const baseplate=box(300,200,18,true).translate(batteryX,y,floorZ.add(9)).color('#cb9859');
  rigid(base,baseplate,'W_warm_box',[batteryX,y,-280]);
  const pack=box(300,200,150,true).translate(batteryX,y,floorZ.add(93)).color('#e3ac4d');
  rigid('B_battery_'+id,pack,base,[batteryX,y,-262]);
}

// E: one enclosure and one thermal state for all protected rover electronics.
// The two roof-side bridges reserve space for the graphite/TIM clamp stacks.
const avionics=box(420,350,160,true).translate(180,0,ceilingZ.subtract(124)).color('#138e9b');
for(const x of [110,250]){
  const bridge=box(56,100,44,true).translate(x,0,ceilingZ.subtract(22)).color('#ad7b51');
  rigid('EW_PGS_TIM_bridge_'+x,bridge,'W_roof_spreader_panel',[x,0,280]);
}
rigid('E_electronics_box',avionics,'EW_PGS_TIM_bridge_110',[110,0,236]);
// M is an explicit cosmetic insulation skin. Its display geometry is not a thermal blanket model.
let mli=box(L.add(blanketT.multiply(2)),W.add(blanketT.multiply(2)),H.add(blanketT.multiply(2)),true).subtract(box(L,W,H,true));
// Display cut-outs leave clearance around the exterior hardware penetrations.
for(const sx of [-1,1])for(const sy of [-1,1]){
  mli=mli.subtract(cylinder(42,11).translate(sx*350,sy*350,-341));
  mli=mli.subtract(cylinder(68,15).translate(radCenterX.multiply(sx),radCenterY.multiply(sy),H.divide(2).subtract(1)));
}
mli=mli.subtract(cylinder(50,19).translate(150,0,299));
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
// v0.5 mobility packaging. These dimensions mirror mobility_inputs.json.
// Dimensions, clearances and thermal contacts are nominal static envelopes.
const mobility = {
  "hub_x": 380,
  "hub_y": 620,
  "axis_z": -550,
  "hub_inner_face_y": 575,
  "pivot_x": 350,
  "pivot_y": 350,
  "pivot_z": -427.9,
  "arm_radius": 14,
  "arm_waypoints_xz": [
    [
      350,
      -450
    ],
    [
      310,
      -482
    ],
    [
      310,
      -625
    ],
    [
      380,
      -625
    ]
  ],
  "support_bar_y": [
    304,
    552
  ],
  "support_bar_width": 42,
  "support_bar_height": 24,
  "support_bar_z": -622,
  "motor_y": [
    310,
    400
  ],
  "motor_radius": 44,
  "motor_pad_y": 354,
  "motor_base_z": -602,
  "gearbox_y": [
    438,
    504
  ],
  "gearbox_radius": 46,
  "gearbox_pad_y": 470,
  "gearbox_base_z": -602,
  "support_pad_width": 30,
  "support_pad_length": 24,
  "support_pad_height": 8,
  "mount_bore_diameter": 4.5,
  "mount_bolt_core_diameter": 3.3,
  "mount_bolt_thermal_length": 12,
  "mount_bolts_per_pad": 2,
  "coupling_outer_radius": 24,
  "coupling_inner_radius": 13,
  "coupling_bolts": 4,
  "coupling_bolt_circle_radius": 18,
  "drive_input_radius": 6,
  "drive_output_radius": 14,
  "carrier_y": [
    529,
    557
  ],
  "wheel_bearing_y": [
    557,
    575
  ],
  "carrier_outer_radius": 31,
  "carrier_inner_radius": 20,
  "blanket_display_thickness": 6,
  "foot_opening_width": 32,
  "foot_opening_length": 26,
  "motor_inner_cap_open_radius": 8,
  "coupling_cap_open_radius": 26,
  "gear_output_cap_open_radius": 16,
  "harness_length": 160,
  "harness_cores": 4,
  "harness_area_per_core_mm2": 0.129
};
for(const sx of [-1,1])for(const sy of [-1,1]){
  const corner=(sx>0?'front':'rear')+'_'+(sy>0?'left':'right');
  const x=sx*mobility.hub_x, z=mobility.axis_z;
  const arm='S_suspension_'+corner;
  const padZ=mobility.support_bar_z+mobility.support_bar_height/2;
  function axial(y0,y1,r,colour,dx=0,dz=0){
    return rod([x+dx,sy*y0,z+dz],[x+dx,sy*y1,z+dz],r,colour);
  }
  function ring(y0,y1,r,opening,colour){
    return axial(y0,y1,r,colour).subtract(axial(y0-0.2,y1+0.2,opening,colour));
  }
  const a=[sx*mobility.pivot_x,sy*mobility.pivot_y,mobility.pivot_z];
  const points=[a,...mobility.arm_waypoints_xz.map(([xx,zz])=>[sx*xx,sy*mobility.pivot_y,zz])];
  let leg=rod(points[0],points[1],mobility.arm_radius,gold);
  for(let i=1;i<points.length-1;i++){
    leg=leg.union(rod(points[i],points[i+1],mobility.arm_radius,gold));
  }
  const [bar0,bar1]=mobility.support_bar_y;
  const saddle=box(mobility.support_bar_width,bar1-bar0,mobility.support_bar_height,true)
    .translate(x,sy*(bar0+bar1)/2,mobility.support_bar_z).color(gold);
  const upright=box(24,20,53,true).translate(x,sy*543,-596.5).color(gold);
  const carrier=ring(...mobility.carrier_y,mobility.carrier_outer_radius,mobility.carrier_inner_radius,gold);
  rigid(arm,leg.union(saddle,upright,carrier),'C_chassis_frame',a);

  const bearing='ST_bearing_envelope_'+corner;
  const bearingShape=ring(...mobility.wheel_bearing_y,mobility.carrier_outer_radius,
                         mobility.carrier_inner_radius,grey);
  rigid(bearing,bearingShape,arm,[x+25,sy*mobility.wheel_bearing_y[0],z]);

  function housing(name,yEnds,r,padY,baseZ,capA,capB,col){
    const [lo,hi]=yEnds;
    const pad='S_'+name+'_G10_mount_'+corner;
    const baseHeight=baseZ-padZ;
    const padBody=box(mobility.support_pad_width,mobility.support_pad_length,baseHeight,true)
      .translate(x,sy*padY,(padZ+baseZ)/2).color('#53826d');
    const bore=mobility.mount_bore_diameter/2;
    rigid(pad,padBody.subtract(cylinder(baseHeight+2,bore).translate(x-8,sy*padY,padZ-1))
                    .subtract(cylinder(baseHeight+2,bore).translate(x+8,sy*padY,padZ-1)),arm,[x,sy*padY,padZ]);
    const footTop=z-r+8;
    const foot=box(mobility.support_pad_width,mobility.support_pad_length,footTop-baseZ,true)
      .translate(x,sy*padY,(baseZ+footTop)/2).color(col);
    const metal=name+'_housing_'+corner;
    rigid(metal,axial(lo,hi,r,col).union(foot),pad,[x,sy*padY,baseZ]);
    const thick=mobility.blanket_display_thickness;
    const foil='#d8c99a';
    const footWindow=box(mobility.foot_opening_width,mobility.foot_opening_length,32,true)
      .translate(x,sy*padY,baseZ-4);
    const blanket=axial(lo-thick,hi+thick,r+thick,foil)
      .subtract(axial(lo,hi,r+0.15,foil))
      .subtract(axial(lo-thick-0.3,lo+0.3,capA,foil))
      .subtract(axial(hi-0.3,hi+thick+0.3,capB,foil))
      .subtract(footWindow).color(foil);
    rigid(name+'_MLI_envelope_'+corner,blanket,metal,[x,sy*(lo+hi)/2,z+r]);
    return metal;
  }
  const M=housing('M_motor',mobility.motor_y,mobility.motor_radius,mobility.motor_pad_y,
                  mobility.motor_base_z,mobility.motor_inner_cap_open_radius,mobility.coupling_cap_open_radius,'#1d7889');
  const G=housing('G_gearbox',mobility.gearbox_y,mobility.gearbox_radius,mobility.gearbox_pad_y,
                  mobility.gearbox_base_z,mobility.coupling_cap_open_radius,mobility.gear_output_cap_open_radius,'#ba7a20');

  const hiM=mobility.motor_y[1], loG=mobility.gearbox_y[0], hiG=mobility.gearbox_y[1];
  let flange=ring(hiM,loG,mobility.coupling_outer_radius,mobility.coupling_inner_radius,grey);
  const boltR=mobility.coupling_bolt_circle_radius;
  for(const v of [[-boltR,0],[boltR,0],[0,-boltR],[0,boltR]]){
    flange=flange.subtract(axial(hiM-0.2,loG+0.2,mobility.mount_bore_diameter/2,grey,...v));
  }
  rigid('MG_flange_'+corner,flange,M,[x+20,sy*hiM,z]);
  rigid('MG_input_shaft_'+corner,axial(hiM,loG,mobility.drive_input_radius,'#626f80'),M,[x,sy*hiM,z]);
  const shaft='GT_output_shaft_'+corner;
  const hub=mobility.hub_inner_face_y;
  rigid(shaft,axial(hiG,hub,mobility.drive_output_radius,'#626f80'),G,[x,sy*hiG,z]);
  rigid('T_wheel_'+corner,wheel().translate(x,sy*mobility.hub_y,z),shaft,[x,sy*hub,z]);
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
  // The cold-side bracket bridges from chassis to panel below the warm box.
  const panelInnerY=W.divide(2).add(arrayGap).subtract(panelT.divide(2));
  const bracket=box(60,panelInnerY.subtract(chassisW/2),40,true)
    .translate(275,panelInnerY.add(chassisW/2).divide(2).multiply(side),-385).color(grey);
  rigid(name+'_bracket',bracket,'C_chassis_frame',[275,370*side,-385]);
  rigid(name,panel,name+'_bracket',[275,412*side,-385]);
  const grille=lattice(L,h).translate(0,0,panelT.divide(2).add(0.5)).rotateX(angle).translate(0,y,z);
  rigid(name+'_cell_grid',grille,name,[0,424*side,-100]);
}
const rearH=arrayArea.divide(W),rearX=L.divide(-2).subtract(rearArrayGap),rearZ=H.divide(2).subtract(rearH.divide(2));
const rearPanel=box(W,rearH,panelT,true).rotateX(90).rotateZ(-90).translate(rearX,0,rearZ).color(blue);
const rearInnerX=rearX.add(panelT.divide(2));
const rearBracket=box(rearInnerX.multiply(-1).subtract(chassisL/2),60,40,true)
  .translate(rearInnerX.subtract(chassisL/2).divide(2),200,-385).color(grey);
rigid('A_array_rear_bracket',rearBracket,'C_chassis_frame',[-450,200,-385]);
rigid('A_array_rear',rearPanel,'A_array_rear_bracket',[-514,200,-385]);
const rearGrid=lattice(W,rearH).translate(0,0,panelT.divide(2).add(0.5)).rotateX(90).rotateZ(-90).translate(rearX,0,rearZ);
rigid('A_array_rear_cell_grid',rearGrid,'A_array_rear',[-526,0,-200]);

// R: four 0.15 m² active faces. Each LHP branch has a roof-side evaporator,
// a sleeved path through the roof, and contact on the radiator underside.
// Straight risers are transport envelopes. Detailed LHP routing is open.
let ri=0;
for(const sx of [-1,1])for(const sy of [-1,1]){
  const id=++ri,x=radCenterX.multiply(sx),y=radCenterY.multiply(sy);
  const contact=[sx*260,sy*170,365-4/Math.cos(Math.PI/12)];
  const plate=box(radL,radW,radT,true).rotateX(radiatorTilt.multiply(-sy)).translate(x,y,radZ).color('#f0f1ed');
  const sleeve=cylinder(65,14).subtract(cylinder(66,10).translate(0,0,-0.5))
    .translate(x,y,H.divide(2)).subtract(plate).color(grey);
  const pad=box(75,70,16,true).translate(x,y,ceilingZ.subtract(8)).color('#b7753d');
  const riser=cylinder(wall.add(65),8).translate(x,y,ceilingZ).subtract(plate).color('#d39358');
  rigid('WR_LHP_evaporator_'+id,pad,'W_roof_spreader_panel',[sx*260,sy*170,280]);
  rigid('WR_LHP_riser_'+id,riser,'WR_LHP_evaporator_'+id,[sx*260,sy*170,280]);
  rigid('R_support_'+id,sleeve,'W_roof_spreader_panel',[sx*260+12,sy*170,300]);
  rigid('R_radiator_'+id,plate,'WR_LHP_riser_'+id,contact);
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
rigid('MAST_navigation_tube',mast,'W_roof_spreader_panel',[150,0,300]);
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
