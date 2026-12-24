#!/usr/bin/env python3
"""Offline deltas of two matched Panfrost fdinfo snapshots (estimates, not GPU busy time)."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
import re

ENGINES = ("fragment", "vertex-tiler")
UNITS = {f"drm-{prefix}-{engine}": unit for engine in ENGINES
         for prefix, unit in (("engine", "ns"), ("cycles", ""), ("curfreq", "Hz"), ("maxfreq", "Hz"))}


def snapshot(text):
    lines = text.splitlines()
    if not lines or not re.fullmatch(r"BIRD_DRM_SNAPSHOT [0-9]+(?:\.[0-9]+)?", lines[0]):
        raise ValueError("expected monotonic BIRD_DRM_SNAPSHOT header")
    when = Decimal(lines[0].split()[1])
    records, record = [], None
    for line in lines[1:]:
        if not line.strip():
            continue
        if line.startswith("BIRD_DRM_FD "):
            match = re.fullmatch(r"BIRD_DRM_FD (ppsspp|bird-kiosk) ([0-9]+) ([0-9]+)", line)
            if not match:
                raise ValueError("unreviewed process/fd snapshot identity")
            owner, pid, fd = match.groups()
            record = {"owner": (owner, int(pid)), "fd": int(fd), "values": {}}
            records.append(record)
            continue
        if record is None or ":" not in line:
            raise ValueError("expected fdinfo after identity")
        key, raw = line.split(":", 1)
        value = raw.strip()
        if key in record["values"]:
            raise ValueError(f"duplicate fdinfo field {key}")
        if key == "drm-driver":
            if value != "panfrost":
                raise ValueError("not Panfrost")
            record["values"][key] = value
        elif key == "drm-client-id" or key in UNITS:
            unit = UNITS.get(key, "")
            pattern = r"([0-9]+)" + (r"\s+" + re.escape(unit) if unit else "")
            match = re.fullmatch(pattern, value)
            if not match:
                raise ValueError(f"unexpected unit/value for {key}")
            record["values"][key] = int(match[1])
        else:
            raise ValueError(f"unexpected fdinfo field {key}")
    clients, seen = {}, set()
    for record in records:
        owner, fd, values = record["owner"], record["fd"], record["values"]
        if (owner, fd) in seen:
            raise ValueError("repeated process/fd record")
        seen.add((owner, fd))
        if values.get("drm-driver") != "panfrost" or "drm-client-id" not in values:
            raise ValueError("missing driver/client identity")
        client = clients.setdefault(values["drm-client-id"], {"owners": set(), "fds": 0, "values": {}})
        client["owners"].add(owner)
        client["fds"] += 1
        # Shared/duplicate kernel clients can occur on multiple fds. Readings
        # happen sequentially; use the maximum cumulative observation, not sum.
        for key in UNITS:
            if key in values:
                if key.startswith(("drm-engine-", "drm-cycles-")):
                    client["values"][key] = max(values[key], client["values"].get(key, 0))
                else:
                    client["values"][key] = values[key]
    if not clients:
        raise ValueError("no Panfrost client records; counters unobserved")
    return when, clients


def compare(before_text, after_text):
    t0, before = snapshot(before_text)
    t1, after = snapshot(after_text)
    if t1 <= t0 or before.keys() != after.keys():
        raise ValueError("not the same clients in a positive monotonic interval")
    result = []
    for client_id in sorted(before):
        a, b = before[client_id], after[client_id]
        if a["owners"] != b["owners"]:
            raise ValueError("client process identity changed")
        av, bv = a["values"], b["values"]

        def delta(key):
            if key not in av or key not in bv:
                return None
            if bv[key] < av[key]:
                raise ValueError(f"counter regressed: client {client_id}, {key}")
            return bv[key] - av[key]

        engines = {engine: {"estimated_engine_ns": delta(f"drm-engine-{engine}"),
                            "estimated_cycles": delta(f"drm-cycles-{engine}"),
                            "curfreq_hz_before_after": [av.get(f"drm-curfreq-{engine}"), bv.get(f"drm-curfreq-{engine}")],
                            "maxfreq_hz_before_after": [av.get(f"drm-maxfreq-{engine}"), bv.get(f"drm-maxfreq-{engine}")]}
                   for engine in ENGINES}
        result.append({"client_id": client_id, "owners": [list(owner) for owner in sorted(a["owners"])],
                       "shared": len(a["owners"]) > 1, "fds_before_after": [a["fds"], b["fds"]], "engines": engines})
    return {"snapshot_interval_seconds": float(t1 - t0), "clients": result,
            "note": "Single H700 Panfrost device only. Counts are retired-job estimates; IRQ latency/pipelining may inflate them. Engines can overlap. Null means unobserved, not zero. Shared clients are not separately attributable. Neither time nor cycles is exact GPU utilization."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("before", type=Path)
    p.add_argument("after", type=Path)
    args = p.parse_args()
    print(json.dumps(compare(args.before.read_text(), args.after.read_text()), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
