#!/usr/bin/env python3
"""bird.unfinished=1 on A, from memory: word.py BOOT PAYLOAD START OUT ARM [--initrd FILE]

  watch   an ordinary start. When does Linux set the loader's count back?
  early   an ordered restart as soon as USB answers, as somebody who switches off again at once
  late    the count is set to 1 by hand once all is up, then an ordered restart: does the stop itself clear it?
  hangs   Linux stops before anything is mounted, the watchdog restarts

After early, late and hangs the card's own loader starts the card's own build. Who started it, its count
and its times are kept in OUT, and those of one more ordinary restart to compare with.
Needs the trial.py beside this repo's birdjump (kernel/uboot-fast/jump/trial.py), BIRDJUMP_KO and BIRD_USB_SLOT=1.
"""
import argparse, hashlib, json, os, runpy, subprocess, time
from pathlib import Path

ROOT = Path(os.environ["BIRD_REPO"])
t = runpy.run_path(str(ROOT / "kernel/uboot-fast/jump/trial.py"), run_name="trial")
ssh, IMAGE, LBA = t["ssh"], t["IMAGE"], t["LBA"]
COUNT = "0x07000118"
# One go, so that the restart is as early as USB allows. 7: still the old start.
FIRST = "grep -q bird.trial=1 /proc/cmdline || exit 7; cut -d' ' -f1 /proc/uptime; devmem %s 32; cat /run/bird/log/init | tail -3 | tr '\\n' ';'; echo; " % COUNT
WATCH = "n=0; while [ $n -lt 200 ]; do echo \"$(cut -d' ' -f1 /proc/uptime) $(devmem %s 32)\"; sleep .1; n=$((n+1)); done | awk '$2 != last { print; last = $2 }'" % COUNT
RESTART = "systemctl --no-block start reboot.target"


def first(command, limit=60):
    end = time.time() + limit
    while time.time() < end:
        try:
            done = subprocess.run([ROOT / "bird-usb.sh", "ssh", FIRST + command], capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            continue
        if "0x" in done.stdout:
            return done.stdout.strip()
        time.sleep(.1)
    raise SystemExit("the trial did not answer")


def settled(out, name, ordinary):
    """The card's own start, once its slow services are through."""
    if "bird.trial=1" in ssh("cat /proc/cmdline").split():
        raise SystemExit("still the trial")
    how = t["started"]()
    for _ in range(120):
        if ssh("grep -c 'bird-crashlog exit' /run/bird/log/init", check=False).strip() not in ("", "0"):
            break
        time.sleep(.5)
    how["count_after"] = ssh(f"devmem {COUNT} 32")
    bench = runpy.run_path(str(ROOT / "bird-bench.py"), run_name="bench")
    (out / f"{name}.json").write_text(json.dumps({"how": how, "sample": bench["collect_sample"]("boot")}) + "\n")
    (out / f"{name}.txt").write_text(ssh("dmesg; cat /run/bird/log/init", check=False) + "\n")
    print(name, how, flush=True)
    if how["count_after"] != "0x42534600" or ordinary and (how["loader"] != "bird-boot 1" or how["unfinished"]):
        raise SystemExit("not as it should be: stop here")


def main():
    p = argparse.ArgumentParser()
    for name in ("boot", "payload", "start", "out"):
        p.add_argument(name, type=Path)
    p.add_argument("arm", choices=("watch", "early", "late", "hangs"))
    p.add_argument("--initrd", type=Path)
    a = p.parse_args()
    a.out.mkdir(parents=True)
    hangs = a.arm == "hangs"
    words = "bird.unfinished=1 bird.start=1" + (" rdinit=/none panic=0" if hangs else "")
    # Linux feeds the watchdog itself, as in a real start. The one that stops has nobody to do it.
    release, disk, _ = t["image"](a.boot, None, words, a.initrd, None, a.start.read_bytes(), None, not hangs)
    if ssh("sed -n 's/.*bird_release=\\([^ ]*\\).*/\\1/p' /flash/extlinux/extlinux.conf") != release:
        raise SystemExit("BOOT is not the build the card selects")
    print(t["gate"]())
    folder = os.path.dirname(IMAGE)
    ssh(f"mkdir -p {folder} && rm -f {IMAGE} && fallocate -l {len(disk)} {IMAGE}; dd of={IMAGE} bs=64k conv=notrunc 2>/dev/null && sync", disk)
    try:
        lba, sha = ssh("python3 -", t["EXTENT"].encode()).split()
        if sha != hashlib.sha256(disk).hexdigest():
            raise SystemExit("the card holds other bytes than were sent")
        payload = a.payload.read_bytes().replace(LBA, b"bird_fat_lba=%08x" % int(lba))
        begin = time.time()
        old, _ = t["jump"](payload, Path(os.environ["BIRDJUMP_KO"]).read_bytes())
        if not hangs:
            print(first({"watch": WATCH, "late": "sleep 20; devmem %s 32 0x42534601; devmem %s 32; %s" % (COUNT, COUNT, RESTART), "early": RESTART}[a.arm]), flush=True)
            if a.arm == "watch":
                ssh(RESTART, check=False)
            end = time.time() + 90
            while time.time() < end:    # until the card's own start answers
                try:
                    line = ssh("cat /proc/cmdline", check=False, timeout=8)
                except subprocess.TimeoutExpired:
                    continue
                if line and "bird.trial=1" not in line:
                    break
                time.sleep(.3)
        else:
            t["wait"](old, 90)
            print(f"back {time.time() - begin:.0f} s after the start")
        settled(a.out, "after", a.arm == "watch")
        last = t["boot_id"]()
        ssh(RESTART, check=False)
        t["wait"](last, 90)
        settled(a.out, "ordinary", True)
    finally:
        ssh(f"rm -f {IMAGE}; rmdir {folder} 2>/dev/null; sync", check=False)


if __name__ == "__main__":
    main()
