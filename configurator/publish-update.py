#!/usr/bin/env python3
"""Put a signed update behind the testers' link, once it is shown to be fit for it.

usage: publish-update.py UPDATE PLACE --key KEYFILE --trust PUBS --tests RECORD --handheld RECORD
                         --sources BUNDLE [--given MANIFEST] [--looks DIR] [--upload] [--owner-said-yes]

PLACE gets the encrypted files. Without --upload nothing is sent, and PLACE holds what
testers can get now (empty or absent before the first). With --upload it must be
absent: the lists are fetched from the release first, the new files are uploaded and
the page is built again. The release itself is never made here.

RECORD files are JSON and name UPDATE by its SHA-256 (README.md, "Later builds").
BUNDLE is source-bundle.py's output for the same commit. Only its files that testers
don't have yet are added; --given names a manifest of sources they got another way.
--looks holds the themes and languages the update lists. The owner's own yes is needed
for the first build testers get and for one that names other bootloaders. A release
build never goes this way. Needs the cryptography package.
"""
import argparse
import csv
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "kernel/rocknix/provision"))
import handheld  # noqa: E402
import wireless  # noqa: E402

TAG = "testers-updates"
PLACE = f"https://github.com/danielbuva/birdOS/releases/download/{TAG}"
KEPT = 5  # Builds in the list testers see.
TESTS = ("release_sh", "github_run", "starts_and_first_press", "update_from_testers_build")
# What has to pass as well when something was changed: {what changed: checks}.
TESTS_IF = {"updater_filesystem_or_start": ("power_cut_cases",), "kernel_fast_start_or_late_code": ("failure_cases",)}
UNIT = ("five_starts", "power_off", "game_save", "sound", "wifi", "lid")
UNIT_IF = {"kernel_or_card_speed": ("restarts_50", "compare_1gb")}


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


