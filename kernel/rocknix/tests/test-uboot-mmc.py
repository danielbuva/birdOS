#!/usr/bin/env python3
"""Compile the proper card loops and single-retry policy with scripted MMIO."""
from pathlib import Path
import argparse
import hashlib
import os
import re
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


def run(mmc, ref, extra):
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
                    *extra, str(FAST / "check/mmc-replay.c"), "-o", str(binary)], check=True)
    subprocess.run([binary], check=True, timeout=10)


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
    for ref in (True, False):
        with tempfile.TemporaryDirectory() as tmp:
            if not ref:
                inputs.append(PATCHES / "mmc-bounds.patch")
            mmc = sources(Path(tmp), args.archive, inputs)
            run(mmc, ref, ["-fsanitize=address"] if args.sanitize else [])


if __name__ == "__main__":
    main()
