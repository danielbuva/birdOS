#!/usr/bin/env python3
"""Collect birdOS boot, boot-clock and memory measurements over USB SSH."""

import argparse
import base64
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import signal
import statistics
import struct
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent
BOOT_ID = "/proc/sys/kernel/random/boot_id"
LOG_PATH = "/run/bird/initramfs-launcher.log"
RELEASES_PATH = "/flash/bird-releases"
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

DEVICE_IDENTITY = r'''
import hashlib
import os
from pathlib import Path
import re


def boot_identity(proc, boot_id):
    cmdline = (proc / "cmdline").read_text()
    release = re.search(r"(?:^|\s)bird_release=([^\s]+)", cmdline)
    release_id = release[1] if release else None
    manifest_sha256 = None
    if release_id and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", release_id):
        manifest = Path(RELEASES_PATH) / release_id / "deploy-manifest.tsv"
        try:
            manifest_sha256 = hashlib.sha256(manifest.read_bytes()).hexdigest()
        except FileNotFoundError:
            pass
    return dict(boot_id=boot_id, release_id=release_id, manifest_sha256=manifest_sha256,
                kernel_release=os.uname().release)
'''

DEVICE_COLLECTOR = DEVICE_IDENTITY + r'''
import json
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
    identity = boot_identity(proc, boot_id)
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
    uboot = {}
    for name in ("bird,boot-ticks", "bird,boot-file-bytes"):
        try:
            uboot[name] = (proc / "device-tree/chosen" / name).read_bytes().hex()
        except FileNotFoundError:
            uboot[name] = None
    sample.update(identity, launcher_log=log, systemd_state=state, uboot_ticks=uboot,
                  failed_units=[line.split()[0] for line in failed.splitlines() if line.strip()])
    return sample
'''

# The AArch64 Linux probe returns frequency, counter-before, timespec and
# counter-after as five little-endian 64-bit words. The syscall clock id is
# CLOCK_BOOTTIME, which matches the kernel-relative launcher milestone clock.
CLOCK_PROBE_ASSEMBLY = r'''
.text
.global _start
_start:
    sub sp, sp, #48
    mrs x9, cntfrq_el0
    isb
    mrs x10, cntvct_el0
    stp x9, x10, [sp]
    mov x0, #7
    add x1, sp, #16
    mov x8, #113
    svc #0
    cbnz x0, failed
    isb
    mrs x9, cntvct_el0
    str x9, [sp, #32]
    mov x0, #1
    mov x1, sp
    mov x2, #40
    mov x8, #64
    svc #0
    cmp x0, #40
    b.ne failed
    mov x0, #0
    b done
failed:
    mov x0, #1
done:
    mov x8, #93
    svc #0
.section .note.GNU-stack,"",%progbits
'''
CLOCK_PROBE_RECORD = struct.Struct("<QQqqQ")
NANOSECONDS = 1_000_000_000

