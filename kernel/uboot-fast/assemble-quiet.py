"""Assemble the opt-in quiet set from the hash-checked one-copy build."""

from importlib import import_module
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rocknix"))
fit = import_module("verify-uboot-status-led-build")
dram = import_module("bird-dram-cache")


CONTROL_SHA = "dd89f16c12128e3e2feed83271cbb4fdc02e8ca377c659ce3947ffb5ea0ea81e"
QUIET_SPL_SHA = "7d48752a1b37d34195216be1d786ab794f51f4b486279e94f8931eb9a9e8c62f"
QUIET_BL31_SHA = "6724a80db14c554814c2fe394432985ade0b4329d211506c8caec288aa92d1ca"


def assemble(base, quiet, bl31, low):
    if fit.sha256(base) != CONTROL_SHA:
        raise ValueError("control image differs from screened DRAM-cache build")
    control = base[:dram.SPL_SLOT]
    # sunxi derives the MMC sector from the eGON length, even with file padding.
    if len(quiet) != len(control) or quiet[16:20] != control[16:20] or quiet == control:
        raise ValueError("invalid or unchanged quiet SPL")

    # This also checks for a single correctly aligned, empty cache record.
    spl_only = dram.assemble(base, control, quiet)
    if fit.sha256(quiet) != QUIET_SPL_SHA:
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
    out = Path(sys.argv[1])
    images = assemble((out / "bird-uboot-one-copy-dram.bin").read_bytes(),
                      (out / "quiet-spl.bin").read_bytes(),
                      (out / "bl31-20.bin").read_bytes(), (out / "bl31-10.bin").read_bytes())
    for name, image in images.items():
        path = out / f"bird-uboot-quiet-{name}.bin"
        path.write_bytes(image)
        print(f"{fit.sha256(image)}  {path.name}")
