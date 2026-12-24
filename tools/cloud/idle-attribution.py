#!/usr/bin/env python3
"""Two read-only procfs snapshots; matched thread deltas, not wakeups or energy."""
import argparse
import json
import math
import os
from pathlib import Path


def read(path):
    return path.read_text(errors="replace")


def task_stat(path):
    head, tail = read(path / "stat").rsplit(")", 1)
    tid, name = head.split(" (", 1)
    fields = tail.split()  # field 3 onward
    return int(tid), name, int(fields[19]), int(fields[11]), int(fields[12])


def thread(pid, path):
    a = task_stat(path)
    status = dict(line.split(":", 1) for line in read(path / "status").splitlines() if ":" in line)
    b = task_stat(path)
    if ((a[0], a[2]) != (b[0], b[2]) or b[0] != int(path.name)
            or int(status["Tgid"]) != pid or int(status["Pid"]) != b[0]):
        raise ValueError("identity changed")
    return dict(pid=pid, tid=b[0], starttime=b[2], name=b[1], user_ticks=b[3], system_ticks=b[4],
                voluntary_switches=int(status["voluntary_ctxt_switches"]),
                involuntary_switches=int(status["nonvoluntary_ctxt_switches"]))


def irq_snapshot(proc):
    lines = read(proc / "interrupts").splitlines()
    if not lines:
        return None  # restricted procfs is not zero IRQs
    cpus = lines[0].split()
    if (not cpus or len(set(cpus)) != len(cpus)
            or not all(c.startswith("CPU") and c[3:].isdigit() for c in cpus)):
        raise ValueError("unknown interrupt header")
    rows, omitted = {}, []
    for line in lines[1:]:
        if not line.strip():
            continue
        key, sep, rest = line.partition(":")
        fields = rest.split()
        counts = fields[:len(cpus)]
        if not sep or len(counts) != len(cpus) or not all(x.isdecimal() for x in counts):
            omitted.append(line.strip())
            continue
        key = key.strip()
        if key in rows:
            raise ValueError("duplicate IRQ row")
        rows[key] = dict(label=" ".join(fields[len(cpus):]), counts=list(map(int, counts)))
    return dict(cpus=cpus, rows=rows, omitted=omitted)


def uptime(proc):
    t = float(read(proc / "uptime").split()[0])
    if not math.isfinite(t) or t < 0:
        raise ValueError("invalid uptime")
    return t


def capture(proc):
    boot = read(proc / "sys/kernel/random/boot_id").strip()
    if not boot:
        raise ValueError("empty boot identity")
    start = uptime(proc)
    tasks, omitted = [], []
    for p in sorted(proc.iterdir(), key=lambda p: p.name):
        if not p.name.isdecimal():
            continue
        try:
            tids = sorted((p / "task").iterdir(), key=lambda p: p.name)
        except OSError:
            omitted.append(dict(pid=int(p.name), tid=None, reason="task directory unavailable"))
            continue
        for t in tids:
            if not t.name.isdecimal():
                continue
            try:
                tasks.append(thread(int(p.name), t))
            except (OSError, ValueError, IndexError, KeyError) as e:
                omitted.append(dict(pid=int(p.name), tid=int(t.name), reason=type(e).__name__))
    try:
        irqs = irq_snapshot(proc)
        irq_status = "ok" if irqs is not None else "empty or unavailable"
    except (OSError, ValueError) as e:
        irqs, irq_status = None, type(e).__name__
    end = uptime(proc)
    if boot != read(proc / "sys/kernel/random/boot_id").strip() or end < start:
        raise ValueError("boot changed during capture")
    return dict(schema=1, boot_id=boot, clk_tck=os.sysconf("SC_CLK_TCK"), uptime_begin=start,
                uptime_end=end, tasks=tasks, omitted=omitted, interrupts=irqs, interrupts_status=irq_status)


FIELDS = ("user_ticks", "system_ticks", "voluntary_switches", "involuntary_switches")


