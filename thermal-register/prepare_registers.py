from pathlib import Path
import json, math, csv, hashlib
from datetime import datetime,timedelta

OUT=Path(__file__).parent
BASE=OUT.parent.parent/'Codex_Rover_Handoff'
books=json.loads((OUT/'source_extracts/all_workbooks.json').read_text(encoding='utf-8'))
legacy=next(b for b in books if b['file'].endswith('Peary_Rover_Preliminary_Thermal_Model(2).xlsx'))
env=next(b for b in books if b['file'].endswith('Copy of Environment and illumination DATAA.xlsx'))
def cell(book,sheet,address):
    s=next(s for s in book['sheets'] if s['name']==sheet)
    return next((c for row in s['rows'] for c in row if c['cell']==address),{'value':None})
def number(book,sheet,address):
    v=cell(book,sheet,address)['value']
    return float(v) if v is not None else None
sources=[]
def src(label,value,unit,file,sheet,loc,status='Project assumption',note=''):
    row=5+len(sources)
    sources.append([f'S{len(sources)+1:03}',label,value,unit,status,file,sheet,loc,note])
    return f"'Source inputs'!C{row}"
def old(label,sheet,loc,unit,status='Inherited screening assumption',note=''):
    return src(label,number(legacy,sheet,loc),unit,legacy['file'],sheet,loc,status,note)

L=old('Warm-box length','Geometry MLI','B4','m')
W=old('Warm-box width','Geometry MLI','B5','m')
H=old('Warm-box height','Geometry MLI','B6','m')
skin=old('Two skins total thickness','Geometry MLI','B7','m','Inherited screening assumption','Two 0.5 mm skins; not the honeycomb core thickness.')
core=old('Honeycomb core areal mass','Geometry MLI','B8','kg/m2','Inherited screening assumption','Core thickness and effective directional k remain missing.')
props={}
for name,row in [('Al',4),('Cu',5),('G10',6),('SS',7)]:
    props[name]={p:old(name+' '+p,'Materials',col+str(row),unit) for p,col,unit in [('k','B','W/(m K)'),('rho','C','kg/m3'),('cp','D','J/(kg K)')]}
for name,row in [('Battery',10),('Electronics',11),('MLI',12),('Array',13)]:
    props[name]={'cp':old(name+' effective cp','Materials','D'+str(row),'J/(kg K)')}
acceptedC=src('Accepted combined battery pack capacitance',31330,'J/K','PROJECT_STATE.md','Historical accepted inputs','baseline table','Accepted provisional project input','Pack-only value. Added hardware is reported separately.')
acceptedArea=src('Accepted project external-area value',3.76,'m2','AGENTS.md / PROJECT_STATE.md','Working approach / baseline','external area','Accepted provisional project input','Numeric value preserved. Geometry sources use it for warm-box six-face area; whole-rover wording remains open.')
radN=old('Radiator panel count','Geometry MLI','B22','count')
rada=old('Radiator parallel edge a','Geometry MLI','B23','m')
radb=old('Radiator parallel edge b','Geometry MLI','B24','m')
radh=old('Radiator polygon height','Geometry MLI','B25','m')
arrayarea=old('Array front area total','Geometry MLI','B28','m2')
arrayarealmass=src('Solar array areal mass',2.6,'kg/m2',legacy['file'],'Components','D28 formula','Inherited screening assumption','This factor was embedded in the original formula; made explicit here.')

geo=[]
# 21 columns: ID, state, lengths, area, normal, centroid, views, area assignment, status/source.
faces=[('TOP',0,0,1,0,0,.3,'top'),('BOTTOM',0,0,-1,0,0,-.3,'bottom'),('PX',1,0,0,.5,0,0,'+X'),('NX',-1,0,0,-.5,0,0,'-X'),('PY',0,1,0,0,.4,0,'+Y'),('NY',0,-1,0,0,-.4,0,'-Y')]
for i,(id,nx,ny,nz,x,y,z,name) in enumerate(faces):
    r=5+i
    dims=[L,W] if i<2 else ([W,H] if i<4 else [L,H])
    centroid=[0,0,0]
    centroid[0]=f'={L}/2*{nx}' if nx else 0
    centroid[1]=f'={W}/2*{ny}' if ny else 0
    centroid[2]=f'={H}/2*{nz}' if nz else 0
    fg=(1-nz)/2
    geo.append([f'WEB_{id}','W',f'={dims[0]}',f'={dims[1]}',f'=C{r}*D{r}',nx,ny,nz,*centroid,fg,1-fg,0,f'=E{r}-N{r}',f'=E{r}*(L{r}+M{r})',f'=SQRT(F{r}^2+G{r}^2+H{r}^2)','Box-center origin; body axes only','Inherited dimensions; derived coordinates',legacy['file']+' | Geometry MLI!B4:B6, rows 12:17','Ground/space views assume flat unobstructed ground; attitude/height above terrain unknown.'])
