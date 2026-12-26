# Contained core-correctness proposals (host, not enabled)

Both are taken further in commit 31db915a6, for AArch64: `mgba-lists.patch` also repairs empty register lists, so all
of the ARM program passes, and `snes9x-cpu.patch` passes the full processor program too. That commit waits for a game
of each on a handheld.

Task G on birdOS #5; see [five failure classifications](../FAILURE_ANALYSIS.md) and [author tests](../README.md). Tested main `7af496e77d8f1d96c1712c567d2a56a025f526c7` (tree `c0ab1a6759bc13a0a2a2a5b29c8c8ae8fb4d4acc`); refreshed `319ef54dda07c8c77a6e1cd5ec3ee7756ddeeeab` (tree `891869cb09b108a61e63948ac69d8c6ec9757d13`), no differences in accuracy harness, source locks, recipe, vendor list, relevant core patches/options or disc transforms. Only these proposal files are new. No pin, production recipe, boot, compatibility or release change.

## Result: all nine original author diagnostics, two repeats

| Author case | Before | Proposed | Picture |
|---|---|---|---|
| GB DMG disabled colorization | FAIL 6,254/23,040 RGB5 | same, exact spatial shade bijection | exact |
| GB DMG author palette | PASS 0/23,040 | same | exact |
| GBC acid2 | PASS 0/23,040 | same | exact |
| GBA ARM | FAIL 522 | FAIL 530 | target marker progressed |
| GBA Thumb | FAIL 230 | PASS all tests | target marker corrected |
| NES MMC5 | PASS all 65,536 products | same | exact |
| SNES full | FAIL 0027 | same | exact |
| SNES basic | FAIL 01d6 | PASS Success after 0452 | target marker corrected |
| MD 68000 sizes | PASS 5c6da501 /20ac2324 CRCs | same | exact |

36 terminal outcomes: before 4 PASS/5 FAIL, after 6 PASS/3 FAIL. No blocked/unresolved. All 18 before/after PNGs individually match the second repeat byte-for-byte; the six non-target rows' before/after PNGs and underlying RGB hashes are also exact. Results are native host accuracy witnesses, not RG34XX-SP gaming performance or full core certification.

