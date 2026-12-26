#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Lab only. When each row of a picture is ready, counted in instructions. docs/AHEAD_OF_LIGHT.md.

    profile.py MARKS PROBE_JSON NAME        one game: a JSON line (lab.sh count)
    profile.py --table LABEL=FILE.jsonl...  the tables of the document from such lines
    profile.py --stalls FILE.json [MS...]   the table of the document from ahead-check --stalls,
                                            all of it or only the stalls of these lengths (0.5 3.0)
    profile.py --verdict CORE GAME STATUS PROBE_JSON    one line for lab.sh check

MARKS is what line-count.so wrote for one run of line-probe --lean. Times are
instructions times a cost in ns (0.6, 1.0, 1.3), so they are estimates: a
handheld measures them with core-race.

The panel reads row r of a picture of R rows at  top + r * 15.009 ms / R.  A frame that
starts `head` before `top` has row r ready at  top - head + t[r]. As ahead-screen.h:

  need[way][reach]  the least head so that at the last moment, `edge` before the top row
                    is read, every row is either drawn already or will still be `reach`
                    ahead of the light when it is drawn:
                    max over r of  t[r] + min(edge, reach + GUARD - r*l)
                    way "copy": edge is 0.4 ms. way "flip": the blank and 0.3 ms to ask.
  whole             the same for a finished picture that is copied: t[last] + 0.4

