# First loader stage on the RG34XX-SP

**Host work on `codex/first-stage` from `c14b54f`, 23 December 2026.**
[Step 0](FIRST_STAGE_BRIEF.md#work-in-this-order) passed. Next is Loader 1’s direct FIT reads. The installed and
accepted loader remains `fe50103b`. No card or handheld is involved in this run.

## Evidence

The endpoint is the first **U-Boot proper** marker on the ARM counter. The
[earlier B runs](PAPERPLANE_BOOT.md#measured-on-b-2026-12-22) used each
firmware's own marker. Keep cold starts separate. Emulation checks order,
placement and error paths. It cannot measure latency.

| Evidence | What | Result |
| --- | --- | --- |
| Measured | B, birdOS `fe50103b`, [dani and Claude's bench record](LPDDR3.md) | 371.8 ms median on 60 restarts. Five power-ons by dani gave 491.5 ms [489.9–508.3] |
| Measured | B, PaperPlane 0.1.0, [dani and Claude's SSH record](PAPERPLANE_BOOT.md#measured-on-b-2026-12-22) | 169 ms [168.7–169.4] on 12 restarts. One power-on gave 285 ms |
| Counted | Rebuilt `fe50103b` on the Mac | 474,169 bytes. A 40,960-byte SPL followed by a 433,209-byte FIT |
| Counted | SPL header and link offsets | 37,560 bytes through the linked end, including the 96-byte eGON header. 3,400 bytes remain in the ROM read |
| Counted | Embedded images, SPL replay | 848 sectors in 2 reads. All 431,209 payload bytes copied one byte at a time |
| Counted | Saved SPL bus reset | Two linked sites request 20,000 µs, one on the setup path and one on bus recovery. Setup executes one reset in each register replay |
| Estimate | B restart targets from the [brief](FIRST_STAGE_BRIEF.md#goal) | About 157 ms for Loader 1 and towards 100 ms for Loader 2 |

## Step 0 — reproduce the accepted loader

The [build recipe](../kernel/uboot-fast/README.md#build) uses the pinned
compiler, U-Boot and TF-A archives and ROCKNIX patches from the Mac. Running it unchanged in this worktree gave
`fe50103b9e5451875f488a170a6508d8683b6801301a00d545133c8c8c7ebafe`.
`cmp` matched the saved file byte for byte. Both ROCKNIX reference checks
passed. The saved
loader passed [FEL placement](../kernel/uboot-fast/check/fel-image.py) and
[SD replay](../kernel/uboot-fast/check/spl-read.py). I also failed each read
in each card mode and the preinitialized control. All stopped as expected.

The linked SPL reports `_end - _start = 0x9258` at file offset `0x170`.
The bytes after `0x60 + 0x9258` are all zero. This gives a different used
length from the brief. Keep the 40,960-byte limit and check each linked
image independently. The FIT starts at LBA 96.
