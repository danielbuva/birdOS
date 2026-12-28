#!/usr/bin/env python3
"""Put a signed update behind the testers' link, once it is shown to be fit for it.

usage: publish-update.py UPDATE PLACE --key KEYFILE --trust PUBS --url URL --line TEXT
                         --tests RECORD --handheld RECORD [--owner-said-yes]

PLACE holds what testers can get now (empty or absent before the first), and gets
the new files. It is uploaded by the caller; nothing here sends anything.

A record is a JSON file, {"record": "tests" or "handheld", "sha256": of UPDATE,
"passed": true}. Both must name exactly this file. The owner's own yes is needed for
the first build testers get and for one that names other bootloaders. A release build
never goes this way. --key is testers.py's key file; the key that handhelds hold is
made from it and opens only what is written here. Needs the cryptography package.
"""
import argparse
import hashlib
import hmac
import io
import json
import os
from pathlib import Path
import re
import runpy
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "kernel/rocknix/provision"))
import handheld  # noqa: E402
import wireless  # noqa: E402

PIECE = 8 << 20   # Encrypted one by one, so a broken download goes on at a whole piece.
KEPT = 5          # Builds in the list testers see.


class Refused(Exception):
    pass


def update_key(link_key: bytes) -> bytes:
    """What a tester's card holds. It can't be turned back into the link."""
    return hmac.new(link_key, b"birdOS testers updates", hashlib.sha256).digest()


def seal(key: bytes, name: str, data: bytes) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce = os.urandom(12)
    return nonce + AESGCM(key).encrypt(nonce, data, name.encode())


def unseal(key: bytes, name: str, data: bytes) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    return AESGCM(key).decrypt(data[:12], data[12:], name.encode())


def listed(place: Path, key: bytes) -> list:
    """The builds testers have had, newest first."""
    path = place / "builds"
    if not path.is_file():
        if place.is_dir() and any(place.iterdir()):
            raise Refused(f"{place} has files and no list of builds")
        return []
    try:
        return json.loads(unseal(key, "builds", path.read_bytes()))
    except Exception:
        raise Refused(f"the list of builds in {place} was made with another key, or is damaged") from None


def check_record(path: Path, kind: str, sha: str):
    try:
        record = json.loads(path.read_text())
        said, passed, named = record["record"], record["passed"], record["sha256"]
    except (OSError, ValueError, KeyError, TypeError):
        raise Refused(f"{path} is not a {kind} record") from None
    if said != kind:
        raise Refused(f"{path} is not a {kind} record")
    if passed is not True:
        raise Refused(f"{path} does not say that {kind} passed")
    if named != sha:
        raise Refused(f"the {kind} record is for another file")


def publish(update: Path, place: Path, link_key: bytes, trust: Path, url: str, line: str,
            tests: Path, ran: Path, owner=False, piece=PIECE) -> dict:
    line = line.strip()
    if not line or "\n" in line or len(line) > 120:
        raise Refused("say what changed in one line, 120 characters at most")
    with update.open("rb") as source:
        sha = hashlib.file_digest(source, "sha256").hexdigest()
    check_record(tests, "tests", sha)
    check_record(ran, "handheld", sha)
    try:
        desc, archive = handheld.read_update(update, trust)
        archive.close()
        number, release, loaders = desc["build"], desc["release"], sorted(desc["loaders"])
    except (OSError, ValueError, KeyError) as error:
        raise Refused(f"{update}: {error}") from None
    if not re.fullmatch(r"v\d+\.\d+\.\d+-dev\.\d+-i[0-9a-f]{7}", release):
        raise Refused(f"{release} is not a development build; a release does not go to testers this way")
    key = update_key(link_key)
    before = listed(place, key)
    if before and number <= before[0]["build"]:
        raise Refused(f"build {number} is not newer than build {before[0]['build']}, which testers have")
    if not before and not owner:
        raise Refused("the first build for testers needs the owner's own yes")
    if before and loaders != before[0]["loaders"] and not owner:
        raise Refused("this build names other bootloaders, which needs the owner's own yes")
    builds = [dict(build=number, release=release, line=line, sha256=sha, loaders=loaders,
                   bytes=update.stat().st_size)] + before[:KEPT - 1]

    place.mkdir(parents=True, exist_ok=True)
    pieces = -(-update.stat().st_size // piece)
    name = f"update-{number}"
    with update.open("rb") as source, (place / f"{name}.new").open("wb") as out:
        for n in range(pieces):
            out.write(seal(key, f"update {number} {n} {pieces}", source.read(piece)))
    os.replace(place / f"{name}.new", place / name)
    with tempfile.TemporaryDirectory() as tmp:
        small = Path(tmp) / "newest"
        wireless.announce(update, url, small)
        (place / "newest").write_bytes(seal(key, "newest", small.read_bytes()))
    # The list is written last: until then the step can simply be run again.
    (place / "builds").write_bytes(seal(key, "builds", json.dumps(builds).encode()))
    for old in place.glob("update-*"):
        if old.name != name:
            old.unlink()
    return builds[0]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("update", type=Path)
    parser.add_argument("place", type=Path)
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--trust", type=Path, required=True, help="the release key's public half")
    parser.add_argument("--url", required=True, help="where testers' handhelds will find the update file")
    parser.add_argument("--line", required=True, help="one plain line on what changed")
    parser.add_argument("--tests", type=Path, required=True)
    parser.add_argument("--handheld", type=Path, required=True)
    parser.add_argument("--owner-said-yes", action="store_true")
    args = parser.parse_args(argv)
    link_key = runpy.run_path(str(HERE / "testers.py"))["key_from"](args.key)
    try:
        made = publish(args.update, args.place, link_key, args.trust, args.url, args.line,
                       args.tests, args.handheld, args.owner_said_yes)
    except Refused as error:
        raise SystemExit(f"not published: {error}")
    print(f"{made['release']}: build {made['build']} is ready in {args.place}. Nothing has been uploaded.")


if __name__ == "__main__":
    main()