def index(s):
    rows = {(r["pid"], r["tid"], r["starttime"]): r for r in s["tasks"]}
    if len(rows) != len(s["tasks"]):
        raise ValueError("duplicate thread identity")
    for r in rows.values():
        if min(r["pid"], r["tid"]) <= 0 or r["starttime"] < 0 or any(r[f] < 0 for f in FIELDS):
            raise ValueError("invalid thread counter")
    return rows


def valid_snapshot(s):
    t0, t1 = s["uptime_begin"], s["uptime_end"]
    return (s["schema"] == 1 and bool(s["boot_id"]) and s["clk_tck"] > 0
            and math.isfinite(t0) and math.isfinite(t1) and 0 <= t0 <= t1)


def compare(a, b):
    if (not valid_snapshot(a) or not valid_snapshot(b) or a["boot_id"] != b["boot_id"]
            or a["clk_tck"] != b["clk_tck"] or b["uptime_begin"] < a["uptime_end"]):
        raise ValueError("snapshots not comparable")
    aa, bb = index(a), index(b)
    matched, invalid = [], []
    for k in sorted(aa.keys() & bb.keys()):
        row = {f: bb[k][f] - aa[k][f] for f in FIELDS}
        if min(row.values()) < 0:
            invalid.append(k)
            continue
        matched.append(dict(pid=k[0], tid=k[1], starttime=k[2], name=bb[k]["name"], **row))
    ia, ib = a["interrupts"], b["interrupts"]
    irq = None
    irq_status = "snapshot unavailable or CPU set changed"
    if ia is not None and ib is not None and ia["cpus"] == ib["cpus"]:
        cpus = ia["cpus"]
        if not cpus or len(set(cpus)) != len(cpus):
            raise ValueError("invalid IRQ CPU inventory")
        ar, br = ia["rows"], ib["rows"]
        changed, skipped = {}, []
        for k in sorted(ar.keys() & br.keys()):
            old, new = ar[k]["counts"], br[k]["counts"]
            if (len(old) != len(cpus) or len(new) != len(cpus)
                    or min(old+new) < 0 or ar[k]["label"] != br[k]["label"]):
                skipped.append(k)
                continue
            d = [y-x for x,y in zip(old, new)]
            if min(d) < 0:
                skipped.append(k)
                continue
            changed[k] = dict(label=br[k]["label"], counts=d)
        irq = dict(cpus=cpus, rows=changed, new=sorted(br.keys()-ar.keys()), gone=sorted(ar.keys()-br.keys()),
                   invalid=skipped, omitted_before=ia["omitted"], omitted_after=ib["omitted"])
        irq_status = "matched reported rows"
    return dict(schema=1, clk_tck=a["clk_tck"],
                elapsed_lower=b["uptime_begin"]-a["uptime_end"],
                elapsed_upper=b["uptime_end"]-a["uptime_begin"], matched=matched, invalid=invalid,
                matched_totals={f: sum(r[f] for r in matched) for f in FIELDS},
                newly_observed=[bb[k] for k in sorted(bb.keys()-aa.keys())],
                no_longer_observed=[aa[k] for k in sorted(aa.keys()-bb.keys())],
                omitted_before=a["omitted"], omitted_after=b["omitted"], interrupts=irq,
                interrupts_status=irq_status,
                caveat="Non-atomic snapshots: new/gone are observations, not confirmed births/exits; "
                       "missing/short-lived tasks not counted. Context switches are not wakeups.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    c = sub.add_parser("capture")
    c.add_argument("--proc", type=Path, default=Path("/proc"))
    d = sub.add_parser("compare")
    d.add_argument("before", type=Path)
    d.add_argument("after", type=Path)
    args = p.parse_args()
    try:
        result = capture(args.proc) if args.action == "capture" else compare(
            json.loads(read(args.before)), json.loads(read(args.after)))
    except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
        p.exit(1, f"idle-attribution: {e}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
