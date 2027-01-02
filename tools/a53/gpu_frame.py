#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""What a picture asks of the graphics chip, from a file that gpu-frame.c wrote.
  gpu_frame.py FILE [--json]
Per picture: jobs of geometry and of pixels (a job of pixels is one pass), time inside the calls that hand them
over, time the program waited for the chip, and how long the chip's two slots were busy. "Chip idle" is the
picture's time minus both busy times, so it is the least the chip stood still: the slots can work at once."""
import json
import struct
import sys

KINDS = {1: "geometry", 2: "pixels", 3: "wait_buffer", 4: "wait_sync", 5: "flip", 6: "picture", 7: "busy_pixels", 8: "busy_geometry"}
EVENT = struct.Struct("<QIBBH")


def read(path):
    data = open(path, "rb").read()
    return [EVENT.unpack_from(data, at) for at in range(0, len(data) - len(data) % EVENT.size, EVENT.size)]


def pictures(events):
    """One dict a picture, between two ends. Events of other threads fall into the picture they start in."""
    events = sorted(events, key=lambda e: e[0])
    out, now, last, busy, sources = [], None, None, {}, set()
    for at, took, kind, source, thread in events:
        name = KINDS.get(kind)
        if name == "picture":
            if now is not None:
                now["ms"] = (at - last) / 1e6
                out.append(now)
            now = {"geometry": 0, "pixels": 0, "call_ms": 0.0, "wait_ms": 0.0, "threads": set()}
            last = at
            sources.add(source)
        elif name in ("busy_pixels", "busy_geometry"):
            # The counter belongs to the picture that just ended: its difference to the one before.
            if name in busy and out:
                out[-1][name + "_ms"] = (took - busy[name]) / 1e3
            busy[name] = took
        elif now is not None and name:
            if name in ("geometry", "pixels"):
                now[name] += 1
                now["call_ms"] += took / 1e6
                now["threads"].add(thread)
            elif name.startswith("wait"):
                now["wait_ms"] += took / 1e6
    for p in out:
        p["threads"] = len(p["threads"])
        if "busy_pixels_ms" in p:
            p["idle_ms"] = max(0.0, p["ms"] - p["busy_pixels_ms"] - p.get("busy_geometry_ms", 0.0))
    return out, sorted(sources)


def spread(values):
    values = sorted(values)
    if not values:
        return None
    pick = lambda share: values[min(len(values) - 1, int(share * len(values)))]
    return {"median": round(pick(0.5), 3), "p95": round(pick(0.95), 3), "worst": round(values[-1], 3)}


def summary(path):
    events = read(path)
    found, sources = pictures(events)
    keys = ("ms", "geometry", "pixels", "call_ms", "wait_ms", "busy_pixels_ms", "busy_geometry_ms", "idle_ms", "threads")
    result = {"pictures": len(found), "events": len(events), "full": len(events) >= 1 << 20,
              "ends_at": ["", "eglSwapBuffers", "page flip"][sources[0]] if len(sources) == 1 else "mixed"}
    for key in keys:
        values = [p[key] for p in found if key in p]
        if values:
            result[key] = spread(values)
    counted = [p for p in found if p.get("busy_pixels_ms") is not None and p["ms"] > 0]
    if counted and sum(p["busy_pixels_ms"] + p.get("busy_geometry_ms", 0) for p in counted) > 0:
        whole = sum(p["ms"] for p in counted)
        result["busy_pixels_pct"] = round(100 * sum(p["busy_pixels_ms"] for p in counted) / whole, 1)
        result["busy_geometry_pct"] = round(100 * sum(p.get("busy_geometry_ms", 0) for p in counted) / whole, 1)
    else:
        result["busy"] = "no counters: write 1 to the chip's profiling file first"
    return result


def main():
    result = summary(sys.argv[1])
    if "--json" in sys.argv:
        print(json.dumps(result))
        return
    print(f"{result['pictures']} pictures, ended by {result['ends_at']}" + (", the record was full" if result["full"] else ""))
    names = {"ms": "a picture, ms", "geometry": "jobs of geometry", "pixels": "jobs of pixels (passes)", "call_ms": "in the hand-over calls, ms",
             "wait_ms": "waiting for the chip, ms", "busy_pixels_ms": "chip busy with pixels, ms", "busy_geometry_ms": "chip busy with geometry, ms",
             "idle_ms": "chip idle at least, ms", "threads": "threads that hand over jobs"}
    print(f"{'':32}{'median':>9}{'p95':>9}{'worst':>9}")
    for key, name in names.items():
        if key in result:
            s = result[key]
            print(f"{name:32}{s['median']:9}{s['p95']:9}{s['worst']:9}")
    for key in ("busy_pixels_pct", "busy_geometry_pct", "busy"):
        if key in result:
            print(key, result[key])


if __name__ == "__main__":
    main()
