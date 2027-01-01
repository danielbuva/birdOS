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
import socket
import statistics
import struct
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parent
BOOT_ID = "/proc/sys/kernel/random/boot_id"
LOG_PATH = "/run/bird/initramfs-launcher.log"
APPLICATION_PATH = "/run/bird/application-contract-ready"
BOOT_LOG_PATH = "/var/log/boot.log"
NATIVE_INIT_LOG_PATH = "/run/bird/log/init"
RELEASES_PATH = "/flash/bird-releases"
LOG_SOURCE = (
    f"The boot scripts retain {LOG_PATH} across switch_root. "
    "bird-early.sh initializes it at boot and appends launcher output. "
    "supervisor.sh copies it without truncating or removing it and logs "
    "final-root replacements to stock-root-supervisor.log."
)
BOOT_METRICS = ("launcher_start", "input_ready", "usable", "storage_ready")
SD_METRICS = ("sd_host", "sd_card", "sd_partitions", "sd_host_to_partitions")
MEMINFO_KEYS = (
    "MemTotal", "MemFree", "MemAvailable", "Cached", "Slab", "SReclaimable",
    "SUnreclaim", "KernelStack", "PageTables", "Shmem", "Buffers", "Dirty",
    "Writeback", "Unevictable", "CmaTotal", "CmaFree", "SwapTotal", "SwapFree",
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
    extra = ("Pss_Anon", "Pss_File", "Pss_Shmem", "SwapPss", "Private_Dirty")
    rollup_keys = ("Pss", "Private_Clean", "Rss", *extra)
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
                              rss_kib=rollup["Rss"],
                              **{k.lower() + "_kib": rollup[k] for k in extra if k in rollup}))
    return dict(meminfo_kib=meminfo, processes=sorted(processes, key=lambda p: p["pid"]))


