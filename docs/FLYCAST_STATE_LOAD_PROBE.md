# Dreamcast state-load translation probe (experimental, unselected)

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

Evening board task 3. The observed approximately 20-second sound disruption
on a handheld is a target, **not** a cloud measurement. This review adds an
actual compile diagnostic, original content and matched state-replay tests.
It does not keep any translated code alive yet. All existing reset,
verification, protection, linking, save-format and memory ownership paths
remain unchanged. Do not select the diagnostic in ordinary builds.

## What upstream already does

PPSSPP 2.0 ([30ac244](https://github.com/hrydgard/ppsspp/blob/30ac244e064748164c2ea4a135a597761aa1ab63/Core/SaveState.cpp#L288-L331))
compares unchanged previously loaded module ranges when restoring RAM and
uses its existing JIT invalidation machinery. It retains only applicable
same-process translations and still clears when specialization changes or
restore fails. It does not carry native code across launches.

Pinned Flycast2021 `603814c9f73b773c455d9a497f389d2f93a257fd` differs. Its
`retro_unserialize` stops/locks the threaded emulator, flushes ARM7 and
MMU state, then `bm_Reset` removes old RAM page protections before
`dc_unserialize` restores RAM, CCN, CPU context and translations. The later
`mmu_set_state` and `sh4_cpu.ResetCache` reset the ARM64 mainloop, dispatch
lookup, native block metadata and links. Current upstream
[6c97987](https://github.com/flyinghead/flycast/blob/6c97987589022eb883dcdc02c02ed69f1c44d247/core/emulator.cpp#L904-L925)
still resets after state load. Protected blocks in this version can fold
ordinary same-page data into their generated code (`core/hw/sh4/dyna/ssa.h`),
so opcode equality alone does not establish translation validity. Address
context, specialization, page protection, code linkage and cache ownership
must all be independently correct. Don't copy PPSSPP's module-range check
as a Flycast reset replacement.

## Implementation and evidence

`tools/system/flycast-state-load-probe.patch` is an unselected diagnostic
compiled with `-DBIRD_STATELOAD_PROBE`. It reports state-copy, old-page
unlock and MMU/reset phases, snapshot and compare overhead separately, and
actual compilation attempts/duration over the next 120 frontend calls
(not unique frames). Before load it copies only backed RAM pages of
ordinary non-MMU protected non-temporary blocks, once per page. After load
it compares the exact full bytes of the same backing and reports counts
only. A changing or unsupported backing is not a match; allocation failure
leaves the normal full reset untouched. These counts are an upper bound on
possible reuse, not an admission decision. The macro-off build has no
probe symbols. A lock protects diagnostic counters across frontend/CPU
threads; no new code runs in the ordinary recipe.

**Source:** locked tar SHA-256 `8aa94bdd669bab05a10ff03c8a977eccd41a30063271da3f81a7a50b1a72f4ca`,
ROCKNIX 3e4ee585 vendor GCC14/platform patches, all three birdOS lock/range/
ahead patches and exact option-identity/postprocess source edits (postprocess
SHA matched `53c6c56a…`). Probe adds five source files/changes; zero-fuzz
against the prepared affected files. Host GCC14.2 `platform=unix ARCH=x86_64`
with GLES2 / software EGL (not production H700 flags) linked entire core
independently and retained macro-off control; both loaded through existing
`tools/a53/core-probe.c` metadata entrypoint. Probe/control hashes
`1c5c8323…` / `7afd00c4…`; no binaries published. Actual changed blockmanager,
driver and libretro source also compiled using Debian GCC14.2 ARM64,
`platform=H700`, selected platform patch and A53 recipe flags. No canonical
ARM64 full link claim. Host and real QEMU ARM64 (`virt`, Debian Linux6.12.117)
standalone page-equality test passed ten ordinary groups, including changes
inside the code range, elsewhere on its backed page, and an unrelated page.

The separate original GDI fixture builds SH4 assembly using binutils and
writes an ordinary synthetic data disc; no game/BIOS copy. Flycast uses its
own HLE BIOS and llvmpipe software GLES. In the same title/process the
fixture runs a routine, saves A, changes the routine through ordinary
emulated program activity, saves B, restores A and warms it, then restores B.
The host test verifies the restored routine word and monotonic content
counter from both valid states. No malformed state or cache protection
changes. The latest macro-on vs macro-off run, independent temporary
profiles, produced identical four phases:

| Phase | Counter | Audio batches | Samples | PCM hash |
| --- | ---: | ---: | ---: | --- |
| Original | 6,686,063 | 11 | 5,632 | `efb0dcbe39ad0325` |
| Restore A and run 120 | 106,988,671 | 172 | 88,064 | `bbf80a53989da325` |
| Restore B and run 120 | 220,669,454 | 173 | 88,576 | `d62eeb1363aa4325` |
| Warm no-load 120 | 421,274,446 | 173 | 88,576 | `d62eeb1363aa4325` |

The probe observed 5/5 matching captured block ranges at A, then **3/4**
matching at B, with just 1 of 2 protected backed pages matching. Thus the
ordinary changed-code page is not counted as identical; actual native
translations are still always discarded. Both restores recorded 4 compile
attempts in the next 120 calls. On this tiny host scene, state copying
3.3–4.5 ms and MMU/reset 0.08–0.10 ms; four compiler attempts total about
0.16–0.28 ms. Snapshot/compare cost was measured separately (4–8 KiB copied).
The whole-window PCM happens to be **silent**: these equal callback bytes
and counts do not establish audible recovery. First-batch and longest-gap
host timestamps are retained in the harness output; they vary on this VM
and are not device latency. The original fixture is not a commercial game
or a representative SH4 working set.

## Reproduce / next decision

Use the ordinary pinned preparation and apply the patch only in disposable
source; build with and without `BIRD_STATELOAD_PROBE` into separate outputs.
This is a review tool, not a config toggle or a second installed build.

```sh
c++ -std=c++11 -O2 -Wall -Wextra -Werror -I FLYCAST/core/hw/sh4/dyna \
    tools/cloud/flycast-state-page-check.cpp -o /tmp/bird-page-probe
/tmp/bird-page-probe
python3 -B tools/cloud/check-flycast-state-load.py PROBE_SO FLYCAST --control CONTROL_SO
```

The host fixture requires SH4 binutils, libretro headers and software EGL;
optional flags supply specific tool/header paths. It generates all content
in a disposable directory and checks actual restored progress and PCM.

**Remaining, needs-owner-review:** compare a representative existing lawful
warm gameplay state using the same normal clock and scene, with paired
no-load or pause-only control and cold process resume separately. Count
first audio batch, longest inter-batch gaps and return to normal cadence
across the first 30 seconds, alongside compile counts, emulated speed
and correct audio/state output. Fewer compilations alone do not prove
recovery (frontend audio queue and renderer may also contribute).
Only after the actual cost and candidate coverage are known should the
owner test selective reuse with exact dependency and context identity,
fully coherent block links, dispatch entries and memory protections,
ordinary changed-code and mode/fallback cases, and identical interpreter/
JIT behavior. The full-reset oracle remains authoritative. No new state
compatibility promise, no physical results and no fix for the 20-second
symptom claimed here.

## Repeated transaction gate (host, 2026-12-24)

Verified pinned selected source plus the unselected probe applies without
fuzz. The existing page test now also exercises 4,096 deterministic
independent captures on the same ordinary RAM allocation, including one
changed byte per captured page, a prior positive comparison, and a
cold/failed transaction followed by a fresh snapshot. Every changed
page is rejected by the diagnostic and prior successes are cleared.
Native GCC 14.2 with warnings-as-errors and ASan/UBSan (leak detection
disabled in the restricted VM) both pass. This is a test of read-only
diagnostic evidence, not evidence that any block may execute after load.

The selected restore owns more state than the backed bytes. Before a
live retention experiment, require a coordinated, independently reviewed
translation-validity contract covering context, normal invalidation,
ownership, failure and synchronization. The present probe deliberately
does not certify those facts. Keep the existing reset, all normal checks
and protection boundaries. No retained native execution, no production
switch, no sound-stutter or latency claim from these host checks.
