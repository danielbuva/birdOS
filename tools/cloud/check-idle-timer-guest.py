#!/usr/bin/env python3
"""Bounded idle attribution oracle on a disposable trace-enabled ARM64 guest.

The fixture uses actual bird-init's timer-arm function and authored
periodic/inotify workers. It is not the shipped full menu/game or a battery
measurement. No host tracefs, device/card, network, or production change.
"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
LABELS=("idle","light-poll","light-event")
WORKERS=("bird-deadline","light-frame","index-poll","index-event","index-5s")


def report(text):
    text=text.replace("\r","")
    if text.splitlines().count("BIRD_IDLE_GUEST_OK")!=1 or re.search(r"Kernel panic|Assertion.*failed",text):
        raise ValueError("guest did not complete")
    rows={}
    for label in LABELS:
        start=f"BIRD_IDLE_TRACE_BEGIN {label}\n"
        end=f"BIRD_IDLE_TRACE_END {label}\n"
        if text.count(start)!=1 or text.count(end)!=1:
            raise ValueError("missing or duplicate trace window "+label)
        window=text.split(start,1)[1].split(end,1)[0]
        counts=re.findall(r"entries-in-buffer/entries-written:\s*(\d+)/(\d+)",window)
        if len(counts)!=1 or counts[0][0]!=counts[0][1]:
            raise ValueError("incomplete trace ring "+label)
        wake,hrtimer,timer,irq=Counter(),Counter(),Counter(),Counter()
        parsed=0
        for line in window.splitlines():
            m=re.search(r":\s+(sched_wakeup|hrtimer_expire_entry|timer_expire_entry|irq_handler_entry):\s+(.*)",line)
            if not m:
                continue
            event,body=m.groups()
            parsed+=1
            if event=="sched_wakeup":
                field=re.search(r"\bcomm=(.*?)\s+pid=\d+",body)
                if not field: raise ValueError("unknown wake record")
                wake[field.group(1)]+=1
            elif event in ("hrtimer_expire_entry","timer_expire_entry"):
                field=re.search(r"\bfunction=(\S+)",body)
                if not field: raise ValueError("unknown timer record")
                (hrtimer if event.startswith("hrtimer") else timer)[field.group(1).split("+")[0]]+=1
            else:
                field=re.search(r"\bname=(.*)",body)
                if not field: raise ValueError("unknown IRQ record")
                irq[field.group(1)]+=1
        if parsed!=int(counts[0][0]):
            raise ValueError("unparsed or missing trace records "+label)
        rows[label]={"ring_entries":parsed,"worker_wakeups":{w:wake[w] for w in WORKERS},
                     "other_wakeups":sum(v for k,v in wake.items() if k not in WORKERS),
                     "timer_callbacks":timer,"hrtimer_callbacks":hrtimer,"irq_handlers":irq}
    idle,poll,event=(rows[l]["worker_wakeups"] for l in LABELS)
    if idle["bird-deadline"] or poll["bird-deadline"] or event["bird-deadline"]:
        raise ValueError("idle bird-init model unexpectedly woke")
    if not (4<=poll["index-poll"]<=7 and poll["index-5s"]==1 and event["index-event"]==0 and not event["index-poll"] and not event["index-5s"]):
        raise ValueError("unexpected index wait counts")
    if any(idle[w] for w in WORKERS):
        raise ValueError("stale or unexpected workers in idle trace")
    if not (240<=poll["light-frame"]<=420 and 240<=event["light-frame"]<=420):
        raise ValueError("incomplete frame workload")
    return rows


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("kernel",type=Path)
    p.add_argument("--kernel-sha256",required=True)
    p.add_argument("--cc",default="aarch64-linux-gnu-gcc")
    p.add_argument("--qemu",default="qemu-system-aarch64")
    p.add_argument("--serial-log",type=Path,help="optional new output file for disposable guest trace")
    a=p.parse_args()
    kernel=a.kernel.resolve(strict=True)
    with kernel.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=a.kernel_sha256:
            p.error("guest Image digest mismatch")
    source=(ROOT/"tools/system/bird-init.c").read_text()
    start=source.index("static void arm_timer(void)\n{")
    end=source.index("static void timer(void)",start)
    with tempfile.TemporaryDirectory(prefix="bird-idle-timer-") as td:
        work=Path(td)
        (work/"idle-arm-timer.inc").write_text(source[start:end])
        subprocess.run([a.cc,"-std=gnu11","-O2","-Wall","-Wextra","-Werror","-static",
                        "-I",str(work),str(HERE/"idle-timer-fixture.c"),"-o",str(work/"init")],check=True)
        for name in ("proc","sys","dev","run"):
            (work/name).mkdir()
        entries=b"init\nproc\nsys\ndev\nrun\n"
        with (work/"initrd").open("wb") as f:
            subprocess.run(["cpio","-o","-H","newc","--quiet"],cwd=work,input=entries,stdout=f,check=True)
        args=[a.qemu,"-M","virt,gic-version=2","-cpu","cortex-a53","-smp","4","-m","512",
              "-nographic","-no-reboot","-net","none","-kernel",str(kernel),"-initrd",str(work/"initrd"),
              "-append","console=ttyAMA0 quiet panic=1"]
        if os.environ.get("QEMU_DATA"):args[1:1]=["-L",os.environ["QEMU_DATA"]]
        result=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=120)
        log=result.stdout.decode(errors="replace")
        if a.serial_log:
            with a.serial_log.open("x") as f:f.write(log)
        if result.returncode:
            raise RuntimeError(log[-2000:])
        print(json.dumps(report(log),indent=2))
        print("IDLE_TIMER_GUEST_OK; controlled workers, no physical attribution")


if __name__=="__main__":
    main()
