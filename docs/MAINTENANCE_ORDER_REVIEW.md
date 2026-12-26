# Maintenance sequence (host source verification; needs owner review)

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

Scope: board evening item 6, rows 2/3/5/7/8. These are independent
maintenance candidates, not a new build profile. Keep all unselected
until the canonical integration and disposable-media gates below pass.

**Recommended sequence** (one reviewed build increment at a time):

| order | row | take | principal integration risk and gate |
| --- | --- | --- | --- |
| 1 | 2 | MMC request reset | Low code footprint; retry ownership. Verify ordinary transfers and recovered retry readback; do not reset already-prepared requests. |
| 2 | 8 | MMC sunxi stop result, mapped SG, SD cache NOIO, separately | Controller and DMA lifetimes, memory-pressure behavior. Canonical build, normal SD lengths, flush, suspend/resume and readback after ordinary recovery on disposable media. |
| 3 | 5 | exFAT ordered eight-patch series | Directory metadata and publication ordering. Keep group order, require matched ordinary FAT/exFAT guests and save-publication recovery before device trial. |
| 4 | 3 | rtw88 SDIO ordered three-patch series | Work/IRQ ownership and radio lifecycle. Verify idle/traffic, reconnect, suspend/resume, removal and power on supported chips. |
| 5 | 7 | PipeWire wake adjustment | Quantum-change timing and audible continuity. Matched normal audio transitions, XRUN/deadline and audible checks at 44.1/48 kHz on supported outputs. |

Storage before radio/audio: protect existing progress first. Row 7 is
userspace and independent; it can be reviewed separately. Grouping by
dependency avoids mixing a physical-controller regression with a
filesystem change. No speed claim; latency, correctness, recovery and
energy measurements remain required.

## Latest combined application — verified host (source only)

From main `9814ca63df2ddcfb3cd4ad2ac1ec8de55ad717a4`, the exact
locked Linux 7.0.11 archive (SHA-256
`e56c8356dda01136a6041c6ef832bd0ec99bd2d35dff97832aa5ec10ed014304`)
and the locked vendor patch archive were verified. The current
`kernel.sh --prepare-only` succeeded: normal 23 vendor patches, Bird
transforms, both panel hashes. In that **disposable** prepared tree, all
15 unselected patches applied together, `patch -p1 --fuzz=0 --forward`,
in this tested order:

* `mmc-request-reset` (row 2)
* `rtw88-sdio-read-result`, `rtw88-sdio-running`, `rtw88-sdio-irq` (row 3)
* `exfat-review-preserve-secondary`, `exfat-review-move-order`,
  `exfat-review-cluster-accounting`, `exfat-review-bitmap-lock`,
  `exfat-review-dir-zero-cleanup`, `exfat-review-entry-cleanup`,
  `exfat-review-remount-dirty`, `exfat-review-entry-lifetime` (row 5)
* `mmc-sunxi-stop-result`, `mmc-sunxi-mapped-sg`, `mmc-sd-cache-noio` (row 8)

No reject, no fuzz; six-line offset on request reset, one-line offsets
on sunxi host only. Ten distinct source files touched. Recommended
integration ordering preserves each intra-group dependency; groups
touch distinct source files. This is **not** a combined compile/guest
or proof of physical behavior. No production patch-selection change.

Row 7 is against separately composed PipeWire 1.6.12, not kernel.sh.
The pin, three selected patches and review patch are still present in
main. [Prior exact review](PIPEWIRE_WAKE_REVIEW.md) applied all four
with zero fuzz, linked the host ALSA plugin and ran 150 ARM64 guest
arithmetic cases. Fresh source retrieval here did not match the pinned
archive SHA (generated upstream archive differs; mirror/release path
returned 404). The mismatched bytes were not extracted or used. This
run does not independently repeat the previous PipeWire check.

## Existing evidence (not this combined tree)

* [MMC request](MMC_REQUEST_REVIEW.md): 128 ordinary lifecycle cases;
  separately compiled ARM64 object unchanged size.
* [MMC host](MMC_HOST_MAINTENANCE_REVIEW.md): ordinary descriptor and
  completion fixtures; actual ARM64 objects. No physical controller.
* [exFAT](EXFAT_UPSTREAM_MAINTENANCE_REVIEW.md): all eight previously
  linked together, four normal exFAT/VFAT guests and 32/32 existing
  save-publication cuts; real on-card recovery remains untested.
* [SDIO](RTW88_SDIO_MAINTENANCE_REVIEW.md): separate ARM64 objects,
  32 ordinary modeled lifecycle cycles; no actual Wi-Fi hardware.
* [PipeWire](PIPEWIRE_WAKE_REVIEW.md): 150 matched candidate arithmetic
  cases and host ALSA link; no live sound.

Before selecting any group: build canonical Image/modules and guest
regression from the exact reviewed inputs, then owner tests on a
disposable card with backup/readback. Keep installed state and
canonical development build distinct from these scratch results.
No raw card, loader, trust, production release or selection change.
