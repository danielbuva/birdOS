#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
if [[ $# == 2 && ($2 == --sprites || $2 == --limits) ]]; then
    # Use the same image setup and drawing hooks as the texture test.
    load=${2#--}
    mkdir "$1"
    cd "$1"
    cp "$here"/{Makefile,probe.h} .
    cp "$here/$load.h" textures.h
    cp "$here/load.c" "$load.c"
    make TARGET="$load" MODE=TEXTURES "$load.elf"
    exit 0
fi
if [[ $# == 2 && ($2 == --transfer || $2 == --upload || $2 == --queued || $2 == --packed) ]]; then
    load=${2#--}
    if [[ $load == queued || $load == packed ]]; then load=upload; fi
    mkdir "$1"
    cd "$1"
    cp "$here"/{Makefile,probe.h} .
    if [[ $2 == --packed ]]; then
        cp "$here/packed.h" upload.h
    else
        cp "$here/$load.h" .
    fi
    {
        if [[ $2 == --queued || $2 == --packed ]]; then echo '#define QUEUED 1'; fi
        cat "$here/load.c"
    } >"$load.c"
    make TARGET="$load" MODE="${load^^}" "$load.elf"
    exit 0
fi
if [[ $# == 2 && ($2 == --wide || $2 == --recompile || $2 == --spread || $2 == --late) ]]; then
    # Alternative calls.elf inputs. Always keep each in a new directory.
    mkdir "$1"
    cd "$1"
    cp "$here"/{Makefile,probe.h,calls.h} .
    {
        echo '#define WIDE_CALLS 1'
        if [[ $2 == --spread || $2 == --late ]]; then echo '#define SPREAD_CALLS 1'; fi
        if [[ $2 == --late ]]; then echo '#define LATE_CALLS 1'; fi
        if [[ $2 == --recompile ]]; then echo '#define RECOMPILE 1'; fi
        cat "$here/load.c"
    } >calls.c
    make TARGET=calls MODE=CALLS calls.elf
    # Check the linked layout too. A table index need not be in address order.
    python3 - "$2" <<'PY'
import re
import subprocess
import sys
symbols = subprocess.check_output(["psp-nm", "calls.elf"], text=True)
count = 8192 if sys.argv[1] in ("--spread", "--late") else 1024
functions = {int(n, 16): int(a, 16) for a, n in
             re.findall(r"^([0-9a-f]+) t fn([0-9a-f]{3,4})$", symbols, re.M)}
if functions.keys() != set(range(count)) or len(set(functions.values())) != count:
    raise SystemExit(f"expected {count:,} unique short functions")
if sys.argv[1] == "--recompile":
    start = functions[1023 // 2]
    hits = sum(start <= pc < start + 4096 for pc in functions.values())
    print(f"Instruction cache range covers {hits} function entries")
    if hits < 32:
        raise SystemExit("insufficient coverage of the call targets")
PY
    exit 0
fi
if [[ $# != 1 && ! ($# == 2 && $2 == --pcm) ]]; then
    echo "usage: loads/build.sh OUT [--wide|--recompile|--spread|--late|--pcm|--transfer|--upload|--queued|--packed|--sprites|--limits]" >&2
    exit 2
fi
sample="$(psp-config --pspsdk-path)/samples/gu/skinning/skinning.c"
printf '%s  %s\n' 056af75e1b067b9ecfad59644b098a9995c6dc9952be7cc3d30502c547e17b74 "$sample" | sha256sum -c -
mkdir -p "${1:?usage: loads/build.sh OUT}"
cd "$1"
cp "$here"/{Makefile,probe.h,calls.h,sas.h,textures.h,geometry.h,atrac.h} .
# Keep the sample and its copyright header local. Bound its run and feed audio.
sed -e '/^#include <pspuser.h>/a #include "probe.h"' \
    -e '/^[[:space:]]*SetupCallbacks();$/a\	signal_init();' \
    -e 's/for(;;)/for(; val < PICTURES;)/' \
    -e '/for(; val < PICTURES;)/,$ { /sceDisplayWaitVblankStart();/i\		signal_frame(val, val * 157);
    }' \
    "$sample" > skin.c
for load in integer vector skin draws textures sas calls geometry vag atrac; do
    if [[ $load == sas && ${2:-} != --pcm ]]; then
        { echo '#define MIXED_SAS 1'; cat "$here/load.c"; } >sas.c
    elif [[ $load != skin ]]; then
        cp "$here/load.c" "$load.c"
    fi
    make TARGET="$load" MODE="${load^^}" "$load.elf"
done
test "$(psp-nm calls.elf | grep -Ec ' t fn[0-9a-f]{2}$')" = 256
# Check the imports that the activity test associates with each ELF.
for load in sas vag; do
    psp-nm "$load.elf" | awk -v load="$load" -v mode="${2:-}" '
        $NF == "__sceSasSetVoice" { vag++ }
        $NF == "__sceSasSetVoicePCM" { pcm++ }
        END {
            if (vag + 0 != (load == "vag" || mode != "--pcm")) exit 1
            if (pcm + 0 != (load == "sas")) exit 1
        }'
done
