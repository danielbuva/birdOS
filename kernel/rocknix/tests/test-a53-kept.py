#!/usr/bin/env python3
"""Kept code (docs/KEPT_CODE.md): the tools make it from a recorded run, the prover accepts
what they made and refuses pieces that were made wrong on purpose.

The fixture is one run of the translator check's own test disc (kind 1), cut down to the
translated blocks. Needs the Z3 solver's Python library (pip install z3-solver)."""
import collections
import copy
import hashlib
from pathlib import Path
import random
import struct
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "kernel/rocknix/tests/fixtures/kept/kind-1"
sys.path.insert(0, str(ROOT / "tools/a53/kept"))

try:
    import z3  # noqa: F401
except ImportError:
    print("SKIP: the Z3 solver's Python library is not installed")
    sys.exit(77)

import a64  # noqa: E402
import mutate  # noqa: E402
import prove  # noqa: E402
import region  # noqa: E402

# The kept file the tools gave for this fixture when the laboratory core ran it (2026-12-25)
KEPT_SHA256 = "73b48fe9fd0a885d"
NOP = 0xd503201f
failures = []


def check(what, ok, more=""):
    print(("ok   " if ok else "FAIL ") + what + (": " + str(more) if more and not ok else ""))
    if not ok:
        failures.append(what)


def verdict(kept, hint):
    """None when the prover accepts the piece, else why it refuses."""
    try:
        prove.Piece(kept, hint, collections.Counter(), timeout=5000).prove()
    except prove.Refused as e:
        return str(e)
    return None


def changed(kept, hint, at, word):
    k, h = copy.deepcopy(kept), copy.deepcopy(hint)
    words = mutate.words_of(k["code"])
    words[at] = word
    k["code"] = struct.pack(f"<{len(words)}I", *words)
    h["code"] = k["code"].hex()
    return k, h


def main():
    with tempfile.TemporaryDirectory(prefix="bird-kept-test-") as name:
        out = Path(name) / "kind-1.kept"
        pieces, covered, total, reasons = region.make(f"{FIXTURE}.rec", f"{FIXTURE}.lines", f"{FIXTURE}.jumps")
        region.write_kept(str(out), pieces)
        data = out.read_bytes()
        kept = prove.read_kept(str(out))

        check("three pieces from eleven blocks, over 99% of the translated cycles",
              len(pieces) == 3 and sum(len(p["members"]) for p in pieces) == 11 and covered > 0.99 * total, (len(pieces), covered / total))
        check("the same kept file as the laboratory core ran", hashlib.sha256(data).hexdigest().startswith(KEPT_SHA256), hashlib.sha256(data).hexdigest()[:16])

        stats = collections.Counter()
        for n, (k, h) in enumerate(zip(kept, pieces)):
            try:
                prove.Piece(k, h, stats).prove()
                check(f"piece {n} is proven", True)
            except prove.Refused as e:
                check(f"piece {n} is proven", False, e)
        check("the proof looked at every access to the game's memory", stats["accesses to the game's memory"] == 33, dict(stats))

        # One wrong bit anywhere in the file is noticed before anything is read from it
        for at in (16, 40, len(data) // 2, len(data) - 1):
            bad = bytearray(data)
            bad[at] ^= 4
            (Path(name) / "bad.kept").write_bytes(bad)
            try:
                prove.read_kept(str(Path(name) / "bad.kept"))
                check(f"a wrong bit at byte {at} of the file is noticed", False)
            except (prove.Refused, struct.error, IndexError, ValueError):
                check(f"a wrong bit at byte {at} of the file is noticed", True)

        # Wrong on purpose, each a well-formed piece as a faulty tool would write it
        k, h = kept[0], pieces[0]
        words = mutate.words_of(k["code"])
        check("the piece starts by counting the block's cycles", (words[0] & 0xffc003ff) == 0x7100037b, hex(words[0]))
        lie = changed(k, h, 0, words[0] + (1 << 10))
        check("one cycle too many is refused", verdict(*lie) is not None)

        homes = {(x["offset"], x["reg"]) for x in h["homes"] if x["written"] and x["cls"] != "v"}
        stores = [i for i, w in enumerate(words)
                  if (w & 0xffc003e0) == 0xb9000380 and (((w >> 10) & 0xfff) * 4, w & 31) in homes]
        check("the piece writes its registers back to the console's state", len(stores) >= 8, len(stores))
        refused = sum(verdict(*changed(k, h, at, NOP)) is not None for at in stores)
        check("every write back that is left out is refused", refused == len(stores), f"{refused} of {len(stores)}")

        accesses = [i for i, w in enumerate(words) if (w & 0x3b200c00) == 0x38200800 and ((w >> 5) & 31) == 29]
        check("the piece reads and writes the game's memory", len(accesses) >= 4, len(accesses))
        refused = sum(verdict(*changed(k, h, at, NOP)) is not None for at in accesses)
        check("every access to the game's memory that is left out is refused", refused == len(accesses), f"{refused} of {len(accesses)}")
        refused = sum(verdict(*changed(k, h, at, words[at] ^ (1 << 30))) is not None for at in accesses)
        check("every access of another width is refused", refused == len(accesses), f"{refused} of {len(accesses)}")

        moved = copy.deepcopy(k), copy.deepcopy(h)
        a, b = moved[0]["members"][0], moved[0]["members"][1]
        a["entry"], b["entry"] = b["entry"], a["entry"]
        moved[1]["members"][0]["entry"], moved[1]["members"][1]["entry"] = moved[1]["members"][1]["entry"], moved[1]["members"][0]["entry"]
        check("two ways in exchanged are refused", verdict(*moved) is not None)

        # And at random: the prover may accept a change only when it makes no difference, which this
        # test cannot judge. It must not fall over, and most changes do make a difference.
        rng = random.Random(7)
        tally = collections.Counter()
        while tally["made"] < 40:
            n = rng.randrange(len(kept))
            m = mutate.mutate(rng, kept[n], pieces[n])
            if m is None:
                continue
            tally["made"] += 1
            try:
                tally["refused" if verdict(m[1], m[2]) is not None else "accepted"] += 1
            except Exception as e:  # noqa: BLE001
                tally["fell over"] += 1
                print("     the prover fell over on:", m[0], repr(e)[:160])
        check("40 pieces changed at random: the prover never falls over", tally["fell over"] == 0, dict(tally))
        check("and refuses at least 30 of them", tally["refused"] >= 30, dict(tally))

        # The decoder knows every instruction the tools wrote
        unknown = [hex(w) for k in kept for w in mutate.words_of(k["code"]) if a64.decode(w) is None]
        check("the decoder knows every instruction of the kept code", not unknown, unknown[:4])

    if failures:
        print(f"{len(failures)} failed")
        sys.exit(1)
    print("kept code: all checks passed")


if __name__ == "__main__":
    main()
