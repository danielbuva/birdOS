"""Read-only comparison of reader captures for the layout A spare. Never writes a device."""
import argparse
import hashlib
from pathlib import Path

import offline
from trial_update import check_prefix


def expected_trial(prefix, area, candidate, loader, *, sectors=121561088):
    check_prefix(prefix, offline.CONTROL, sectors)
    offline.require(len(area) == 1 << 20 and prefix[8192:8192+len(area)] == area,
                    "loader backup differs from original prefix")
    offline.require(loader != offline.CONTROL and len(candidate) == 411977,
                    "expected a distinct trial image")
    # The final partial sector must retain the card's own tail bytes.
    trial = prefix[:8192] + candidate + prefix[8192+len(candidate):]
    check_prefix(trial, loader, sectors)
    return trial


def check_capture(prefix, trial, captured, state):
    expected = {"original": prefix, "trial": trial}[state]
    offline.require(captured == expected, "unexpected prefix, stop and diagnose with the reader")
    return hashlib.sha256(expected).hexdigest()


def read(path, length):
    offline.require(offline.regular(path).stat().st_size == length, "wrong capture length")
    return path.read_bytes()


def check(args):
    prefix = read(args.prefix, 16 << 20)
    trial = expected_trial(prefix, read(args.area, 1 << 20), read(args.image, 411977),
                           args.loader, sectors=args.sectors)
    digest = check_capture(prefix, trial, read(args.capture, 16 << 20), args.state)
    # Compare the complete selected OS against the independently signed
    # inventory. Check that both the incoming and restored loader support it.
    active = offline.current(args.flash, args.data)
    edge = offline.verify(args.bundle, args.public)
    offline.require(active in (edge["base"], edge["target"]), "OS outside signed edge")
    for loader in (offline.CONTROL, args.loader):
        offline.compatible(active["boot"], active["runtime"], loader)
    print(args.state, active["release"], "matched prefix SHA256", digest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sectors", type=int, default=121561088,
                        help="independently verified layout A card capacity in 512-byte sectors (default Card C)")
    parser.add_argument("state", choices=("original", "trial"))
    parser.add_argument("loader", choices=offline.LOADERS.keys() - {offline.CONTROL})
    for field in ("prefix", "area", "image", "capture", "flash", "data", "bundle", "public"):
        parser.add_argument(field, type=Path)
    check(parser.parse_args())
