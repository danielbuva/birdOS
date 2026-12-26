#!/usr/bin/env python3
"""Profile the kernel's boot initcalls and device probes on the RG34XX-SP.

    ./bird-initcall-profile.py run [--out DIR] [--kernel-build DIR]
    ./bird-initcall-profile.py report DIR         rebuild the report offline

`run` adds `initcall_debug log_buf_len=4M` to the active extlinux selector on
the card (the device's own kernel writes BIRD, never macOS), reboots, pulls
dmesg, the kernel's initcall symbols and the launcher log, puts the selector's
exact original bytes back, reboots again and checks that the profiling
arguments are gone. The original selector is also kept on the host and in
/storage/bird-data/Bird/dev/ until the restore is verified.

With `quiet`, initcall_debug writes only to the log buffer (KERN_DEBUG), not
the console, so it costs a few microseconds per initcall rather than serial
time. Times are the kernel's own; the profiled boot is a little slower than an
ordinary one, so use it to rank work, not to quote boot time.

The report (report.md) ranks initcalls and probes, groups them by subsystem,
lists the longest silent gaps and marks what the menu does not need before
its first usable frame (candidates to defer or make asynchronous).
"""

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
SELECTOR = "/flash/extlinux/extlinux.conf"
BACKUP = "/storage/bird-data/Bird/dev/extlinux.conf.before-initcall-profile"
PROFILE_ARGS = "initcall_debug log_buf_len=4M"

LINE = re.compile(r"^\[\s*([0-9]+\.[0-9]+)\]\s?(.*)$")
CALLING = re.compile(r"^calling\s+([A-Za-z0-9_.$]+)\+0x[0-9a-f]+/0x[0-9a-f]+(?: \[(\S+)\])? @ ([0-9]+)")
RETURNED = re.compile(r"^initcall ([A-Za-z0-9_.$]+)\+0x[0-9a-f]+/0x[0-9a-f]+(?: \[(\S+)\])? "
                      r"returned (-?[0-9]+) after ([0-9]+) usecs")
PROBE = re.compile(r"^probe of (\S+) returned (-?[0-9]+) after ([0-9]+) usecs")
# __initcall__kmod_<mod>__<id>_<line>_<fn><level> (or __initcall_<fn><level>)
INITCALL_SYMBOL = re.compile(r"__initcall_(?:_kmod_[A-Za-z0-9_]+?__[0-9]+_[0-9]+_)?"
                             r"([A-Za-z0-9_]+?)(early|[0-7]s?|con|rootfs)$")
LEVEL_NAMES = {
    "early": "early", "0": "pure", "1": "core", "1s": "core_sync", "2": "postcore",
    "2s": "postcore_sync", "3": "arch", "3s": "arch_sync", "4": "subsys",
    "4s": "subsys_sync", "5": "fs", "5s": "fs_sync", "rootfs": "rootfs", "6": "device",
    "6s": "device_sync", "7": "late", "7s": "late_sync", "con": "console",
}

