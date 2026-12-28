# Checks against the merged birdOS provider

The control and candidate use the provider from `f40c4cd67`,
merged in `b89ccd283`. The control has no performance changes.
The candidate has 27. Nothing enables these switches in birdOS.

## Reproduce the builds

Use the [toolchain and release archive](README.md#build-the-control)
for PPSSPP 2.0.2. The archive SHA-256 is
`e3d26045861453796908c3319fef7e2ffd55ebe8af269b8dfc903f1206849462`.
[prepare.sh](prepare.sh) applies four patches and copies nine
headers. Start from an empty tree for each configuration. We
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
