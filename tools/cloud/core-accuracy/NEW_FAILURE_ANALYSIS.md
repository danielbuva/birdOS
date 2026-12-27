# Two later accuracy failures

**Analysis, with existing host evidence.** Task L, birdOS #5. Source checked at main
`1f82c2087498449f79239628aca74a1531e4eba5`; the diagnostic runs below are
the previously reported G and H host results, not new ARM64 runs. The
source arithmetic is a derivation, not an emulator benchmark. No core,
recipe, pin, diagnostic reader, state format or production setting changed.

| Case | Existing host evidence | Classification | Upstream remedy |
|---|---|---|---|
| DMG Mooneye TIMA reload | H, six terminal 42 bytes; actual DMG 8 KiB RAM | Genuine hardware-timing discrepancy, not the earlier CGB setup issue | No fix found in the inspected libretro tip; a related Gambatte fork has a divider-reset implementation worth comparing |
| GBA empty-list STMDA | G, ARM 522 advances to 530 with the earlier contained proposal | Genuine GBA core accuracy discrepancy for observed undocumented ARM7TDMI behavior | Existing birdOS broader trial addresses exact arithmetic; not enabled; upstream inspected implementation still differs |

## DMG timer: not setup

The H run initially asked for Color mode with a monochrome-header test
and no external boot ROM. Gambatte actually selected DMG. An explicit GB
run, with bootloader disabled, reproduced the same failure, actual 8 KiB
system RAM, terminal PC 4ab4 and six 42 register bytes. The separate
native-CGB SameSuite case has 32 KiB system RAM and passes. Neither
demonstrates the timer behavior on CGB. The diagnostic itself is an
MIT-licensed original program, not a commercial game.