# What the first usable menu frame needs: panel, display pipeline, buttons,
# the initramfs and the timers/clocks/pinctrl under them. Everything else is
# a candidate to defer past usable_frame_ready or to probe asynchronously.
# Keyword -> (subsystem, needed before the first usable frame?)
SUBSYSTEMS = (
    (("slab_sysfs_init",), "allocator diagnostics", False),
    (("deferred_probe",), "deferred driver probes (see the probe table)", None),
    (("jent", "drbg", "crypto", "sun8i_ce"), "crypto and RNG self-tests", False),
    (("kvm", "virt"), "virtualization", False),
    (("nbd",), "storage and filesystems", False),
    (("drm", "sun4i", "sun8i_mixer", "sun6i_dsi", "panel", "tcon", "de2", "backlight", "pwm",
      "fbdev", "fbcon", "simplefb", "display", "dsi", "hdmi", "lcd"), "display", True),
    (("joypad", "gpio_keys", "input", "evdev", "adc_joystick", "keys"), "input", True),
    (("mmc", "sdhci", "sunxi_mmc", "sd_", "block", "blk", "loop", "fat", "vfat", "ext4",
      "squashfs", "mbcache", "jbd2", "btrfs", "crc"), "storage and filesystems", False),
    (("snd", "sound", "audio", "codec", "i2s", "asoc", "pcm", "alsa"), "audio", False),
    (("usb", "musb", "ehci", "ohci", "xhci", "phy_sun4i", "gadget", "udc", "hid"), "USB", False),
    (("wlan", "wifi", "cfg80211", "mac80211", "rfkill", "bt_", "bluetooth", "hci_", "brcm",
      "rtw", "rtl8", "aic", "sdio", "serial0-0"), "wireless", False),
    (("battery", "power_supply", "charger", "axp", "pmic", "regulator", "rtc", "fuel",
      "thermal", "cpufreq", "devfreq", "opp"), "power, regulators and thermal", None),
    (("net", "inet", "tcp", "udp", "ipv6", "ip_", "netlink", "packet", "unix", "xfrm",
      "nf_", "netfilter", "bpf"), "networking", False),
    (("clk", "ccu", "pinctrl", "gpio", "irq", "timer", "clocksource", "arch_timer", "dma",
      "iommu", "of_", "platform", "psci", "smp", "cpu", "mem", "slab", "rcu", "sched",
      "workqueue", "kthread", "random", "tty", "serial", "uart", "printk", "console"),
     "core (clocks, IRQs, pinctrl, scheduler, memory)", True),
)


def classify(name):
    lowered = name.lower()
    for keywords, group, needed in SUBSYSTEMS:
        if any(keyword in lowered for keyword in keywords):
            return group, needed
    return "other", None


def parse_dmesg(text):
    """Return initcalls, probes and every timestamped line from dmesg output."""
    lines, initcalls, probes, pending = [], [], [], {}
    for raw in text.splitlines():
        match = LINE.match(raw)
        if not match:
            continue
        stamp, message = float(match[1]) * 1000, match[2]
        lines.append((stamp, message))
        if call := CALLING.match(message):
            pending[call[1], call[2]] = (stamp, int(call[3]))
        elif done := RETURNED.match(message):
            started, pid = pending.pop((done[1], done[2]), (None, None))
            initcalls.append(dict(name=done[1], module=done[2], result=int(done[3]),
                                  usecs=int(done[4]), end_ms=stamp,
                                  start_ms=started if started is not None
                                  else stamp - int(done[4]) / 1000,
                                  pid=pid))
        elif probe := PROBE.match(message):
            probes.append(dict(device=probe[1], result=int(probe[2]), usecs=int(probe[3]),
                               end_ms=stamp))
    unfinished = [dict(name=name, module=module, start_ms=stamp, pid=pid)
                  for (name, module), (stamp, pid) in pending.items()]
    return dict(lines=lines, initcalls=initcalls, probes=probes, unfinished=unfinished)


def parse_levels(kallsyms):
    """Map initcall function to level from kallsyms or a matching System.map."""
    levels = {}
    for line in kallsyms.splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        match = INITCALL_SYMBOL.fullmatch(parts[2])
        if match:
            levels.setdefault(match[1], LEVEL_NAMES.get(match[2], match[2]))
    return levels


def milestone(lines, pattern):
    for stamp, message in lines:
        if re.search(pattern, message):
            return stamp
    return None


def launcher_milestones(log):
    found = {}
    for key, pattern in (("launcher_start", r"^direct launcher start boot_ms=([0-9]+)"),
                         ("usable_frame", r"^first_frame_visible boot_ms=([0-9]+)"),
                         ("storage_ready", r"^storage_ready boot_ms=([0-9]+)")):
        match = re.search(pattern, log, re.M)
        if match:
            found[key] = float(match[1])
    return found


def ms(value):
    return "–" if value is None else f"{value:,.1f}"


