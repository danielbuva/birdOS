#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Count linked SPL work and BL31 notices. No emulator time or device access."""
import argparse
from collections import Counter
import hashlib
from importlib import import_module
import json
from pathlib import Path
import sys

import layout

CHECK = Path(__file__).resolve().parents[2] / "kernel/uboot-fast/check"
MODES = {"4x50": (4, 50), "4x25": (4, 25), "1x50": (1, 50), "1x25": (1, 25)}


def profile_name(digest):
    profiles = json.loads(Path(__file__).with_name("profiles.json").read_text())
    return next((name for name, ref in profiles.items() if ref.get("sha256") == digest),
                "unreviewed")


def barriers(hits, word):
    """DMB, DSB and ISB that ran. readl and writel hide one each, and no instruction count prices them."""
    kinds = {4: "dsb", 5: "dmb", 6: "isb"}
    counts = dict.fromkeys(kinds.values(), 0)
    for pc, times in hits.items():
        code = word(pc)
        if code & 0xfffff01f == 0xd503301f and code >> 5 & 7 in kinds:
            counts[kinds[code >> 5 & 7]] += times
    return counts


def split_work(visits, delays, first_request):
    """Split the same replay at entry to the block reader, before any sectors."""
    if first_request is None:
        raise ValueError("missing first read")
    before, waits = first_request
    if not 0 < before < visits or not 0 <= waits <= len(delays):
        raise ValueError("missing or inconsistent first read")
    return dict(before_read_visits=before, read_to_bl31_visits=visits - before,
                before_read_waits_us=delays[:waits], before_read_delay_us=sum(delays[:waits]),
                read_to_bl31_delay_us=sum(delays[waits:]))


def summarize(hits, functions, sectors, fifo_words, delays, dma_bytes=0, descriptors=0):
    """Count observed instruction addresses once, including unlabelled code."""
    pending = dict(hits)
    by_function = Counter()
    # Prefer the smallest enclosing function in case of aliases or nesting.
    for name, (start, size) in sorted(functions.items(), key=lambda item: (item[1][1], item[0])):
        if size > 40960:
            continue
        count = sum(pending.pop(pc, 0) for pc in range(start, start + size, 4))
        if count:
            by_function[name] += count
    if pending:
        by_function["other"] += sum(pending.values())
    if fifo_words < 0 or dma_bytes < 0 or fifo_words * 4 + dma_bytes != sectors * 512:
        raise ValueError("FIFO and DMA byte counts do not cover the sector transfers exactly")
    # A chain uses 32 KiB buffers with a sector-aligned final fragment.
    if dma_bytes % 512 or not (dma_bytes + 32767) // 32768 <= descriptors <= dma_bytes // 512:
        raise ValueError("inconsistent descriptor count")
    return dict(pc_visits=sum(hits.values()), distinct_pcs=len(hits), sectors=sectors,
                fit_fifo_words=fifo_words, fit_dma_bytes=dma_bytes, descriptors=descriptors,
                requested_delays_us=sum(delays),
                hottest=dict(by_function.most_common(10)))


