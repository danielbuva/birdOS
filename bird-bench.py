#!/usr/bin/env python3
"""Collect birdOS boot and memory measurements over its USB SSH link."""

import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import signal
import statistics
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
BOOT_ID = "/proc/sys/kernel/random/boot_id"
LOG_PATH = "/run/bird/initramfs-launcher.log"
LOG_SOURCE = (
    f"The boot scripts retain {LOG_PATH} across switch_root. "
    "bird-early.sh initializes it at boot and appends launcher output. "
    "supervisor.sh copies it without truncating or removing it and logs "
    "final-root replacements to stock-root-supervisor.log."
)
BOOT_METRICS = ("launcher_start", "input_ready", "usable", "storage_ready")
MEMINFO_KEYS = (
    "MemTotal", "MemFree", "MemAvailable", "Cached", "Slab", "SReclaimable",
    "SUnreclaim", "KernelStack", "PageTables",
)

DEVICE_COLLECTOR = r'''
import json
import os
from pathlib import Path
import re
import subprocess
import time


def read_kib(text, keys):
    values = {}
    for line in text.splitlines():
        key, _, value = line.partition(":")
        if key in keys:
            number, unit = value.split()
            if unit != "kB":
                raise ValueError("Unexpected unit for " + key)
            values[key] = int(number)
    return values


def read_at(fd, name):
    with os.fdopen(os.open(name, os.O_RDONLY, dir_fd=fd),
                   encoding="utf-8", errors="replace") as source:
        return source.read()


def read_memory(proc):
    meminfo = read_kib((proc / "meminfo").read_text(), MEMINFO_KEYS)
    rollup_keys = ("Pss", "Private_Clean", "Private_Dirty", "Rss")
    processes = []
    for entry in proc.iterdir():
        if not entry.name.isdecimal():
            continue
        try:
            # An open directory fd keeps both reads tied to the same proc entry.
            fd = os.open(entry, os.O_RDONLY | os.O_DIRECTORY)
            try:
                rollup = read_kib(read_at(fd, "smaps_rollup"), rollup_keys)
                if not rollup:
                    continue
                comm = read_at(fd, "comm").rstrip("\n")
            finally:
                os.close(fd)
        except (FileNotFoundError, ProcessLookupError):
            continue
        processes.append(dict(pid=int(entry.name), comm=comm, pss_kib=rollup["Pss"],
                              uss_kib=rollup["Private_Clean"] + rollup["Private_Dirty"],
                              rss_kib=rollup["Rss"]))
    return dict(meminfo_kib=meminfo, processes=sorted(processes, key=lambda p: p["pid"]))


def collect(proc):
    boot_id = (proc / "sys/kernel/random/boot_id").read_text().strip()
    if EXPECTED_BOOT is not None and boot_id != EXPECTED_BOOT:
        raise SystemExit("Device rebooted again before sample collection")
    if SETTLE:
        # /proc/uptime uses the kernel boot clock, including time in suspend.
        while True:
            remaining = SETTLE - float((proc / "uptime").read_text().split()[0])
            if remaining <= 0:
                break
            time.sleep(min(remaining, 1))
    sample = read_memory(proc) if KIND == "mem" else {}
    cmdline = (proc / "cmdline").read_text()
    release = re.search(r"(?:^|\s)bird_release=([^\s]+)", cmdline)
    try:
        log = Path(LOG_PATH).read_bytes().decode("utf-8", errors="replace")
    except FileNotFoundError:
        log = ""
    state = subprocess.run(["systemctl", "is-system-running"], capture_output=True,
                           text=True).stdout.strip()
    failed = subprocess.check_output(
        ["systemctl", "list-units", "--failed", "--plain", "--no-legend", "--no-pager"],
        text=True,
    )
    sample.update(boot_id=boot_id, release_id=release[1] if release else None,
                  kernel_release=os.uname().release, launcher_log=log, systemd_state=state,
                  failed_units=[line.split()[0] for line in failed.splitlines() if line.strip()])
    return sample
'''