for i in range(4):
    r=11+i
    geo.append([f'RAD_{i+1}',f'R{i+1}',None,None,f'=({rada}+{radb})*{radh}/2',None,None,None,None,None,None,None,None,None,None,None,None,'Separate appendage; one active side','Orientation and center missing',legacy['file']+' | Geometry MLI!B22:B26','Upward-facing is an old screen, not fixed geometry. Back insulation and shadow keep-outs missing.'])
for i in range(3):
    geo.append([f'ARRAY_{i+1}',f'A{i+1}',None,None,f'={arrayarea}/3',None,None,None,None,None,None,None,None,None,None,None,None,'Front collecting area; back is a separate radiating side','Orientation and center missing',legacy['file']+' | Geometry MLI!B28; equal-area division is provisional','A 1.0 x 0.8 m panel appears in handwritten text, not verified hardware.'])
geo.append(['CHASSIS_EQ','C',None,None,f"={old('Equivalent chassis exposed area','Geometry MLI','B27','m2')}",None,None,None,None,None,None,None,None,None,None,None,None,'Equivalent area, not a closed shape','Detailed geometry missing',legacy['file']+' | Geometry MLI!B27','Keep separate from warm-box bottom.'])
geo.append(['WHEELS_EQ','T',None,None,f"={old('Equivalent four-wheel exposed area','Geometry MLI','B29','m2')}",None,None,None,None,None,None,None,None,None,None,None,None,'All four wheels, aggregate area','Detailed geometry missing',legacy['file']+' | Geometry MLI!B29','Earlier 0.5 m diameter, 0.2 m width gives tread only 1.2566 m2 total. Do not confuse tread with full surface.'])

interfaces=[]; hardware=[]; calc=[]
endpoints=[('B','W'),('E','W'),('W','R'),('W','C'),('W','C'),('W','C'),('C','T'),('C','A'),('T','GROUND')]
names=['Battery copper straps','Electronics TIM and contacts','Radiator copper straps','G10 standoffs','Stainless bolt bypass','Copper wire bypass','Equivalent axle and bearings','Equivalent array hinges','Wheel-regolith contact']
for i,row in enumerate(range(4,13)):
    rid=f'G{i+1:02}'; fr,to=endpoints[i]
    refs=[old(names[i]+' '+label,'Thermal links',col+str(row),unit) for col,label,unit in [('B','count','count'),('C','k','W/(m K)'),('D','bulk area each','m2'),('E','bulk length','m'),('F','contact1 h','W/(m2 K)'),('G','contact1 area','m2'),('H','contact2 h','W/(m2 K)'),('I','contact2 area','m2')]]
    n,k,a,l,h1,a1,h2,a2=refs
    ir=5+i; hr=23+i
    flag1='Ideal' if number(legacy,'Thermal links','F'+str(row))==0 else 'Finite'
    flag2='Ideal' if number(legacy,'Thermal links','H'+str(row))==0 else 'Finite'
    hardware.append([rid,f'={k}',f'={a}',f'={l}',flag1,f'={h1}',f'={a1}',flag2,f'={h2}',f'={a2}',legacy['file']+f' | Thermal links!B{row}:I{row}',cell(legacy,'Thermal links','N'+str(row))['value']])
    Rb=f'=D{hr}/(B{hr}*C{hr})'
    Rc1=f'=IF(E{hr}="Ideal",0,IF(AND(ISNUMBER(F{hr}),F{hr}>0,ISNUMBER(G{hr}),G{hr}>0),1/(F{hr}*G{hr}),"Missing"))'
    Rc2=f'=IF(H{hr}="Ideal",0,IF(AND(ISNUMBER(I{hr}),I{hr}>0,ISNUMBER(J{hr}),J{hr}>0),1/(I{hr}*J{hr}),"Missing"))'
    G=f'=IF(AND(ISNUMBER(F{ir}),ISNUMBER(G{ir}),ISNUMBER(H{ir})),D{ir}/SUM(F{ir}:H{ir}),"Missing contact input")'
    interfaces.append([rid,fr,to,f'={n}',G,Rb,Rc1,Rc2,names[i],f'=D{ir}*B{hr}*C{hr}/D{hr}','Geometry-derived candidate', 'Low/high bounds require contact/preload and k(T) evidence'])
    vals=[number(legacy,'Thermal links',c+str(row)) for c in 'BCDEFGHI']
    N,K,A,ell,hc1,ac1,hc2,ac2=vals
    rb=ell/(K*A); rc1=0 if flag1=='Ideal' else 1/(hc1*ac1);rc2=0 if flag2=='Ideal' else 1/(hc2*ac2)
    calc.append({'id':rid,'from':fr,'to':to,'name':names[i],'G_W_K':N/(rb+rc1+rc2),'ideal_G_W_K':N*K*A/ell,'R_bulk_each_K_W':rb,'R_contact1_each_K_W':rc1,'R_contact2_each_K_W':rc2,'source_row':row,'status':'Screening geometry and contacts; architecture candidate'})

