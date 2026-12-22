"""Addresses, frame bounds and RAM map checks shared by the offline loader tools."""
from importlib import import_module
from pathlib import Path
import sys

one = import_module("build-one-copy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rocknix"))
fit = import_module("verify-uboot-status-led-build")
SLOT = 40960  # The SPL's length. The FIT follows it.
STAGING = 0x44000000
WINDOW = STAGING - one.LINUX_LOAD


def check_map(env, ram_mib, *, dtb, initrd, selector, reserved=()):
    """Conservative peak windows for the pinned TF1 path, end exclusive.

    Keep both work buffers disjoint for either direction. Budget the larger
    of compressed input, expanded bytes and the ARM64 reservation. SPL's
    relocated stack and BSS are dead by the time extlinux loads files.
    """
    if ram_mib not in (512, 1024, 2048):
        raise ValueError("unsupported RAM map")
    if {env["kernel_addr_r"], env["kernel_comp_addr_r"]} != {one.LINUX_LOAD, STAGING}:
        raise ValueError("unexpected buffers")
    if not 0 < env["kernel_comp_size"] <= WINDOW:
        raise ValueError("compressed window overlaps adjacent buffer")
    top = 0x40000000 + (ram_mib << 20)
    # Model a 96 MiB high exclusion for the 64.125 MiB malloc pool,
    # 16 MiB stack, relocation and tables. Also covers the high Linux
    # reservations observed on 2 GiB. Smaller maps remain simulated.
    regions = [
        (0x40000000, 0x40040000, "BL31 / secmon"),
        (one.LINUX_LOAD, STAGING, "low buffer"),
        (STAGING, STAGING + WINDOW, "high buffer"),
        (0x47fff000, 0x48000000, "Linux reserved page"),
        (0x4a000000, 0x4a100000, "initial U-Boot"),
        (top - (96 << 20), top, "high exclusion"),
        *reserved,
    ]
    for name, size in (("fdt_addr_r", dtb + 0x3000), ("scriptaddr", 1 << 20),
                       ("pxefile_addr_r", selector + 1), ("fdtoverlay_addr_r", 1 << 20),
                       ("ramdisk_addr_r", initrd)):
        regions.append((env[name], env[name] + size, name))
    if min(dtb, initrd, selector) <= 0:
        raise ValueError("invalid handoff size")
    end = 0x40000000
    for start, stop, name in sorted(regions):
        if not end <= start < stop <= top:
            raise ValueError(f"overlap or out-of-RAM region at {name}")
        end = stop
    return regions
