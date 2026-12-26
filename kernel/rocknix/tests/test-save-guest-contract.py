#!/usr/bin/env python3
"""Host-only checks for the guest save cut oracle (no QEMU or card)."""
import hashlib
import importlib
from pathlib import Path
import shutil
import subprocess
from host_wait import process_read, process_wait
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/cloud"))
g = importlib.import_module("check-save-guest")


def inventory(path):
    return "\n".join(f"SAVE_FILE {hashlib.sha256(p.read_bytes()).hexdigest()}  ./{p.relative_to(path)}"
                     for p in sorted(path.rglob("*")) if p.is_file())


def reject(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except AssertionError:
        return
    raise AssertionError("accepted invalid oracle input")


with tempfile.TemporaryDirectory() as d:
    work = Path(d)
    exe = work / "save-boundary"
    subprocess.run(["cc", "-std=c11", "-D_GNU_SOURCE", "-Wall", "-Wextra", "-Werror",
                    str(ROOT / "tools/cloud/check-save-boundary.c"), "-o", str(exe)], check=True)
    subprocess.run(["sh", "-n"], input=g.INIT, text=True, check=True)
    seed, trial = work / "seed", work / "trial"
    seed.mkdir()
    for path, content in g.SENTINELS.items():
        (seed / path).parent.mkdir(exist_ok=True)
        (seed / path).write_bytes(content)

    def helper(path, *args):
        return subprocess.check_output([exe, path, *map(str, args)], text=True)

    helper(seed, "seed")
    old = g.digest_inventory(inventory(seed))
    shutil.copytree(seed, trial)
    probe = helper(trial, "publish")
    steps = g.checked_steps(probe)
    assert g.commits(probe) == (1, 1)
    new_log = helper(trial, "verify", 1, 1) + inventory(trial)
    new = g.digest_inventory(new_log)
    assert g.verify(new_log, old, new, (1, 1)) == ((1, 1), {})
    shutil.rmtree(trial)
    # The first, both sides of the battery commit, and final observed boundary.
    stops = [i for i in range(1, len(steps)) if g.expected_commits(probe, i-1) !=
             g.expected_commits(probe, i)]
    assert len(stops) == 1, stops  # state COMMITTED is after the last boundary
    for stop in [0, stops[0]-1, stops[0], len(steps)-1]:
        shutil.copytree(seed, trial)
        with subprocess.Popen([exe, trial, "publish", str(stop)], text=True,
                              stdout=subprocess.PIPE) as proc:
            rows = []

            def cut_ready():
                for line in proc.stdout:
                    rows.append(line)
                    if line.strip() == "SAVE_CUT":
                        proc.kill()
                        break

            process_read(proc, cut_ready, f"save cut {stop} marker", 60)
            process_wait(proc, f"save cut {stop} process exit", 5)
        cut = "".join(rows)
        assert g.checked_steps(cut, stop) == steps[:stop+1]
        minimum = g.commits(cut)
        assert minimum == g.expected_commits(probe, stop)
        seen, temp = g.verify(helper(trial, "verify", *minimum) + inventory(trial),
                              old, new, minimum, allow_temp=True)
        assert seen >= minimum
        shutil.rmtree(trial)
    # Truncated/duplicated/reordered markers, unexpected save generations,
    # unrelated data corruption and bogus staging names cannot pass.
    reject(g.checked_steps, probe.replace("SAVE_STEP 0 ", "SAVE_STEP 1 ", 1))
    reject(g.checked_steps, "SAVE_STEP 0 write before\n", 0)
    reject(g.checked_steps, "SAVE_STEP 0 write before\nSAVE_CUT\nSAVE_GUEST_OK\n", 0)
    reject(g.commits, "SAVE_STATE_COMMITTED\nSAVE_BATTERY_COMMITTED\n")
    reject(g.verify, new_log.replace("battery=1", "battery=0"), old, new, (0, 0))
    old_log = helper(seed, "verify", 0, 0) + inventory(seed)
    reject(g.verify, old_log, old, new, (1, 0))
    reject(g.verify, old_log.replace(old["profile/other.srm"], "0"*64), old, new, (0, 0))
    reject(g.verify, old_log.replace(g.STATE, "missing"), old, new, (0, 0))
    reject(g.verify, old_log + "\nSAVE_FILE " + "0"*64 + "  ./profile/.bird-save-AAAAAA", old, new, (0, 0), allow_temp=True)
    reject(g.digest_inventory, old_log + "\nSAVE_FILE " + old[g.STATE] + "  ./" + g.STATE)
    print(f"Host oracle: {len(steps)} probe boundaries, four process cuts, negative contracts PASS; no guest")
