"""Join direct KMS launch observations to clocked bird-bench boots offline."""
from collections import defaultdict
import math
from pathlib import Path
import re
from statistics import median

# The content runner samples /proc/uptime (centiseconds). The observer uses
# CLOCK_BOOTTIME in ms. Keep runner points on their original clock grid.
STAGES = ("session-start", "guard-ready", "contract-ready", "kms-direct",
          "services-start", "services-ready", "provider-start", "provider-returned",
          "cleanup-start", "cleanup-complete")
EVENTS = ("select", "registered", "core", "load", "kms", "joypad", "audio",
          "buffers", "exit", "menu")
EXIT_EVENTS = ("published", "thumbnail", "reaped")
RETURN_PATH = ("exit to state publication", "state to thumbnail",
               "thumbnail to frontend exit", "frontend exit to menu")
SCOPE_TIMES = ("selection to active scope", "session record to active scope",
               "active scope lead over core log")
PATH = ("outstanding at selection", "gate to provider",
        "provider to core log", "core to KMS log", "KMS to audio log", "audio to buffers")


class LogObserver:
    """Read-only helper for a lab harness. Construct before injecting A."""

    markers = {
        "core": b"[Core] Loading dynamic",
        "load": b"Auto-loading save state",
        "kms": b"[KMS] New FB:",
        "joypad": b"Found joypad driver",
        "audio": b"Started synchronous audio driver",
        "state": b"[State] Loading state",
    }

    def __init__(self, path="/var/log/exec.log"):
        self.path = Path(path)
        self.last = self.identity()
        self.events = {}

    def identity(self):
        try:
            st = self.path.stat()
            return st.st_ino, st.st_size, st.st_mtime_ns
        except FileNotFoundError:
            return None

    def poll(self, now):
        # The guarded runner truncates exec.log immediately before provider
        # start. Ignore a previous session and timestamp only fresh bytes.
        current = self.identity()
        if current and current != self.last:
            data = self.path.read_bytes()
            self.last = current
            stamp = now()
            for key, marker in self.markers.items():
                if marker in data:
                    self.events.setdefault(key, stamp)
            if "audio" in self.events and data.count(self.markers["kms"]) >= 3:
                self.events.setdefault("buffers", stamp)
        return "buffers" in self.events


def runner_evidence(log):
    """Use the completed log from bird-return-latency's exact session."""
    # The old "succeeded" line means that the request was made. It can
    # precede both a destructive premature autosave and a failed read.
    requests = list(re.finditer(r'Auto-loading save state from "(.+)" (queued|succeeded)\.', log))
    reads = list(re.finditer(r'\[State\] Loading state "(.+)", (\d+) bytes\.', log))
    saves = list(re.finditer(r'Auto save state to "(.+)" (succeeded|failed)\.', log))
    applied = list(re.finditer(r'\[State\] Resume applied\.', log))
    proof = None
    saved = len(saves) == 1 and saves[0][2] == "succeeded"
    if (len(requests) == len(reads) == 1 and saved
            and requests[0][1] == reads[0][1] == saves[0][1]
            and requests[0].end() <= reads[0].start() < saves[0].start()
            and int(reads[0][2]) > 0
            and not re.search(r'Failed to load state|Resume rejected|Preserving previous automatic state', log)):
        if requests[0][2] == "succeeded" and not applied:
            proof = "legacy-read"
        elif (requests[0][2] == "queued" and len(applied) == 1 and
              reads[0].end() <= applied[0].start() < saves[0].start()):
            proof = "applied"
    # bird-pace.patch prints this at the end of a game that read the pad late.
    pace = re.findall(r"Bird late reading: delay (\d+) us, slowest frame (\d+) us, "
                      r"lead (\d+) us, late flips (\d+)(, no GPU time)?$", log, re.M)
    late = dict(zip(("delay_us", "slowest_us", "lead_us", "late_flips"), map(int, pace[0][:4])),
                blind=bool(pace[0][4])) if len(pace) == 1 else None
    return dict(
        **({"late_reading": late} if late else {}),
        stages=re.findall(r"Bird content stage=([\w-]+) uptime=([.0-9]+)", log),
        frames=re.findall(r"Frames pushed: (\d+), Frames dropped: (\d+)", log),
        settings=re.findall(r"Bird RetroArch settings=(\w+)", log),
        saved=saved, loaded=proof is not None, load_proof=proof)


def ordered(values):
    return (all(type(x) in (int, float) and math.isfinite(x) and x >= 0 for x in values)
            and all(a <= b for a, b in zip(values, values[1:])))


def active_scope(record, token, boot):
    """Decode one atomic read of an active session, independent of the log."""
    if not isinstance(record, str) or not record.endswith("\n"):
        raise ValueError("incomplete scope record")
    lines = record[:-1].split("\n")
    fields = dict(line.split("=", 1) for line in lines)
    prefix = token.rpartition("-")[0]
    unit = fields.get("unit", "")
    invocation = fields.get("invocation_id", "")
    if (len(lines) != 8 or len(fields) != 8 or fields.get("version") != "2"
            or fields.get("boundary") != "systemd-scope" or fields.get("state") != "active"
            or fields.get("session_token") != token or fields.get("boot_id") != boot
            or not re.fullmatch(r"bird-content-" + re.escape(prefix) + r"-[0-9]+\.scope", unit)
            or not re.fullmatch(r"[0-9a-f]{32}", invocation) or invocation == "0"*32
            or fields.get("control_group") != "/system.slice/" + unit):
        raise ValueError("wrong foreground invocation")
    return invocation


