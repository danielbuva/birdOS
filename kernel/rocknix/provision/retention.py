#!/usr/bin/env python3
"""Gate an already-signed flat birdOS lab channel. No keys, uploads or in-place GC."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import BadZipFile

import delivery
import offline as u
import selection as chooser

SCHEMA = "bird-repair-retention-v1"
DIGEST = r"[0-9a-f]{64}"
REPAIR = re.compile(r"birdOS-repair-(" + DIGEST + r")\.zip")
DISCOVERY = re.compile(r"birdOS-" + DIGEST + "(?:-" + DIGEST + r")?\.zip")


def digest(value):
    return isinstance(value, str) and re.fullmatch(DIGEST, value)


def receipt_row(receipt, public, plan):
    u.require(receipt.is_dir() and not receipt.is_symlink(), "expected independent receipt")
    transition = u.signed_transition(receipt, public)
    if plan is not None:
        u.match_selection(plan, transition["target"])
    row = dict(transition=hashlib.sha256(u.encode(transition)).hexdigest(),
               signature=u.record(receipt/"update.sig")[1], selection=plan)
    return row, transition


def inspect(stream, public, row, transition):
    with TemporaryDirectory() as work:
        dest = Path(work)/"verified"
        delivery.unpack(stream, public, transition["base"], dest, {}, transition, row["selection"])
        u.require(u.record(dest/"update.sig")[1] == row["signature"], "different receipt signature")


def entry(receipt, public, archive, *, selection=None):
    """Produce one candidate row, not approval. Pin archive identity separately."""
    plan = chooser.read(selection) if selection is not None else None
    row, transition = receipt_row(receipt, public, plan)
    u.require(archive.name == delivery.repair_name(transition), "expected the immutable repair name")
    before = delivery.identity(u.regular(archive).stat())
    with archive.open("rb") as stream:
        inspect(stream, public, row, transition)
    row["archive_bytes"], row["archive_sha256"] = u.record(archive)
    u.require(delivery.identity(archive.stat()) == before, "archive changed during review")
    return row


def load(path):
    u.require(u.regular(path).stat().st_size <= 8 << 20, "oversized repair ledger")
    raw = path.read_bytes()
    data = json.loads(raw)
    u.require(isinstance(data, dict) and set(data) == {"schema", "supported", "withdrawn"}
              and data["schema"] == SCHEMA and raw == u.encode(data), "invalid repair ledger")
    for kind in ("supported", "withdrawn"):
        rows = data[kind]
        u.require(isinstance(rows, list), "expected a list of repairs")
        previous = ""
        for row in rows:
            u.require(isinstance(row, dict) and digest(row.get("transition"))
                      and row["transition"] > previous, "expected sorted, unique transition hashes")
            previous = row["transition"]
            if kind == "supported":
                u.require(set(row) == {"transition", "signature", "archive_bytes", "archive_sha256",
                                       "selection"} and digest(row["archive_sha256"])
                          and digest(row["signature"]) and type(row["archive_bytes"]) is int
                          and row["archive_bytes"] > 0, "invalid pinned repair")
                if row["selection"] is not None:
                    chooser.validate(row["selection"])
            else:
                u.require(set(row) == {"transition", "reason"} and isinstance(row["reason"], str)
                          and row["reason"].strip(), "explicit withdrawal requires a reason")
    u.require(not ({row["transition"] for row in data["supported"]} &
                   {row["transition"] for row in data["withdrawn"]}), "conflicting support status")
    return data


def continuation(data, old):
    active = {row["transition"]: row for row in data["supported"]}
    retired = {row["transition"]: row for row in data["withdrawn"]}
    known = set()
    if old is not None:
        for row in old["supported"]:
            key = row["transition"]
            known.add(key)
            u.require(key in retired or active.get(key) == row, "repair dropped or repacked")
        for row in old["withdrawn"]:
            key = row["transition"]
            known.add(key)
            u.require(retired.get(key) == row, "withdrawal history changed")
    u.require(retired.keys() <= known, "cannot withdraw an unknown repair")


def refresh(root, cache, directory, lock):
    from tuf.api.metadata import Metadata

    delivery.refresh(root, cache, "file:///", lock, None, offline=directory)
    accepted = json.loads((cache/"accepted.json").read_bytes())
    roles = {name: Metadata.from_file(str(cache/(name+".json"))).signed
             for name in ("root", "targets")}
    u.require(not roles["targets"].delegations, "expected flat top-level targets")
    start = Metadata.from_file(str(root)).signed.version
    names = [f"{version}.root.json" for version in range(start + 1, accepted["root"][0] + 1)]
    names.append("timestamp.json")
    for role in ("snapshot", "targets"):
        prefix = str(accepted[role][0])+"." if roles["root"].consistent_snapshot else ""
        names.append(prefix+role+".json")
    return accepted, names, roles["targets"].targets


def compare_current(root, directory, accepted):
    # The persistent client can reuse earlier cached targets. A fresh one
    # must also be able to obtain today's complete root-to-target chain.
    with TemporaryDirectory() as tmp:
        cache = Path(tmp)
        with (cache/"client.lock").open("ab") as lock:
            current, names, files = refresh(root, cache, directory, lock)
        u.require(accepted == current, "fresh and historical views differ")
        return names, files


def copy(source, dest):
    with u.regular(source).open("rb") as src, dest.open("xb") as dst:
        shutil.copyfileobj(src, dst, 1 << 20)
        dst.flush()
        os.fsync(dst.fileno())


def verify_files(directory, files, repairs, public):
    listed = set()
    for name, info in files.items():
        repair = REPAIR.fullmatch(name)
        u.require((repair or DISCOVERY.fullmatch(name)) and info.path == name
                  and type(info.length) is int and info.length > 0
                  and digest(info.hashes.get("sha256")), "unexpected release target")
        if repair:
            key = repair.group(1)
            u.require(key in repairs, "unapproved or withdrawn repair advertised")
            row, meta = repairs[key]
            u.require(info.length == row["archive_bytes"] and
                      info.hashes["sha256"] == row["archive_sha256"], "immutable archive changed")
            listed.add(name)
        path = u.regular(directory/name)
        before = delivery.identity(path.stat())
        with path.open("rb") as stream:
            info.verify_length_and_hashes(stream)
            if repair:
                stream.seek(0)
                inspect(stream, public, row, meta)
            u.require(before == delivery.identity(os.fstat(stream.fileno())), "asset changed")
        u.require(before == delivery.identity(path.stat()), "asset replaced")
    u.require(listed == {delivery.repair_name(meta) for _, meta in repairs.values()},
              "supported repair not listed by current signed targets")
    return sorted(listed)


def export_files(root, accepted, directory, names, files, repairs, public, dest):
    from tuf.api.metadata import Metadata

    with delivery.exclusive(dest.parent), TemporaryDirectory(dir=dest.parent) as tmp:
        u.require(not os.path.lexists(dest), "use a new export directory")
        stage = Path(tmp)/"export"
        stage.mkdir()
        anchor = stage/f"{Metadata.from_file(str(root)).signed.version}.root.json"
        copy(root, anchor)
        # A fresh verifier uses the external pin, not the bootstrap copy.
        u.require(u.record(anchor)[1] == accepted["anchor"], "different exported root")
        for name in [*names, *files]:
            copy(directory/name, stage/name)
        u.sync_dir(stage)
        # Re-open the detached copy without borrowing source or client history.
        _, exported = compare_current(root, stage, accepted)
        verify_files(stage, exported, repairs, public)
        u.require(not os.path.lexists(dest), "export destination changed")
        stage.rename(dest)
        u.sync_dir(dest.parent)


def check_support(cache, data, old, lock):
    # Keep two independently replaced copies. A single lost file must not
    # let a stale external ledger silently drop a later approved repair.
    copies = [cache/"support.json", cache/"support.floor.json"]
    known = {path: load(path) for path in copies if os.path.lexists(path)}
    for prior in known.values():
        continuation(data, prior)
    if len(known) < len(copies) and old is None:
        u.require(not known and not os.path.lexists(cache/"accepted.json")
                  and not os.fstat(lock.fileno()).st_size,
                  "missing support history; supply the last approved ledger")
        u.require(data["supported"] and not data["withdrawn"], "need a supported enrollment set")
    return [path for path in copies if known.get(path) != data]


def record_support(path, data):
    with TemporaryDirectory(dir=path.parent) as tmp:
        pending = Path(tmp)/"approved"
        with pending.open("xb") as stream:
            stream.write(u.encode(data))
            stream.flush()
            os.fsync(stream.fileno())
        u.require(load(pending) == data, "support readback changed")
        pending.replace(path)
        u.sync_dir(path.parent)


def review(ledger, previous, public, root, cache, directory, *, export=None):
    """Review a frozen channel with an independently approved receipt ledger."""
    u.require(directory.is_dir() and not directory.is_symlink(), "expected channel directory")
    trusted = [ledger, public, root, cache]
    if previous is not None:
        trusted.append(previous)
    for path in trusted:
        u.require(not path.resolve().is_relative_to(directory.resolve()), "trust on release media")
    for path in [ledger, previous, public, root, directory, export]:
        if path is not None:
            u.require(not path.resolve().is_relative_to(cache.resolve()), "keep cache separate")
    if export is not None:
        u.require(not os.path.lexists(export) and
                  not export.resolve().is_relative_to(directory.resolve()),
                  "use a new, separate export directory")
    data = load(ledger)
    old = load(previous) if previous is not None else None
    if old is not None:
        continuation(data, old)
    repairs = {}
    for row in data["supported"]:
        key = row["transition"]
        signed, meta = receipt_row(ledger.parent/key, public, row["selection"])
        u.require(signed["transition"] == key and signed["signature"] == row["signature"],
                  "receipt does not match approved transition")
        repairs[key] = row, meta

    if not os.path.lexists(cache):
        cache.mkdir(mode=0o700)
        u.sync_dir(cache.parent)
    u.require(cache.is_dir() and not cache.is_symlink() and cache.stat().st_uid == os.geteuid()
              and not cache.stat().st_mode & 0o022, "invalid private cache")
    if os.path.lexists(cache/"client.lock"):
        u.require(u.regular(cache/"client.lock").stat().st_nlink == 1, "invalid cache lock")
    with (cache/"client.lock").open("ab") as lock, delivery.exclusive(directory):
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        pending = check_support(cache, data, old, lock)
        accepted, _, _ = refresh(root, cache, directory, lock)
        names, files = compare_current(root, directory, accepted)
        archives = verify_files(directory, files, repairs, public)
        for path in pending:
            record_support(path, data)
        if export is not None:
            export_files(root, accepted, directory, names, files, repairs, public, export)
    return dict(schema=SCHEMA, supported=len(repairs), withdrawn=len(data["withdrawn"]),
                root=accepted["root"][0], targets=accepted["targets"][0], archives=archives)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    add = commands.add_parser("entry", help="verify and print a candidate support row")
    add.set_defaults(run=entry)
    for name in ("receipt", "public", "archive"):
        add.add_argument(name, type=Path)
    add.add_argument("--selection", type=Path)
    check = commands.add_parser("review", help="verify current signed targets AND archive bytes")
    check.set_defaults(run=review)
    for name in ("ledger", "public", "root", "cache", "directory"):
        check.add_argument(name, type=Path)
    check.add_argument("--previous", type=Path)
    check.add_argument("--export", type=Path)
    for command in (add, check):
        command.add_argument("--loader", choices=u.LOADERS, default=u.CONTROL,
                             help="independently checked installed loader digest")
    args = vars(parser.parse_args())
    u.CONTRACT["bootloader"] = args.pop("loader")
    try:
        from tuf.api.exceptions import DownloadError, RepositoryError
    except ImportError:
        parser.exit(1, "retention.py: use python-tuf 7 and cryptography\n")
    try:
        print(u.encode(args.pop("run")(**args)).decode())
    except subprocess.CalledProcessError:
        parser.exit(1, "retention.py: OS signature verification failed\n")
    except (OSError, ValueError, KeyError, BadZipFile, EOFError, DownloadError, RepositoryError) as error:
        parser.exit(1, f"retention.py: stopped: {error}\n")


if __name__ == "__main__":
    main()
