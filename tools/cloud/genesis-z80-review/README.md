# Genesis Plus GX Z80 ordinary opcode cost cache (guest review)

**Experimental / unselected.** Board #5, owner decision 8038773305.
Source-only patch to prepared Genesis Plus GX, **no active recipe, serializer,
state format, runtime or release change**. Off-default preprocess equality:
401045 bytes in this replay. The macro is BIRD_Z80_CYCLE_CACHE. Keep off
until optimizer owner decides. Original core license applies to the patch.

Locked e48a37173350b5aec2a6431add7c1a625d1f28bf, source archive
183f55d4784b6f38a0021cb13e8373318923bfc2e8109e0437f70b14a18372fa,
actual cores_prepare_source including vendor/state/pixels/start/disc transforms.
GCC 14.2 ARM64 rootless, -mcpu=cortex-a53 -O2, two-pass ordinary PGO
111 nonempty gcda each, explicit GIT_VERSION e48a371, actual fixed preferred
link base and packed relocations from cores.sh. This rerun's matched ELF
hashes differ from the previous round (do not silently associate old
modeled numbers with these artifacts):

* baseline b1214163a3f68e7ade85550c2fcd6f1065f1fbcaf8c571d2233c835ce3137523
  (3812896 bytes)
* candidate 64f7032d9a249b91bcce08e0dcfe9dc9f470734144bb733277c834d7d8e83b55
  (3813120 bytes)
* unchanged-source/objects layout control
  c9318bc28c94190fb3570c4652255bb785ec06193b62da0c3bdf9530eff3b469.

Actual Frame.md and Frame.sms, project-authored test inputs, rebuilt by
frame_roms.py; hashes b9e45c42d41d94ee4e838a3f6dc201f4cc37050998b46f4bea475555679ab5a5
and 47371673287415d6670cd8d665e0f89b210281b30e51368bad9e5684f0c4e5fa.
Earlier numerical search: three ordinary-cost forms; one million cases
each, matching registers, memory and last-fetch; selected guarded form
-14.17% HALT/-8.84% mixed isolated estimate. See board 8035602627,
8035753716. That evidence is separate from today's whole-core run.

## All four owner conditions

1. [fields.tsv](fields.tsv) enumerates the 54 member names, 24
   YM2612.CH[c].SLOT[s].DT (six channels, four operators each) and
   30 YM2612.CH[c].{connect1,connect3,connect2,connect4,mem_connect}
   (five per channel), **not a list of guessed file offsets**.
2. Baseline/candidate MD states: equal length 1036288; exactly **108
   differing raw bytes**, in those 54 words (+0x210 each), every
   other byte equal. SMS raw equal. The comparison requires actual
   per-word target validation against exact matching ELF symbols,
   saved detune index and ALGO before excluding anything. One
   ordinary emulated RAM byte changed in a disposable copy fails the
   comparator; no normalized state output or changes to the loader.
