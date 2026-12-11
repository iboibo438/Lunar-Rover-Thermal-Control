from dataclasses import replace
from pathlib import Path
import csv
import json
import numpy as np

from screen_model import (B, E, W, C, A, CAP, SOURCE, BASE, TCV,
                          mission_blocks, shadow_blocks, sun_cosines, result)

WORK = Path(__file__).parent
ENTRY = [20,20,20,10,-35,-35]
FIRST = replace(TCV,name="A · radiator isolation",off=.05)
SECOND = replace(FIRST,name="B · add chassis thermal break",wc=.04)
CANDIDATE = replace(SECOND,name="C · add improved blanket",eps_mli=.015)
SELECTED = replace(CANDIDATE,name="D · add targeted battery spacer",bew=5)
ISOLATED = replace(SECOND,name="Diagnostic perfect W–R cutoff",off=0)
peak_sun = max([row for row in SOURCE["rows"] if row["sunlit"]],
               key=lambda row: row["direct"]*sum(sun_cosines(np.array(row["sun"]))[6:10]))
records={}
shadow_trace={}
for d in [BASE,FIRST,SECOND,ISOLATED,CANDIDATE,SELECTED]:
    data,h=result(d,shadow_blocks(),ENTRY,20)
    records[d.name]={"commonShadow":data}
    shadow_trace[d.name]=h.tolist()
    print(d.name,"common B,E end",np.round(data["end"][:2],3),flush=True)

def mission_stats(entry_test, h):
    data={}
    data["shadowEntry"]=h[326].tolist()
    data["shadowExit"]=h[336].tolist()
    data["shadowMin"]=h[326:337].min(axis=0).tolist()
    hit10=np.flatnonzero(h[336:,B]>=10)
    data["hourlyRecoveryChargeIndex"]=None if not len(hit10) else int(hit10[0])
    data["shadowFirstBelowZero"]=next((i for i,v in enumerate(h[326:337,B]) if v < 0),None)
    data["missionMin"]=h.min(axis=0).tolist()
    data["missionMax"]=h.max(axis=0).tolist()
    data["shadowMeanWarmLoss_W"]=entry_test["meanWarmPaths"]
    return data

mission_trace={}
for d in [BASE,FIRST,SECOND,CANDIDATE,SELECTED]:
    data,h=result(d,mission_blocks(),[20]*6,20)
    data.update(mission_stats(data,h))
    records[d.name]["mission"]=data
    mission_trace[d.name]=h.tolist()
    print(d.name,"mission entry/exit B",round(h[326,B],3),round(h[336,B],3),
          "overall min/max B/E",np.round(h[:,[B,E]].min(axis=0),3),np.round(h[:,[B,E]].max(axis=0),3),flush=True)

for d,t in [(SELECTED,40.),(SELECTED,154.8626876),
            (replace(SELECTED,eps_mli=.0265),154.8626876),
            (replace(SELECTED,off=.10),154.8626876),
            (replace(SELECTED,wc=.08),154.8626876),(replace(SELECTED,ew=10),154.8626876)]:
    # Paired comparisons preserve the candidate's actual mission shadow-entry state.
    start=records[SELECTED.name]["mission"]["shadowEntry"]
    data,h=result(d,shadow_blocks(t),start,20)
    data["terrain_K"]=t
    records.setdefault("sensitivityFromMissionEntry",[]).append(data)
    print("sensitivity",t,d.eps_mli,d.off,d.wc,np.round(data["end"][:2],3),flush=True)

data_ref,h_ref=result(SELECTED,mission_blocks(),[20]*6,40)
difference = np.max(np.abs(h_ref - np.array(mission_trace[SELECTED.name])),axis=0)
assert np.max(difference)<.10
records["stepHalvingMaxDiff_K"]=difference.tolist()
print("step halving",difference,flush=True)
for d in [BASE,replace(BASE,name="B–W lower only",bew=2),replace(BASE,name="E–W lower only",ew=5),
          replace(BASE,name="W–R fixed resistance",wr=2),FIRST,SECOND,CANDIDATE,SELECTED,
          replace(SELECTED,name="D with lower E–W",ew=10),
          replace(SELECTED,name="D with dusty radiator",alpha_rad=.30)]:
    # The 124 W combined planning case deposits all science heat inside E in this screen.
    data,h=result(d,[(peak_sun,(20.,80.,24.),None)]*36,[20]*6,20)
    data["lastHourDelta_K"]=(h[-1]-h[-2]).tolist()
    data["sourceUTC"]=peak_sun["time"]
    records.setdefault(d.name,{})["hotStress"]=data
    print("hot",d.name,np.round(h[-1,:2],3),flush=True)

data,h=result(replace(SELECTED,alpha_rad=.30),mission_blocks(),[20]*6,20)
data.update(mission_stats(data,h))
records["D with dusty radiator"]["mission"]=data
for entry in [15.,20.,25.]:
    for terrain in [154.8626876,40.]:
        data,h=result(SELECTED,shadow_blocks(terrain),[entry]*3+[10,-35,-35],20)
        records.setdefault("independentEntrySensitivity",[]).append({"terrain_K":terrain,"entry_C":entry,"result":data})
        print("entry sensitivity",entry,terrain,np.round(h[-1,:2],3),flush=True)

(WORK/"validation_results.json").write_text(json.dumps(records),encoding="utf8")
(WORK/"shadow_trace.json").write_text(json.dumps(shadow_trace),encoding="utf8")
(WORK/"mission_trace.json").write_text(json.dumps(mission_trace),encoding="utf8")
