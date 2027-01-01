#!/usr/bin/env python3
"""Offline tests for the birdOS USB benchmark."""

from contextlib import redirect_stderr, redirect_stdout
import base64
import hashlib
import io
import json
from pathlib import Path
import runpy
import shlex
import signal
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import call, patch

ROOT = Path(__file__).resolve().parents[3]
BENCH = runpy.run_path(str(ROOT / "bird-bench.py"))
SAMPLE_LOG = """\
direct launcher start boot_ms=520
first_frame_visible boot_ms=535 input_ready=1 render=full boot_frame=native-base
first_frame boot_ms=535 input_ready=1 catalog_entries=5986 media_entries=64
input /dev/input/event4 name=H700 Gamepad map=mainline-h700 ready_boot_ms=521
power battery_state=not-charging uevent=ready percent=70 boot_ms=537
storage_signal=ready boot_ms=537
storage_anchor_ready boot_ms=2721
storage_ready boot_ms=2721 path=/storage/roms ui_redraw=deferred
"""
EXPECTED = dict(launcher_start=520, input_ready=521, usable=535, storage_ready=2721)
CONTRACT = "contract_revision=bird-application-v1\npublished_uptime=9.60\n"
TIMINGS = [
    f"Bird autostart timing step={step} start={i}.98 end={i + 1}.01 status=0\n"
    for i, step in enumerate((
        "fixed-platform", "ui-selection", "gpu-overclock", "controller", "setup",
        "logging", "perfmode", "suspend-policy", "pico8", "rumble", "audio",
        "turbo-mode", "fixed-sway", "application-ready", "cpu-governor", "usb-link"))
]
READ_BOOT_ID = ["ssh", f"cat {BENCH['BOOT_ID']}"]
COLLECT = ["ssh", "LC_ALL=C /usr/bin/python3 -B -"]
CLOCK_RECORD = struct.pack("<QQqqQ", 3, 7, 2, 200, 8)

# The fake fails on an unexpected command and makes every probe observable.
FAKE_USB = '''
import json
from pathlib import Path
import sys

root = Path(__file__).parent
plan = json.loads((root / "plan.json").read_text())
calls = root / "calls"
index = len(calls.read_text().splitlines()) if calls.exists() else 0
with calls.open("a") as log:
    print(json.dumps(sys.argv[1:]), file=log)
args, status, output, script_prefix = plan[index]
assert sys.argv[1:] == args, sys.argv[1:]
if script_prefix:
    assert sys.stdin.read().startswith(script_prefix)
else:
    assert not sys.stdin.read()
print(output)
sys.exit(status)
'''


