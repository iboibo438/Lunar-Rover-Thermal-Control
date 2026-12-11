"""Compare the independent integrated runs and hash the released inputs."""

import argparse
from collections import defaultdict
from csv import DictReader, DictWriter
from hashlib import sha256
import json
from pathlib import Path
import platform

import numpy as np

from model.inputs import illumination_path, project_input


def csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(DictReader(stream))


def load_run(path):
    summary = json.loads((path/"summary.json").read_text(encoding="utf8"))
    nodes = list(summary["cases"][0]["min_C"])
    traces = defaultdict(list)
    for name in ("mission_hourly.csv", "other_cases_hourly.csv"):
        for row in csv_rows(path/name):
            traces[row["case"]].append([int(row["elapsed_h"]), *[float(row[f"T_{n}_C"]) for n in nodes]])
    cases = {case["case"]: case for case in summary["cases"]}
    temperatures = {key: np.array(value) for key, value in traces.items()}
    assert temperatures["mission_nominal"].shape == (361, len(nodes)+1)
    return summary, cases, temperatures


def comparisons(default, bdf, refined):
    _, original, a = default
    _, other, b = bdf
    _, fine, c = refined
    assert a.keys() == b.keys() == c.keys()
    for name, values in a.items():
        np.testing.assert_array_equal(values[:, 0], b[name][:, 0])
        np.testing.assert_array_equal(values[:, 0], c[name][:, 0])
        integrator_delta = float(abs(values[:, 1:]-b[name][:, 1:]).max())
        assert integrator_delta < .001, (name, integrator_delta)
        yield {
            "case": name,
            "radau_vs_bdf_hourly_same_60s_max_delta_K": integrator_delta,
            "radau_30s_vs_60s_hourly_max_delta_K": float(abs(values[:, 1:]-c[name][:, 1:]).max()),
            "radau_30s_vs_60s_stored_minima_max_delta_K": max(
                abs(fine[name]["min_C"][n]-t) for n,t in original[name]["min_C"].items()),
            "radau_60s_heater_Wh": original[name]["heater_Wh"],
            "bdf_60s_heater_Wh": other[name]["heater_Wh"],
            "radau_30s_heater_Wh": fine[name]["heater_Wh"],
        }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    root = Path(__file__).resolve().parent
    p.add_argument("--results", type=Path, default=root/"results")
    p.add_argument("--bdf", type=Path, default=root/"verification"/"bdf_60s")
    p.add_argument("--refined", type=Path, default=root/"verification"/"radau_30s")
    p.add_argument("--baseline-inputs", type=Path, required=True)
    args = p.parse_args()
    default, bdf, fine = [load_run(path) for path in (args.results, args.bdf, args.refined)]
    rows = list(comparisons(default, bdf, fine))
    with (args.results/"solver_convergence.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    energies = csv_rows(args.results/"energy_balance_hourly.csv")
    energy_residual = max(float(r["max_accepted_interval_residual_W"]) for r in energies)
    assert energy_residual < 1.25e-6
    for key, case in default[1].items():
        signed_error = sum(float(r["signed_residual_J"]) for r in energies if r["case"] == key)
        np.testing.assert_allclose(signed_error, case["integrated_energy_residual_J"], atol=1e-6, rtol=0)
    sources = {source.name: source for source in (root/"inputs").iterdir() if source.is_file()}
    illumination = illumination_path()
    requirements = project_input(
        "Peary_2028_Mission_Definition_and_Thermal_Requirements_v06.docx", "01-Mission Definition"
    )
    sources.update({path.name: path for path in (illumination, requirements)})
    inputs = {}
    for name, source in sorted(sources.items()):
        checksum = sha256(source.read_bytes()).hexdigest()
        assert checksum == sha256((args.baseline_inputs/name).read_bytes()).hexdigest()
        inputs[name] = checksum
    assert set(inputs) == {f.name for f in args.baseline_inputs.iterdir() if f.is_file()}
    scripts = [*root.glob("*.py"), *root.glob("model/**/*.py"),
               *root.glob("reports/**/*.py"), *root.glob("tests/**/*.py")]
    doc = {
        "python": platform.python_version(),
        "solvers": default[0]["solvers"],
        "transient_cases": len(rows),
        "steady_cases": len(csv_rows(args.results/"steady_state_results.csv")),
        "mission_hours": default[0]["mission_hours"],
        "maximum_accepted_interval_residual_W": energy_residual,
        "maximum_radau_bdf_difference_K": max(r["radau_vs_bdf_hourly_same_60s_max_delta_K"] for r in rows),
        "inputs_equal_to_baseline_SHA256": inputs,
        "solver_and_test_SHA256": {
            f.relative_to(root).as_posix(): sha256(f.read_bytes()).hexdigest() for f in sorted(scripts)
        },
    }
    (args.results/"verification_manifest.json").write_text(json.dumps(doc, indent=2), encoding="utf8")
    print(f"Verified {len(rows)} transient cases, {doc['steady_cases']} equilibria and {len(inputs)} unchanged inputs.")


if __name__ == "__main__":
    main()