def boot_work_overlap(metrics, select, buffers):
    """Conservative overlap of logged service intervals; not CPU or IO use.

    Require a clock observation at/after the measured first launch and
    <=1 ms total possible suspend. Old captures and incomplete service
    invocations supply no bound, not zero. The before/after log times
    are millisecond floors, whereas entry marks use microsecond floors.
    """
    get = lambda name: metrics.get("native_init_" + name)
    low, high, observed, gap = (get(name) for name in (
        "origin_lower_if_unsuspended", "origin_upper_if_unsuspended",
        "clock_observed_boottime", "suspend_gap_upper"))
    if (not ordered([low, high]) or not ordered([0, gap, 1])
            or not ordered([select, buffers, observed])):
        return {}
    low = max(0, low - gap)
    high += gap
    result = {}
    for service, label in (("bird_coldplug", "coldplug"), ("bird_readahead", "readahead")):
        start = get(service + "_start_pid1_relative")
        end = get(service + "_exit_pid1_relative")
        if not ordered([start, end]) or low + end > observed:
            continue
        # Earliest end and latest start yield the guaranteed common
        # interval; latest end and earliest start give a possible bound.
        minimum = max(0, min(buffers, low + end) - max(select, high + start + 1))
        maximum = max(0, min(buffers, high + end + 1) - max(select, low + start))
        result[label + " log overlap lower"] = minimum
        result[label + " log overlap upper"] = maximum
    return result


def intervals(metrics, launch, invocations=None):
    """One state-resume trace. No inference of photon, PCM onset or CPU use."""
    e = launch["events"]
    stages = launch["stages"]
    # The later state-read message can follow the third FB. Require the
    # completed load evidence in the final session log independently.
    marked = any(k in e for k in EXIT_EVENTS)
    required = EVENTS + EXIT_EVENTS if marked else EVENTS
    if (set(e) - {"state"} != set(required)
            or ("state" in e and not ordered([e["load"], e["state"], e["exit"]]))
            or not ordered([e[k] for k in EVENTS])
            or tuple(k for k, _ in stages) != STAGES):
        raise ValueError("incomplete or unordered launch")
    if marked and not ordered([e["exit"], *(e[k] for k in EXIT_EVENTS), e["menu"]]):
        raise ValueError("incomplete or unordered return")
    s = {k: float(t)*1000 for k, t in stages}
    if not ordered(list(s.values())):
        raise ValueError("unordered runner stages")
    offset, inp, usable, storage, app = (metrics[k] for k in (
        "counter_minus_boottime", "input_ready", "usable", "storage_ready", "application_ready"))
    ready = max(storage, app)
    select = e["select"]
    if not (ordered([offset]) and ordered([inp, usable, select])
            and ordered([storage]) and ordered([app]) and select < s["session-start"] + 10
            and ready < s["contract-ready"] + 10
            and select <= s["provider-start"] <= e["core"]
            and e["exit"] < s["provider-returned"] + 10 and s["cleanup-complete"] <= e["menu"]):
        raise ValueError("runner and boot timelines disagree")
    if launch.get("settings", []) not in ([], ["computed"], ["cached"], ["native"], ["direct"]):
        raise ValueError("ambiguous RetroArch settings provenance")
    if not all(launch.get(k) is True for k in ("gamepad", "pcm", "restored", "saved", "loaded")):
        raise ValueError("failed ownership, PCM, return or state check")
    if "load_proof" in launch and launch["load_proof"] not in ("legacy-read", "applied"):
        raise ValueError("missing state load evidence")
    (frames,) = launch["frames"]
    pushed, dropped = map(int, frames)
    if pushed <= 0 or dropped < 0:
        raise ValueError("invalid frame evidence")
    # Independent clocks for readiness and selection converge at the gate.
    # These delays can overlap runner startup. Never sum the ranked rows.
    # The two sides of the gate can overlap. Cut the path at the later
    # of selection and readiness. Absorb <10 ms runner truncation here.
    gate = max(select, ready)
    provider = max(gate, s["provider-start"])
    if provider > e["core"]:
        raise ValueError("core observed before readiness")
    spans = {
        "counter to usable": offset + usable,
        "menu to selection": select - usable,
        "modeled immediate gate": max(0, ready - usable),
        "modeled 2s gate": max(0, ready - usable - 2000),
        "outstanding at selection": gate - select,
        "gate after runner start": max(0, gate - max(select, s["session-start"])),
        "gate to provider": provider - gate,
        "selection to runner": max(0, s["session-start"] - select),
        "runner to contract": s["contract-ready"] - s["session-start"],
        "contract to provider": s["provider-start"] - s["contract-ready"],
        "selection to provider": s["provider-start"] - select,
        "service setup": s["services-ready"] - s["services-start"],
        "provider to core log": e["core"] - provider,
        "core to auto-load log": e["load"] - e["core"],
        "core to KMS log": e["kms"] - e["core"],
        "KMS to joypad log": e["joypad"] - e["kms"],
        "KMS to audio log": e["audio"] - e["kms"],
        "audio to buffers": e["buffers"] - e["audio"],
        "selection to KMS log": e["kms"] - select,
        "selection to buffers": e["buffers"] - select,
        "counter to buffers": offset + e["buffers"],
        "exit to provider return": max(0, s["provider-returned"] - e["exit"]),
        "cleanup": s["cleanup-complete"] - s["cleanup-start"],
        "cleanup to menu": e["menu"] - s["cleanup-complete"],
        "provider return to menu": e["menu"] - s["provider-returned"],
        "exit to menu": e["menu"] - e["exit"],
    }
    if launch.get("index") == 0:
        spans.update(boot_work_overlap(metrics, select, e["buffers"]))
    if marked:
        # Use only the observer's clock. Directory events and pidfd
        # readiness can be delivered together after the underlying work.
        points = [e["exit"], *(e[k] for k in EXIT_EVENTS), e["menu"]]
        spans.update(zip(RETURN_PATH, (b - a for a, b in zip(points, points[1:]))))
    if "scope" in launch:
        scope = launch["scope"]
        if (not isinstance(scope, dict) or
                not ordered([e["registered"], scope.get("observed"), e["exit"]])):
            raise ValueError("invalid active scope observation")
        invocation = active_scope(scope.get("record"), launch["session_token"], launch["boot_id"])
        if invocations is not None:
            identity = launch["boot_id"], invocation
            if identity in invocations:
                raise ValueError("duplicate foreground invocation")
            invocations.add(identity)
        active = scope["observed"]
        # Registration and execution overlap. A negative lead is valid.
        spans.update(zip(SCOPE_TIMES, (active - select, active - e["registered"], e["core"] - active)))
    return spans