class BootParsingTests(unittest.TestCase):
    def test_service_timings_require_one_healthy_initial_activation(self):
        device = {}
        exec(BENCH["DEVICE_COLLECTOR"], device)
        read = device["systemd_timings"]
        block = """Id=dbus.service
LoadState=loaded
Result=success
ActiveState=active
NRestarts=0
InactiveEnterTimestampMonotonic=0
ActiveExitTimestampMonotonic=0
InactiveExitTimestampMonotonic=4370180
ActiveEnterTimestampMonotonic=5760421"""
        units = ("systemd-hwdb-update", "dbus", "rocknix-autostart", "bird-prepare-profiles",
                 "essway")
        blocks = [block.replace("dbus.service", name + ".service") for name in units]
        with patch("subprocess.run") as probe:
            probe.return_value = subprocess.CompletedProcess([], 0, "\n\n".join(reversed(blocks)))
            self.assertEqual(read(), dict(hwdb=1390.241, dbus=1390.241, dbus_ready=5760.421,
                                          autostart=1390.241, prepare_profiles=1390.241,
                                          supervisor=1390.241, supervisor_active=5760.421))
            probe.assert_called_once()
            command = probe.call_args.args[0]
            self.assertEqual(command[:2], ["systemctl", "show"])
            self.assertEqual(set(command[-len(units):]), {name + ".service" for name in units})
            probe.return_value = subprocess.CompletedProcess([], 0, "\n\n".join([blocks[-1]] * 2))
            self.assertEqual(read(), {})
            immediate = blocks[-1].replace("4370180", "5760421")
            probe.return_value = subprocess.CompletedProcess([], 0, immediate)
            self.assertEqual(read(), {"supervisor": 0, "supervisor_active": 5760.421})
            probe.return_value = subprocess.CompletedProcess([], 0, blocks[-1].replace("4370180", "5760422"))
            self.assertEqual(read(), {})
            probe.return_value = subprocess.CompletedProcess([], 4, "\n\n".join(blocks[:2] + [block]))
            self.assertEqual(read(), {"hwdb": 1390.241})
            for bad in ("", block + "\nResult=success", block.replace("loaded", "not-found"),
                        block.replace("active\n", "activating\n"), block.replace("success", "failed"),
                        block.replace("NRestarts=0", "NRestarts=1"),
                        block.replace("Monotonic=0", "Monotonic=22"),
                        block.replace("4370180", "0"), block.replace("4370180", "unknown"),
                        block.replace("4370180", "5760421"), block.replace("5760421", "1")):
                probe.return_value = subprocess.CompletedProcess([], 0, bad)
                self.assertEqual(read(), {})
            probe.side_effect = subprocess.TimeoutExpired(command, 3)
            self.assertEqual(read(), {})

    def test_native_init_marks_and_service_clock_domains(self):
        device = {}
        exec(BENCH["DEVICE_COLLECTOR"], device)
        read = device["bird_init_timings"]
        banner = "0.025 bird-init pid 1\n"
        labels = ("main-entry", "early-mounts-done", "directories-done", "links-done",
                  "controls-done", "seed-dispatched", "machine-id-done",
                  "control-setup-done", "initial-schedule-done")
        times = (400010, 410010, 410011, 413010, 418010, 418010, 420010, 426010, 430010)
        marks = [f"0.030 boot-mark {label} uptime_us={us}\n" for label, us in zip(labels, times)]
        service = "0.108 bird-prepare-profiles start pid 74\n0.166 bird-prepare-profiles exit code 0 after 57 ms\n"
        services = dict(bird_prepare_profiles_start_pid1_relative=108,
                        bird_prepare_profiles_exit_pid1_relative=166,
                        bird_prepare_profiles_duration=57)
        log = banner + "".join(marks) + service
        result = read(log)
        self.assertEqual(result, dict(services, origin_lower_if_unsuspended=399.01,
                                      origin_upper_if_unsuspended=400.011, **{
            label.replace("-", "_") + "_boottime": us / 1000
            for label, us in zip(labels, times)
        }, **{
            label.replace("-", "_") + "_since_prior": (after - before) / 1000
            for label, before, after in zip(labels[1:], times, times[1:])
        }))
        self.assertEqual(read(banner + service), services)  # Build 15/older.
        later = "0.030 boot-mark files-later-done uptime_us=425310\n"
        extended = read(banner + "".join([*marks[:-2], later, *marks[-2:]]) + service)
        self.assertEqual(extended["files_later_done_boottime"], 425.31)
        self.assertEqual(extended["files_later_done_since_prior"], 5.3)
        self.assertEqual(extended["control_setup_done_since_prior"], .7)
        self.assertEqual(extended["initial_schedule_done_boottime"], 430.01)
        for bad in ([*marks, later], [*marks[:-2], later, later, *marks[-2:]],
                    [*marks[:-2], later.replace("425310", "426011"), *marks[-2:]],
                    [*marks[:-2], later.replace("files-later-done", "another-mark"), *marks[-2:]]):
            self.assertEqual(read(banner + "".join(bad) + service), services)
        # Impossible print/event order has no offset bound. The existing
        # independently absolute stage metrics remain available.
        impossible = log.replace("0.030 boot-mark initial-schedule-done", "0.001 boot-mark initial-schedule-done")
        self.assertNotIn("origin_lower_if_unsuspended", read(impossible))
        sample = device["native_clock_sample"]
        # macOS has no CLOCK_BOOTTIME. Supply the clock as well as its readings.
        with patch("time.CLOCK_BOOTTIME", create=True) as boot:
            with patch("time.clock_gettime_ns", side_effect=[9_000_000_000, 8_999_900_000, 9_000_100_000]) as read_clock:
                self.assertEqual(sample(), dict(clock_observed_boottime=9000, suspend_gap_upper=.2))
                self.assertEqual(read_clock.call_args_list, [call(boot), call(time.CLOCK_MONOTONIC), call(boot)])
            with patch("time.clock_gettime_ns", side_effect=[9_000_000_000, 9_000_200_000, 9_000_100_000]):
                self.assertEqual(sample(), {})
        for bad in (marks[:-1], marks + [marks[0]], [marks[1], marks[0], *marks[2:]],
                    [*marks[:1], marks[1].replace("410010", "399999"), *marks[2:]],
                    [marks[0].replace("400010", "0"), *marks[1:]],
                    marks + ["bad boot-mark main-entry uptime_us=400010\n"],
                    marks + ["0.000  boot-mark main-entry uptime_us=400010\n"],
                    marks + ["0.000 boot-mark unexpected uptime_us=400010\n"]):
            self.assertEqual(read(banner + "".join(bad) + service), services)
        self.assertEqual(read("".join(marks) + banner + service), services)
        for bad in (log + banner, log + banner.replace("0.025", "bad"), log.replace(banner, ""),
                    log.replace("bird-init pid 1", "bird-init pid 11")):
            self.assertEqual(read(bad), {})
        only_marks = read(banner + "".join(marks))
        for bad in (service.splitlines(keepends=True)[0], service * 2,
                    service.replace("code 0", "signal 9"), service.replace("code 0", "code 1"),
                    service.replace("0.166", "0.107"),
                    service.replace("start pid 74", "start pid 0"),
                    service + "0.170 bird-prepare-profiles start malformed\n",
                    service + "0.170 bird-prepare-profiles fork: error\n",
                    service + "0.170 bird-prepare-profiles stop\n",
                    "".join(reversed(service.splitlines(keepends=True)))):
            self.assertEqual(read(banner + "".join(marks) + bad), only_marks)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "init"
            self.assertEqual(device["read_bird_init_timings"](path), {})
            path.write_text(log)
            self.assertEqual(device["read_bird_init_timings"](path), result)
            self.assertEqual(device["read_bird_init_timings"](Path(d)), {})

    def test_init_steps(self):
        device = {}
        exec(BENCH["DEVICE_COLLECTOR"], device)
        parse = device["init_steps"]
        log = """\
[    0.439000] bird-init step=mount_flash
[    0.879000] fsck complete
[    0.880100] bird-init step=card_mode
[    0.885100] bird-init step=release_loader
[    1.600000] bird-init step=release_loader_done
[    1.600001] bird-init step=cleanup_flash
[    1.610000] bird-init step=mount_sysroot
[    1.620000] loop0: detected capacity change
[    1.640000] bird-init step=mount_storage
[    1.645000] bird-init step=storage_image
[    1.747000] bird-init step=storage_policy
[    1.780000] bird-init step=storage_namespace
[    1.810000] bird-init step=storage_services
[    1.820000] bird-init step=storage_done
[    1.821000] bird-init step=done
"""
        self.assertEqual(parse(log), dict(
            mount_flash=441.1, card_mode=5, release_loader=714.9,
            release_loader_done=0.001, cleanup_flash=9.999, mount_sysroot=30,
            mount_storage=5, storage_image=102, storage_policy=33,
            storage_namespace=30, storage_services=10, storage_done=1))
        for bad in ("", log + log, log.replace("step=done", "step=unfinished"),
                    log.replace("1.600001", "1.599999")):
            self.assertEqual(parse(bad), {})

    def test_init_boundaries_require_unambiguous_pairs(self):
        device = {}
        exec(BENCH["DEVICE_COLLECTOR"], device)
        def read(log):
            return device["init_boundaries"](log, device["init_steps"](log))

        unpack = ("[    0.197015] Unpacking initramfs...\n"
                  "[    0.228205] Freeing initrd memory: 576K\n")
        start = ("[    0.471532] Run /init as init process\n"
                 "[    0.520040] bird-init step=load_modules\n")
        done = "[    3.401009] bird-init step=done\n"
        banner = "[    3.709254] systemd[1]: systemd 255.8 running in system mode (-PAM)\n"
        log = unpack + start + done + banner
        archives = dict(overlay_start=197.015, unpack_to_free=31.19, free_to_pid1=243.327)
        self.assertEqual(read(log), dict(archives, pid1_to_steps=48.508,
                                         done_to_systemd_banner=308.245))
        setup = "[    3.511009] kernel-overlays-setup: setup base modules\n"
        ready = "[    3.531009] kernel-overlays-setup: done\n"
        self.assertEqual(read(unpack + start + done + setup + ready + banner),
                         dict(read(log), done_to_overlays=110, overlays=20,
                              overlays_to_systemd_banner=178.245))
        for partial in (setup, ready, setup * 2 + ready, setup + ready * 2,
                        setup + ready.replace("3.531", "3.501"),
                        setup.replace("3.511", "3.301") + ready,
                        setup + ready.replace("3.531", "3.711")):
            self.assertEqual(read(unpack + start + done + partial + banner), read(log))
        self.assertEqual(read(log + log), {})
        self.assertEqual(read(unpack + start), archives)
        for ambiguous in (unpack, unpack + start * 2,
                          unpack + start.replace("0.471532", "0.220000")):
            self.assertEqual(read(ambiguous), dict(unpack_to_free=31.19))
        self.assertEqual(read(unpack + unpack + start), {})
        self.assertEqual(read(start + done + banner * 2), dict(pid1_to_steps=48.508))
        self.assertEqual(read(log.replace("0.228205", "0.100000").replace(
            "0.471532", "0.800000").replace("3.709254", "2.709254")), {})
        self.assertEqual(read(start + done + banner.replace("[1]", "[10]")), dict(pid1_to_steps=48.508))

    def test_handoff_marks_require_complete_ordered_single_trace(self):
        device = {}
        exec(BENCH["DEVICE_COLLECTOR"], device)
        start = "[    0.500000] bird-init step=mount_flash\n[    0.800000] bird-init step=done\n"
        names = ("before-handoff", "before-moves", "overlays-enter", "overlays-exit", "switch-root")
        marks = [f"[    1.{i}00000] bird-handoff mark={name}\n" for i, name in enumerate(names)]
        def read(log):
            return device["init_boundaries"](log, device["init_steps"](log))
        disk = "[    0.433221] bird-init step=check_disks\n"
        full = disk + start + "".join(marks)
        self.assertEqual(read(full)["disk_checks_to_switch_root"], 966.779)
        for early in (disk + full, full.replace("433221", "600000"), full.removesuffix(marks[-1])):
            self.assertNotIn("disk_checks_to_switch_root", read(early))
        self.assertEqual(read(start + "".join(marks)), dict(done_to_handoff=200, handoff=100,
                         mount_moves=100, overlays_call=100, overlays_to_switch_root=100,
                         switch_root_mark=1400))
        for bad in (marks[:-1], marks + marks[-1:], [marks[1], marks[0].replace("1.0", "1.2"), *marks[2:]]):
            self.assertEqual(read(start + "".join(bad)), {})

    def test_crng_ready_requires_a_single_kernel_marker(self):
        device = {}
        exec(BENCH["DEVICE_COLLECTOR"], device)
        read = device["init_boundaries"]
        line = "[    2.985331] random: crng init done\n"
        self.assertEqual(read(line, {}), dict(crng_ready=2985.331))
        for log in ("", line * 2, line.replace("random:", "other:"),
                    line.replace("done", "done later"), line.replace("985331", "985")):
            self.assertEqual(read(log, {}), {})

    def test_gamepad_registration_precedes_pid1(self):
        device = {}
        exec(BENCH["DEVICE_COLLECTOR"], device)
        read = device["init_boundaries"]
        pad = ("[    0.199948] input: H700 Gamepad as "
               "/devices/platform/rocknix-singleadc-joypad/input/input4\n")
        start = "[    0.201933] Run /init as init process\n"
        self.assertEqual(read(pad + start, {}), dict(gamepad_to_pid1=1.985))
        for text in (pad, start, pad * 2 + start, pad + start * 2, pad.replace("H700", "USB") + start,
                     pad.replace("199948", "202000") + start):
            self.assertEqual(read(text, {}), {})

    def test_sysroot_requires_one_loop_inside_the_mount_step(self):
        device = {}
        exec(BENCH["DEVICE_COLLECTOR"], device)
        start = "[    0.777195] bird-init step=mount_sysroot\n"
        loop = "[    0.779381] loop0: detected capacity change from 0 to 810288\n"
        end = "[    0.799846] bird-init step=mount_storage\n[    1.000000] bird-init step=done\n"
        log = start + loop + end
        def read(text):
            return device["init_boundaries"](text, device["init_steps"](text))
        self.assertEqual(read(log), dict(sysroot_to_loop=2.186, sysroot_loop_to_storage=20.465))
        for bad in (log + loop, start + end, log.replace("loop0", "loop1"),
                    log.replace("779381", "777194"), log.replace("779381", "800000"),
                    log.replace(end, "[    0.799000] bird-init step=other\n" + end)):
            self.assertEqual(read(bad), {})

    def test_storage_image_requires_one_matching_loop_and_mount(self):
        device = {}
        exec(BENCH["DEVICE_COLLECTOR"], device)
        start = "[    0.827252] bird-init step=storage_image\n"
        loop = "[    0.829610] loop1: detected capacity change from 0 to 524288\n"
        mount = "[    0.938583] EXT4-fs (loop1): mounted filesystem abc r/w with ordered data mode.\n"
        end = "[    0.939328] bird-init step=storage_policy\n[    1.000000] bird-init step=done\n"
        log = start + loop + mount + end
        def read(text):
            return device["init_boundaries"](text, device["init_steps"](text))
        self.assertEqual(read(log), dict(storage_to_loop=2.358, storage_loop_to_ext4=108.973,
                                         storage_ext4_to_next=0.745))
        self.assertEqual(read(log.replace("storage_policy", "storage_namespace")), read(log))
        for bad in (log + loop, log + mount, log.replace(loop, ""), log.replace("r/w", "ro"),
                    log.replace("(loop1)", "(loop0)"), log.replace("938583", "829600"),
                    log.replace(end, "[    0.939000] bird-init step=other\n" + end)):
            self.assertEqual(read(bad), {})

    def test_disk_target_and_intervals(self):
        device = {}
        exec(BENCH["DEVICE_COLLECTOR"], device)
        parse = device["disk_check"]
        start = "[    0.246477] bird-init step=check_disks\n"
        check = "[    0.246671] Checking disk(s):  LABEL=BIRD\n"
        end = "[    0.563664] bird-init step=mount_flash\n"
        log = start + check + end
        self.assertEqual(parse(log), ("LABEL=BIRD", 0.194, 316.993))
        self.assertEqual(parse(log.replace("LABEL=BIRD", "/dev/mmcblk0p1")),
                         ("/dev/mmcblk0p1", 0.194, 316.993))
        for bad in (start + check, check + end, log + log, start + check * 2 + end,
                    log.replace("LABEL=BIRD", "LABEL=BIRD LABEL=DATA"),
                    log.replace("246671", "246111"), log.replace("246671", "600000")):
            self.assertIsNone(parse(bad))

    def test_release_breakdown_preserves_outer_step(self):
        device = {}
        exec(BENCH["DEVICE_COLLECTOR"], device)
        parse = device["release_steps"]
        log = """\
[    0.885100] bird-init step=release_loader
[    0.900000] bird-init release=mount
[    1.012000] bird-init release=inventory
[    1.020000] bird-init release=sizes
[    1.030000] bird-init release=hashes
[    1.598001] bird-init release=bind
[    1.600000] bird-init step=release_loader_done
[    1.610000] bird-init step=done
"""
        self.assertEqual(parse(log), dict(hook=14.9, mount=112, inventory=8, sizes=10,
                                          hashes=568.001, bind=1.999))
        self.assertEqual(device["init_steps"](log)["release_loader"], 714.9)
        overlap = log.replace("release=mount", "release=mount_setup").replace(
            "[    1.598001]", "[    1.597000] bird-init release=wait_images\n[    1.598001]")
        self.assertEqual(parse(overlap), dict(hook=14.9, mount_setup=112, inventory=8, sizes=10,
                                              hashes=567, wait_images=1.001, bind=1.999))
        # The native runtime check emits no separate size or hash marks.
        native = "".join(line for line in overlap.splitlines(True)
                         if "release=sizes" not in line and "release=hashes" not in line)
        self.assertEqual(parse(native), dict(hook=14.9, mount_setup=112, runtime=585,
                                             wait_images=1.001, bind=1.999))
        self.assertAlmostEqual(sum(parse(native).values()), device["init_steps"](native)["release_loader"])
        for bad in (native + native, native.replace("release=wait_images", ""),
                    native.replace("release=inventory", "release=hashes"),
                    native.replace("step=release_loader_done", "step=done"),
                    native.replace("1.597000", "1.011000"),
                    native.replace("wait_images", "hashes"), native.replace("mount_setup", "mount"),
                    native.replace("1.597000", "1.599000"),
                    overlap.replace("release=sizes", ""), overlap.replace("release=hashes", "")):
            self.assertEqual(parse(bad), {})
        for bad in (overlap.replace("mount_setup", "mount"), log.replace("mount", "mount_setup"),
                    overlap.replace("1.597000", "1.599000"), overlap + overlap):
            self.assertEqual(parse(bad), {})
        for bad in ("", log + log, log.replace("release=mount", "release=other"),
                    log.replace("1.598001", "1.600001"), log.replace("release=sizes", ""),
                    log.replace("step=release_loader_done", "step=other")):
            self.assertEqual(parse(bad), {})

    def test_onward_counts_storage_once(self):
        device = {}
        exec(BENCH["DEVICE_COLLECTOR"], device)
        parse = device["release_steps"]
        log = """\
[    0.020000] bird-init step=card_mode
[    0.021000] bird-init step=release_loader
[    0.023000] bird-init release=mount_setup
[    0.025000] bird-init release=inventory
[    0.029000] bird-init release=wait_images
[    0.030000] bird-init release=bind
[    0.036000] bird-init step=storage_image
[    0.043000] bird-init step=storage_namespace
[    0.045000] bird-init step=storage_done
[    0.050000] bird-init step=release_loader_done
[    0.051000] bird-init step=mount_sysroot
[    0.052000] bird-init step=done
"""
        steps = device["init_steps"](log)
        self.assertEqual(parse(log), dict(hook=2, mount_setup=2, runtime=4, wait_images=1, bind=6))
        self.assertEqual(sum(parse(log).values()), steps["release_loader"])
        self.assertEqual(sum(steps.values()), 32)
        for bad in (log.replace("storage_image", "unrelated"), log.replace("storage_namespace", "storage_done"),
                    log.replace("0.043000", "0.046000"), log.replace("0.050000", "0.044000"),
                    log.replace("step=release_loader_done", "step=other"),
                    log.replace("step=card_mode", "release=bind"), log.replace("step=done", "release=inventory")):
            self.assertEqual(parse(bad), {})
        # With the usual order the storage steps are outside the hook.
        shell = log.split("[    0.036000]")[0] + """\
[    0.036000] bird-init step=release_loader_done
[    0.037000] bird-init step=mount_sysroot
[    0.039000] bird-init step=mount_storage
[    0.040000] bird-init step=storage_image
[    0.044000] bird-init step=storage_namespace
[    0.046000] bird-init step=storage_done
[    0.052000] bird-init step=done
"""
        self.assertEqual(parse(shell), parse(log))

    def test_autostart_requires_one_successful_ordered_trace(self):
        device = {}
        exec(BENCH["DEVICE_COLLECTOR"], device)
        parse = device["autostart_steps"]
        self.assertEqual(parse(TIMINGS)["usb-link"], [15980, 16010])
        self.assertEqual(parse(TIMINGS[:-1])["setup"], [4980, 5010])
        equal = [TIMINGS[0].replace("1.01", "0.98"), *TIMINGS[1:]]
        self.assertEqual(parse(equal)["fixed-platform"], [980, 980])
        for bad in (TIMINGS[:-2], TIMINGS[1:], TIMINGS[:6] + TIMINGS,
                    TIMINGS + TIMINGS[-1:], TIMINGS[:-1] + [TIMINGS[-1].rstrip()],
                    [TIMINGS[0].replace("0.98", "unknown"), *TIMINGS[1:]],
                    [TIMINGS[0].replace("0.98", "0.9"), *TIMINGS[1:]],
                    [TIMINGS[0].replace("1.01", "0.95"), *TIMINGS[1:]],
                    [TIMINGS[0].replace("1.01", "2.00"), *TIMINGS[1:]],
                    [TIMINGS[0].replace("status=0", "status=7"), *TIMINGS[1:]],
                    [TIMINGS[0].replace("fixed-platform", "unexpected"), *TIMINGS[1:]]):
            self.assertEqual(parse(bad), {})

    def test_sd_times_ignore_other_slots_and_reject_rescans(self):
        device = {}
        exec(BENCH["DEVICE_COLLECTOR"], device)

        def read():
            return device["sd_milestones"](device["read_dmesg"]())

        log = """\
[    0.200100] sunxi-mmc 4021000.mmc: initialized, max. request size: 16384 KB
[    0.201959] sunxi-mmc 4020000.mmc: initialized, max. request size: 16384 KB
[    0.231000] mmc1: new high speed SDIO card at address 0001
[    0.249629] mmc0: new high speed SDXC card at address 59b4
[    0.250383] mmcblk0: mmc0:59b4 EFAQK 477 GiB
[    0.253556]  mmcblk0: p1 p4 < p5 p6 >
"""
        with patch("subprocess.check_output") as output:
            for kind in ("SD", "SDHC", "SDXC"):
                output.return_value = log.replace("SDXC", kind)
                self.assertEqual(read(), [201959, 249629, 253556])
                self.assertEqual(device["sd_disk_stamp"](output.return_value, read()), 250383)
            for bad in (log.replace("mmc0:59b4", "mmc0:0123"), log.replace("mmcblk0: mmc0:", "mmcblk1: mmc1:"),
                        log + log.splitlines()[-2], log.replace("0.250383", "0.253557"),
                        log.replace("0.250383", "0.249628")):
                self.assertIsNone(device["sd_disk_stamp"](bad, device["sd_milestones"](bad)))
            for bad in ("", log + log.splitlines()[-1], log.replace("mmc0:", "mmc2:"),
                        log.replace("0.249629", "0.290000"), log.replace("SDXC", "SDIO")):
                output.return_value = bad
                self.assertIsNone(read())
            output.side_effect = PermissionError
            self.assertIsNone(read())

    def test_panel_and_late_marks_use_the_event_not_the_log_timestamp(self):
        device = {}
        exec(BENCH["DEVICE_COLLECTOR"], device)
        read = device["display_and_late"]
        old = ("[    0.643000] panel-mipi spi0.0: woke -6 ms in the loader, picture on 120 ms, "
               "waits 120 and 20 ms, power mode 9c (0), self-test 00 (0)\n")
        new = ("[    0.612345] panel-mipi spi0.0: woke 48 ms at probe, picture on 92 ms, "
               "waits 40 and 20 ms, power mode 00 (-5), self-test 00 (0), light ready 115 ms\n")
        split = ("[    0.744444] bird-late: all 61 blocks in place at 835 ms, 21 there at 109, "
                 "the last at 834, 2 misses, longest 4123 us\n")
        panel = dict(panel_picture_on=92, panel_light_ready=115)
        late = dict(counter_to_late_all=835, late_misses=2, late_longest=4.123)
        self.assertEqual(read(old), dict(panel_picture_on=120))
        self.assertEqual(read(new + split), dict(panel, **late))
        self.assertEqual(read(new.replace("at probe", "at prepare")), panel)
        self.assertEqual(read(split.replace("2 misses, longest 4123", "0 misses, longest 0")),
                         dict(counter_to_late_all=835, late_misses=0, late_longest=0))
        for bad in (old + new, new.replace("115 ms", "91 ms"), new.replace("48 ms", "93 ms"),
                    new.replace("spi0.0", "spi1.1"), new.rstrip() + " extra\n", new[:83] + "\n"):
            self.assertEqual(read(bad + split), late, bad)
        for bad in (split * 2, split.replace("21 there", "62 there"), split.replace("834", "836"),
                    split.replace("109", "835"), split.replace("4123 us", "4 ms")):
            self.assertEqual(read(new + bad), panel, bad)

    def test_report_pairs_display_times_but_never_offsets_late_twice(self):
        def sample(offset, marks):
            reply = dict(launcher_log=SAMPLE_LOG, boot_id=str(offset), systemd_state="running",
                         failed_units=[], display_and_late=marks)
            row = BENCH["collect_sample"]("boot", execute=lambda *a, **kw: json.dumps(reply))
            row["metrics"]["counter_minus_boottime"] = offset
            return row

        marks = dict(panel_picture_on=92, panel_light_ready=115, counter_to_late_all=835,
                     late_misses=2, late_longest=4.123)
        rows = [sample(85, marks), sample(87, marks)]
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertFalse(BENCH["print_report"]([("a", rows), ("b", [rows[0], sample(89, {})])]))
        text = out.getvalue()
        for name, value in (("counter_to_panel_picture_on", 178), ("counter_to_panel_light_ready", 201),
                            ("counter_to_late_all", 835)):
            self.assertRegex(text, name + rf" \[ms\] n=2 .*median={value}\b")
            self.assertNotIn(name + " [ms] first=", text)
        self.assertIn("counter_to_input_ready [ms] first=", text)
        self.assertIn("late_misses [count] n=2", text)
        self.assertNotIn("late_misses [ms]", text)
        self.assertNotIn("late_longest [ms] first=", text)

    def test_tf1_io_requires_two_distinct_complete_partitions(self):
        device = {}
        exec(BENCH["DEVICE_COLLECTOR"], device)
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            read = device["tf1_io"]
            self.assertIsNone(read(proc))
            (proc / "uptime").write_text("15.03 54.00\n")
            p1 = "179 1 mmcblk0p1 10 2 300 40 5 6 70 8 9 10 11 12 13 14 15 16 17\n"
            p2 = "179 2 mmcblk0p2 99 0 666 31 4 0 110 25 0 34 56\n"
            stats = proc / "diskstats"
            stats.write_text(p1.replace("mmcblk0p1", "private") + p2 + p1)
            self.assertEqual(read(proc), dict(uptime_ms=15030,
                p1=dict(reads=10, read_sectors=300, read_ms=40, writes=5, write_sectors=70, write_ms=8),
                p2=dict(reads=99, read_sectors=666, read_ms=31, writes=4, write_sectors=110, write_ms=25)))
            disk = "179 0 mmcblk0 110 2 974 73 9 6 180 33 0 44 67\n"
            stats.write_text(p2 + disk + p1 + disk.replace("mmcblk0", "mmcblk1"))
            self.assertEqual(read(proc)["disk"],
                             dict(reads=110, read_sectors=974, read_ms=73, writes=9, write_sectors=180, write_ms=33))
            for bad in (p1, p2, disk+p1, disk+p2, disk*2+p1+p2, disk.replace("974", "?")+p1+p2,
                        p1+p2+p1, p1+p2.replace("666", "-1"),
                        p1+p2.replace("mmcblk0p2", "mmcblk1p2"), p1+p2.split("666")[0]):
                stats.write_text(bad)
                self.assertIsNone(read(proc))

    def test_application_readiness_is_independent_of_launcher_and_storage(self):
        parse = BENCH["parse_boot"]
        self.assertEqual(parse(SAMPLE_LOG, CONTRACT)["metrics"],
                         dict(EXPECTED, application_ready=9600))
        for marker in (None, CONTRACT[:-1], CONTRACT * 2, CONTRACT.replace("v1", "v2"),
                       CONTRACT.replace("9.60", "9.6x"), CONTRACT.replace("9.60", "9.6")):
            self.assertEqual(parse(SAMPLE_LOG, marker), parse(SAMPLE_LOG))

    def test_contract_clock_must_agree_with_the_file(self):
        parse = BENCH["parse_boot"]
        profile = "contract_revision=bird-profiles-v1\npublished_uptime=1.45\n"
        precise = dict(prepare="1.450001", finish="9.609999")
        self.assertEqual(parse(SAMPLE_LOG, CONTRACT, profile, precise)["metrics"],
                         dict(EXPECTED, application_ready=9600, profile_ready=1450,
                              profile_publish=1450.001, application_publish=9609.999))
        for bad in ("9.610000", "9.599999", "9.60", "09.600000", "9.600001\n", 9, None):
            self.assertEqual(parse(SAMPLE_LOG, CONTRACT, stamps={"finish": bad}), parse(SAMPLE_LOG, CONTRACT))
        self.assertEqual(parse(SAMPLE_LOG, stamps=precise), parse(SAMPLE_LOG))
        rows = [dict(kind="boot", boot_id=str(i), application_contract=CONTRACT,
                     **parse(SAMPLE_LOG, CONTRACT, profile, stamps)) for i, stamps in enumerate((precise, None))]
        for row in rows:
            row["metrics"]["counter_minus_boottime"] = 45
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertFalse(BENCH["print_report"]([("a", rows), ("b", rows[:1])]))
        self.assertIn("counter_to_application_publish [ms] n=1", out.getvalue())
        self.assertNotIn("application_publish [ms] first=", out.getvalue())
        self.assertNotIn("profile_publish [ms] first=", out.getvalue())
        self.assertIn("application_ready [ms] first=", out.getvalue())

    def test_profile_readiness_is_optional_and_independent(self):
        parse = BENCH["parse_boot"]
        profile = "contract_revision=bird-profiles-v1\npublished_uptime=1.45\n"
        self.assertEqual(parse(SAMPLE_LOG, CONTRACT, profile)["metrics"],
                         dict(EXPECTED, application_ready=9600, profile_ready=1450))
        for bad in (None, profile[:-1], profile * 2, profile.replace("v1", "v2"),
                    profile.replace("1.45", "1.4")):
            self.assertEqual(parse(SAMPLE_LOG, CONTRACT, bad), parse(SAMPLE_LOG, CONTRACT))

    def test_real_log_and_later_input(self):
        parse = BENCH["parse_boot"]
        self.assertEqual(parse(SAMPLE_LOG), dict(metrics=EXPECTED, valid=True, missing=[]))
        self.assertEqual(parse(SAMPLE_LOG.replace("ready_boot_ms=521", "ready_boot_ms=550"))
                         ["metrics"]["usable"], 550)

    def test_missing_milestones(self):
        parse = BENCH["parse_boot"]
        for prefix, missing in (
            ("direct launcher start", ["launcher_start"]),
            ("input /dev", ["input_ready", "usable"]),
            ("first_frame_visible", ["usable"]),
            ("storage_ready", ["storage_ready"]),
        ):
            with self.subTest(prefix=prefix):
                log = "\n".join(line for line in SAMPLE_LOG.splitlines()
                                if not line.startswith(prefix))
                sample = parse(log)
                self.assertFalse(sample["valid"])
                self.assertEqual(sample["missing"], missing)

    def test_duplicate_milestones_use_first_occurrence(self):
        later = SAMPLE_LOG.replace("520", "7520").replace("521", "7521")
        later = later.replace("535", "7535").replace("2721", "9721")
        self.assertEqual(BENCH["parse_boot"](SAMPLE_LOG + later)["metrics"], EXPECTED)
        for value in ("0", "10"):
            bad = SAMPLE_LOG.replace("input_ready=1 render", f"input_ready={value} render")
            self.assertEqual(BENCH["parse_boot"](bad + later)["missing"], ["usable"])
        bad = SAMPLE_LOG.replace("boot_ms=2721 path", "boot_ms=2721x path")
        self.assertEqual(BENCH["parse_boot"](bad + later)["missing"], ["storage_ready"])