- Both TSVs SHA-256 `b5dcbbe5fd411fa0ca0861b1d1fa6dd80c24c0d39ffad91202c58bce7f2b9dd0`.
- Both per-run result JSONs SHA-256 `6b6384505b256742222b7d2048e250e0644e1ea4e04c2eab11a0e0b6488150d0` (including full pixels' digest, option readback and terminal frame).
- Build identities JSON SHA-256 `374517a3f58bfed9c66c38481c32dd4647f468189a3ca78276062accfab4dfc7`; original assets manifest SHA-256 `a98dae1ccf769603716b00a2bd7e1a25fe6f06c29277ecf03318ac14e9ffa011`.
- Both independently assembled original MD payloads match pinned SHA-256 `3ddc62fbb8efba31fe5c38eef304d3d6f1715b55fb50db3085adc8f3141f59fe`. Five planted oracle controls passed unchanged. No test source/ROM, game, commercial BIOS, protected music, core library or output picture committed.

## Why these patches

**mGBA ordinary STM write-back (MPL-2.0 upstream).** Exact pin `0756cfb071bf1031b60777cfa02efa360a015c32`, [upstream #3062](https://github.com/mgba-emu/mgba/issues/3062). The captured transfer address remains unchanged. Before the storeMultiple call, only when the writeback base is in the nonempty list and has a lower-numbered register before it, set the base to the value that will be written back: old ± 4 × popcount according to U, or old + 4 × popcount on Thumb. Existing final writeback remains. Ordinary ARM S=0 only; load, W=0, base-first, absent-base, empty-list, illegal PC base and ARM S=1 user-bank/privilege forms are not changed. In native C this prewrites the register before the lower-numbered transfer; externally observable register timing/IO/debugger effects and banked S=1 behavior are **not verified**. No claim of cycle-accuracy, ABI or latency. The author [ARM test 522–529](https://github.com/jsmolka/gba-tests/blob/a7113b67e63f83a9b321696ddd7042ccfad6c881/arm/block_transfer.asm#L340-L458) covers later-listed base in all four modes; new first failure is [530](https://github.com/jsmolka/gba-tests/blob/a7113b67e63f83a9b321696ddd7042ccfad6c881/arm/block_transfer.asm#L461-L478), the separate empty-register-list STMDA case. Earlier first-listed/empty increment/LDM and ordinary transfers still execute before this failure. Author Thumb [230](https://github.com/jsmolka/gba-tests/blob/a7113b67e63f83a9b321696ddd7042ccfad6c881/thumb/memory.asm#L501-L514) was the first fail, full Thumb now passes. Original BIOS absent on both. This is an intentionally contained review proposal, not a complete ARM7TDMI STM correction.

**Snes9x absolute bank wrap (upstream Snes9x license).** Exact pin `5a40cd5514e63e691e39141d64267798357a1424`. First isolated LDX-only trial (two dispatch lines) moved basic 01d6 to 01db, whose author release `tests-basic.txt` is LDY $FFFF and the same mechanism. The final isolated patch changes only the 16-bit and mode-resolving slow absolute dispatches for LDX/LDY/STX/STY/TRB/TSB, from WRAP_BANK to WRAP_NONE, exactly the six absolute instruction families in [the author's #880 report](https://github.com/snes9xgit/snes9x/issues/880). No new generic memory behavior, instruction cycles, indexed or direct-page changes; 8-bit direct dispatch unchanged. This clears the entire original basic suite, and the full0027 edge behavior remains deliberately untouched, with its exact earlier failure picture. No assertion that full suite would pass or that any untested instructions/addresses are corrected.

## Native build provenance and repeat procedure

Recovered rootless cloud VM x86-64, 9 cores, 9 GiB, no Docker or device; GCC/G++ 14.2.0, CMake 3.31.6, Pillow 13.0.0, four make jobs. Use the existing `../build.py` and `../compare.py` (not a second emulator harness). The actual source recipe snapshot, locked source and vendor archive hashes were checked by `build_side`. Same documented native adapter retains upstream target-only CD decoders instead of injecting ARM64 assembly; all cases are cartridge-only. All five baseline libraries exactly match the preceding Task2 after-build hashes, not just similar source. Native library lengths and hashes:

| Provider | Before bytes | Proposed bytes | Before SHA-256 | Proposed SHA-256 |
|---|---:|---:|---|---|
| Gambatte | 927192 | 927192 | `6b875c3b1a922a8b85e7271f1ed4417fc75adbb6650803299f433f24d7beae6a` | same |
| mGBA | 3519272 | 3523368 | `32b0528c41ee41c50cf1901ea47ff469245629ac0bccb33881f1d695bd50e6b8` | `96fe0d681fc2a4a4002dd95b97e3eb9bed22bfd5b83888c8551f9a000e2514bc` |
| Nestopia | 2863736 | 2863736 | `79d29ff04be58f70330279b0a4c9905ec4674ed51f154dc4ef940bc4268bf9dc` | same |
| Snes9x | 2492384 | 2492352 | `dce881f4bcd70e18bdc9d2dd1f3b31807695b85eddc783de0bdf88d389587a2f` | `62a8e82614a58b73481584027dd54a5109141452d0be16da1a5ad222a150262a` |
| Genesis Plus GX | 6806880 | 6806880 | `284556dc503eb32696ca086bb5064858b303c0e5ef74887e0a66eb581313a9f5` | same |

Native delta +4096 bytes mGBA, −32 bytes Snes9x. No shipped ARM64/ARM32 size, cycle, latency, memory or energy claim; the mGBA added predicate and popcount may cost work and require matched performance evaluation.

To repeat, build all five native baselines from the same ref with `build_side`. Then for only mGBA and Snes9x, call the same routine, with a scratch wrapper around its `run` function applying the matching proposal after the existing source preparation call and before compilation (never edit the recipe). Example wrapper logic used:

```python
import build
original = build.run
patch_names = {"mgba": "mgba-stm-writeback.patch",
               "snes9x": "snes9x-bank-wrap.patch"}
def run_proposal(args, cwd, env, log):
    original(args, cwd, env, log)
    if args[0] == "bash" and any("cores_prepare_source" in str(arg) for arg in args):
        original(["patch", "-p1", "--fuzz=0", "--batch", "--forward", "-i",
                  patches / patch_names[args[-1]]], cwd, env, log)
build.run = run_proposal
# build.build_side(repo, ref, scratch_after, cache, 4, ("mgba", "snes9x"))
```

Here `repo`, `patches` (absolute checkout proposal dir), `scratch_after` and `cache` are absolute pathlib paths; import `build` from the checkout's accuracy folder. The actual run built baseline mGBA/Snes9x, then the other three unmodified cores, then switched only the two proposed binaries. Both proposals applied with zero fuzz. Put the same 3 byte-identical control cores in both before/after directories. Invoke existing harness:

```sh
python3 -B tools/cloud/core-accuracy/compare.py /tmp/new-proposal-comparison \
    --cache /tmp/accuracy-inputs --before-dir /tmp/before \
    --after-dir /tmp/after --jobs 4
```

Use a new output directory each time. The original inputs, options, marker readers, frame bounds and expected picture data are unchanged. Both complete run results were identical. The patch files themselves are review artifacts only; whitespace inside unified-diff context is deliberate.

## Remaining integration gate

No changes to production recipes or locks. Require owner review of the ordinary STM prewrite timing and excluded ARM S=1 banked behavior, confirm target ARM64/ARM32 matched accuracy/picture and game-performance gates including relevant IO/interrupt/save behavior, and investigate the separate ARM530 and SNES full0027 only if separately requested. No physical device run or production integration.