def join(boots, launches):
    by_id = {row["boot_id"]: row["metrics"] for row in boots}
    if len(by_id) != len(boots) or not launches:
        raise ValueError("duplicate boot or empty launch capture")
    groups = defaultdict(list)
    seen = set()
    invocations = set()
    previous = {}
    for row in launches:
        boot, token, index = row["boot_id"], row["session_token"], row["index"]
        expected, last = previous.get(boot, (0, 0))
        if (boot not in by_id or type(index) is not int or index != expected or token in seen
                or not re.fullmatch("[0-9a-f]{8}-[0-9]+-[0-9]+", token)
                or token[:8] != boot[:8]):
            raise ValueError("unknown boot, duplicate session or missing launch")
        result = intervals(by_id[boot], row, invocations)
        if row["events"]["select"] <= last:
            raise ValueError("overlapping sessions")
        previous[boot] = index+1, row["events"]["menu"]
        seen.add(token)
        kind = "repeat" if index else "first"
        timing = "pending" if result["outstanding at selection"] else "ready"
        settings = (row.get("settings") or ["unknown"])[0]
        groups[kind, timing, settings].append(result)
    return groups


def report(bench, boots, launches):
    # A runtime sample needs one verified clock anchor per boot. It
    # cannot establish a boot distribution, even with many launches.
    bench.validate_boot_samples(boots)
    groups = join(boots, launches)
    print(f"{len(boots)} clock anchors, {len(set(r['boot_id'] for r in launches))} boots with launch traces")
    for (kind, timing, settings), rows in sorted(groups.items()):
        if kind == "first":
            kind = "first observed"
        print(f"{kind}, {timing}, settings={settings}, n={len(rows)}. Software observations, median [min, max] ms")
        if any("coldplug log overlap lower" in r or "readahead log overlap lower" in r for r in rows):
            print("Boot-work overlap bounds refer to logged service lifetime, not contention or CPU work.")
        for key in rows[0]:
            if not all(key in r for r in rows):
                continue
            values = [r[key] for r in rows]
            print(f"{key:29} {median(values):10.2f} [{min(values):.2f}, {max(values):.2f}]")
        worst = max(rows, key=lambda row: row["selection to buffers"])
        print("Longest selection to buffers, disjoint spans in descending order (ms)")
        for key in sorted(PATH, key=worst.get, reverse=True):
            print(f"{key:29} {worst[key]:10.2f}")


def matched_report(bench, boots, launches, design):
    """Check a planned block comparison within one boot, including its lead-in."""
    bench.validate_boot_samples(boots)
    join(boots, launches)  # Reject overlaps, gaps and failed sessions before slicing.
    start, boot = design["start"], design["boot_id"]
    blocks, control = design["blocks"], design["control"]
    if (type(start) is not int or start < 1 or not isinstance(blocks, list) or not blocks
            or not isinstance(control, str) or not isinstance(blocks[0], list)):
        raise ValueError("expected repeat launches and a control")
    modes = blocks[0]
    if (len(modes) < 2 or control not in modes or
            any(not isinstance(m, str) or not re.fullmatch(r"[\w.-]+", m) for m in modes) or
            len(set(modes)) != len(modes)):
        raise ValueError("invalid launch modes")
    for block in blocks:
        if (not isinstance(block, list) or len(block) != len(modes) or
                any(m not in block for m in modes)):
            raise ValueError("each block must contain every mode exactly once")
    for column in zip(*blocks):
        if len({column.count(m) for m in modes}) != 1:
            raise ValueError("unbalanced launch positions")
    rows = [r for r in launches if r["boot_id"] == boot][start:start+len(blocks)*len(modes)]
    if [r.get("mode") for r in rows] != [m for b in blocks for m in b]:
        raise ValueError("recorded launches do not match the planned order")
    metrics = next(b["metrics"] for b in boots if b["boot_id"] == boot)
    series = {m: [] for m in modes}
    settings = {}
    frames = {m: [0, 0] for m in modes}
    memory = any("totals" in r.get("mem", {}) for r in rows)
    marked = any("published" in r["events"] for r in rows)
    scoped = any("scope" in r for r in rows)
    for row in rows:
        mode = row["mode"]
        spans = intervals(metrics, row)
        provider = row.get("settings") or []
        if (spans["outstanding at selection"] or not provider or
                provider[0] != settings.setdefault(mode, provider[0])):
            raise ValueError("pending or mixed settings in a repeat comparison")
        sample = {k: spans[k] for k in (
            "selection to buffers", "exit to menu", "selection to provider", "service setup",
            "provider to core log", "core to KMS log", "KMS to audio log", "audio to buffers",
            "exit to provider return", "cleanup", "cleanup to menu")}
        if marked:
            if "published" not in row["events"]:
                raise ValueError("mixed return instrumentation")
            sample.update((key, spans[key]) for key in RETURN_PATH)
        if scoped:
            if "scope" not in row:
                raise ValueError("mixed registration instrumentation")
            sample.update((key, spans[key]) for key in SCOPE_TIMES)
        if memory:
            mem = row.get("mem", {})
            for field in ("Pss", "Anonymous"):
                total = mem.get("totals", {}).get(field)
                members = mem.get("processes") or {}
                if (type(total) is not int or total < 0 or not members or
                        total != sum(int(p[field]) for p in members.values())):
                    raise ValueError("incomplete scope memory evidence")
                sample[field + " KiB"] = total
        series[mode].append(sample)
        for i, value in enumerate(row["frames"][0]):
            frames[mode][i] += int(value)

    def summary(values):
        return dict(median=median(values), low=min(values), high=max(values))

    result = {}
    for mode, samples in series.items():
        measured, paired = {}, {}
        for key in samples[0]:
            measured[key] = summary([s[key] for s in samples])
            if mode != control:
                paired[key] = summary([s[key] - ref[key] for s, ref in zip(samples, series[control])])
        result[mode] = dict(settings=settings[mode], pushed=frames[mode][0],
                            dropped=frames[mode][1], measured=measured, paired=paired)
    return dict(boot_id=boot, start=start, n_per_mode=len(blocks), control=control,
                units="ms unless marked, paired is mode minus same-block control", modes=result)