What a stall costs is not worked out here: ahead-check --stalls tries the rules themselves.
"""
import json
import statistics
import struct
import sys

M_FRAME, M_LINE, M_SHOWN, M_DONE, M_INPUT, M_VOID = 1, 2, 3, 4, 5, 6
LINE_MS = 813 / 26e6 * 1e3                        # 31.27 us a panel line
ACTIVE_MS = 480 * LINE_MS                         # 15.009 ms of lit lines
PERIOD_MS = 533 * LINE_MS                         # 16.667 ms
COSTS = (0.6, 1.0, 1.3)                           # ns an instruction
TOLERANCES = (0.0, 2.0, 4.0, 8.0)                 # ms: the reach
EDGE = 0.4                                        # ms: a copy is decided on this long before the top row is read
ASK = 0.3                                         # ms: a flip is asked for this long before the blank
EDGES = {"copy": EDGE, "flip": PERIOD_MS - ACTIVE_MS + ASK}
GUARD = 0.2                                       # ms: a row must be written this long before it is read
ALLOW = 1.5                                       # ms in hand before the commit, as late reading has before its flip
LEAD = 1.5                                        # ms: late reading's spare before the flip (bird-pace.h)


def frames(path):
    data = open(path, "rb").read()
    frame = None
    for tag, value, count in struct.iter_unpack("<IIQ", data):
        if tag == M_FRAME:
            frame = {"start": count, "rows": [], "shown": None, "input": None, "void": False}
        elif frame is None:
            continue
        elif tag == M_INPUT:
            if frame["input"] is None:
                frame["input"] = count - frame["start"]
        elif tag == M_LINE:
            if frame["shown"] is None:              # rows after the picture belong to the next one
                frame["rows"].append((value, count - frame["start"]))
        elif tag == M_VOID:
            frame["void"] = True
            frame["rows"] = []
        elif tag == M_SHOWN:
            if frame["shown"] is None:
                frame["shown"] = count - frame["start"]
        elif tag == M_DONE:
            frame["done"] = count - frame["start"]
            yield frame
            frame = None


def batches(frame, height, cost):
    """(first row, ms when ready) for each run of rows, the rest with the finished picture."""
    shown = frame["shown"] if frame["shown"] is not None else frame["done"]
    out, before = [], 0
    for rows, count in frame["rows"]:
        rows = min(rows, height)
        if rows > before:
            out.append((before, count * cost * 1e-6))
            before = rows
    if before < height:
        out.append((before, shown * cost * 1e-6))
    return out


def need(rows, height, tolerance, edge):
    step = ACTIVE_MS / height
    return max(at + min(edge, tolerance + GUARD - first * step) for first, at in rows)


def centile(values, q):
    if not values:
        return 0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


def three(values, scale=1.0, digits=3):
    return {"p50": round(centile(values, 0.5) * scale, digits), "p99": round(centile(values, 0.99) * scale, digits),
            "max": round(max(values) * scale, digits) if values else 0}


def one(marks, probe_path, name):
    probe = json.loads(open(probe_path).read().strip().splitlines()[-1])
    height = probe["height"]
    all_frames = list(frames(marks))
    out = {"name": name, "core": probe["core"], "height": height, "frames": len(all_frames),
           "whole": sum(1 for f in all_frames if f["rows"] and f["rows"][-1][0] >= height),
           "no_rows": sum(1 for f in all_frames if not f["rows"]),
           "void": sum(1 for f in all_frames if f["void"]),
           "instructions": {"frame": three([f["done"] for f in all_frames], 1, 0),
                            "first_row": three([f["rows"][0][1] for f in all_frames if f["rows"]], 1, 0),
                            "pad": three([f["input"] for f in all_frames if f["input"] is not None], 1, 0)},
           "cost": {}}
    for cost in COSTS:
        curves = [batches(f, height, cost) for f in all_frames]
        picture = [c[-1][1] if not f["rows"] else (f["shown"] or f["done"]) * cost * 1e-6
                   for c, f in zip(curves, all_frames)]
        entry = {"picture": three(picture), "need": {}}
        for way, edge in EDGES.items():
            entry["need"][way] = {str(tolerance): three([need(c, height, tolerance, edge) for c in curves])
                                  for tolerance in TOLERANCES}
        entry["need"]["whole"] = three([p + EDGE for p in picture])
        out["cost"][str(cost)] = entry
    print(json.dumps(out))


def middle(values):
    return statistics.median(values) if values else 0.0


def table(sets):
    """LABEL=FILE pairs. Each file: "b name" lines of the changed core, "a name" of the pinned one."""
    blank = PERIOD_MS - ACTIVE_MS
    today = PERIOD_MS + blank           # read just after one flip, shown at the next
    out = {}
    for label, path in sets:
        hooked, pinned = {}, {}
        for line in open(path):
            if line.strip():
                row = json.loads(line)
                kind, _, name = row["name"].partition(" ")
                (hooked if kind == "b" else pinned)[name] = row
        games = [n for n in hooked if hooked[n].get("frames") and pinned.get(n, {}).get("frames")]
        if not games:
            continue
        work = [pinned[n]["instructions"]["frame"]["p50"] for n in games]
        first = [hooked[n]["instructions"]["first_row"]["p50"] / hooked[n]["instructions"]["frame"]["p50"] for n in games]
        hook = [hooked[n]["instructions"]["frame"]["p50"] / pinned[n]["instructions"]["frame"]["p50"] - 1 for n in games]
        frames_all = sum(hooked[n]["frames"] for n in games)
        entry = {"games": len(games), "frames": frames_all,
                 "by_rows": sum(hooked[n]["whole"] for n in games) / frames_all,
                 "work": middle(work), "work_most": max(work), "first": middle(first),
                 "hook": middle(hook), "hook_most": max(hook), "cost": {}}
        for cost in map(str, COSTS):
            b = [hooked[n]["cost"][cost] for n in games]
            a = [pinned[n]["cost"][cost] for n in games]
            late = [x["picture"]["max"] + LEAD + blank for x in a]
            in_blank = [x["picture"]["max"] + EDGE + ALLOW for x in a]
            ahead = {way: {reach: [x["need"][way][reach]["max"] + ALLOW for x in b]
                           for reach in ("0.0", "2.0", "4.0", "8.0")} for way in EDGES}
            # A game whose slowest picture does not fit a refresh is late with any of these.
            gain = {way: [l - h for l, h in zip(late, ahead[way]["4.0"]) if l <= today] for way in EDGES}
            entry["cost"][cost] = {
                "too_slow": sum(1 for l in late if l > today),
                "picture": middle([x["picture"]["p50"] for x in a]), "slowest": middle([x["picture"]["max"] for x in a]),
                "slowest_most": max(x["picture"]["max"] for x in a),
                "late": middle(late), "in_blank": middle(in_blank),
                "ahead": {way: {reach: middle(values) for reach, values in ahead[way].items()} for way in EDGES},
                "ahead_most": {way: max(ahead[way]["4.0"]) for way in EDGES},
                "gain": {way: (middle(gain[way]), min(gain[way], default=0.0), max(gain[way], default=0.0))
                         for way in EDGES}}
        out[label] = entry
    print("| Console | Games | Work a frame, million instructions (heaviest game) | First row after | The change costs (most) | Pictures handed over row by row |")
    print("| --- | ---: | ---: | ---: | ---: | ---: |")
    for label, e in out.items():
        print("| %s | %d | %.2f (%.2f) | %.0f%% | %.2f%% (%.2f%%) | %.2f%% |" % (
            label, e["games"], e["work"] / 1e6, e["work_most"] / 1e6, e["first"] * 100, e["hook"] * 100,
            e["hook_most"] * 100, e["by_rows"] * 100))
    for cost in map(str, COSTS):
        print()
        print("At %s ns an instruction. From reading the buttons to the light on the top row, ms, middle game:" % cost)
        print()
        print("| Console | A picture takes (its slowest) | Today | Late reading | Ahead with a flip (slowest game) | Gain over late reading (least to most) | Ahead with a copy (slowest game) | Gain (least to most) | Whole picture copied in the blank | With a flip and a reach of 0 / 2 / 8 ms | Games too slow for a refresh |")
        print("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
        for label, e in out.items():
            c = e["cost"][cost]
            most = {way: "%.1f" % v if v <= PERIOD_MS else "over a refresh" for way, v in c["ahead_most"].items()}
            flip, copy = c["ahead"]["flip"], c["ahead"]["copy"]
            print("| %s | %.1f (%.1f) | %.1f | %.1f | %.1f (%s) | %.1f (%.1f to %.1f) | %.1f (%s) | %.1f (%.1f to %.1f) | %.1f | %.1f / %.1f / %.1f | %d |" % (
                label, c["picture"], c["slowest"], today, c["late"], flip["4.0"], most["flip"], *c["gain"]["flip"],
                copy["4.0"], most["copy"], *c["gain"]["copy"], c["in_blank"], flip["0.0"], flip["2.0"], flip["8.0"],
                c["too_slow"]))


def stalls(path, only=()):
    """The table of ahead-check --stalls: pictures a refresh late, and torn ones, for every 100 stalls."""
    told = json.loads(open(path).read())
    print("%d stalls of each length at moments taken by chance, reach %g ms. Pictures that came a refresh late for"
          % (told["stalls"], told["reach_ms"]))
    print("every 100 stalls, and after the stroke the refreshes among them that showed two pictures:")
    print()
    print("| Console | Stall | Late reading | A flip at the last moment | A flip with %g ms in hand | A flip as soon as it can | A copy at the last moment | A copy as soon as it can |"
          % told["far_ms"])
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for console in told["consoles"]:
        for length, v in console["per_100_stalls"].items():
            if only and length not in only:
                continue
            print("| %s | %s ms | %.1f | %s |" % (console["name"], length, v["late_reading"], " | ".join(
                "%.1f / %.2f" % tuple(v[way])
                for way in ("flip_last", "flip_far", "flip_soon", "copy_last", "copy_soon"))))


def verdict(core, game, status, probe_path):
    try:
        d = json.loads(open(probe_path).read().strip().splitlines()[-1])
    except (OSError, ValueError, IndexError):
        print("FAIL %s %s: the changed core gave no result" % (core, game))
        return 1
    ok = status == "0" and d["rows_wrong"] == 0 and d["rows_out_of_order"] == 0 and d["hook"] is True
    print("%s %-16s %-40s same=%s frames=%d by_rows=%d part=%d silent=%d taken_back=%d wrong=%d order=%d" % (
        "ok  " if ok else "FAIL", core, game[:40], "NO" if status == "9" else "yes", d["frames"], d["frames_whole"],
        d["frames_part"], d["frames_silent"], d["frames_void"], d["rows_wrong"], d["rows_out_of_order"]))
    return 0 if ok else 1


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "--stalls":
        stalls(sys.argv[2], sys.argv[3:])
    elif len(sys.argv) > 2 and sys.argv[1] == "--table":
        table([arg.split("=", 1) for arg in sys.argv[2:]])
    elif len(sys.argv) == 6 and sys.argv[1] == "--verdict":
        sys.exit(verdict(*sys.argv[2:6]))
    elif len(sys.argv) == 4:
        one(*sys.argv[1:4])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
