#!/usr/bin/env python3
"""Matched guest device inventories must not hide added or changed numbers."""
from pathlib import Path
import runpy
import subprocess

root = Path(__file__).resolve().parents[3]
check = runpy.run_path(str(root / "tools/cloud/check-boot-order.py"))
diff = check["inventory_differences"]
normal = {"13:64": "/devices/input/gamepad", "b179:0": "/devices/mmc/card",
          "+drm:card0": "/devices/gpu/card0", "10:122": "/devices/misc/owner"}
assert diff(normal, normal) == []
assert diff(normal, {**normal, "13:64": "/devices/input/other"}) == [
    ("13:64", "/devices/input/gamepad", "/devices/input/other")]
assert diff(normal, {k: v for k, v in normal.items() if k != "b179:0"}) == [
    ("b179:0", "/devices/mmc/card", None)]
assert diff(normal, {**normal, "10:123": "/devices/misc/extra"}) == [
    ("10:123", None, "/devices/misc/extra")]
print("4 matched inventory cases passed")

early = check["early_errors"]
want = {"13:68": "/devices/pad/event4", "29:0": "/devices/display/fb0"}
sample = {**want, **{"early:" + k: v for k, v in want.items()}}
assert not list(early(want, sample, False))
assert len(list(early(want, sample, True))) == 1
for name in want:
    # Both final nodes are correct in every case.
    assert list(early(want, {**sample, "early:" + name: want[name] + "0"}, False))
    assert list(early(want, {k: v for k, v in sample.items() if k != "early:" + name}, False))
udc = "musb-hdrc.2.auto"
sample["+udc:" + udc] = f"/devices/{udc}/udc/{udc}"
assert not list(early(want, sample, True))
assert list(early(want, {**sample, "+udc:" + udc: "/devices/other/udc/" + udc}, True))
print("Early menu nodes and USB identity cases passed")

port = check["on_the_port"]
assert port("NODE early:13:68 /devices/pad\n<3>[ 0.1] x: late\n") == []
assert port("[ 0.1] x: too early\n\nNODE early:13:68 /devices/pad\n<3>[ 0.1] x: too early\n") == ["[ 0.1] x: too early"]
print("Lines on the serial port before /init are told from the log")

# Exercise the exact opt-in kernel recipe block without building a kernel.
# The normal audited cuts remain absent; alternatives stay isolated.
recipe = (root / "tools/system/kernel.sh").read_text()
start = recipe.index("# Normal boot-audit cuts (review candidate;")
end = recipe.index("\nesac\n", start) + len("\nesac\n")
block = recipe[start:end]
assert block.startswith("# Normal boot-audit cuts (review candidate;")
groups = {
    "none": "",
    "sdam": " NVMEM_SPMI_SDAM",
    "mdio": " MDIO_SUN4I",
    "thermal": " THERMAL_MMIO",
    "devfreq-event": " PM_DEVFREQ_EVENT",
    "devfreq-passive": " DEVFREQ_GOV_PASSIVE",
}
for group, extra in groups.items():
    selected = block.replace("boot_cut_group=none", 'boot_cut_group="$1"', 1)
    result = subprocess.run(["bash", "-c", 'absent=baseline\n' + selected + 'printf "%s" "$absent"', "_", group],
                            capture_output=True, text=True, check=True)
    assert result.stdout == 'baseline COMMON_CLK_VC3 COMMON_CLK_VC5 KEYBOARD_GPIO_POLLED JOYSTICK_ADC PLATFORM_MHU ARM_SUN8I_A33_MBUS_DEVFREQ' + extra, group
for removed in ['clockchips', 'input', 'mhu', 'mbus', 'unknown']:
    assert subprocess.run(["bash", "-c", selected, "_", removed], capture_output=True).returncode == 2, removed
print("normal and remaining isolated boot-cut selection cases passed")
