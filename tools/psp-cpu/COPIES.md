# Large copies on the emulation and drawing threads

## Scene 1 on the handheld

The [second recording](PROFILE.md#the-place-in-libc-in-scene-1)
matches the large-copy loop in glibc 2.41. The function begins at
file offset `0x9c100`. A forward `memmove` can reach the same loop.
Of the 23,920 emulation samples, 2,179 fell in the loop itself.
The per-instruction rows count **samples**. They suggest stalls but cannot establish the wait
time of individual loads. No callers were recorded in that pass.

[The third recording](https://github.com/danielbuva/birdOS/blob/0388e87ae3ce76d38c4c35f4dc03d93ffc8358be/tools/psp-cpu/PROFILE.md#the-place-in-libc-in-scene-1)
uses a separate GCC 14.2 executable. Keep its offsets and denominators
together. X30 gives the return address, which can skip a tail call.
The size was recovered from X5 minus X0 while inside libc. The
recording still lacks a libc build ID.

| Thread | Return location | Samples / thread total | Common lengths in bytes |
|---|---|---:|---|
| Emulation | `GPUCommon::DoBlockTransfer` at `0x329c48` | 1,887 / 25,672 (7.35%) | 107,008, 154,112, 148,480, 106,496 |
| Emulation | `DrawEngineGLES::Flush` at `0x1f1480` | 363 / 25,672 (1.41%) | 82,116, 93,384, 84,888, 47,088 |
| Emulation | Three other returns in `Flush` | 112 / 25,672 (0.44%) | 3,498–40,960 |
| Drawing | `panfrost_dri.so` at `0x126cd0` | 2,360 / 11,873 (19.88%) | 1,509,652, 1,509,356, 1,509,076, 1,653,976 |

Each share estimates time on **one thread**. A slower call attracts
more samples. The recording gives neither the number of copies per
picture nor the alignment, pitches or address spaces of the buffers.

* The largest emulation site is the straight copy after the framebuffer
  backend declines the transfer. In this release it requires valid,
  disjoint extents and a width equal to both strides. It can be studied
  independently of pitched, overlapping and wrapping transfers.
* The four `Flush` sites together account for 475 samples. Identify
  which decoded vertices actually move, including any partial decode,
  before treating all of this as a redundant copy.
* The driver site needs symbols or a call chain to establish the API
  and buffer type. Similar sizes alone cannot prove a second upload
  or that it involves the same vertices as the emulation sites.
  Keep the two threads separate.

## Homebrew direct calls

The table sums byte counts from direct calls to `memcpy` and `memmove`
in the GLES [control](README.md). The last two columns describe the
largest caller **by total bytes** on pictures 2–16. The row for plain
samples includes the SAS copies. No audio code was changed.

| Load | Bytes on 1 | Bytes on 2–16 | Largest caller on 2–16 | Its bytes / calls |
|---|---:|---:|---|---:|
| integer | 801,863 | 292,343 | DrawEngineGLES::Flush | 99,488 / 254 |
| vector | 817,530 | 291,552 | DrawEngineGLES::Flush | 99,488 / 254 |
| skin | 1,647,721 | 8,469,186 | DrawEngineGLES::Flush | 6,600,960 / 120 |
| draws | 1,222,129 | 7,287,561 | DrawEngineGLES::ApplyDrawState | 4,445,056 / 89 |
| textures | 1,341,825 | 70,515,187 | TexCacheMap::AddRange | 66,146,928 / 3,805 |
| sas | 848,399 | 1,015,735 | SasVoice::ReadSamples | 709,280 / 885 |
| calls | 2,693,281 | 291,161 | DrawEngineGLES::Flush | 99,488 / 254 |
| geometry | 1,062,444 | 2,455,461 | DrawEngineGLES::Flush | 1,958,986 / 809 |
| vag | 806,079 | 306,519 | DrawEngineGLES::Flush | 99,488 / 254 |
| atrac | 838,726 | 675,444 | ff_atrac_gain_compensation | 122,880 / 120 |

* On the first picture of **calls**, `IRNativeRegCacheBase::Start`
  copied 2,014,208 bytes. It copies 512 and 3,072 bytes for each of
  the 562 block compilations. Three more blocks compile on picture 2.
* On **textures**, `TexCacheMap::AddRange` moved 249,440 bytes on
  picture 1. Inserting each new palette variant into a sorted array
  can shift the same entries repeatedly. Its largest single move on
  pictures 2–16 was 63,648 bytes. The [range index checks](RANGES.md)
  test the tradeoff between insertion, lookup and removal.

## Batching palette uploads

Repeating the textures trace on the detailed `--work` control gave the
same byte totals and `AddRange` counts. With [`--batch`](patches/batch.patch)
the total counts include range merging, sorting and vector growth.

| Pictures | All direct copy bytes off | All direct copy bytes on | MergeRanges bytes / calls | Largest merge move |
|---|---:|---:|---:|---:|
| 1 | 1,341,825 | 1,098,737 | 192 / 4 | 48 |
| 2–16 | 70,515,187 | 5,461,459 | 1,005,840 / 3,810 | 496 |

The largest caller by bytes across 2–16 with batching was
`TextureCacheGLES::BindTexture` (2,483,712 bytes in 84 calls, unchanged).
The number of range moves stayed high, but each moved a shorter suffix.
These results apply to the indexed grid. The handheld evidence
instead points first to block transfers.

## Coverage

[copy_report.py](copy_report.py) verifies the unstripped executable, ELF
and settings against the captured control. The [plugin](profile/copies.c)
uses the executable's entry point to relocate the two PLT addresses.
It recognizes direct A64 B and BL instructions to those stubs, including
tail calls, and reads the byte count from X2. It records aggregate counts
per call site and picture on the thread that swaps. `addr2line` names
the containing symbol, which can include inlined functions.

There are no capture readbacks in this pass. It excludes the renderer,
indirect calls, inline copies and calls made within shared libraries.
Volumes can vary with queue growth and allocation. They measure neither
time nor memory bus traffic. Use the uninstrumented timing pass for
mean and slowest host pictures.

## Counting calls at the loaded libc entry

The [earlier pass](copy_report.py) counts branches from the executable
to its PLT. `--probe --traffic` also covers register calls, transfers
from shared libraries and `memset`. On a smoke test with two copies
(one indirect), one move and one fill per picture, the direct copy
pass can see 32 of the 64 operations. The [entry trace](profile/traffic.c)
found all **64** with their exact lengths and ignored 16 extra copies
outside the windows.

The test binary publishes the actual function addresses resolved by
its AArch64 dynamic loader once before picture 1. The plugin reads the
byte count in X2 and uses X30 minus four to locate the calling instruction.
The CSV contains only executable-relative sites, libc entry offsets
and aggregates. Site zero groups all calls returning outside PPSSPP.
A tail branch can identify the enclosing caller. When entries alias,
report them together. Two different entries can also share an inner
loop. The last column counts executed libc instructions from entry
through the matching return on this leaf implementation. As in the
block trace, it assumes straight-line QEMU blocks run to completion.
A nested return with a different link register fails the pass.

| GLES textures, emulation thread | Transfers on 1 / 2–16 | Bytes on 1 / 2–16 | Instructions on 1 / 2–16 |
|---|---:|---:|---:|
| `memmove` from `TexCacheMap::AddRange` | 234 / 3,805 | 249,440 / 66,146,928 | 37,686 / 9,346,524 |

The two methods agree on this caller's byte totals. Of the later moves,
1,640 moved at least 16 KiB each and accounted for 50,704,208 bytes.
These values describe the palette grid alone.

Use a fresh build with `--traffic` in addition to the control's options.
The reader compares all ten fields across 16 pictures against the GLES
reference first, then makes a separate counting run. It reports
picture 1 and 2–16 separately, with the mean and worst host emulation
CPU sample during tracing. The plugin assigns transfers to the interval
of their entry. Softpipe is asynchronous and its rows stay separate.
Never add that thread to the totals.

```sh
python3 -B "$lab/traffic.py" --binary traffic-build/PPSSPPHeadless \
    --loads loads --plugin traffic.so --control reference-gl --only textures --out traffic-grid
```

## A separate block-transfer input

Use `"$lab/loads/build.sh" transfer-load --transfer` and pass
`--loads transfer-load --only transfer` to the runners. Leave the ten
original inputs in their own directory. The new GE list sends four
full-width rectangles with a 512-byte pitch. The heights are 209,
301, 290 and 208 rows. This gives the four lengths in the caller
recording. Choosing RAM, alternating 16- and 32-bit pixels and issuing
one of each per picture are **test choices**. The samples give no
frequencies or directions. Four more commands exercise a short
transfer, a misaligned start, different width and pitch, and overlap.

Each source changes. After synchronization the guest checks both ends
of all four long copies on the next picture and uses the results in
the next picture and signal. The full RAM comparison includes every
destination on the final picture as well. Rebuilding the default ten
ELFs gave ten byte-identical files.

On the GLES control, the libc entry trace measured the following
calls returning to `GPUCommon::DoBlockTransfer` on the emulation
thread. These sizes are exact X2 arguments, independent of the sampled
time shares above.

| Pictures | memcpy calls | Bytes | Calls ≥16 KiB | Bytes ≥16 KiB | memcpy instructions | memmove calls / bytes |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 10 | 523,136 | 4 | 516,096 | 65,468 | 3 / 1,536 |
| 2–16 | 150 | 7,847,040 | 60 | 7,741,440 | 982,020 | 45 / 23,040 |

The largest was 154,112 bytes throughout. The separate `--probe
--work --bytes --egl --vertices --layout` run counted 9,719,714
emulation instructions on picture 1 and a mean of 304,699 on 2–16,
peaking at 1,601,990 on picture 2. Three QEMU host CPU timing passes
without instruction counting gave 98.25 / 118.36 ms on picture 1 and
2.66 / 17.28 ms on 2–16 (mean / slowest, #2). Use paired runs on a
quiet system for any timing comparison.

| Renderer | `report.py --only transfer --digest` |
|---|---|
| GLES | `b1ba64e305f24313a404a4e9d72c09ae493209829ea5b3ce6e8fe7dfe0fbddb1` |
| Software | `d4d4e510cc9e7e138561778869bce3bc5fe93b09df7d9b0427a23cd2dbdddbf0` |

## Straight GE transfers

[`--transfer`](patches/transfer.patch) is a separate, default-off
experiment for the largest measured emulation caller. It leaves the
data volume unchanged. It does not replace libc, intercept other
callers or change the system's `libc_copy_ahead` setting.

The framebuffer and GPU backends still go first. Only the existing
valid, non-overlapping, full-width branch can reach the new loop.
Require ordinary RAM or the first 2 MiB of VRAM for each whole range,
16-byte alignment and a multiple of 256 bytes at least 4 KiB long.
This excludes aliases, mirrors and wrapping. In the GNU-compatible
AArch64 NEON build, prefetch the first 512 source bytes, then request
the next four lines while copying 256 bytes. Copy the last 512 bytes
without hints. Keep the original memory notifications. Everything
outside these conditions follows the old path.

### Where the instructions went

The paired entry traces found **64 → 0** large calls from
`DoBlockTransfer` over 16 pictures. All 8,257,536 bytes still moved.
The remaining six `memcpy` calls per picture totaled 7,040 bytes
and 932 libc instructions. The three `memmove` calls were unchanged.
To include the replacement loop, the table uses the whole
`DoBlockTransfer` scope on the emulation thread in separate builds
without source probes. It includes the children of the function.
Use [scopes.py](scopes.py) with `--copies --only transfer` and the
matching [audit](audit.py).

| Switch | Pictures | GE commands | Instructions, sum | Memory ops, sum | Peak instructions |
|---|---|---:|---:|---:|---:|
| Off | 1 | 8 | 6,420,223 | 2,570,488 | 6,420,223 |
| On | 1 | 8 | 6,408,369 | 2,564,753 | 6,408,369 |
| Off | 2–16 | 120 | 1,254,029 | 582,947 | 103,317 (#2) |
| On | 2–16 | 120 | 986,429 | 462,272 | 85,477 (#2) |

A simpler trial with one 64-byte chunk per iteration used six
instructions per chunk. It took 6,979,439 instructions in the same
scope on #1 and 1,014,749 on #2–16. GCC 14.2 emitted 23 instructions
per 256 bytes for the retained loop. Both include prefetches. A
multi-register load or store counts as one instruction even when
it takes many cycles. The same data must cross the cache. Neither the
instruction reduction nor the chosen hint distance establishes an
A53 win.

### Cost per picture

The [paired runs](PAIRED.md#straight-ge-copies) repeat this
comparison on the executables without source probes.

Detailed runs with the original probes and three separate host CPU
timing passes, excluding the softpipe thread. The last column gives
the mean and slowest emulation-thread sample in ms. The first
software-rendered picture got **more expensive** by instruction
count. Most of the later software difference comes from [which
thread ran the tiles](COUNTS.md#why-the-software-renderer-varies-between-runs).
The later GLES host timing also regressed in these runs.

| Renderer, switch | Pictures | Mean instructions | Peak instructions | Mean memory ops | CPU ms mean / slowest |
|---|---|---:|---:|---:|---:|
| GLES off | 1 | 9,719,714 | 9,719,714 | 3,500,579 | 98.25 / 118.36 |
| GLES on | 1 | 9,701,843 | 9,701,843 | 3,492,511 | 76.96 / 96.54 |
| GLES off | 2–16 | 304,699 | 1,601,990 (#2) | 105,155 | 2.66 / 17.28 (#2) |
| GLES on | 2–16 | 286,866 | 1,584,241 (#2) | 97,111 | 3.22 / 28.55 (#2) |
| Software off | 1 | 9,525,894 | 9,525,894 | 3,601,571 | 44.45 / 60.12 |
| Software on | 1 | 10,152,007 | 10,152,007 | 3,888,142 | 36.96 / 46.81 |
| Software off | 2–16 | 1,260,272 | 1,508,102 (#2) | 439,123 | 2.07 / 8.00 (#2) |
| Software on | 2–16 | 972,153 | 1,098,821 (#12) | 344,892 | 1.72 / 5.86 (#2) |

Both renderers retained the control digests above. The independent
audit checked 160 buffers per renderer and detected a fault in each
of the ten fields. Run
`"$lab/profile/check-transfer.sh" source-with-transfer check-out`
with the AArch64 compiler and QEMU set up as for the control. Its
guard pages and read-only source cover size, alignment and address
boundaries. The extracted loop matched libc on 143 eligible copies,
took 81 fallbacks and issued 281,168 in-range hints in a second
instrumented copy. Flipping the final byte of the 107,008-byte
destination triggered the comparison. A handheld profile would still
need the fraction of transfers that qualify, their source and
destination regions, cache misses, cycles, waits and worst picture.

## Why picture 1 varies on the transfer input

Two runs of the same GLES control gave 6,420,223 and 8,119,684
instructions **inside** `DoBlockTransfer` on picture 1. The two
calls to `FormatMemWriteTagAt` accounted for 6,346,808 and 8,046,269
respectively. Subtracting those and the six `NotifyMemInfoCopy` calls
(1,512 instructions) left 71,903 in both runs. This makes a single
first-picture comparison of the inclusive counts unreliable.

Use a fresh [plugin build](profile/build.sh) and the matching
[external audit](audit.py) of the uninstrumented executable for
each build. Repeat into a different output directory each time.

```sh
python3 -B "$lab/scopes.py" measure --only transfer --meminfo \
    --binary raw-build/PPSSPPHeadless --plugin scopes.so \
    --control transfer-gl --loads transfer-load --audit raw-transfer-audit \
    --out transfer-scopes
python3 -B "$lab/scopes.py" report transfer-scopes
```

The two tag requests are from the pitched and overlapping commands.
A write-tag lookup can drain pending memory events when a pending
address range overlaps the lookup. `FlushPendingMemInfo` takes the
batch under a lock. `MemSlabMap::Mark` can then rebuild the index
of address slices in `FillHeads`. A separate `FlushMemInfo` thread
can also drain this queue. We count only the work in the measured
emulation-thread calls. The runs leave memory tracking intact.

The [reader](scopes.py) checks the nesting, eight GE commands,
two tag requests and six copy notifications per picture. Tag
includes the flush, map changes and index updates. Subtract tag
and copy notifications **once** from the inclusive GE count.
The remainder includes validation, other notifications, framebuffer
work and copies. It is not a measurement of the copy loop alone.
The [host tests](test.py) reject missing or extra calls, wrong
parents and impossible nested instruction or memory totals.

### Four repeats per build

Reverse the order of the four builds on alternate repetitions.
Use the same transfer ELF on GLES. Each range below is the
minimum and maximum of the four sums. The first two control runs
described above were separate from these 16 traces.

| Build, picture 1 | GE instructions | In tag | Mark calls | FillHeads calls | In FillHeads |
|---|---:|---:|---:|---:|---:|
| Off | 6,415,665–6,995,391 | 6,342,250–6,921,976 | 47–52 | 71–79 | 6,307,305–6,883,415 |
| `--transfer` | 6,408,369–8,101,844 | 6,352,794–8,046,269 | 51–54 | 77–83 | 6,315,068–8,006,039 |
| First 24 | 6,402,471–8,101,932 | 6,346,808–8,046,269 | 50–54 | 75–83 | 6,309,919–8,006,039 |
| First 25 | 6,408,457–8,101,932 | 6,352,794–8,046,269 | 51–54 | 77–83 | 6,315,068–8,006,039 |

On pictures 2–16 the two tag requests per picture took 151,094
instructions in total on every run. This included 198 map updates
and 212 `FillHeads` calls costing 26,972 instructions. The six
copy notifications took 1,512 instructions per picture throughout.

| Build | Pictures | GE commands | Remaining instructions | Remaining memory operations | Peak remaining instructions |
|---|---|---:|---:|---:|---:|
| Off | 1 | 8 | 71,903 | 34,998 | 71,903 |
| `--transfer` | 1 | 8 | 54,063 | 26,953 | 54,063 |
| First 24 or 25 | 1 | 8 | 54,151 | 27,025 | 54,151 |
| Off | 2–16 | 120 | 1,080,255 | 525,390 | 72,017 (#16) |
| `--transfer` | 2–16 | 120 | 812,655 | 404,715 | 54,177 (#16) |
| First 24 or 25 | 2–16 | 120 | 813,975 | 405,795 | 54,265 (#16) |

The isolated change removed exactly 17,840 instructions and
8,045 memory operations in the remainder **on each of the 16
pictures** in all four comparisons. That agrees with the later
inclusive difference of 267,600 instructions. A few different
updates to the memory index on picture 1 can hide or reverse the
direction of this result in the whole picture. Keep that work in
the overall totals and measure its contribution separately.