def image_work(images, stores, sectors, expected_copy, mode):
    """Account for FIT data bytes and actual writes by memcpy or memmove."""
    details = {}
    payload = copied = writes = 0
    for name, (data, block) in images.items():
        counts = stores[name]
        n = len(data)
        moved = sum(size * number for size, number in counts.items())
        if not n or moved not in (0, n) or (block is None and not moved):
            raise ValueError(f"{name}: partial, missing or duplicate image copy")
        details[name] = dict(image_bytes=n, read_sectors=None if block is None else (n + 511) // 512,
                             copy_bytes=moved, stores_by_width=dict(counts))
        payload += n
        copied += moved
        writes += sum(counts.values())
    if copied != expected_copy or payload > sectors * 512:
        raise ValueError("linked transfers disagree with FIT layout")
    # One start, 4096 data bits spread across the lines, CRC16 and end.
    # Excludes command, response, busy, setup and gaps between frames.
    width, _ = MODES[mode]
    return dict(card_mode=mode, sd_frame_clocks=sectors * (4096 // width + 18),
                images=details, fit_payload_bytes=payload, fit_overhead_bytes=sectors * 512 - payload,
                image_copy_bytes=copied, image_copy_stores=writes)


def setup_clocks(cmd, bytecnt, width, clock):
    """Count the SD command, any response and one short setup data block."""
    if width not in (1, 4) or clock != 0x8000020e:
        raise ValueError("unexpected identification width or clock divider")
    clocks = 48
    if cmd & (1 << 6):  # response expected, R2 is long
        clocks += 136 if cmd & (1 << 7) else 48
    if cmd & (1 << 9):  # SCR or SD switch status
        if (cmd & 63, bytecnt) not in ((51, 8), (6, 64)):
            raise ValueError("unexpected identification data block")
        clocks += bytecnt * 8 // width + 18
    return clocks


def measure(folder, mode="4x50", busy=0):
    import unicorn
    from unicorn import arm64_const as reg
    sys.path.insert(0, str(CHECK))
    import bl31
    import bl31_restart
    from spl_card import Boot, MMC, sd, spl_marks
    from spl_image import BASE, SIZE, Package

    class Profile(Boot):
        def load(self):
            # board_init_f returned. Observe only the card path to BL31.
            self.hits = Counter()
            self.words = 0
            self.delays = []
            self.first_request = None
            # With fixed places the loader reads by itself, without U-Boot's image format.
            self.request_at = self.sym["mmc_bread" if self.fixed else "h_spl_load_read"]
            self.setup_commands = self.setup_clocks = 0
            self.stores = {}
            for name, dest in sd.DIRECT:
                start = dest or self.dtb
                self.stores[name] = Counter()
                self.uc.hook_add(unicorn.UC_HOOK_MEM_WRITE, self.store, user_data=name,
                                 begin=start, end=start + len(self.images[name][0]) - 1)
            self.uc.hook_add(unicorn.UC_HOOK_CODE, self.visit, begin=BASE, end=BASE + SIZE - 1)
            super().load()

        def store(self, cpu, access, addr, size, value, name):
            # PIO also writes these ranges. Only count placement copies,
            # including the forward memmove path that calls memcpy.
            pc = cpu.reg_read(reg.UC_ARM64_REG_PC)
            if any(start <= pc < start + length for start, length in movers):
                self.stores[name][size] += 1

        def udelay(self):
            if self.result == "done":
                self.delays.append(self.x(0))
            super().udelay()

        def visit(self, cpu, pc, size, data):
            if self.first_request is None and pc == self.request_at:
                self.first_request = sum(self.hits.values()), len(self.delays)
            self.hits[pc] += 1

        def read(self, uc, offset, size, data):
            if self.transfers and offset + 0x01000000 == MMC + 0x200:
                self.words += 1
            return super().read(uc, offset, size, data)

        def command(self, cmd):
            if not self.transfers:
                self.setup_commands += 1
                self.setup_clocks += setup_clocks(cmd, self.host[0x14], *self.settings)
            super().command(cmd)

    pkg = Package(folder)
    items = folder / "items"
    pkg.landed = items.is_file() and "spl:card-landed" in items.read_text()
    blob = pkg.spl + pkg.fit
    placement = import_module("fel-image").check(blob)
    if "bird_spl_record" in pkg.sym:
        pkg.entry = spl_marks.entry(pkg)
    elf = layout.inspect(folder / "spl.elf")
    movers = [elf["functions"][name] for name in ("memcpy", "memmove")]
    caps = next(key for key, spec in sd.MODES.items() if spec == (*MODES[mode], ()))
    boot = Profile(pkg, caps, busy=busy)
    boot.check()
    if boot.inits != 1 or boot.polls != busy + 1:
        raise ValueError("comparison requires the same ACMD41 script in a single setup")
    atf, proper, dtb = (boot.images[k][0] for k in ("atf", "uboot", "fdt-1"))
    bl31_hash = hashlib.sha256(atf).hexdigest()
    if bl31_hash == bl31_restart.PATCH["RESTART"]:
        atf = bl31_restart.PATCH["undo"](atf)    # Differs only in the restart
    notices, _ = bl31.serial(atf, proper, dtb)
    report = summarize(boot.hits, elf["functions"], sum(n for _, n in boot.transfers),
                       boot.words, boot.delays, boot.dma.bytes if boot.dma else 0,
                       sum(n for _, n, _, _ in boot.dma.tables) if boot.dma else 0)
    report["barriers"] = barriers(boot.hits, lambda pc: int.from_bytes(pkg.spl[pc - BASE:pc - BASE + 4], "little"))
    report.update(split_work(report["pc_visits"], boot.delays, boot.first_request))
    report.update(image_work(boot.images, boot.stores, report["sectors"],
                             placement["spl_copied_bytes"], mode))
    return dict(loader=hashlib.sha256(blob).hexdigest(), elf=elf["sha256"],
                spl_profile=profile_name(elf["sha256"]), bl31=bl31_hash,
                bl31_profile=profile_name(bl31_hash), **notices,
                # A loader that goes on with the boot ROM's session does less than this: its card is
                # ready, at 25 MHz and without ACMD41. This replay starts the card anew, its way out.
                keeps_rom_session="bird_session" in pkg.sym,
                acmd41_busy_replies=busy, setup_commands=boot.setup_commands,
                setup_frame_clocks=boot.setup_clocks,
                text_bytes=elf["bytes"], used_bytes=pkg.used, pad_bytes=SIZE - pkg.used,
                **report)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("package", type=Path, help="jump/build.sh output with loader.bin and spl.elf")
    p.add_argument("--against", type=Path, help="reference package, same simulated LPDDR4 and SDHC")
    p.add_argument("--mode", choices=MODES, default="4x50", help="simulated SDHC lines x MHz on both sides")
    p.add_argument("--busy-replies", type=int, default=0,
                   help="number of busy ACMD41 replies before ready on both sides (0 to 1000)")
    args = p.parse_args()
    if not 0 <= args.busy_replies <= 1000:
        p.error("--busy-replies must fit the accepted loader's 1001 attempts")
    result = measure(args.package, args.mode, args.busy_replies)
    if args.against:
        ref = measure(args.against, args.mode, args.busy_replies)
        result = dict(before=ref, after=result,
                      change={k: v - ref[k] for k, v in result.items() if isinstance(v, int)})
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