# Part rows 5:29 correspond exactly to legacy Components rows 4:28.
parts=[]
for row in range(4,29):
    r=row+1
    name=cell(legacy,'Components','A'+str(row))['value']; state=cell(legacy,'Components','B'+str(row))['value']
    q=old(name+' quantity','Components','C'+str(row),'count')
    cp=old(name+' cp','Components','E'+str(row),'J/(kg K)')
    dm=None; st='Inherited assumption'
    if row==10:
        dm=None; st='Missing RCE inclusion and mass'
    elif row==5: dm="='Interfaces'!D5*'Interfaces'!C23*'Interfaces'!D23*"+props['Cu']['rho']+'/2'
    elif row==11: dm="=SUM('Geometry'!E5:E10)*"+skin+'*'+props['Al']['rho']
    elif row==12: dm="=SUM('Geometry'!E5:E10)*"+core
    elif row==14: dm='=E6'
    elif row==15: dm="='Interfaces'!D7*'Interfaces'!C25*'Interfaces'!D25*"+props['Cu']['rho']+'/2'
    elif row==17:
        nr=old('Reflector layer count','Geometry MLI','B34','count'); ft=old('Reflector film thickness','Geometry MLI','B35','m');rho=old('Film density','Geometry MLI','B36','kg/m3'); ns=old('Separator count','Geometry MLI','B37','count'); sm=old('Separator areal mass','Geometry MLI','B38','kg/m2');cover=old('Cover areal mass','Geometry MLI','B39','kg/m2');attach=old('Blanket attachment areal mass','Geometry MLI','B40','kg/m2');allow=old('Blanket fabrication allowance','Geometry MLI','B41','dimensionless')
        dm=f"=SUM('Geometry'!O5:O10)*{allow}*({nr}*{ft}*{rho}+{ns}*{sm}+{cover}+{attach})"
    elif row==18: dm=f"=SUM('Geometry'!E11:E14)*({skin}*{props['Al']['rho']}+{core})"
    elif row==19: dm='=E16'
    elif row in [22,23,24,25,26]:
        idx={22:8,23:9,24:10,25:11,26:12}[row];hr=23+(idx-5)
        material={22:'G10',23:'SS',24:'Cu',25:'SS',26:'Al'}[row]
        dm=f"='Interfaces'!D{idx}*'Interfaces'!C{hr}*'Interfaces'!D{hr}*{props[material]['rho']}"
    elif row==28: dm=f'={arrayarea}*{arrayarealmass}'
    else: dm='='+old(name+' unit mass','Components','D'+str(row),'kg')
    parts.append([f'P{row-3:02}',state,name,'='+q,dm,'='+cp,f'=IF(COUNT(D{r}:E{r})=2,D{r}*E{r},"Missing mass")',f'=IF(AND(ISNUMBER(G{r}),ISNUMBER(F{r})),G{r}*F{r},"Missing capacitance")',st,legacy['file']+f' | Components!A{row}:H{row}','Original note: '+str(cell(legacy,'Components','H'+str(row))['value'])])

