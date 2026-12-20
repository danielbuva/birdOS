#!/usr/bin/env python3
"""Run the pinned H616 geometry and read calibration code on host arrays."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile

FAST = Path(__file__).resolve().parents[2] / "uboot-fast"
ROCKNIX = Path(os.getenv("ROCKNIX_SOURCE", Path.home() / "rocknix-distribution-20260701"))
ARCHIVE = ROCKNIX / "sources/u-boot-DDR4/u-boot-DDR4-v2026.01.tar.gz"
SHA = "03bb43c58d2343ee48dd191e0f181f0108425b179d84519add3a977071c3f654"


def section(source, start, end):
    first = source.index(start)
    return source[first:source.index(end, first)]


def prepare(archive, tmp):
    with tarfile.open(archive) as tree:
        def read(path):
            return tree.extractfile("u-boot-2026.01/arch/arm/" + path).read().decode()
        header = read("include/asm/arch-sunxi/dram_sun50i_h616.h")
        driver = read("mach-sunxi/dram_sun50i_h616.c")
        common = read("mach-sunxi/dram_dw_helpers.c")
    # The ROCKNIX correction in mctl_phy_init affects LPDDR3 only, above
    # the calibration loop. Do not build an SPL or include device accessors.
    config = (FAST / "base.config").read_text()
    definitions = []
    for key, val in re.findall(r"^(CONFIG_(?:SUNXI_DRAM_|DRAM_)\w+)=(\w+)$", config, re.M):
        definitions.append(f"#define {key} {1 if val == 'y' else val}\n")
    types = section(header, "#define TPR10_CA_BIT_DELAY", "static inline int ns_to_t")
    (tmp / "types.h").write_text("".join(definitions) + types)
    calibration = section(driver, "static bool mctl_phy_read_calibration", "static bool mctl_phy_read_training")
    preset = section(driver, "static void mctl_phy_bit_delay_compensation",
                     "static void mctl_phy_ca_bit_delay_compensation")
    steps = section(driver, "\tif (para->tpr10 & TPR10_WRITE_LEVELING)", "\nstatic bool mctl_ctrl_init")
    (tmp / "phy.h").write_text(calibration + preset + """
static bool train(const struct dram_para *para, const struct dram_config *config)
{
    int i;
""" + steps)
    # Substitute one C dereference so offsets through the maximum row
    # probe alias synthetic words. Leave address selection and saves intact.
    helpers = common[common.index("void mctl_auto_detect_rank_width"):]
    address = "*(ptr + offset / 4)"
    if helpers.count(address) != 1:
        raise ValueError("unexpected alias probe")
    helpers = helpers.replace(address, "probe_word(ptr, offset)")
    entry = driver[driver.index("static const struct dram_para para ="):]
    (tmp / "probe.h").write_text(helpers + "\n" + entry)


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
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        prepare(args.archive, tmp)
        extra = ["-fsanitize=address,undefined", "-fno-sanitize-recover=all"] if args.sanitize else []
        subprocess.run([os.getenv("CC", "cc"), "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror",
                        "-I", tmp, *extra, FAST / "check/dram-probe.c", "-o", tmp / "test"], check=True)
        subprocess.run([tmp / "test"], check=True, timeout=10)


if __name__ == "__main__":
    main()
