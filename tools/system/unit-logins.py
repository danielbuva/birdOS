#!/usr/bin/env python3
"""Log in to Wi-Fi, or pair, N times on a development unit, each time as if for the first time.

unit-logins.py wifi [N]            N restarts, each with one first login (20)
unit-logins.py pad [N]             the same with a controller somebody puts in pairing mode
unit-logins.py pad [N] --to ADDR   the same with a second handheld, which needs nobody
unit-logins.py partner             on that second handheld: prints ADDR, waits, Ctrl+C ends it
unit-logins.py undo                Wi-Fi and Bluetooth as they were, if a run was cut off
unit-logins.py report              whether on_demand passes, from the newest build of each kind

Run "wifi" once on a build with on_demand=0 and once with on_demand=1 in kernel.sh. Which
of the two a build is, the handheld says itself. Select the unit as for bird-usb.sh.

Wi-Fi uses the network the handheld already knows: the one it is connected to, or the only
one saved. Nobody types a password, and none is shown, sent here or kept. The saved
networks and pairings are not touched (first-login.sh says how). Each answer is a line in
kernel/work/logins, without names or addresses.
"""
import json
import os
from pathlib import Path
import shlex
import statistics
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
RUN = shlex.split(os.environ.get("BIRD_TRIAL_RUN", "")) or [str(HERE.parents[1]/"bird-usb.sh"), "run"]
OUT = Path(os.environ.get("BIRD_LOGINS", HERE.parents[1]/"kernel/work/logins"))
SCRIPT = "/run/bird-first-login.sh"
BOOT = "cat /proc/sys/kernel/random/boot_id"
BACK_S = 90             # longest wait for a unit that restarts
REPEATS = 5             # tries that say nothing about a driver are made again, this often
# The router was out of reach, or nobody held the controller's button.
SAYS_NOTHING = ("not-seen", "nothing to pair with was found")