def pacing(trace, launch):
    """Direct KMS lab trace. Pair with one already checked launch by time."""
    from bisect import bisect_left
    from statistics import quantiles

    lines = trace.splitlines()
    if not lines or lines[-1] != f"end {len(lines)-1}" or len(lines) > 32769:
        raise ValueError("incomplete or oversized RetroArch trace")
    events = launch["events"]
    points = defaultdict(list)
    for line in lines[:-1]:
        kind, ns = line.split()
        ms = int(ns) / 1e6
        if len(kind) != 1 or kind not in "SQDAPWIX" or not events["select"] <= ms <= events["menu"]:
            raise ValueError("wrong session or failed display operation")
        points[kind].append(ms)
    for values in points.values():
        values.sort()
    (start,) = points["S"]
    (frames,) = launch["frames"]
    pushed, dropped = map(int, frames)
    submitted, dispatched = points["Q"], points["D"]
    audio = sorted(points["A"] + points["P"] + points["W"])
    if (not audio or len(dispatched) < 3 or len(submitted) != len(dispatched)
            or not ordered([start, events["core"]])
            or any(q > d for q, d in zip(submitted, dispatched))
            or not all(launch.get(k) is True for k in ("pcm", "gamepad", "saved", "loaded", "restored"))):
        raise ValueError("missing audio, ownership or unpaired KMS events")
    buttons = launch["buttons"]
    if not buttons or not ordered([events["select"], *buttons, events["exit"]]) or len(buttons) != len(points["I"]):
        raise ValueError("missing or additional input events")
    reads, following, waits = [], [], []
    for inject, read in zip(buttons, points["I"]):
        i = bisect_left(submitted, read)
        if read < inject or i >= len(submitted) or read >= events["exit"]:
            raise ValueError("unmatched input or no following submission")
        reads.append(read - inject)
        following.append(dispatched[i] - inject)
        waits.append(dispatched[i] - read)
    # A final event may drain during exit. Retain those intervals separately.
    gaps, drain = [], []
    for a, b in zip(dispatched, dispatched[1:]):
        (gaps if b <= events["exit"] else drain).append(b - a)
    late_reading = launch.get("late_reading")
    if late_reading and late_reading["blind"]:
        raise ValueError("late reading had no GPU time, so it never delayed")
    if len(gaps) < 2 or audio[0] >= events["exit"] or pushed < 1 or dropped < 0:
        raise ValueError("insufficient playback")
    # One picture may be a refresh at 60 Hz, two at 120 or a PAL one at 50, so
    # the session's own usual interval says what is late.
    usual = median(gaps)
    late = 1.5 * usual
    # Cold starts can stall just after the first buffers. Report the start
    # of the first short run separately. Never label it playable content.
    continuous = next((dispatched[i] for i in range(len(gaps) - 10)
                       if dispatched[i] >= audio[0] and max(gaps[i:i+11]) <= late), None)
    q = quantiles(gaps, n=100, method="inclusive")
    return {
        "select_to_runtime_ms": start - events["select"],
        "select_to_audio_write_ms": audio[0] - events["select"],
        "select_to_dispatch_ms": dispatched[0] - events["select"],
        "select_to_both_ms": max(audio[0], dispatched[0]) - events["select"],
        "select_to_cadence_ms": continuous - events["select"] if continuous is not None else None,
        "dispatches": len(dispatched), "pushed": pushed, "dropped": dropped,
        "alsa_epipe": len(points["X"]), "interval_ms_p50_p95_p99_max": [q[49], q[94], q[98], max(gaps)],
        "drain_intervals_ms": drain,
        "usual_interval_ms": usual, "late_intervals": sum(g > late for g in gaps),
        "injection_to_read_ms": reads, "injection_to_next_queued_dispatch_ms": following,
        "read_to_next_queued_dispatch_ms": waits, "late_reading": late_reading,
    }


