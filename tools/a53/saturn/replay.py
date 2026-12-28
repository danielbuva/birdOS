#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Play all four free courses. Compare every pixel, sample and save byte."""
import argparse
import hashlib
import os
from pathlib import Path
import random
import struct
import subprocess
import tempfile

IMAGE = 320 * 224 * 4
STEREO = 4 + 735 * 8
RECORD = struct.Struct("<5I")
SIZES = {"pixels": IMAGE, "samples": STEREO, "machine": RECORD.size}
FAULTS = {"pixel": "pixels", "sound": "samples", "machine": "machine", "state": "state"}


def environment(**options):
    env = {k: v for k, v in os.environ.items() if not k.startswith("SATURN_")}
    # In the original core Vdp1Reset clears only sizeof(pointer) bytes
    # and the GLES state writer allocates a screenshot without filling it.
    # Give both processes the same fresh memory. Compare every output byte.
    env.update(LIBGL_ALWAYS_SOFTWARE="1", EGL_PLATFORM="surfaceless", LP_NUM_THREADS="1",
               MALLOC_PERTURB_="255", GLIBC_TUNABLES="glibc.malloc.tcache_count=0", **options)
    return env


def check(ok, message):
    if not ok:
        raise ValueError(message)


def frames(data, length):
    for i in range(0, len(data), length):
        yield data[i:i+length]


def read(directory, count, save=False):
    out = {}
    for name, size in SIZES.items():
        data = (directory / name).read_bytes()
        check(len(data) == count * size, f"{name} wrong length {len(data)} for {count} frames")
        out[name] = data
    for chunk in frames(out["samples"], STEREO):
        check(struct.unpack_from("<I", chunk)[0] == 735, "wrong sample count")
    if save:
        data = (directory / "state").read_bytes()
        check(len(data) == 5218436 and data[:4] == b"YSS\x01" and data[4845869:4845873] == b"REST",
              "missing or truncated position")
        out["state"] = data
    return out


