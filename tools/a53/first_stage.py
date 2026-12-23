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


def profile_name(digest):
    profiles = json.loads(Path(__file__).with_name("profiles.json").read_text())
    return next((name for name, ref in profiles.items() if ref.get("sha256") == digest),
                "unreviewed")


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


def measure(folder):
    import unicorn
    sys.path.insert(0, str(CHECK))
    import bl31
    from spl_card import Boot, MMC, sd, spl_marks
    from spl_image import BASE, SIZE, Package

    class Profile(Boot):
        def load(self):
            # board_init_f returned. Observe only the card path to BL31.
            self.hits = Counter()
            self.words = 0
            self.delays = []
            self.first_request = None
            self.uc.hook_add(unicorn.UC_HOOK_CODE, self.visit, begin=BASE, end=BASE + SIZE - 1)
            super().load()

        def udelay(self):
            if self.result == "done":
                self.delays.append(self.x(0))
            super().udelay()

        def visit(self, cpu, pc, size, data):
            if self.first_request is None and pc == self.sym["h_spl_load_read"]:
                self.first_request = sum(self.hits.values()), len(self.delays)
            self.hits[pc] += 1

        def read(self, uc, offset, size, data):
            if self.transfers and offset + 0x01000000 == MMC + 0x200:
                self.words += 1
            return super().read(uc, offset, size, data)

    pkg = Package(folder)
    blob = pkg.spl + pkg.fit
    import_module("fel-image").check(blob)
    if "bird_spl_record" in pkg.sym:
        pkg.entry = spl_marks.entry(pkg)
    elf = layout.inspect(folder / "spl.elf")
    boot = Profile(pkg, sd.BOTH)
    boot.check()
    atf, proper, dtb = (boot.images[k][0] for k in ("atf", "uboot", "fdt-1"))
    bl31_hash = hashlib.sha256(atf).hexdigest()
    notices, _ = bl31.serial(atf, proper, dtb)
    report = summarize(boot.hits, elf["functions"], sum(n for _, n in boot.transfers),
                       boot.words, boot.delays, boot.dma.bytes if boot.dma else 0,
                       sum(n for _, n, _, _ in boot.dma.tables) if boot.dma else 0)
    report.update(split_work(report["pc_visits"], boot.delays, boot.first_request))
    return dict(loader=hashlib.sha256(blob).hexdigest(), elf=elf["sha256"],
                spl_profile=profile_name(elf["sha256"]), bl31=bl31_hash,
                bl31_profile=profile_name(bl31_hash), **notices,
                text_bytes=elf["bytes"], used_bytes=pkg.used, pad_bytes=SIZE - pkg.used,
                **report)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("package", type=Path, help="jump/build.sh output with loader.bin and spl.elf")
    p.add_argument("--against", type=Path, help="reference package, same simulated LPDDR4 and SDHC")
    args = p.parse_args()
    result = measure(args.package)
    if args.against:
        ref = measure(args.against)
        result = dict(before=ref, after=result,
                      change={k: v - ref[k] for k, v in result.items() if isinstance(v, int)})
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
