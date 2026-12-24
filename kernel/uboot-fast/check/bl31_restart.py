# SPDX-License-Identifier: GPL-2.0-or-later
"""Run BL31's linked restart against two models of the H616 watchdog.

Nobody documents when a running count meets a shorter limit. "compare" fires
when the count equals the limit, "past" also when it is already beyond it.
"""
from pathlib import Path
import runpy

BASE = 0x40000000
RESET, GIC, DELAY, PANIC = (BASE + off for off in (0x7ca4, 0x4254, 0x4be8, 0x0868))
CTRL, CFG, MODE = 0xb0, 0xb4, 0xb8
PATCH = runpy.run_path(str(Path(__file__).resolve().parents[1] / "jump/patches/restart-bl31.py"))


def resets(blob, model, count):
    """count: ms since the running watchdog was fed, None when it is off."""
    import unicorn
    from unicorn import arm64_const as reg

    cpu = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    cpu.mem_map(BASE, 0x40000)
    cpu.mem_write(BASE, blob)
    dog = dict(on=count is not None, count=count or 0, limit=16000, whole=False, fired=False)

    def write(uc, off, size, value, data):
        assert size == 4
        if off == CTRL:
            assert value == 0x14af
            dog["count"] = 0
        elif off == CFG:
            dog["whole"] = value == 1
        else:
            assert off == MODE and value == 1    # 0.5 s, on
            if not dog["on"]:
                dog["count"] = 0
            dog.update(on=True, limit=500)

    def step(uc, pc, size, data):
        if pc == DELAY:
            ms = uc.reg_read(reg.UC_ARM64_REG_X0) & 0xffffffff
            if dog["on"] and dog["whole"] and (model == "past" or dog["count"] <= dog["limit"]):
                dog["fired"] = dog["count"] + ms >= dog["limit"]
            dog["count"] += ms
        if pc in (GIC, DELAY):
            uc.reg_write(reg.UC_ARM64_REG_PC, uc.reg_read(reg.UC_ARM64_REG_LR))
        elif pc == PANIC or dog["fired"]:
            uc.emu_stop()

    # Anything but the watchdog or the two calls above is an error here.
    cpu.mmio_map(0x03009000, 4096, None, None, write, None)
    cpu.reg_write(reg.UC_ARM64_REG_SP, BASE + 0x40000)
    for address in (GIC, DELAY, PANIC):
        cpu.hook_add(unicorn.UC_HOOK_CODE, step, begin=address, end=address + 3)
    # The message and the console flush touch the serial port. Skip them.
    for address in (BASE + 0x7d40, BASE + 0x1c40):
        cpu.hook_add(unicorn.UC_HOOK_CODE, lambda uc, *_: uc.reg_write(
            reg.UC_ARM64_REG_PC, uc.reg_read(reg.UC_ARM64_REG_LR)), begin=address, end=address + 3)
    cpu.emu_start(RESET, BASE + 0x40000, count=2000)
    return dog["fired"]


def check(blob):
    """Returns the quiet BL31 this one came from."""
    before = PATCH["undo"](blob)
    for model in ("compare", "past"):
        for count in (None, 0, 499, 501, 15000):
            assert resets(blob, model, count), (model, count)
            assert resets(before, model, count) == (model == "past" or count in (None, 0, 499)), (model, count)
    print("PASS BL31 restarts with its watchdog off, on, and already past the new limit. The one before misses the last.")
    return before