class BootClockTests(unittest.TestCase):
    def test_bounds_round_outward(self):
        measured = BENCH["clock_measurement"](CLOCK_RECORD)
        self.assertEqual(measured, dict(
            cntfrq_hz=3, cntvct_before_ticks=7, cntvct_after_ticks=8, counter_window_ticks=1,
            boottime_ns=2_000_000_200, counter_minus_boottime_min_ns=333_333_133,
            counter_minus_boottime_max_ns=666_666_467,
        ))

    def test_rejects_malformed_counter_records(self):
        for record, diagnostic in (
            (CLOCK_RECORD[:-1], "expected 40"),
            (struct.pack("<QQqqQ", 0, 7, 2, 200, 8), "frequency"),
            (struct.pack("<QQqqQ", 3, 8, 2, 200, 7), "moved backward"),
            (struct.pack("<QQqqQ", 3, 7, 2, 1_000_000_000, 8), "timespec"),
        ):
            with self.subTest(diagnostic=diagnostic), self.assertRaisesRegex(ValueError, diagnostic):
                BENCH["clock_measurement"](record)

    def test_cli_emits_one_json_observation_over_usb(self):
        reply = dict(boot_id="current-boot", release_id="v6.23-test", kernel_release="7.0.11",
                     manifest_sha256="a" * 64,
                     reading=base64.b64encode(CLOCK_RECORD).decode("ascii"))

        def usb(*args, script):
            self.assertEqual(list(args), COLLECT)
            self.assertTrue(script.startswith("PROBE = 'RUxG'\n"))
            self.assertIn('prefix="bird-boot-clock.", dir="/run"', script)
            return subprocess.CompletedProcess(args, 0, stdout=json.dumps(reply))

        out, err = io.StringIO(), io.StringIO()
        with patch.dict(BENCH["main"].__globals__, build_clock_probe=lambda: b"ELF", usb=usb), \
                redirect_stdout(out), redirect_stderr(err):
            status = BENCH["main"](["boot-clock"])
        self.assertEqual(status, 0, err.getvalue())
        sample = json.loads(out.getvalue())
        self.assertEqual(sample["kind"], "boot-clock")
        self.assertEqual(sample["boot_id"], "current-boot")
        self.assertEqual(sample["release_id"], "v6.23-test")
        self.assertEqual(sample["manifest_sha256"], "a" * 64)
        self.assertEqual(sample["boottime_ns"], 2_000_000_200)
        self.assertFalse(sample["reset_origin_verified"])
        self.assertNotIn("reading", sample)

    def test_cli_reports_ssh_failure_without_json(self):
        def usb(*args, script):
            return subprocess.CompletedProcess(["bird-usb.sh", *args], 255, stderr="link down")

        out, err = io.StringIO(), io.StringIO()
        with patch.dict(BENCH["main"].__globals__, build_clock_probe=lambda: b"ELF", usb=usb), \
                redirect_stdout(out), redirect_stderr(err):
            status = BENCH["main"](["boot-clock"])
        self.assertEqual(status, 1)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("bird-usb ssh exited 255: link down", err.getvalue())

    def test_device_removes_temporary_probe_on_success_and_sigill(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            proc = root / "proc"
            (proc / "sys/kernel/random").mkdir(parents=True)
            (proc / "sys/kernel/random/boot_id").write_text("live-boot\n")
            (proc / "cmdline").write_text("quiet bird_release=v6.23-test\n")
            device = dict(PROBE="RUxG", RELEASES_PATH=str(root / "releases"))
            exec(BENCH["DEVICE_CLOCK_COLLECTOR"], device)
            real_temp_directory = tempfile.TemporaryDirectory
            run = root / "run"
            run.mkdir()

            def temporary_directory(*, prefix, dir):
                self.assertEqual(dir, "/run")
                return real_temp_directory(prefix=prefix, dir=run)

            def execute(command, *, capture_output, timeout):
                probe, = command
                self.assertEqual(probe.parent.parent, run)
                self.assertEqual(probe.read_bytes(), b"ELF")
                self.assertEqual(probe.stat().st_mode & 0o777, 0o700)
                return subprocess.CompletedProcess(command, returncode, stdout=CLOCK_RECORD)

            with patch("tempfile.TemporaryDirectory", side_effect=temporary_directory), \
                    patch("resource.setrlimit") as limit, patch("subprocess.run", side_effect=execute):
                returncode = 0
                sample = device["collect_boot_clock"](proc)
                self.assertEqual(sample["boot_id"], "live-boot")
                self.assertEqual(sample["release_id"], "v6.23-test")
                self.assertEqual(base64.b64decode(sample["reading"]), CLOCK_RECORD)
                self.assertEqual(list(run.iterdir()), [])
                returncode = -signal.SIGILL
                with self.assertRaisesRegex(SystemExit, "counter is unavailable"):
                    device["collect_boot_clock"](proc)
                self.assertEqual(list(run.iterdir()), [])
                self.assertEqual(limit.call_count, 2)


class ReportTests(unittest.TestCase):
    def test_persistent_diagnostics_are_visible_without_changing_benchmarks(self):
        device = {}
        exec(BENCH["DEVICE_COLLECTOR"], device)
        request = device["diagnostic_request"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "boot-diagnostics.off").touch()
            self.assertIsNone(request(root))
            (root / "boot-diagnostics.request").touch()
            self.assertEqual(request(root), "boot-diagnostics.request")
            (root / "stage5-idle-window.request").touch()
            self.assertEqual(request(root), "stage5-idle-window.request")
        old = dict(kind="mem", valid=True, metrics={"MemAvailable": 500})
        armed = dict(old, diagnostic_request="boot-diagnostics.request")
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertFalse(BENCH["print_report"]([("menu", [old, armed])]))
        self.assertIn("boot-diagnostics.request present during 1/2 samples", out.getvalue())
        self.assertIn("MemAvailable [KiB] n=2 median=500", out.getvalue())

    def test_navigation_waits_keep_each_boot_paired_before_comparison(self):
        # Storage is last on boot 1, the application is last on boot 2,
        # and navigation covers both waits on boot 3.
        rows = [dict(kind="boot", valid=True, boot_id=str(i),
                     metrics=dict(usable=menu, storage_ready=storage, application_ready=app))
                for i, (menu, storage, app) in enumerate((
                    (100, 1000, 350), (1000, 1300, 2100), (500, 620, 670)))]
        with tempfile.TemporaryDirectory() as tmp:
            a, b = (Path(tmp) / name for name in ("a.jsonl", "b.jsonl"))
            a.write_text("".join(json.dumps(row) + "\n" for row in rows))
            b.write_text(json.dumps(rows[-1]) + "\n")
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(BENCH["main"](["report", "--navigate-ms", "200", str(a), str(b)]), 0)
        report = out.getvalue()
        self.assertIn("200 ms after the usable menu", report)
        self.assertIn("storage_wait [ms] n=3 median=100 min=0 max=700", report)
        self.assertIn("application_wait [ms] n=3 median=50 min=0 max=900", report)
        self.assertIn("combined_wait [ms] n=3 median=700 min=0 max=900", report)
        self.assertIn("combined_wait [ms] first=700 second=0 difference=-700", report)

    def test_navigation_waits_are_opt_in_and_boot_only(self):
        boot = dict(kind="boot", valid=True, metrics=dict(EXPECTED, application_ready=9600))
        mem = dict(kind="mem", valid=True, metrics={"MemAvailable": 500})
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertFalse(BENCH["print_report"]([("boot", [boot])]))
            self.assertFalse(BENCH["print_report"]([("mem", [mem])], navigate_ms=0))
        self.assertNotIn("_wait [", out.getvalue())
        self.assertNotIn("Estimated waits", out.getvalue())
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
            BENCH["main"](["report", "--navigate-ms", "-1", "boot.jsonl"])
        self.assertEqual(error.exception.code, 2)

    def test_partial_application_series_does_not_bias_the_comparison(self):
        rows = [dict(kind="boot", boot_id=str(i), application_contract=marker,
                     **BENCH["parse_boot"](SAMPLE_LOG, marker))
                for i, marker in enumerate((CONTRACT, None))]
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertFalse(BENCH["print_report"]([("a", rows), ("b", rows[:1])], navigate_ms=0))
        self.assertIn("storage_wait [ms] first=2186 second=2186 difference=+0", out.getvalue())
        self.assertNotIn("application_wait [ms] first=", out.getvalue())
        self.assertNotIn("combined_wait [ms] first=", out.getvalue())
        self.assertNotIn("storage_wait", rows[0]["metrics"])
        self.assertIn("unavailable or malformed on 1 boot", out.getvalue())
        self.assertNotIn("application_ready [ms] first=", out.getvalue())
        self.assertIn("usable [ms] first=", out.getvalue())

    def test_statistics_and_comparison(self):
        self.assertEqual(BENCH["summarize"]([9, 1, 5, 3]),
                         dict(n=4, median=4, min=1, max=9, p25=2.5, p75=6, spread=3.5))
        self.assertEqual(BENCH["summarize"]([8]),
                         dict(n=1, median=8, min=8, max=8, p25=8, p75=8, spread=0))
        with tempfile.TemporaryDirectory() as tmp:
            first, second = (Path(tmp) / name for name in ("first.jsonl", "second.jsonl"))
            for path, values in ((first, [1, 3, 5, 9]), (second, [5, 9])):
                rows = [dict(kind="boot", valid=True, metrics={"usable": v}) for v in values]
                if path == first:
                    rows.append(dict(kind="boot", boot_id="bad-id", valid=False,
                                     missing=["storage_ready"], metrics={"usable": 1000}))
                path.write_text("".join(json.dumps(row) + "\n" for row in rows))
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(BENCH["main"](["report", str(first), str(second)]), 1)
        report = out.getvalue()
        self.assertIn("5 samples, 1 invalid", report)
        self.assertIn("2 samples, 0 invalid", report)
        self.assertIn("n=4 median=4 min=1 max=9 p25=2.5 p75=6 spread=3.5", report)
        self.assertIn("first=4 second=7 difference=+3", report)
        self.assertIn("/run/bird/initramfs-launcher.log across switch_root", report)

    def test_rejects_pooled_dev_builds_and_duplicate_boots(self):
        base = dict(kind="boot", boot_id="a", release_id="dev-current", kernel_release="7.0.11",
                    manifest_sha256="a" * 64, valid=True, metrics={"usable": 525})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "boot.jsonl"
            for second, message in (
                (dict(base, boot_id="b", manifest_sha256="b" * 64), "Mixed releases, manifests"),
                (dict(base, host_utc="later"), "Repeated boot IDs"),
            ):
                with self.subTest(message=message):
                    path.write_text("".join(json.dumps(row) + "\n" for row in (base, second)))
                    out = io.StringIO()
                    with redirect_stdout(out):
                        self.assertEqual(BENCH["main"](["report", str(path)]), 1)
                    self.assertIn(message, out.getvalue())
                    self.assertNotIn("median=", out.getvalue())

    def test_separate_memory_states_are_not_compared(self):
        base = dict(kind="mem", release_id="canonical", manifest_sha256="c" * 64,
                    kernel_release="7.0.11", valid=True, metrics={"MemAvailable": 1500})
        with tempfile.TemporaryDirectory() as tmp:
            paths = [Path(tmp) / name for name in ("menu.jsonl", "playing.jsonl")]
            for path in paths:
                path.write_text(json.dumps(dict(base, label=path.stem)) + "\n")
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(BENCH["main"](["report", *map(str, paths)]), 0)
            self.assertIn("release=canonical kernel=7.0.11 label=menu", out.getvalue())
            self.assertIn("manifest_sha256=" + "c" * 64, out.getvalue())
            self.assertNotIn("Median comparison", out.getvalue())


class DeviceCollectorTests(unittest.TestCase):
    def test_memory_snapshot_skips_vanished_processes_and_kernel_threads(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            (proc / "meminfo").write_text("MemTotal: 2000 kB\nCached: 25 kB\nShmem: 11 kB\nCmaFree: 8 kB\nSwapTotal: 0 kB\n")
            rollup = ("header\nRss: 100 kB\nPss: 50 kB\nPrivate_Clean: 10 kB\n"
                      "Private_Dirty: 20 kB\nPss_Anon: 30 kB\nPss_File: 19 kB\nPss_Shmem: 1 kB\nSwapPss: 0 kB\nPrivate_Hugetlb: 15 kB\n")
            for pid in ("2", "3", "4", "5", "6"):
                (proc / pid).mkdir()
            (proc / "2/comm").write_text("bird launcher\n")
            (proc / "2/smaps_rollup").write_text(rollup)
            (proc / "3/comm").write_text("kthreadd\n")
            (proc / "3/smaps_rollup").touch()
            # PID 4 vanishes before rollup, PID 5 after rollup, PID 6 during read.
            (proc / "5/smaps_rollup").write_text(rollup)
            (proc / "6/smaps_rollup").write_text(rollup)
            (proc / "6/comm").write_text("exiting\n")
            device = dict(MEMINFO_KEYS=BENCH["MEMINFO_KEYS"])
            exec(BENCH["DEVICE_COLLECTOR"], device)
            read_at = device["read_at"]

            def racy_read_at(fd, name):
                value = read_at(fd, name)
                if name == "comm" and value == "exiting\n":
                    raise ProcessLookupError()
                return value

            device["read_at"] = racy_read_at
            self.assertEqual(device["read_memory"](proc), dict(
                meminfo_kib=dict(MemTotal=2000, Cached=25, Shmem=11, CmaFree=8, SwapTotal=0),
                processes=[dict(pid=2, comm="bird launcher", pss_kib=50, uss_kib=30, rss_kib=100,
                                private_dirty_kib=20, pss_anon_kib=30, pss_file_kib=19,
                                pss_shmem_kib=1, swappss_kib=0)],
            ))

    def test_settle_and_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            log = proc / "launcher.log"
            log.write_text(SAMPLE_LOG)
            (proc / "sys/kernel/random").mkdir(parents=True)
            (proc / "sys/kernel/random/boot_id").write_text("new-boot\n")
            (proc / "cmdline").write_text("quiet bird_release=dev-current\n")
            uptime = proc / "uptime"
            uptime.write_text("14.75 42.12\n")
            releases = proc / "releases"
            installed = releases / "dev-current"
            installed.mkdir(parents=True)
            manifest = b"schema\tbird-deploy-v1\nrelease\tdev-current\n"
            (installed / "deploy-manifest.tsv").write_bytes(manifest)
            marker = proc / "application-contract-ready"
            marker.write_text(CONTRACT)
            profile = "contract_revision=bird-profiles-v1\npublished_uptime=1.45\n"
            (proc / "profile-contract-ready").write_text(profile)
            boot_log = proc / "boot.log"
            failure = "Bird autostart step failed: setup status=1"
            boot_log.write_text("unrelated chatter\n" + failure + "\n")
            chosen = proc / "device-tree/chosen"
            chosen.mkdir(parents=True)
            marks = struct.pack(">6Q", 12, 27, 54, 83, 106, 130)
            (chosen / "bird,spl-ticks").write_bytes(marks)
            native_init = proc / "native-init.log"
            native_init.write_text("0.025 bird-init pid 1\n"
                                   "0.108 bird-prepare-profiles start pid 74\n"
                                   "0.166 bird-prepare-profiles exit code 0 after 57 ms\n"
                                   "private detail not exported\n")
            device = dict(KIND="boot", LOG_PATH=str(log), RELEASES_PATH=str(releases),
                          APPLICATION_PATH=str(marker), BOOT_LOG_PATH=str(boot_log),
                          NATIVE_INIT_LOG_PATH=str(native_init),
                          SETTLE=15, EXPECTED_BOOT="new-boot")
            exec(BENCH["DEVICE_COLLECTOR"], device)
            with patch("time.sleep", side_effect=lambda _: uptime.write_text("15.00 43.00\n")) as sleep, \
                    patch("subprocess.run", return_value=subprocess.CompletedProcess(
                        [], 1, stdout="degraded\n")), \
                    patch("subprocess.check_output", return_value="bad.service loaded failed failed\n"):
                sample = device["collect"](proc)
                self.assertEqual(sample["uboot_ticks"]["bird,spl-ticks"], marks.hex())
                self.assertNotIn("panel_named", sample["uboot_ticks"])
                (chosen / "bird,boot-loader").write_bytes(b"bird-boot 1\0")
                (chosen / "bird,card-ticks").write_bytes(marks)
                self.assertEqual(device["collect"](proc)["uboot_ticks"]["bird,card-ticks"], marks.hex())
                self.assertFalse(device["collect"](proc)["uboot_ticks"]["panel_named"])
                (proc / "cmdline").write_text("quiet bird_release=dev-current bird.panel=original\n")
                self.assertTrue(device["collect"](proc)["uboot_ticks"]["panel_named"])
                (chosen / "bird,spl-ticks").unlink()
                self.assertIsNone(device["collect"](proc)["uboot_ticks"]["bird,spl-ticks"])
                hook = TIMINGS[-2].replace("cpu-governor", "custom:personal script")
                applied = "Bird boot volume applied uptime=4.76\n"
                finish = "bird-ready finish uptime=9.600021\n"
                for bad in (finish * 2, finish.rstrip(), finish.replace("9.600021", "9.60"), finish + "bird-ready finish uptime=x\n"):
                    boot_log.write_text(bad)
                    self.assertNotIn("contract_stamps", device["collect"](proc))
                boot_log.write_text("bird-ready prepare uptime=1.455501\n" + finish)
                self.assertEqual(device["collect"](proc)["contract_stamps"], dict(prepare="1.455501", finish="9.600021"))
                for bad in (applied * 2, applied.rstrip(), applied.replace("4.76", "unknown")):
                    boot_log.write_text(bad)
                    self.assertNotIn("boot_volume_applied_ms", device["collect"](proc))
                boot_log.write_text("".join(TIMINGS[:-2] + [hook] + TIMINGS[-2:])
                                    + applied
                                    + "Bird autostart step failed: custom:personal script status=5\n")
                traced = device["collect"](proc)
            self.assertEqual(traced["boot_volume_applied_ms"], 4760)
            self.assertNotIn("autostart_steps_ms", sample)
            self.assertEqual(traced["autostart_steps_ms"]["audio"], [10980, 11010])
            self.assertNotIn("personal script", json.dumps(traced))
            self.assertEqual(traced["failed_autostart_steps"],
                             ["Bird autostart step failed: custom status=5"])
            sleep.assert_called_once_with(0.25)
            self.assertEqual(sample["boot_id"], "new-boot")
            self.assertEqual(sample["release_id"], "dev-current")
            self.assertEqual(sample["manifest_sha256"], hashlib.sha256(manifest).hexdigest())
            self.assertEqual(sample["systemd_state"], "degraded")
            self.assertEqual(sample["failed_units"], ["bad.service"])
            self.assertEqual(sample["launcher_log"], SAMPLE_LOG)
            self.assertEqual(sample["application_contract"], CONTRACT)
            self.assertEqual(sample["profile_contract"], profile)
            self.assertEqual(sample["native_init_ms"], dict(bird_prepare_profiles_start_pid1_relative=108,
                bird_prepare_profiles_exit_pid1_relative=166, bird_prepare_profiles_duration=57))
            self.assertNotIn("private detail", json.dumps(sample))
            self.assertEqual(sample["failed_autostart_steps"], [failure])
            sample.update(kind="boot", **BENCH["parse_boot"](SAMPLE_LOG, CONTRACT))
            out = io.StringIO()
            with redirect_stdout(out):
                BENCH["print_report"]([("trial", [sample])])
            self.assertIn("new-boot " + failure, out.getvalue())
            self.assertIn("new-boot failed units: bad.service", out.getvalue())
            self.assertNotIn("unrelated chatter", out.getvalue())


class TransportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.plan = self.root / "plan.json"
        fake = self.root / "mock-transport"
        runner = self.root / "fake-usb.py"
        runner.write_text(FAKE_USB)
        fake.write_text(f"#!/bin/sh\nexec {shlex.quote(sys.executable)} {shlex.quote(str(runner))} \"$@\"\n")
        fake.chmod(0o755)
        env = patch.dict("os.environ", BIRD_BENCH_USB=str(fake))
        env.start()
        self.addCleanup(env.stop)

    def run_bench(self, args, plan):
        self.plan.write_text(json.dumps(plan))
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = BENCH["main"]([*args, "--out", str(self.root)])
        calls = (self.root / "calls").read_text().splitlines()
        self.assertEqual([json.loads(call) for call in calls], [step[0] for step in plan])
        return status, out.getvalue(), err.getvalue()

    def collection(self, boot_id, log=SAMPLE_LOG, expected_boot=None, settle=0):
        reply = dict(boot_id=boot_id, release_id="test", kernel_release="test-kernel",
                     launcher_log=log, systemd_state="running", failed_units=[])
        prefix = f"KIND = 'boot'\nEXPECTED_BOOT = {expected_boot!r}\nSETTLE = {settle!r}\n"
        return (COLLECT, 0, json.dumps(reply), prefix)

    def read_boots(self):
        return BENCH["read_samples"](self.root / "boot.jsonl")

    def test_boot_collects_the_optional_spl_intervals(self):
        cmd, status, data, prefix = self.collection("new", expected_boot="new", settle=15)
        body = json.loads(data)
        body["uboot_ticks"] = {
            "bird,boot-ticks": struct.pack(">14Q", 24_000_000, 9_600_000, *([0] * 12)).hex(),
            "bird,spl-ticks": struct.pack(">6Q", *(24_000 * n for n in (30, 42, 68, 79, 250, 260))).hex()}
        plan = [(READ_BOOT_ID, 0, "old", None), (["reboot"], 0, "", None),
                (READ_BOOT_ID, 0, "new", None), (cmd, status, json.dumps(body), prefix)]
        status, out, err = self.run_bench(["boot", "-n", "1"], plan)
        self.assertEqual(status, 0, err)
        self.assertIn("spl_jump_to_init_f", out)
        metrics = self.read_boots()[0]["metrics"]
        self.assertEqual([metrics[name] for name in BENCH["SPL_INTERVALS"]], [30, 12, 26, 11, 171, 10, 140])
        self.assertEqual(metrics["uboot_init_f"], 400)

    def test_pair_clock_with_same_boot_only(self):
        cmd, status, body, prefix = self.collection("a")
        boot = dict(json.loads(body), manifest_sha256="a" * 64)
        clock = dict(boot, counter_minus_boottime_min_ns=2_099_999_000,
                     counter_minus_boottime_max_ns=2_100_001_000, reset_origin_verified=False)
        with patch.dict(BENCH["main"].__globals__, collect_boot_clock=lambda: clock):
            code, out, _ = self.run_bench(["boot-sample", "--clock"],
                                          [(cmd, status, json.dumps(boot), prefix)])
        self.assertEqual(code, 0)
        self.assertIn("Physical power-on time is unverified", out)
        row, = self.read_boots()
        self.assertEqual(row["boot_clock"], clock)
        self.assertEqual(row["metrics"]["counter_minus_boottime"], 2100)
        self.assertEqual(row["metrics"]["counter_to_usable"], 2100 + EXPECTED["usable"])
        for field in ("boot_id", "release_id", "kernel_release", "manifest_sha256"):
            for value in ("other", None):
                with self.assertRaisesRegex(ValueError, field):
                    BENCH["pair_boot_clock"](row, dict(clock, **{field: value}))
        for upper in (0, 2_110_000_000):
            with self.assertRaisesRegex(ValueError, "window"):
                BENCH["pair_boot_clock"](row, dict(clock, counter_minus_boottime_max_ns=upper))

    def test_counter_readiness_pairs_each_boot_and_requires_complete_series(self):
        rows = []
        # Adding separate medians would give 3150 and 6450 instead.
        for n, (offset, storage, app) in enumerate([(2000, 1200, 4500), (2100, 1000, 4250),
                                                    (2200, 1050, 4350)]):
            rows.append(dict(kind="boot", boot_id=str(n), valid=True, boot_clock={},
                             metrics=dict(counter_minus_boottime=offset,
                                          counter_to_usable=offset + 220,
                                          storage_ready=storage, application_ready=app)))

        def report():
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                self.assertFalse(BENCH["print_report"]([("series", rows)]))
            return buffer.getvalue()

        text = report()
        self.assertIn("counter_to_storage_ready [ms] n=3 median=3200", text)
        self.assertIn("counter_to_application_ready [ms] n=3 median=6500", text)
        self.assertNotIn("counter_to_storage_ready", rows[0]["metrics"])
        del rows[0]["metrics"]["application_ready"]
        self.assertNotIn("counter_to_application_ready", report())
        self.assertIn("counter_to_storage_ready", report())
        del rows[0]["boot_clock"], rows[0]["metrics"]["counter_minus_boottime"]
        del rows[0]["metrics"]["counter_to_usable"]
        self.assertNotIn("counter_", report())
        self.assertIn("storage_ready [ms] n=3", report())

    def test_pid1_menu_pairs_before_summarizing(self):
        rows = [dict(kind="boot", boot_id=str(i), valid=True, metrics=dict(
            init_overlay_start=150.123, init_unpack_to_free=25, init_free_to_pid1=gap,
            launcher_start=menu - 2, input_ready=menu - 1, usable=menu))
            for i, (gap, menu) in enumerate([(20, 205), (22, 204), (26, 208)])]

        def report():
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertFalse(BENCH["print_report"]([("series", rows)]))
            return out.getvalue()

        # Difference of the separate medians would be 7.877 ms.
        text = report()
        for name, median in (("launcher_start", 4.877), ("input_ready", 5.877), ("usable", 6.877)):
            self.assertIn(f"init_pid1_to_{name} [ms] n=3 median={median}", text)
        self.assertNotIn("init_pid1_to_usable", rows[0]["metrics"])
        for change in (dict(init_free_to_pid1=30), dict(init_unpack_to_free=-1),
                       dict(input_ready=202), dict(input_ready=206)):
            with patch.dict(rows[0]["metrics"], change):
                self.assertNotIn("init_pid1_to_", report())
        del rows[0]["metrics"]["init_free_to_pid1"]
        self.assertNotIn("init_pid1_to_", report())
        self.assertIn("usable [ms] n=3", report())

    def test_publication_intervals_stay_on_one_clock(self):
        pair = BENCH["boot_readiness_intervals"]
        # printk can be ahead of CLOCK_BOOTTIME even on a fresh boot.
        row = dict(usable=43, storage_ready=105, application_ready=140,
                   init_switch_root_mark=121.5, native_init_main_entry_boottime=121,
                   profile_publish=142.013, application_publish=142.55)
        self.assertEqual(pair(row), dict(readiness_menu_to_storage=62, readiness_storage_to_application=35,
                                        readiness_menu_to_native_init=78, readiness_menu_to_application_publish=99.55,
                                        readiness_storage_to_application_publish=37.55,
                                        readiness_native_init_to_application_publish=21.55,
                                        readiness_profile_to_application_publish=.537))
        for stamp in (None, float("nan"), float("inf"), 1):
            other = dict(row)
            if stamp is None:
                del other["application_publish"]
            else:
                other["application_publish"] = stamp
            self.assertFalse(any("publish" in key for key in pair(other)))
            self.assertEqual(pair(other)["readiness_storage_to_application"], 35)

    def test_native_init_report_pairs_same_boot_before_comparison(self):
        rows = [dict(kind="boot", boot_id=str(i), valid=True, metrics=dict(
            usable=menu, storage_ready=storage, application_ready=application,
            init_switch_root_mark=switch, native_init_main_entry_boottime=entry))
            for i, (menu, storage, application, switch, entry) in enumerate(
                [(100, 300, 350, 10, 40), (200, 250, 900, 50, 60), (150, 700, 780, 20, 100)])]
        def report():
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertFalse(BENCH["print_report"]([("series", rows)]))
            return out.getvalue()
        text = report()
        self.assertIn("readiness_menu_to_storage [ms] n=3 median=200", text)
        self.assertIn("readiness_storage_to_application [ms] n=3 median=80", text)
        self.assertIn("native_init_switch_root_to_main_entry [ms] n=3 median=30", text)
        self.assertNotIn("native_init_switch_root_to_main_entry", rows[0]["metrics"])
        for change, omitted in ((dict(native_init_main_entry_boottime=9), "native_init_switch_root_to_main_entry"),
                                (dict(storage_ready=99), "readiness_menu_to_storage"),
                                (dict(application_ready=299), "readiness_storage_to_application")):
            with patch.dict(rows[0]["metrics"], change):
                self.assertNotIn(omitted, report())
        del rows[0]["metrics"]["native_init_main_entry_boottime"]
        self.assertNotIn("native_init_", report())
        self.assertIn("readiness_menu_to_storage [ms] n=3", report())

    def test_init_report(self):
        cmd, status, body, prefix = self.collection("a")
        body = json.dumps(dict(json.loads(body), init_steps_ms={"release_loader": 714.9,
                                                               "crng_ready": 2985.331},
                               release_steps_ms={"hashes": 568.001},
                               systemd_ms={"dbus": 1390.241, "dbus_ready": 5760.421},
                               native_init_ms={"main_entry_boottime": 400.01,
                                               "bird_prepare_profiles_duration": 57}))
        code, out, _ = self.run_bench(["boot-sample"], [(cmd, status, body, prefix)])
        self.assertEqual(code, 0)
        self.assertIn("init_release_loader [ms] n=1 median=714.9", out)
        self.assertIn("init_crng_ready [ms] n=1 median=2985.331", out)
        self.assertIn("release_hashes [ms] n=1 median=568.001", out)
        self.assertIn("systemd_dbus [ms] n=1 median=1390.241", out)
        self.assertIn("systemd_dbus_ready [ms] n=1 median=5760.421", out)
        self.assertIn("native_init_main_entry_boottime [ms] n=1 median=400.01", out)
        self.assertIn("native_init_bird_prepare_profiles_duration [ms] n=1 median=57", out)
        row, = self.read_boots()
        self.assertEqual(row["metrics"]["init_release_loader"], 714.9)
        older = dict(kind="boot", boot_id="b", release_id="test", kernel_release="test-kernel",
                     **BENCH["parse_boot"](SAMPLE_LOG))
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            self.assertFalse(BENCH["print_report"]([("series", [row, older])]))
        self.assertNotIn("init_release_loader", buffer.getvalue())
        self.assertNotIn("init_crng_ready", buffer.getvalue())
        self.assertNotIn("release_hashes", buffer.getvalue())
        self.assertNotIn("systemd_dbus", buffer.getvalue())
        self.assertNotIn("native_init_", buffer.getvalue())
        self.assertIn("usable [ms] n=2", buffer.getvalue())

    def test_autostart_reports_durations_only_for_complete_series(self):
        device = {}
        exec(BENCH["DEVICE_COLLECTOR"], device)
        parse = device["autostart_steps"]
        plan = []
        for i, trace in enumerate((TIMINGS, TIMINGS[:-1], TIMINGS[:6])):
            cmd, status, body, prefix = self.collection(str(i), expected_boot=str(i), settle=15)
            body = dict(json.loads(body), autostart_steps_ms=parse(trace))
            if i < 2:
                body["boot_volume_applied_ms"] = 4760
            body = json.dumps(body)
            plan.extend([(READ_BOOT_ID, 0, str(i - 1), None), (["reboot"], 0, "", None),
                         (READ_BOOT_ID, 0, str(i), None), (cmd, status, body, prefix)])
        code, _, _ = self.run_bench(["boot", "-n", "3"], plan)
        self.assertEqual(code, 0)
        rows = self.read_boots()
        self.assertEqual(rows[0]["metrics"]["autostart_fixed_platform"], 30)
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertFalse(BENCH["print_report"]([("complete", rows[:2]), ("short", rows)]))
        self.assertIn("autostart_audio [ms] n=2 median=30", out.getvalue())
        self.assertEqual(out.getvalue().count("boot_volume_applied [ms] n=2 median=4760"), 1)
        self.assertNotIn("boot_volume_applied [ms] first=", out.getvalue())
        self.assertNotIn("autostart_usb_link", out.getvalue())
        self.assertNotIn("autostart_audio [ms] first=", out.getvalue())
        self.assertIn("usable [ms] first=", out.getvalue())

    def test_sd_report_requires_complete_series(self):
        cmd, status, body, prefix = self.collection("a")
        body = json.dumps(dict(json.loads(body), sd_milestones_us=[201959, 249629, 253556]))
        code, out, _ = self.run_bench(["boot-sample"], [(cmd, status, body, prefix)])
        self.assertEqual(code, 0)
        self.assertIn("sd_host_to_partitions [ms] n=1 median=51.597", out)
        row, = self.read_boots()
        older = dict(kind="boot", boot_id="b", release_id="test", kernel_release="test-kernel",
                     **BENCH["parse_boot"](SAMPLE_LOG))
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            self.assertFalse(BENCH["print_report"]([("series", [row, older])]))
        self.assertIn("SD milestones unavailable", buffer.getvalue())
        self.assertNotIn("sd_host [ms]", buffer.getvalue())
        self.assertIn("usable [ms] n=2", buffer.getvalue())

    def test_ctrl_c_keeps_completed_sample(self):
        plan = [
            (READ_BOOT_ID, 0, "old", None), (["reboot"], 0, "", None),
            (READ_BOOT_ID, 0, "new", None), self.collection("new", expected_boot="new", settle=15),
            (READ_BOOT_ID, 0, "new", None), (["reboot"], 0, "", None),
            (READ_BOOT_ID, 0, "new", None),
        ]
        class InterruptDuringPoll:
            def monotonic(self):
                return 0

            def sleep(self, _):
                raise KeyboardInterrupt

        # Interrupt the benchmark's polling sleep without patching the
        # subprocess module's waits for the fake USB commands.
        with patch.dict(BENCH["main"].__globals__, time=InterruptDuringPoll()):
            status, out, err = self.run_bench(["boot", "-n", "2"], plan)
        self.assertEqual(status, 130)
        self.assertIn("interrupted", err)
        self.assertIn("1 samples, 0 invalid", out)
        self.assertEqual([sample["boot_id"] for sample in self.read_boots()], ["new"])

    def test_boot_waits_for_different_id_and_keeps_samples_on_timeout(self):
        plan = [
            (READ_BOOT_ID, 0, "old-boot", None), (["reboot"], 0, "", None),
            (READ_BOOT_ID, 0, "old-boot", None), (READ_BOOT_ID, 255, "", None),
            (READ_BOOT_ID, 0, "new-boot", None),
            self.collection("new-boot", expected_boot="new-boot", settle=15),
            (READ_BOOT_ID, 0, "new-boot", None), (["reboot"], 0, "", None),
            (READ_BOOT_ID, 0, "new-boot", None), (READ_BOOT_ID, 255, "", None),
            (READ_BOOT_ID, 255, "", None),
        ]
        # Leave subprocess's real clock alone and advance the benchmark clock
        # only on its own polling sleeps.
        now = [10]

        class Clock:
            def monotonic(self):
                return now[0]

            def sleep(self, seconds):
                now[0] += seconds

        with patch.dict(BENCH["main"].__globals__, time=Clock()):
            status, out, err = self.run_bench(["boot", "-n", "2", "--timeout", "3"], plan)
        self.assertEqual(status, 1)
        self.assertIn("timed out after 3 s", err)
        self.assertIn("1 samples, 0 invalid", out)
        rows = self.read_boots()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["boot_id"], "new-boot")
        self.assertEqual(rows[0]["metrics"], EXPECTED)
        self.assertEqual(rows[0]["schema_version"], 1)
        self.assertTrue(rows[0]["host_utc"].endswith("+00:00"))

    def test_boot_sample_appends_invalid_record_without_reboot(self):
        first = dict(existing=True)
        (self.root / "boot.jsonl").write_text(json.dumps(first) + "\n")
        status, out, err = self.run_bench(["boot-sample"], [self.collection("current", "")])
        self.assertEqual(status, 1)
        self.assertIn("1 samples, 1 invalid", out)
        self.assertEqual(err, "")
        saved, invalid = self.read_boots()
        self.assertEqual(saved, first)
        self.assertFalse(invalid["valid"])
        self.assertEqual(invalid["missing"], list(BENCH["BOOT_METRICS"]))

    def test_mem_uses_one_connection_and_labels_snapshot(self):
        record = dict(boot_id="current", release_id="test", kernel_release="test-kernel",
                      launcher_log=SAMPLE_LOG, systemd_state="running", failed_units=[],
                      meminfo_kib=dict(MemTotal=2000),
                      processes=[dict(pid=2, comm="bird launcher", pss_kib=50, uss_kib=30, rss_kib=100)])
        plan = [(COLLECT, 0, json.dumps(record), "KIND = 'mem'\n")]
        status, out, err = self.run_bench(["mem", "--label", "playing"], plan)
        self.assertEqual(status, 0, err)
        self.assertIn("MemTotal [KiB] n=1 median=2000", out)
        sample, = BENCH["read_samples"](self.root / "mem.jsonl")
        self.assertEqual(sample["label"], "playing")
        self.assertEqual(sample["metrics"]["total_uss_kib"], 30)
        self.assertEqual(sample["processes"], record["processes"])


class ShutdownTests(unittest.TestCase):
    LOG = """Bird shutdown requested boot_id=0123abcd mode=fast uptime=40.10
Bird fixed shutdown save start uptime=40.13
config stage=compare result=unchanged
Bird fixed shutdown save ready uptime=40.145
"""

    def test_device_log_offsets_and_mode(self):
        parsed = BENCH["parse_shutdown_log"](self.LOG)
        self.assertEqual(parsed["device_mode"], "fast")
        self.assertEqual(parsed["metrics"], dict(device_checkpoint_start=30.0,
                                                 device_checkpoint_ready=45.0))
        self.assertEqual(BENCH["parse_shutdown_log"]("")["metrics"], {})
        log = self.LOG + "Bird shutdown dispatch ready boot_id=0123abcd uptime=40.18\n"
        self.assertEqual(BENCH["parse_shutdown_log"](log, boot_id="0123abcd-1234")["metrics"],
                         dict(device_checkpoint_start=30.0, device_checkpoint_ready=45.0,
                              device_dispatch_ready=80.0))
        self.assertEqual(BENCH["parse_shutdown_log"](log, boot_id="4567abcd-1234"),
                         dict(device_mode=None, metrics={}))

    REBOOT = ["bird dev request=reboot uptime=16.58",
              "bird reboot requested mode=fast uptime=16.58",
              "bird reboot dispatch ready uptime=16.76"]
    CHECKPOINT = ("Bird fixed shutdown save start uptime=16.61\n"
                  "Bird fixed shutdown save ready uptime=16.73\n")
    SUPERVISOR = ("bird supervisor boot_id=old-boot release_id=v6.23 start uptime=4.97\n"
                  "bird supervisor signal=TERM uptime=17.09\n")

    def test_fast_reboot_joins_live_request_with_its_checkpoint(self):
        parse = BENCH["parse_shutdown_log"]
        stale = self.CHECKPOINT.replace("16.", "10.")
        parsed = parse(stale + self.CHECKPOINT, reboot_output=self.REBOOT)
        self.assertEqual(parsed, dict(device_mode="fast", metrics=dict(
            device_checkpoint_start=30.0, device_checkpoint_ready=150.0,
            device_dispatch_ready=180.0)))
        for unrelated in ("", stale, self.LOG, self.CHECKPOINT.replace("16.", "20."),
                          self.CHECKPOINT * 2, self.CHECKPOINT.replace("16.73", "16.60")):
            self.assertEqual(parse(unrelated, reboot_output=self.REBOOT)["metrics"],
                             dict(device_dispatch_ready=180.0))

    def test_shutdown_classification_uses_only_the_completed_save(self):
        parse = BENCH["parse_shutdown_log"]
        self.assertEqual(parse(self.LOG)["checkpoint"], "unchanged")
        line = "config stage=compare result=changed\n"
        current = self.CHECKPOINT.replace("16.61\n", "16.61\n" + line)
        stale = current.replace("16.", "10.").replace("changed", "unchanged")
        self.assertEqual(parse(stale + current, reboot_output=self.REBOOT)["checkpoint"], "changed")
        for text in (stale, stale + self.CHECKPOINT, current.split("save ready")[0],
                     current.replace(line, line * 2), current.replace("changed", "unknown")):
            self.assertNotIn("checkpoint", parse(text, reboot_output=self.REBOOT))

    def test_term_requires_one_matching_supervisor_and_ordered_timestamps(self):
        parse = BENCH["parse_shutdown_log"]
        start, term = self.SUPERVISOR.splitlines(keepends=True)
        for log in (start, term, term + start, start * 2 + term, start + term * 2,
                    start.replace("old-boot", "other-id") + term,
                    start.replace("4.97", "16.59") + term, start + term.replace("TERM", "HUP"),
                    start + term.replace("17.09", "16.75"), start + term.replace("17.09", "17.0")):
            with self.subTest(log=log):
                sample = parse(self.CHECKPOINT + log, reboot_output=self.REBOOT, boot_id="old-boot-id")
                self.assertNotIn("device_dispatch_to_term", sample["metrics"])
                self.assertEqual(sample["metrics"]["device_dispatch_ready"], 180.0)
        for args in (dict(reboot_output=self.REBOOT),
                     dict(reboot_output=self.REBOOT[:-1], boot_id="old-boot-id")):
            self.assertNotIn("device_dispatch_to_term", parse(self.SUPERVISOR, **args)["metrics"])

    def test_settled_shutdown_records_pre_request_state_before_the_action(self):
        state = dict(boot_id="current", kernel_release="test", release_id="v6.23",
                     manifest_sha256="a" * 64, pre_request=dict(
                         uptime=40.0, cpus="0", governor="powersave", bl_power="4"))

        def usb(*args, script, timeout):
            self.assertEqual(list(args), COLLECT)
            self.assertEqual(timeout, 70)
            compile(script, "<shutdown probe>", "exec")
            self.assertIn("SETTLE = 40", script)
            self.assertIn("/sys/devices/system/cpu/online", script)
            self.assertIn("/sys/class/backlight/backlight/bl_power", script)
            return subprocess.CompletedProcess(args, 0, stdout=json.dumps(state))

        with patch.dict(BENCH["main"].__globals__, usb=usb):
            self.assertEqual(BENCH["shutdown_origin"](40), state)
        row = dict(state, kind="shutdown", valid=True, label="reboot-fast",
                   metrics=dict(shutdown=620))
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertFalse(BENCH["print_report"]([("settled", [row])]))
            other = dict(row, pre_request=dict(state["pre_request"], cpus="0-3"))
            self.assertTrue(BENCH["print_report"]([("mixed", [row, other])]))
        self.assertIn("online=0 governor=powersave bl_power=4", out.getvalue())
        self.assertIn("Mixed pre-request power states", out.getvalue())

    def test_shutdown_report_keeps_the_mix_visible(self):
        rows = [dict(kind="shutdown", valid=True, label="reboot-fast",
                     metrics=dict(shutdown=delay, device_dispatch_ready=delay - 20),
                     checkpoint=kind) for kind, delay in
                (("changed", 800), ("unchanged", 500), ("unchanged", 600), (None, 300))]
        rows[1]["metrics"].update(host_ack_to_dispatch=100, host_dispatch_to_last_reply=400,
                                  device_dispatch_to_term=210)
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertFalse(BENCH["print_report"]([("series", rows)]))
        self.assertIn("SSH acknowledgement to last USB ping reply", out.getvalue())
        self.assertNotIn(BENCH["LOG_SOURCE"], out.getvalue())
        self.assertIn("shutdown [ms] n=4 median=550", out.getvalue())
        self.assertIn("shutdown_changed [ms] n=1 median=800", out.getvalue())
        self.assertIn("shutdown_unchanged [ms] n=2 median=550", out.getvalue())
        self.assertIn("device_dispatch_ready_unchanged [ms] n=2 median=530", out.getvalue())
        self.assertIn("host_ack_to_dispatch_unchanged [ms] n=1 median=100", out.getvalue())
        self.assertIn("host_dispatch_to_last_reply_unchanged [ms] n=1 median=400", out.getvalue())
        self.assertIn("device_dispatch_to_term_unchanged [ms] n=1 median=210", out.getvalue())

    def test_missing_or_invalid_reboot_timestamps_do_not_reuse_poweroff(self):
        parse = BENCH["parse_shutdown_log"]
        ack, request, dispatch = self.REBOOT
        for output in ([], [ack], [request], [request, ack], [ack, request, request],
                       [ack.replace("reboot", "poweroff"), request],
                       [ack, request.replace("16.58", "16.57")],
                       [ack, request.replace("16.58", "16..58")]):
            self.assertEqual(parse(self.LOG, reboot_output=output), dict(device_mode=None, metrics={}))
        for output in ([ack, request], [ack, request, dispatch.replace("16.76", "unknown")]):
            self.assertEqual(parse(self.CHECKPOINT, reboot_output=output)["metrics"],
                             dict(device_checkpoint_start=30.0, device_checkpoint_ready=150.0))

    def test_link_watch_keeps_last_answer_and_stops_after_silence(self):
        now = [0.0]
        answers = iter([True, True, True, False, False, False, False])

        def clock():
            return now[0]

        def probe():
            now[0] += 0.25
            return next(answers, False)

        watch = BENCH["LinkWatch"](probe=probe, clock=clock, interval=0, dead_after=0.5)
        watch.run()
        self.assertTrue(watch.gone.is_set())
        self.assertEqual(watch.last_alive, 0.75)

    def capture_shutdown(self, deliveries, *, action="reboot", mode="fast", last_reply=10.4, log=""):
        calls = []

        def usb(*args, script=None, timeout=30):
            calls.append(list(args))
            command = args[1]
            if command == f"cat {BENCH['BOOT_ID']}":
                out = "old-boot-id\n"
            elif command.startswith("cat /storage/bird-data/Bird/log/shutdown-old-boot.log"):
                out = log
            else:
                out = ""
            return subprocess.CompletedProcess(args, 0, stdout=out)

        class Watch:
            def __init__(self):
                self.last_alive = last_reply
                self.gone = __import__("threading").Event()
                self.gone.set()

            def start(self):
                pass

        class Request:
            def __init__(self, argv, **_):
                calls.append(argv[1:])
                self.stdout = self
                self.blocks = iter(block.encode() for _, block in deliveries)

            def read1(self, size):
                return next(self.blocks, b"")

            def wait(self):
                return 0

        stamps = iter([1.0] + [stamp for stamp, _ in deliveries])
        globals_ = BENCH["shutdown_sample"].__globals__
        with patch.dict(globals_, usb=usb, wait_for_boot=lambda previous, timeout: "new"), \
                patch.object(globals_["subprocess"], "Popen", Request):
            sample = BENCH["shutdown_sample"](action, mode, 30, watch_factory=Watch,
                                              clock=lambda: next(stamps))
        return sample, calls

    def test_sample_uses_mac_clock_and_restores_fast_path(self):
        sample, calls = self.capture_shutdown([
            (10.0, "bird dev request=reboot uptime=40.09\n"),
            (10.01, "bird reboot requested mode=ordered uptime=40.10\n"),
            (10.02, "bird reboot dispatch ready uptime=40.12\n")],
            mode="ordered", log=self.LOG.split("\n", 1)[1])
        self.assertEqual(sample["metrics"], dict(shutdown=400.0, device_checkpoint_start=30.0,
                                                 device_checkpoint_ready=45.0, device_dispatch_ready=20.0,
                                                 host_ack_to_dispatch=20.0, host_dispatch_to_last_reply=380.0))
        self.assertEqual(sample["label"], "reboot-ordered")
        self.assertEqual(sample["checkpoint"], "unchanged")
        self.assertEqual(sample["device_mode"], "ordered")
        flag = BENCH["ORDERED_SHUTDOWN_FLAG"]
        self.assertIn(["ssh", f"mkdir -p {flag.rsplit('/', 1)[0]} && : >{flag}"], calls)
        self.assertIn(["ssh", "exec /flash/bird/supervisor.sh --request-reboot"], calls)
        self.assertIn(["ssh", f"rm -f {flag}"], calls)

    def test_split_uses_completed_lines_and_host_receipts_only(self):
        ack, request, dispatch = self.REBOOT
        sample, _ = self.capture_shutdown([
            (9.99, ack[:8]), (10.0, ack[8:] + "\r\n" + request + "\n"),
            (10.15, dispatch[:-1]), (10.22, dispatch[-1:] + "\n")])
        self.assertEqual(sample["request_output"], self.REBOOT)
        self.assertEqual(sample["metrics"], dict(shutdown=400.0, device_dispatch_ready=180.0,
                                                 host_ack_to_dispatch=220.0, host_dispatch_to_last_reply=180.0))

    def test_dispatch_to_supervisor_term_uses_only_the_handheld_clock(self):
        sample, calls = self.capture_shutdown([
            (10.0, "\n".join(self.REBOOT) + "\n")], log=self.CHECKPOINT + self.SUPERVISOR)
        self.assertIn("stock-root-supervisor-old-boot.log", calls[-1][1])
        self.assertEqual(sample["metrics"]["device_dispatch_to_term"], 330.0)
        self.assertNotIn("host_ack_to_dispatch", sample["metrics"])
        self.assertNotIn("host_dispatch_to_last_reply", sample["metrics"])

    def test_missing_or_ambiguous_receipt_preserves_host_endpoint(self):
        ack, request, dispatch = (line + "\n" for line in self.REBOOT)
        for deliveries in (
            [(10, ack)],
            [(10, ack + request + dispatch)],
            [(10, ack + request), (10.22, dispatch.rstrip())],
            [(10, ack + request), (10.22, dispatch * 2)],
            [(10, ack + request), (10.22, dispatch.replace("16.76", "unknown"))],
            [(10, ack + request), (10.41, dispatch)],
        ):
            with self.subTest(deliveries=deliveries):
                sample, _ = self.capture_shutdown(deliveries)
                self.assertTrue(sample["valid"])
                self.assertEqual(sample["metrics"]["shutdown"], 400.0)
                self.assertNotIn("host_ack_to_dispatch", sample["metrics"])
                self.assertNotIn("host_dispatch_to_last_reply", sample["metrics"])

    def test_stale_usb_and_mode_mismatch_do_not_enter_the_summary(self):
        lines = [(10.0, "\n".join(self.REBOOT) + "\n")]
        for kwargs in (dict(last_reply=9.99), dict(last_reply=10.0), dict(mode="ordered")):
            with self.subTest(kwargs=kwargs):
                sample, _ = self.capture_shutdown(lines, **kwargs)
                self.assertFalse(sample["valid"])
                self.assertTrue(sample["missing"])
                self.assertNotIn("shutdown", sample["metrics"])
                out = io.StringIO()
                with redirect_stdout(out):
                    self.assertTrue(BENCH["print_report"]([("series", [sample])]))
                self.assertNotIn("[ms]", out.getvalue())

    def test_poweroff_log_cannot_supply_a_host_dispatch_timestamp(self):
        log = (self.LOG + "Bird shutdown dispatch ready boot_id=0123abcd uptime=40.18\n"
               + self.SUPERVISOR.replace("17.09", "40.48"))
        err = io.StringIO()
        with redirect_stderr(err):
            sample, _ = self.capture_shutdown([(10, "bird dev request=poweroff uptime=40.09\n")],
                                              action="poweroff", log=log.replace("0123abcd", "old-boot"))
        self.assertEqual(sample["metrics"]["shutdown"], 400.0)
        self.assertEqual(sample["metrics"]["device_dispatch_ready"], 80.0)
        self.assertEqual(sample["metrics"]["device_dispatch_to_term"], 300.0)
        self.assertNotIn("host_ack_to_dispatch", sample["metrics"])
        self.assertIn("USB replies stopped", err.getvalue())
        self.assertNotIn("device is off", err.getvalue())


class UbootTickTests(unittest.TestCase):
    def test_falcon_skippable_from_ticks(self):
        slots = BENCH["UBOOT_TICK_SLOTS"]
        ticks = [0] * len(slots)
        mhz = 24_000_000
        for name, ms in (("uboot_init_f", 600), ("uboot_main_loop", 700), ("uboot_file0", 760),
                         ("uboot_file1", 1200)):
            ticks[slots.index(name)] = ms * mhz // 1000
        raw = {"bird,boot-ticks": "".join(f"{cell:016x}" for cell in [mhz, *ticks])}
        metrics = BENCH["parse_uboot_ticks"](raw)
        self.assertEqual(metrics["uboot_proper_startup"], 100)
        self.assertEqual(metrics["uboot_extlinux"], 60)
        self.assertEqual(metrics["falcon_skippable"], 160)
        self.assertEqual(metrics["uboot_file0_to_file1"], 440)
        self.assertNotIn("uboot_file1_to_file2", metrics)
        self.assertNotIn("uboot_booti", metrics)

    def test_spl_ticks_never_invalidate_or_change_earlier_metrics(self):
        parse = BENCH["parse_uboot_ticks"]

        def raw(first=500, hz=24000000):
            return {"bird,boot-ticks": struct.pack(">14Q", hz, first, *([0] * 12)).hex()}

        def marks(*points):
            return struct.pack(">6Q", *points).hex()

        valid = marks(1, 30, 40, 60, 70, 100)
        old = parse(raw())
        new = parse({**raw(), "bird,spl-ticks": valid})
        self.assertEqual({k: v for k, v in new.items() if not k.startswith("spl_")}, old)
        self.assertAlmostEqual(sum(new[k] for k in BENCH["SPL_INTERVALS"]), new["uboot_init_f"])
        for bad in (None, 1, "", valid[:-2], valid + "00", "G" * 96,
                    marks(0, 1, 2, 3, 4, 5), marks(1, 2, 3, 2, 5, 6),
                    marks(1, 2, 2, 3, 4, 5), marks(1, 2, 3, 4, 5, 501)):
            self.assertEqual(parse({**raw(), "bird,spl-ticks": bad}), old)
        for missing in ({}, raw(0), raw(hz=1)):
            self.assertEqual(parse({**missing, "bird,spl-ticks": valid}), parse(missing))

    def test_stage_intervals_ignore_unrecorded_slots(self):
        cells = [24000000, 400, 440, 450, 500, 550, 1000, 1025, 1030, 0, 1040, 1400, 1423, 1425]
        raw = {"bird,boot-ticks": f"{cells[0]:016x}" +
               "".join(f"{ms * 24000:016x}" for ms in cells[1:])}
        metrics = BENCH["parse_uboot_ticks"](raw)
        for interval, ms in (("init_f_to_init_f_done", 40), ("init_f_done_to_init_r", 10),
                             ("init_r_to_main_loop", 50), ("file0_to_file1", 450),
                             ("file1_to_file2", 25), ("file2_to_file3", 5),
                             ("booti_to_decompressed", 360), ("decompressed_to_kernel_placed", 23),
                             ("kernel_placed_to_fdt_fixup", 2)):
            self.assertEqual(metrics["uboot_" + interval], ms)
        self.assertNotIn("uboot_file3_to_file4", metrics)

    def test_bird_boot_can_read_the_tree_between_kernel_and_archive(self):
        parse = BENCH["parse_uboot_ticks"]
        ticks = [100, 101, 101, 101, 103, 120, 127, 125, 0, 127, 133, 133, 134]
        def data(values):
            return {"bird,boot-ticks": struct.pack(">14Q", 24000000, *(v*24000 for v in values)).hex(),
                    "bird,boot-loader": b"bird-boot 1\0".hex(), "panel_named": True,
                    "bird,boot-file-bytes": struct.pack(">5Q", 1, 2, 3, 4, 0).hex()}

        raw = data(ticks)
        m = parse(raw, [1, 2, 3, 4])
        self.assertEqual(m["uboot_file1_to_file3"], 5)
        self.assertEqual(m["uboot_file3_to_file2"], 2)
        self.assertEqual(m["uboot_fdt_fixup"] - m["uboot_init_f"], 34)
        for key in ("uboot_file2_to_file3", "uboot_kernel_load", "falcon_skippable"):
            self.assertNotIn(key, m)
        for key in ("bird,boot-loader", "panel_named"):
            self.assertEqual(parse({**raw, key: None}), {})
        for i, bad in ((1, 102), (5, 126), (7, 0), (8, 126), (9, 128), (12, 129)):
            self.assertEqual(parse(data([*ticks[:i], bad, *ticks[i+1:]])), {})
        # A start after a failure ignores the word and takes the usual path.
        ticks[7] = ticks[6]
        self.assertEqual(parse(data(ticks))["uboot_file2_to_file3"], 0)

    def test_card_setup_can_include_the_first_pieces(self):
        parse = BENCH["parse_card_ticks"]
        hz = 24_000_000
        def steps(*ms):
            return struct.pack(f">{len(ms)}Q", *(n * 24000 for n in ms)).hex()

        marks = [5, 6, 7, 8, 9, 10, 11]
        for valid in (marks, [5, 0, 0, 0, 0, 0, 11], [5, 6, 7, 8, 9, 0, 11, 4, 21, 8]):
            self.assertEqual(parse(steps(*valid), hz, 2*24000, 20*24000),
                             dict(uboot_choice_to_card=3, uboot_card_setup=6, uboot_card_to_kernel=9))
        for bad in (None, "a"*111, "x"*112, steps(*marks, 13), steps(1, *marks[1:]),
                    steps(0, *marks[1:]), steps(5, 6, 8, 7, 9, 10, 11), steps(*marks[:-1], 21)):
            self.assertFalse(parse(bad, hz, 2*24000, 20*24000))
        self.assertFalse(parse(steps(*marks), hz // 2, 2*24000, 20*24000))

    def test_payload_sizes_bind_to_this_manifest(self):
        with tempfile.TemporaryDirectory() as temp:
            device = dict(RELEASES_PATH=temp)
            exec(BENCH["DEVICE_COLLECTOR"], device)
            manifest = Path(temp)/"v1/deploy-manifest.tsv"
            manifest.parent.mkdir()
            rows = ["dtb.img", "extlinux/extlinux.conf", "bird-initramfs.cpio.gz", "KERNEL"]
            manifest.write_text("".join(f"file\t{k}\t644\t{i}\tx\n" for i, k in enumerate(rows, 1)))
            identity = dict(release_id="v1", manifest_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest())
            read = device["payload_sizes"]
            self.assertEqual(read(identity), [2, 4, 3, 1])
            manifest.write_bytes(manifest.read_bytes()*2)
            self.assertIsNone(read(identity))
            identity["manifest_sha256"] = hashlib.sha256(manifest.read_bytes()).hexdigest()
            self.assertIsNone(read(identity))

    def test_name_payload_intervals_only_for_the_complete_matching_map(self):
        parse = BENCH["parse_uboot_ticks"]
        ticks = [1000, 1, 2, 3, 4, 5, 475, 496, 499, 0, 501, 900, 920, 930]
        sizes = [310, 10209151, 445154, 49090]
        def encode(values):
            return "".join(f"{v:016x}" for v in values)
        raw = {"bird,boot-ticks": encode(ticks), "bird,boot-file-bytes": encode(sizes+[0])}
        metrics = parse(raw, sizes)
        self.assertEqual([metrics["uboot_"+name] for name in
                          ("kernel_load", "initramfs_load", "dtb_load", "dtb_to_booti")],
                         [470, 21, 3, 2])
        for other in (None, sizes[::-1], sizes[:-1], sizes+[1]):
            self.assertNotIn("uboot_kernel_load", parse(raw, other))
        for key, value in (("bird,boot-file-bytes", encode(sizes+[1])),
                           ("bird,boot-file-bytes", "z"*80),
                           ("bird,boot-ticks", encode(ticks[:8]+[0]+ticks[9:])),
                           ("bird,boot-ticks", encode(ticks[:9]+[500]+ticks[10:]))):
            result = parse({**raw, key: value}, sizes)
            self.assertNotIn("uboot_kernel_load", result)
            self.assertEqual(result["uboot_file0_to_file1"], 470)

    def test_rejects_partial_and_backwards_tick_records(self):
        parse = BENCH["parse_uboot_ticks"]
        valid = "".join(f"{value:016x}" for value in [24000000, *range(1, 14)])
        for bad in (None, valid[:-1], valid + "0", valid[:-1] + "x", "0" * 16 + valid[16:],
                    valid[:-16] + f"{1:016x}"):
            self.assertEqual(parse({"bird,boot-ticks": bad}), {})
        self.assertEqual(parse({}), {})


class BootReferenceTests(unittest.TestCase):
    def setUp(self):
        self.rows = []
        for i in range(5):
            identity = dict(boot_id=str(i), release_id="test", kernel_release="7",
                            manifest_sha256="c" * 64)
            clock = dict(identity, counter_minus_boottime_min_ns=1700000000,
                         counter_minus_boottime_max_ns=1700000100)
            self.rows.append(dict(identity, kind="boot", valid=True, systemd_state="running",
                                  failed_units=[], failed_autostart_steps=[], boot_clock=clock,
                                  metrics=dict.fromkeys(BENCH["BOOT_GATES"], 200)))

    def test_jump_splits_at_handoff_and_counts_each_read_once(self):
        report = runpy.run_path(str(ROOT / "kernel/uboot-fast/jump/report.py"))["boot"]
        def words(*xs):
            return struct.pack(f">{len(xs)}Q", *xs).hex()
        def ticks(*xs):
            return words(*(x * 24000 for x in xs))
        # 200 ms from entry to handoff. Linux's next 50 ms and the 20 ms
        # of decode overlapping the kernel read must stay out of the sum.
        raw = {"bird,boot-ticks": words(24000000) + ticks(
            100, 110, 120, 145, 170, 240, 260, 270, 0, 275, 280, 282, 290)}
        row = dict(self.rows[0], uboot_ticks=raw,
                   boot_clock={"counter_minus_boottime_min_ns": 350000000})
        jump = ticks(295, 300)
        stream = words(0, 2, 3, 1, 20*24000, 4*24000, 8192, 8200, 9000, 0, 0)
        details = (ticks(130, 132, 277)
                   + ticks(147, 3) + words(512, 1)
                   + ticks(175, 60) + words(9216, 2)
                   + ticks(241, 15) + words(4096, 1)
                   + ticks(261, 5) + words(512, 1))
        raw["bird,boot-detail"] = details
        m = report(row, jump, stream)
        self.assertEqual([m[k] for k in ("  before_getfile", "  selector_reads", "  getfile_other")],
                         [2, 3, 20])
        self.assertEqual(m["ENTRY→HANDOFF"], 200)
        self.assertEqual(m["  four_file_reads"], 83)
        self.assertEqual(m["  outside_reads"], 117)
        self.assertEqual(m["handoff→linux"], 50)
        self.assertEqual(m["ENTRY→LINUX"], 250)
        self.assertEqual(m["stream_dma_ms"], 20)
        self.assertNotIn("  r_dm", m)
        raw["bird,boot-detail"] += ticks(*range(101, 109), *range(121, 127), 133, 134)
        self.assertEqual(report(row, jump)["  r_dm"], 1)
        for missing in (None, ticks(295), ticks(291, 290), ticks(285, 300), ticks(295, 360)):
            incomplete = report(row, missing)
            self.assertNotIn("ENTRY→HANDOFF", incomplete)
            self.assertNotIn("  outside_reads", incomplete)
            self.assertEqual(incomplete["ENTRY→LINUX"], 250)
        for damaged in (None, details[:-16], details.replace(ticks(175, 60), ticks(175, 66)),
                        details[:-48] + words(0, 0, 0)):
            raw["bird,boot-detail"] = damaged
            incomplete = report(row, jump)
            self.assertNotIn("  outside_reads", incomplete)
            self.assertEqual(incomplete["ENTRY→HANDOFF"], 200)

    def test_sd_timeline_keeps_late_linux_io_with_its_own_untraced_control(self):
        reports = runpy.run_path(str(ROOT / "kernel/uboot-fast/jump/sd-report.py"))["reports"]
        def words(*xs):
            return struct.pack(f">{len(xs)}Q", *xs).hex()

        points = [100, 110, 120, 145, 170, 240, 260, 270, 0, 275, 280, 282, 290]
        detail = [130*24000, 132*24000, 277*24000]
        for t, ms, n, calls in ((147, 3, 512, 1), (175, 60, 9216, 2),
                                (241, 15, 4096, 1), (261, 5, 512, 1)):
            detail.extend([t*24000, ms*24000, n, calls])
        raw = {"bird,boot-ticks": words(24000000, *(t*24000 for t in points)),
               "bird,boot-file-bytes": words(310, 8150, 4001, 480, 0),
               "bird,boot-detail": words(*detail)}
        a, b = self.rows[:2]
        a.update(uboot_ticks=raw, sysboot_sizes=[310, 7777, 4780, 480],
                 sd_milestones_us=[1000, 2000, 4800],
                 init_steps_ms=dict(disk_check=123, storage_loop_to_ext4=243),
                 tf1_io=dict(uptime_ms=42950, p2=dict(read_ms=9834)))
        b["metrics"]["storage_ready"] = 640
        trials = [dict(boot_id=r["boot_id"], label="arm") for r in (a, b)]
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            (base / "arm").mkdir()
            (base / "trials.jsonl").write_text("".join(json.dumps(t) + "\n" for t in trials))
            def collect(*rows, timeline=True):
                (base / "arm/boot.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
                return list(reports(base, [], include_timeline=timeline))
            self.assertEqual(collect(b, a, timeline=False), [])
            first, second = collect(b, a)
            self.assertIsNone(first["reads"])
            self.assertEqual(first["card_to_partitions_us"], 2800)
            self.assertEqual(first["linux_steps_ms"], {"storage_loop_to_ext4": 243})
            self.assertEqual(first["cumulative_tf1"], a["tf1_io"])
            self.assertEqual(first["file_reads"]["kernel"],
                             dict(file_bytes=8150, ms=60, sectors=18, commands=2,
                                  from_selector_ms=28, call_ms=65))
            self.assertEqual(first["sd_milestones_us"], [1000, 2000, 4800])
            self.assertNotIn("card_to_disk_us", first)
            split = collect(dict(a, sd_disk_us=2750), b)[0]
            self.assertEqual((split["card_to_disk_us"], split["disk_to_partitions_us"]), (750, 2050))
            with self.assertRaisesRegex(ValueError, "disk announcement"):
                collect(dict(a, sd_disk_us=1999), b)
            self.assertNotIn("linux_origin_from_selector_ms", first)
            a.update(release_id="volume", kernel_release="7", manifest_sha256="e" * 64)
            clock = dict(boot_id=a["boot_id"], release_id="volume", kernel_release="7",
                         manifest_sha256="e" * 64, cntfrq_hz=24000000,
                         counter_minus_boottime_min_ns=350000000, counter_minus_boottime_max_ns=350010000)
            a["boot_clock"] = clock
            self.assertEqual(collect(a, b)[0]["linux_origin_from_selector_ms"], [203, 203.01])
            for bad in (dict(boot_id="other"), dict(manifest_sha256="c" * 64),
                        dict(cntfrq_hz=12000000), dict(counter_minus_boottime_max_ns=352000000),
                        dict(counter_minus_boottime_min_ns=268000000, counter_minus_boottime_max_ns=268001000)):
                with self.assertRaises(ValueError):
                    collect(dict(a, boot_clock=dict(clock, **bad)), b)
            self.assertEqual(second["ready_ms"]["storage_ready"], 640)
            self.assertIsNone(second["cumulative_tf1"])
            self.assertNotIn("file_reads", second)
            detail[8] = 66*24000  # Earlier reads spilled outside the kernel interval.
            raw["bird,boot-detail"] = words(*detail)
            self.assertNotIn("file_reads", collect(a, b)[0])
            with self.assertRaisesRegex(ValueError, "no matching sample"):
                collect(a)
            a["sd_milestones_us"] = [1000, 2000, 1900]
            with self.assertRaisesRegex(ValueError, "SD milestones"):
                collect(a, b)

    def test_jump_archive_comparison_uses_loaded_lengths_and_complete_pairs(self):
        compare = runpy.run_path(str(ROOT / "kernel/uboot-fast/jump/report.py"))["archive_pairs"]
        def words(*xs):
            return struct.pack(f">{len(xs)}Q", *xs).hex()
        trials = []
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            def write():
                for arm in ("ctrl", "new"):
                    path = base / arm
                    path.mkdir(exist_ok=True)
                    (path / "boot.jsonl").write_text("".join(
                        json.dumps(r) + "\n" for r, t in zip(self.rows, trials) if t["label"] == arm))
                (base / "trials.jsonl").write_text("".join(json.dumps(t) + "\n" for t in trials))
                return compare(base, ["ctrl:new"])

            for i, arm in enumerate(("ctrl", "new", "new", "ctrl")):
                r = self.rows[i]
                r["sysboot_sizes"] = [310, 10209151, 445154, 49090]  # Installed BIRD.
                r["boot_clock"]["cntfrq_hz"] = 24000000
                size = 4096 if arm == "ctrl" else 2048
                finish = 1150 if arm == "ctrl" else 1120
                points = [300, 400, 450, 510, 540, 1090, finish, 1168, 0, 1170, 1400, 1410, 1600]
                detail = [460*24000, 480*24000, 1200*24000]
                for start, ms, n in ((511, 20, 512), (550, 450, 8192), (1092, 25, size), (1155, 5, 512)):
                    detail.extend([start*24000, ms*24000, n, 1])
                r["uboot_ticks"] = {"bird,boot-ticks": words(24000000, *(x*24000 for x in points)),
                                    "bird,boot-file-bytes": words(299, 8192, size, 512, 0),
                                    "bird,boot-detail": words(*detail)}
                r["metrics"]["usable"] = 210 if arm == "ctrl" else 180
                trials.append(dict(label=arm, boot_id=str(i), previous=str(i-1), safe="0000000000000001",
                                   safe_word="0x0", kernel_phys="40200000-40f8ffff",
                                   cpu=struct.pack(">4I", 0, 168, 188, 0xb2003a00).hex(),
                                   stream=words(0, 2, 1, 0, 12, 0, 8192, 8192, 16384),
                                   jump=words(1610*24000, 1611*24000)))
            sizes, pairs = write()
            self.assertEqual(sizes, [4096, 2048])
            self.assertEqual([first for _, first, _ in pairs], [0, 1])
            for _, _, pair in pairs:
                for metric in ("archive", "entry_to_usable"):
                    self.assertAlmostEqual(pair[0][metric] - pair[1][metric], 30)
            for obj, key, invalid in (
                (trials[1], "boot_id", "0"), (trials[1], "previous", "4"),
                (trials[2], "safe", "0000000100000001"), (trials[1], "kernel_phys", "other"),
                (trials[0], "stream", words(0, 1, 0, 0, 0, 0, 0, 8192, 16384)),
                (self.rows[2], "valid", False), (self.rows[0]["boot_clock"], "boot_id", "other"),
                (self.rows[1]["uboot_ticks"], "bird,boot-file-bytes", words(299, 8192, 4096, 512, 0)),
            ):
                with self.subTest(key=key), patch.dict(obj, {key: invalid}), self.assertRaises(ValueError):
                    write()
            trials.pop()
            with self.assertRaises(ValueError):
                write()

    def test_stage_budget_closes_per_boot_and_rejects_mixed_ticks(self):
        def encode(xs):
            return "".join(f"{n:016x}" for n in xs)
        for i, r in enumerate(self.rows):
            r["sysboot_sizes"] = [300, 10209151, 445154, 49090]
            r["boot_clock"]["cntfrq_hz"] = 24_000_000
            points = [400, 500, 550, 610, 640, 1130+i, 1160, 1168, 0, 1170, 1400, 1410, 1600]
            r["uboot_ticks"] = {"bird,boot-ticks": encode([24000000]+[x*24000 for x in points]),
                                "bird,boot-file-bytes": encode(r["sysboot_sizes"]+[0])}
        report = BENCH["stage_report"]
        with redirect_stdout(io.StringIO()):
            for i, budget in enumerate(report(self.rows)):
                self.assertAlmostEqual(sum(budget.values()), 1700.00005)
                self.assertEqual(budget["kernel"], 490+i)
                self.assertEqual(budget["booti_decode"], 230)
        for r in self.rows:
            r["uboot_ticks"]["bird,spl-ticks"] = encode([n*24000 for n in (15, 32, 60, 75, 223, 231)])
        with redirect_stdout(io.StringIO()) as output:
            for budget in report(self.rows):
                self.assertAlmostEqual(sum(budget.values()), 1700.00005)
        self.assertIn("spl_jump_to_init_f", output.getvalue())
        self.rows[-1]["uboot_ticks"].pop("bird,spl-ticks")
        with redirect_stdout(io.StringIO()) as output:
            report(self.rows)
        self.assertNotIn("spl_jump_to_init_f", output.getvalue())
        row = self.rows[-1]
        for attr, value in (("uboot_ticks", None), ("sysboot_sizes", [1]*4),
                            ("boot_clock", dict(row["boot_clock"], cntfrq_hz=1000)),
                            ("boot_clock", dict(row["boot_clock"], counter_minus_boottime_min_ns=1,
                                               counter_minus_boottime_max_ns=2))):
            with self.assertRaises(ValueError):
                report(self.rows[:-1]+[dict(row, **{attr: value})])

    def test_stage_limits_use_the_same_boot_and_exclude_selector(self):
        def cells(xs):
            return "".join(f"{n:016x}" for n in xs)
        for i, r in enumerate(self.rows):
            r["sysboot_sizes"] = [318, 10209151, 445154, 49090]
            r["boot_clock"]["cntfrq_hz"] = 24000000
            points = [300, 400, 450, 510, 540, 1090, 1150, 1168, 0, 1170, 1400, 1410, 1600]
            # 450 ms kernel, 25 ms initramfs and 5 ms DTB. One boot has
            # a faster read but a shorter decode than the other four.
            detail = [460*24000, 480*24000, (1200 + (100 if i == 2 else 0))*24000]
            for start, ms, size in ((511, 20, 512), (550, 440 if i == 2 else 450, 10209280),
                                    (1092, 25, 445440), (1155, 5, 49152)):
                detail.extend([start*24000, ms*24000, size, 1])
            r["uboot_ticks"] = {"bird,boot-ticks": cells([24000000]+[x*24000 for x in points]),
                                "bird,boot-file-bytes": cells(r["sysboot_sizes"]+[0]),
                                "bird,boot-detail": cells(detail)}
        report = BENCH["stage_report"]
        out = io.StringIO()
        with redirect_stdout(out):
            report(self.rows)
        self.assertRegex(out.getvalue(), r"payload_mmc +480.000 ")
        self.assertRegex(out.getvalue(), r"overlap_ceiling +200.000 \[100.000, 200.000\]")
        self.assertRegex(out.getvalue(), r"aux_overlap_ceiling +30.000 ")
        self.assertRegex(out.getvalue(), r"gap_to_25_MB_s +51.845 ")
        more = cells([i*24000 for i in (*range(310, 390, 10), *range(451, 457), 485, 500)])
        self.rows[-1]["uboot_ticks"]["bird,boot-detail"] += more
        with self.assertRaisesRegex(ValueError, "mixed detail"):
            report(self.rows)
        self.rows[-1]["uboot_ticks"].pop("bird,boot-detail")
        with self.assertRaisesRegex(ValueError, "mixed detail"):
            report(self.rows)

    def test_nested_mmc_intervals(self):
        parse = BENCH["parse_uboot_detail"]
        stages = dict(uboot_init_r=10, uboot_main_loop=60, uboot_booti=340,
                      uboot_decompressed=390, uboot_file0=120, uboot_file1=230,
                      uboot_file2=300, uboot_file3=339)
        cells = [24000*x for x in (12, 51, 341)]
        for ms in (100, 122, 270, 312):
            cells.extend((ms*24000, 10*24000, 1024, 2))
        def read(xs):
            return parse({"bird,boot-detail": "".join(f"{x:016x}" for x in xs)}, stages)
        self.assertEqual(read(cells)["image_decomp"], 49)
        self.assertEqual(read(cells)["kernel_mmc"], 10)
        self.assertEqual(read(cells)["initr_mmc"], 39)
        self.assertEqual(parse({}, stages), {})
        stages.update(uboot_init_f=0, uboot_init_f_done=9)
        extended = cells + [x*24000 for x in range(1, 9)] + [10*24000+i for i in range(6)]
        extended.extend([53*24000, 58*24000])
        init = read(extended)
        self.assertEqual(init["f_dm"], 1)
        self.assertEqual(init["r_finish"], 2)
        self.assertEqual(sum(v for k, v in init.items() if k.startswith("f_")), 9)
        self.assertAlmostEqual(sum(v for k, v in init.items() if k.startswith("r_"))+init["initr_mmc"], 50)
        for i, ms in ((2, 1), (7, 10), (13, 13), (14, 50), (15, 61)):
            with self.assertRaisesRegex(ValueError, "init boundary"):
                read(extended[:19+i]+[ms*24000]+extended[20+i:])
        for index, wrong in ((0, 0), (2, 391*24000), (3, 50*24000), (4, 21*24000),
                             (5, 1023), (6, 3), (7, 119*24000)):
            with self.assertRaises(ValueError):
                read(cells[:index]+[wrong]+cells[index+1:])
        with self.assertRaises(ValueError):
            read(cells[:-1])

    def test_peak_context_preserves_boot_and_works_with_older_rows(self):
        reference = dict(profile="test", conditions="test", **BENCH["boot_stats"](self.rows))
        self.rows[1]["metrics"].update(usable=260, init_disk_check=90)
        self.rows[2]["metrics"].update(storage_ready=880, init_disk_check=610)
        counters = dict(reads=1, read_sectors=2, read_ms=3, writes=4, write_sectors=5, write_ms=6)
        self.rows[2]["tf1_io"] = dict(uptime_ms=15120, p1=counters, p2=counters)
        out = io.StringIO()
        with redirect_stdout(out):
            BENCH["compare_boots"](self.rows, reference)
        menu, storage = out.getvalue().split("Peak ")[1:]
        self.assertIn("counter_to_usable boot 1", menu)
        self.assertIn("init_disk_check=90.00", menu)
        self.assertNotIn("TF1 cumulative", menu)
        self.assertIn("storage_ready boot 2", storage)
        self.assertIn("init_disk_check=610.00", storage)
        self.assertIn("TF1 cumulative at 15120 ms", storage)
        self.assertIn("p1 read 1/2/3 write 4/5/6", storage)
        self.assertNotIn("disk read", storage)
        self.rows[2]["tf1_io"]["disk"] = dict(counters, reads=3, read_sectors=12)
        self.rows[2]["metrics"]["usable"] = 280
        out = io.StringIO()
        with redirect_stdout(out):
            BENCH["compare_boots"](self.rows, reference)
        self.assertIn("disk read 3/12/3 write 4/5/6", out.getvalue())
        self.assertEqual(out.getvalue().count("Peak "), 1)
        self.assertIn("Peak counter_to_usable, storage_ready boot 2", out.getvalue())

    def test_compare_split_files(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "reference.json"
            files = [Path(directory) / str(i) for i in range(5)]
            def run(*args):
                for file, row in zip(files, self.rows):
                    file.write_text(json.dumps(row))
                out = io.StringIO()
                with patch.dict(BENCH["main"].__globals__, BOOT_REFERENCE=path), redirect_stdout(out):
                    status = BENCH["main"]([*args, *map(str, files)])
                return status, out.getvalue()

            status, reference = run("baseline", "test", "--conditions", "test setup")
            self.assertEqual(status, 0)
            path.write_text(reference)
            compare = ("report", "--compare", "test")
            self.assertEqual(run(*compare)[0], 0)
            for row in self.rows:
                row["metrics"]["input_ready"] -= 3
            status, output = run(*compare)
            self.assertEqual(status, 0)
            self.assertIn("faster", output)
            self.rows[0]["metrics"]["usable"] += 1000
            status, output = run(*compare)
            self.assertEqual(status, 0)
            self.assertIn("spike", output)
            self.assertNotIn("slower", output)
            for row in self.rows:
                row["metrics"]["storage_ready"] += 10
            status, output = run(*compare)
            self.assertEqual(status, 0)
            self.assertIn("slower", output)
            self.rows[0]["failed_units"] = ["audio"]
            with redirect_stderr(io.StringIO()):
                self.assertEqual(run(*compare)[0], 1)
            self.assertEqual(path.read_text(), reference)

    def test_reject_unmatched_or_unhealthy_samples(self):
        self.assertEqual(BENCH["validate_boot_samples"](self.rows[:1])["release_id"],
                         self.rows[0]["release_id"])
        with self.assertRaises(ValueError):
            BENCH["validate_boot_samples"]([])
        with self.assertRaises(ValueError):
            BENCH["validate_boot_samples"]([dict(self.rows[0], failed_units=["audio"])])
        with self.assertRaises(ValueError):
            BENCH["validate_boot_samples"]([dict(self.rows[0], boot_clock=self.rows[1]["boot_clock"])])
        for change in (dict(manifest_sha256="other"), dict(boot_id="1"), dict(valid=False),
                       dict(failed_units=["audio"]), dict(failed_autostart_steps=None),
                       dict(boot_clock=None), dict(boot_clock=self.rows[1]["boot_clock"])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                BENCH["boot_stats"]([dict(self.rows[0], **change), *self.rows[1:]])
        with self.assertRaises(ValueError):
            BENCH["boot_stats"](self.rows[:4])

    def test_live_comparison_enables_clock(self):
        reference = json.loads(BENCH["BOOT_REFERENCE"].read_text())
        self.assertEqual(set(reference["milliseconds"]), set(BENCH["BOOT_GATES"]))

        def collect(args, selected):
            self.assertTrue(args.clock)
            self.assertEqual(selected, reference)
            return 0

        with patch.dict(BENCH["main"].__globals__, run_collection=collect):
            self.assertEqual(BENCH["main"](["boot", "-n", "5", "--compare", reference["profile"]]), 0)

    def test_profile_checked_before_collection(self):
        with patch.dict(BENCH["main"].__globals__, run_collection=self.fail), redirect_stderr(io.StringIO()):
            self.assertEqual(BENCH["main"](["boot", "-n", "5", "--compare", "wrong"]), 1)


if __name__ == "__main__":
    unittest.main()