def table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + "|".join(
        "---:" if cell.endswith("(ms)") or cell == "#" else "---" for cell in header) + "|"]
    out += ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return out


def build_report(raw, levels=None, launcher_log="", meta=None, top=30):
    parsed = parse_dmesg(raw)
    levels = levels or {}
    meta = meta or {}
    lines, initcalls, probes = parsed["lines"], parsed["initcalls"], parsed["probes"]
    if not initcalls:
        raise ValueError("no initcall records: was initcall_debug on the command line "
                         "and the log buffer large enough?")
    run_init = milestone(lines, r"^Run /init as init process|^Run \S+ as init process")
    # A single dmesg also contains module loads seconds into userspace.
    # Keep complete intervals only. A probe spanning /init is not all boot cost.
    if run_init is not None:
        initcalls = [c for c in initcalls if c["end_ms"] <= run_init]
        probes = [p for p in probes if p["end_ms"] <= run_init]
        if not initcalls:
            raise ValueError("no completed initcalls before /init in the captured log")
    total_initcall_ms = sum(call["usecs"] for call in initcalls if call["pid"] == 1) / 1000
    async_ms = sum(call["usecs"] for call in initcalls if call["pid"] not in (1, None)) / 1000
    first_call = min(call["start_ms"] for call in initcalls)
    last_call = max(call["end_ms"] for call in initcalls)
    free_init = milestone(lines, r"^Freeing unused kernel memory")
    launcher = launcher_milestones(launcher_log)
    out = ["# Kernel boot initcall profile", ""]
    when = meta.get("collected_utc", "unknown time")
    out += [f"Collected {when} from boot `{meta.get('boot_id', 'unknown')}` "
            f"(release `{meta.get('release_id', 'unknown')}`, kernel "
            f"`{meta.get('kernel_release', 'unknown')}`).", ""]
    out += ["All times are milliseconds on the kernel's boot clock (0 = `start_kernel`'s clock "
            "start). `initcall_debug` adds a little time to every call, so rank by these numbers "
            "but quote boot time from an ordinary `bird-bench.py boot` run.", ""]

    out += ["## Where the kernel-to-usable time goes", ""]
    if run_init is None:
        out += ["No userspace boundary was logged. Rankings include the entire capture.", ""]
    else:
        out += [f"Rankings stop at `/init`. Later completions excluded from the rankings "
                f"(initcalls {len(parsed['initcalls']) - len(initcalls)}, "
                f"probes {len(parsed['probes']) - len(probes)}).", ""]
    rows = [("First initcall starts", ms(first_call)),
            ("Last initcall returns", ms(last_call)),
            ("Unused kernel memory freed", ms(free_init)),
            ("`/init` starts (initramfs)", ms(run_init)),
            ("Launcher starts", ms(launcher.get("launcher_start"))),
            ("First usable menu frame", ms(launcher.get("usable_frame"))),
            ("Storage ready", ms(launcher.get("storage_ready")))]
    out += table(("Milestone", "At (ms)"), rows) + [""]
    out += [f"Synchronous initcalls (run by PID 1, so they block boot) add up to "
            f"**{total_initcall_ms:,.1f} ms**. Asynchronous ones (other PIDs) add up to "
            f"{async_ms:,.1f} ms but overlap boot.", ""]

    groups = {}
    for call in initcalls:
        if call["pid"] != 1:
            continue
        group, _ = classify(call["name"] + " " + (call["module"] or ""))
        bucket = groups.setdefault(group, [0.0, 0])
        bucket[0] += call["usecs"] / 1000
        bucket[1] += 1
    out += ["## By subsystem (synchronous initcalls)", ""]
    group_needed = {group: needed for _, group, needed in SUBSYSTEMS}
    rows = []
    for group, (spent, count) in sorted(groups.items(), key=lambda item: -item[1][0]):
        needed = group_needed.get(group)
        verdict = {True: "needed for the menu", False: "can wait", None: "check each"}[needed]
        rows.append((group, f"{spent:,.1f}", count, verdict))
    out += table(("Subsystem", "Time (ms)", "Calls", "Before usable frame?"), rows) + [""]

    out += [f"## Slowest {top} initcalls", ""]
    rows = []
    for index, call in enumerate(sorted(initcalls, key=lambda c: -c["usecs"])[:top], 1):
        group, needed = classify(call["name"] + " " + (call["module"] or ""))
        verdict = {True: "keep", False: "defer candidate", None: "check"}[needed]
        rows.append((index, f"`{call['name']}`", levels.get(call["name"], "?"),
                     f"{call['usecs'] / 1000:,.2f}", f"{call['start_ms']:,.1f}",
                     {1: "sync", None: "unknown"}.get(call["pid"], "async"), group, verdict))
    out += table(("#", "Initcall", "Level", "Time (ms)", "Starts (ms)", "Mode", "Subsystem",
                  "Verdict"), rows) + [""]

    if probes:
        out += [f"## Slowest {min(top, len(probes))} device probes", ""]
        rows = []
        for index, probe in enumerate(sorted(probes, key=lambda p: -p["usecs"])[:top], 1):
            group, needed = classify(probe["device"])
            verdict = {True: "keep", False: "defer candidate", None: "check"}[needed]
            rows.append((index, f"`{probe['device']}`", f"{probe['usecs'] / 1000:,.2f}",
                         f"{probe['end_ms']:,.1f}", probe["result"], verdict))
        out += table(("#", "Device", "Time (ms)", "Ends (ms)", "Result", "Verdict"), rows)
        failed = [probe for probe in probes if probe["result"] not in (0,)]
        out += ["", f"{len(probes)} probes, {len(failed)} returned an error or deferred "
                "(-517 is EPROBE_DEFER: the probe ran again later, paying twice).", ""]

    gaps = []
    end = run_init if run_init is not None else last_call
    previous = None
    for stamp, message in lines:
        if stamp > end:
            break
        if previous is not None and stamp - previous[0] >= 5:
            gaps.append((stamp - previous[0], previous, (stamp, message)))
        previous = (stamp, message)
    if gaps:
        out += ["## Longest silent gaps before `/init`", "",
                "Nothing was logged for this long. A gap inside one initcall shows up there "
                "too; a gap between initcalls is usually a wait (a timer, firmware, a bus).", ""]
        rows = []
        for gap, before, after in sorted(gaps, key=lambda g: -g[0])[:10]:
            rows.append((f"{gap:,.1f}", f"{before[0]:,.1f}", f"`{before[1][:70]}`",
                         f"`{after[1][:70]}`"))
        out += table(("Gap (ms)", "From (ms)", "Last line before", "First line after"), rows)
        out += [""]

    unfinished = [c for c in parsed["unfinished"] if run_init is None or c["start_ms"] <= run_init]
    if unfinished:
        out += ["## Initcalls that never returned in the log", ""]
        out += [f"- `{call['name']}` started at {call['start_ms']:,.1f} ms"
                for call in unfinished[:20]] + [""]

    defer = [call for call in initcalls if call["pid"] == 1
             and classify(call["name"] + " " + (call["module"] or ""))[1] is False]
    defer_ms = sum(call["usecs"] for call in defer) / 1000
    out += ["## What this suggests", "",
            f"- Synchronous initcalls the menu does not need before its first frame add up to "
            f"**{defer_ms:,.1f} ms** ({len(defer)} calls). These are the candidates to build as "
            "modules loaded after `usable_frame_ready`, or to mark for asynchronous probing "
            "(`PROBE_PREFER_ASYNCHRONOUS` or `driver_async_probe=`).",
            "- The subsystem column is a keyword match on the function name, so check each "
            "candidate before moving it; storage must still be ready for the first launch.",
            "- Nothing here is a timing claim for an ordinary boot. Confirm every change with "
            "`bird-bench.py boot -n 20` before and after.", ""]
    return "\n".join(out)


