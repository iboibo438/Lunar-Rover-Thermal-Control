from dataclasses import dataclass, replace
from pathlib import Path
import csv
import json
from math import cos, radians, sin

import numpy as np

WORK = Path(__file__).parent
SOURCE = json.loads((WORK / "model_inputs.json").read_text(encoding="utf8"))
CAP = np.array(SOURCE["capacitance"])
B, E, W, R, C, A = range(6)
SIGMA = 5.670374419e-8
K0 = 273.15
SHADOW_START, SHADOW_END = 326, 336
NAMES = ["B", "E", "W", "R", "C", "A"]
RAD_TILT = radians(15)
NORMALS = np.array([
    [0,0,1], [0,0,-1], [1,0,0], [-1,0,0], [0,1,0], [0,-1,0],
    [0,-sin(RAD_TILT),cos(RAD_TILT)], [0,sin(RAD_TILT),cos(RAD_TILT)],
    [0,-sin(RAD_TILT),cos(RAD_TILT)], [0,sin(RAD_TILT),cos(RAD_TILT)],
    [0,1,0], [0,-1,0], [-1,0,0], [0,-1,0], [0,1,0], [1,0,0], [0,0,0],
])
AREAS = np.array([.8,.8,.48,.48,.6,.6] + [.15]*4 + [.8]*6 + [4.4])
SURFACE_NODES = [R]*4 + [A]*6 + [C]
SOLAR_CELLS = slice(10,13)
# Each side's blanket and array back share reciprocal view-weighted area.
PAIRS = [(4,13,1.,.8,.011,1), (5,14,1.,.8,.011,1), (3,15,.8,1.,.013,0)]
F_PEER = np.zeros((17,17))
F_GROUND = (1-NORMALS[:,2])/2
for (cover,back,_,_,_,_), exchange in zip(PAIRS,SOURCE["pairExchangeArea"]):
    F_PEER[cover,back] = exchange/AREAS[cover]
    F_PEER[back,cover] = exchange/AREAS[back]
# Isolated, parallel plate residuals from integrating rays above and below horizontal.
F_GROUND[[3,4,5,13,14,15]] = [
    .0081065691839557,.0055938695516672,.0055938695516672,
    .1356935125900547,.1356935125900547,.2109736745894874,
]
F_SPACE = 1 - F_GROUND - F_PEER.sum(axis=1)
assert np.all(F_SPACE>=0) and np.all(F_GROUND>=0)
assert np.allclose(F_PEER*AREAS[:,None],(F_PEER*AREAS[:,None]).T)
assert np.allclose(F_GROUND+F_SPACE+F_PEER.sum(axis=1),1)
FRONT_AREA = 2.4


@dataclass(frozen=True)
class Design:
    name: str
    bew: float = 25
    ew: float = 15
    wr: float = 20
    wc: float = .2
    eps_mli: float = .0265
    eps_rad: float = .86
    alpha_rad: float = .20
    off: float | None = None
    close: float = 22
    full: float = 29
    alpha_back: float = .30
    def link(self, wall, radiator):
        delta = wall-radiator
        if self.off is None:
            return self.wr*delta
        # Passive modulating valve surrogate. Low-flow state includes solid bridges.
        fraction = min(1.,max(0.,(wall-K0-self.close)/(self.full-self.close)))
        return self.off*delta+(self.wr-self.off)*fraction*max(0.,delta)


BASE = Design("v03 always on")
TCV = replace(BASE,name="W–R valve only",off=.10)
OTHER = [replace(BASE,name="B–W lower only",bew=2),
         replace(BASE,name="E–W lower only",ew=5),
         replace(BASE,name="W–R fixed resistance",wr=2),
         TCV,
         replace(TCV,name="Ideal W–R cutoff",off=0),
         replace(TCV,name="Valve + lower W–C leak",wc=.04),
         replace(TCV,name="Valve + lower MLI leak",eps_mli=.015),
         replace(TCV,name="Valve + lower B–W",bew=2),
         replace(TCV,name="Valve + lower E–W",ew=5)]


def sun_cosines(sun):
    cosines = np.maximum(0,NORMALS@sun)
    # Project the opposing rectangle back onto the receiving plane.
    for cover,back,width,panel_height,gap,axis in PAIRS:
        for i,height,other_height in [(cover,.6,panel_height),(back,panel_height,.6)]:
            if cosines[i] <= 0:
                continue
            travel = gap/cosines[i]
            shift_side = travel*sun[axis]
            shift_z = travel*sun[2]
            overlap_width = max(0,width-abs(shift_side))
            overlap_height = max(0,min(0,-shift_z)-max(-height,-other_height-shift_z))
            cosines[i] *= 1-overlap_width*overlap_height/AREAS[i]
    cosines[-1] = .10  # Inherited grouped chassis and wheel screening cosine.
    return cosines