def read_dmesg():
    # Share one snapshot between parsers. Only timings leave the device.
    try:
        return subprocess.check_output(["dmesg"], text=True, errors="replace",
                                       stderr=subprocess.DEVNULL, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return ""


def systemd_timings():
    units = {"systemd-hwdb-update.service": "hwdb", "dbus.service": "dbus",
             "essway.service": "supervisor",
             # After build 16 autostart covers both halves and prepare_profiles is gone.
             "rocknix-autostart.service": "autostart", "bird-prepare-profiles.service": "prepare_profiles"}
    # A manual restart need not increment NRestarts. Require a first activation.
    healthy = dict(LoadState="loaded", ActiveState="active", Result="success", NRestarts="0",
                   ActiveExitTimestampMonotonic="0", InactiveEnterTimestampMonotonic="0")
    begin, ready = "InactiveExitTimestampMonotonic", "ActiveEnterTimestampMonotonic"
    fields = ",".join(("Id", begin, ready, *healthy))
    try:
        probe = subprocess.run(["systemctl", "show", "--all", "--property=" + fields, *units],
                               capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return {}
    if probe.returncode not in (0, 4):  # Older boots may lack the preparation unit.
        return {}
    seen, windows = set(), {}
    for block in probe.stdout.strip("\n").split("\n\n"):
        lines = block.splitlines()
        props = dict(line.split("=", 1) for line in lines if "=" in line)
        name = units.get(props.get("Id"))
        if not name:
            continue
        if name in seen:
            windows.pop(name, None)
            continue
        seen.add(name)
        if len(lines) != len(props) or not healthy.items() <= props.items():
            continue
        if not all(re.fullmatch(r"[0-9]{1,20}", props.get(key, "")) for key in (begin, ready)):
            continue
        start, end = int(props[begin]), int(props[ready])
        # Without a pre-start command systemd can transition essway from
        # inactive to active at one timestamp. The shell still has work to do.
        if 0 < start <= end < 2**64 - 1 and (start < end or name == "supervisor"):
            windows[name] = (start, end)
    timings = {name: (end - start) / 1000 for name, (start, end) in windows.items()}
    if "dbus" in windows:
        timings["dbus_ready"] = windows["dbus"][1] / 1000
    # Type=simple activation includes ExecStartPre but precedes launcher
    # adoption. Keep this separate from both the menu and application gates.
    if "supervisor" in windows:
        timings["supervisor_active"] = windows["supervisor"][1] / 1000
    return timings


def bird_init_timings(log):
    # say() timestamps are CLOCK_MONOTONIC minus final PID1's boot_ns.
    # The buffered boot-mark payloads instead use absolute CLOCK_BOOTTIME.
    # The print-time prefix of a mark is not the time the mark occurred.
    stamp = r"([0-9]{1,12})\.([0-9]{3}) "
    lines = log.splitlines()
    banners = [i for i, line in enumerate(lines)
               if re.match(r"^\S+\s+bird-init pid\b", line)]
    if len(banners) != 1 or not re.fullmatch(stamp + r"bird-init pid 1", lines[banners[0]]):
        return {}
    banner = banners[0]

    labels = ("main-entry", "early-mounts-done", "directories-done", "links-done",
              "controls-done", "seed-dispatched", "machine-id-done",
              "control-setup-done", "initial-schedule-done")
    mark_indexes = [i for i, line in enumerate(lines)
                    if re.match(r"^\S+\s+boot-mark\b", line)]
    marks = [re.fullmatch(stamp + r"boot-mark ([a-z-]+) uptime_us=([0-9]{1,15})", lines[i])
             for i in mark_indexes]
    # prepare() adds this mark only when the kernel has /sys/kernel/files_later.
    if len(marks) == len(labels) + 1:
        labels = (*labels[:-2], "files-later-done", *labels[-2:])
    result = {}
    # All or none: unknown, malformed, missing, and duplicate marks don't
    # establish that the sequence belongs to one complete startup.
    if all(marks) and tuple(m[3] for m in marks) == labels and mark_indexes[0] > banner:
        times = [int(m[4]) for m in marks]
        if times[0] > 0 and times == sorted(times):
            for label, us in zip(labels, times):
                result[label.replace("-", "_") + "_boottime"] = us / 1000
            for label, before, after in zip(labels[1:], times, times[1:]):
                result[label.replace("-", "_") + "_since_prior"] = (after - before) / 1000
            # A mark occurs before its rounded print timestamp. Bound
            # the monotonic origin from all buffered prints, not by
            # assuming main-entry coincides exactly with boot_ns. A later
            # reader must account for the bounded suspend gap separately.
            prints = [int(m[1]) * 1000 + int(m[2]) for m in marks]
            low = max(0, max(us / 1000 - (printed + 1)
                             for us, printed in zip(times, prints)))
            high = (times[0] + 1) / 1000
            if prints == sorted(prints) and low <= high:
                result["origin_lower_if_unsuspended"] = low
                result["origin_upper_if_unsuspended"] = high

    # A stopped, restarted, failed, or partial service is not a clean
    # initial activation. Require exactly one start and one successful
    # exit (not merely the "active" state of a later invocation).
    for service in ("bird-mounts", "bird-warm", "bird-dev", "rocknix-automount", "bird-prepare-profiles",
                    "rocknix-autostart", "bird-usb-link", "bird-hwdb", "bird-coldplug",
                    "bird-readahead", "bird-crashlog", "bird-bluetooth"):
        name = re.escape(service)
        indexes = [i for i, line in enumerate(lines) if re.match(
            r"^\S+\s+" + name + r"\s+(?:start|exit|stop|fork:|skipped:|masked|did not stop)", line)]
        if len(indexes) != 2 or indexes[0] <= banner:
            continue
        start = re.fullmatch(stamp + name + r" start pid [1-9][0-9]{0,9}", lines[indexes[0]])
        end = re.fullmatch(stamp + name + r" exit code 0 after ([0-9]{1,12}) ms", lines[indexes[1]])
        if not start or not end:
            continue
        a = int(start[1]) * 1000 + int(start[2])
        b = int(end[1]) * 1000 + int(end[2])
        if a <= b:
            key = service.replace("-", "_")
            result[key + "_start_pid1_relative"] = a
            result[key + "_exit_pid1_relative"] = b
            # This duration comes from run[i].started, not from subtracting
            # two rounded log lines (which include the logging overhead).
            result[key + "_duration"] = int(end[3])
    return result


def native_clock_sample():
    # BOOTTIME - MONOTONIC bounds total suspend before this observation.
    # Collected offline with the boot sample; no resident worker or boot IO.
    try:
        before = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
        mono = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
        after = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    except (AttributeError, OSError):
        return {}
    if not 0 <= mono <= after or not 0 <= before <= after:
        return {}
    return dict(clock_observed_boottime=before / 1_000_000,
                suspend_gap_upper=(after - mono) / 1_000_000)


def read_bird_init_timings(path):
    try:
        return bird_init_timings(Path(path).read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return {}


def init_boundaries(log, steps):
    # Existing kernel messages bracket work around and within init steps.
    # Never pair a second systemd invocation or a partial trace by guess.
    def timestamp(pattern):
        hits = re.findall(r"^\[\s*(\d+)\.(\d{6})\]\s+" + pattern + r"$", log, re.M)
        if len(hits) == 1:
            sec, us = hits[0]
            return int(sec) * 1000000 + int(us)

    intervals = {}

    def interval(name, start, end):
        if start is not None and end is not None and start <= end:
            intervals[name] = (end - start) / 1000

    # Independent of the init script. This is an absolute Linux timestamp,
    # not time spent waiting by any individual consumer.
    crng = timestamp("random: crng init done")
    if crng is not None:
        intervals["crng_ready"] = crng / 1000
    # Linux emits "Unpacking initramfs..." after it has already unpacked
    # the built-in archive. This interval covers the external overlay.
    overlay = timestamp(r"Unpacking initramfs\.\.\.")
    freed = timestamp(r"Freeing initrd memory: \d+K")
    pid1 = timestamp("Run /init as init process")
    # Driver registration precedes the launcher's actual evdev readiness.
    pad = timestamp(r"input: H700 Gamepad as /devices/platform/rocknix-singleadc-joypad/input/input\d+")
    interval("gamepad_to_pid1", pad, pid1)
    interval("unpack_to_free", overlay, freed)
    if "unpack_to_free" in intervals and pid1 is not None and freed <= pid1:
        intervals["overlay_start"] = overlay / 1000
        intervals["free_to_pid1"] = (pid1 - freed) / 1000
    if next(iter(steps), None) == "load_modules":
        interval("pid1_to_steps", pid1, timestamp("bird-init step=load_modules"))
    if "mount_sysroot" in steps:
        start = timestamp("bird-init step=mount_sysroot")
        loop = timestamp(r"loop0: detected capacity change from 0 to [1-9]\d*")
        end = timestamp("bird-init step=mount_storage")
        if (None not in (start, loop, end) and start <= loop <= end
                and (end - start) / 1000 == steps["mount_sysroot"]):
            interval("sysroot_to_loop", start, loop)
            interval("sysroot_loop_to_storage", loop, end)
    if "storage_image" in steps:
        start = timestamp("bird-init step=storage_image")
        loop = timestamp(r"loop1: detected capacity change from 0 to [1-9]\d*")
        mounted = timestamp(r"EXT4-fs \(loop1\): mounted filesystem \S+ r/w .*")
        end = (timestamp("bird-init step=storage_policy")  # up to build 13
               or timestamp("bird-init step=storage_namespace"))
        if (None not in (start, loop, mounted, end) and start <= loop <= mounted <= end
                and (end - start) / 1000 == steps["storage_image"]):
            interval("storage_to_loop", start, loop)
            interval("storage_loop_to_ext4", loop, mounted)
            interval("storage_ext4_to_next", mounted, end)
    if steps:
        done = timestamp("bird-init step=done")
        banner = timestamp(r"systemd\[1\]: systemd \S+ running in system mode(?: .*)?")
        interval("done_to_systemd_banner", done, banner)
        marks = [timestamp("bird-handoff mark=" + label) for label in
                 ("before-handoff", "before-moves", "overlays-enter", "overlays-exit", "switch-root")]
        if done is not None and all(mark is not None for mark in marks) and [done, *marks] == sorted([done, *marks]):
            for name, start, end in zip(("done_to_handoff", "handoff", "mount_moves",
                                          "overlays_call", "overlays_to_switch_root"),
                                         [done, *marks[:-1]], marks):
                interval(name, start, end)
            intervals["switch_root_mark"] = marks[-1] / 1000
            if "check_disks" in steps:
                interval("disk_checks_to_switch_root", timestamp("bird-init step=check_disks"), marks[-1])
        setup = timestamp("kernel-overlays-setup: setup base modules")
        ready = timestamp("kernel-overlays-setup: done")
        if None not in (done, setup, ready, banner) and done <= setup <= ready <= banner:
            interval("done_to_overlays", done, setup)
            interval("overlays", setup, ready)
            interval("overlays_to_systemd_banner", ready, banner)
    return intervals


def init_steps(log):
    # Consecutive boundaries partition the loop, including time spent inside
    # mount_flash and mount_storage. A *_done interval measures the time
    # after the hook returns until the next step starts.
    matches = re.findall(r"^\[\s*(\d+)\.(\d{6})\]\s+bird-init step=([\w-]+)$", log, re.M)
    if not matches or matches[-1][2] != "done":
        return {}
    times = [(name, int(sec) * 1000000 + int(us)) for sec, us, name in matches]
    if len(dict(times)) != len(times):
        return {}
    durations = {}
    for (name, start), (_, end) in zip(times, times[1:]):
        if end < start:
            return {}
        durations[name] = (end - start) / 1000
    return durations


def disk_check(log):
    # The stock message records the target after the fixed-slot label check.
    # Time only a complete single-device check, never a later retry or rescan.
    matches = re.findall(r"^\[\s*(\d+)\.(\d{6})\]\s+"
                         r"(bird-init step=(?:check_disks|mount_flash)|Checking disk\(s\):[^\n]*)$",
                         log, re.M)
    if len(matches) != 3 or matches[0][2] != "bird-init step=check_disks" or \
            matches[2][2] != "bird-init step=mount_flash":
        return None
    target = re.fullmatch(r"Checking disk\(s\):\s+(/dev/mmcblk0p1|LABEL=BIRD)", matches[1][2])
    start, check, end = (int(sec) * 1000000 + int(us) for sec, us, _ in matches)
    if not target or not start <= check <= end:
        return None
    return target[1], (check - start) / 1000, (end - check) / 1000


def release_steps(log):
    # These boundaries nest inside init_release_loader. Reject partial,
    # duplicate or interleaved traces without losing the outer time.
    matches = re.findall(r"^\[\s*(\d+)\.(\d{6})\]\s+bird-init "
                         r"((?:step|release)=[\w-]+)$", log, re.M)
    loader = [i for i, (_, _, key) in enumerate(matches)
              if key.startswith("release=") or key in ("step=release_loader", "step=release_loader_done")]
    if not loader:
        return {}
    matches = matches[loader[0]:loader[-1] + 1]
    phases = tuple(key for _, _, key in matches)
    times = [int(sec) * 1000000 + int(us) for sec, us, _ in matches]
    if times != sorted(times):
        return {}
    # bird-onward opens storage before returning from the loader. Like
    # init_steps, end the bind at the first storage mark. Require all
    # three storage intervals and the return, even though we omit them.
    finish = ("step=release_loader_done",)
    storage = ("step=storage_image", "step=storage_namespace", "step=storage_done")
    # The native verifier checks the inventory, sizes and hashes in one
    # interval. Only the shell fallback marks the two inner boundaries.
    for inside in (("mount_setup", "inventory", "wait_images", "bind"),
                   ("mount_setup", "inventory", "sizes", "hashes", "wait_images", "bind"),
                   ("mount", "inventory", "sizes", "hashes", "bind")):
        prefix = ("step=release_loader", *("release=" + name for name in inside))
        if phases == prefix + finish:
            break
        if "sizes" not in inside and phases == prefix + storage + finish:
            times = times[:-len(storage)]
            break
    else:
        return {}
    if "sizes" not in inside:
        inside = ("mount_setup", "runtime", "wait_images", "bind")
    return {name: (end - start) / 1000 for name, start, end in
            zip(("hook", *inside), times, times[1:])}


def autostart_steps(lines):
    # A failed early preparation may be retried synchronously. Never blend
    # attempts or time a partial boot. User hooks may contain private names.
    fixed = ("fixed-platform", "ui-selection", "gpu-overclock", "controller", "setup",
             "logging", "perfmode", "suspend-policy", "pico8", "rumble", "audio",
             "turbo-mode", "fixed-sway", "application-ready", "cpu-governor")
    windows = {}
    previous = 0
    for line in lines:
        if line.startswith("Bird autostart timing step=custom:"):
            continue
        match = re.fullmatch(r"Bird autostart timing step=([a-z0-9-]+) "
                             r"start=([0-9]{1,10})\.([0-9]{2}) "
                             r"end=([0-9]{1,10})\.([0-9]{2}) status=0\n", line)
        if not match or match[1] in windows:
            return {}
        start = int(match[2]) * 1000 + int(match[3]) * 10
        end = int(match[4]) * 1000 + int(match[5]) * 10
        if not previous <= start <= end:
            return {}
        windows[match[1]] = [start, end]
        previous = end
    return windows if tuple(windows) in (fixed, fixed + ("usb-link",)) else {}


def display_and_late(log):
    # The panel logs the first display-on command half a second later. Only
    # newer drivers also tell us when DRM may unblank. Neither measures light.
    result = {}
    entries = re.findall(r"^\[[ \t]*\d+\.\d{6}\][ \t]+panel-mipi spi0\.0: woke (.*)$", log, re.M)
    if len(entries) == 1:
        panel = re.fullmatch(
            r"(-?\d{1,10}) ms(?: in the loader| at probe| at prepare)?, picture on (\d{1,10}) ms, "
            r"waits \d+ and \d+ ms, power mode [0-9a-f]{2} \(-?\d+\), self-test [0-9a-f]{2} \(-?\d+\)"
            r"(?:, light ready (\d{1,10}) ms)?", entries[0])
        if panel:
            woke, on = int(panel[1]), int(panel[2])
            if woke <= on and (panel[3] is None or on <= int(panel[3])):
                result["panel_picture_on"] = on
                if panel[3] is not None:
                    result["panel_light_ready"] = int(panel[3])

    # The split kernel uses the ARM counter directly, unlike the prefix
    # printed by dmesg. Never add the boot-clock offset to this mark.
    entries = re.findall(r"^\[[ \t]*\d+\.\d{6}\][ \t]+bird-late: all (.*)$", log, re.M)
    if len(entries) == 1:
        late = re.fullmatch(
            r"(\d{1,10}) blocks in place at (\d{1,10}) ms, (\d{1,10}) there at (\d{1,10}), "
            r"the last at (\d{1,10}), (\d{1,10}) misses, longest (\d{1,12}) us", entries[0])
        if late:
            blocks, done, first, start, last, misses, longest = map(int, late.groups())
            if blocks and first <= blocks and start <= last <= done:
                result.update(counter_to_late_all=done, late_misses=misses, late_longest=longest / 1000)
    return result


def sd_milestones(log):
    result = []
    for pattern in (r"sunxi-mmc 4020000\.mmc: initialized,",
                    r"mmc0: new .*SD(?:HC|XC)? card at address ",
                    r"mmcblk0: p1\b"):
        matches = re.findall(r"^\[\s*(\d+)\.(\d{6})\]\s+" + pattern, log, re.M)
        # Never combine an initial boot with a later removal or rescan.
        if len(matches) != 1:
            return None
        seconds, micros = matches[0]
        result.append(int(seconds) * 1000000 + int(micros))
    return result if result == sorted(result) else None


def sd_disk_stamp(log, milestones):
    # The disk capacity message precedes add_disk and its partition scan.
    # Match the same card announcement without recording card identifiers.
    if not milestones:
        return None
    cards = re.findall(r"^\[\s*\d+\.\d{6}\]\s+mmc0: new .*SD(?:HC|XC)? card at address ([\da-fA-F]{4})\b", log, re.M)
    disks = re.findall(r"^\[\s*(\d+)\.(\d{6})\]\s+mmcblk0: mmc0:([\da-fA-F]{4})\b", log, re.M)
    if len(cards) != 1 or len(disks) != 1 or cards[0].lower() != disks[0][2].lower():
        return None
    seconds, micros, _ = disks[0]
    stamp = int(seconds) * 1000000 + int(micros)
    return stamp if milestones[1] <= stamp <= milestones[2] else None


def tf1_io(proc):
    # Counters on TF1 include whole-disk reads missed by p1 and p2,
    # starting with partition discovery. Never add the three rows.
    try:
        uptime = (proc / "uptime").read_text().split()[0]
        stats = {}
        for line in (proc / "diskstats").read_text().splitlines():
            fields = line.split()
            if len(fields) < 3 or fields[2] not in ("mmcblk0", "mmcblk0p1", "mmcblk0p2"):
                continue
            part = "disk" if fields[2] == "mmcblk0" else fields[2][-2:]
            counters = fields[3:14]
            if part in stats or len(counters) < 11 or not all(n.isdecimal() for n in counters):
                return None
            stats[part] = dict(reads=int(counters[0]), read_sectors=int(counters[2]),
                               read_ms=int(counters[3]), writes=int(counters[4]),
                               write_sectors=int(counters[6]), write_ms=int(counters[7]))
        if "p1" in stats and "p2" in stats and re.fullmatch(r"\d+\.\d{2}", uptime):
            return dict(uptime_ms=int(uptime.replace(".", "")) * 10, **stats)
    except (IndexError, OSError, ValueError):
        pass
    return None


def diagnostic_request(root=Path("/storage/bird-data/Bird")):
    # Mirror capture-requested-diagnostics.sh precedence. This is a snapshot
    # of the marker at collection time, not proof that a capture succeeded.
    for name in ("stage5-idle-window.request", "boot-diagnostics.request"):
        if (root / name).exists():
            return name
    return None


def payload_sizes(identity):
    # Only the post-boot instrumented sample needs the sysboot load order.
    if not identity["manifest_sha256"]:
        return None
    manifest = Path(RELEASES_PATH) / identity["release_id"] / "deploy-manifest.tsv"
    try:
        body = manifest.read_bytes()
        if hashlib.sha256(body).hexdigest() != identity["manifest_sha256"]:
            return None
        rows = [line.split("\t") for line in body.decode().splitlines()]
        result = []
        for path in ("extlinux/extlinux.conf", "KERNEL", "bird-initramfs.cpio.gz", "dtb.img"):
            row, = [r for r in rows if r[:2] == ["file", path]]
            if len(row) != 5 or not row[3].isdigit():
                return None
            result.append(int(row[3]))
        return result
    except (OSError, ValueError):
        return None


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
    if KIND == "boot":
        io = tf1_io(proc)
    identity = boot_identity(proc, boot_id)
    try:
        log = Path(LOG_PATH).read_bytes().decode("utf-8", errors="replace")
    except FileNotFoundError:
        log = ""
    if KIND == "boot":
        try:
            sample["application_contract"] = Path(APPLICATION_PATH).read_bytes().decode(
                "ascii", errors="replace")
        except FileNotFoundError:
            sample["application_contract"] = None
        try:
            sample["profile_contract"] = Path(APPLICATION_PATH).with_name("profile-contract-ready").read_bytes().decode(
                "ascii", errors="replace")
        except FileNotFoundError:
            sample["profile_contract"] = None
        # The coordinator continues past failed steps. systemctl --failed
        # alone cannot distinguish those boots from clean ones.
        try:
            with open(BOOT_LOG_PATH, encoding="utf-8", errors="replace") as source:
                failures, timings, volumes = [], [], []
                stamps = {"prepare": [], "finish": []}
                for line in source:
                    if line.startswith("Bird autostart step failed: "):
                        failures.append(re.sub(r"custom:.*?( status=[0-9]+)?$", r"custom\1", line.rstrip()))
                    elif line.startswith("Bird autostart timing"):
                        timings.append(line)
                    elif line.startswith("Bird boot volume applied"):
                        volumes.append(line)
                    elif line.startswith("bird-ready "):
                        stamp = re.fullmatch(r"bird-ready (prepare|finish) uptime=(.*)\n?", line)
                        if stamp:
                            stamps[stamp[1]].append(stamp[2] if line.endswith("\n") else "")
                sample["failed_autostart_steps"] = failures
                # Keep only a single, complete clock reading per contract.
                precise = {k: v[0] for k, v in stamps.items()
                           if len(v) == 1 and re.fullmatch(r"[0-9]{1,12}\.[0-9]{6}", v[0])}
                if precise:
                    sample["contract_stamps"] = precise
                if len(volumes) == 1:
                    hit = re.fullmatch(r"Bird boot volume applied uptime=(\d{1,10})\.(\d{2})\n",
                                       volumes[0])
                    if hit:
                        sample["boot_volume_applied_ms"] = int(hit[1]) * 1000 + int(hit[2]) * 10
                if timings:
                    sample["autostart_steps_ms"] = autostart_steps(timings)
        except FileNotFoundError:
            sample["failed_autostart_steps"] = None
        kernel_log = read_dmesg()
        sample["display_and_late"] = display_and_late(kernel_log)
        sample["sd_milestones_us"] = sd_milestones(kernel_log)
        stamp = sd_disk_stamp(kernel_log, sample["sd_milestones_us"])
        if stamp is not None:
            sample["sd_disk_us"] = stamp
        if io and sample["sd_milestones_us"]:
            sample["tf1_io"] = io
        sample["init_steps_ms"] = init_steps(kernel_log)
        sample["init_steps_ms"].update(init_boundaries(kernel_log, sample["init_steps_ms"]))
        if "check_disks" in sample["init_steps_ms"]:
            disk = disk_check(kernel_log)
            if disk:
                sample["disk_target"] = disk[0]
                sample["init_steps_ms"].update(disk_select=disk[1], disk_check=disk[2])
        if "release_loader" in sample["init_steps_ms"]:
            sample["release_steps_ms"] = release_steps(kernel_log)
        sample["systemd_ms"] = systemd_timings()
        sample["native_init_ms"] = read_bird_init_timings(NATIVE_INIT_LOG_PATH)
        if "origin_lower_if_unsuspended" in sample["native_init_ms"]:
            sample["native_init_ms"].update(native_clock_sample())
    state = subprocess.run(["systemctl", "is-system-running"], capture_output=True,
                           text=True).stdout.strip()
    failed = subprocess.check_output(
        ["systemctl", "list-units", "--failed", "--plain", "--no-legend", "--no-pager"],
        text=True,
    )
    uboot = {}
    for name in ("bird,boot-ticks", "bird,boot-file-bytes", "bird,boot-detail", "bird,spl-ticks",
                 "bird,boot-loader", "bird,card-ticks"):
        try:
            uboot[name] = (proc / "device-tree/chosen" / name).read_bytes().hex()
        except FileNotFoundError:
            uboot[name] = None
    if uboot["bird,boot-loader"]:
        words = (proc / "cmdline").read_text().split()
        uboot["panel_named"] = "bird.panel=original" in words or "bird.panel=revised" in words
    if KIND == "boot" and uboot["bird,boot-file-bytes"]:
        sample["sysboot_sizes"] = payload_sizes(identity)
    sample.update(identity, launcher_log=log, systemd_state=state, uboot_ticks=uboot,
                  diagnostic_request=diagnostic_request(),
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


def parse_boot(log, application_contract=None, profile_contract=None, stamps=None):
    # Remember the first line of each kind even when its fields are invalid.
    patterns = {
        "launcher_start": (r"^direct launcher start\b", r"^direct launcher start boot_ms=([0-9]+)$"),
        "input_ready": (r"^input /dev/input/event[0-9]+\b",
                        r"^input /dev/input/event[0-9]+ name=.+ map=\S+ ready_boot_ms=([0-9]+)$"),
        "first_frame_visible": (r"^first_frame_visible\b",
                                r"^first_frame_visible boot_ms=([0-9]+) input_ready=1(?: |$)"),
        # A start straight into a game draws no menu: not the same as usable.
        "black_frame_visible": (r"^black_frame_visible\b",
                                r"^black_frame_visible boot_ms=([0-9]+) input_ready=1(?: |$)"),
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
    black = values.pop("black_frame_visible", None)
    missing = [name for name in BOOT_METRICS if name not in values]
    metrics = {name: values[name] for name in BOOT_METRICS if name in values}
    if black is not None:
        metrics["black_usable"] = black
    # 999-export and bird-ready publish whole centiseconds since boot.
    # Early samples can precede this independent, later readiness boundary.
    contract = re.fullmatch(
        r"contract_revision=bird-application-v1\npublished_uptime=([0-9]+)\.([0-9]{2})\n",
        application_contract or "")
    if contract:
        metrics["application_ready"] = int(contract[1]) * 1000 + int(contract[2]) * 10
    profile = re.fullmatch(
        r"contract_revision=bird-profiles-v1\npublished_uptime=([0-9]+)\.([0-9]{2})\n",
        profile_contract or "")
    if profile:
        metrics["profile_ready"] = int(profile[1]) * 1000 + int(profile[2]) * 10
    # bird-ready logs the same clock reading in microseconds. Keep the
    # separate measurement only when it agrees with the published file.
    for step, name, marker in (("prepare", "profile_publish", profile), ("finish", "application_publish", contract)):
        value = stamps.get(step) if isinstance(stamps, dict) else None
        if (marker and isinstance(value, str) and re.fullmatch(r"[0-9]{1,12}\.[0-9]{6}", value)
                and value[:-4] == f"{marker[1]}.{marker[2]}"):
            metrics[name] = int(value.replace(".", "")) / 1000
    return dict(metrics=metrics, valid=not missing, missing=missing)


# Slots after the counter frequency in /chosen/bird,boot-ticks. Differences
# within one record need no assumption about the counter's reset origin.
UBOOT_TICK_SLOTS = ("uboot_init_f", "uboot_init_f_done", "uboot_init_r", "uboot_main_loop",
                    "uboot_file0", "uboot_file1", "uboot_file2", "uboot_file3", "uboot_file4",
                    "uboot_booti", "uboot_decompressed", "uboot_kernel_placed", "uboot_fdt_fixup")


SPL_TICK_SLOTS = ("entry", "rails", "ram", "card", "read", "jump")
SPL_INTERVALS = ("spl_entry", *(f"spl_{start}_to_{end}" for start, end in
                                zip(SPL_TICK_SLOTS, SPL_TICK_SLOTS[1:] + ("init_f",))))


def parse_spl_ticks(encoded, frequency, init_f):
    """Optional six physical-counter samples preceding proper's first tick."""
    if (frequency != 24_000_000 or not isinstance(encoded, str)
            or not re.fullmatch("[0-9a-fA-F]{96}", encoded)):
        return {}
    ticks = struct.unpack(">6Q", bytes.fromhex(encoded))
    points = (0, *ticks, init_f)
    if any(a >= b for a, b in zip(points, points[1:])):
        return {}
    metrics = {f"spl_{name}": tick * 1000 / frequency for name, tick in zip(SPL_TICK_SLOTS, ticks)}
    for name, a, b in zip(SPL_INTERVALS[1:], ticks, points[2:]):
        metrics[name] = (b - a) * 1000 / frequency
    return metrics


def parse_card_ticks(encoded, frequency, choice, kernel):
    """Three disjoint parts of the interval from choosing the build to reading the kernel.

    START can use the first pieces of the kernel for the speed check.
    The other three marks of a recording START are file events in their
    own order, outside the seven card slots.
    """
    if (frequency != 24_000_000 or not isinstance(encoded, str)
            or len(encoded) not in (7 * 16, 10 * 16) or not re.fullmatch("[0-9a-fA-F]+", encoded)):
        return {}
    ticks = struct.unpack(">7Q", bytes.fromhex(encoded[:112]))
    begin, end = ticks[0], ticks[6]
    present = [n for n in ticks if n]
    if not 0 < choice < begin < end < kernel or any(a >= b for a, b in zip(present, present[1:])):
        return {}
    return {"uboot_choice_to_card": (begin - choice) * 1000 / frequency,
            "uboot_card_setup": (end - begin) * 1000 / frequency,
            "uboot_card_to_kernel": (kernel - end) * 1000 / frequency}


def parse_uboot_ticks(raw, sizes=None):
    """Return pre-kernel milestones in ms from counter zero, or {} without them."""
    encoded = raw.get("bird,boot-ticks") if raw else None
    if (not isinstance(encoded, str) or len(encoded) != 16 * (1 + len(UBOOT_TICK_SLOTS))
            or not re.fullmatch("[0-9a-fA-F]+", encoded)):
        return {}
    frequency, *ticks = struct.unpack(f">{1 + len(UBOOT_TICK_SLOTS)}Q", bytes.fromhex(encoded))
    observed = [tick for tick in ticks if tick]
    # bird-boot keeps the file slots by name. With a named panel it can
    # finish the tree (file3) between the kernel and the archive (file2).
    # Its ordinary and recovery paths leave file3 equal to file2.
    bird = raw.get("bird,boot-loader") == b"bird-boot 1\0".hex()
    tree_before_archive = bird and raw.get("panel_named") is True and ticks[7] < ticks[6]
    if tree_before_archive:
        if not (frequency == 24_000_000 and all(ticks[:8]) and not ticks[8] and all(ticks[9:])
                and ticks[1] == ticks[2] == ticks[3] and ticks[6] == ticks[9] and ticks[10] == ticks[11]):
            return {}
        observed[6], observed[7] = observed[7], observed[6]
    if not 0 < frequency <= 0xffffffff or observed != sorted(observed):
        return {}
    metrics = {name: tick * 1000 / frequency
               for name, tick in zip(UBOOT_TICK_SLOTS, ticks) if tick}
    metrics.update(parse_spl_ticks(raw.get("bird,spl-ticks"), frequency, ticks[0]))
    if bird:
        metrics.update(parse_card_ticks(raw.get("bird,card-ticks"), frequency, ticks[4], ticks[5]))
    # What falcon mode (SPL straight to Linux) would skip: U-Boot proper's own
    # start-up and the extlinux/FAT step before the first payload. The README's
    # rule: under about 150 ms, falcon is not worth its risk.
    if not bird and {"uboot_init_f", "uboot_main_loop", "uboot_file0"} <= metrics.keys():
        metrics["uboot_proper_startup"] = metrics["uboot_main_loop"] - metrics["uboot_init_f"]
        metrics["uboot_extlinux"] = metrics["uboot_file0"] - metrics["uboot_main_loop"]
        metrics["falcon_skippable"] = metrics["uboot_file0"] - metrics["uboot_init_f"]
    # File ticks are completion markers. Include intervening parser and
    # filesystem work. Missing slots must never borrow a neighbouring tick.
    files = (("file1", "file3"), ("file3", "file2")) if tree_before_archive else (
        ("file1", "file2"), ("file2", "file3"), ("file3", "file4"))
    for start, end in (("init_f", "init_f_done"), ("init_f_done", "init_r"),
                       ("init_r", "main_loop"), ("file0", "file1"), *files, ("booti", "decompressed"),
                       ("decompressed", "kernel_placed"), ("kernel_placed", "fdt_fixup")):
        before, after = "uboot_" + start, "uboot_" + end
        if before in metrics and after in metrics:
            metrics[f"{before}_to_{end}"] = metrics[after] - metrics[before]
    # The fixed sysboot recipe retrieves exactly four files. Generic tick
    # intervals remain useful when the order or recorded lengths differ.
    lengths = raw.get("bird,boot-file-bytes")
    if (not bird and sizes and len(sizes) == 4 and min(sizes) > 0 and isinstance(lengths, str)
            and re.fullmatch("[a-fA-F0-9]{80}", lengths)
            and struct.unpack(">5Q", bytes.fromhex(lengths)) == (*sizes, 0)
            and all(f"uboot_file{i}" in metrics for i in range(4))
            and "uboot_file4" not in metrics):
        for i, payload in enumerate(("kernel", "initramfs", "dtb")):
            metrics[f"uboot_{payload}_load"] = metrics[f"uboot_file{i}_to_file{i+1}"]
        if "uboot_booti" in metrics:
            metrics["uboot_dtb_to_booti"] = metrics["uboot_booti"] - metrics["uboot_file3"]
    return metrics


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


def run_collector(script, **options):
    return require_success(usb("ssh", "LC_ALL=C /usr/bin/python3 -B -", script=script, **options))


def collect_sample(kind, expected_boot=None, settle=0, label=None, *, execute=run_collector):
    settings = dict(KIND=kind, EXPECTED_BOOT=expected_boot, SETTLE=settle,
                    MEMINFO_KEYS=MEMINFO_KEYS, LOG_PATH=LOG_PATH, APPLICATION_PATH=APPLICATION_PATH,
                    BOOT_LOG_PATH=BOOT_LOG_PATH, NATIVE_INIT_LOG_PATH=NATIVE_INIT_LOG_PATH,
                    RELEASES_PATH=RELEASES_PATH)
    script = "".join(f"{name} = {value!r}\n" for name, value in settings.items())
    script += DEVICE_COLLECTOR + '\nprint(json.dumps(collect(Path("/proc"))))\n'
    output = execute(script, timeout=settle + 30)
    sample = json.loads(output)
    sample.update(schema_version=1, kind=kind, host_utc=datetime.now(timezone.utc).isoformat())
    if kind == "boot":
        sample.update(parse_boot(sample["launcher_log"], sample.get("application_contract"),
                                 sample.get("profile_contract"), sample.get("contract_stamps")))
        sample["metrics"].update(parse_uboot_ticks(sample.get("uboot_ticks"), sample.get("sysboot_sizes")))
        if "boot_volume_applied_ms" in sample:
            sample["metrics"]["boot_volume_applied"] = sample["boot_volume_applied_ms"]
        sample["metrics"].update(sample.get("display_and_late", {}))
        sd = sample.get("sd_milestones_us")
        if sd:
            times = [*sd, sd[-1] - sd[0]]
            sample["metrics"].update(zip(SD_METRICS, (us / 1000 for us in times)))
        for prefix, field in (("init_", "init_steps_ms"), ("release_", "release_steps_ms"),
                              ("systemd_", "systemd_ms"), ("native_init_", "native_init_ms")):
            for name, ms in sample.get(field, {}).items():
                sample["metrics"][prefix + name] = ms
        for name, (start, end) in sample.get("autostart_steps_ms", {}).items():
            sample["metrics"]["autostart_" + name.replace("-", "_")] = end - start
    else:
        processes = sample["processes"]
        totals = {f"total_{key}": sum(process[key] for process in processes)
                  for key in ("pss_kib", "uss_kib", "rss_kib", "pss_anon_kib", "pss_file_kib",
                              "pss_shmem_kib", "swappss_kib", "private_dirty_kib")
                  if key in ("pss_kib", "uss_kib", "rss_kib") or
                  (processes and all(key in process for process in processes))}
        sample.update(label=label, valid=True, metrics={**sample["meminfo_kib"], **totals})
    return sample


def build_clock_probe():
    with tempfile.TemporaryDirectory(prefix="bird-boot-clock-") as directory:
        work = Path(directory)
        assembly = work / "counter.S"
        obj = work / "counter.o"
        binary = work / "counter"
        assembly.write_text(CLOCK_PROBE_ASSEMBLY, encoding="ascii")
        clang = "/opt/homebrew/opt/llvm/bin/clang" if sys.platform == "darwin" else "clang"
        lld = "/opt/homebrew/opt/lld/bin/ld.lld" if sys.platform == "darwin" else "ld.lld"
        commands = (
            [clang, "--target=aarch64-linux-gnu", "-c", assembly, "-o", obj],
            [lld, "-static", "--build-id=none", "-s", "-e", "_start", "-o", binary, obj],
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


def collect_boot_clock(*, execute=run_collector, probe=None):
    encoded = base64.b64encode(build_clock_probe() if probe is None else probe).decode("ascii")
    script = f"PROBE = {encoded!r}\nRELEASES_PATH = {RELEASES_PATH!r}\n"
    script += DEVICE_CLOCK_COLLECTOR
    script += '\nprint(json.dumps(collect_boot_clock(Path("/proc"))))\n'
    output = execute(script)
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


def pair_boot_clock(sample, clock):
    """Attach only measurements of this exact boot and deployed release."""
    for field in ("boot_id", "release_id", "kernel_release", "manifest_sha256"):
        if not sample.get(field) or sample[field] != clock.get(field):
            raise ValueError(f"boot-clock missing or mismatched {field}")
    low = clock["counter_minus_boottime_min_ns"]
    high = clock["counter_minus_boottime_max_ns"]
    # Preserve the raw bounds. A descheduled probe can span many ticks.
    if high < low or high - low > 1_000_000:
        raise ValueError("boot-clock window invalid or wider than 1 ms")
    offset = (low + high) / 2_000_000
    sample["boot_clock"] = clock
    sample["metrics"]["counter_minus_boottime"] = offset
    if "usable" in sample["metrics"]:
        sample["metrics"]["counter_to_usable"] = offset + sample["metrics"]["usable"]


# Shutdown (Stage 12 L2). USB replies are a host-side proxy. The link can
# stop answering before the kernel finishes shutting down.
USB_SLOT = os.environ.get("BIRD_USB_SLOT", "0")
if len(USB_SLOT) != 1 or USB_SLOT not in "0123456789":
    raise SystemExit("BIRD_USB_SLOT must be a single digit")
DEVICE_IP = f"10.55.{USB_SLOT}.1"
ORDERED_SHUTDOWN_FLAG = "/storage/bird-data/Bird/dev/ordered-shutdown"
SUPERVISOR = "/flash/bird/supervisor.sh"
SHUTDOWN_LOG_DIR = "/storage/bird-data/Bird/log"


def probe_alive(timeout=0.02):
    """True while the device's kernel answers a ping on the USB network.

    macOS allows ICMP echo without root. A TCP probe of a closed port does not
    work: macOS retries a refused connection for up to a second.
    """
    packet = struct.pack("!BBHHH", 8, 0, 0xF7FF, 0, 0)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_ICMP) as sock:
            sock.settimeout(timeout)
            sock.sendto(packet, (DEVICE_IP, 0))
            return sock.recvfrom(256)[1][0] == DEVICE_IP
    except OSError:
        return False


class LinkWatch(threading.Thread):
    """Poll the device every few ms and keep the last time it answered."""

    def __init__(self, probe=probe_alive, clock=time.monotonic, interval=0.002, dead_after=0.5,
                 limit=120):
        super().__init__(daemon=True)
        self.probe, self.clock, self.interval = probe, clock, interval
        self.dead_after, self.limit = dead_after, limit
        self.last_alive = None
        self.gone = threading.Event()

    def run(self):
        started = self.clock()
        while self.clock() - started < self.limit:
            now = self.clock()
            if self.probe():
                self.last_alive = self.clock()
            elif self.last_alive is not None and now - self.last_alive >= self.dead_after:
                self.gone.set()
                return
            time.sleep(self.interval)


def parse_shutdown_log(text, *, reboot_output=None, boot_id=None):
    """Device-side request offsets and intervals from /proc/uptime."""
    uptime = r" uptime=([0-9]{1,12}(?:\.[0-9]{1,9})?)$"
    empty = dict(metrics={}, device_mode=None)
    if reboot_output is None:
        prefix = re.escape(boot_id[:8]) if boot_id else r"\S+"
        request = re.search(rf"^Bird shutdown requested boot_id={prefix} mode=(fast|ordered)" + uptime, text, re.M)
        if not request or text.count("Bird shutdown requested ") != 1:
            return empty
        text = text[request.end():]
        dispatch_log = text
        dispatch_prefix = rf"^Bird shutdown dispatch ready boot_id={prefix}"
    else:
        # Reboot appends only the checkpoint to the previous boot's log.
        # Request and dispatch are emitted by this SSH command instead.
        output = "\n".join(reboot_output)
        ack = re.search(r"^bird dev request=reboot" + uptime, output, re.M)
        request = re.search(r"^bird reboot requested mode=(fast|ordered)" + uptime, output, re.M)
        if (not ack or not request or ack.end() > request.start() or float(ack[1]) > float(request[2])
                or output.count("bird dev request=") != 1 or output.count("bird reboot requested ") != 1):
            return empty
        dispatch_log = output[request.end():]
        dispatch_prefix = r"^bird reboot dispatch ready"
        if "Bird shutdown requested " in text:
            text = ""  # A different action wrote this log.
    mode, origin = request[1], float(request[2])
    metrics = {}
    dispatches = re.findall(dispatch_prefix + uptime, dispatch_log, re.M)
    end = math.inf
    if len(dispatches) == 1 and float(dispatches[0]) >= origin:
        dispatch = float(dispatches[0])
        metrics["device_dispatch_ready"] = round((dispatch - origin) * 1000, 3)
        # The menu supervisor is separate from the benchmark's request client.
        # Its existing TERM trap gives a post-dispatch observation. Require a
        # single lifetime spanning the request, excluding supervisor restarts.
        events = re.findall(r"^bird supervisor (?:boot_id|signal)=.*$", text, re.M)
        if boot_id and len(events) == 2:
            start = re.fullmatch(rf"bird supervisor boot_id={re.escape(boot_id[:8])} "
                                 r"release_id=\S+ start uptime=(\d+\.\d{2})", events[0])
            term = re.fullmatch(r"bird supervisor signal=TERM uptime=(\d+\.\d{2})", events[1])
            if start and term and float(start[1]) <= origin and float(term[1]) >= dispatch:
                metrics["device_dispatch_to_term"] = round((float(term[1]) - dispatch) * 1000, 3)
        # Ordered checkpoints run from shutdown.target, after the request is queued.
        if mode == "fast":
            end = dispatch
    checkpoints = []
    for match in re.finditer(r"^Bird fixed shutdown save (start|ready)" + uptime, text, re.M):
        event, stamp = match[1], float(match[2])
        if origin <= stamp <= end:
            checkpoints.append((event, stamp, match))
    phases = [event for event, _, _ in checkpoints]
    result = dict(metrics=metrics, device_mode=mode)
    if phases in (["start"], ["start", "ready"]) and checkpoints[-1][1] >= checkpoints[0][1]:
        for event, stamp, _ in checkpoints:
            metrics[f"device_checkpoint_{event}"] = round((stamp - origin) * 1000, 3)
        # A dirty checkpoint includes durable writes. Do not classify it
        # from a stale comparison or a checkpoint which never finished.
        if len(checkpoints) == 2:
            body = text[checkpoints[0][2].end():checkpoints[1][2].start()]
            kinds = re.findall(r"^config stage=compare result=(.*)$", body, re.M)
            if kinds in (["changed"], ["unchanged"]):
                result["checkpoint"] = kinds[0]
    return result


def shutdown_receipts(stream, clock):
    """Stamp complete SSH lines at receipt, sharing a timestamp for a single read."""
    partial = b""
    while block := stream.read1(8192):
        stamp = clock()
        lines = (partial + block).split(b"\n")
        partial = lines.pop()
        for line in lines:
            yield line.rstrip(b"\r").decode(errors="replace"), stamp
    # Link loss can cut a dispatch timestamp in half. Ignore an unfinished line.


def shutdown_origin(settle):
    if settle is None:
        return {"boot_id": require_success(usb("ssh", f"cat {BOOT_ID}")).strip()}
    # Closed-lid boots park cores late. Use device uptime so USB reconnect
    # jitter does not determine whether the request races fake suspend.
    script = f"SETTLE = {settle!r}\nRELEASES_PATH = {RELEASES_PATH!r}\n" + DEVICE_IDENTITY + r'''
import time
import json

proc = Path("/proc")
def read(name):
    return Path(name).read_text().strip()

while True:
    uptime = float(read("/proc/uptime").split()[0])
    if uptime >= SETTLE:
        break
    time.sleep(SETTLE - uptime)
sample = boot_identity(proc, read("/proc/sys/kernel/random/boot_id"))
sample["pre_request"] = dict(uptime=uptime, cpus=read("/sys/devices/system/cpu/online"),
    governor=read("/sys/devices/system/cpu/cpufreq/policy0/scaling_governor"),
    bl_power=read("/sys/class/backlight/backlight/bl_power"))
print(json.dumps(sample))
'''
    return json.loads(require_success(usb("ssh", "LC_ALL=C /usr/bin/python3 -B -",
                                          script=script, timeout=settle + 30)))


def shutdown_sample(action, mode, timeout, watch_factory=LinkWatch, clock=time.monotonic, *, settle=None):
    origin = shutdown_origin(settle)
    previous = origin["boot_id"]
    if not previous:
        raise RuntimeError("device returned an empty boot_id before shutdown")
    flag = (f"mkdir -p {ORDERED_SHUTDOWN_FLAG.rsplit('/', 1)[0]} && : >{ORDERED_SHUTDOWN_FLAG}"
            if mode == "ordered" else f"rm -f {ORDERED_SHUTDOWN_FLAG}")
    require_success(usb("ssh", flag))
    watch = watch_factory()
    watch.start()
    deadline = clock() + 5
    while watch.last_alive is None:
        if clock() > deadline:
            raise RuntimeError(f"no answer from {DEVICE_IP} before the request")
        time.sleep(0.01)
    program = os.environ.get("BIRD_BENCH_USB", str(ROOT / "bird-usb.sh"))
    request = subprocess.Popen([program, "ssh", f"exec {SUPERVISOR} --request-{action}"],
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL)
    accepted = None
    dispatches = []
    lines = []
    for line, stamp in shutdown_receipts(request.stdout, clock):
        lines.append(line)
        if accepted is None and line.startswith(f"bird dev request={action} uptime="):
            accepted = stamp
        if line.startswith("bird reboot dispatch ready uptime="):
            dispatches.append(stamp)
    request.wait()
    if accepted is None:
        raise RuntimeError("the device never acknowledged the request: "
                           + (" | ".join(lines) or "no output"))
    if not watch.gone.wait(60):
        raise RuntimeError("the device kept answering for 60 s after the request")
    last_reply = watch.last_alive
    if action == "poweroff":
        print("bird-bench: USB replies stopped. Once the device powers off, press the power key to restart it.",
              file=sys.stderr)
    new_boot = wait_for_boot(previous, timeout)
    if mode == "ordered":
        # Never leave the device on the slow path after a measurement.
        require_success(usb("ssh", f"rm -f {ORDERED_SHUTDOWN_FLAG}"))
    # Fetch only the two marker families, keeping paths and content details
    # out of the captured data. No extra process runs during shutdown.
    log = usb("ssh", f"cat {SHUTDOWN_LOG_DIR}/shutdown-{previous[:8]}.log; "
                     "grep -E '^bird supervisor (boot_id|signal)=' "
                     f"{SHUTDOWN_LOG_DIR}/stock-root-supervisor-{previous[:8]}.log").stdout
    device = parse_shutdown_log(log, reboot_output=lines if action == "reboot" else None, boot_id=previous)
    missing = []
    if last_reply <= accepted:
        missing.append("USB reply after acknowledgement")
    if device["device_mode"] is not None and device["device_mode"] != mode:
        missing.append(f"requested {mode} mode (device reported {device['device_mode']})")
    metrics = dict(device["metrics"])
    if not missing:
        metrics["shutdown"] = round((last_reply - accepted) * 1000, 3)
        # Reboot reports dispatch live. Poweroff writes it only to the card.
        # Never mix device uptime with receipt times or infer a split when
        # SSH buffered both markers together or delivered dispatch too late.
        if (action == "reboot" and "device_dispatch_ready" in metrics
                and len(dispatches) == 1 and accepted < dispatches[0] < last_reply):
            metrics["host_ack_to_dispatch"] = round((dispatches[0] - accepted) * 1000, 3)
            metrics["host_dispatch_to_last_reply"] = round((last_reply - dispatches[0]) * 1000, 3)
    return dict(schema_version=1, kind="shutdown", label=f"{action}-{mode}",
                **origin, next_boot_id=new_boot, valid=not missing, missing=missing,
                device_mode=device["device_mode"], checkpoint=device.get("checkpoint"),
                request_output=lines, metrics=metrics,
                host_utc=datetime.now(timezone.utc).isoformat())


def summarize(values):
    values = sorted(values)
    if len(values) == 1:
        p25 = p75 = values[0]
    else:
        p25, _, p75 = statistics.quantiles(values, n=4, method="inclusive")
    return dict(n=len(values), median=statistics.median(values), min=values[0],
                max=values[-1], p25=p25, p75=p75, spread=p75 - p25)


def readiness_waits(rows, navigate_ms):
    # Keep the timestamps from each boot paired. Subtracting medians hides
    # variation in menu time, and adding waits double-counts their overlap.
    boots = [row["metrics"] for row in rows]
    waits = {}
    for gate in ("storage", "application"):
        ready = gate + "_ready"
        if all("usable" in boot and ready in boot for boot in boots):
            waits[gate + "_wait"] = [
                max(0, boot[ready] - boot["usable"] - navigate_ms) for boot in boots
            ]
    if len(waits) == 2:
        waits["combined_wait"] = list(map(max, waits["storage_wait"], waits["application_wait"]))
    return waits


def pid1_menu_intervals(values):
    # The collector only emits free_to_pid1 for a unique, ordered set
    # of kernel markers. Reconstruct that timestamp even for old captures.
    kernel = ("init_overlay_start", "init_unpack_to_free", "init_free_to_pid1")
    menu = ("launcher_start", "input_ready", "usable")
    if not all(name in values and values[name] >= 0 for name in kernel + menu):
        return {}
    pid1 = round(sum(values[name] for name in kernel), 3)
    if not pid1 <= values["launcher_start"] <= values["input_ready"] <= values["usable"]:
        return {}
    return {"init_pid1_to_" + name: round(values[name] - pid1, 3) for name in menu}


def boot_readiness_intervals(values):
    # Every interval is calculated inside one row, before aggregating boots.
    # Preserve the old cross-clock difference for earlier reports. Even
    # without a suspend, printk and CLOCK_BOOTTIME can have different
    # origins. Use only the latter for menu, PID 1 and publication. Never
    # substitute a centisecond stamp for a missing precise one.
    pairs = (("readiness_menu_to_storage", "usable", "storage_ready"),
             ("readiness_storage_to_application", "storage_ready", "application_ready"),
             ("readiness_menu_to_native_init", "usable", "native_init_main_entry_boottime"),
             ("readiness_menu_to_application_publish", "usable", "application_publish"),
             ("readiness_storage_to_application_publish", "storage_ready", "application_publish"),
             ("readiness_native_init_to_application_publish", "native_init_main_entry_boottime", "application_publish"),
             ("readiness_profile_to_application_publish", "profile_publish", "application_publish"),
             ("native_init_switch_root_to_main_entry", "init_switch_root_mark",
              "native_init_main_entry_boottime"))
    return {name: round(values[end] - values[start], 3)
            for name, start, end in pairs
            if start in values and end in values
            and math.isfinite(values[start]) and math.isfinite(values[end])
            and 0 <= values[start] <= values[end]}


def metric_unit(kind, name):
    if kind == "boot" and name == "late_misses":
        return "count"
    return "KiB" if kind == "mem" else "ms"


def print_report(datasets, *, navigate_ms=None):
    kinds = {sample["kind"] for _, rows in datasets for sample in rows}
    if kinds != {"shutdown"}:
        print(LOG_SOURCE)
    if any("boot_clock" in row for _, rows in datasets for row in rows):
        print("Counter times use the ARM counter origin. Physical power-on time is unverified.")
    if any(name.startswith("native_init_") for _, rows in datasets for row in rows
           for name in row.get("metrics", {})):
        print("Native boot-mark payloads are CLOCK_BOOTTIME. Service *_pid1_relative "
              "offsets start at final PID1's monotonic origin, not kernel entry. "
              "Switch-root-to-main-entry is a raw difference between printk and BOOTTIME. "
              "Their origins can differ even without suspend. Use readiness_* for elapsed times.")
    if "shutdown" in kinds:
        print("shutdown measures SSH acknowledgement to last USB ping reply on the host. "
              "Physical power loss requires a separate observation.")
        print("host_* intervals split at receipt of the reboot dispatch line. "
              "Device offsets start at the supervisor request. device_dispatch_to_term "
              "times dispatch to the menu supervisor's TERM handler on the handheld.")
    print("Spread = p75 − p25 (inclusive quartiles).")
    summaries = []
    has_errors = False
    for path, rows in datasets:
        invalid = [sample for sample in rows if not sample["valid"]]
        has_errors |= bool(invalid)
        print(f"{path} ({len(rows)} samples, {len(invalid)} invalid)")
        for marker in ("boot-diagnostics.request", "stage5-idle-window.request"):
            armed = sum(sample.get("diagnostic_request") == marker for sample in rows)
            if armed:
                print(f"  {marker} present during {armed}/{len(rows)} samples. "
                      "Post-boot diagnostics may compete with the first launch.")
        for sample in invalid:
            print(f"  {sample['boot_id']} missing {', '.join(sample['missing'])}")
        for sample in rows:
            if sample.get("failed_units"):
                print(f"  {sample['boot_id']} failed units: {', '.join(sample['failed_units'])}")
            if sample.get("failed_autostart_steps", []) is None:
                print(f"  {sample['boot_id']} autostart log unavailable")
            for failure in sample.get("failed_autostart_steps") or []:
                print(f"  {sample['boot_id']} {failure}")
        valid = [sample for sample in rows if sample["valid"]]
        identities = {
            (sample["kind"], sample.get("release_id"), sample.get("manifest_sha256"),
             sample.get("kernel_release"),
             sample.get("label") if sample["kind"] in ("mem", "shutdown") else None)
            for sample in valid
        }
        unique_boots = [sample["boot_id"] for sample in valid if sample["kind"] == "boot"
                        and sample.get("boot_id")]
        power_states = {(state["cpus"], state["governor"], state["bl_power"])
                        for sample in valid if (state := sample.get("pre_request"))}
        for cpus, governor, panel in sorted(power_states):
            print(f"  pre-request online={cpus} governor={governor} bl_power={panel}")
        if len(power_states) > 1:
            print("  Mixed pre-request power states. Measure settled boots in separate files.")
            summaries.append({})
            has_errors = True
            continue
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
            values = sample["metrics"]
            if sample["kind"] == "boot":
                values = dict(values, **pid1_menu_intervals(values), **boot_readiness_intervals(values))
            if sample["kind"] == "boot" and "counter_minus_boottime" in values:
                # Pair each readiness event with its own offset before
                # summarizing. This also works for earlier --clock captures.
                offset = values["counter_minus_boottime"]
                for gate in ("launcher_start", "input_ready", "panel_picture_on", "panel_light_ready",
                             "storage_ready", "profile_ready", "application_ready", "profile_publish", "application_publish"):
                    if gate in values:
                        values["counter_to_" + gate] = offset + values[gate]
            for name, value in values.items():
                metrics.setdefault((sample["kind"], label, name), []).append(value)
            checkpoint = sample.get("checkpoint")
            if sample["kind"] == "shutdown" and checkpoint in ("changed", "unchanged"):
                for name in ("shutdown", "host_ack_to_dispatch", "host_dispatch_to_last_reply",
                             "device_dispatch_ready", "device_dispatch_to_term"):
                    if name in sample["metrics"]:
                        metrics.setdefault(("shutdown", label, name + "_" + checkpoint), []).append(
                            sample["metrics"][name])
        if navigate_ms is not None and valid and valid[0]["kind"] == "boot":
            waits = readiness_waits(valid, navigate_ms)
            print(f"  Estimated waits for selection {navigate_ms} ms after the usable menu, "
                  "excluding game startup. Combined wait ends at the later gate.")
            for name, values in waits.items():
                metrics["boot", None, name] = values
        summary = {key: summarize(values) for key, values in metrics.items()}
        if any("application_contract" in sample for sample in valid):
            count = len(metrics.get(("boot", None, "application_ready"), []))
            if count != len(valid):
                print(f"  application_ready unavailable or malformed on {len(valid) - count} "
                      "boot(s). Increase --settle or check the application contract.")
                summary.pop(("boot", None, "application_ready"), None)
        if any("disk_target" in sample for sample in valid):
            targets = [sample.get("disk_target") for sample in valid]
            tf1, label = targets.count("/dev/mmcblk0p1"), targets.count("LABEL=BIRD")
            print(f"  Disk targets: TF1={tf1} label lookup={label} unknown={len(valid) - tf1 - label}")
        if any("sd_milestones_us" in sample for sample in valid):
            count = len(metrics.get(("boot", None, "sd_partitions"), []))
            if count != len(valid):
                print(f"  SD milestones unavailable or ambiguous on {len(valid) - count} boot(s).")
                for name in SD_METRICS:
                    summary.pop(("boot", None, name), None)
        for key in metrics:
            optional = key[2] in ("boot_volume_applied", "profile_ready", "profile_publish", "application_publish") or key[2].startswith(
                ("init_", "release_", "autostart_", "systemd_", "native_init_", "readiness_",
                 "counter_", "uboot_", "spl_", "falcon_", "panel_", "late_"))
            if optional and len(metrics[key]) != len(valid):
                summary.pop(key)
        summaries.append(summary)
        for (kind, _, name), stats in summary.items():
            unit = metric_unit(kind, name)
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
            unit = metric_unit(kind, name)
            print(f"  {name} [{unit}] first={a:.12g} second={b:.12g} difference={b - a:+.12g}")
    return has_errors


def read_samples(path):
    with path.open(encoding="utf-8") as source:
        return [json.loads(line) for line in source if line.strip()]


BOOT_REFERENCE = ROOT / "kernel/uboot-fast/boot-baseline.json"
BOOT_GATES = ("counter_minus_boottime", "counter_to_usable", "input_ready", "usable",
              "storage_ready", "application_ready", "boot_volume_applied")


def validate_boot_samples(rows):
    """Check clock anchors and common build, including for one runtime trace."""
    if not rows:
        raise ValueError("missing boot samples")
    build = {}
    for key in ("release_id", "manifest_sha256", "kernel_release"):
        build[key] = rows[0].get(key)
        if not build[key] or any(row.get(key) != build[key] for row in rows):
            raise ValueError(f"missing or mixed {key}")
    seen = set()
    for row in rows:
        boot = row.get("boot_id")
        if not boot or boot in seen:
            raise ValueError("missing or duplicate boot_id")
        seen.add(boot)
        if (row.get("kind") != "boot" or row.get("valid") is not True or row.get("missing")
                or row.get("systemd_state") != "running" or row.get("failed_units") != []
                or row.get("failed_autostart_steps") != [] or row.get("diagnostic_request")):
            raise ValueError(f"unhealthy, instrumented or incomplete boot {boot}")
        # Recheck the pairing and derive the proxy from the original bounds.
        if not row.get("boot_clock"):
            raise ValueError("comparison requires boot --clock samples")
        pair_boot_clock(row, row["boot_clock"])
    for key in BOOT_GATES:
        if any(not math.isfinite(v) or v < 0 for v in (row["metrics"][key] for row in rows)):
            raise ValueError(f"invalid {key}")
    return build


def boot_stats(rows):
    """Pool split captures only when the same healthy build booted each time."""
    if len(rows) < 5:
        raise ValueError("comparison requires at least five boots")
    build = validate_boot_samples(rows)
    stats = {}
    for key in BOOT_GATES:
        values = [row["metrics"][key] for row in rows]
        result = summarize(values)
        stats[key] = {k: round(result[k], 4) for k in ("median", "spread", "max")}
    return dict(build, boots=len(rows), milliseconds=stats)


def parse_uboot_detail(raw, stages, *, frequency=24_000_000):
    """Optional inline diagnostic. Nested costs must stay inside their own parent."""
    detail = raw.get("bird,boot-detail")
    if detail is None:
        return {}
    if not isinstance(detail, str) or len(detail) not in (304, 560) or not re.fullmatch("[0-9a-fA-F]+", detail):
        raise ValueError("invalid boot-detail property")
    cells = bytes.fromhex(detail)
    begin, end, decode, *files = struct.unpack_from(">19Q", cells)
    # The physical report checks for 24 MHz. The diskless recorder test uses
    # the guest's own CNTFRQ so it can check the exact exported cells.
    if not 0 < frequency <= 0xffffffff:
        raise ValueError("invalid detail frequency")
    scale = frequency / 1000
    if not (stages["uboot_init_r"] <= begin/scale <= end/scale <= stages["uboot_main_loop"]
            and stages["uboot_booti"] <= decode/scale < stages["uboot_decompressed"]):
        raise ValueError("detail spans outside init or decode")
    result = dict(initr_mmc=(end-begin)/scale,
                  image_decomp=stages["uboot_decompressed"]-decode/scale)
    previous = stages["uboot_main_loop"]
    for i, name in enumerate(("selector", "kernel", "initramfs", "dtb")):
        start, ticks, size, calls = files[i*4:i*4+4]
        finish = stages[f"uboot_file{i}"]
        if not (previous <= start/scale <= finish and
                0 <= ticks <= round(finish*scale)-start and
                size % 512 == 0 and calls <= size//512 and
                bool(calls) == bool(ticks) == bool(size)):
            raise ValueError(f"inconsistent {name} read counters")
        result.update({name+"_getfile": finish-start/scale, name+"_mmc": ticks/scale,
                       name+"_bytes": size, name+"_commands": calls})
        previous = finish
    if len(cells) == 35*8:
        # 0107 appends eight boundaries per init phase. Split the post-reloc
        # sequence around the existing MMC markers, counting that call once.
        extra = struct.unpack_from(">16Q", cells, 19*8)
        def split(first, last, ticks, names):
            points = [stages[first], *(x/scale for x in ticks), stages[last]]
            for name, a, b in zip(names, points, points[1:]):
                if b < a:
                    raise ValueError(f"out-of-order init boundary at {name}")
                result[name] = b-a
        split("uboot_init_f", "uboot_init_f_done", extra[:8],
              ("f_setup", "f_to_dm", "f_dm", "f_to_env", "f_serial", "f_console",
               "f_to_dram", "f_to_stacks", "f_finish"))
        split("uboot_init_r", "uboot_main_loop", (*extra[8:14], begin, end, *extra[14:]),
              ("r_to_caches", "r_to_heap", "r_to_dm", "r_to_lmb", "r_to_devices",
               "r_to_serial", "r_to_mmc", "initr_mmc", "r_to_env", "r_to_console", "r_finish"))
    return result


def stage_report(rows):
    """Close the inline sysboot budget on each boot before taking medians."""
    boot_stats(rows)
    budgets, details, first_stage = [], [], []
    sizes = rows[0].get("sysboot_sizes")
    for row in rows:
        raw = row.get("uboot_ticks") or {}
        measured = parse_uboot_ticks(raw, row.get("sysboot_sizes"))
        required = set(UBOOT_TICK_SLOTS) - {"uboot_file4"}
        if (not required <= measured.keys() or "uboot_kernel_load" not in measured
                or row["sysboot_sizes"] != sizes or not all(type(x) is int for x in sizes)
                or int(raw["bird,boot-ticks"][:16], 16) != 24_000_000
                or row["boot_clock"].get("cntfrq_hz") != 24_000_000):
            raise ValueError("incomplete or incompatible sysboot stage evidence")
        m = row["metrics"]
        # The final interval includes fixup, jump and early Linux timekeeping.
        # The virtual and physical counters must share the same origin.
        tail = m["counter_minus_boottime"] - measured["uboot_fdt_fixup"]
        if not math.isfinite(tail) or tail < 0 or measured["uboot_kernel_load"] <= 0:
            raise ValueError("counter mismatch or empty kernel interval")
        details.append(parse_uboot_detail(raw, measured))
        if "spl_entry" in measured:
            first_stage.append(measured)
        m.update(measured)
        budget = dict(
            counter_to_init_f=m["uboot_init_f"],
            init_f=m["uboot_init_f_to_init_f_done"],
            relocation=m["uboot_init_f_done_to_init_r"],
            init_r=m["uboot_init_r_to_main_loop"],
            selector=m["uboot_extlinux"],
            kernel=m["uboot_kernel_load"],
            initramfs=m["uboot_initramfs_load"],
            dtb=m["uboot_dtb_load"],
            dispatch=m["uboot_dtb_to_booti"],
            booti_decode=m["uboot_booti_to_decompressed"],
            placement=m["uboot_decompressed_to_kernel_placed"],
            before_fixup=m["uboot_kernel_placed_to_fdt_fixup"],
            fixup_to_linux=tail)
        budgets.append(budget)
    if any(d.keys() != details[0].keys() for d in details):
        raise ValueError("mixed detail instrumentation")
    print(f"Sysboot intervals in ms, n={len(rows)}. Counter origin uncalibrated.")
    # Also display one additive column from the same boot, including its tail.
    peak = max(range(len(rows)), key=lambda i: rows[i]["metrics"]["counter_minus_boottime"])
    print(f"  median [min, max] and slowest-offset boot {rows[peak]['boot_id']}")
    for name in budgets[0]:
        values = [b[name] for b in budgets]
        print(f"  {name:22} {statistics.median(values):8.3f} "
              f"[{min(values):.3f}, {max(values):.3f}] {values[peak]:.3f}")
    speed = statistics.median(sizes[1] * 1000 / (b["kernel"] * 2**20) for b in budgets)
    startup = statistics.median(r["metrics"]["falcon_skippable"] for r in rows)
    print(f"  Kernel interval {speed:.2f} MiB/s including parser and FAT")
    print(f"  Proper entry through selector {startup:.3f} ms before replacement costs")
    after_entry = [r["metrics"]["counter_minus_boottime"] - b["counter_to_init_f"]
                   for r, b in zip(rows, budgets)]
    print(f"  Proper entry to Linux clock {statistics.median(after_entry):.3f} ms "
          f"[{min(after_entry):.3f}, {max(after_entry):.3f}]")
    if len(first_stage) == len(rows):
        print("  Within counter_to_init_f, medians [min, max] and the same boot")
        for name in SPL_INTERVALS:
            values = [d[name] for d in first_stage]
            print(f"  {name:22} {statistics.median(values):8.3f} "
                  f"[{min(values):.3f}, {max(values):.3f}] {values[peak]:.3f}")
    if all(details):
        print("  Nested within the intervals above, medians [min, max]")
        for name in details[0]:
            values = [d[name] for d in details]
            print(f"  {name:22} {statistics.median(values):8.3f} "
                  f"[{min(values):.3f}, {max(values):.3f}] {values[peak]:.3f}")
        # Per-boot comparisons only. Summing marginal medians can overstate
        # both the savings and the time eligible for overlap.
        files = ("kernel", "initramfs", "dtb")
        limits = []
        for d in details:
            reads = sum(d[n+"_mmc"] for n in files)
            volume = sum(d[n+"_bytes"] for n in files)
            limits.append(dict(
                payload_mmc=reads,
                getfile_outside_mmc=sum(d[n+"_getfile"] for n in files)-reads,
                overlap_ceiling=min(d["image_decomp"], reads),
                aux_overlap_ceiling=min(d["image_decomp"], d["initramfs_mmc"]+d["dtb_mmc"]),
                gap_to_25_MB_s=reads-volume/25000))
        print("  Payload intervals and conditional ceilings in ms, before contention or setup")
        for name in limits[0]:
            values = [v[name] for v in limits]
            if name == "gap_to_25_MB_s" and (min(values) < 0 or
                    any(d["kernel_bytes"] == 0 for d in details)):
                print("  Check SD mode and read accounting before estimating throughput gains")
                continue
            print(f"  {name:22} {statistics.median(values):8.3f} "
                  f"[{min(values):.3f}, {max(values):.3f}] {values[peak]:.3f}")
    return budgets


def compare_boots(rows, reference):
    candidate = boot_stats(rows)
    print(f"Warm boot comparison ({reference['profile']}) {reference['conditions']}")
    for run in (reference, candidate):
        print(f"  {run['release_id']} {run['manifest_sha256']} Linux {run['kernel_release']} "
              f"n={run['boots']}")
    print("  ms, ARM counter is a proxy. Advisory threshold = max(1 ms, 2 × reference IQR)")
    for key in BOOT_GATES:
        base = reference["milliseconds"][key]
        now = candidate["milliseconds"][key]
        margin = max(1, 2 * base["spread"])
        delta = now["median"] - base["median"]
        flags = []
        if abs(delta) > margin:
            flags.append("slower" if delta > 0 else "faster")
        if now["max"] > base["max"] + margin:
            flags.append("spike")
        print(f"  {key} median {base['median']:.2f} -> {now['median']:.2f} ({delta:+.2f}) "
              f"max {base['max']:.2f} -> {now['max']:.2f} {' '.join(flags)}".rstrip())
    # A previous extreme can mask recurrence in max-vs-max comparisons.
    # Trace actual boots instead of combining unrelated stage maxima.
    peaks = {}
    for gate in ("counter_to_usable", "storage_ready"):
        row = max(rows, key=lambda r: r["metrics"][gate])
        peaks.setdefault(row["boot_id"], (row, []))[1].append(gate)
    for row, gates in peaks.values():
        metrics = row["metrics"]
        stages = ("counter_minus_boottime", "usable", "counter_to_usable", "sd_partitions",
                  "init_disk_check", "storage_ready", "application_ready")
        print(f"  Peak {', '.join(gates)} boot {row['boot_id']} [ms] " +
              " ".join(f"{key}={metrics[key]:.2f}" for key in stages if key in metrics))
        io = row.get("tf1_io")
        if io:
            print(f"    TF1 cumulative at {io['uptime_ms']} ms (requests / sectors / summed request ms)")
            for part in ("disk", "p1", "p2"):
                if part not in io:
                    continue
                stats = io[part]
                print(f"    {part} read {stats['reads']}/{stats['read_sectors']}/{stats['read_ms']} "
                      f"write {stats['writes']}/{stats['write_sectors']}/{stats['write_ms']}")


def run_collection(args, reference=None):
    kind = args.command if args.command in ("mem", "shutdown") else "boot"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    directory = args.out if args.out is not None else ROOT / "kernel/work/bench" / stamp
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{kind}.jsonl"
    samples = []
    status = 0
    try:
        with path.open("a", encoding="utf-8") as output:
            for _ in range(args.n if args.command in ("boot", "shutdown") else 1):
                if args.command == "shutdown":
                    sample = shutdown_sample(args.action, args.mode, args.timeout, settle=args.settle)
                elif args.command == "boot":
                    previous = require_success(usb("ssh", f"cat {BOOT_ID}")).strip()
                    if not previous:
                        raise RuntimeError("device returned an empty boot_id before reboot")
                    require_success(usb("reboot"))
                    new_boot = wait_for_boot(previous, args.timeout)
                    sample = collect_sample(kind, new_boot, args.settle)
                else:
                    sample = collect_sample(kind, label=getattr(args, "label", None))
                if getattr(args, "clock", False):
                    pair_boot_clock(sample, collect_boot_clock())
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
    if reference and not status:
        compare_boots(samples, reference)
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
    for command in (boot, single):
        command.add_argument("--clock", action="store_true",
                             help="pair each boot with its ARM counter offset after sampling")
    commands.add_parser("boot-clock", help="sample CNTVCT_EL0 and CLOCK_BOOTTIME as JSON")
    mem = commands.add_parser("mem", help="snapshot memory use")
    mem.add_argument("--label", default="menu-idle")
    shutdown = commands.add_parser(
        "shutdown", help="time a supervisor power-off or reboot from SSH acknowledgement to last USB reply")
    shutdown.add_argument("-n", type=int, default=1, help="number of requests (default 1)")
    shutdown.add_argument("--action", choices=("reboot", "poweroff"), default="reboot",
                          help="reboot runs unattended; poweroff needs the power key each time")
    shutdown.add_argument("--mode", choices=("fast", "ordered"), default="fast",
                          help="fast is the default path; ordered walks poweroff.target")
    shutdown.add_argument("--timeout", type=seconds, default=300,
                          help="wait for the next boot in seconds (default 300)")
    shutdown.add_argument("--settle", type=seconds,
                          help="wait for this uptime and record the pre-request power state")
    for command in (boot, single, mem, shutdown):
        command.add_argument("--out", type=Path, metavar="DIR")
    report = commands.add_parser("report", help="summarize JSONL files")
    report.add_argument("files", type=Path, nargs="+")
    report.add_argument("--navigate-ms", type=int, metavar="N",
                        help="estimate boot readiness waits for a selection N ms after the "
                             "usable menu (0 for immediate selection)")
    baseline = commands.add_parser("baseline", help="print warm boot reference JSON for review")
    baseline.add_argument("profile")
    baseline.add_argument("--conditions", required=True, help="board/card, loader, power, lid, cache and OS layout")
    baseline.add_argument("files", type=Path, nargs="+")
    for command in (boot, report):
        command.add_argument("--compare", metavar="PROFILE",
                             help="confirm matching boot-baseline.json conditions and compare "
                                  "5+ warm boots together (timing flags are advisory)")
    args = parser.parse_args(argv)
    if args.command == "report" and args.compare is not None and args.navigate_ms is not None:
        report.error("--navigate-ms requires a normal report without --compare")
    if args.command == "report" and args.navigate_ms is not None and args.navigate_ms < 0:
        report.error("--navigate-ms must be nonnegative")
    if args.command == "boot" and (args.n < 1 or args.timeout == 0):
        boot.error("-n and --timeout must be greater than zero")
    if args.command == "shutdown" and (args.n < 1 or args.timeout == 0):
        shutdown.error("-n and --timeout must be greater than zero")
    try:
        reference = None
        if getattr(args, "compare", None) is not None:
            reference = json.loads(BOOT_REFERENCE.read_text())
            if args.compare != reference["profile"]:
                raise ValueError(f"expected {reference['profile']} ({reference['conditions']})")
            if args.command == "boot":
                if args.n < 5:
                    boot.error("--compare requires at least five boots")
                args.clock = True
        if args.command in ("report", "baseline"):
            datasets = [(path, read_samples(path)) for path in args.files]
            if reference or args.command == "baseline":
                if any(not samples for _, samples in datasets):
                    raise ValueError("empty capture")
                rows = [row for _, samples in datasets for row in samples]
                if reference:
                    compare_boots(rows, reference)
                    return 0
                print(json.dumps(dict(profile=args.profile, conditions=args.conditions,
                                      **boot_stats(rows)), indent=2, allow_nan=False))
                return 0
            return int(print_report(datasets, navigate_ms=args.navigate_ms))
        if args.command == "boot-clock":
            print(json.dumps(collect_boot_clock(), allow_nan=False))
            return 0
        return run_collection(args, reference)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"bird-bench: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