def runtime(inventory, launch):
    """Compare executable mappings in a shared isolated root with the declared ELF graph."""
    if not isinstance(launch, list):
        return _process(inventory, launch)[0]
    if not launch or any(row["root"] != launch[0]["root"] for row in launch):
        raise ValueError("need contemporaneous processes from one root")
    files = inventory["files"]
    reports, seen, shared = [], set(), set()
    for row in launch:
        report, mapped = _process(inventory, row)
        reports.append(report)
        shared.update(seen & mapped)
        seen.update(mapped)
    total = sum(files[name]["size"] for name in seen)
    return dict(processes=reports, mapped=len(seen), mapped_file_bytes=total,
                shared=sorted(shared), unobserved=sorted(inventory["needed"].keys() - seen),
                double_counted_bytes=sum(r["mapped_file_bytes"] for r in reports) - total)


def _process(inventory, launch):
    root, exe, maps = launch["root"], launch["exe"], launch["maps"]
    if (not isinstance(root, str) or not root.startswith("/") or root.endswith("/")
            or ".." in Path(root).parts or str(Path(root)) != root
            or not isinstance(maps, list) or not maps or len(set(maps)) != len(maps)
            or exe not in maps or any(not path.startswith(root + "/") for path in maps)):
        raise ValueError("ambiguous process root or external executable mapping")
    edges = inventory["needed"]
    files = inventory["files"]
    mapped = {path[len(root)+1:] for path in maps}
    entry = exe[len(root)+1:]
    if (not mapped <= edges.keys() or not edges.keys() <= files.keys()
            or any(Path(path).is_absolute() or ".." in Path(path).parts or str(Path(path)) != path
                   for path in edges)):
        raise ValueError("undeclared ELF or invalid path")
    for name, deps in edges.items():
        if (not isinstance(deps, list) or not set(deps) <= edges.keys()
                or (name in mapped and not set(deps) <= mapped)):
            raise ValueError("incomplete dependency graph or mapping")
    # Avoid double counting shared leaves, including cycles through libc.
    linked, stack = set(), [entry]
    while stack:
        name = stack.pop()
        if name not in linked:
            linked.add(name)
            stack.extend(edges[name])
    extra = mapped - linked
    return dict(entry=entry, direct=len(set(edges[entry])), linked=len(linked),
                mapped=len(mapped), outside_link_graph=sorted(extra),
                unobserved=sorted(edges.keys() - mapped),
                mapped_file_bytes=sum(files[path]["size"] for path in mapped),
                outside_link_file_bytes=sum(files[path]["size"] for path in extra)), mapped


def matches_silence(samples, digest):
    """Compare a replay digest with that many zeroed stereo S16 frames."""
    # Each zero byte just multiplies the FNV-1a accumulator. Check old
    # recordings too, without touching the core or scanning the PCM again.
    modulus = 1 << 64
    zero = 14695981039346656037 * pow(1099511628211, 4 * samples, modulus)
    return digest == f"{zero % modulus:016x}"


def core_report(trace):
    """Require same-build and cross-build replay before comparing isolated runs."""
    import json
    signatures = {}
    timing = []
    for line in trace.splitlines():
        core, mode, owner, before, after, raw = line.split("\t")
        row = json.loads(raw)
        counts = tuple(row[k] for k in ("frames", "state_bytes", "format", "pixels", "samples"))
        if (any(type(n) is not int for n in counts) or counts[0] != 240
                or counts[2] not in (0, 1, 2) or min(counts[1], *counts[3:]) <= 0):
            raise ValueError("invalid callback counts")
        if mode == "time":
            if owner != "reference" or min(int(before), int(after), row["run_ns"], row["maxrss_kib"]) <= 0:
                raise ValueError("invalid timing control")
            timing.append((core, counts, int(before), int(after), row["run_ns"], row["maxrss_kib"]))
            continue
        key = (core, mode, owner)
        hashes = row["video"], row["audio"]
        if key in signatures or not all(re.fullmatch("[0-9a-f]{16}", h) for h in hashes):
            raise ValueError("invalid or repeated signature")
        signatures[key] = counts, hashes
    cores = ("reference", "source")
    expected = {(c, "reset", "none") for c in cores} | {(c, "write", c) for c in cores}
    expected |= {(c, "read", s) for c in cores for s in cores}
    if set(signatures) != expected:
        raise ValueError("incomplete cross-load controls")
    groups = {}
    for (_, mode, _), signature in signatures.items():
        if groups.setdefault(mode, signature) != signature:
            raise ValueError(f"{mode} signature mismatch")
    # A different allocation or callback count alone cannot prove a restore.
    if groups["reset"][1] == groups["read"][1]:
        raise ValueError("cannot distinguish load from reset")
    if [t[0] for t in timing] != ["reference", "source", "source", "reference"] * 3:
        raise ValueError("expected three complete ABBA groups")
    if any(t[1] != groups["read"][0] for t in timing):
        raise ValueError("timed output counts differ from replay")
    result = {"signatures": groups, "continuous_equals_reload": groups["write"] == groups["read"],
              "silence_matches": sorted(mode for mode, (counts, hashes) in groups.items()
                                        if matches_silence(counts[4], hashes[1])),
              "endpoint_khz": sorted({f for t in timing for f in t[2:4]})}
    for core in cores:
        rows = [r for r in timing if r[0] == core]
        result[core] = {"n": len(rows)}
        for name, column, scale in (("run_ms", 4, 1000000), ("maxrss_kib", 5, 1)):
            values = [r[column] / scale for r in rows]
            result[core][name] = dict(median=median(values), low=min(values), high=max(values))
    return result


