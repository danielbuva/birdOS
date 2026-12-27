#!/usr/bin/env python3
"""Each switch for a smaller and shorter kernel start has its own patch or list and stands as decided, and on_demand only
turns built-in parts into modules. What a start needs before SYSTEM is there, or finds by a file in /dev, stays built in."""
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[3]
TRIM = ROOT / "kernel/rocknix/trim"
RECIPE = (ROOT / "tools/system/kernel.sh").read_text()
PATCHES = {
    "nodes_beside": ("nodes-beside", ["drivers/base/devtmpfs.c", "include/linux/device.h", "init/main.c"]),
    "start_names": ("start-names", ["crypto/algapi.c", "drivers/base/dd.c", "drivers/base/platform.c", "drivers/of/base.c",
                                    "drivers/of/fdt.c", "drivers/pinctrl/core.c", "drivers/pinctrl/sunxi/pinctrl-sunxi.c",
                                    "fs/kernfs/dir.c", "fs/kernfs/kernfs-internal.h", "include/linux/compiler-context-analysis.h",
                                    "include/linux/string.h", "lib/kasprintf.c", "lib/kobject.c"]),
    "driver_bits": ("driver-bits", ["drivers/base/driver.c", "drivers/of/base.c", "drivers/of/device.c", "include/linux/device/driver.h",
                                    "include/linux/device.h", "include/linux/of.h", "include/linux/of_device.h"]),
    "files_later": ("files-later", ["drivers/base/Makefile", "drivers/base/files_later.c", "drivers/base/power/sysfs.c",
                                    "drivers/of/kobj.c", "fs/sysfs/file.c", "fs/sysfs/group.c", "fs/sysfs/sysfs.h",
                                    "include/linux/files_later.h", "init/main.c"]),
    "a53_plain": ("a53-plain", None),
    "quiet_retry": ("quiet-retry", ["drivers/gpu/drm/sun4i/sun4i_drv.c", "drivers/phy/allwinner/phy-sun4i-usb.c"]),
    "retry_early": ("retry-early", ["drivers/base/dd.c", "drivers/iio/adc/Makefile", "drivers/iio/adc/axp20x_adc.c",
                                    "include/linux/async.h", "kernel/async.c"]),
    "power_chip_blocks": ("power-chip-blocks", ["drivers/mfd/axp20x-i2c.c"]),
    "drop_unreached": ("drop-unreached", ["arch/arm64/Kconfig", "arch/arm64/kernel/vmlinux.lds.S",
                                          "include/asm-generic/vmlinux.lds.h"]),
}
WAITING = {"files_later", "retry_early", "power_chip_blocks"}    # until a handheld has run the others
for switch, (name, files) in PATCHES.items():
    assert re.findall(rf"^{switch}=(.*)$", RECIPE, re.M) == ["0" if switch in WAITING else "1"], switch
    line = f'recipe_patch "$recipe/{name}.patch" -p1 --fuzz=0\n'
    assert RECIPE.count(line) == 1, switch
    assert f'[ "${switch}" = 0 ] || {line}' in RECIPE or switch == "files_later", switch
    patch = (ROOT / f"tools/system/{name}.patch").read_text()
    assert files is None or re.findall(r"^\+\+\+ b/(\S*)", patch, re.M) == files, name
assert re.findall(r"^boot_waits=(.*)$", RECIPE, re.M) == ["0"], "a test kernel's log, in no build"
order = [RECIPE.index(f"/{name}.patch") for name in ("driver-match", "sysfs-activate", "boot-order", "nodes-beside", "start-names")]
assert order == sorted(order), "the patches build on each other"
# The graphics chip goes on the list of drivers that start side by side, and only with that list.
assert "\ngraphics_beside=0\n" in RECIPE
beside = RECIPE.split('if [ "$drivers_beside" = 1 ]; then', 1)[1].split("\nfi\n", 1)[0]
assert '[ "$graphics_beside" = 0 ] || beside+=,panfrost\n' in beside and beside.index("panfrost") < beside.index("sed -i")
# Both would move the files of the device tree.
step = RECIPE.split('if [ "$files_later" = 1 ]; then', 1)[1].split("\nfi\n", 1)[0]
assert '[ "$tree_files_late" = 0 ] || {' in step and "exit 1" in step and "/files-later.patch" in step
# Files made after the menu: the loader's mark is there from the start, and bird-init waits for all others.
patch = (ROOT / "tools/system/files-later.patch").read_text()
assert "np == of_root || np == of_chosen" in patch and "__ATTR_RO(files_later)" in patch
init = (ROOT / "tools/system/bird-init.c").read_text()
prepare = init.split("static void prepare(void)\n", 1)[1].split("\n}\n", 1)[0]
assert prepare.index("early_mounts();") < prepare.index('"/sys/kernel/files_later"') < prepare.index('boot_mark("files-later-done")')

