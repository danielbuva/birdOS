#!/usr/bin/env python3
"""Compile the proper card loops and single-retry policy with scripted MMIO."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import runpy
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


def run(mmc, ref, timed, extra):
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


def verify_trace(tmp, raw):
    report = runpy.run_path(str(FAST / "jump/sd-report.py"))
    decode = report["phases"]
    result = decode(raw)
    first, second, frame = result["reads"]
    assert result["observed_gaps"] == result["retained_gaps"] == 13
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
    # v1 kept five words per gap. The report must still read prior trials.
    split = 28 + 3 * 80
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, nargs="?", default=ARCHIVE)
    parser.add_argument("--sanitize", action="store_true")
    args = parser.parse_args()
    if not args.archive.is_file():
        print("SKIP: need pinned U-Boot v2026.01 source", args.archive)
        raise SystemExit(77)
    if hashlib.sha256(args.archive.read_bytes()).hexdigest() != SHA:
        raise SystemExit("wrong U-Boot archive")
    patches = ["stream", "stream-defer", "card-quick", "safe"]
    inputs = [FAST / "optional/0106-inline-detail.patch"]
    inputs.extend(PATCHES / (p + ".patch") for p in patches)
    for patch in (None, "mmc-bounds", "sd-phases"):
        with tempfile.TemporaryDirectory() as tmp:
            if patch:
                inputs.append(PATCHES / (patch + ".patch"))
            mmc = sources(Path(tmp), args.archive, inputs)
            run(mmc, patch is None, patch == "sd-phases",
                ["-fsanitize=address"] if args.sanitize else [])


if __name__ == "__main__":
    main()