class Model:
    def __init__(self, design):
        self.d = design
        alpha = [.40]*6 + [design.alpha_rad]*4 + [.85]*3 + [design.alpha_back]*3 + [.30]
        self.alpha = np.array(alpha)
        eps = np.array([.80]*6+[design.eps_rad]*4+[.85]*6+[.80])
        system = np.eye(17)-(1-eps[:,None])*F_PEER
        self.j_t = np.linalg.solve(system,np.diag(eps*SIGMA))
        irradiation = np.column_stack([F_GROUND,F_SPACE])
        self.j_x = np.linalg.solve(system,(1-eps[:,None])*irradiation)
        leaving = AREAS[:,None]*(np.eye(17)-F_PEER)
        self.l_t = leaving@self.j_t
        self.l_x = leaving@self.j_x - AREAS[:,None]*irradiation
        self.k = design.eps_mli*SIGMA*AREAS[:6]
        self.m_solve = np.linalg.solve(self.l_t[:6,:6]+np.diag(self.k),np.eye(6))
        u_map=np.zeros((11,6))
        for i,node in enumerate(SURFACE_NODES):
            u_map[i,node]=1
        self.u_map = u_map
        m_rhs = -self.l_t[:6,6:]@u_map
        m_rhs[:,W] += self.k
        self.m_t = self.m_solve @ m_rhs
        self.u_t = np.vstack([self.m_t,u_map])
        ext_map=np.zeros((6,11))
        for i,node in enumerate(SURFACE_NODES):
            ext_map[node,i]=1
        self.ext_map=ext_map
        self.lin = -self.ext_map@self.l_t[6:,:]@self.u_t
        self.lin[W,:] = self.k@self.m_t
        self.lin[W,W] -= self.k.sum()

    def environment(self,row,loads,ground_K=None):
        ground_K = row["ground_K"] if ground_K is None else ground_K
        ir = row["ir"] if ground_K == row["ground_K"] else .95*SIGMA*ground_K**4
        ext_ir = np.array([ir,SIGMA*3**4])
        incident = row["direct"]*sun_cosines(np.array(row["sun"]))
        sw = AREAS*self.alpha*(incident+F_GROUND*row["albedo"])
        export = .25*(AREAS[SOLAR_CELLS]@incident[SOLAR_CELLS])
        m_env = self.m_solve @ (sw[:6] - self.l_x[:6]@ext_ir)
        u_env = np.concatenate([m_env,np.zeros(11)])
        bnd = self.ext_map @ (sw[6:] - self.l_x[6:]@ext_ir - self.l_t[6:]@u_env)
        bnd[W] = self.k@m_env
        bnd[A] -= export
        power = np.array([loads[0],loads[1],0.,0.,loads[2],0.])
        return power+bnd,ground_K,ext_ir,sw,export,m_env,power

    def rates(self,t,env,details=False):
        v,ground,ir,sw,export,m_env,power = env
        rates = self.lin@((t*t)**2)+v
        a = self.d.bew*(t[B]-t[W])
        b = self.d.ew*(t[E]-t[W])
        c = self.d.link(t[W],t[R])
        d = self.d.wc*(t[W]-t[C])
        e = .8*(t[C]-ground)
        f = 1.5*(t[C]-t[A])
        rates[B] -= a
        rates[E] -= b
        rates[W] += a+b-c-d
        rates[R] += c
        rates[C] += d-e-f
        rates[A] += f
        if not details:
            return rates/CAP
        u = self.u_t @ ((t*t)**2)
        u[:6] += m_env
        j = self.j_t@u + self.j_x@ir
        net_lw = AREAS@ (F_GROUND*(j-ir[0])+F_SPACE*(j-ir[1]))
        q_mli = self.k@(((t[W]*t[W])**2)-u[:6])
        expected = power.sum()+sw.sum()-export-net_lw-e
        assert abs(rates.sum()-expected) < 3e-10
        return np.array([c,d,q_mli]), abs(rates.sum()-expected)

    def solve(self,blocks,start,step):
        temps=np.array(start,dtype=float)+K0
        assert 3600 % step==0
        hist=[temps-K0]
        ledger=[]
        max_error=0.
        for row,loads,ground in blocks:
            force=self.environment(row,loads,ground)
            boundary,residual=self.rates(temps,force,True)
            max_error=max(max_error,residual)
            avg=np.zeros(3)
            for i in range(3600//step):
                a=self.rates(temps,force)
                b=self.rates(temps+.5*step*a,force)
                c=self.rates(temps+.5*step*b,force)
                d=self.rates(temps+step*c,force)
                temps += step/6*(a+2*b+2*c+d)
                if i % (3600//step//4) == 0:
                    avg+=self.rates(temps,force,True)[0]/4
            ledger.append(avg)
            hist.append(temps-K0)
        return np.array(hist), np.array(ledger), max_error


def schedule(hour):
    if 324<=hour<326 or hour>=336:
        return (5.,25.,0.)  # Communication before shadow and after return to sunlight.
    if SHADOW_START<=hour<SHADOW_END:
        return (0.,5.,0.)
    h=hour%24
    if h<6:
        return (20.,50.,24.)
    if h<9:
        return (20.,80.,0.)  # 30 W science assumed deposited in E for this screen.
    if h<11:
        return (5.,25.,0.)
    if h<19:
        return (10.,40.,0.)
    return (0.,5.,0.)


def mission_blocks(psr=None):
    return [(row,schedule(i),psr if SHADOW_START<=i<SHADOW_END else None)
            for i,row in enumerate(SOURCE["rows"][:-1])]


def shadow_blocks(psr=None):
    return [(row,(0.,5.,0.),psr) for row in SOURCE["rows"][SHADOW_START:SHADOW_END]]


def result(design,blocks,start,step):
    hist,q,error=Model(design).solve(blocks,start,step)
    return {"design":design.__dict__,"entry":hist[0].tolist(),"end":hist[-1].tolist(),
            "min":hist.min(axis=0).tolist(),"max":hist.max(axis=0).tolist(),
            "meanWarmPaths":q.mean(axis=0).tolist(),"globalResidual_W":error},hist


if __name__=="__main__":
    import argparse
    parse=argparse.ArgumentParser()
    parse.add_argument("case",choices=["shadow","mission","hot","sensitivity"])
    args=parse.parse_args()
    screen={}
    # Use a common warm entry and cold exterior to isolate the design change.
    entry=[20,20,20,10,-35,-35]
    if args.case=="shadow":
        for d in [BASE]+OTHER:
            z,h=result(d,shadow_blocks(),entry,30)
            screen[d.name]=z
            print(d.name, np.round(z["end"][:3],2),np.round(z["meanWarmPaths"],1),flush=True)
    if args.case=="mission":
        for d in [BASE,TCV,replace(TCV,name="Valve + lower W–C leak",wc=.04),replace(TCV,name="Valve + lower MLI leak",eps_mli=.015)]:
            z,h=result(d,mission_blocks(),[20]*6,40)
            z["shadowEntry"]=h[326].tolist()
            z["shadowExit"]=h[336].tolist()
            z["shadowMin"]=np.min(h[326:337],axis=0).tolist()
            z["recoveryMax"]=np.max(h[336:361],axis=0).tolist()
            z["lastDay"]=h[360].tolist()
            z["trace"]=h.tolist()
            screen[d.name]=z
            print(d.name,np.round(z["shadowEntry"][:3],2),np.round(z["shadowExit"][:3],2),
                  np.round(z["min"][:2],2),np.round(z["max"][:2],2),flush=True)
    if args.case=="hot":
        rows=[r for r in SOURCE["rows"] if r["sunlit"]]
        peak=max(rows,key=lambda r: r["direct"]*np.sum(sun_cosines(np.array(r["sun"]))[6:10]))
        for d in [BASE]+OTHER:
            # Carry the combined hot allocation for 36 h at the highest radiator
            # incident solar load. This is a fixed design-point asymptote check.
            z,h=result(d,[(peak,(20.,80.,24.),None)]*36,[20]*6,40)
            z["lastHourDeltaK"]=(h[-1]-h[-2]).tolist()
            z["sourceUTC"]=peak["time"]
            screen[d.name]=z
            print(d.name,np.round(z["end"][:3],2),np.round(z["lastHourDeltaK"][:3],3),flush=True)
    if args.case=="sensitivity":
        for wc in [.2,.04]:
            for eps in [.015,.0265,.04]:
                for g_off in [0.,.025,.05,.10,.20]:
                    for tg in [154.8626876,40.]:
                        for t_start in [15.,20.,25.]:
                            d=replace(TCV,wc=wc,eps_mli=eps,off=g_off)
                            z,h=result(d,shadow_blocks(tg),[t_start]*3 + entry[3:],40)
                            screen[f"{wc}/{eps}/{g_off}/{tg}/{t_start}"]=z
        print("Sensitivity points",len(screen),flush=True)
    (WORK/f"{args.case}_results.json").write_text(json.dumps(screen),encoding="utf8")
