#!/usr/bin/env python3
"""Prepare or receive one layout A lab update. Never activate it or publish anything."""
import argparse
import fcntl
import os
from pathlib import Path
import re
import shutil
import tempfile
from urllib.parse import urlsplit
from zipfile import ZipFile, ZipInfo, ZIP_STORED

import offline as u


def asset_name(base):
    # Builds with different provider sets and USB profiles can share a release ID.
    return "birdOS-" + base["boot"]["deploy-manifest.tsv"][1] + ".zip"


def members(target):
    for tree in ("boot", "runtime"):
        for name, record in sorted(target[tree].items()):
            u.require(re.fullmatch(r"[a-zA-Z0-9_./-]+", name)
                      and all(part and not part.endswith(".") for part in name.split("/")),
                      "unsafe update path")
            yield tree + "/" + name, record


def pack(bundle, public, directory):
    meta = u.verify(bundle, public)
    path = directory/asset_name(meta["base"])
    with path.open("xb") as output, ZipFile(output, "w") as archive:
        for name in ("update.json", "update.sig", *(k for k, _ in members(meta["target"]))):
            with u.regular(bundle/name).open("rb") as src, archive.open(ZipInfo(name), "w") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
    return path


def unpack(stream, public, base, dest, receipt=None):
    # Read only independently expected names. Never restore archive paths, modes or links.
    with ZipFile(stream) as archive:
        def copy(name, limit):
            entry = archive.getinfo(name)
            u.require(entry.compress_type == ZIP_STORED and entry.file_size <= limit,
                      "invalid update member")
            path = dest/name
            path.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(entry) as src, path.open("xb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
                dst.flush()
                os.fsync(dst.fileno())

        copy("update.json", 1 << 20)
        copy("update.sig", 8192)
        meta = u.signed_transition(dest, public)
        u.require(meta["base"] == base, "wrong installed base")
        u.require(receipt is None or meta == receipt, "different recovery transition")
        files = dict(members(meta["target"]))
        u.require(sorted(archive.namelist()) == sorted(["update.json", "update.sig", *files]),
                  "unexpected update archive members")
        for name, (size, _) in files.items():
            copy(name, size)
    u.require(u.verify(dest, public) == meta, "update changed during import")


def receive(flash, data, public, root, cache, repository, output, *, asset=None, receipt=None):
    """Use a private persistent cache on a trusted filesystem with symlinks."""
    from tuf.api.metadata import Metadata
    from tuf.ngclient import Updater, UpdaterConfig
    from tuf.ngclient.urllib3_fetcher import Urllib3Fetcher

    url = urlsplit(repository)
    u.require(url.scheme == "https" and url.hostname and not url.username
              and not url.query and not url.fragment, "expected an HTTPS release directory")
    u.require(not os.path.lexists(output), "output already exists")
    u.require(not cache.resolve().is_relative_to(data.resolve()), "keep trust cache off the card")
    for path in (cache, output):
        u.require(not path.resolve().is_relative_to(flash.resolve()), "never download onto BIRD")
        for protected in ("Bird/runtime", "Bird/state", "Saves", "States", "ROMS", "MEDIA"):
            u.require(not path.resolve().is_relative_to((data/protected).resolve()),
                      "use a private download directory")
    # A corrupt OS cannot pass current(). For recovery, the separately kept
    # signed receipt identifies the original asset and pins its entire target.
    transition = None
    if receipt is None:
        base = u.current(flash, data)
    else:
        transition = u.signed_transition(receipt, public)
        u.check_restore_target(flash, data, transition["target"])
        base = transition["base"]
    name = asset_name(base)
    cache.mkdir(mode=0o700, exist_ok=True)
    u.require(cache.is_dir() and not cache.is_symlink(), "invalid trust cache")
    with (cache/"client.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fetcher = Urllib3Fetcher()
        updater = Updater(str(cache), repository, bootstrap=u.regular(root).read_bytes(),
                          fetcher=fetcher, config=UpdaterConfig(max_delegations=0))
        updater.refresh()
        trusted = Metadata.from_file(str(cache/"root.json")).signed
        u.require(trusted.roles["root"].threshold >= 2, "need multiple independent root signatures")
        info = updater.get_targetinfo(name)
        u.require(info is not None and info.path == name and "sha256" in info.hashes,
                  "no update for installed manifest")
        # Hold at most one transfer and one unpacked bundle. Never buffer SYSTEM on tmpfs.
        reserved = (1 if asset else 2) * info.length + (32 << 20)
        u.require(shutil.disk_usage(output.parent).free >= reserved, "insufficient download space")
        with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
            dest = Path(tmp)/"bundle"
            with (u.regular(asset).open("rb") if asset else
                  tempfile.TemporaryFile(dir=tmp)) as stream:
                if not asset:
                    for chunk in fetcher.fetch(repository.rstrip("/") + "/" + name):
                        u.require(stream.tell() + len(chunk) <= info.length, "oversized update")
                        stream.write(chunk)
                stream.seek(0)
                info.verify_length_and_hashes(stream)
                stream.seek(0)
                unpack(stream, public, base, dest, transition)
            os.rename(dest, output)
            u.sync_dir(output.parent)
    return output


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    build = commands.add_parser("pack")
    build.set_defaults(run=pack)
    for arg in ("bundle", "public", "directory"):
        build.add_argument(arg, type=Path)
    fetch = commands.add_parser("receive", help="requires trusted UTC, persistent cache and python-tuf")
    fetch.set_defaults(run=receive)
    for arg in ("flash", "data", "public", "root", "cache", "output"):
        fetch.add_argument(arg, type=Path)
    fetch.add_argument("repository", help="HTTPS release asset directory including TUF metadata")
    fetch.add_argument("--asset", type=Path, help="use a browser download after refreshing metadata")
    fetch.add_argument("--receipt", type=Path, help="recover the same OS using its saved update.json and update.sig directory")
    args = vars(parser.parse_args())
    print(args.pop("run")(**args))
