#!/bin/bash
# Start a composed source system with its own PID 1 in RAM, on a handheld
# that keeps running its installed system. No card write and no restart.
#   trial.sh compose DIR           keep the private runtime of build.sh boot-test
#   trial.sh send DIR ROM.gb       prepare /tmp/bird-pid1 on the handheld
#   trial.sh run [-x FILE]... ARM SECONDS [--idle] [COMMAND]...
# ARM is "source" or "installed". Each -x FILE is sourced just before PID 1,
# so it can plant a queued action or a unit drop-in in this trial's /run.
# BIRD_TRIAL_RUN is the command that runs one shell string on the handheld
# with our standard input. Check the unit's identity there.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
read -r -a on <<<"${BIRD_TRIAL_RUN:-$repo/bird-usb.sh run}"
root=/tmp/bird-pid1
cmd=${1:-}; shift || :
case "$cmd" in
compose)
    [[ $# = 1 && -d $1 ]] || exit 2
    guest=$(cd "$1" && pwd) volume=${BIRD_SOURCE_VOLUME:-bird-source-2025.02.21} profile=console-multilib
    from() { docker run --rm --platform linux/arm64 --network none --pull never -v "$volume:/work:ro" bird-source:2025.02.21 tar cf - "$@" | tar --ignore-zeros -xf - -C "$guest"; }
    # Keep the boot-test oracle with this exact fixture.
    from -C /work/root init.template -C /work/root/target usr/bin/busybox usr/lib/{ld-linux-aarch64.so.1,libc.so.6,libm.so.6,libresolv.so.2} \
        -C /work/boot firmware linux/{Image,Image.lz4,Image.zst,config,modules.builtin,rocknix-singleadc-joypad.c,sun50i-h700-anbernic-rg34xx-sp.dtb} \
        early/{busybox,base.cpio.gz} linux/names/KERNEL
    if grep -q '^PANEL2 = [12]' "$here/card.py"; then from -C /work/boot linux/sun50i-h700-{anbernic-rg34xx-sp-v2-panel,bird-rg-sp}.dtb; fi
    if grep -q '^START = 1' "$here/card.py"; then from -C /work/boot start/START; fi
    from -C /work "$profile"/{SYSTEM,STORAGE} -C apps/root/usr/bin bird-kiosk
    BIRD_RELEASE_ID=source-test sh "$repo/kernel/rocknix/build-stock-root-early-initramfs.sh" --source-overlay "$guest"
    python3 -B "$here/card.py" "$guest" off "$profile" ;;
send)
    [[ $# = 2 && -f $1/fixture/card/SYSTEM && -f $2 ]] || exit 2
    out=$(mktemp -d)
    trap 'rm -rf "$out"' EXIT
    mkdir -p "$out/source/flash/bird-releases/source-test"
    cp "$2" "$out/Replay.gb"
    gunzip -c "$1/early/base.cpio.gz" >"$out/early.cpio"
    # Reconstruct the installed reference from the same verified defaults.
    # Only the source arm gets the prepared profiles and machine-id marker.
    python3 -B - "$repo/kernel/rocknix" "$1" "$out" <<'PYTHON'
from pathlib import Path
import subprocess, sys, tempfile
sys.path.insert(0, sys.argv[1])
import storage_seed
guest, out = map(Path, sys.argv[2:])
root = guest / "console-multilib"
rows = (guest / "fixture/card/deploy-manifest.tsv").read_text().splitlines()
for name in ("SYSTEM", "STORAGE"):
    record, = (row.split("\t") for row in rows if row.startswith("input\tROCKNIX-" + name + "\t"))
    if storage_seed.digest(root / name) != record[4]:
        raise SystemExit(f"trial {name} differs from the checked fixture")
with tempfile.TemporaryDirectory() as tmp:
    tree = Path(tmp) / "defaults"
    stock = Path(tmp) / "STORAGE"
    subprocess.run(["unsquashfs", "-no-progress", "-d", tree, root / "SYSTEM", "usr/config"], check=True)
    storage_seed.build(stock, tree)
    if storage_seed.digest(stock) != "9f42705173771952f13a839e491497c8df9c5d3a26d61eadea0504df0726acde":
        raise SystemExit("unexpected stock STORAGE seed")
    subprocess.run(["zstd", "-q", stock, "-o", out / "installed.zst"], check=True)
PYTHON
    zstd -q "$1/console-multilib/STORAGE" -o "$out/STORAGE.zst"
    ln "$1/console-multilib/SYSTEM" "$out/source/SYSTEM" 2>/dev/null || cp "$1/console-multilib/SYSTEM" "$out/source/SYSTEM"
    cp -R "$1"/fixture/card/{.complete,bird,deploy-manifest.tsv,dtb.img,extlinux,mount-storage.sh,post-flash.sh} "$out/source/flash/"
    cp "$1/fixture/card/deploy-manifest.tsv" "$out/source/flash/bird-releases/source-test/"
    : >"$out/source/flash/SYSTEM"
    COPYFILE_DISABLE=1 tar cf - -C "$out" . | "${on[@]}" "mkdir $root && tar xf - -C $root"
    "${on[@]}" 'sh -s' <"$here/trial-setup.sh" ;;
run)
    extra=()
    while [[ ${1:-} = -x ]]; do extra+=("$2"); shift 2; done
    [[ $# -ge 2 && ( $1 = source || $1 = installed ) ]] || exit 2
    cat ${extra[@]+"${extra[@]}"} </dev/null | "${on[@]}" "cat >$root/extra.sh && chmod 755 $root/extra.sh"
    COPYFILE_DISABLE=1 tar cf - -C "$here" trial.py trial-early.sh | "${on[@]}" "tar xf - -C $root"
    quoted=$(printf ' %q' "$@")
    # Only the shell inside the trial may expand variables in a probe.
    exec "${on[@]}" "systemd-run --quiet --collect --wait --pipe --expand-environment=no --unit=bird-pid1-trial --property=RuntimeMaxSec=600 python3 -I -B $root/trial.py$quoted" </dev/null ;;
*) exit 2 ;;
esac
