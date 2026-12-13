"""Assemble the opt-in quiet set from the hash-checked one-copy build."""

from importlib import import_module
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rocknix"))
fit = import_module("verify-uboot-status-led-build")
dram = import_module("bird-dram-cache")


CONTROL_SHA = "dd89f16c12128e3e2feed83271cbb4fdc02e8ca377c659ce3947ffb5ea0ea81e"
QUIET_SPL_SHA = "7d48752a1b37d34195216be1d786ab794f51f4b486279e94f8931eb9a9e8c62f"
QUIET_BL31_SHA = "6724a80db14c554814c2fe394432985ade0b4329d211506c8caec288aa92d1ca"
LIVE_SPL_SHA = "c6d88d03120721a852c27d7754458cd4e35ca7f2d51c7aa88e8904a50747426d"


def assemble(base, quiet, bl31, low, *, live_spl=None):
    control_sha = CONTROL_SHA
    if live_spl is not None:
        from headroom import CONTROL
        control_sha = CONTROL
    if fit.sha256(base) != control_sha:
        raise ValueError("control image differs from screened build")
    control = base[:dram.SPL_SLOT]
    # sunxi derives the MMC sector from the eGON length, even with file padding.
    if len(quiet) != len(control) or quiet[16:20] != control[16:20] or quiet == control:
        raise ValueError("invalid or unchanged quiet SPL")

    if live_spl is None:
        # Require a single correctly aligned, empty record on the cache build.
        spl_only = dram.assemble(base, control, quiet)
    else:
        if live_spl != control or not dram.egon_valid(quiet) or dram.find_record(quiet) is not None:
            raise ValueError("invalid live-probe SPL")
        spl_only = quiet + base[dram.SPL_SLOT:]
    if fit.sha256(quiet) != (LIVE_SPL_SHA if live_spl is not None else QUIET_SPL_SHA):
        raise ValueError("unexpected quiet SPL rebuild")
    original = base[dram.SPL_SLOT:]
    nodes = fit.parse_fit(original)
    uboot = nodes["/images/uboot"]["data"]
    dtb = nodes["/images/fdt-1"]["data"]
    fit.verify_fit(original, uboot, bl31, dtb)
    if original.count(bl31) != 1 or len(low) != len(bl31) or fit.sha256(low) != QUIET_BL31_SHA:
        raise ValueError("ambiguous, resized or unexpected BL31")
    # Inline data with no hash or signature nodes. Preserve every FIT offset.
    modified = original.replace(bl31, low)
    fit.verify_fit(modified, uboot, low, dtb)
    return {"spl": spl_only, "bl31": control + modified, "both": quiet + modified}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("live_control", type=Path, nargs="?")
    args = parser.parse_args()
    out = args.out
    base = args.live_control or out / "bird-uboot-one-copy-dram.bin"
    images = assemble(base.read_bytes(),
                      (out / "quiet-spl.bin").read_bytes(),
                      (out / "bl31-20.bin").read_bytes(), (out / "bl31-10.bin").read_bytes(),
                      live_spl=(out / "control-spl.bin").read_bytes() if args.live_control else None)
    for name, image in images.items():
        path = out / f"bird-uboot-quiet-{name}.bin"
        path.write_bytes(image)
        print(f"{fit.sha256(image)}  {path.name}")