node_data=[('B','Two battery packs',[5],[6,7],'Pack capacitance retained; hardware separate','Pack L/W/H and locations need confirmation. Handwritten text offers assumed 0.30 x 0.20 x 0.15 m each, OCR only.'),('E','IAU, SEPIA, IMU and unresolved RCE',[8,9,10,11],[],'Known subtotal; RCE unresolved','IAU 8.3 + SEPIA 0.7 + IMU 0.75 = 9.75 kg; separate RCE quantity/mass must be resolved.'),('W','Warm-box panels and attached hardware',[12,13,14],[15,16,17],'Panel-spreading assumption open','Core thickness and in-plane/through-core paths absent; one W state must be justified.'),('M','Complete MLI blanket inventory',[18],[],'Mass inventory only','Split outside thermal surfaces by face; entire blanket should not automatically share one outer temperature.'),('R','Four radiator assemblies',[19],[20,21],'Four equal branches only as candidate','Use R1-R4 if unequal illumination or loads; active area and backside insulation unresolved.'),('C','Chassis and mounting hardware',[22],[23,24,25,26,27],'Equivalent cold structure','Chassis excludes warm-box bottom; motor/driver mass and source locations unresolved.'),('A','Three solar arrays',[29],[],'Equal aggregate mass only as candidate','A1-A3 each 0.8 m2 front area; orientations, rear faces, electrical export unresolved.'),('T','Four wheels',[28],[],'Equivalent wheel group only as candidate','T1-T4 may need separation from motors; hub/bearing/contact geometry missing.')]
nodes=[]
for i,(nid,name,comp,add,status,note) in enumerate(node_data):
    r=5+i
    mass=lambda rr: '+'.join(f"'Parts'!G{j}" for j in rr) if rr else '0'
    capacity=lambda rr: '+'.join(f"'Parts'!H{j}" for j in rr) if rr else '0'
    if nid=='E':
        mf="=SUM('Parts'!G8:G10)"; cf="=SUM('Parts'!H8:H10)"
    else: mf='='+mass(comp);cf='='+capacity(comp)
    if nid=='B': cf='='+acceptedC
    nodes.append([nid,name,mf,'='+mass(add),f'=C{r}+D{r}',cf,'='+capacity(add),f'=F{r}+G{r}',f'=H{r}/E{r}',status,note])
for nid,name,meaning in [('SCI','Science electronics / exposed heads','30 W science heat exists, but hardware mass, cp, location, external sensor splits and interfaces are missing.'),('RADIO','Transceiver / external antenna','25 W communication total includes radio. The presentation proposes 20 W radio + 5 W housekeeping; mass and mount missing.'),('MAST','Mast, cameras and gimbals','Potential conductive and harness leaks; no inventory or temperature compliance from fixed boundary.'),('DRILL','Sampling mechanism','Confirm drill or arm; deployment, mass, motor heat and terrain-contact routes missing.')]:
    nodes.append([nid,name,None,None,None,None,None,None,None,'Unresolved node / allocation',meaning])

mode_rows=[]
for mode,e,s,b,m,h in [('Traverse',50,0,20,24,6),('Science/sampling',50,30,20,0,3),('Communication',25,0,5,0,2),('Standby',40,0,10,0,8),('Safe mode',5,0,0,0,5),('Combined hot screen',50,30,20,24,None)]:
    r=5+len(mode_rows)
    refs=[src(mode+' '+lab,val,'W','previous_work/Thermal System Design of Rover spacecraft/Mission Definition and Thermal Requirements(2).docx','Section 7, Table 7',mode+' / '+lab,'Preliminary load allocation') for lab,val in [('protected electronics',e),('science',s),('battery loss',b),('mobility',m)]]
    hours=None if h is None else '='+src(mode+' daily duration',h,'h','previous_work/Thermal System Design of Rover spacecraft/Mission Definition and Thermal Requirements(2).docx','Section 7.1',mode,'Illustrative schedule, not mission-frozen')
    mode_rows.append([mode,*['='+x for x in refs],f'=SUM(B{r}:E{r})',hours,f'=IF(ISNUMBER(G{r}),F{r}*G{r},"Not scheduled")','B battery; E protected; SCI science; MOB motor/driver allocation open'])

