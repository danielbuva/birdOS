# Unfinished: scripts from the paused start-up work

Not for `main` as they are. They ran on the Mac on 2026-12-22 against build 13's
files and still name that session's scratch folder, so set the paths first. What
they found and what comes next is in
[the handoff](../../../docs/SOURCE_SYSTEM_HANDOFF.md#start-up-work-paused-on-2026-12-22).

| File | What it does |
| --- | --- |
| `guest-start-failures.py CASE CARD` | Runs the packaged `/init` whole, to `switch_root`, with `ok`, `missing`, `damaged` or `hang` storage. The start of the exact packed files that no other check covers. Needs a small stand-in SYSTEM (`sys.sqfs`), a gzipped STORAGE and `freeze.c` built static |
| `guest-fat-gate.py seq` or `IMAGE...` | Repeats `/init`'s own FAT check in one guest, or on images another computer wrote. It reads its lines from a dump of the guest's memory, because the production kernel has no serial console |
| `zstd-trial/` | Makes a one-piece lab volume, patches the birdjump payloads, starts A from memory and saves logs before each restart. `rep.py` compares the starts |
| `loader-replay/` | Replays an update on a copy of a unit's boot area and has the emulated loader read the result |

**Repeating the storage-step trial.** The change is 221a3d8 in history. The run that passed
used `-smp 4` instead of `-smp 2` in `check-system.py`, to match the handheld's four cores.
`BIRD_GUEST_DIR` keeps the guest folder that these scripts read.