assert re.findall(r"^on_demand=(.*)$", RECIPE, re.M) == ["0"]
step = RECIPE.split('if [ "$on_demand" = 1 ]; then', 1)[1].split("\nfi\n", 1)[0]
assert "bird-on-demand.config" in step and "expected/on-demand.tsv" in step
text = (TRIM / "bird-on-demand.config").read_text()
modules = re.findall(r"^CONFIG_(\w+)=m$", text, re.M)
gone = re.findall(r"^# CONFIG_(\w+) is not set$", text, re.M)
assert modules == sorted(set(modules)) and gone == ["IP_MROUTE", "LOGO", "QRTR_TUN"]
changes = {}
for line in (TRIM / "expected/on-demand.tsv").read_text().splitlines():
    if not line.startswith("#"):
        symbol, before, after = line.split("\t")
        changes[symbol] = before, after
assert sorted(changes) == list(changes)
assert {name: changes[name] for name in modules} == {name: ("y", "m") for name in modules}
assert {name: changes[name] for name in gone} == {name: ("y", "n") for name in gone}
for symbol, (before, after) in changes.items():
    assert (before, after) == ("y", "m") or symbol in gone or symbol.startswith(("IP_MROUTE", "IP_PIMSM", "LOGO_")) \
        or (symbol, after) == ("TCP_AO", "gone"), symbol
for path in sorted(TRIM.glob("expected/tier*.config")):
    config = path.read_text()
    for symbol in modules + gone:
        assert f"\nCONFIG_{symbol}=y\n" in config, (path.name, symbol)
# The release check and the card's repair run before a module could be read, and a game waits for sound and buttons.
for stays in ("CRYPTO_USER_API_HASH", "FUSE_FS", "CUSE", "SND_SEQUENCER", "HID", "SQUASHFS", "OVERLAY_FS", "EXFAT_FS", "VFAT_FS",
              "EXT4_FS", "KEYS", "CRYPTO_SHA256", "PACKET", "UNIX", "INET"):
    assert stays not in changes, stays

# unused_parts_off leaves out for good, so it names every option and may take none that a feature of ours needs.
assert re.findall(r"^unused_parts_off=(.*)$", RECIPE, re.M) == ["0"]
step = RECIPE.split('if [ "$unused_parts_off" = 1 ]; then', 1)[1].split("\nfi\n", 1)[0]
assert "bird-unused.config" in step and "expected/unused-parts.txt" in step
off = re.findall(r"^# CONFIG_(\w+) is not set$", (TRIM / "bird-unused.config").read_text(), re.M)
listed = [line for line in (TRIM / "expected/unused-parts.txt").read_text().splitlines() if not line.startswith("#")]
assert listed == sorted(set(listed)) and set(off) <= set(listed) and len(off) == len(set(off))
for stays in ("USB_CONFIGFS_NCM", "USB_CONFIGFS_MASS_STORAGE", "USB_F_NCM", "USB_F_MASS_STORAGE", "GPIO_CDEV", "IOMMU_IO_PGTABLE_LPAE",
              "PWM_SUN20I", "BACKLIGHT_PWM", "LEDS_GPIO", "LEDS_USER", "MMC_SUNXI", "PWRSEQ_SIMPLE", "NET_SCHED", "INOTIFY_USER", "PERF_EVENTS",
              "DRM_DW_HDMI", "SND_SOC_HDMI_CODEC", "VT", "SECCOMP"):
    assert stays not in listed, stays
# drop_unreached: the kernel step names what the linker left out and stops when a table went with it, as .modinfo once did.
step = RECIPE.split("\nmake -j4 DTC_FLAGS=-@ Image modules\n", 1)[1].split('if [ "$drop_unreached" = 1 ]; then', 1)[1].split("\nfi\n", 1)[0]
assert "--print-gc-sections" in step and "vmlinux.a .vmlinux.export.o" in step
judge = step.split("| sort | uniq -c |\n        awk '", 1)[1].rsplit("' >&2", 1)[0]
def dropped(*names):
    lines = ["1200 .text.unused"] + [f"1 {name}" for name in names]
    return subprocess.run(["awk", judge], input="\n".join(lines) + "\n", text=True, capture_output=True)
fine = dropped(".rodata.unused", ".data.unused", ".bss.unused", ".init.text.unused", ".init.rodata", ".rodata", ".exit.text",
               ".export_symbol", ".exitcall.exit", ".discard.addressable", ".data..once", ".data..ro_after_init")
assert fine.returncode == 0 and fine.stdout == "1212 sections left out\n", fine
for table in (".modinfo", "__param", ".init.setup", ".initcall6.init", "__ex_table", ".altinstructions", "__clk_of_table", "__irqchip_of_table",
              ".builtin_fw", "__bug_table", "__jump_table", ".init.ramfs", ".idmap.text", ".hyp.text", ".mmuoff.data.read", ".data..percpu"):
    told = dropped(table)
    assert told.returncode and table in told.stdout, table
assert subprocess.run(["awk", judge], input="", text=True, capture_output=True).returncode, "a link that names nothing proves nothing"

print("ok - a smaller kernel: the switches stand as decided, and nothing a start or a feature needs goes")