limits=[['B','Charging',10,35,'Reference-cell operating','Saft VES16; Mission Definition Section 6.3','Pack not verified; charge only inside this band.'],['B','Discharging',0,40,'Reference-cell operating','Mission Definition Section 6.3','Applies in powered safe mode and shadow.'],['B','Completely off',-30,50,'Preliminary pack survival','Mission Definition Section 6.3','Does not apply while feeding electronics.'],['E/SCI/RADIO','Powered protected',-20,60,'Preliminary assembly assumption','Mission Definition Section 6.2','Not a verified common limit for all selected units.'],['MOB','Operating / off temporary',-40,120,'Screening assumption','Mission Definition Section 6.2','Check actual motors, gearbox, controllers separately.'],['A','Operating / off temporary',-150,110,'Screening assumption','Mission Definition Section 6.2','AFPP draft reference differs; do not claim unit qualification.']]

issues=[
('D01','Area meaning','3.76 m2 warm box versus whole-rover wording; 22.78 m2 VIPER envelope','Retain 3.76 and compute six faces. Keep radiator/chassis/arrays/wheels separate.','Confirm the intended area scope; do not replace it with envelope area.','AGENTS.md; preliminary Geometry MLI!B20,D20,B26:B29; env Surface Inputs!B2:B7','Rubric pp14-19'),
('D02','Battery capacitance','31,330 pack; 31,402.232 assembly; 43,612 later cell-energy estimate','Keep 31,330 J/K pack baseline plus separate 72.232 J/K of attachments.','Confirm actual battery pack BOM and effective cp.','Components!G4,C34; Model Inputs & Sources!B46','Rubric pp15,19'),
('D03','Avionics RCE','9.75 kg lists RCE without mass; later model adds 3 kg','Keep known 9.75 kg subtotal; leave RCE mass blank.','Confirm whether RCE is inside IAU or separate; provide unit dimensions.','Components!D7:D10; live ROVER_GEOMETRY node table','Rubric pp14-15'),
('D04','Heat transport architecture','Copper straps 4.0885 W/K; LHP/TCV ~20 W/K reference or 2/0.1 assumed','Keep copper calculations as one candidate; LHP branch unselected.','Select physical architecture and obtain on/off conductance, Qmax and interfaces.','Thermal links!row6; audit Conductance_Audit!rows9,14,19','Rubric pp11-16'),
('D05','Battery strap design','PGS ideal 0.6667; copper with contacts 1.2478; 25 W/K old assumed','Recompute copper geometry; keep other schemes as alternatives.','Select strap material, area, length, clamps and pack contact.','Thermal links!row4; audit Conductance_Audit!rows5,10,18','Rubric p16'),
('D06','Electronics interfaces','Tabs ideal 0.8016; pad 4.5; 8/10/15 W/K assumptions or targets','Recompute 4.5 W/K pad screen; separate the heat-drop target.','Record per-box mounting footprint, TIM thickness, contact h and heat allocation.','Thermal links!row5; audit Conductance_Audit!rows6,11,18','Rubric p16'),
('D07','Radiator geometry','0.324 / ~0.477 / 0.6 m2; flat / canted / vertical','Retain 4 x 0.15 m2 as current geometry candidate; no final orientation.','Choose panel positions, normals, active sides, keep-outs and back insulation.','Geometry MLI!B22:B30; audit Node_by_Node_Gaps!row13','Rubric pp15,17-18'),
('D08','Panel construction','2 kg/m2 core assumed; other branch 25 mm core at 49.7 kg/m3','Warm skins 10.152 kg plus core 7.520 kg retained as one calculation.','Specify core thickness, grade, density, directional k, inserts and edge rails.','Geometry MLI!B7:B8; Model Inputs & Sources!B9,B34','Rubric pp15-16,19'),
('D09','Component packaging','Assumed battery dimensions in handwritten text; electronics footprints missing','Use box-centered body coordinates for faces only.','Confirm pack and box dimensions, center coordinates, clearances and mount locations.','Handwritten_nodes_live_snapshot; audit Geometry_Actions!rows8,11','Rubric pp14-16'),
('D10','Warm boundary bypasses','G10 supports, SS bolts and copper harness coexist in strap candidate','Sum parallel routes: 0.0337604 W/K; other Ultem/Ti schemes separate.','Check sleeves, washers, bolt contacts, wire sizes, grounding straps and actual endpoints.','Thermal links!rows7:9; Model Inputs & Sources!B36:B37','Rubric p16'),
('D11','MLI model','eps*=0.0265 or 0.03; cover eps=0.85 or 0.67/0.8','Separate installed blanket leakage from outer-cover optical properties.','Map seams/penetrations by face and distinguish installation loss already included in eps*.','Geometry MLI!B9:B10,B42:B50; audit Surface_Register','Rubric pp17,19'),
('D12','Solar environment','Hourly workbook 1361 constant versus distance-adjusted 1333-1353','Preserve project hourly data and mark its irradiance basis.','Provide traceable distance-adjusted hourly series if replacing S(t).','Copy environment SOLAR ELVATION DATA!F9:F369; Mission Definition Section5','Rubric pp8-10,18'),
('D13','Terrain shadow boundary','May4 09:00-19:00 UTC 10h scenario; Tg=154.86 K versus 40 K alternatives','Use dated current scenario; never infer terrain shadow from eclipse absence.','Confirm horizon/traverse mask, visible terrain temperatures and sensitivity bounds.','Shadow Time History!B2:F362; presentation pp7,9,11','Rubric pp8-10,24-25'),
('D14','Cached/formula errors','Environment summary D5/E5 reads reflected flux, not solar elevation','Use raw solar columns for independent checks; originals untouched.','Recalculate a future simulation input copy, not cached face heat loads from envelope geometry.','Hourly Envromental Data!D5:E5; Surface Inputs!B2:B7','Rubric pp18-21'),
('D15','Load schedule','94/100/30/50/5 W modes; 124 W concurrent screen','Use per-mode source totals and keep 30 W science inside 100 W.','Allocate electronics/radio/science/mobility heat to actual nodes; define 360h order and charge state.','Mission Definition Section7; presentation pp3-5,10-12','Rubric pp7,10,18'),
('D16','External hardware inventory','Science, mast, antenna, drill and motors not fully represented','List unresolved states and paths; no exterior compliance claim.','Confirm actual hardware carried, masses/cp, limits and boundary crossings.','audit Node_by_Node_Gaps!rows8:18','Rubric pp11-15'),
('D17','Heater / PCM branch','Later 30 W heater; earlier optional PCM and switch proposals','Passive baseline remains 0 W; heater/PCM not selected here.','Run heater-free credible transient first, then size contingency if required.','AGENTS.md; Model Inputs & Sources!B28:B29; live geometry PCM','Rubric pp22-30'),
('D18','Requirements and margin','Old battery 0-48/0-30; newer charge10-35/discharge0-40; 20% or5K margin','Apply latest mode-specific bands and report temperature differences.','Confirm design margin as a separate allowance; actual hardware limits may be tighter.','Mission Definition Sections6.3-6.4; AFPP Table5.4-5 PDFpp22-24','Rubric pp7,36-39'),
('D19','Mass completeness','139.3299 kg legacy partial model versus447 kg roving reference; AFPP490 +/-10 kg','Do not fill the gap by adding arbitrary warm-box mass.','Complete BOM and phase-specific reference reconciliation.','Components!B43:B45; AFPP Table5.4-2 PDFp13','Rubric pp14-15,19'),
('D20','Numerical validation','Earlier steady roots and transient PASS claims use different inputs','No temperatures or compliance accepted by this register.','Check internal-energy conservation, equal/opposite link heat, units, initial states, time resolution and sensitivities.','preliminary Results!A24:A27; term-project rubric pp20-21','Rubric pp20-21,36-39'),
]