def load_bench():
    spec = importlib.util.spec_from_file_location("bird_bench", ROOT / "bird-bench.py")
    bench = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bench)
    return bench


def add_profile_args(selector):
    """Append PROFILE_ARGS to every APPEND line; refuse if already present."""
    if "initcall_debug" in selector:
        raise ValueError("the selector already has initcall_debug; restore it first")
    out, count = [], 0
    for line in selector.splitlines(keepends=True):
        stripped = line.rstrip("\r\n")
        if re.match(r"^\s*APPEND\s", stripped):
            line = stripped + " " + PROFILE_ARGS + line[len(stripped):]
            count += 1
        out.append(line)
    if count != 1:
        raise ValueError(f"expected exactly one APPEND line in the selector, found {count}")
    return "".join(out)


def device_write(bench, path, data, expect_sha):
    """Replace a /flash file from the device's own kernel and verify it."""
    # BusyBox reports success for remount,rw here but leaves vfat read-only, so
    # call mount(2): MS_REMOUNT | MS_NOATIME, plus MS_RDONLY to go back.
    remount = ("python3 -c 'import ctypes; libc = ctypes.CDLL(None, use_errno=True); "
               "raise SystemExit(libc.mount(None, b\"/flash\", None, {}, None) != 0)'")
    script = (f"set -eu; flash_ro() {{ {remount.format(32 | 1024 | 1)}; }}; "
              f"{remount.format(32 | 1024)}; trap flash_ro EXIT; "
              f"cat >{path}.bird-new; sync {path}.bird-new; mv -f {path}.bird-new {path}; "
              f"sync; sha256sum {path}")
    result = bench.require_success(bench.usb("run", f"sh -c {sh_quote(script)}", script=data))
    if not result.split() or result.split()[0] != expect_sha:
        raise RuntimeError(f"{path} does not read back as {expect_sha}: {result.strip()}")


