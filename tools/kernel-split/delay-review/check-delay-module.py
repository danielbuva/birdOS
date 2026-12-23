#!/usr/bin/env python3
"""H700 guest protocol preflight: ordinary verified UHID module delivery.

Not a built-in kernel-fault test, a menu readiness test or a production
distribution/verification mechanism. No changes to kernel page tables,
permissions or the module loader. Exact same trusted, built module only.
"""
import argparse
import gzip
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

INIT = r'''#!/bin/busybox sh
set -eu
B=/bin/busybox
$B mount -t proc proc /proc
$B mount -t sysfs sysfs /sys
$B mount -t devtmpfs devtmpfs /dev
exec >/dev/ttyS0 2>&1
fail() { echo "BIRD_DELAY FAIL $*"; exit 1; }
tick() { read -r now idle </proc/uptime; echo "$1 $now"; }
mode=ordinary
delay=0
for arg in $($B cat /proc/cmdline); do
    case "$arg" in
        bird.delay=0) delay=0 ;;
        bird.delay=50) delay=0.05 ;;
        bird.delay=150) delay=0.15 ;;
        bird.delay=300) delay=0.30 ;;
        bird.delay_mode=ordinary) mode=ordinary ;;
        bird.delay_mode=wrong_digest) mode=wrong_digest ;;
        bird.delay_mode=missing) mode=missing ;;
        bird.delay_mode=timeout) mode=timeout ;;
    esac
done
[ ! -d /sys/module/uhid ] || fail "unexpected preloaded module"
tick BIRD_DELAY_START
(
    $B sleep "$delay"
    if [ "$mode" = timeout ]; then exit 0; fi
    if ! (cd /late && $B sha256sum -c manifest); then
        echo refused > /result.tmp
    elif $B insmod /late/uhid.ko && [ -d /sys/module/uhid ]; then
        tick BIRD_DELAY_PROVIDER
        echo loaded > /result.tmp
    else
        echo load_failed > /result.tmp
    fi
    $B mv /result.tmp /result
) &
tick BIRD_DELAY_PROGRESS
i=0
while [ ! -f /result ] && [ "$i" -lt 200 ]; do
    $B sleep 0.01
    i=$((i + 1))
done
if [ -f /result ]; then
    read -r state </result
else
    state=timeout
fi
case "$mode:$state" in
    ordinary:loaded)
        [ -d /sys/module/uhid ] && [ -c /dev/uhid ] || fail "missing ordinary endpoint"
        ;;
    wrong_digest:refused|missing:refused|timeout:timeout)
        [ ! -d /sys/module/uhid ] && [ ! -e /dev/uhid ] || fail "unaccepted provider present"
        ;;
    *) fail "$mode:$state" ;;
esac
tick BIRD_DELAY_COMPLETE
echo "BIRD_DELAY END $mode $state"
while :; do $B sleep 3600; done
'''

def archive(work, busybox, module, mode):
    root = work / "root"
    root.mkdir()
    for d in ("bin", "proc", "sys", "dev", "late"):
        (root / d).mkdir()
    shutil.copy2(busybox, root / "bin/busybox")
    (root / "init").write_text(INIT)
    (root / "init").chmod(0o755)
    data = module.read_bytes()
    if mode != "missing":
        (root / "late/uhid.ko").write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    if mode == "wrong_digest":
        digest = "0" * 64
    (root / "late/manifest").write_text(digest + "  uhid.ko\n")
    paths = ["init", "bin", "bin/busybox", "proc", "sys", "dev", "late", "late/manifest"]
    if mode != "missing":
        paths.append("late/uhid.ko")
    result = subprocess.run(["cpio", "--quiet", "-o", "-H", "newc"],
                            cwd=root, input=("\n".join(paths)+"\n").encode(),
                            capture_output=True, check=True).stdout
    f = work / "initrd"
    f.write_bytes(gzip.compress(result, mtime=0))
    return f

def run(qemu, image, dtb, busybox, module, delay, mode):
    with tempfile.TemporaryDirectory(prefix="bird-delay-module-") as tmp:
        w = Path(tmp)
        initrd = archive(w, busybox, module, mode)
        card = w / "card"
        with card.open("wb") as f:
            f.truncate(64 << 20)
        serial = w / "serial"
        cmd = [str(qemu), "-M", "h700", "-m", "2G", "-display", "none", "-monitor", "none",
               "-serial", "file:"+str(serial), "-kernel", str(image), "-dtb", str(dtb),
               "-initrd", str(initrd), "-append",
               f"quiet fbcon=map:1 vt.global_cursor_default=0 panic=5 pty.legacy_count=0 8250.nr_uarts=2 bird.delay={delay} bird.delay_mode={mode}",
               "-drive", f"if=sd,index=0,format=raw,file={card}"]
        with (w / "stderr").open("wb") as err:
            proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=err, env={**os.environ, "H700_SLOW":"5"})
            try:
                end=time.monotonic()+60
                text=""
                while time.monotonic()<end and proc.poll() is None:
                    text=serial.read_text(errors="replace").replace("\r","") if serial.exists() else ""
                    if "BIRD_DELAY END" in text or "BIRD_DELAY FAIL" in text:
                        break
                    time.sleep(0.05)
                expected={"ordinary":"loaded", "wrong_digest":"refused", "missing":"refused", "timeout":"timeout"}[mode]
                if f"BIRD_DELAY END {mode} {expected}" not in text:
                    raise RuntimeError((mode,delay,dtb.name,text[-1500:],(w/"stderr").read_text(errors="replace")[-1500:]))
                marks=dict((k,float(v)) for k,v in re.findall(r"^BIRD_DELAY_(START|PROGRESS|PROVIDER|COMPLETE) ([0-9.]+)$",text,re.M))
                assert set(marks)>={"START","PROGRESS","COMPLETE"},text
                assert marks["START"]<=marks["PROGRESS"]<=marks["COMPLETE"]
                if mode=="ordinary":
                    assert "PROVIDER" in marks and marks["START"]<=marks["PROVIDER"]<=marks["COMPLETE"],text
                    if delay: assert marks["PROGRESS"]<=marks["PROVIDER"],text
                else:
                    assert "PROVIDER" not in marks,text
                print(dtb.name,mode,delay,expected,
                      "guest_ms",round((marks["COMPLETE"]-marks["START"])*1000),
                      "progress_ms",round((marks["PROGRESS"]-marks["START"])*1000),flush=True)
            finally:
                if proc.poll() is None: proc.kill()
                proc.wait()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("qemu","image","busybox","module","dtb","revised_dtb"):
        p.add_argument(arg,type=lambda x:Path(x).resolve())
    a=p.parse_args()
    assert a.module.name=="uhid.ko", "only the matched ordinary UHID diagnostic is supported"
    for dtb in (a.dtb,a.revised_dtb):
        for delay in (0,50,150,300):
            run(a.qemu,a.image,dtb,a.busybox,a.module,delay,"ordinary")
        for mode in ("wrong_digest","missing","timeout"):
            run(a.qemu,a.image,dtb,a.busybox,a.module,150,mode)
    print("PASS 14 ordinary module protocol guests (not actual built-in fault or menu proof)")
if __name__=="__main__": main()