# Independent environment and source-preservation checks.
solar=next(s for s in env['sheets'] if s['name']=='SOLAR ELVATION DATA')
solar_rows=[{c['cell'].rstrip('0123456789'):c['value'] for c in row} for row in solar['rows'] if any(c['cell']=='A9' for c in row) or any(c['cell'].startswith('A') and c['cell'][1:].isdigit() and int(c['cell'][1:])>=9 for c in row)]
shadow=next(s for s in env['sheets'] if s['name']=='Shadow Time History ')
shadow_rows=[{c['cell'].rstrip('0123456789'):c['value'] for c in row} for row in shadow['rows'][1:] if any(c['cell'].startswith('B') and c.get('value') is not None for c in row)]
stats={'solar_samples':len(solar_rows),'mission_hours':360,'hourly_intervals':len(solar_rows)-1,'elevation_min_deg':min(float(r['E']) for r in solar_rows),'elevation_max_deg':max(float(r['E']) for r in solar_rows),'S_unique_W_m2':sorted(set(float(r['F']) for r in solar_rows)),'horizontal_min_W_m2':min(float(r['I']) for r in solar_rows),'horizontal_max_W_m2':max(float(r['I']) for r in solar_rows),'raw_solar_visibility_zero_samples':sum(float(r['G'])==0 for r in solar_rows),'shadow_visibility_zero_samples':sum(float(r['B'])==0 for r in shadow_rows),'sun_vector_norm2_max_error':max(abs(float(r['M'])**2+float(r['N'])**2+float(r['O'])**2-1) for r in solar_rows),'source_hashes_match':all(hashlib.sha256((BASE/f['path']).read_bytes()).hexdigest()==f['sha256'] for f in json.loads((OUT/'original_file_hashes.json').read_text()))}
stats['mount_bypass_G_W_K']=sum(c['G_W_K'] for c in calc[3:6])
stats['daily_thermal_energy_Wh']=1349
stats['daily_average_thermal_W']=1349/24
stats['accepted_battery_pack_C_J_K']=31330
stats['known_avionics_mass_excluding_RCE_kg']=9.75
stats['source_legacy_total_mass_kg']=number(legacy,'Components','B43')
stats['known_inventory_subtotal_without_RCE_kg']=stats['source_legacy_total_mass_kg']-3
stats['requirements_docx_identical']=len({hashlib.sha256(p.read_bytes()).hexdigest() for p in BASE.rglob('Mission Definition and Thermal Requirements*.docx')})==1
sigma=old('Stefan Boltzmann constant','Environment','B4','W/(m2 K4)','Physical constant')
epsclean=old('Seam-free blanket effective emittance','Geometry MLI','B9','dimensionless')
epsseam=old('Seam-affected effective emittance','Geometry MLI','B10','dimensionless')
seamlength=old('Assumed total seam length','Geometry MLI','B42','m')
seamwidth=old('Assumed seam-affected width','Geometry MLI','B43','m')
covereps=old('Outer cover infrared emissivity','Geometry MLI','B50','dimensionless')
coveralpha=old('Outer cover solar absorptivity','Geometry MLI','B49','dimensionless')
radeps=old('Radiator infrared emissivity','Environment','B19','dimensionless')
radalpha=old('Radiator solar absorptivity','Environment','B18','dimensionless')
radrows=[]
for i in range(6):
    gr=5+i; rr=38+i; id=faces[i][0]
    radrows.append([f'RW_{id}','W',f'M_{id}',f"='Geometry'!O{gr}",f'=D{rr}*F{rr}*{sigma}',"=$B$35",'Blanket inner-to-outer','K is W/K4, not a constant G in W/K','Uniform smeared eps*; face seam pattern not supplied.'])
