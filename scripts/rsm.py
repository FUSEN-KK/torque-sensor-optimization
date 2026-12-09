"""Plan DOE, fit a quadratic to solved samples and search a predicted Pareto front."""
import argparse
import csv
import hashlib
import itertools
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np


def read_json(path):
    with path.open(encoding="utf-8-sig") as stream:
        return json.load(stream)


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def read_csv(path, required):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        columns = reader.fieldnames or []
        if len(set(columns)) != len(columns):
            raise ValueError(f"Duplicate CSV columns in {path}")
        missing = set(required) - set(columns)
        if missing:
            raise ValueError(f"Missing CSV columns in {path}: {', '.join(sorted(missing))}")
        rows = list(reader)
    if any(None in row or None in row.values() for row in rows):
        raise ValueError(f"Ragged CSV row in {path}")
    return rows


def write_csv(path, columns, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        writer.writerows(rows)


def validate_config(cfg):
    variables = cfg["variables"]
    names = [var["name"] for var in variables]
    rules = cfg["responses"]
    objectives = cfg["objectives"]
    constraints = cfg.get("constraints", [])
    low, base, high = [[float(var[key]) for var in variables] for key in ("low", "base", "high")]
    if not names or len(names) != len(set(names)) or set(names).intersection(rules):
        raise ValueError("Variable names must be unique and separate from response names")
    reserved = {"tag", "role", "status", "cad_status"}
    if any(not k or k in reserved for k in [*names, *rules]):
        raise ValueError("Use nonempty variable and response names outside the reserved CSV columns")
    if not np.isfinite([low, base, high]).all() or any(not a < c or not a <= b <= c for a, b, c in zip(low, base, high)):
        raise ValueError("Every variable needs finite low < high and low <= base <= high")
    if not objectives or not set(objectives).issubset(rules) or set(objectives.values()) - {"max", "min"}:
        raise ValueError("Define one or more objectives as response names with 'max' or 'min'")
    for name, rule in rules.items():
        if rule["metric"] not in {"absolute", "relative_pct"} or not np.isfinite(float(rule["limit"])) or float(rule["limit"]) <= 0:
            raise ValueError(f"Invalid metric or limit for {name}")
    for rule in constraints:
        if rule["response"] not in rules or rule["sense"] not in {"<=", ">="} or not np.isfinite(float(rule["limit"])):
            raise ValueError("Constraints need a known response, literal sense <= or >= and finite limit")
    if cfg.get("domain", "pool") not in {"pool", "verified_box"}:
        raise ValueError("Select pool or verified_box as the search domain")
    return names, np.array(low), np.array(base), np.array(high)


def to_coded(x, low, high):
    return (np.asarray(x, dtype=float) - low) / (high - low) * 2.0 - 1.0


def from_coded(x, low, high):
    return (np.asarray(x, dtype=float) + 1) / 2 * (high - low) + low


def terms(names):
    return ["1", *names, *(f"{name}^2" for name in names),
            *(f"{a}*{b}" for a, b in itertools.combinations(names, 2))]


def quadratic(points):
    x = np.atleast_2d(points)
    crosses = [x[:, i] * x[:, j] for i, j in itertools.combinations(range(x.shape[1]), 2)]
    return np.column_stack([np.ones(len(x)), x, x ** 2, *crosses])


def key(x):
    return tuple(np.round(x, 8))


def input_points(rows, names, low, high):
    x = np.array([[float(row[n]) for n in names] for row in rows])
    coded = to_coded(x, low, high)
    if not np.isfinite(coded).all() or np.any(np.abs(coded) > 1.00000001):
        raise ValueError("Measured samples contain a nonfinite value or a coordinate outside the configured bounds")
    return coded


def unique_tags(rows):
    counts = Counter(row["tag"].strip() for row in rows)
    if "" in counts or any(n > 1 for n in counts.values()):
        raise ValueError("CSV needs a unique nonempty tag per row")


def plan(cfg, info, target):
    names, low, base, high = info
    p = len(names)
    if p > 10:
        raise ValueError("Use a custom D-optimal or space-filling design if a full CCD is impractical")
    count = int(cfg.get("holdout_count", 8))
    if count < 1:
        raise ValueError("Plan at least one independent holdout")
    point = tuple(np.zeros(p))
    axes = [tuple(direction * x) for x in np.eye(p) for direction in [-1, 1]]
    corners = itertools.product([-1.0, 1.0], repeat=p)
    labelled = {point: "CENTER"}
    for i, x in enumerate(axes, 1):
        labelled.setdefault(x, f"AX{i:02d}")
    for i, x in enumerate(corners, 1):
        labelled.setdefault(x, f"CCD{i:03d}")
    labelled.setdefault(key(to_coded(base, low, high)), "BASE")

    rng = np.random.default_rng(int(cfg.get("seed", 812)))
    holdouts = np.column_stack([
        (rng.permutation(count) + rng.uniform(0.12, 0.88, count)) / count * 2 - 1
        for _ in names
    ])
    if set(map(key, holdouts)).intersection(map(key, labelled)):
        raise ValueError("Holdout collision. Change the design seed")
    rows = [[tag, "train", "planned", *from_coded(x, low, high)] for x, tag in labelled.items()]
    rows += [[f"V{i:02d}", "holdout", "planned", *from_coded(x, low, high)]
             for i, x in enumerate(holdouts, 1)]
    write_csv(target, ["tag", "role", "status", *names], rows)
    return {"planned_training": len(labelled), "planned_holdout": count,
            "model_coefficients": len(terms(names)), "files": [str(target)]}


def fit(cfg, info, data, target):
    names, low, _base, high = info
    response_names = list(cfg["responses"])
    rows = read_csv(data, ["tag", "role", "status", *names, *response_names])
    unique_tags(rows)
    if {row["role"] for row in rows} - {"train", "holdout", "candidate"}:
        raise ValueError("CSV roles must be train, holdout or candidate")
    usable = [row for row in rows if row["status"] == "solved"]
    train = [row for row in usable if row["role"] == "train"]
    validation = [row for row in usable if row["role"] == "holdout"]
    if not train or not validation:
        raise ValueError("Need solved training rows and solved independent holdout rows")
    x_train = input_points(train, names, low, high)
    x_validation = input_points(validation, names, low, high)
    keys = [key(x) for x in np.concatenate([x_train, x_validation])]
    if len(set(keys)) != len(keys):
        raise ValueError("Duplicate measured geometry within or across the train and holdout sets")
    nt = len(terms(names))
    matrix = quadratic(x_train)
    matrix_validation = quadratic(x_validation)
    rank = int(np.linalg.matrix_rank(matrix))
    if rank != nt:
        raise ValueError(f"Training matrix rank {rank}; full quadratic needs {nt}")
    if len(train) <= nt:
        raise ValueError(f"Need more than {nt} training rows to estimate residuals")

    measured = np.array([[float(row[r]) for r in response_names] for row in train])
    truth = np.array([[float(row[r]) for r in response_names] for row in validation])
    if not np.isfinite(measured).all() or not np.isfinite(truth).all():
        raise ValueError("Solved training and holdout rows need finite response values")
    beta = np.linalg.lstsq(matrix, measured, rcond=None)[0]
    predicted = matrix_validation @ beta
    residual = measured - matrix @ beta
    stats = {}
    for i, name in enumerate(response_names):
        observed = truth[:, i]
        rule = cfg["responses"][name]
        error = predicted[:, i] - observed
        if rule["metric"] == "relative_pct":
            if np.any(observed == 0):
                raise ValueError(f"Zero holdout true value for {name}. Set an absolute validation metric")
            error = error * 100 / np.abs(observed)
        variance = np.sum(np.square(measured[:, i] - measured[:, i].mean()))
        stats[name] = {
            "coefficients": beta[:, i].tolist(),
            "r2": float(1 - np.sum(residual[:, i] ** 2) / variance) if variance else None,
            "metric": rule["metric"],
            "limit": float(rule["limit"]),
            "max_abs_error": float(np.max(np.abs(error))),
            "rmse": float(np.sqrt(np.mean(error ** 2))),
            "passes": bool(np.max(np.abs(error)) <= float(rule["limit"])),
            "holdout": [
                dict(tag=row["tag"], actual=float(a), prediction=float(b), error=float(e))
                for row, a, b, e in zip(validation, observed, predicted[:, i], error)
            ],
        }
    passes = all(stats[n]["passes"] for n, r in cfg["responses"].items() if r.get("required", True))
    result = {
        "engine": "numpy full quadratic",
        "numpy": np.__version__,
        "source": str(data.resolve()),
        "source_sha256": hashlib.sha256(data.read_bytes()).hexdigest(),
        "variables": cfg["variables"],
        "terms": terms(names),
        "rank": rank,
        "condition_number": float(np.linalg.cond(matrix)),
        "train": [row["tag"] for row in train],
        "holdout": [row["tag"] for row in validation],
        "omitted_unresolved": [row["tag"] for row in rows if row["status"] != "solved"],
        "validation_passes": passes,
        "responses": stats,
    }
    write_json(target, result)
    return {"engine": result["engine"], "rank": rank, "condition_number": result["condition_number"],
            "train": len(train), "holdout": len(validation), "validation_passes": passes,
            "failed_responses": [n for n, stat in stats.items() if not stat["passes"]],
            "files": [str(target)]}


def pareto_mask(losses):
    """Keep nondominated rows in minimization space; retain ties at distinct inputs."""
    keep = np.ones(len(losses), dtype=bool)
    for i, row in enumerate(losses):
        if not keep[i]:
            continue
        dominated = np.all(losses >= row, axis=1) & np.any(losses > row, axis=1)
        keep[dominated] = False
    return keep


def nsga_box(names, evaluate, cfg):
    import pymoo
    from pymoo.algorithms.moo.nsga2 import NSGA2
    from pymoo.core.problem import Problem
    from pymoo.optimize import minimize

    class QuadraticProblem(Problem):
        def _evaluate(self, x, out, *args, **kwargs):
            _, losses, gaps = evaluate(x)
            out["F"] = losses
            out["G"] = gaps

    problem = QuadraticProblem(n_var=len(names), n_obj=len(cfg["objectives"]),
                              n_ieq_constr=len(cfg.get("constraints", [])), xl=-1.0, xu=1.0)
    seed = int(cfg.get("seed", 812))
    population = int(cfg.get("population", 128))
    generations = int(cfg.get("generations", 120))
    if population < 4 or generations < 2:
        raise ValueError("Use a population >= 4 and at least two generations for NSGA-II")
    calculated = minimize(problem, NSGA2(pop_size=population), ("n_gen", generations), seed=seed)
    if calculated.X is None:
        raise ValueError("NSGA-II found no feasible prediction")
    x = np.atleast_2d(calculated.X)
    run = dict(engine="pymoo NSGA-II", pymoo=pymoo.__version__, seed=seed, population=population,
               generations=generations, evaluations=int(calculated.algorithm.evaluator.n_eval))
    return x, [f"RSM{i:04d}" for i in range(1, len(x) + 1)], run


def search(cfg, info, fit_path, target, pool):
    names, low, _base, high = info
    model = read_json(fit_path)
    if cfg["variables"] != model["variables"] or model["terms"] != terms(names):
        raise ValueError("The fit and search have different input mappings or bounds")
    rules = cfg["responses"]
    fitted = model["responses"]
    objectives = cfg["objectives"]
    constraints = cfg.get("constraints", [])
    participating = set(objectives) | {r["response"] for r in constraints}
    participating |= {name for name, rule in rules.items() if rule.get("required", True)}
    for name in participating:
        rule = rules[name]
        item = fitted.get(name, {})
        if item.get("metric") != rule["metric"] or item["max_abs_error"] > float(rule["limit"]):
            raise ValueError(f"Response {name} lacks validated accuracy for this search")

    output_names = list(fitted)
    indices = {name: i for i, name in enumerate(output_names)}
    beta = np.array([fitted[n]["coefficients"] for n in output_names]).T
    signs = np.array([-1.0 if wish == "max" else 1.0 for wish in objectives.values()])
    objective_indices = [indices[n] for n in objectives]

    def evaluate(x):
        predictions = quadratic(x) @ beta
        losses = predictions[:, objective_indices] * signs
        gap_columns = []
        for rule in constraints:
            limit = float(rule["limit"])
            signed_gap = predictions[:, indices[rule["response"]]] - limit
            gap_columns.append(signed_gap if rule["sense"] == "<=" else -signed_gap)
        gaps = np.column_stack(gap_columns) if gap_columns else np.empty((len(predictions), 0))
        return predictions, losses, gaps

    if cfg.get("domain", "pool") == "pool":
        if pool is None:
            raise ValueError("Pool search requires --pool containing CAD-verified measured coordinates")
        rows = read_csv(pool, ["tag", "cad_status", *names])
        unique_tags(rows)
        rows = [row for row in rows if row["cad_status"] == "verified"]
        if not rows:
            raise ValueError("No CAD-verified search rows")
        x = input_points(rows, names, low, high)
        tags = [row["tag"] for row in rows]
        run = dict(engine="finite verified pool", pool=str(pool.resolve()), evaluated=len(rows))
    else:
        if pool is not None:
            raise ValueError("Use --pool only in pool search mode")
        x, tags, run = nsga_box(names, evaluate, cfg)

    predicted, losses, gaps = evaluate(x)
    feasible = np.flatnonzero(np.all(gaps <= 0.0, axis=1))
    if not len(feasible):
        raise ValueError("No prediction meets all search constraints")
    front = feasible[pareto_mask(losses[feasible])]
    ordered = sorted(front, key=lambda i: tuple(losses[i]))
    full_x = from_coded(x, low, high)
    write_csv(target, ["tag", "status", *names, *output_names],
              ([tags[i], "predicted_requires_fem", *full_x[i], *predicted[i]] for i in ordered))
    return {**run, "fit": str(fit_path.resolve()), "predicted_pareto_points": len(ordered),
            "files": [str(target)]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    for name in ("plan", "fit", "search"):
        sub = subcommands.add_parser(name)
        sub.add_argument("--config", type=Path, required=True)
        sub.add_argument("--output", type=Path, required=True)
        if name == "fit":
            sub.add_argument("--data", type=Path, required=True)
        if name == "search":
            sub.add_argument("--fit", type=Path, required=True)
            sub.add_argument("--pool", type=Path)
    args = parser.parse_args()
    try:
        cfg = read_json(args.config)
        info = validate_config(cfg)
        if args.command == "plan":
            outcome = plan(cfg, info, args.output)
        elif args.command == "fit":
            outcome = fit(cfg, info, args.data, args.output)
        else:
            outcome = search(cfg, info, args.fit, args.output, args.pool)
    except (ValueError, np.linalg.LinAlgError, KeyError, TypeError, OSError, ImportError) as exc:
        parser.exit(1, f"{args.command}: {exc}\n")
    print(json.dumps(outcome, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
