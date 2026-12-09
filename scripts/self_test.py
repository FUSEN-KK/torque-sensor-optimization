"""Exercise the packaged RSM tool and, optionally, solve a bar in licensed MAPDL."""
import argparse
import csv
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


SKILL = Path(__file__).resolve().parents[1]


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def take_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def save_rows(path, rows):
    with path.open("x", encoding="utf-8", newline="") as dest:
        csv_out = csv.DictWriter(dest, list(rows[0]))
        csv_out.writeheader()
        csv_out.writerows(rows)


def run_rsm(root, task, config, filename, *options):
    target = root / filename
    command = [sys.executable, str(SKILL / "scripts/rsm.py"), task, "--config", str(config),
               "--output", str(target), *map(str, options)]
    completed = subprocess.run(command, text=True, encoding="utf-8", capture_output=True, timeout=90)
    if completed.returncode:
        raise RuntimeError(completed.stderr.strip() or completed.stdout.strip())
    return target, json.loads(completed.stdout)


def verify_rsm(root, run_nsga):
    config = {
        "variables": [
            {"name": "width", "low": 8.0, "base": 9.5, "high": 11.0},
            {"name": "depth", "low": 5.0, "base": 5.9, "high": 7.0},
            {"name": "blend", "low": 0.7, "base": 1.0, "high": 1.3},
        ],
        "objectives": {"stiffness": "max", "bridge": "max"},
        "responses": {
            response: {"metric": "absolute", "limit": 1e-8} for response in ("stiffness", "bridge", "peak")
        },
        "constraints": [{"response": "peak", "sense": "<=", "limit": 455.0}],
        "holdout_count": 6,
        "seed": 43,
        "population": 48,
        "generations": 30,
        "domain": "pool",
    }
    config_file = root / "synthetic_config.json"
    write_json(config_file, config)
    design, plan_status = run_rsm(root, "plan", config_file, "synthetic_doe.csv")
    samples = take_rows(design)
    if plan_status["planned_training"] != 16 or plan_status["planned_holdout"] != 6:
        raise RuntimeError("Unexpected DOE counts in the synthetic regression exercise")
    for row in samples:
        x, y, z = (float(row[name]) for name in ("width", "depth", "blend"))
        row.update(
            status="solved",
            stiffness=20 * x - 0.8 * y**2 + 5 * z,
            bridge=4 * y - 0.7 * x + 0.25 * x * z,
            peak=510 - 20 * x + 5 * y**2 - 55 * z,
        )
    data = root / "synthetic_responses_not_fem.csv"
    save_rows(data, samples)
    fit, fit_status = run_rsm(root, "fit", config_file, "synthetic_fit.json", "--data", data)
    if fit_status["rank"] != 10 or not fit_status["validation_passes"]:
        raise RuntimeError("The full quadratic did not recover the synthetic fixture")

    pool = root / "synthetic_pool_not_cad.csv"
    save_rows(pool, [{
        "tag": row["tag"], "cad_status": "verified", "width": row["width"],
        "depth": row["depth"], "blend": row["blend"],
    } for row in samples])
    front, pool_status = run_rsm(root, "search", config_file, "synthetic_pool_front.csv", "--fit", fit, "--pool", pool)
    check_front(front)
    results = {"plan": plan_status, "fit": fit_status, "pool": pool_status}
    if run_nsga:
        config["domain"] = "verified_box"
        nsga = root / "synthetic_box_config.json"
        write_json(nsga, config)
        front, results["nsga"] = run_rsm(root, "search", nsga, "synthetic_nsga_front.csv", "--fit", fit)
        check_front(front)
    return results


def check_front(path):
    rows = take_rows(path)
    if len(rows) < 2 or any(row["status"] != "predicted_requires_fem" or float(row["peak"]) > 455 for row in rows):
        raise RuntimeError("Predicted front failed the synthetic feasibility check")


def verify_mapdl(root, executable, timeout):
    model = root / "mapdl"
    model.mkdir()
    shutil.copyfile(SKILL / "examples/mapdl_torsion.inp", model / "input.inp")
    command = [str(executable.resolve(strict=True)), "-b", "-smp", "-np", "1",
               "-j", "torsion_smoke", "-i", "input.inp", "-o", "solver.out"]
    completed = subprocess.run(command, cwd=model, timeout=timeout, capture_output=True,
                               creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    (model / "launch_stdout.txt").write_bytes(completed.stdout)
    (model / "launch_stderr.txt").write_bytes(completed.stderr)
    log = model / "solver.out"
    result_file = model / "torsion_result.csv"
    rst = model / "torsion_smoke.rst"
    if completed.returncode or not log.is_file() or not rst.is_file() or not result_file.is_file():
        raise RuntimeError(f"MAPDL did not produce a complete solution, exit {completed.returncode}. See {model}")
    out = log.read_text(encoding="ascii", errors="replace")
    if "RUN COMPLETED" not in out or re.search(r"\*{3}\s*ERROR\s*\*{3}", out):
        raise RuntimeError(f"MAPDL reported an error or incomplete run. See {log}")
    row = next(csv.reader(result_file.read_text(encoding="ascii").splitlines()))
    elements, nodes_on_load, angle, reaction = map(float, row)
    exact = 1000 * 60 / (200000 / 2.6 * math.pi * 6**4 / 2)
    angle_err = 100 * abs(angle / exact - 1)
    reaction_err = 100 * abs((reaction + 1000) / 1000)
    if (not all(map(math.isfinite, (elements, nodes_on_load, angle, reaction)))
            or elements <= 0 or nodes_on_load <= 0 or angle_err > 5 or reaction_err > 0.1):
        raise RuntimeError(f"Torsion checks failed. Angle error {angle_err:.6g}%, equilibrium error {reaction_err:.6g}%")
    return {
        "fixture": "solid circular bar, 1000 N mm",
        "elements": int(elements),
        "load_face_nodes": int(nodes_on_load),
        "theta_rad": angle,
        "analytical_rad": exact,
        "theta_error_pct": angle_err,
        "reaction_mz_Nmm": reaction,
        "reaction_error_pct": reaction_err,
        "Kz_Nm_per_rad": 1 / angle,
        "solver_log": str(log),
        "result": str(rst),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Fresh output directory (short ASCII path for MAPDL)")
    parser.add_argument("--nsga", action="store_true", help="Exercise the optional pymoo solver")
    parser.add_argument("--mapdl", type=Path, help="Optional absolute path to the licensed ANSYS executable")
    parser.add_argument("--timeout", default=180, type=int, help="Maximum seconds for the small MAPDL fixture")
    args = parser.parse_args()
    if args.out is None:
        root = Path(tempfile.mkdtemp(prefix="torque-skill-test-"))
    else:
        root = args.out.resolve()
        root.mkdir(parents=True, exist_ok=False)
    if args.mapdl and not str(root).isascii():
        parser.error("Choose a fresh ASCII --out directory for the MAPDL test")
    summary = {
        "numerical": verify_rsm(root, args.nsga),
        "mapdl": verify_mapdl(root, args.mapdl, args.timeout) if args.mapdl else "not_run",
    }
    saved = root / "self_test_results.json"
    write_json(saved, summary)
    print(json.dumps({"results": str(saved), **summary}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