[Mooneye TIMA reload at immutable author revision
31510e12](https://github.com/Gekkio/mooneye-test-suite/blob/31510e12eea6286d36eea060a6adde755e1067aa/acceptance/timer/tima_reload.s#L25-L115)
identifies the test as passing DMG, MGB, SGB, SGB2, CGB, AGB and
AGS hardware in the author's tests. It sets TIMA and TMA to FE, selects
the 64-clock increment period, writes DIV repeatedly to establish phase,
and reads at six different offsets. The author's overflow model has one
four-clock zero window before copying TMA, without shifting the regular
increment period. The exact register assertions and the existing host
observation are:

| B | C | D | E | H | L |
|---|---|---|---|---|---|
| FE | FE | FF | 00 | FF | 00 |
| FF | FE | FE | FE | FE | FF |

The first row is expected. The second is the values displayed by the
diagnostic before reporting its genuine failing completion marker. See
[WIDE.md](WIDE.md) for its independent reader, input manifest and repeat
hashes; the author completion protocol is in the
[author README](https://github.com/Gekkio/mooneye-test-suite/blob/31510e12eea6286d36eea060a6adde755e1067aa/README.markdown).
No compatibility threshold was changed.

**Verified in source: separate timer phase.** The pinned Gambatte
`6924c76ba03dadddc6e97fa3660f3d3bc08faa94`
[DIV write (709–712), TIMA/TMA/TAC writes (713–722)](https://github.com/libretro/gambatte-libretro/blob/6924c76ba03dadddc6e97fa3660f3d3bc08faa94/libgambatte/src/gambatte-memory.cpp#L709-L722)
resets just the exposed DIV accumulator and timestamp; it never notifies
Tima. Reads of DIV and TIMA likewise use separate mechanisms
([544–554](https://github.com/libretro/gambatte-libretro/blob/6924c76ba03dadddc6e97fa3660f3d3bc08faa94/libgambatte/src/gambatte-memory.cpp#L544-L554)).
[Tima update (71–99)](https://github.com/libretro/gambatte-libretro/blob/6924c76ba03dadddc6e97fa3660f3d3bc08faa94/libgambatte/src/tima.cpp#L71-L99)
uses elapsed time from its own timestamp; [setTac (122–150)](https://github.com/libretro/gambatte-libretro/blob/6924c76ba03dadddc6e97fa3660f3d3bc08faa94/libgambatte/src/tima.cpp#L122-L150)
aligns its phase to the absolute cycle counter. The DIV reset therefore
cannot restart the timer's selected divider phase or account for a
falling edge induced by that reset. The author diagnostic deliberately
uses that reset before each sample: this is a concrete model discrepancy,
**not yet an isolated explanation for each of the six mismatched
samples**. In particular, do not conclude that changing the reload
constant from three to four is sufficient: register sampling, IRQ
scheduling and write-during-reload behavior are also part of the model.
The birdOS Gambatte-state patch changes the timestamp written by
serialization only, while its link patch touches serial events. Neither
alters this divider write or timer-update path (the diagnostic reads
serialized completion state but never reloads it).

At current inspected upstream libretro tip
[`5ab5012179b54dd2f8c142f324d3e714c98cecac`](https://github.com/libretro/gambatte-libretro/commit/5ab5012179b54dd2f8c142f324d3e714c98cecac),
[DIV 812–818](https://github.com/libretro/gambatte-libretro/blob/5ab5012179b54dd2f8c142f324d3e714c98cecac/libgambatte/src/gambatte-memory.cpp#L812-L818)
and [timer 71–99](https://github.com/libretro/gambatte-libretro/blob/5ab5012179b54dd2f8c142f324d3e714c98cecac/libgambatte/src/tima.cpp#L71-L99)
still use that model. A scoped search of libretro/gambatte-libretro
issues for TIMA and Mooneye found no applicable correction; this is not
a claim about every fork. A related source is
[Gambatte-Speedrun at 5a41a68c](https://github.com/pokemon-speedrunning/gambatte-core/blob/5a41a68c25402421fb1983ddadc9faf2418ddb0f/libgambatte/src/tima.cpp#L134-L181):
its timer owns DIV phase, rephases on reset and the memory path
[explicitly calls that reset](https://github.com/pokemon-speedrunning/gambatte-core/blob/5a41a68c25402421fb1983ddadc9faf2418ddb0f/libgambatte/src/memory.cpp#L914-L926).
That is a concrete reusable source direction, **not a verified fix for
this ROM**. The fork also changes other timing and saved state behavior;
its README notes boot ROMs for timing parity. Do not import it wholesale
or obtain protected firmware to make a test pass. As a distinct
reference implementation, [SameBoy's divider and timer state machine
at ea667ad7](https://github.com/LIJI32/SameBoy/blob/ea667ad79aa28409f034b1fd6da7304e1844750d/Core/timing.c#L195-L315)
explicitly models falling edges of a shared counter, and
[returns the zero window](https://github.com/LIJI32/SameBoy/blob/ea667ad79aa28409f034b1fd6da7304e1844750d/Core/memory.c#L669-L675).
Its [DIV write](https://github.com/LIJI32/SameBoy/blob/ea667ad79aa28409f034b1fd6da7304e1844750d/Core/memory.c#L1583-L1586)
uses that same counter. This is a comparison of structure, not a pass
claim or a proposal to replace Gambatte.

Next isolated test: log the cycle counter, divider phase, TIMA,
TMA, TAC and scheduled interrupt at each of the author's six reads;
compare the four timer frequencies and their DIV-trigger tests, then
the TIMA and TMA write-during-reload tests, normal/double speed, and
save/load crossing the overflow window. Require exact author markers
without unrelated accuracy regressions, unchanged save compatibility,
and measured cost of the existing ordinary path. Hold any patch until
that is done. Source evidence alone does not justify modifying the
timer.

## GBA empty register-list decreasing transfers

The original jsmolka MIT ARM test reports 522 for the ordinary
later-listed base issue, covered by the [G proposal](patches/README.md).
After applying it, the same test reports 530; all previous assertions
passed. [Author cases 530–532](https://github.com/jsmolka/gba-tests/blob/a7113b67e63f83a9b321696ddd7042ccfad6c881/arm/block_transfer.asm#L460-L513)
execute the empty-list opcodes directly. Case 530 requires a PC word at
base - 0x3c and final base - 0x40; case 531 requires the word at
base - 0x40 and the same final base; case 532 requires the word at
base + 4 and base + 0x40. These are observable behaviors of the GBA's
processor, not an architectural guarantee for arbitrary ARM processors.
The ARM7TDMI-S Data Sheet [instruction-set description, page 4-37](https://csbio.unc.edu/mcmillan/Media/arm-instructionset.pdf#page=37)
excludes the empty list; [GBATEK's ARM block-transfer description](https://rust-console.github.io/gbatek-gbaonly/)
records the ARMv4 empty-list special case. The diagnostic is deliberately
testing the console's actual behavior outside that ordinary instruction
contract. It is not a BIOS or reader discrepancy.

**Verified source derivation.** Pinned mGBA
`0756cfb071bf1031b60777cfa02efa360a015c32`
[dispatch (438–469)](https://github.com/libretro/mgba/blob/0756cfb071bf1031b60777cfa02efa360a015c32/src/arm/isa-arm.c#L438-L469)
captures the base, calls the multiple-transfer memory function and uses
its returned address for the requested write-back. In
[empty-list store loop (1568–1574)](https://github.com/libretro/mgba/blob/0756cfb071bf1031b60777cfa02efa360a015c32/src/gba/memory.c#L1568-L1574),
one PC word is stored, then the address advances 64 bytes.
[Decreasing start (1613–1624)](https://github.com/libretro/mgba/blob/0756cfb071bf1031b60777cfa02efa360a015c32/src/gba/memory.c#L1613-L1624)
and [return adjustment (1675–1683)](https://github.com/libretro/mgba/blob/0756cfb071bf1031b60777cfa02efa360a015c32/src/gba/memory.c#L1675-L1683)
both use a population count of zero for an empty list. For word-aligned
base B in ordinary work RAM, this yields:

| Empty-list mode | Pinned store address | Pinned returned base | Expected store address | Expected base |
|---|---:|---:|---:|---:|
| IA | B | B+64 | B | B+64 |
| IB | B+4 | B+64 | B+4 | B+64 |
| DA | B+4 | B+64 | B-60 | B-64 |
| DB | B | B+64 | B-64 | B-64 |

For DA: count zero produces start B+4 and the special transfer
adds 64; the closing subtraction of four gives B+64. Treating the
effective count as 16 for that decreasing address calculation gives
start B-60 and closing adjustment 68, yielding B-64. DB's before
adjustment moves the store one extra word down; its undo preserves
the same returned base. Both assertions in case 530 can therefore
fail for the pinned core, and the wrong address alone is sufficient.
This is independent of the older ordinary nonempty write-back bug.
The same count discrepancy is visible in GBALoadMultiple
([1484–1503](https://github.com/libretro/mgba/blob/0756cfb071bf1031b60777cfa02efa360a015c32/src/gba/memory.c#L1484-L1503),
[1557–1565](https://github.com/libretro/mgba/blob/0756cfb071bf1031b60777cfa02efa360a015c32/src/gba/memory.c#L1557-L1565));
this is not a new execution result. Existing active birdOS mGBA source
preparation patches do not alter these count calculations, and the
G proposal only touches nonempty ordinary STM.

Upstream's [0.8.0 change log](https://github.com/mgba-emu/mgba/blob/40d1a94731b08aecf6626a2159aca21f0871985a/CHANGES#L895)
explicitly records an incomplete earlier correction for empty-list
write-back. [0.9.1](https://github.com/mgba-emu/mgba/blob/40d1a94731b08aecf6626a2159aca21f0871985a/CHANGES#L463)
fixed a different empty-list CPSR-restoration problem, [#2127](https://github.com/mgba-emu/mgba/issues/2127).
[#3062](https://github.com/mgba-emu/mgba/issues/3062) is still open,
but describes nonempty later-listed base ordering, not case 530.
The inspected libretro master still equals the original pin. The
canonical [mGBA master 40d1a947](https://github.com/mgba-emu/mgba/blob/40d1a94731b08aecf6626a2159aca21f0871985a/src/gba/memory.c#L1605-L1683)
contains the identical memory.c blob
`aa01fdcc7d6ae5ecdf8753efc63b3a60a1e8d3dc`, including the zero
population count. No applicable completed upstream fix was found in
these exact inspected sources or a scoped issue search.

**Do not duplicate birdOS's existing trial.** The owner's
[31db915a6 trial](https://github.com/danielbuva/birdOS/commit/31db915a606504f2159b77419df4c00224ff3dee)
already takes the G proposal further; its
[mgba-lists.patch](https://github.com/danielbuva/birdOS/blob/31db915a606504f2159b77419df4c00224ff3dee/tools/system/mgba-lists.patch)
uses 16 for an empty decreasing load or store list and leaves ordinary
nonempty counts unchanged. The commit reports passing the complete
ARM, Thumb, memory and BIOS author programs on its ARM64 trial.
That is the owner's reported evidence, not an independent result from
this task. [b236575e](https://github.com/danielbuva/birdOS/commit/b236575e)
backs out activation until a handheld has played it. No extra proposal
is necessary here. Task K's independent cross-build run was blocked
by cloud VM recycling after a signed Debian cross-compiler smoke
program ran under QEMU; no ARM64 diagnostic or instruction-count
result is available from K. Existing G/H native host evidence is
unchanged. This report does not activate the trial or change its
hardware and performance review requirement.