for i in range(6):
    gr=5+i;rr=44+i;id=faces[i][0]
    radrows.append([f'RE_{id}',f'M_{id}','ENV',f"='Geometry'!E{gr}",f'=D{rr}*F{rr}*{sigma}','='+covereps,'Cover to surroundings','Use separate ground/space views and terrain radiosity','Cover solar alpha is 0.20 in the inherited screen.'])
for i in range(4):
    rr=50+i;gr=11+i
    radrows.append([f'RR_{i+1}',f'R{i+1}','ENV',f"='Geometry'!E{gr}",f'=D{rr}*F{rr}*{sigma}','='+radeps,'Radiator to surroundings','Orientation, views and backside properties missing','Solar alpha 0.15 is an inherited generic Z93 screen, not selected coating qualification.'])
blanket={'seamArea':f'={seamlength}*{seamwidth}','epsEff':f"=((SUM('Geometry'!O5:O10)-B34)*{epsclean}+B34*{epsseam})/SUM('Geometry'!O5:O10)",'covereps':covereps,'coveralpha':coveralpha,'radalpha':radalpha}
data={'sources':sources,'geometry':geo,'parts':parts,'nodes':nodes,'interfaces':interfaces,'hardware':hardware,'radiation':radrows,'blanket':blanket,'modes':mode_rows,'limits':limits,'issues':[[id,topic,existing,handling,needed,'Open',source,rubric] for id,topic,existing,handling,needed,source,rubric in issues],'calculations':calc,'stats':stats,'acceptedCref':acceptedC,'acceptedArearef':acceptedArea}
(OUT/'register_data.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
(OUT/'independent_checks.json').write_text(json.dumps(stats,indent=2),encoding='utf-8')
print(json.dumps(stats,indent=2))
print('Source input records',len(sources),'part rows',len(parts),'interface rows',len(interfaces))
