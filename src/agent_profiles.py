"""Summarize benchmark sessions and retain joint draws for sensitivity scenarios."""

from collections import defaultdict
import math
from statistics import median


def load_profiles(shards):
    import pyarrow.parquet as pq

    sessions = set()
    groups = defaultdict(list)
    files = {}
    columns = ["session_id", "benchmark", "agent_cost", "execution_time", "success", "status"]
    for shard in shards:
        rows = pq.read_table(shard.path, columns=columns).to_pylist()
        files[shard.id] = len(rows)
        for row in rows:
            sid = row["session_id"]
            if not sid or sid in sessions:
                raise ValueError(f"Missing or duplicate session_id in {shard.id}")
            sessions.add(sid)
            cost, time = row["agent_cost"], row["execution_time"]
            if not (math.isfinite(time) and time > 0 and math.isfinite(cost)
                    and cost >= 0 and isinstance(row["success"], bool)):
                raise ValueError(f"Invalid session metrics in {shard.id}")
            groups[row["benchmark"]].append(row)

    stats, draws = {}, {}
    for name, rows in groups.items():
        # Keep zero prices in the raw profile, but avoid assuming unknown prices are free.
        priced = [r for r in rows if r["agent_cost"] > 0]
        stats[name] = {
            "sessions": len(rows),
            "success_rate": sum(r["success"] for r in rows) / len(rows),
            "unknown_status": sum(r["status"] == "unknown" for r in rows),
            "median_agent_cost_raw": median(r["agent_cost"] for r in rows),
            "median_execution_time_raw": median(r["execution_time"] for r in rows),
            "priced_sessions": len(priced),
        }
        if priced:
            t = median(r["execution_time"] for r in priced)
            c = median(r["agent_cost"] for r in priced)
            stats[name].update(time_scale=t, cost_scale=c)
            draws[name] = [(r["execution_time"] / t, r["agent_cost"] / c, not r["success"])
                           for r in priced]
    return {"files": files, "benchmarks": stats}, draws
