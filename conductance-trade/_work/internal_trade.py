from dataclasses import replace
from pathlib import Path
import json
import numpy as np
from screen_model import BASE, TCV, SOURCE, result, mission_blocks, shadow_blocks, sun_cosines

WORK=Path(__file__).parent
stage2=replace(TCV,off=.05,wc=.04)
stage3=replace(stage2,eps_mli=.015)
peak=max([r for r in SOURCE["rows"] if r["sunlit"]],
         key=lambda r: r["direct"]*np.sum(sun_cosines(np.array(r["sun"]))[6:10]))
options=[
    (stage2,2.),(stage2,3.),(stage2,5.),
    (stage3,3.),(stage3,5.),(stage3,8.),
]
data={}
for base,gbw in options:
    design=replace(base,bew=gbw)
    n,h=result(design,shadow_blocks(),[20,20,20,10,-35,-35],30)
    hot,hh=result(design,[(peak,(20.,80.,24.),None)]*36,[20]*6,40)
    mission,hm=result(design,mission_blocks(),[20]*6,40)
    n_cold,hc=result(design,shadow_blocks(40.),hm[326],30)
    key=f"{base.eps_mli}/{gbw}"
    data[key] = [n,hot,hm[326].tolist(),hm[326:337].min(axis=0).tolist(),n_cold]
    print(key,"B at +20 shadow",round(h[-1,0],2),
          "mission B entry/min",round(hm[326,0],2),round(hm[326:337,0].min(),2),
          "hot B",round(hh[-1,0],2),"40K B",round(hc[-1,0],2),flush=True)
for gew in [5.,8.,10.]:
    design=replace(stage3,ew=gew)
    n,h=result(design,shadow_blocks(),[20,20,20,10,-35,-35],30)
    hot,hh=result(design,[(peak,(20.,80.,24.),None)]*36,[20]*6,40)
    data[f"E/{gew}"]=[n,hot]
    print("E",gew,"cold B,E",np.round(h[-1,:2],2),"hot B,E",np.round(hh[-1,:2],2),flush=True)
(WORK/"internal_trade.json").write_text(json.dumps(data),encoding="utf8")