def parse_boot(log):
    # Remember the first line of each kind even when its fields are invalid.
    patterns = {
        "launcher_start": (r"^direct launcher start\b", r"^direct launcher start boot_ms=([0-9]+)$"),
        "input_ready": (r"^input /dev/input/event[0-9]+\b",
                        r"^input /dev/input/event[0-9]+ name=.+ map=\S+ ready_boot_ms=([0-9]+)$"),
        "first_frame_visible": (r"^first_frame_visible\b",
                                r"^first_frame_visible boot_ms=([0-9]+) input_ready=1(?: |$)"),
        "storage_ready": (r"^storage_ready\b", r"^storage_ready boot_ms=([0-9]+)(?: |$)"),
    }
    values = {}
    for name, (prefix, fields) in patterns.items():
        for line in log.splitlines():
            if re.match(prefix, line):
                match = re.match(fields, line)
                if match:
                    values[name] = int(match[1])
                break
    visible = values.pop("first_frame_visible", None)
    if visible is not None and "input_ready" in values:
        values["usable"] = max(visible, values["input_ready"])
    missing = [name for name in BOOT_METRICS if name not in values]
    metrics = {name: values[name] for name in BOOT_METRICS if name in values}
    return dict(metrics=metrics, valid=not missing, missing=missing)


def usb(*args, script=None, timeout=30):
    program = os.environ.get("BIRD_BENCH_USB", str(ROOT / "bird-usb.sh"))
    return subprocess.run([program, *args], input=script, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=timeout,
                          stdin=subprocess.DEVNULL if script is None else None)


def require_success(result):
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(f"bird-usb {result.args[1]} exited {result.returncode}: {detail}")
    return result.stdout


def wait_for_boot(previous, timeout):
    deadline = time.monotonic() + timeout
    while (remaining := deadline - time.monotonic()) > 0:
        try:
            probe = usb("ssh", f"cat {BOOT_ID}", timeout=min(7, remaining))
        except subprocess.TimeoutExpired:
            pass
        else:
            current = probe.stdout.strip()
            if probe.returncode == 0 and current and current != previous:
                return current
        time.sleep(max(0, min(1, deadline - time.monotonic())))
    raise RuntimeError(f"timed out after {timeout:g} s waiting for a new boot_id")


def collect_sample(kind, expected_boot=None, settle=0, label=None):
    settings = dict(KIND=kind, EXPECTED_BOOT=expected_boot, SETTLE=settle,
                    MEMINFO_KEYS=MEMINFO_KEYS, LOG_PATH=LOG_PATH)
    script = "".join(f"{name} = {value!r}\n" for name, value in settings.items())
    script += DEVICE_COLLECTOR + '\nprint(json.dumps(collect(Path("/proc"))))\n'
    output = require_success(usb("ssh", "LC_ALL=C /usr/bin/python3 -B -", script=script,
                                 timeout=settle + 30))
    sample = json.loads(output)
    sample.update(schema_version=1, kind=kind, host_utc=datetime.now(timezone.utc).isoformat())
    if kind == "boot":
        sample.update(parse_boot(sample["launcher_log"]))
    else:
        processes = sample["processes"]
        totals = {f"total_{key}": sum(process[key] for process in processes)
                  for key in ("pss_kib", "uss_kib", "rss_kib")}
        sample.update(label=label, valid=True, metrics={**sample["meminfo_kib"], **totals})
    return sample


def summarize(values):
    values = sorted(values)
    if len(values) == 1:
        p25 = p75 = values[0]
    else:
        p25, _, p75 = statistics.quantiles(values, n=4, method="inclusive")
    return dict(n=len(values), median=statistics.median(values), min=values[0],
                max=values[-1], p25=p25, p75=p75, spread=p75 - p25)


