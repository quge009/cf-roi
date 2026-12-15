"""Paired, resource-unconstrained simulation from BPI paths and Agent profiles."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import random
import xml.etree.ElementTree as ET

import yaml

from src.agent_profiles import load_profiles
from src.dataset_config import CONFIG, load_dataset_config


ROOT = CONFIG.parent


def load_experiment(path=CONFIG / "experiments.yaml"):
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if data["version"] != 1:
        raise ValueError("Unsupported experiment version")
    exp = data["phase1"]
    if not 0 <= exp["manual_review_probability"] <= 1:
        raise ValueError("manual_review_probability must be between 0 and 1")
    for name in ("other", "manual", "ai_check", "manual_review"):
        params = exp["activities"][name]
        seconds, fee = params["seconds"], params["cost_fen"]
        if type(seconds) is not int or type(fee) is not int or min(seconds, fee) < 0:
            raise ValueError(f"Invalid time or fee for {name}")
    for group, rule in exp["targets"].items():
        if set(rule) not in ({"exact"}, {"suffix"}) or not next(iter(rule.values())):
            raise ValueError(f"Expected one exact or suffix rule for {group}")
    return exp


def paths_from_xes(path):
    """Count paths of completed activities, keeping raw lifecycle counts for audit."""
    counts, lifecycle = Counter(), Counter()
    empty = 0
    events = ET.iterparse(path, events=("start", "end"))
    _, root = next(events)
    for phase, trace in events:
        if phase != "end" or trace.tag.rsplit("}", 1)[-1] != "trace":
            continue
        activities = []
        for event in trace.findall("{*}event"):
            fields = {a.get("key"): a.get("value") for a in event}
            state = fields.get("lifecycle:transition", "unmarked").lower()
            lifecycle[state] += 1
            if state in ("complete", "unmarked"):
                activities.append(fields["concept:name"])
        if activities:
            counts[tuple(activities)] += 1
        else:
            empty += 1
        root.clear()
    if not counts:
        raise ValueError(f"No completed activities in {path.name}")
    return counts, {"source_cases": counts.total() + empty, "excluded_empty": empty,
                    "source_paths": len(counts), "lifecycle": dict(lifecycle)}


def simulate(path, targets, scenario, rng, draws, parameters, probability):
    for position, label in enumerate(path, 1):
        if label not in targets:
            yield position, label, label, *parameters["other"]
        elif scenario == "B":
            yield position, label, label, *parameters["manual"]
        else:
            seconds, fee = parameters["ai_check"]
            if draws is None:
                review = rng.random() < probability
            else:
                time_factor, cost_factor, review = rng.choice(draws)
                seconds = max(1, round(seconds * time_factor))
                fee = max(1, round(fee * cost_factor))
            yield position, label, "ai_check", seconds, fee
            if review:
                yield position, label, "manual_review", *parameters["manual_review"]


def write_source(source, size, seed, draws, rw, fw, rule, parameters, probability):
    counts, report = paths_from_xes(source.path)
    labels = {label for path in counts for label in path}
    if "exact" in rule:
        targets = labels & {rule["exact"]}
    else:
        targets = {label for label in labels if label.endswith(rule["suffix"])}
    if not targets:
        raise ValueError(f"No candidate activity for {source.id}")
    samples = counts.elements() if size is None else random.Random(
        f"{seed}:{source.id}:paths"
    ).choices(list(counts), weights=list(counts.values()), k=size)
    rng = random.Random(f"{seed}:{source.id}:review")
    totals = Counter()
    for index, path in enumerate(samples, 1):
        task = f"{source.id}_{index}"
        totals["tasks"] += 1
        totals["affected_tasks"] += bool(targets.intersection(path))
        for scenario in ("B", "A"):
            run = f"{scenario}_{task}"
            elapsed = cost = 0
            for seq, (pos, label, stage, seconds, fee) in enumerate(
                simulate(path, targets, scenario, rng, draws, parameters, probability), 1
            ):
                fw.writerow([run, f"{run}_{seq}", pos, label, stage, elapsed,
                             elapsed + seconds, fee])
                elapsed += seconds
                cost += fee
                if stage in ("ai_check", "manual_review"):
                    totals[stage] += 1
            totals["footprints"] += seq
            rw.writerow([task, scenario, f"{source.workflow}_{scenario}", run,
                         seq, elapsed, cost])
    return {**report, "targets": sorted(targets), **totals}


def generate(out, size, seed, benchmark, dataset, experiment=None):
    exp = experiment or load_experiment()
    parameters = {k: (v["seconds"], v["cost_fen"]) for k, v in exp["activities"].items()}
    probability = exp["manual_review_probability"]
    cfg = load_dataset_config()
    sources = cfg.active_files(role="enterprise_workflow", fmt="xes", file_id=dataset)
    if not sources:
        raise ValueError(f"No enabled XES source for {dataset}")
    profiles, samples = load_profiles(cfg.active_files(role="ai_execution", fmt="parquet"))
    if benchmark != "fixed" and benchmark not in samples:
        raise ValueError(f"Choose fixed or one of {sorted(samples)}")
    draws = samples.get(benchmark)
    for source in sources:
        if source.source_group not in exp["targets"]:
            raise ValueError(f"Missing Phase 1 target for {source.source_group}")
    out.mkdir(parents=True, exist_ok=True)
    reports = {}
    with (out / "runs.csv").open("w", newline="", encoding="utf-8") as runs, (
        out / "footprints.csv"
    ).open("w", newline="", encoding="utf-8") as footprints:
        rw, fw = csv.writer(runs), csv.writer(footprints)
        rw.writerow(["task_id", "scenario", "workflow_version", "run_id",
                     "footprints", "elapsed_s", "execution_cost_fen"])
        fw.writerow(["run_id", "footprint_id", "source_position", "source_activity",
                     "stage", "start_s", "end_s", "cost_fen"])
        for source in sources:
            reports[source.id] = write_source(
                source, size, seed, draws, rw, fw, exp["targets"][source.source_group],
                parameters, probability,
            )
    metadata = {
        "sources": reports, "agent_profiles": profiles, "benchmark": benchmark,
        "seed": seed, "tasks_per_source": size, "parameters_seconds_and_fen": parameters,
        "manual_review_probability": probability if draws is None else None,
        "assumptions": "Synthetic prices and time scales. Serial paths, no queues, fixed outcomes.",
    }
    (out / "scenario.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    experiment = load_experiment()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "generated/phase1/all")
    sampling = parser.add_mutually_exclusive_group()
    sampling.add_argument("--tasks", type=int, default=experiment["tasks_per_source"], help="Sample size per XES source")
    sampling.add_argument("--all-cases", action="store_true", help="Use each eligible trace once")
    parser.add_argument("--dataset", help="Restrict to one configured XES dataset id")
    parser.add_argument("--benchmark", default=experiment["benchmark"], help="fixed or Agent benchmark name")
    parser.add_argument("--seed", type=int, default=experiment["seed"])
    args = parser.parse_args()
    if args.tasks < 1:
        parser.error("--tasks must be positive")
    generate(args.out, None if args.all_cases else args.tasks, args.seed, args.benchmark, args.dataset, experiment)