def reader_report(trace):
    """Compare isolated engine runs only when output and clock agree."""
    import json
    rows = [json.loads(line) for line in trace.splitlines()]
    order = "".join({"control": "A", "src": "B"}.get(r["app"], "?") for r in rows)
    if not re.fullmatch("(?:ABBA|BAAB)+", order):
        raise ValueError("expected complete ABBA or BAAB reader blocks")
    clocks = {int(r["khz"]) for r in rows}
    if len(clocks) != 1 or min(clocks) <= 0:
        raise ValueError("unmatched reader clock")
    # The reference rendering is fixed by tools/system/check-reader.lua.
    digest = "394bb24cae063e6bdc7f66fb62f97b9ad548021935a0aee50742afe4cfba790f"
    if any(r["pixels"] != digest for r in rows):
        raise ValueError("unexpected page raster")
    result = dict(pixels=digest, start_khz=clocks.pop(), order=order)
    for variant in ("control", "src"):
        group = [r for r in rows if r["app"] == variant]
        result[variant] = {"n": len(group)}
        for field, name in (("ns", "elapsed_ms"), ("maxrss", "maxrss_kib"),
                            ("minflt", "minor_faults"), ("majflt", "major_faults")):
            values = [r[field] for r in group]
            if any(type(v) is not int or v < int(field in ("ns", "maxrss")) for v in values):
                raise ValueError(f"invalid reader {field}")
            if field == "ns":
                values = [v / 1e6 for v in values]
            result[variant][name] = dict(median=median(values), low=min(values), high=max(values))
    return result


def pad_report(trace):
    """Separate frontend CPU demand from wall time and retain the slowest run."""
    import json
    rows = [json.loads(line) for line in trace.splitlines()]
    order = "".join(r["arm"] for r in rows)
    if len(order) != len(rows) or not re.fullmatch("(?:abba|baab)+", order):
        raise ValueError("expected complete abba or baab controller blocks")
    for row in rows:
        for field in ("ns", "cpu", "maxrss", "minflt", "majflt", "opens", "h700", "khz", "end"):
            value = row[field]
            if type(value) is not int or value < int(field in ("ns", "cpu", "maxrss", "khz")):
                raise ValueError(f"invalid controller {field}")
        if row["khz"] != rows[0]["khz"] or row["khz"] != row["end"]:
            raise ValueError("unmatched controller clock")
        if row["opens"] != row["h700"] or row["opens"] != int(row["arm"] == "a"):
            raise ValueError("unexpected profile lookup")
    def spread(values):
        return dict(median=median(values), low=min(values), high=max(values))

    result = dict(order=order, khz=rows[0]["khz"])
    for arm in "ab":
        group = [r for r in rows if r["arm"] == arm]
        slow = max(group, key=lambda r: r["ns"])
        result[arm] = dict(n=len(group), slowest=slow,
                           elapsed_ms=spread([r["ns"] / 1e6 for r in group]),
                           cpu_ms=spread([r["cpu"] / 1e6 for r in group]),
                           maxrss_kib=spread([r["maxrss"] for r in group]),
                           minor_faults=spread([r["minflt"] for r in group]),
                           major_faults=spread([r["majflt"] for r in group]))
    # Matched differences protect against drift between warm blocks.
    for field in ("ns", "cpu"):
        result[field + "_delta_ms"] = spread([
            sum(r[field] * (1 if r["arm"] == "b" else -1) for r in rows[i:i+4]) / 2e6
            for i in range(0, len(rows), 4)])
    return result


def settings_report(trace):
    """Isolated GB setup. A miss and its hit must use the same effective inputs."""
    import json
    rows = [json.loads(line) for line in trace.splitlines()]
    order = "".join({"old": "A", "new": "B"}.get(r["variant"], "?") for r in rows[::2])
    if len(rows) % 2 or not re.fullmatch("(?:ABBA|BAAB)+", order):
        raise ValueError("incomplete settings blocks")
    digest = "6f22e5b7c5637310237f5563858c2633cb9f44565b791ecab9f0b719becdbd0a"
    # The later, exact-key control already has one scaling producer. Its
    # independently reviewed fixture includes all retained preference lines.
    ordered = "abc0b7430f8dd56903ccd5ad64efdecb55ec9052c0ae8b70c3a98f2ec61cb5ed"
    if rows[0]["digest"] == ordered:
        digest = ordered
    empty, disabled = 'video_ctx_scaling = ""', 'video_ctx_scaling = "false"'
    conditions = rows[0]["before"][:3]
    if len(conditions) != 3 or conditions[0] != "0" or int(conditions[1]) <= 0 or conditions[2] != "4":
        raise ValueError("expected closed CPU0 settings screen")
    for miss, hit in zip(rows[::2], rows[1::2]):
        if (miss["phase"], hit["phase"]) != ("computed", "cached") or any(
                miss[k] != hit[k] for k in ("variant", "ctx")):
            raise ValueError("mismatched settings pair")
        expected = [empty, disabled] if digest != ordered and miss["variant"] == "old" else [empty]
        if sorted(miss["ctx"]) != expected:
            raise ValueError("unexpected default scaling policy")
    result = dict(order=order, digest=digest, khz=int(conditions[1]))
    for row in rows:
        if row["digest"] != digest or any(row[k][:3] != conditions for k in ("before", "after")):
            raise ValueError("changed settings or unmatched clock, cores or display")
        if (type(row["ms"]) not in (float, int) or not math.isfinite(row["ms"]) or row["ms"] <= 0
                or any(type(row[k]) is not int or row[k] < 0 for k in ("minor", "major"))):
            raise ValueError("invalid settings counters")
    for variant in ("old", "new"):
        result[variant] = {}
        for phase in ("computed", "cached"):
            group = [r for r in rows if r["variant"] == variant and r["phase"] == phase]
            stats = {"n": len(group), "scaling_orders": len({tuple(r["ctx"]) for r in group})}
            for key in ("ms", "minor", "major"):
                values = [r[key] for r in group]
                stats[key] = dict(median=median(values), low=min(values), high=max(values))
            result[variant][phase] = stats
    return result