def print_report(datasets):
    print(LOG_SOURCE)
    print("Spread = p75 − p25 (inclusive quartiles).")
    summaries = []
    invalid_count = 0
    for path, rows in datasets:
        invalid = [sample for sample in rows if not sample["valid"]]
        invalid_count += len(invalid)
        print(f"{path} ({len(rows)} samples, {len(invalid)} invalid)")
        for sample in invalid:
            print(f"  {sample['boot_id']} missing {', '.join(sample['missing'])}")
        metrics = {}
        for sample in rows:
            if sample["valid"]:
                for name, value in sample["metrics"].items():
                    metrics.setdefault((sample["kind"], name), []).append(value)
        summary = {key: summarize(values) for key, values in metrics.items()}
        summaries.append(summary)
        for (kind, name), stats in summary.items():
            unit = "ms" if kind == "boot" else "KiB"
            fields = " ".join(f"{key}={value:.12g}" for key, value in stats.items())
            print(f"  {name} [{unit}] {fields}")
    if len(summaries) == 2:
        print("Median comparison (second − first)")
        first, second = summaries
        for kind, name in sorted(first.keys() & second.keys()):
            a = first[kind, name]["median"]
            b = second[kind, name]["median"]
            unit = "ms" if kind == "boot" else "KiB"
            print(f"  {name} [{unit}] first={a:.12g} second={b:.12g} difference={b - a:+.12g}")
    return bool(invalid_count)


def read_samples(path):
    with path.open(encoding="utf-8") as source:
        return [json.loads(line) for line in source if line.strip()]


def run_collection(args):
    kind = "mem" if args.command == "mem" else "boot"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    directory = args.out if args.out is not None else ROOT / "kernel/work/bench" / stamp
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{kind}.jsonl"
    samples = []
    status = 0
    try:
        with path.open("a", encoding="utf-8") as output:
            for _ in range(args.n if args.command == "boot" else 1):
                if args.command == "boot":
                    previous = require_success(usb("ssh", f"cat {BOOT_ID}")).strip()
                    if not previous:
                        raise RuntimeError("device returned an empty boot_id before reboot")
                    require_success(usb("reboot"))
                    new_boot = wait_for_boot(previous, args.timeout)
                    sample = collect_sample(kind, new_boot, args.settle)
                else:
                    sample = collect_sample(kind, label=getattr(args, "label", None))
                line = json.dumps(sample, allow_nan=False) + "\n"
                # Finish the JSON line before delivering a pending Ctrl-C.
                previous_mask = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT})
                try:
                    output.write(line)
                    output.flush()
                    samples.append(sample)
                finally:
                    signal.pthread_sigmask(signal.SIG_SETMASK, previous_mask)
    except KeyboardInterrupt:
        print("bird-bench: interrupted", file=sys.stderr)
        status = 130
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"bird-bench: {error}", file=sys.stderr)
        status = 1
    invalid = print_report([(path, samples)])
    return status or int(invalid)


def seconds(value):
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise argparse.ArgumentTypeError("expected a finite, nonnegative number of seconds")
    return number


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    boot = commands.add_parser("boot", help="reboot and measure each new boot")
    boot.add_argument("-n", type=int, required=True, help="number of reboots to measure")
    boot.add_argument("--timeout", type=seconds, default=120, help="new boot wait in seconds (default 120)")
    boot.add_argument("--settle", type=seconds, default=15, help="minimum uptime in seconds (default 15)")
    single = commands.add_parser("boot-sample", help="measure the current boot")
    mem = commands.add_parser("mem", help="snapshot memory use")
    mem.add_argument("--label", default="menu-idle")
    for command in (boot, single, mem):
        command.add_argument("--out", type=Path, metavar="DIR")
    report = commands.add_parser("report", help="summarize JSONL files")
    report.add_argument("files", type=Path, nargs="+")
    args = parser.parse_args(argv)
    if args.command == "boot" and (args.n < 1 or args.timeout == 0):
        boot.error("-n and --timeout must be greater than zero")
    try:
        if args.command == "report":
            return int(print_report([(path, read_samples(path)) for path in args.files]))
        return run_collection(args)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"bird-bench: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
