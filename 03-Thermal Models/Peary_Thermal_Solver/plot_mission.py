"""Render the published v0.6 mission and terrain-shadow temperature traces."""

import argparse
from csv import DictReader
import json
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def font(size, bold=False):
    filename = "segoeuib.ttf" if bold else "segoeui.ttf"
    windows = Path(os.environ.get("WINDIR", "C:/Windows"))/"Fonts"/filename
    return ImageFont.truetype(str(windows) if windows.is_file() else
                              ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"), size)


def plot(results):
    with (results/"mission_hourly.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(DictReader(stream))
    data = json.loads((results/"summary.json").read_text(encoding="utf8"))
    if len(rows) != data["mission_hours"]+1:
        raise ValueError("The hourly CSV and summary are from different runs.")
    first, last = data["shadow_hours"]
    span = int(next(r["elapsed_h"] for r in rows if r["utc"]==data["preheat_start_utc"]))
    end = data["mission_hours"]
    hours = [int(row["elapsed_h"]) for row in rows]
    curves = [
        ("Battery", "#207f76", [float(r["T_B_C"]) for r in rows]),
        ("Motor", "#b5502e", [min(float(v) for k,v in r.items() if k.startswith("T_M_")) for r in rows]),
        ("Gearbox", "#7057a6", [min(float(v) for k,v in r.items() if k.startswith("T_G_")) for r in rows]),
        ("Chassis", "#425467", [float(r["T_C_C"]) for r in rows]),
        ("Solar arrays", "#4387be", [float(r["T_A_C"]) for r in rows]),
        ("Suspension", "#916a25", [min(float(v) for k,v in r.items() if k.startswith("T_S_")) for r in rows]),
        ("Wheels", "#b74767", [min(float(v) for k,v in r.items() if k.startswith("T_T_")) for r in rows]),
    ]
    ink, muted, grid = "#142c3d", "#4b6573", "#dfe9ed"
    terrain, preheat = "#e2e8f5", "#fff3df"
    image = Image.new("RGB", (1600, 890), "#edf3f6")
    draw = ImageDraw.Draw(image)

    def label(x,y,text,size=21,fill=ink,bold=False,anchor="la"):
        draw.text((x,y),text,font=font(size,bold),fill=fill,anchor=anchor)

    label(52,30,"Peary 2028 v0.6 thermal mission",44,bold=True)
    label(53,93,"Four thermostat-controlled gearbox patches in the 360-hour mission",25,muted)
    for x,(name,color,_) in zip((55,244,420,607,792,1025,1255),curves):
        draw.line((x,155,x+35,155),fill=color,width=5)
        label(x+47,155,name,21,anchor="lm")

    for left,title,x0,is_detail in [(50,"Full 360-hour mission",0,False),
                                    (820,"Terrain shadow and recovery",span,True)]:
        draw.rounded_rectangle((left,190,left+730,820),radius=18,fill="white")
        label(left+23,211,title,27,bold=True)
        lo, hi = -156., 35.
        x_l,x_r,y_t,y_b = left+87,left+695,282,688

        def x(hour):
            return x_l+(hour-x0)*(x_r-x_l)/(end-x0)

        def y(temp):
            return y_t+(hi-temp)*(y_b-y_t)/(hi-lo)

        if is_detail:
            draw.rectangle((x(span),y_t,x(first),y_b),fill=preheat)
        draw.rectangle((x(first),y_t,x(last),y_b),fill=terrain)
        for tick in (-150,-100,-50,0):
            pos=y(tick)
            draw.line((x_l,pos,x_r,pos),fill=grid,width=2)
            label(x_l-12,pos,str(tick).replace("-","−"),18,muted,anchor="rm")
        label(x_l-12,y_t+4,"°C",18,muted,True,"rm")
        draw.line((x_l,y_t,x_l,y_b,x_r,y_b),fill=muted,width=2)
        ticks=(span,first,last,348,end) if is_detail else (0,72,144,216,288,end)
        for tick in ticks:
            pos=x(tick)
            draw.line((pos,y_b,pos,y_b+6),fill=muted,width=2)
            label(pos,y_b+11,str(tick),17,muted,anchor="mt")
        for _,color,values in curves:
            points=[(x(h),y(temp)) for h,temp in zip(hours,values) if x0<=h<=end]
            draw.line(points,fill=color,width=4,joint="curve")
        if is_detail:
            label((x(first)+x(last))/2,y_b-17,"Terrain shadow",19,muted,True,"mm")
            label((x(span)+x(first))/2,y_b-17,"Preheat",17,muted,False,"mm")
        label((x_l+x_r)/2,744,"Elapsed mission time (h)",20,muted,anchor="mm")
        bank=data["nominal"]["heater_total_Wh"]/1000
        if not is_detail:
            label(left+24,783,f"Delivered heater energy  {bank:.2f} kWh",21,bold=True)
        else:
            label(left+24,783,"May 4 terrain shadow  09:00–19:00 UTC",20,bold=True)
    label(54,849,"Hourly samples are shown. Reported minima use the thermostat sampling interval.",19,muted)
    image.save(results/"thermal_mission.png")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--results", type=Path, default=Path(__file__).resolve().parent/"run")
    plot(cli.parse_args().results)
