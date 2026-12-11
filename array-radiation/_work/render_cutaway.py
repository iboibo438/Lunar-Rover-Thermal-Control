from pathlib import Path
import math
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
FONT_DIR = Path("C:/Windows/Fonts")
ink = "#182D3D"
muted = "#40586B"
navy = "#15344A"
hairline = "#D5DEE6"
canvas = Image.new("RGB", (1580, 1010), "#F3F6F8")
draw = ImageDraw.Draw(canvas)


def font(size, bold=False):
    name = "segoeuib.ttf" if bold else "segoeui.ttf"
    return ImageFont.truetype(FONT_DIR / name, size)


def text(pos, content, size=20, color=ink, bold=False, anchor=None):
    draw.text(pos, content, fill=color, font=font(size, bold), anchor=anchor)


def marker(x, y, letter, color):
    draw.ellipse((x-19, y-19, x+19, y+19), fill="#FFFFFF", outline="#FFFFFF", width=3)
    draw.ellipse((x-16, y-16, x+16, y+16), fill=color)
    text((x, y-1), letter, 18, "#FFFFFF", True, "mm")


def edge(points, color="#587286", dotted=False):
    if dotted:
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            length = math.hypot(bx-ax, by-ay)
            if length == 0:
                continue
            for step in range(0, int(length), 10):
                a = step/length
                b = min((step+5)/length, 1)
                draw.line((ax+(bx-ax)*a, ay+(by-ay)*a, ax+(bx-ax)*b, ay+(by-ay)*b), fill=color, width=3)
    else:
        draw.line(points, fill=color, width=3)


def node(cx, cy, width, label, outline):
    draw.rounded_rectangle((cx-width//2,cy-18,cx+width//2,cy+18), radius=8,
                           fill="#FFFFFF", outline=outline, width=2)
    text((cx, cy-1), label, 17, ink, True, "mm")


draw.rectangle((0,0,1580,128), fill=navy)
text((35,23),"PEARY 2028  /  THERMAL PACKAGING",17,"#B7DDEB",True)
text((34,49),"Inside the rover",43,"#FFFFFF",True)
text((1535,88),"CAD v0.2  /  NETWORK v0.3",17,"#D5E5EE",True,"rm")

source = Image.open(HERE.parents[1] / "2026-11-17_rover_thermal_layout_v02" / "_work" / "kernelcad_iso.png").convert("RGB")
crop = (236, 188, 1038, 950)
image_x, image_y = 28, 151
canvas.paste(source.crop(crop), (image_x,image_y))
palette = {"B":"#875613","E":"#006E78","W":"#515F71","R":"#4B6171","C":"#735422","A":"#184B8C"}
for sx,sy,label in [(534,488,"B"),(635,379,"E"),(753,488,"W"),(759,270,"R"),(533,607,"C"),(388,400,"A")]:
    marker(sx-crop[0]+image_x,sy-crop[1]+image_y,label,palette[label])
text((30,928),"Cutaway view shows the bay with selected outer parts hidden.",18,muted)
text((30,957),"+X is forward toward the sampling hardware. +Z is up.",18,muted)

draw.rounded_rectangle((855,151,1547,969), radius=12, fill="#FFFFFF", outline=hairline, width=2)
text((882,175),"THERMAL NODES",19,navy,True)
details = [
    ("E","Electronics box","All protected electronics share one node."),
    ("B","Battery packs","Two aft packs share one node."),
    ("W","Warm box","Insulated shell, floor and roof spreader."),
    ("R","Radiators","Four 15° roof panels, 0.60 m² total active area."),
    ("C","Cold chassis","Frame and wheels below four isolators."),
    ("A","Solar arrays","Three panels supported from the cold chassis."),
]
for i,(key,title,detail) in enumerate(details):
    y = 222 + 58*i
    marker(901,y+1,key,palette[key])
    text((932,y-17),title,19,ink,True)
    text((932,y+9),detail,17,muted)
draw.line((881,569,1518,569), fill=hairline,width=2)
text((882,591),"HEAT PATHS",19,navy,True)

# Internal links are undirected thermal conductances. Dashed paths
# include blanket exchange, rover self-view and radiation to the environment.
edge([(990,666),(1020,666),(1020,693),(1084,693)])
edge([(990,740),(1044,740),(1044,712),(1084,712)])
edge([(1216,703),(1285,703)])
edge([(1150,721),(1150,780)])
edge([(1216,798),(1285,798)])
edge([(1150,816),(1150,860)])
edge([(1150,685),(1150,645),(1250,645)],dotted=True)
edge([(1382,645),(1395,645)],dotted=True)
edge([(1351,685),(1351,672),(1459,672),(1459,663)],dotted=True)
radiation = "#823D83"
edge([(1316,627),(1316,616),(1530,616),(1530,798),(1417,798)],color=radiation,dotted=True)
node(939,666,102,"E  Box",palette["E"])
node(939,740,102,"B  Packs",palette["B"])
node(1150,703,132,"W  Warm box",palette["W"])
node(1351,703,132,"R  Radiators",palette["R"])
node(1150,798,132,"C  Chassis",palette["C"])
node(1351,798,132,"A  Arrays",palette["A"])
node(1150,878,132,"Regolith", "#6B7E8D")
node(1316,645,132,"MLI cover","#6B7E8D")
node(1460,645,130,"Space / terrain","#6B7E8D")
text((1250,686),"LHP",14,muted,True,"mm")
text((1070,751),"Isolators",14,muted,True)
text((1226,769),"Brackets",14,muted,True)
edge([(883,909),(916,909)],color=radiation,dotted=True)
text((926,896),"Array backs ↔ MLI cover radiation",17,radiation,True)
text((882,930),"Other dashed paths show blanket and environment exchange.",16,muted)

canvas.save(HERE.parent / "Peary_2028_Rover_Thermal_Cutaway_v03.png", optimize=True)