def unit(command, timeout=20, stdin=None, show=False):
    """What COMMAND printed there, or None when it didn't answer."""
    try:
        done = subprocess.run([*RUN, command], input=stdin, stdin=None if stdin else subprocess.DEVNULL, text=True,
                              stdout=subprocess.PIPE, stderr=None if show else subprocess.DEVNULL, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None
    return done.stdout if done.returncode == 0 or done.stdout.lstrip().startswith("{") else None


def ask(command, timeout=20, show=False):
    """One command of first-login.sh and its answer. The script goes along each time: a restart takes it away."""
    if unit(f"umask 077; cat >{SCRIPT}", stdin=(HERE/"first-login.sh").read_text()) is None:
        return {"error": "the handheld does not answer"}
    answer = unit(f"bash {SCRIPT} {command}", timeout, show=show)
    try:
        return json.loads((answer or "").strip().splitlines()[-1])
    except (IndexError, ValueError):
        return {"error": f"no answer to {command.split()[0]}"}


def restart():
    old = unit(BOOT)
    if not old:
        sys.exit("no answer from the handheld")
    unit("sync; reboot", 8)
    end = time.monotonic() + BACK_S
    while (unit(BOOT, 4) or old) == old:
        if time.monotonic() > end:
            sys.exit(f"the handheld did not come back within {BACK_S} s. Its networks and pairings are safe. "
                     "When it is back: unit-logins.py undo")
        time.sleep(.3)


def tell(answer):
    if answer["ok"]:
        extra = "" if answer.get("ipv6", 1) else ", without IPv6"
        return f"ok, {answer['login_ms']/1000:.1f} s{extra}"
    why = answer["reason"] or "no reason given"
    return "FAILED: " + "; ".join([why, *answer.get("manager", []), *answer["kernel"], *(f"no driver for {a}" for a in answer["refused"])])


def run(kind, count, to):
    first = ask(f"ready {kind}", 60)
    if "error" in first:
        sys.exit(first["error"])
    print(f"on_demand is {first['way']} in build {first['build'] or '?'}. Keep the cable in and the lid open; the handheld restarts {count} times.")
    OUT.mkdir(parents=True, exist_ok=True)
    log = OUT/f"{kind}-{first['way']}.jsonl"
    good = made = nothing = 0
    try:
        while made < count:
            restart()
            if kind == "wifi":
                # Half of them as early as the cable allows, half once all is quiet.
                answer = ask(f"wifi {first['ready']} {'late' if made % 2 else 'early'}", 240)
            else:
                if not to:
                    print("  now put the controller in pairing mode", flush=True)
                answer = ask(f"pad {to}".strip(), 180)
            if "error" in answer:
                answer = dict(way=first["way"], build=first["build"], when="", ok=False, reason=answer["error"], login_ms=0, kernel=[], refused=[])
            answer["n"] = made + 1
            with log.open("a") as out:
                print(json.dumps(answer), file=out)
            if not answer["ok"] and answer["reason"] in SAYS_NOTHING and nothing < REPEATS:
                nothing += 1
                print("  again:", answer["reason"], flush=True)
                continue
            made += 1
            good += answer["ok"]
            print(f"{made} of {count}: {tell(answer)}", flush=True)
    finally:
        if "undone" not in ask("undo", 60):
            print("The handheld did not answer. When it does: unit-logins.py undo")
    print(f"{good} of {count} worked with on_demand {first['way']}.")
    return good == count


def judge(rows):
    """The verdict on both ways' answers of one kind, as lines."""
    lines, sides = [], {}
    for way in ("off", "on"):
        said = [r for r in rows if r["way"] == way and (r["ok"] or r["reason"] not in SAYS_NOTHING)]
        good = [r for r in said if r["ok"]]
        sides[way] = said, good
        times = [r["login_ms"]/1000 for r in good]
        lines.append(f"on_demand {way}: {len(good)} of {len(said)} worked" + (
            f", median {statistics.median(times):.1f} s, {min(times):.1f} to {max(times):.1f}" if times else ""))
        lines += [f"  {way} {r.get('n', '?')}: {tell(r)}" for r in said if not r["ok"]]
        without = sum(not r.get("ipv6", 1) for r in good)
        if without:
            lines.append(f"  {way}: {without} logins had no IPv6 address")
    (off, off_good), (on, on_good) = sides["off"], sides["on"]
    refused = {a for r in on for a in r["refused"]} - {a for r in off for a in r["refused"]}
    if refused:
        lines.append("  only with on_demand on, Linux asked in vain for: " + ", ".join(sorted(refused)))
    late = [r for r in on_good if not r.get("ipv6", 1)]
    if len(off) < 20 or len(on) < 20:
        lines.append("Not decided: it takes 20 each way.")
    elif len(off_good) < len(off):
        lines.append("Not decided: logins fail without on_demand too. Find that first.")
    elif len(on_good) < len(on) or refused or (late and all(r.get("ipv6", 1) for r in off_good)):
        lines.append("on_demand does NOT pass.")
    else:
        lines.append("on_demand passes here. The time to applications is a question of its own (bird-bench.py boot).")
    return lines


def report():
    for kind, name in (("wifi", "First Wi-Fi logins"), ("pad", "First pairings")):
        rows = []
        for path in (OUT/f"{kind}-off.jsonl", OUT/f"{kind}-on.jsonl"):
            said = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
            # An older build's answers say nothing about this one.
            rows += [r for r in said if r["build"] == said[-1]["build"]]
        print(name)
        print("\n".join(judge(rows)) if rows else "none yet")


def partner():
    first = ask("ready pad", 60)
    if "error" in first:
        sys.exit(first["error"])
    print("Leave this running. On the handheld to try: unit-logins.py pad --to the address below. Ctrl+C ends it.", flush=True)
    there = subprocess.Popen([*RUN, f"bash {SCRIPT} partner"], stdin=subprocess.DEVNULL)
    try:
        there.wait()
    except KeyboardInterrupt:
        there.terminate()
    finally:
        # It forgets the pairings and takes the folder away on its own.
        unit("kill $(cat /run/bird-logins/partner); sleep 5")
        ask("undo", 60)


def main(argv):
    to = ""
    if "--to" in argv[1:-1]:
        at = argv.index("--to")
        to = argv[at + 1]
        del argv[at:at + 2]
    if argv[:1] in (["wifi"], ["pad"]) and (len(argv) == 1 or len(argv) == 2 and argv[1].isdigit() and int(argv[1])):
        return not run(argv[0], int(argv[1]) if argv[1:] else 20, to)
    if argv == ["report"]:
        report()
    elif argv == ["partner"]:
        partner()
    elif argv == ["undo"]:
        print(ask("undo", 60).get("error", "Wi-Fi and Bluetooth are as they were."))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
