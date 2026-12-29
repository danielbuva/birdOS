# Matched checks at birdOS revision `f40c4cd67`

The control and candidate use the provider from `f40c4cd67`,
merged in `b89ccd283`. The control has no performance changes.
The candidate has 27. The [current provider](../system/providers.sh)
includes the combined changes through [psp-speed.patch](../system/psp-speed.patch).
The numbers below describe the matched comparison before that
integration. See [which build was measured](README.md#which-build-was-measured).

## Reproduce the builds

Use the [toolchain and release archive](README.md#build-the-control)
for PPSSPP 2.0.2. The archive SHA-256 is
`e3d26045861453796908c3319fef7e2ffd55ebe8af269b8dfc903f1206849462`.
To reproduce these exact inputs use the repository at `1ce70c46a`,
which contains the lab with that provider. Its [preparation script](https://github.com/danielbuva/birdOS/blob/1ce70c46a/tools/psp-cpu/prepare.sh)
applied four patches and copied nine headers. With the current
[prepare.sh](prepare.sh), the commands compare the newer provider.
Start from an empty tree for each configuration. We
compared the complete prepared trees before applying the lab
switches. This also checks files that the lab patches never touch.

The example uses the `lab` directory from the README and Bash arrays.
Use the same target compiler for `CXX` and the CMake toolchain.
Build the control and candidate with the same link order and
test support. For the [byte comparisons](README.md#exactness),
also build the pair with the three additional capture switches.

```sh
experiments=(
    --normals --positions --colors --bounds --flush --batch --extent
    --link --indirect --dot --bones --depth --clut --neonhash --shaderkeys
    --context --sysregs --entry --miss --mapped --decode --transfer
    --timeout --dispatch --vertexstep --rects --project
)
for version in off on; do
    options=()
    if [[ $version == on ]]; then options=("${experiments[@]}"); fi
    for kind in plain capture; do
        src=$version-$kind
        extra=()
        if [[ $kind == capture ]]; then extra=(--probe --work --bytes); fi
        "$lab/prepare.sh" ppsspp-2.0.2.tar.xz "$src"
        "$lab/enable.sh" "$src" --egl --layout --vertices "${extra[@]}" "${options[@]}"
        "$lab/configure.sh" "$src" "$src-build" -DCMAKE_TOOLCHAIN_FILE="$lab/cross.cmake"
        python3 -B "$lab/../system/opt-check.py" "$src-build" 2
        python3 -B "$lab/check-build.py" "$src-build"
        ninja -C "$src-build" -j1 PPSSPPHeadless PPSSPPUnitTest
    done
done
```

The two timing builds each used a clean build directory.
For the capture builds we refreshed the sources and let Ninja
reuse unchanged objects from the matching timing build. All four
passed the release `-O2`, Cortex-A53, GLES and provider header checks.
The 1,248 compiler commands matched across the four builds.
These SHA-256 prefixes identify the measured headless executables.
Paths, toolchains and linked libraries can affect the hashes.

| Executable | Control | All 27 |
|---|---|---|
| Plain | `3f0def57e27f2dd0e410` | `c7cb32dea13a45281ced` |
| Capture | `b73ad04943ac40c73a71` | `8d53c0851e1616383bdf` |

## Inputs and native checks

We rebuilt all 20 [homebrew ELFs](README.md#inputs) one at a
time. Each matched its earlier input byte for byte. The ten
defaults include mixed SAS, VAG and ATRAC3. Build six additional
inputs for GLES and software, and four larger call layouts for
software only. Keep each directory separate. Three variants
produce `upload.elf` and four more produce `calls.elf`.

```sh
"$lab/loads/build.sh" loads
for extra in upload queued packed transfer sprites limits wide recompile spread late; do
    "$lab/loads/build.sh" "loads-$extra" "--$extra"
done
```

The [measurement plugins](README.md#measurement) were also
rebuilt. All 12 matched byte for byte. The following checks
compare the plain executables. [The test commands](README.md#measurement)
use the release's bundled pspautotests and the original comparisons.

| Check | Control | All 27 |
|---|---:|---:|
| Native tests passed | 12/12 | 12/12 |
| CPU equivalence, IR and JIT | 2,000/2,000 each | 2,000/2,000 each |
| Vertex formats checked, including 48,017 JIT formats | 240,300 | 240,300 |
| RGBA screenshots matched | 13/13 | 13/13 |
| Planted alpha errors caught | 13/13 | 13/13 |
| Upstream comparisons passed | 60/74 | 60/74 |
| Additional branch comparisons passed | 5/8 | 5/8 |

The last two rows have 14 and three existing failures. Inputs,
statuses and complete comparison output matched the earlier
control in both suites. See the [reference results](README.md#reference-results)
for their scope.

## Where the work went

The [fresh thread measurements](THREADS.md) separate translation
on picture 1 from the following 15 pictures. On the 1,024-target
call load, dispatch and generated blocks together saved 316,304
instructions on pictures 2–16. On the large Direct strips, vertex
work saved 1,332,396 and draw setup saved 3,057,257. The same
build added 287,528 draw instructions on geometry, where it
saved 3,039,600 in software transform. These are counts across
each interval. Workload frequencies are artificial.

## Full byte comparison

Both [independent checks](README.md#exactness) agreed for the
merged control and all 27 switches. Across 20 distinct ELFs,
16 GLES and 20 software cases gave **576 matched pictures**.
The 36 pairs also matched the earlier captures of the same
inputs. The external audit used the actual timing executables.

| Field | Bytes compared |
|---|---:|
| RGBA including alpha | 300,810,240 |
| Stereo mix | 3,527,680 |
| RAM | 38,654,705,664 |
| VRAM | 1,207,959,552 |
| Scratchpad | 9,437,184 |
| General / floating-point registers | 73,728 / 73,728 |
| Vector registers | 294,912 |
| Prefix / control | 36,864 / 13,824 |
| **Total** | **40,176,933,376** |

On the integer load, all ten one-bit changes were detected on
each renderer at the requested offset. The external reader
detected another ten per executable and case. The two methods
agreed on the faulty digests for the integer load. In total,
the checks caught **20/20 in-process and 720/720 external faults**.
The sound check ends at the stereo mix. Headless tests cannot
establish playback timing or audio deadlines.

<details>
<summary>Recheck the 36 cases and all ten fields</summary>

Use the directory names above. Build the [plugins](WINDOWS.md#reproduction)
including `state.so` in the working directory. Run the following
in one Bash session. The jobs run in sequence and only the
homebrew inputs are used. The second capture in each pair
must match the first before comparing the complete buffers.

```sh
set -euo pipefail
capture=(off-capture-build/PPSSPPHeadless on-capture-build/PPSSPPHeadless)
plain=(off-plain-build/PPSSPPHeadless on-plain-build/PPSSPPHeadless)
groups=()
check_ppsspp_input() {
    local mode=$1 src=$2 load=$3
    local dir="check-$mode-$src-$load"
    local faults=()
    if [[ $load == integer ]]; then faults=(--faults); fi
    python3 -B "$lab/run.py" --loads "$src" --only "$load" --graphics "$mode" \
        --plugin count.so --binary "${capture[0]}" --out "$dir-off"
    python3 -B "$lab/run.py" --loads "$src" --only "$load" --graphics "$mode" \
        --plugin count.so --binary "${capture[1]}" --out "$dir-on" --control "$dir-off"
    python3 -B "$lab/compare.py" --loads "$src" --only "$load" --graphics "$mode" \
        --binaries "${capture[@]}" --control "$dir-off" --out "$dir-bytes" "${faults[@]}"
    python3 -B "$lab/audit.py" --loads "$src" --only "$load" --plugin state.so \
        --binary "${plain[0]}" --control "$dir-off" --out "$dir-a"
    python3 -B "$lab/audit.py" --loads "$src" --only "$load" --plugin state.so \
        --binary "${plain[1]}" --control "$dir-on" --out "$dir-b"
    groups+=(--group "$src" "$dir-off" "$dir-bytes" "$dir-a" "$dir-b")
}
for mode in gles software; do
    for name in integer vector skin draws textures sas calls geometry vag atrac; do
        check_ppsspp_input "$mode" loads "$name"
    done
    for name in upload queued packed; do
        check_ppsspp_input "$mode" "loads-$name" upload
    done
    for name in transfer sprites limits; do
        check_ppsspp_input "$mode" "loads-$name" "$name"
    done
done
for name in wide recompile spread late; do
    check_ppsspp_input software "loads-$name" calls
done
python3 -B "$lab/proof.py" --plugin state.so --expect 20 36 \
    --captures "${capture[@]}" --plain "${plain[@]}" "${groups[@]}"
```

</details>

## Writing vertices into GL memory

The [caller profile](PROFILE.md#the-place-in-libc-in-scene-1)
shows large vertex copies on the emulation thread. The driver
caller on the other thread is still unidentified. We can test
how many bytes reach a mapping and how PPSSPP writes those bytes
on this computer. We cannot see what Panfrost did at the sampled
address from that result.

On the four weighted inputs, **mapping alone** moved 75,072,096 of
80,673,336 used vertex bytes into GL mappings. The producer still
made 260,020,008 bytes of accesses. **Direct decoding** cut this
to 106,858,216 bytes, a 58.9% reduction, with or without mapping.
With both switches, 71,339,112 bytes went straight from the decoder
into a mapping. The remaining 3,732,984 mapped bytes still needed
a copy, including vertices skinned before a bone update.

The cost depends on the destination. Adding direct decoding to
mapping increased the sum of store widths into driver memory
from 75,103,840 to 90,927,992 bytes. Those extra 15,824,152 bytes
include overlapping stores of 16 bytes for 12-byte attributes.
Always measure mapping and direct decoding separately as well as
together. Neither quantity measures traffic at the DRAM interface.

| Input | Pictures | Used | Mapped | Direct to GL | All producer accesses, off → both | Writes to mappings, map → both |
|---|---|---:|---:|---:|---:|---:|
| Direct | 1 | 1,537,380 | 1,537,380 | 1,537,380 | 4,955,052 → 1,879,084 | 1,537,984 → 1,879,020 |
| Direct | 2–16 | 23,983,128 | 22,006,296 | 22,006,296 | 77,298,696 → 29,313,672 | 22,014,880 → 26,896,584 |
| Queued | 1 | 1,537,380 | 1,537,380 | 1,434,996 | 4,954,924 → 2,084,012 | 1,537,920 → 1,856,348 |
| Queued | 2–16 | 23,983,128 | 22,006,296 | 20,601,576 | 77,296,776 → 32,424,488 | 22,013,984 → 26,585,528 |
| Packed | 1 | 1,472,544 | 1,472,544 | 1,318,860 | 4,746,656 → 2,107,424 | 1,473,408 → 1,765,732 |
| Packed | 2–16 | 22,851,360 | 21,203,784 | 19,131,588 | 73,659,936 → 32,560,448 | 21,216,224 → 25,456,716 |
| SDK skin | 1 | 331,776 | 331,776 | 331,776 | 1,069,248 → 405,568 | 331,840 → 405,504 |
| SDK skin | 2–16 | 4,976,640 | 4,976,640 | 4,976,640 | 16,038,720 → 6,083,520 | 4,977,600 → 6,082,560 |

In the table, all sizes are bytes summed over the indicated
pictures. Used and mapped refer to unique submitted vertex
bytes. Producer accesses count scratch reads, scratch writes
and writes to the final vertex buffer. Index uploads stayed
local. There were no reads of the destination in these weighted
tests. The maximum write past the used range was four bytes
within the reserved padding.

Use [the access procedure](STREAMS.md#count-producer-reads-and-writes)
with the merged capture setup and `--traffic --streams --routes
--access` on both sides. Test `--mapped` alone, `--decode` alone
and both together against off. Use `--mapped` with the reader
when mapping is enabled, and `--decode` for direct decoding.
Across the three comparisons the 40 trials checked 670 vertex
and 650 index chunks. Their lengths and contents agreed, including
runs with failed and alternating maps. All 80 payload faults,
40 altered decoder lengths, 40 missing writes and 16 planted
reads from write-only mappings were caught.

**Recovery limit.** A failed or misaligned map before the first
write can use local storage. If GL reports lost contents when
unmapping (`GL_FALSE`), that submission cannot be reconstructed.
The experiment logs the error and stops mapping that stream. The
[driver source check](STREAMS.md#what-the-panfrost-source-does)
does not replace testing the real driver, GPU waits and fallback
behavior.

## What disappeared from Flush

The [libc entry trace](COPIES.md#counting-calls-at-the-loaded-libc-entry)
counts actual calls returning to `DrawEngineGLES::Flush` on the
emulation thread in the homebrew inputs. It does not estimate
handheld call counts from samples. We ran 26 traces with the
same builds as the access test. Use `traffic.py` with
`traffic.so` for this pass.

* On Direct, mapping alone left all **396 large copies** intact.
  Direct decoding removed all 396, **25,520,508 bytes**. The
  remaining 80 smaller copies moved 869,856 bytes.
* On Queued, 65 large copies totaling 1,656,576 bytes remained.
  On Packed, 16 totaling 1,417,536 bytes remained. Retaining the
  already skinned prefix across a bone change is necessary.
  The SDK input kept its index uploads.
* The sprites input lost 136 copies totaling 22,282,240 bytes.
  The geometry input lost 336 totaling 1,906,560 bytes. All
  those geometry copies were below the 16 KiB threshold.

These are **sums** within each interval, off → all 27. Large
means at least 16 KiB. Instructions count work inside the
copy functions. They exclude vertex generation and driver
work. All five counts matched the respective two-switch tests
on each input. Pair `--mapped` with `--decode` on the four
weighted inputs, `--rects` on sprites or `--project` on geometry.
On weighted inputs the same figures also held with decoding
alone. Mapping alone reproduced the control.

| Input | Pictures | Calls | Bytes | Large calls | Large bytes | Instructions |
|---|---|---:|---:|---:|---:|---:|
| Direct | 1 | 29 → 5 | 1,594,210 → 56,830 | 24 → 0 | 1,537,380 → 0 | 199,486 → 7,142 |
| Direct | 2–16 | 447 → 75 | 24,796,154 → 813,026 | 372 → 0 | 23,983,128 → 0 | 3,102,754 → 102,202 |
| Queued | 1 | 29 → 13 | 1,645,360 → 210,364 | 20 → 4 | 1,537,380 → 102,384 | 205,886 → 26,390 |
| Queued | 2–16 | 447 → 196 | 25,563,404 → 3,134,468 | 312 → 61 | 23,983,128 → 1,554,192 | 3,198,754 → 393,232 |
| Packed | 1 | 48 → 32 | 1,717,584 → 398,724 | 16 → 1 | 1,409,472 → 88,668 | 215,136 → 50,120 |
| Packed | 2–16 | 766 → 511 | 26,693,392 → 6,155,428 | 248 → 15 | 21,842,208 → 1,328,868 | 3,343,604 → 773,866 |
| SDK skin | 1 | 8 → 4 | 440,064 → 108,288 | 8 → 4 | 440,064 → 108,288 | 55,056 → 13,560 |
| SDK skin | 2–16 | 120 → 60 | 6,600,960 → 1,624,320 | 120 → 60 | 6,600,960 → 1,624,320 | 825,840 → 203,400 |
| sprites | 1 | 16 → 8 | 1,409,024 → 98,304 | 8 → 0 | 1,310,720 → 0 | 176,224 → 12,336 |
| sprites | 2–16 | 256 → 128 | 22,544,384 → 1,572,864 | 128 → 0 | 20,971,520 → 0 | 2,819,584 → 197,376 |
| geometry | 1 | 53 → 32 | 129,846 → 8,886 | 0 → 0 | 0 → 0 | 16,718 → 1,472 |
| geometry | 2–16 | 809 → 494 | 1,958,986 → 173,386 | 0 → 0 | 0 → 0 | 251,910 → 26,740 |

The 27-switch build also reproduced the weighted access
table, including the extra stores. With normal mapping,
expansion wrote 20,316,160 bytes straight to GL on sprites.
On geometry all 2,505,312 vertex bytes reached the mapping,
598,752 from hardware-transform decoding and 1,906,560 from
projection. Copy removal did not eliminate other reads. For
example, geometry still read 673,856 bytes of decoder scratch
with all 27 switches, compared with 977,984 for projection
and mapping alone.

The [guarded vertex tests](STRIDES.md#check-both-ends-of-the-buffer)
on the plain builds matched 12,566,016 bytes from 11,520
decoders and detected all four injected errors. The
[rectangle comparison](RECTANGLES.md) matched 12,289 draws,
including two rejections. The [transform comparison](PROJECTION.md)
matched 6,144 draws, 216,154 vertices and 6,701 clipped triangles.
The two build outputs matched before the deliberate corruptions.

## Coverage of the paired runs

We repeated the checks for the individual changes and
combinations used by the [paired experiments](PAIRED.md).
The 36 cases above are part of this set. Each row below gives
the bytes checked **per build pair**, summed over its inputs
and renderers. For example, mapping, decoding and both together
are three comparisons of the same four weighted inputs.
Each compares against off unless the row specifies a starting
point.

| Comparison | Build pairs | Cases per pair | Bytes per pair |
|---|---:|---:|---:|
| Map, decode, both, vertex step, add vertex step to both | 5 | 4 | 4,464,103,424 |
| Direct rectangles | 1 | 7 | 7,812,176,512 |
| Map and rectangles, add mapping to rectangles | 2 | 5 | 5,580,127,104 |
| Project, project and map, add mapping to project | 3 | 1 | 1,116,025,728 |
| Straight GE copy | 1 | 2 | 2,232,052,480 |
| Timeout, dispatch, first 22, first 23 on the four call layouts | 4 | 4 | 4,464,104,960 |
| First 24 | 1 | 32 | 35,712,834,560 |
| First 26 and all 27 | 2 | 36 | 40,176,933,376 |

All 19 build pairs matched over **162 cases**, or 2,592
comparisons of pictures with their associated audio and state.
The same ELFs appear in multiple cases. Across these
comparisons `compare.py` checked 180,796,198,656 bytes and
detected 60 planted changes on integer. There were 192 distinct
audits of the plain executables. All 1,920 one-bit changes were
detected. The same control audit can be used with multiple
candidates. That reuse adds no new faults to the total.

The [order checks](WINDOWS.md#reverse-the-first-timing-round)
use the same binaries and audits. Reversing a pair or timing
identical binaries adds samples without increasing this coverage.