POWER_FIELDS = ("uptime_s capacity status bat_uv bat_ua usb_online usb_uv usb_limit_ua "
                "battery_health usb_health charge_max_ua blank bl_power brightness dpms cpus freq_khz temp_mc boot").split()


def power_report(trace):
    """Keep gauge movement separate from charge mode and the uncalibrated ADC."""
    lines = trace.splitlines()
    fields = lines[0].split("\t") if lines else []
    legacy = [name for name in POWER_FIELDS if name not in ("bl_power", "brightness", "dpms")]
    if fields not in (POWER_FIELDS, legacy) or len(lines) < 3:
        raise ValueError("expected power.sh header and at least two samples")
    groups = []
    previous = None
    for line in lines[1:]:
        values = line.split("\t")
        if len(values) != len(fields):
            raise ValueError("malformed power sample")
        row = dict(zip(fields, values))
        if fields == legacy:
            row.update(bl_power=None, brightness=None, dpms=None)
        else:
            row["bl_power"] = int(row["bl_power"])
            row["brightness"] = int(row["brightness"])
            if (row["bl_power"] not in range(5) or row["brightness"] < 0 or
                    row["dpms"] not in ("On", "Off", "Standby", "Suspend")):
                raise ValueError("invalid display sample")
        row["uptime_s"] = float(row["uptime_s"])
        for key in ("capacity", "bat_uv", "bat_ua", "usb_online", "usb_uv", "usb_limit_ua",
                    "charge_max_ua", "blank", "freq_khz", "temp_mc"):
            row[key] = int(row[key])
        if (not math.isfinite(row["uptime_s"]) or row["uptime_s"] < 0
                or not 0 <= row["capacity"] <= 100 or row["usb_online"] not in (0, 1)
                or not 0 < row["bat_uv"] <= 5000000 or row["usb_uv"] < 0
                or not 100000 <= row["usb_limit_ua"] <= 3250000 or row["usb_limit_ua"] % 50000
                or row["charge_max_ua"] <= 0 or not 0 <= row["blank"] <= 4
                or row["cpus"] not in ("0", "0-1", "0-2", "0-3", "0,2", "0,3", "0,2-3", "0-1,3")
                or row["freq_khz"] <= 0
                or not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", row["boot"])
                or row["status"] not in ("Charging", "Discharging", "Not charging", "Full", "Unknown")
                or not row["battery_health"] or not row["usb_health"]):
            raise ValueError("invalid power sample")
        if previous and (row["boot"] != previous["boot"] or row["uptime_s"] <= previous["uptime_s"]):
            raise ValueError("changed boot or unordered power sample")
        # A workload may use dynamic CPU clocks. Record their range without
        # splicing across a suspend, attachment, supply or health transition.
        conditions = {k: row[k] for k in ("usb_online", "usb_limit_ua", "charge_max_ua",
                                           "battery_health", "usb_health", "blank", "bl_power",
                                           "brightness", "dpms", "cpus")}
        if (not previous or conditions != groups[-1][0]
                or row["uptime_s"] - previous["uptime_s"] > 30):
            groups.append((conditions, []))
        groups[-1][1].append(row)
        previous = row

    spans = []
    for conditions, rows in groups:
        first, last = rows[0], rows[-1]
        change = last["capacity"] - first["capacity"]
        modes = sorted({r["status"] for r in rows})
        steps = [b["capacity"] - a["capacity"] for a, b in zip(rows, rows[1:])]
        span = dict(conditions, n=len(rows), start_s=first["uptime_s"], end_s=last["uptime_s"],
                    capacity=[first["capacity"], last["capacity"]], percentage_points=change,
                    up=sum(max(step, 0) for step in steps), down=sum(max(-step, 0) for step in steps),
                    modes=modes, charging_while_falling=modes == ["Charging"] and change < 0)
        for key in ("bat_uv", "usb_uv", "freq_khz", "temp_mc", "bat_ua"):
            values = [r[key] for r in rows]
            name = "raw_bat_ua" if key == "bat_ua" else key
            span[name] = dict(first=values[0], last=values[-1], low=min(values),
                              median=median(values), high=max(values))
        spans.append(span)
    return dict(samples=len(lines) - 1, spans=spans)