3. Pinned [ym2612.c struct declarations](https://github.com/libretro/Genesis-Plus-GX/blob/e48a37173350b5aec2a6431add7c1a625d1f28bf/core/sound/ym2612.c#L497-L561):
   [YM2612SaveContext](https://github.com/libretro/Genesis-Plus-GX/blob/e48a37173350b5aec2a6431add7c1a625d1f28bf/core/sound/ym2612.c#L2249-L2269)
   copies the struct then explicitly serializes 24 detune indices.
   [YM2612LoadContext](https://github.com/libretro/Genesis-Plus-GX/blob/e48a37173350b5aec2a6431add7c1a625d1f28bf/core/sound/ym2612.c#L2218-L2247)
   copies the struct, immediately sets every SLOT.DT from its index
   then calls setup_connection for all six channels.
   [setup_connection](https://github.com/libretro/Genesis-Plus-GX/blob/e48a37173350b5aec2a6431add7c1a625d1f28bf/core/sound/ym2612.c#L866-L953)
   sets the four connections and delayed-sample destination for each
   valid ALGO, including null special marker for 5. Thus every named
   word is recomputed before the context load returns; no general
   exception for other pointer-like data, padding or state fields.
   The comparison is about this exact known MD YM2612 path only,
   NOT YM3438 or arbitrary states/ABI versions.
4. Unchanged baseline source and compiled objects, one link command
   only, with .bss start moved +0x10000 (0x1000370df0→0x1000380df0)
   while text preferred address and .data stay unchanged. Raw MD
   difference is 54 bytes in the same 54 named words, all +0x10000,
   every other byte equal. This is an independent layout control,
   not an optimizer change. Both directions and both self-load
   controls pass. All three MD ELF/state combinations (9×600 frames),
   plus baseline/candidate SMS (4×600), full observer logs exact.
   Separate 3000+3000 MD/SMS baseline/candidate replay rows and
   60-frame write continuations match, including picture, audio,
   inputs and the ordinary memory witnesses.

State hashes (not published state files):
MD baseline a48b98efcf167676542e29cbc89ed118ef4c0f06ec21e82b6d043d57a2619f1b,
candidate 96d83b8b2990b9e6a888d2b28e77022650382f2f2533293afb2c9ff5f6454426,
unchanged layout 7f22688cf94657c8755a27f3304e61ac6f345c536501d54869c669f0979e02a2.
SMS both cf69e43a471ab3eb3e696c5281ed02c559d21dfe5ed0e0fb7d17480852a48003.

The strict raw-byte stop is kept in the report: MD states are **not**
raw-equal. The owner approved this separately validated named-field
comparison for review; it is not a production acceptance relaxation.

## Guest model (not a handheld measure)

Same matched ELFs, QEMU 10.0.13 from signed Debian source, unmodified
cycles.c (34 controls plus attribution), 600 observed frames from reset.
Core-only cycles sum mapped ELF lines; exclude observer and libraries.

| Core/workload | Baseline | Candidate | Change |
|---|---:|---:|---:|
| MD core | 1422910639 | 1406247370 | -1.171% |
| SMS core | 647292088 | 574581666 | -11.233% |
| Both, weighted | 2070202727 | 1980829036 | -4.317% |
| MD z80_run | 179496110 | 159432588 | -11.178% |
| SMS z80_run | 345810820 | 275267539 | -20.399% |

**SMS attribution:** z80_run accounts for 70,543,281 fewer estimated
cycles out of 72,710,422 net core reduction (97.019%); remainder 2,167,141.
MD z80_run saves 20,063,522 but the core net is only 16,663,269; other
attributed functions collectively cost more. This is a modeled
function attribution, not hardware elapsed time or energy. The original
model round was MD -1.28%, SMS -11.22%, aggregate -4.38%, from different
ELFs. No candidate selected. All profile rows match.

## Repeat

From a clean rootless checkout, source cores.sh and use
cores_vendor_inputs and cores_prepare_source with the exact locked core
archive/vendor source. Apply z80-cycle-cache.patch to the prepared
candidate only. Use Makefile.libretro, usual cores.sh flags with
BIRD_Z80_CYCLE_CACHE for candidate only, -fprofile-generate and
-fprofile-use with partial training, train Frame.md and Frame.sms
(play 60 600 0) exactly as cores.sh. Check PGO training rows and
the default preprocessed source equality without the switch.
Repeat ordinary observer play 0 3000 0, write 3000 60 0 STATE,
and read 0 600 0 STATE independently for both readers and writers.
For unchanged control, keep baseline objects and use the same link
command with a distinct output and
-Wl,--section-start=.bss=0x1000380df0 (this address is specific to the
measured layout; check readelf to ensure the control is nonoverlapping).
No source change and no relinking for candidate execution after save.

Generate the exact ABI layout probe locally:

    python3 layout_check.py PREPARED_CORE/core/sound/ym2612.c > probe.c
    aarch64-linux-gnu-gcc probe.c -o probe
    qemu-aarch64 -L SYSROOT probe

Expected SLOT 80 CH 400 YM 3576 DT 0 ALGO 320 OPN_dt_tab 2444;
connect1 336 connect3 344 connect2 352 connect4 360 mem_connect 368.
Run the read-only compare on the original local diagnostic artifacts:

    python3 compare_ym.py BASE.md.state BASE.so CAND.md.state CAND.so
    python3 compare_ym.py BASE.md.state BASE.so CONTROL.md.state CONTROL.so

Compare all other bytes exactly, reject any unknown field; no program
writes a state or changes production serialization. The existing
cycles.py build/report and mapped cycles.read() supply the table.
Needs optimizer review, actual game/device acceptance and any persistence
policy decision. No physical or release claim.