def sh_quote(text):
    return "'" + text.replace("'", "'\\''") + "'"


def build_symbols(bench, selector, build):
    """Tier 1 omits the data symbols that identify initcall levels."""
    paths = re.findall(r"^[ \t]*LINUX[ \t]+(/bird-releases/[\w.-]+/KERNEL)[ \t]*$",
                       selector, re.M)
    if len(paths) != 1:
        raise ValueError("expected a single versioned kernel path in the selector")
    frame = build / "KERNEL.lz4"
    actual = bench.require_success(bench.usb("ssh", "sha256sum " + sh_quote("/flash" + paths[0])))
    if actual.split()[:1] != [hashlib.sha256(frame.read_bytes()).hexdigest()]:
        raise ValueError("local kernel does not match the selected release")
    checks = (build / "sha256sums.txt").read_text().splitlines()
    image = subprocess.check_output(["lz4", "-dc", str(frame)])
    symbols = (build / "System.map").read_bytes()
    for name, data in (("Image", image), ("System.map", symbols)):
        if f"{hashlib.sha256(data).hexdigest()}  {name}" not in checks:
            raise ValueError(f"{name} does not match the kernel build checksums")
    labels = "".join(line for line in symbols.decode().splitlines(True) if " __initcall" in line)
    if not parse_levels(labels):
        raise ValueError("no initcall levels in System.map")
    return labels