def standby_report(trace):
    """One powered menu, complete transitions, balanced chronological pairs.

    The 15 s gauge trace deliberately splits on CPU or panel changes.
    Short transitions need their own proof of both states and a separate
    ADC interrupt count between them. IRQs are not an energy estimate.
    """
    import json
    rows = [json.loads(line) for line in trace.splitlines()]
    for row in rows:
        if (not isinstance(row, dict) or row.get("arm") not in ("a", "b")
                or any(type(row.get(k)) is not int for k in ("khz", "usb_ua", "survivors"))
                or any(type(row.get(k)) is not bool for k in ("online", "settings_changed"))
                or any(not isinstance(row.get(k), str) for k in ("boot", "sha256"))
                or any(not isinstance(row.get(k), list) for k in ("adc", "pss_kib", "boottime_ns"))):
            raise ValueError("incomplete standby observation")
        for name in ("before", "asleep", "after"):
            state = row.get(name)
            if (not isinstance(state, list) or len(state) != 8
                    or any(type(state[i]) is not int for i in (3, 4, 7))
                    or type(state[5]) is not bool or not isinstance(state[6], list)
                    or any(type(n) is not int for n in state[6])):
                raise ValueError("incomplete standby state")
    order = "".join(row["arm"] for row in rows)
    if not re.fullmatch("(?:abba|baab)+", order):
        raise ValueError("expected complete standby abba or baab blocks")
    boot = rows[0]["boot"]
    baseline = rows[0]["before"]
    limit = rows[0]["usb_ua"]
    if (not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", boot)
            or not 100000 <= limit <= 3250000 or limit % 50000
            or baseline[0] != "0-3" or baseline[1] not in ("ondemand", "performance")
            or baseline[2] not in ("simple_ondemand", "performance") or baseline[3] != 0
            or not 1 <= baseline[4] <= 2499
            or baseline[5:] != [False, [], 10]):
        raise ValueError("unexpected active H700 menu")
    values = {"a": [], "b": []}
    digests = {}
    previous = 0
    for row in rows:
        arm = row["arm"]
        if (row["boot"] != boot or row["usb_ua"] != limit or row["online"] is not True
                or row["before"] != baseline or row["after"] != baseline or row["khz"] != 480000
                or row["asleep"] not in [["0", "powersave", "powersave", 4, baseline[4],
                                          True, [1, 2, 4], poll] for poll in (0, 10)]):
            raise ValueError("mismatched standby hardware or failed restore")
        if (not re.fullmatch("[0-9a-f]{64}", row["sha256"]) or
                digests.setdefault(arm, row["sha256"]) != row["sha256"]):
            raise ValueError("changed standby worker")
        points = row["boottime_ns"]
        if (len(points) != 8 or any(type(p) is not int for p in points)
                or any(a >= b for a, b in zip([previous, *points], points))):
            raise ValueError("overlapping or unordered standby observations")
        close, blank, parked, start, end, wake, lit, ready = points
        previous = ready
        irq = row["adc"]
        pss = row["pss_kib"]
        if (end - start < 2_000_000_000 or len(irq) != 2 or
                any(type(n) is not int or n < 0 for n in irq) or irq[0] > irq[1] or
                not pss or any(type(n) is not int or n <= 0 for n in pss) or
                row["survivors"] < 0):
            raise ValueError("incomplete standby resource observations")
        values[arm].append(dict(blank_ms=(blank-close)/1e6, parked_ms=(parked-close)/1e6,
                                lit_ms=(lit-wake)/1e6, ready_ms=(ready-wake)/1e6,
                                pss_kib=sum(pss), processes=len(pss), survivors=row["survivors"],
                                settings_changed=int(row["settings_changed"]),
                                poll_ms=row["asleep"][-1], adc_per_s=(irq[1]-irq[0])*1e9/(end-start)))

    def spread(sample):
        return dict(median=median(sample), low=min(sample), high=max(sample))

    result = dict(order=order, boot=boot, usb_ua=limit, before=baseline,
                  sha256=digests, pairs=len(rows)//2, metrics={})
    for key in values["a"][0]:
        a, b = ([r[key] for r in values[arm]] for arm in "ab")
        result["metrics"][key] = dict(a=spread(a), b=spread(b),
                                      paired_delta=spread([y-x for x, y in zip(a, b)]))
    return result


def memory_report(trace):
    """Compare each snapshot to the previous idle, including return to idle."""
    import json

    rows = [json.loads(line) for line in trace.splitlines() if line.strip()]
    if len(rows) < 3 or any(r.get("label") != "menu-idle" for r in (rows[0], rows[-1])):
        raise ValueError("bracket activity with menu-idle samples")
    identity = None
    fields = ("pss_kib", "pss_anon_kib", "pss_file_kib", "pss_shmem_kib", "uss_kib")
    system = ("MemAvailable", "Cached", "Shmem", "SUnreclaim", "PageTables", "CmaFree")
    stages = []
    idle = None
    for row in rows:
        label = row.get("label")
        current = tuple(row.get(k) for k in ("boot_id", "kernel_release", "release_id", "manifest_sha256"))
        if (row.get("kind") != "mem" or row.get("valid") is not True or not label or
                not current[0] or not current[1] or (identity and current != identity)):
            raise ValueError("need labelled memory samples on one boot and build")
        identity = current
        mem = row["meminfo_kib"]
        procs = row["processes"]
        groups = defaultdict(int)
        seen = set()
        for p in procs:
            if (p["pid"] in seen or any(type(p.get(k)) != int or p[k] < 0 for k in fields) or
                    not 0 <= p["pss_kib"] - sum(p[k] for k in fields[1:4]) <= 2):
                raise ValueError("duplicate process or missing/inconsistent PSS split")
            seen.add(p["pid"])
            groups[p["comm"]] += p["pss_kib"]
        if not seen:
            raise ValueError("empty process sample")
        totals = {k: sum(p[k] for p in procs) for k in fields}
        if idle is not None:
            base, prior, names = idle
            delta = {name: groups.get(name, 0) - names.get(name, 0) for name in groups.keys() | names.keys()}
            stages.append(dict(label=label, process_change={k: totals[k] - base[k] for k in fields},
                               system_change_kib={k: mem[k] - prior[k] for k in system if k in mem and k in prior},
                               pss_change_by_name_kib={k: v for k, v in sorted(delta.items()) if v}))
        if label == "menu-idle":
            idle = totals, mem, groups
    if all(stage["label"] == "menu-idle" for stage in stages):
        raise ValueError("no activity")
    return stages