DEVICE_CLOCK_COLLECTOR = DEVICE_IDENTITY + r'''
import base64
import json
import resource
import signal
import subprocess
import tempfile


def collect_boot_clock(proc):
    boot_id = (proc / "sys/kernel/random/boot_id").read_text().strip()
    # A failed counter read must never leave a core file on persistent storage.
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    with tempfile.TemporaryDirectory(prefix="bird-boot-clock.", dir="/run") as directory:
        probe = Path(directory) / "probe"
        probe.write_bytes(base64.b64decode(PROBE, validate=True))
        probe.chmod(0o700)
        result = subprocess.run([probe], capture_output=True, timeout=5)
    if result.returncode == -signal.SIGILL:
        raise SystemExit("The AArch64 counter is unavailable to userspace")
    if result.returncode:
        raise SystemExit(f"AArch64 boot-clock probe exited {result.returncode}")
    reading = base64.b64encode(result.stdout).decode("ascii")
    return dict(boot_identity(proc, boot_id), reading=reading)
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


# Slots written by the birdOS U-Boot into /chosen/bird,boot-ticks after the
# counter frequency (kernel/uboot-fast/patches). Values are counter ticks since
# the counter started, which 12.1 expects to be SoC reset.
UBOOT_TICK_SLOTS = ("uboot_init_f", "uboot_init_f_done", "uboot_init_r", "uboot_main_loop",
                    "uboot_file0", "uboot_file1", "uboot_file2", "uboot_file3", "uboot_file4",
                    "uboot_booti", "uboot_decompressed", "uboot_kernel_placed", "uboot_fdt_fixup")


def parse_uboot_ticks(raw):
    """Return pre-kernel milestones in ms from counter zero, or {} without them."""
    if not raw or not raw.get("bird,boot-ticks"):
        return {}
    cells = [int(raw["bird,boot-ticks"][i:i + 16], 16)
             for i in range(0, len(raw["bird,boot-ticks"]), 16)]
    frequency, ticks = cells[0], cells[1:]
    if not frequency or len(ticks) != len(UBOOT_TICK_SLOTS):
        return {}
    return {name: tick * 1000 / frequency
            for name, tick in zip(UBOOT_TICK_SLOTS, ticks) if tick}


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
                    MEMINFO_KEYS=MEMINFO_KEYS, LOG_PATH=LOG_PATH, RELEASES_PATH=RELEASES_PATH)
    script = "".join(f"{name} = {value!r}\n" for name, value in settings.items())
    script += DEVICE_COLLECTOR + '\nprint(json.dumps(collect(Path("/proc"))))\n'
    output = require_success(usb("ssh", "LC_ALL=C /usr/bin/python3 -B -", script=script,
                                 timeout=settle + 30))
    sample = json.loads(output)
    sample.update(schema_version=1, kind=kind, host_utc=datetime.now(timezone.utc).isoformat())
    if kind == "boot":
        sample.update(parse_boot(sample["launcher_log"]))
        sample["metrics"].update(parse_uboot_ticks(sample.get("uboot_ticks")))
    else:
        processes = sample["processes"]
        totals = {f"total_{key}": sum(process[key] for process in processes)
                  for key in ("pss_kib", "uss_kib", "rss_kib")}
        sample.update(label=label, valid=True, metrics={**sample["meminfo_kib"], **totals})
    return sample


def build_clock_probe():
    with tempfile.TemporaryDirectory(prefix="bird-boot-clock-") as directory:
        work = Path(directory)
        assembly = work / "counter.S"
        obj = work / "counter.o"
        binary = work / "counter"
        assembly.write_text(CLOCK_PROBE_ASSEMBLY, encoding="ascii")
        commands = (
            ["/opt/homebrew/opt/llvm/bin/clang", "--target=aarch64-linux-gnu",
             "-c", assembly, "-o", obj],
            ["/opt/homebrew/opt/lld/bin/ld.lld", "-static", "--build-id=none", "-s",
             "-e", "_start", "-o", binary, obj],
        )
        for command in commands:
            result = subprocess.run(command, capture_output=True, text=True, timeout=30)
            if result.returncode:
                detail = result.stderr.strip() or result.stdout.strip()
                raise RuntimeError(f"{Path(command[0]).name} exited {result.returncode}: {detail}")
        return binary.read_bytes()


def clock_measurement(record):
    if len(record) != CLOCK_PROBE_RECORD.size:
        raise ValueError(f"boot-clock probe returned {len(record)} bytes, expected {CLOCK_PROBE_RECORD.size}")
    frequency, before, seconds, nanos, after = CLOCK_PROBE_RECORD.unpack(record)
    if not 1 <= frequency <= 0xffffffff:
        raise ValueError("invalid CNTFRQ_EL0 frequency")
    if after < before:
        raise ValueError("CNTVCT_EL0 moved backward during boot-clock probe")
    if seconds < 0 or not 0 <= nanos < NANOSECONDS:
        raise ValueError("invalid CLOCK_BOOTTIME timespec")
    boottime_ns = seconds * NANOSECONDS + nanos
    # Round outward so the bounds enclose the sample's integer-nanosecond conversion.
    lower_ns = before * NANOSECONDS // frequency
    upper_ns = (after * NANOSECONDS + frequency - 1) // frequency
    return dict(
        cntfrq_hz=frequency, cntvct_before_ticks=before, cntvct_after_ticks=after,
        counter_window_ticks=after - before, boottime_ns=boottime_ns,
        counter_minus_boottime_min_ns=lower_ns - boottime_ns,
        counter_minus_boottime_max_ns=upper_ns - boottime_ns,
    )


def collect_boot_clock():
    encoded = base64.b64encode(build_clock_probe()).decode("ascii")
    script = f"PROBE = {encoded!r}\nRELEASES_PATH = {RELEASES_PATH!r}\n"
    script += DEVICE_CLOCK_COLLECTOR
    script += '\nprint(json.dumps(collect_boot_clock(Path("/proc"))))\n'
    output = require_success(usb("ssh", "LC_ALL=C /usr/bin/python3 -B -", script=script))
    sample = json.loads(output)
    if not sample["boot_id"] or not sample["release_id"]:
        raise ValueError("boot-clock probe did not identify the running boot and release")
    record = base64.b64decode(sample.pop("reading"), validate=True)
    sample.update(clock_measurement(record), schema_version=1, kind="boot-clock",
                  host_utc=datetime.now(timezone.utc).isoformat(),
                  reset_origin_verified=False,
                  interpretation="A post-boot clock observation. Independent hardware validation "
                  "is required to establish the SoC reset origin.")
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
    has_errors = False
    for path, rows in datasets:
        invalid = [sample for sample in rows if not sample["valid"]]
        has_errors |= bool(invalid)
        print(f"{path} ({len(rows)} samples, {len(invalid)} invalid)")
        for sample in invalid:
            print(f"  {sample['boot_id']} missing {', '.join(sample['missing'])}")
        valid = [sample for sample in rows if sample["valid"]]
        identities = {
            (sample["kind"], sample.get("release_id"), sample.get("manifest_sha256"),
             sample.get("kernel_release"),
             sample.get("label") if sample["kind"] == "mem" else None)
            for sample in valid
        }
        unique_boots = [sample["boot_id"] for sample in valid if sample["kind"] == "boot"
                        and sample.get("boot_id")]
        mixed = len(identities) > 1
        repeated = len(unique_boots) != len(set(unique_boots))
        if mixed or repeated:
            if mixed:
                print("  Mixed releases, manifests, kernels, or sample types/labels. "
                      "Use one file per series.")
            if repeated:
                print("  Repeated boot IDs. Use one sample per boot.")
            summaries.append({})
            has_errors = True
            continue
        label = None
        if identities:
            _, release, manifest, kernel, label = next(iter(identities))
            print(f"  release={release or 'unknown'} kernel={kernel or 'unknown'}"
                  + (f" label={label}" if label else ""))
            if manifest:
                print(f"  manifest_sha256={manifest}")
        metrics = {}
        for sample in valid:
            for name, value in sample["metrics"].items():
                metrics.setdefault((sample["kind"], label, name), []).append(value)
        summary = {key: summarize(values) for key, values in metrics.items()}
        summaries.append(summary)
        for (kind, _, name), stats in summary.items():
            unit = "ms" if kind == "boot" else "KiB"
            fields = " ".join(f"{key}={value:.12g}" for key, value in stats.items())
            print(f"  {name} [{unit}] {fields}")
    if len(summaries) == 2:
        first, second = summaries
        common = sorted(first.keys() & second.keys())
        if common:
            print("Median comparison (second − first)")
        for kind, label, name in common:
            a = first[kind, label, name]["median"]
            b = second[kind, label, name]["median"]
            unit = "ms" if kind == "boot" else "KiB"
            print(f"  {name} [{unit}] first={a:.12g} second={b:.12g} difference={b - a:+.12g}")
    return has_errors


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
    commands.add_parser("boot-clock", help="sample CNTVCT_EL0 and CLOCK_BOOTTIME as JSON")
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
        if args.command == "boot-clock":
            print(json.dumps(collect_boot_clock(), allow_nan=False))
            return 0
        return run_collection(args)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"bird-bench: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