def live(out, keys):
    # Observe both the scrolling background and the glider. The first
    # few frames include setup and the first transfer to video RAM.
    images = list(frames(out["pixels"], IMAGE))[14:]
    check(len(set(images)) >= len(images) * 3 // 4, "frozen picture")
    check(all(len(set(struct.iter_unpack("<I", f))) > 9 for f in images), "missing layer")
    check(any(b"\xf8\xd8\x40\xff" in f for f in images), "no gold seeds")
    samples = list(frames(out["samples"], STEREO))[14:]
    check(any(any(b[4:]) and b[4:2944] != b[2944:] for b in samples), "no stereo effect")
    records = list(RECORD.iter_unpack(out["machine"]))
    check(len(set(pos for _, _, _, pos, _ in records)) >= 5, "no steering")
    for i in range(14, len(keys)):
        check(records[i][2] == records[i-1][2] + 1 and records[i][4] == keys[i],
              f"missed input at frame {i}")


def differences(left, right):
    return [name for name in left.keys() | right.keys() if left.get(name) != right.get(name)]


def same(left, right, label):
    for name in differences(left, right):
        a, b = left[name], right[name]
        i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        raise ValueError(f"{label} {name} differs at byte {i}, frame {i // SIZES.get(name, len(a))}")


def run(build, game, keys, mode, action, at, state=None, record=False, fault=None, *, blank=False, cache=None):
    with tempfile.TemporaryDirectory(prefix="saturn-") as tmp:
        d = Path(tmp)
        (d / "pad").write_bytes(keys)
        if state is not None:
            (d / "state").write_bytes(state)
        env = environment()
        if cache:
            env["MESA_SHADER_CACHE_DIR"] = str(cache)
        if record:
            env["SATURN_RECORD"] = "1"
        if fault:
            env["SATURN_FAULT"] = fault
        frontend = "play" if mode == "follow" else "view"
        cmd = [build / frontend, game, mode, "pad"]
        if action:
            cmd.extend([action, str(at), "state"])
        p = subprocess.run(cmd, cwd=d, env=env, capture_output=True, timeout=60 + 3 * len(keys))
        check(p.returncode == 0 and f"captured {len(keys)} frames".encode() in p.stderr,
              f"{build.name} {action} failed {p.returncode} {p.stderr[-500:]!r}")
        out = read(d, len(keys), action == "save")
        if blank:
            out["backup"] = (d / "backup").read_bytes()
            check(len(out["backup"]) == 8 * 1024 * 1024, "wrong blank backup size")
        if record:
            return out, (d / "buttons").read_bytes()
        return out


def restored(build, game, keys, mode, at, state):
    remaining = keys[at + 1:]
    return [run(build, game, remaining, mode, "load", 0, state),
            run(build, game, keys[:15] + remaining, mode, "back", 15, state)]


def check_resume(plain, resumes, at):
    for label, other, prefix in zip(("fresh", "running"), resumes, (0, 15)):
        for name, size in SIZES.items():
            # The control does not save the previous GL sprite buffer.
            # Check where its own reload differs from uninterrupted play.
            a = plain[name][(at + 1) * size:]
            b = other[name][prefix * size:]
            if name == "pixels" and a[:size] != b[:size]:
                print(f"  {label} control reload differs from continuous play on first picture only")
                a, b = a[size:], b[size:]
            same({name: a}, {name: b}, f"{label} control continuation")


# The foam on NBG0 and the strip of sand on NBG2 have distinct colors.
# Follow the left bank. The right bank is in the other half of the picture.
RIVER = [("NBG0", bytes((152, 224, 232, 255)), 0x20000),
         ("NBG2", bytes((208, 176, 96, 255)), 0x21000)]


def winding(pixels, color):
    previous = None
    for image in frames(pixels[14 * IMAGE:], IMAGE):
        x = [row.find(color, 0, 160 * 4) // 4 for row in frames(image, 320 * 4)]
        if len(set(x) - {-1}) < 20:
            return False
        if previous and sum(a != b for a, b in zip(previous, x) if min(a, b) >= 0) < 36:
            return False
        previous = x
    return previous is not None


def straighten(build, game, keys, mode, at):
    # Replay the same buttons after flattening just one table in a fresh ROM.
    with tempfile.TemporaryDirectory(prefix="river-") as folder:
        path = Path(folder) / "river"
        for name, color, address in RIVER:
            rom = bytearray(game.read_bytes())
            for row in range(1024):
                struct.pack_into(">H", rom, address + 4 * row, 96)
            path.write_bytes(rom)
            changed = run(build, path, keys, mode, "save", at)
            live(changed, keys)
            check(not winding(changed["pixels"], color), f"straight {name} bank went unseen")
            print(f"  caught a straight bank on {name}", flush=True)


def exercise(args, game):
    ref, n, at = args.control, args.frames, args.frames // 2
    rng = random.Random(8703)
    recorded, tape = run(ref, game, bytes(n), args.mode, "save", at, record=True)
    check(len(tape) == n and len(set(tape)) >= 4, "empty recording")
    if game.name in ("swarm", "river"):
        scores = {pos >> 24 for _, _, frame, pos, _ in RECORD.iter_unpack(recorded["machine"]) if frame}
        check(len(scores) > 1, "no change in score while steering")
    if args.tapes:
        (args.tapes / game.name).write_bytes(tape)
    for label, keys in [("recorded", tape), ("random", bytes(rng.randrange(16) for _ in tape))]:
        print(game.name, label, args.mode, n, "frames", flush=True)
        control = run(ref, game, keys, args.mode, "save", at)
        live(control, keys)
        if game.name == "river":
            for name, color, _ in RIVER:
                check(winding(control["pixels"], color), f"missing bends on {name}")
        if label == "recorded":
            same(control, recorded, "recording versus replay")
        print("  control", " ".join(k + "=" + hashlib.sha256(v).hexdigest()[:16] for k, v in control.items()))
        loads = restored(ref, game, keys, args.mode, at, control["state"])
        check_resume(control, loads, at)
        for trial in args.trials:
            other = run(trial, game, keys, args.mode, "save", at)
            same(control, other, trial.name)
            # Check all frames of both directions, including the first
            # displayed frame. Never trim a frame from the A/B comparison.
            for name, build, state in (("old to new", trial, control["state"]),
                                       ("new to old", ref, other["state"])):
                pair = restored(build, game, keys, args.mode, at, state)
                for want, got, how in zip(loads, pair, ("fresh", "running")):
                    same(want, got, f"{trial.name} {name} {how}")
            print(f"  {trial.name} exact including both reload directions", flush=True)
        if args.faults and label == "recorded":
            if game.name == "river":
                straighten(ref, game, keys, args.mode, at)
            for fault, stream in FAULTS.items():
                changed = run(ref, game, keys, args.mode, "save", at, fault=fault)
                check(differences(control, changed) == [stream], f"{fault} did not isolate {stream}")
                check(sum((x ^ y).bit_count() for x, y in zip(control[stream], changed[stream])) == 1,
                      f"expected one bad bit in {stream}")
                print(f"  caught one bad bit in {stream}", flush=True)
                if stream == "state":
                    # The changed low RAM byte is outside the game. Only
                    # loading it can make the machine record change.
                    broken = restored(ref, game, keys, args.mode, at, changed["state"])
                    for want, got, prefix in zip(loads, broken, (0, 15)):
                        check(differences(want, got) == ["machine"], "missed changed RAM on load")
                        pos = prefix * RECORD.size
                        check(want["machine"][:pos] == got["machine"][:pos] and
                              want["machine"][pos:pos + 4] != got["machine"][pos:pos + 4],
                              "expected the first change at the load")
                    print("  caught the RAM bit on both fresh and running loads", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("games", type=Path)
    p.add_argument("control", type=Path)
    p.add_argument("trials", nargs="*", type=Path)
    p.add_argument("--mode", choices=["step", "batch"], default="step")
    p.add_argument("--frames", type=int, default=48)
    p.add_argument("--tapes", type=Path)
    p.add_argument("--faults", action="store_true")
    p.add_argument("--game", action="append")
    args = p.parse_args()
    check(args.frames >= 36, "allow at least 36 frames for setup, save and replay")
    args.control = args.control.resolve()
    args.trials = [d.resolve() for d in args.trials]
    if args.tapes:
        args.tapes.mkdir()
    for name in args.game or ["forest", "sea", "swarm", "river"]:
        exercise(args, args.games.resolve() / name)


if __name__ == "__main__":
    main()
