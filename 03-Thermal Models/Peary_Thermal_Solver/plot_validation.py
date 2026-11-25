"""Create validation figures from CSVs emitted by the repaired solver."""

import argparse
from collections import defaultdict
from csv import DictReader
import json
from pathlib import Path

from PIL import Image, ImageDraw

from plot_mission import font, plot as plot_nominal


INK = "#132f40"
MUTED = "#405d6f"
GRID = "#d9e4e9"
COLORS = ("#146c76", "#b14a27", "#5c4a94", "#2759a0", "#936417", "#85344a")


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(DictReader(stream))


def values(rows, time, column, sign=1.):
    return [(float(row[time]), sign*float(row[column])) for row in rows]


def chart(draw, box, title, units, time_label, series, *, shade=None, limits=()):
    left, top, right, bottom = box
    draw.rounded_rectangle(box, radius=18, fill="white")
    draw.text((left+32, top+20), title, font=font(27, True), fill=INK)
    draw.text((left+32, top+62), units, font=font(18), fill=MUTED)
    x0, x1, y0, y1 = left+92, right-38, top+143, bottom-71
    xs = [x for _, points in series for x, _ in points]
    ys = [y for _, points in series for _, y in points]+[y for _, y in limits]
    lo, hi = min(ys), max(ys)
    padding = .08*(hi-lo) if hi > lo else 1.
    lo, hi = lo-padding, hi+padding
    xlo, xhi = min(xs), max(xs)

    def xx(x):
        return x0+(x-xlo)/(xhi-xlo)*(x1-x0)

    def yy(y):
        return y1-(y-lo)/(hi-lo)*(y1-y0)

    if shade and shade[0] < xhi and shade[1] > xlo:
        a, b = max(shade[0], xlo), min(shade[1], xhi)
        draw.rectangle((xx(a), y0, xx(b), y1), fill="#e8edf8")
    for k in range(5):
        y = lo+(hi-lo)*k/4
        line = yy(y)
        draw.line((x0, line, x1, line), fill=GRID, width=1)
        draw.text((x0-11, line), f"{y:.3g}", font=font(17), fill=MUTED, anchor="rm")
    for k in range(5):
        x = xlo+(xhi-xlo)*k/4
        draw.text((xx(x), y1+12), f"{x:.5g}", font=font(17), fill=MUTED, anchor="mt")
    draw.line((x0, y0, x0, y1, x1, y1), fill=MUTED, width=2)
    for index, (label, points) in enumerate(series):
        color = COLORS[index % len(COLORS)]
        lx = left+32+(index % 3)*(right-left-55)/3
        ly = top+96+(index//3)*25
        draw.line((lx, ly, lx+22, ly), fill=color, width=4)
        draw.text((lx+29, ly), label, font=font(17), fill=INK, anchor="lm")
        draw.line([(xx(x), yy(y)) for x, y in points], fill=color, width=3)
    for label, value in limits:
        y = yy(value)
        for x in range(x0, x1, 15):
            draw.line((x, y, min(x+8, x1), y), fill="#536679", width=2)
        draw.text((x1-8, y-6), label, font=font(16, True), fill=INK, anchor="rb")
    draw.text(((x0+x1)/2, bottom-18), time_label, font=font(18), fill=MUTED, anchor="ms")


def canvas(title, subtitle, height):
    image = Image.new("RGB", (1680, height), "#eff4f7")
    draw = ImageDraw.Draw(image)
    draw.text((38, 24), title, fill=INK, font=font(40, True))
    draw.text((40, 79), subtitle, fill=MUTED, font=font(21))
    return image, draw


def plot_cases(results, ranges, shadow):
    grouped = defaultdict(list)
    for row in read_csv(results/"other_cases_hourly.csv"):
        grouped[row["case"]].append(row)
    image, draw = canvas("Thermal design cases", "Hourly temperatures and workbook limits. Shading marks terrain shadow.", 1040)
    boxes = ((32, 125, 824, 562), (856, 125, 1648, 562), (32, 584, 824, 1021), (856, 584, 1648, 1021))
    hot_key = "hot_operational_dust"
    cold_key = "cold_operational"
    cold_cases = ("cold_survival_40K", "cold_survival_40K_low_bus")

    def band(case, criterion, node, field, label):
        row = next(r for r in ranges if (r["case"], r["criterion"], r["component"]) == (case, criterion, node))
        return label, float(row[field])

    for box, key, title, check, bound in zip(
            boxes[:2], (hot_key, cold_key), ("Hot operation with dust", "Cold operation in sunlight"),
            ("H-OP hot target", "C-OP cold target"), ("upper_limit", "lower_limit")):
        limit = band(key, check, "B", bound, "Battery design target")
        chart(draw, box, title, "Temperature (°C)", "Elapsed case time (h)",
              [(name, values(grouped[key], "elapsed_h", f"T_{node}_C"))
               for name, node in (("Battery", "B"), ("Electronics", "E"), ("Warm box", "W"))], limits=(limit,))
    labels = ("20.00 W per patch", "14.69 W per patch")
    for box, title, stored_name, check in zip(boxes[2:], ("Motors over 40 K terrain", "Arrays over 40 K terrain"),
                         ("M_front_left", "A"), ("Motor survival", "Array temperature screen")):
        limit = band(cold_cases[0], check, stored_name, "lower_limit", "Survival floor")
        if stored_name.startswith("M_"):
            series = [(label, [(float(row["elapsed_h"]), min(float(v) for k, v in row.items()
                                                               if k.startswith("T_M_")))
                               for row in grouped[case]]) for label, case in zip(labels, cold_cases)]
        else:
            series = [(label, values(grouped[case], "elapsed_h", "T_A_C"))
                      for label, case in zip(labels, cold_cases)]
        chart(draw, box, title, "Temperature (°C)", "Elapsed mission time (h)", series, limits=(limit,), shade=shadow)
    image.save(results/"thermal_design_cases.png")


def plot_flows(results, nominal, shadow):
    image, draw = canvas("Heat flow through terrain shadow", "Signed hourly snapshots. Positive external heat enters the rover.", 1500)
    links = read_csv(results/"nominal_signed_links_hourly.csv")
    lower, upper = shadow[0]-6, shadow[1]+9
    sampled = [row for row in nominal if lower <= int(row["elapsed_h"]) <= upper]
    link_window = [row for row in links if lower <= int(row["elapsed_h"]) <= upper]
    for box, title, source, descriptors in [
        ((32, 125, 1648, 565), "Whole-rover energy balance and dominant boundary terms", sampled,
         [("Direct solar", "direct_solar_abs_W", 1), ("Space infrared", "net_IR_to_space_W", -1),
          ("Ground infrared", "net_IR_to_ground_W", -1), ("PV export", "solar_array_electrical_export_W", -1),
          ("Net into rover", "net_heat_into_rover_W", 1)]),
        ((32, 586, 1648, 1026), "Albedo, equipment, heaters and regolith contact", sampled,
         [("Albedo", "albedo_abs_W", 1), ("Equipment", "rover_equipment_dissipation_W", 1),
          ("Patch power", "heater_command_W", 1), ("Regolith contact", "net_conduction_to_ground_W", -1)]),
        ((32, 1047, 1648, 1487), "Conductive and blanket links", link_window,
         [("Battery → warm box", "BW_W", 1), ("Warm box → radiator", "W-R valve_W", 1),
          ("Warm box → blanket", "Warm-box MLI_W", 1), ("Motor → gearbox, all", "M-G_W", 1),
          ("Gearbox → wheel, all", "G-T_W", 1), ("Wheel → terrain, all", "Wheel terrain contact_W", 1)]),
    ]:
        chart(draw, box, title, "Heat rate (W)", "Elapsed mission time (h)",
              [(name, values(source, "elapsed_h", key, sign)) for name, key, sign in descriptors],
              shade=shadow, limits=(("Zero heat flow", 0),))
    image.save(results/"thermal_heat_flows.png")


def plot_energy(results, shadow):
    rows = [r for r in read_csv(results/"energy_balance_hourly.csv") if r["case"] == "mission_nominal"]
    image, draw = canvas("Whole-rover energy conservation", "Stored-energy change minus integrated external heat and internal dissipation.", 615)
    points = [(float(r["elapsed_h"]), float(r["max_accepted_interval_residual_W"])*1e10) for r in rows]
    chart(draw, (32, 125, 1648, 595), "Maximum absolute residual within each mission hour",
          "Power-equivalent residual (×10⁻¹⁰ W)", "Elapsed mission time (h)",
          [("Accepted integration intervals", points)], shade=shadow)
    image.save(results/"thermal_energy_balance.png")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--results", type=Path, default=Path(__file__).resolve().parent/"run")
    results = cli.parse_args().results
    with (results/"summary.json").open(encoding="utf-8") as stream:
        shadow = json.load(stream)["shadow_hours"]
    plot_nominal(results)
    plot_cases(results, read_csv(results/"component_pass_fail.csv"), shadow)
    plot_flows(results, read_csv(results/"mission_hourly.csv"), shadow)
    plot_energy(results, shadow)


if __name__ == "__main__":
    main()