def seal_pieces(key: bytes, what: str, source: Path, out: Path, piece: int):
    """A big file, encrypted piece by piece. Each piece knows its number and how many there are."""
    count = -(-source.stat().st_size // piece)
    with source.open("rb") as read, (out.with_name(out.name + ".new")).open("wb") as write:
        for n in range(count):
            write.write(seal(key, f"{what} {n} {count}", read.read(piece)))
    os.replace(out.with_name(out.name + ".new"), out)


def source_name(key: bytes, sha: str) -> str:
    return "source-" + hmac.new(key, sha.encode(), hashlib.sha256).hexdigest()[:32]


def along_name(name: str) -> str:
    """One file per theme or language on the release, whatever its number."""
    return "along-" + re.sub(r"-\d+(?=\.birdapp$)", "", Path(name).name)


def opened(place: Path, key: bytes, name: str) -> list:
    path = place / name
    if not path.is_file():
        return []
    try:
        return json.loads(unseal(key, name, path.read_bytes()))
    except Exception:
        raise Refused(f"{name} in {place} was made with another key, or is damaged") from None


def digest(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def read_record(path: Path, kind: str, sha: str, always, when) -> dict:
    try:
        record = json.loads(path.read_text())
        said, named = record["record"], record["sha256"]
    except (OSError, ValueError, KeyError, TypeError):
        raise Refused(f"{path} is not a {kind} record") from None
    if said != kind:
        raise Refused(f"{path} is not a {kind} record")
    if named != sha:
        raise Refused(f"the {kind} record is for another file")
    needed, changed = list(always), record.get("changed")
    for what, checks in when.items():
        if not isinstance(changed, dict) or type(changed.get(what)) is not bool:
            raise Refused(f"the {kind} record has to say true or false for changed.{what}")
        if changed[what]:
            needed += checks
    for check in needed:
        value = record.get(check)
        # The GitHub run is named by its address; everything else is true.
        if not (value is True or check == "github_run" and isinstance(value, str) and value.startswith("https://")):
            raise Refused(f"the {kind} record does not say that {check} passed")
    return record


def bundled(sources: Path, commit: str) -> dict:
    """{sha256: file} of a complete source bundle of this commit."""
    if (sources / "MISSING.txt").exists():
        raise Refused(f"the sources are incomplete, see {sources / 'MISSING.txt'}")
    try:
        with (sources / "MANIFEST.tsv").open(newline="") as f:
            rows = list(csv.DictReader(f, delimiter="\t"))
        files = {row["sha256"]: sources / row["file"] for row in rows if row["sha256"]}
        ours = [row for row in rows if row["file"].startswith("birdos/")]
    except (OSError, KeyError):
        raise Refused(f"{sources} is not a source bundle") from None
    if len(ours) != 1 or not ours[0]["origin"].endswith(" at " + commit):
        raise Refused(f"the sources are not of commit {commit[:12]}")
    return files


def publish(update: Path, place: Path, link_key: bytes, trust: Path, tests: Path, ran: Path, sources: Path,
            looks=None, given=(), owner=False, url=PLACE, piece=None) -> list:
    """Returns the new files in PLACE, in the order to upload them."""
    piece = piece or wireless.PIECE
    sha = digest(update)
    tested = read_record(tests, "tests", sha, TESTS, TESTS_IF)
    unit = read_record(ran, "handheld", sha, UNIT, UNIT_IF)
    line, commit = str(tested.get("what_changed", "")).strip(), str(tested.get("commit", ""))
    if not 0 < len(line) <= 60 or not line.isascii() or not line.isprintable():
        raise Refused("the tests record says what_changed in one plain line of 60 characters at most")
    if not re.fullmatch("[0-9a-f]{40}", commit):
        raise Refused("the tests record names the commit in full")
    if not str(unit.get("unit", "")).strip():
        raise Refused("the handheld record names the unit")
    try:
        desc, archive = handheld.read_update(update, trust)
        number, release, loaders = desc["build"], desc["release"], sorted(desc["loaders"])
        listed = handheld.signed_text(archive, dict(desc, boot=desc.get("boot", {})), handheld.ALONG_LIST)
        archive.close()
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        raise Refused(f"{update}: {error}") from None
    if not re.fullmatch(r"v\d+\.\d+\.\d+-dev\.\d+-i[0-9a-f]{7}", release):
        raise Refused(f"{release} is not a development build; a release does not go to testers this way")
    key = update_key(link_key)
    before = opened(place, key, "builds")
    if before and number <= before[0]["build"]:
        raise Refused(f"build {number} is not newer than build {before[0]['build']}, which testers have")
    if not before and not owner:
        raise Refused("the first build for testers needs the owner's own yes")
    if before and unit.get("from_build") != before[0]["build"]:
        raise Refused(f"the handheld has to get it over build {before[0]['build']}, which testers have")
    if before and loaders != before[0]["loaders"] and not owner:
        raise Refused("this build names other bootloaders, which needs the owner's own yes")

    # Every file the update lists beside it, and the sources testers don't have yet.
    along = []
    for row in listed.splitlines():
        name, size, want = row.split("\t")[:3]
        path = looks / name if looks else None
        if not path or not path.is_file() or (path.stat().st_size, digest(path)) != (int(size), want):
            raise Refused(f"--looks has no {name} as the update lists it")
        along.append((name, path))
    files = bundled(sources, commit)
    have = set(opened(place, key, "sources"))
    for manifest in given:
        with manifest.open(newline="") as f:
            have |= {row["sha256"] for row in csv.DictReader(f, delimiter="\t")}
    new = {s: p for s, p in files.items() if s not in have}
    for want, path in new.items():
        if not path.is_file() or digest(path) != want:
            raise Refused(f"the source file {path} is not what its manifest says")

    place.mkdir(parents=True, exist_ok=True)
    for old in place.glob("update-*"):
        old.unlink()
    out = []

    def small(name, data, asset=None):
        (place / (asset or name)).write_bytes(seal(key, name, data))
        out.append(place / (asset or name))

    for want, path in sorted(new.items()):
        seal_pieces(key, f"source {want}", path, place / source_name(key, want), piece)
        out.append(place / source_name(key, want))
    for name, path in along:
        small(Path(name).name, path.read_bytes(), along_name(name))
    seal_pieces(key, f"update {number}", update, place / f"update-{number}", piece)
    out.append(place / f"update-{number}")
    small(f"manifest-{number}", (sources / "MANIFEST.tsv").read_bytes())
    with tempfile.TemporaryDirectory() as tmp:
        newest = Path(tmp) / "newest"
        wireless.announce(update, f"{url}/update-{number}", newest)
        with zipfile.ZipFile(newest, "a") as z:
            z.writestr("news", line)
        small("newest", newest.read_bytes())
    small("sources", json.dumps(sorted(have | set(files))).encode())
    # The list is written last: until then the step can simply be run again.
    builds = [dict(build=number, release=release, line=line, sha256=sha, loaders=loaders, piece=piece,
                   bytes=update.stat().st_size)] + before[:KEPT - 1]
    small("builds", json.dumps(builds).encode())
    return out


def gh(*words):
    return subprocess.run(["gh", *words], capture_output=True, text=True)


def fetch_lists(place: Path):
    if place.exists():
        raise Refused(f"with --upload, {place} must not exist yet")
    seen = gh("release", "view", TAG, "--json", "assets", "-q", ".assets[].name")
    if seen.returncode:
        raise Refused(f"there is no release {TAG}; making it needs the owner's own yes")
    place.mkdir(parents=True)
    for name in {"builds", "sources"} & set(seen.stdout.split()):
        got = gh("release", "download", TAG, "--pattern", name, "--dir", str(place))
        if got.returncode:
            raise Refused(f"{name} could not be fetched: {got.stderr.strip()}")


def upload(files: list):
    for path in files:
        sent = gh("release", "upload", TAG, str(path), "--clobber")
        if sent.returncode:
            raise Refused(f"{path.name} was not uploaded: {sent.stderr.strip()}. Run it again with an empty PLACE.")
    if gh("workflow", "run", "pages.yml").returncode:
        print("Uploaded. Start the pages workflow by hand, so that the page lists the build.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("update", type=Path)
    parser.add_argument("place", type=Path)
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--trust", type=Path, required=True, help="the release key's public half")
    parser.add_argument("--tests", type=Path, required=True)
    parser.add_argument("--handheld", type=Path, required=True)
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--given", type=Path, action="append", default=[])
    parser.add_argument("--looks", type=Path)
    parser.add_argument("--upload", action="store_true")
    parser.add_argument("--owner-said-yes", action="store_true")
    args = parser.parse_args(argv)
    link_key = runpy.run_path(str(HERE / "testers.py"))["key_from"](args.key)
    try:
        if args.upload:
            fetch_lists(args.place)
        files = publish(args.update, args.place, link_key, args.trust, args.tests, args.handheld, args.sources,
                        args.looks, args.given, args.owner_said_yes)
        if args.upload:
            upload(files)
    except Refused as error:
        raise SystemExit(f"not published: {error}")
    print(f"{len(files)} files are ready in {args.place}." + (" Uploaded." if args.upload else " Nothing was uploaded."))


if __name__ == "__main__":
    main()
