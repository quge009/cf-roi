"""Run independent checks for the pinned Prosimos and tau2 Phase 1 references."""

import csv
import json
import math
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from src.dataset_config import CONFIG, load_dataset_config
from src.reference_data import reference_files
from src.simulate_phase1 import paths_from_xes


def paired_events(trace):
    active = {}
    finished = []
    for event in trace.findall("{*}event"):
        attrs = {x.get("key"): x.get("value") for x in event}
        key = (attrs["concept:name"], attrs["org:resource"])
        stamp = datetime.fromisoformat(attrs["time:timestamp"].replace("Z", "+00:00"))
        phase = attrs["lifecycle:transition"]
        if phase == "start" and key not in active:
            active[key] = stamp
        elif phase == "complete" and key in active:
            start = active.pop(key)
            if stamp < start:
                raise ValueError(f"Negative service time for {key}")
            finished.append((key[0], start, stamp))
        else:
            raise ValueError(f"Ambiguous or unmatched event for {key}")
    if active:
        raise ValueError("Incomplete lifecycle pair")
    return finished


def check_credit(files, out):
    """Replay this fixture's parallel checks, decision and optional feedback loop."""
    model = ET.parse(files["prosimos_model"]).find("{*}process")
    params = json.loads(files["prosimos_parameters"].read_text())
    tasks = {e.get("id"): e.get("name") for e in model.findall("{*}task")}
    profiles = {r["id"]: r["name"] for r in params["resource_profiles"]}
    if tasks != profiles or set(tasks) != {a["task_id"] for a in params["task_resource_distribution"]}:
        raise ValueError("BPMN tasks and Prosimos parameters disagree")
    flows = {e.get("id"): e for e in model.findall("{*}sequenceFlow")}
    probabilities = {}
    for gateway in params["gateway_branching_probabilities"]:
        paths = gateway["probabilities"]
        if not math.isclose(sum(p["value"] for p in paths), 1):
            raise ValueError("Invalid branch probabilities")
        for p in paths:
            edge = flows[p["path_id"]]
            if edge.get("sourceRef") != gateway["gateway_id"]:
                raise ValueError("Invalid gateway mapping")
            probabilities[edge.get("name")] = p["value"]

    log = files["prosimos_log"]
    counts, info = paths_from_xes(log)
    observed = Counter()
    with (out / "credit_replay.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["case", "executions", "reviews", "elapsed_s", "assess_plus_60_s"])
        for i, trace in enumerate(ET.parse(log).getroot().findall("{*}trace"), 1):
            events = paired_events(trace)
            labels = tuple(e[0] for e in events)
            observed[labels] += 1
            if set(labels[:2]) != {"Check credit history", "Check income sources"}:
                raise ValueError(f"Missing parallel check in case {i}")
            durations = [(end - start).total_seconds() for _, start, end in events]
            ready = max(e[2] for e in events[:2])
            allowed = {"Assess application"}
            for name, start, end in events[2:]:
                if name not in allowed or start < ready:
                    raise ValueError(f"Invalid path or join time in case {i}: {name}")
                ready = end
                allowed = {
                    "Assess application": {"Notify rejection", "Make credit offer"},
                    "Notify rejection": {"Receive customer feedback"},
                    "Receive customer feedback": {"Assess application"},
                    "Make credit offer": set(),
                }[name]
            if labels[-1] not in {"Receive customer feedback", "Make credit offer"}:
                raise ValueError(f"Missing terminal activity in case {i}")
            elapsed = max(durations[:2]) + sum(durations[2:])
            assessments = labels.count("Assess application")
            writer.writerow([i, len(events), assessments - 1, round(elapsed, 3),
                             round(elapsed + 60 * assessments, 3)])
    if observed != counts:
        raise ValueError("Phase 1 path reader disagrees with paired lifecycle events")
    total = Counter()
    for path, frequency in observed.items():
        for activity in path:
            total[activity] += frequency
    reviews = total["Assess application"] - counts.total()
    return {**info, "paired_executions": total.total(), "reviews": reviews,
            "branches": {
                "denied": {"configured": probabilities["denied"],
                           "observed": total["Notify rejection"] / total["Assess application"]},
                "review": {"configured": probabilities["decision review requested"],
                           "observed": reviews / total["Receive customer feedback"]}}}


def session_tools(shards):
    """Inspect declared tool names only, without inferring a task ID or action outcome."""
    import pyarrow.parquet as pq

    columns = ["benchmark", "spans.list.element.attributes.gen_ai.tool.definitions"]
    sessions, tools = Counter(), defaultdict(set)
    for d in shards:
        for batch in pq.ParquetFile(d.path).iter_batches(batch_size=16, columns=columns):
            names = batch.column(0).to_pylist()
            for i, name in enumerate(names):
                if not name.startswith("tau2_"):
                    continue
                domain = name.removeprefix("tau2_")
                sessions[domain] += 1
                definitions = {s["attributes"]["gen_ai.tool.definitions"]
                               for s in batch.column(1)[i].as_py() or [] if s["attributes"]}
                for raw in definitions:
                    if raw:
                        for tool in json.loads(raw):
                            title = tool.get("function", tool).get("name")
                            if title:
                                tools[domain].add(title)
    return sessions, tools


def check_tau(files, out, shards):
    sessions, tools = session_tools(shards)
    summary = {}
    with (out / "tau2_tasks.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["domain", "task_id", "splits", "reward_basis", "agent_actions",
                         "user_actions", "expected_agent_tools"])
        for domain in ("airline", "retail", "telecom"):
            task_key = f"tau2_{domain}_tasks"
            split_key = f"tau2_{domain}_split_tasks"
            if task_key not in files or split_key not in files:
                continue
            tasks = json.loads(files[task_key].read_text())
            ids = {t["id"] for t in tasks}
            splits = {k: set(v) for k, v in json.loads(files[split_key].read_text()).items()}
            if len(ids) != len(tasks) or any(v - ids for v in splits.values()):
                raise ValueError(f"Inconsistent {domain} task IDs")
            if splits["train"] & splits["test"]:
                raise ValueError(f"Overlapping {domain} training and test sets")
            expected = set()
            for task in tasks:
                criteria = task["evaluation_criteria"]
                actions = criteria["actions"] or []
                agent = [a["name"] for a in actions if a.get("requestor") != "user"]
                expected.update(agent)
                writer.writerow([domain, task["id"],
                                 "|".join(k for k, v in splits.items() if task["id"] in v),
                                 "|".join(criteria["reward_basis"]), len(agent),
                                 len(actions) - len(agent), "|".join(agent)])
            summary[domain] = {
                "tasks": len(ids), "splits": {k: len(v) for k, v in splits.items()},
                "trace_sessions": sessions[domain], "expected_tools": len(expected),
                "declared_in_traces": sorted(expected & tools[domain]),
                "not_seen_by_exact_name": sorted(expected - tools[domain]),
            }
    return summary


def main(out=CONFIG.parent / "generated/phase1/references"):
    cfg = load_dataset_config()
    groups = reference_files(cfg=cfg)
    out.mkdir(parents=True, exist_ok=True)
    report = {"revisions": {k: cfg.groups[k]["revision"] for k in groups}}
    if "prosimos" in groups:
        report["prosimos"] = check_credit(groups["prosimos"], out)
    if "tau2" in groups:
        shards = cfg.active_files(role="ai_execution", fmt="parquet")
        report["tau2"] = check_tau(groups["tau2"], out, shards)
    (out / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(out / "summary.json")


if __name__ == "__main__":
    main()
