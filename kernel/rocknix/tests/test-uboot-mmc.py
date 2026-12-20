#!/usr/bin/env python3
"""Compile the proper card loops and single-retry policy with scripted MMIO."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import runpy
import shutil
import struct
import subprocess
import tarfile
import tempfile

FAST = Path(__file__).resolve().parents[2] / "uboot-fast"
PATCHES = FAST / "jump/patches"
ROCKNIX = Path(os.getenv("ROCKNIX_SOURCE", Path.home() / "rocknix-distribution-20260701"))
ARCHIVE = ROCKNIX / "sources/u-boot-DDR4/u-boot-DDR4-v2026.01.tar.gz"
SHA = "03bb43c58d2343ee48dd191e0f181f0108425b179d84519add3a977071c3f654"


def sources(root, archive, patches):
    mmc = root / "drivers/mmc"
    mmc.mkdir(parents=True)
    with tarfile.open(archive) as tree:
        for name in ["sunxi_mmc.h", "sunxi_mmc.c", "mmc.c"]:
            source = tree.extractfile("u-boot-2026.01/drivers/mmc/" + name)
            (mmc / name).write_bytes(source.read())
    for patch in patches:
        data = patch.read_text()
        hunks = [part for part in re.split(r"(?=^diff --git |^--- )", data, flags=re.M)
                 if part.startswith("--- a/drivers/mmc/")]
        if not hunks:
            raise SystemExit(f"missing MMC hunks in {patch}")
        subprocess.run(["patch", "-s", "-p1", "--fuzz=0"], input="".join(hunks),
                       cwd=root, text=True, check=True)
    return mmc


def section(source, begin, end):
    start = source.index(begin)
    return source[start:source.index(end, start)]


def headers(mmc):
    header = (mmc / "sunxi_mmc.h").read_text().replace("#include <linux/types.h>", "")
    driver = (mmc / "sunxi_mmc.c").read_text()
    core = (mmc / "mmc.c").read_text()
    # Includes helpers between the clock setter and clock update.
    clocks = section(driver, "static int mmc_set_mod_clk(", "static int mmc_config_clock(")
    loops = clocks.split("\n}\n", 1)[1]
    loops += section(driver, "#if !defined(CONFIG_XPL_BUILD)\n#include <cpu_func.h>",
                     "/* non-DM code")
    read = section(core, "static int mmc_read_blocks(", "#if !CONFIG_IS_ENABLED(DM_MMC)")
    read += section(core, "#if CONFIG_IS_ENABLED(BLK)\nulong mmc_bread(",
                    "#if defined(CONFIG_ARCH_SUNXI) && !defined(CONFIG_XPL_BUILD)\n/*")
    (mmc / "registers.h").write_text(header)
    (mmc / "driver.h").write_text(re.sub(r"^#include .*", "", loops, flags=re.M))
    (mmc / "read.h").write_text(read)


def guest_options(mmc):
    return ["-DREPLAY_CARD=1", "-I", str(mmc), "-Wno-unused-but-set-variable",
            "-Wno-sign-compare", "-Wno-constant-conversion"]


def run(mmc, ref, timed, extra):
    headers(mmc)
    binary = mmc / "test"
    subprocess.run([os.getenv("CC", "cc"), "-std=gnu11", "-O2", "-Wall", "-Wextra",
                    "-Wno-unused-parameter", "-Wno-unused-but-set-variable", "-Wno-overflow",
                    "-Wno-sign-compare", f"-DREFERENCE={int(ref)}", "-I", str(mmc),
                    f"-DTRACE_PHASES={int(timed)}", *extra,
                    str(FAST / "check/mmc-replay.c"), "-o", str(binary)], check=True)
    trace = mmc / "sd.bin"
    subprocess.run([binary, trace] if timed else [binary], check=True, timeout=10)
    if timed:
        verify_trace(mmc, trace.read_bytes())
    if not ref and shutil.which("clang"):
        # Also check the freestanding bindings where no system guest or
        # linked payload is available for a complete boot.
        subprocess.run(["clang", "--target=aarch64-none-elf", "-ffreestanding", "-ffixed-x18",
                        "-Wall", "-Werror", "-fsyntax-only", f"-DTRACE_PHASES={2 if timed else 0}",
                        *guest_options(mmc), str(FAST / "check/stream.c")], check=True)


def verify_trace(tmp, raw):
    report = runpy.run_path(str(FAST / "jump/sd-report.py"))
    decode = report["phases"]
    result = decode(raw)
    first, second, frame = result["reads"]
    assert result["observed_gaps"] == result["retained_gaps"] == 13
    assert result["omitted_reads"] == result["omitted_gaps_in_recorded_reads"] == 0
    assert frame["tail_us"] == frame["end_us"] - frame["last_us"]
    assert first["gap_us"] == 245000 and first["gap_cpu_us"] == 4000
    assert first["gap_outside_callback_us"] == 241000
    assert first["long_gaps"][0]["after_blocks"] == 256
    sample = first["long_gaps"][0]["sample"]
    assert result["version"] == 2 and sample["fifo_level"] == 16
    assert sample["dma_request"] and sample["data_active"] and not sample["fifo_empty"]
    assert not sample["fifo_full"] and sample["cmd_state"] == 0
    assert second["method"] == "dma" and not second["safe"] and not second["error"]
    assert [g["after_blocks"] for g in second["long_gaps"]] == [0, 3072, 7168]
    assert second["between_us"] < 1000
    assert all(g["sample"] is None for g in second["long_gaps"])
    assert (frame["lba"], frame["blocks"]) == (38728, 19939)
    assert frame["cpu_us"] == 3 * 12866 and abs(frame["done_minus_last_us"]) <= 1000
    waits, bursts = [], []
    for gap in frame["long_gaps"]:
        assert gap["outside_callback_us"] == gap["stop_us"] - gap["start_us"] - gap["cpu_us"]
        if gap["outside_callback_us"] >= result["threshold_us"]:
            assert gap["sample"]["fifo_empty"]
            waits.append(gap["after_blocks"])
        else:
            assert gap["sample"] is None and gap["cpu_us"] == 12866
            bursts.append(gap["after_blocks"])
    assert waits == [0, 2176, 6272, 10368, 14464, 18560]
    assert bursts == [5120, 9984, 14208]
    split = 28 + 3 * 80
    # 63 commands with one gap and one with three. Only the first
    # 64 gaps fit. The last 38 commands do not contribute to the count.
    rows = bytearray(raw[28:108] * 63 + raw[108:188])
    gaps = bytearray(raw[split:split+28] * 63 + raw[split+28:split+56])
    for i in range(64):
        struct.pack_into(">I", rows, 80*i + 12, i*1000000)
        struct.pack_into(">I", gaps, 28*i, i)
    partial = decode(struct.pack(">7I", 2, 20, 102, 64, 10000, 66, 64) + rows + gaps)
    assert partial["omitted_reads"] == 38 and partial["omitted_gaps_in_recorded_reads"] == 2
    assert len(partial["reads"][-1]["long_gaps"]) == 1
    # A timeout before any FIFO data never closes a progress gap.
    none = report["NONE"]
    error = struct.pack(">20I", 0, 1, 8, 0, 4, 5, none, none, none,
                        *([none] * 5), 0, 2001004, 0, 0, 4, 4)
    failed, = decode(struct.pack(">7I", 2, 20, 1, 1, 10000, 0, 0) + error)["reads"]
    assert failed["error"] and failed["tail_us"] == 2001000 and not failed["long_gaps"]
    # No command was issued on an early controller failure.
    error = error[:16] + struct.pack(">II", none, none) + error[24:]
    failed, = decode(struct.pack(">7I", 2, 20, 1, 1, 10000, 0, 0) + error)["reads"]
    assert failed["tail_us"] is None
    # v1 kept five words per gap. The report must still read prior trials.
    v1 = struct.pack(">I", 1) + raw[4:split]
    v1 += b"".join(raw[i:i+20] for i in range(split, len(raw), 28))
    old = decode(v1)
    assert old["version"] == 1 and old["reads"][0]["long_gaps"][0]["sample"] is None
    assert old["reads"][1] == second and old["reads"][0]["gap_us"] == first["gap_us"]
    # The second request had no polling sample. Put a nonzero status
    # into its last gap without supplying a sample time.
    no_sample = split + 4 * 28
    bad_status = raw[:no_sample-4] + struct.pack(">I", 1) + raw[no_sample:]
    for bad in (raw[:-4], bytes(4) + raw[4:], raw[:-20] + b"\xff" * 20,
                raw[:-8] + bytes(8), bad_status):
        try:
            decode(bad)
        except ValueError:
            continue
        raise AssertionError("inconsistent SD trace")
    # Join by boot ID even if samples arrive in reverse order.
    (tmp / "arm").mkdir()
    old = struct.pack(">3Q", 6 << 40 | 32800, 24000, 36000).hex()
    trials = [dict(boot_id="a", label="arm", sd=raw.hex()),
              dict(boot_id="b", label="arm", cmds=old)]
    samples = [dict(boot_id="b", valid=True, uboot_ticks={"bird,boot-ticks": struct.pack(">Q", 24000000).hex()}),
               dict(boot_id="a", valid=True, sd_milestones_us=[1000, 2000, 35000])]
    for path, rows in (("trials.jsonl", trials), ("arm/boot.jsonl", samples)):
        (tmp / path).write_text("".join(json.dumps(row) + "\n" for row in rows))
    timed, legacy = report["reports"](tmp, ["arm"])
    assert timed["card_to_partitions_us"] == 33000 and timed["reads"] == result["reads"]
    assert legacy["reads"] == [dict(lba=32800, blocks=6, begin_us=1000, end_us=500)]
    assert legacy["omitted_reads"] == 0
    assert report["commands"](bytes.fromhex(old) * 128, 24000000)["omitted_reads"] is None
    report["annotate_windows"](timed, 4096)
    assert timed["windows_in_recorded_reads"] == 10
    gaps = timed["reads"][1]["long_gaps"]
    assert [g["interior_boundaries"] for g in gaps] == [0, 1, 1]
    assert gaps[-1]["descriptor_lbas"] == [8192, 8319]
    # A region boundary five sectors after issue shares the first descriptor.
    row = dict(method="dma", lba=4091, blocks=150, long_gaps=[dict(after_blocks=0), dict(after_blocks=128)])
    report["annotate_windows"](dict(reads=[row]), 4096)
    assert row["windows"] == 2 and row["long_gaps"][0]["interior_boundaries"] == 1
    assert row["long_gaps"][1]["descriptor_lbas"] == [4219, 4240]
    verify_file_times(report)


def verify_file_times(report):
    # Five commands. The first crosses the phase timer's 32-bit wrap.
    # The kernel has two reads, with a 30 ms delay inside the MMC counters
    # but after the instrumented commands, as with a delayed stop.
    def fixture(base):
        def at(us):
            return (base + us) * 24
        def words(xs):
            return struct.pack(f">{len(xs)}Q", *xs).hex()
        points = [10, 20, 30, 40, 1000, 40000, 41000, 42000, 0, 43000, 44000, 45000, 46000]
        cells = [at(32), at(36), at(43100)]
        for start, elapsed, size, n in ((50, 201, 512, 1), (1100, 33000, 1536, 2),
                                        (40010, 401, 1024, 1), (41010, 401, 512, 1)):
            cells.extend([at(start), elapsed * 24, size, n])
        raw = {"bird,boot-ticks": words([24000000, *(at(p) if p else 0 for p in points)]),
               "bird,boot-detail": words(cells)}
        rows = [(1, 300, 200), (1, 1150, 1000), (2, 2400, 2000),
                (2, 40300, 400), (1, 41500, 400)]
        cmd = b"".join(struct.pack(">3Q", n << 40, at(start), at(start + length))
                       for n, start, length in rows)
        old = report["commands"](cmd, 24000000)
        reads = [dict(blocks=n, begin_us=(base + start) & 0xffffffff, end_us=length)
                 for n, start, length in rows]
        return raw, old, dict(source="sd-phases", reads=reads, total=5)

    times = report["file_times"]
    raw, old, new = fixture((1 << 32) - 400)
    result = times(old, raw)
    assert times(new, raw) == result
    assert result["selector"]["before_first_us"] == 250
    assert result["kernel"] == dict(first_read=1, reads=2, before_first_us=50, read_us=33000,
                                    commands_us=3000, read_outside_commands_us=30000)
    assert result["dtb"]["first_read"] == 4
    def rejected(result, sample=raw):
        try:
            times(result, sample)
        except ValueError:
            return
        raise AssertionError("ambiguous per-file attribution")
    rejected(dict(new, total=6))
    rejected(dict(old, total=None))
    rejected(new, {"bird,boot-ticks": raw["bird,boot-ticks"]})
    for edit in (dict(error=True), dict(recovered=True), dict(end_us=None), dict(blocks=2),
                 dict(begin_us=600), dict(begin_us=0xffffffff - 365), dict(end_us=203)):
        reads = new["reads"]
        rejected(dict(new, reads=[dict(reads[0], **edit), *reads[1:]]))
    rejected(dict(new, reads=[new["reads"][i] for i in (0, 2, 1, 3, 4)]))
    # A wrap in the 64-bit multiply before division is different from
    # truncating the converted time. Do not try to bridge the discontinuity.
    raw, old, new = fixture((1 << 64) // 24000000 - 400)
    rejected(new, raw)
    assert times(old, raw)["kernel"] == result["kernel"]


def prepare(root, archive, patch):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA:
        raise SystemExit("wrong U-Boot archive")
    patches = ["stream", "stream-defer", "card-quick", "safe"]
    patches.extend({None: [], "mmc-bounds": ["mmc-bounds"],
                    "sd-phases": ["mmc-bounds", "sd-phases"]}[patch])
    inputs = [FAST / "optional/0106-inline-detail.patch"]
    inputs.extend(PATCHES / (p + ".patch") for p in patches)
    return sources(root, archive, inputs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, nargs="?", default=ARCHIVE)
    parser.add_argument("--sanitize", action="store_true")
    args = parser.parse_args()
    if shutil.which("clang") and shutil.which("ld.lld"):
        # The exact SPL is a local build input. Check its diskless guest
        # still links even on hosts that lack the one-copy control.
        spl = runpy.run_path(str(FAST / "check/spl-read.py"))
        with tempfile.TemporaryDirectory() as tmp:
            spl["build"](Path(tmp))
            if shutil.which("qemu-system-aarch64"):
                for name in ("stage12-uboot-one-copy/bird-uboot-one-copy.bin",
                             "boot-candidate-64155294/loader.bin",
                             "boot-candidate-7b370b2a/loader.bin"):
                    image = FAST.parent / "work" / name
                    if image.is_file():
                        spl["check"](Path(tmp), image)
    if not args.archive.is_file():
        print("SKIP: need pinned U-Boot v2026.01 source", args.archive)
        raise SystemExit(77)
    for patch in (None, "mmc-bounds", "sd-phases"):
        with tempfile.TemporaryDirectory() as tmp:
            mmc = prepare(Path(tmp), args.archive, patch)
            run(mmc, patch is None, patch == "sd-phases",
                ["-fsanitize=address"] if args.sanitize else [])


if __name__ == "__main__":
    main()