def run(args):
    bench = load_bench()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = args.out or ROOT / "kernel/work/initcall-profile" / stamp
    out.mkdir(parents=True, exist_ok=True)
    original = bench.require_success(bench.usb("ssh", f"cat {SELECTOR}"))
    original_sha = hashlib.sha256(original.encode()).hexdigest()
    device_sha = bench.require_success(bench.usb("ssh", f"sha256sum {SELECTOR}")).split()[0]
    if device_sha != original_sha:
        raise RuntimeError("the selector did not survive the copy byte for byte "
                           f"({device_sha} on the card); not touching it")
    (out / "extlinux.conf.original").write_text(original)
    profiled = add_profile_args(original)
    profiled_sha = hashlib.sha256(profiled.encode()).hexdigest()
    symbols = build_symbols(bench, original, args.kernel_build) if args.kernel_build else None
    bench.require_success(bench.usb("ssh", f"mkdir -p {BACKUP.rsplit('/', 1)[0]} && "
                                           f"cat {SELECTOR} >{BACKUP} && sync {BACKUP}"))
    print(f"original selector saved to {out}/extlinux.conf.original and {BACKUP}")
    previous = bench.require_success(bench.usb("ssh", f"cat {bench.BOOT_ID}")).strip()
    device_write(bench, SELECTOR, profiled, profiled_sha)
    try:
        bench.require_success(bench.usb("reboot"))
        boot = bench.wait_for_boot(previous, args.timeout)
        print(f"profiled boot {boot}; collecting")
        time.sleep(args.settle)
        cmdline = bench.require_success(bench.usb("ssh", "cat /proc/cmdline"))
        if "initcall_debug" not in cmdline:
            raise RuntimeError("the profiled boot did not get initcall_debug: " + cmdline)
        dmesg = bench.require_success(bench.usb("ssh", "dmesg"))
        if symbols is None:
            # A successful read with no data labels is valid without KALLSYMS_ALL.
            symbols = bench.require_success(bench.usb("ssh", "awk '/ __initcall/' /proc/kallsyms"))
        launcher_log = bench.usb("ssh", f"cat {bench.LOG_PATH}").stdout
        identity = bench.require_success(bench.usb(
            "ssh", "uname -r; sed -n 's/.*bird_release=\\([^ ]*\\).*/\\1/p' /proc/cmdline"))
    finally:
        print("restoring the original selector")
        device_write(bench, SELECTOR, original, original_sha)
    kernel_release, _, release_id = identity.strip().partition("\n")
    meta = dict(boot_id=boot, kernel_release=kernel_release, release_id=release_id,
                collected_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    (out / "dmesg.txt").write_text(dmesg)
    (out / "initcall-symbols.txt").write_text(symbols)
    (out / "launcher.log").write_text(launcher_log)
    (out / "cmdline.txt").write_text(cmdline)
    (out / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    bench.require_success(bench.usb("reboot"))
    restored = bench.wait_for_boot(boot, args.timeout)
    after = bench.require_success(bench.usb("ssh", "cat /proc/cmdline"))
    if "initcall_debug" in after:
        raise RuntimeError("the restored boot still has initcall_debug")
    bench.usb("ssh", f"rm -f {BACKUP}")
    print(f"restored boot {restored} has the original command line")
    write_report(out)
    print(f"report: {out / 'report.md'}")
    return 0


def write_report(directory):
    meta_path = directory / "meta.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    levels_path = directory / "initcall-symbols.txt"
    levels = parse_levels(levels_path.read_text()) if levels_path.exists() else {}
    launcher_path = directory / "launcher.log"
    launcher = launcher_path.read_text() if launcher_path.exists() else ""
    report = build_report((directory / "dmesg.txt").read_text(), levels, launcher, meta)
    (directory / "report.md").write_text(report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    run_parser = commands.add_parser("run", help="profile one boot over USB, then restore")
    run_parser.add_argument("--out", type=Path, metavar="DIR")
    run_parser.add_argument("--kernel-build", type=Path, metavar="DIR",
                            help="use the selected Tier 1 build's System.map for initcall levels")
    run_parser.add_argument("--timeout", type=float, default=180)
    run_parser.add_argument("--settle", type=float, default=15,
                            help="seconds to wait after the profiled boot answers")
    report = commands.add_parser("report", help="rebuild report.md from a collected directory")
    report.add_argument("directory", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "report":
            write_report(args.directory)
            print(args.directory / "report.md")
            return 0
        return run(args)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"bird-initcall-profile: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
