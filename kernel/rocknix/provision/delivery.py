#!/usr/bin/env python3
"""Prepare or receive one layout A lab update. Never activate it or publish anything."""
import argparse
from contextlib import contextmanager, nullcontext
import fcntl
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import stat
import subprocess
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, HTTPSHandler, Request
from zipfile import BadZipFile, ZipFile, ZipInfo, ZIP_STORED

import offline as u

MARGIN = 32 << 20
WORK_PREFIX = ".bird-receive-"


class HTTPSOnly(HTTPRedirectHandler):
    # A release host may redirect to its CDN, including a signed query.
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urlsplit(newurl)
        if url.scheme != "https" or not url.hostname or url.username is not None:
            fp.close()
            raise ValueError("expected HTTPS release redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def remote(opener, url, offset=0):
    from tuf.api.exceptions import DownloadHTTPError
    req = Request(url, headers={"Accept-Encoding": "identity"})
    if offset:
        req.add_header("Range", f"bytes={offset}-")
    try:
        return opener.open(req, timeout=30)
    except HTTPError as error:
        error.close()
        raise DownloadHTTPError("release server returned HTTP " + str(error.code), error.code) from None


def asset_name(base, plan=None):
    # Builds with different provider sets and USB profiles can share a release ID.
    manifest = base["boot"]["deploy-manifest.tsv"][1]
    u.require(re.fullmatch("[0-9a-f]{64}", manifest), "invalid base manifest digest")
    suffix = ""
    if plan is not None:
        import selection
        # The same boot manifest can coexist with different installed
        # runtime providers and loader pins. Keep the old name for old clients.
        manifest = hashlib.sha256(u.encode(dict(base=base, contract=u.CONTRACT))).hexdigest()
        suffix = "-" + selection.digest(plan)
    return "birdOS-" + manifest + suffix + ".zip"


def repair_name(transition):
    """Route only on a previously verified canonical OS transition, never a release ID."""
    return "birdOS-repair-" + hashlib.sha256(u.encode(transition)).hexdigest() + ".zip"


def members(target):
    for tree in ("boot", "runtime"):
        for name, record in sorted(target[tree].items()):
            u.require(re.fullmatch(r"[a-zA-Z0-9_./-]+", name)
                      and all(part and not part.endswith(".") for part in name.split("/")),
                      "unsafe update path")
            yield tree + "/" + name, record


def quorum(root):
    u.require(root.type == "root", "expected TUF root")
    role = root.roles["root"]
    keys = {u.encode(root.keys[k].keyval) for k in role.keyids}
    u.require(2 <= role.threshold <= len(keys) == len(role.keyids),
              "need multiple independent root signatures")


def offline_metadata(directory, url):
    """TUF asks for top-level metadata by URL. Read only those local files."""
    from tuf.api.exceptions import DownloadHTTPError

    name = url.removeprefix("file:///")
    u.require(url == "file:///" + name and re.fullmatch(
        r"(?:[1-9][0-9]*\.root|timestamp|(?:[1-9][0-9]*\.)?(?:snapshot|targets))\.json", name),
        "invalid offline metadata name")
    path = directory/name
    try:
        info = path.lstat()
    except FileNotFoundError:
        # A genuinely absent next root ends a rotation chain. Unreadable,
        # malformed or dangling root entries are not a normal end marker.
        raise DownloadHTTPError("offline metadata missing: " + name, 404) from None
    u.require(stat.S_ISREG(info.st_mode), "expected regular offline metadata")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        u.require(identity(os.fstat(stream.fileno())) == identity(info), "offline metadata changed")
        yield from iter(lambda: stream.read(1 << 16), b"")


def refresh(root, cache, repository, lock, opener, *, offline=None):
    """Keep TUF's signatures, expiry and rotation rules. Add a durable channel floor."""
    from tuf.api.metadata import Metadata
    from tuf.ngclient import Updater, UpdaterConfig
    from tuf.ngclient.fetcher import FetcherInterface

    class Fetcher(FetcherInterface):
        def _fetch(self, url):
            if offline is not None:
                yield from offline_metadata(offline, url)
                return
            with remote(opener, url) as response:
                u.require(response.status == 200, "incomplete metadata response")
                yield from iter(lambda: response.read(1 << 16), b"")

        def download_bytes(self, url, max_length):
            data = super().download_bytes(url, max_length)
            # Reject a weakened intermediate root *before* TUF can cache it.
            if url.endswith(".root.json"):
                quorum(Metadata.from_bytes(data).signed)
            return data

    config = UpdaterConfig(max_delegations=0)
    u.require(u.regular(root).stat().st_size <= config.root_max_length, "oversized root")
    bootstrap = root.read_bytes()
    quorum(Metadata.from_bytes(bootstrap).signed)
    anchor = hashlib.sha256(bootstrap).hexdigest()
    history = cache/"root_history"
    if os.path.lexists(history):
        u.require(history.is_dir() and not history.is_symlink(), "invalid root history")
        for path in history.glob("*.root.json"):
            u.require(u.regular(path).stat().st_size <= config.root_max_length, "oversized root")
            quorum(Metadata.from_file(str(path)).signed)
    roles = ("timestamp", "snapshot", "targets")
    for role in roles:
        if os.path.lexists(cache/(role+".json")):
            u.regular(cache/(role+".json"))
    # TUF will redownload missing metadata. Losing individual cache files
    # must not silently authorize older versions. A blank legacy lock and
    # no floor are normal only at enrollment or when upgrading an old cache.
    floor = cache/"accepted.json"
    previous = None
    if os.path.lexists(floor) or os.fstat(lock.fileno()).st_size:
        u.require(u.regular(floor).stat().st_size <= 4096, "invalid metadata history")
        raw = floor.read_bytes()
        previous = json.loads(raw)
        u.require(isinstance(previous, dict) and raw == u.encode(previous)
                  and set(previous) == {"anchor", "root", *roles}, "invalid metadata history")
        for role in ("root", *roles):
            value = previous[role]
            u.require(isinstance(value, list) and len(value) == 2
                      and type(value[0]) is int and value[0] > 0
                      and isinstance(value[1], str) and re.fullmatch("[0-9a-f]{64}", value[1]),
                      "invalid metadata history")
        u.require(previous["anchor"] == anchor, "different pinned root for this cache")
    updater = Updater(str(cache), repository, bootstrap=bootstrap, fetcher=Fetcher(), config=config)
    updater.refresh()
    accepted = {"anchor": anchor}
    for role in ("root", *roles):
        md = Metadata.from_file(str(cache/(role+".json")))
        version = md.signed.version
        u.require(type(version) is int and version > 0, "invalid metadata version")
        digest = hashlib.sha256(md.signed_bytes).hexdigest()
        if previous:
            old, pin = previous[role]
            u.require(version > old or (version == old and digest == pin),
                      f"{role} older than or inconsistent with accepted metadata")
        accepted[role] = [version, digest]
    if accepted != previous:
        pending = cache/".accepted.new"
        if os.path.lexists(pending):
            u.regular(pending).unlink()
        with pending.open("xb") as out:
            out.write(u.encode(accepted))
            out.flush()
            os.fsync(out.fileno())
        os.replace(pending, floor)
    u.sync_dir(cache)
    if not os.fstat(lock.fileno()).st_size:
        lock.write(b"bird-delivery-v1\n")
        lock.flush()
        os.fsync(lock.fileno())
    return updater


@contextmanager
def exclusive(directory):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def pack(bundle, public, directory, *, selection=None, repair=False):
    u.require(not directory.resolve().is_relative_to(bundle.resolve()), "keep ZIP outside bundle")
    pins = {p: identity(u.regular(p).stat()) for p in (bundle/"update.json", bundle/"update.sig")}
    plan = None
    if selection is not None:
        import selection as chooser
        plan = chooser.read(selection)
    meta = u.verify(bundle, public, plan=plan)
    name = repair_name(meta) if repair else asset_name(meta["base"], plan)
    path = directory/name
    pending = path.with_name("."+path.name+".packing")
    files = {name: u.record(bundle/name) for name in ("update.json", "update.sig")}
    files.update(members(meta["target"]))
    with exclusive(directory):
        u.require(not os.path.lexists(path), "asset already exists")
        if os.path.lexists(pending):
            u.regular(pending).unlink()
        u.require(shutil.disk_usage(directory).free >= sum(v[0] for v in files.values()) + MARGIN,
                  "insufficient packing space")
        try:
            with pending.open("xb") as output:
                with ZipFile(output, "w") as archive:
                    for name, (size, digest) in files.items():
                        entry = ZipInfo(name)
                        entry.file_size = size
                        h = hashlib.sha256()
                        with u.regular(bundle/name).open("rb") as src, archive.open(entry, "w") as dst:
                            for chunk in iter(lambda: src.read(1 << 20), b""):
                                h.update(chunk)
                                dst.write(chunk)
                            u.require(src.tell() == size and h.hexdigest() == digest,
                                      "bundle changed during packing")
                output.flush()
                os.fsync(output.fileno())
            u.require(all(identity(u.regular(p).stat()) == old for p, old in pins.items()),
                      "signed metadata changed during packing")
            os.link(pending, path)  # Atomic publication without replacing an existing asset.
        finally:
            pending.unlink(missing_ok=True)
        u.sync_dir(directory)
    return path


def unpack(stream, public, base, dest, present, receipt=None, plan=None):
    # Read only independently expected names. Never restore archive paths, modes or links.
    scratch = dest.parent/"member.part"
    with ZipFile(stream) as archive:
        names = archive.namelist()
        u.require(len(names) == len(set(names)) and {"update.json", "update.sig"} <= set(names),
                  "unexpected update archive members")
        for entry in archive.infolist():
            u.require(entry.orig_filename == entry.filename and not entry.is_dir()
                      and entry.compress_type == ZIP_STORED and entry.compress_size == entry.file_size
                      and not entry.flag_bits & 1 and not entry.external_attr & 0x10
                      and stat.S_IFMT(entry.external_attr >> 16) in (0, stat.S_IFREG),
                      "invalid update member")

        def copy(name):
            entry = archive.getinfo(name)
            path = dest/name
            path.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(entry) as src, scratch.open("xb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
                dst.flush()
                os.fsync(dst.fileno())
            u.require(not os.path.lexists(path), "unexpected partial member")
            scratch.rename(path)

        for name, limit in (("update.json", 1 << 20), ("update.sig", 8192)):
            u.require(0 < archive.getinfo(name).file_size <= limit, "invalid update metadata size")
            if name in present:
                u.require(present[name][0] == archive.getinfo(name).file_size
                          and (dest/name).read_bytes() == archive.read(name), "stale update metadata")
            else:
                copy(name)
        meta = u.signed_transition(dest, public)
        u.require(u.encode(meta["base"]) == u.encode(base), "wrong installed base")
        u.require(receipt is None or u.encode(meta) == u.encode(receipt), "different recovery transition")
        if plan is not None:
            u.match_selection(plan, meta["target"])
        files = dict(members(meta["target"]))
        u.require(set(names) == {"update.json", "update.sig", *files},
                  "unexpected update archive members")
        u.require(all(k in ("update.json", "update.sig") or files.get(k) == v
                      for k, v in present.items()), "stale update payload")
        parents = {p for name in files for p in Path(name).parents}
        needed = 0
        for name, (size, _) in files.items():
            u.require(archive.getinfo(name).file_size == size, "invalid update member size")
            if name not in present:
                needed += size
        u.require(shutil.disk_usage(dest).free >= needed + MARGIN, "insufficient extraction space")
        for name in files:
            if name not in present:
                copy(name)
    u.require(u.verify(dest, public) == meta, "update changed during import")
    for parent in sorted(parents, reverse=True):
        u.sync_dir(dest/parent)


def download(opener, url, path, length):
    offset = path.stat().st_size if path.exists() else 0
    if offset == length:
        return
    with remote(opener, url, offset) as response:
        if response.status == 200:
            # The server may ignore Range. Start over, never append a full response.
            offset = 0
        else:
            u.require(offset and response.status == 206 and
                      response.headers.get("Content-Range") == f"bytes {offset}-{length-1}/{length}",
                      "invalid update byte range")
        count = response.headers.get("Content-Length")
        u.require(count is None or int(count) == length-offset, "invalid download size")
        if not offset:
            path.unlink(missing_ok=True)
        with path.open("ab" if offset else "xb") as stream:
            for chunk in iter(lambda: response.read(1 << 20), b""):
                u.require(stream.tell() + len(chunk) <= length, "oversized update")
                stream.write(chunk)
            u.require(stream.tell() == length, "interrupted download; retry to resume")


def workspace(output, info):
    # This namespace on the private output volume belongs to one exact ZIP.
    digest = hashlib.sha256(os.fsencode(output.name) + bytes.fromhex(info.hashes["sha256"]))
    return output.with_name(WORK_PREFIX + digest.hexdigest())


def prepare(output, info, asset):
    work = workspace(output, info)
    work.mkdir(mode=0o700, exist_ok=True)
    u.require(not work.is_symlink() and work.stat().st_uid == os.geteuid()
              and not work.stat().st_mode & 0o077, "invalid download workspace")
    u.require({p.name for p in work.iterdir()} <= {"member.part", "asset.part", "bundle"},
              "unknown download workspace contents")
    partial, dest = work/"asset.part", work/"bundle"
    if asset is not None:
        u.require(not asset.resolve().is_relative_to(work.resolve()), "use a separate download")
        u.regular(asset)
    if os.path.lexists(work/"member.part"):
        u.require(u.regular(work/"member.part").stat().st_nlink == 1, "linked partial member")
        (work/"member.part").unlink()
    present = u.inventory(dest) if os.path.lexists(dest) else {}
    for name in present:
        u.require((dest/name).stat().st_nlink == 1, "linked partial member")
    # Charge only missing bytes on a retry, then check again against the
    # exact signed inventory before unpacking any payload.
    needed = max(0, info.length - sum(size for size, _ in present.values()))
    offset = 0
    if os.path.lexists(partial):
        saved = u.regular(partial).stat()
        u.require(saved.st_nlink == 1 and saved.st_size <= info.length, "invalid partial download")
        offset = saved.st_size
    if asset is None:
        needed += info.length - offset
    u.require(shutil.disk_usage(work).free >= needed + MARGIN, "insufficient download space")
    return dest, partial, present


def identity(s):
    return s.st_dev, s.st_ino, s.st_mode, s.st_size, s.st_ctime_ns, s.st_mtime_ns


def installed(flash, data, base):
    # The exclusive reader already hashed the whole OS at entry. Catch
    # concurrent changes without streaming SYSTEM through the reader twice.
    boot, runtime = u.paths(flash, data, base["release"])
    files = {flash/u.SELECTOR}
    for root, tree in ((boot, "boot"), (runtime, "runtime")):
        for name in base[tree]:
            files.add(root/name)
            files.update(root/p for p in Path(name).parents)
    return {path: identity(path.lstat()) for path in files}


def check(flash, data, public, root, cache, repository, *, receipt=None, selection=None, offline=None):
    """Refresh channel history only. A listing never authorizes installation."""
    return _request(flash, data, public, root, cache, repository, None,
                    receipt=receipt, selection=selection, offline=offline)


def receive(flash, data, public, root, cache, repository, output, *,
            asset=None, receipt=None, selection=None, offline=None, expect_sha256=None):
    """Use a private persistent cache on a trusted filesystem with symlinks."""
    u.require(output is not None, "expected a new output directory")
    if expect_sha256 is not None:
        u.require(re.fullmatch("[0-9a-f]{64}", expect_sha256), "invalid expected ZIP digest")
    return _request(flash, data, public, root, cache, repository, output, asset=asset, receipt=receipt,
                    selection=selection, offline=offline, expect_sha256=expect_sha256)


def _request(flash, data, public, root, cache, repository, output, *,
             asset=None, receipt=None, selection=None, offline=None, expect_sha256=None):
    if offline is None:
        url = urlsplit(repository)
        u.require(url.scheme == "https" and url.hostname and url.username is None
                  and not url.query and not url.fragment, "expected an HTTPS release directory")
    else:
        u.require(repository is None and offline.is_dir() and not offline.is_symlink(),
                  "choose a local offline directory instead of an HTTPS repository")
        for path in (root, public, receipt, cache, output):
            if path is not None:
                u.require(not path.resolve().is_relative_to(offline.resolve()),
                          "keep independent trust, receipts and output off the offline media")
        repository = "file:///"  # Only used for in-process TUF metadata names.
    if output is not None:
        u.require(not os.path.lexists(output), "output already exists")
    for path in (cache, output):
        if path is None:
            continue
        if receipt is not None:
            u.require(not path.resolve().is_relative_to(receipt.resolve()), "keep writes outside the receipt")
        u.require(not path.resolve().is_relative_to(flash.resolve()), "never download onto BIRD")
        u.require(not path.resolve().is_relative_to(data.resolve()), "keep downloads off the card")
    u.require(not any(re.fullmatch(re.escape(WORK_PREFIX) + "[0-9a-f]{64}", part)
                      for part in cache.resolve().parts),
              "keep trust cache outside download workspaces")
    for path in (output, root, public, asset, receipt, selection, offline):
        if path is not None:
            u.require(not path.resolve().is_relative_to(cache.resolve()),
                      "keep downloads and independent inputs outside trust cache")
    # A corrupt OS cannot pass current(). For recovery, the separately kept
    # signed receipt identifies the original asset and pins its entire target.
    transition = None
    if receipt is None:
        base = u.current(flash, data)
        before = installed(flash, data, base)
    else:
        transition = u.signed_transition(receipt, public)
        u.check_restore_target(flash, data, transition["target"])
        base = transition["base"]
    plan = None
    if selection is not None:
        import selection as chooser
        plan = chooser.read(selection)
        if transition is not None:
            u.match_selection(plan, transition["target"])

    def recheck():
        if transition is None:
            u.check_layout(flash, data)
            u.require(installed(flash, data, base) == before, "installed base changed during download"
                      if output is not None else "installed base changed during check")
        else:
            u.check_restore_target(flash, data, transition["target"])

    name = repair_name(transition) if transition is not None else asset_name(base, plan)
    if not os.path.lexists(cache):
        cache.mkdir(mode=0o700)
        u.sync_dir(cache.parent)
    u.require(cache.is_dir() and not cache.is_symlink() and cache.stat().st_uid == os.geteuid()
              and not cache.stat().st_mode & 0o022, "invalid trust cache")
    if os.path.lexists(cache/"client.lock"):
        u.require(u.regular(cache/"client.lock").stat().st_nlink == 1, "invalid cache lock")
    staging = exclusive(output.parent) if output is not None else nullcontext()
    with (cache/"client.lock").open("ab") as lock, staging:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        opener = None if offline is not None else build_opener(
            HTTPSOnly(), HTTPSHandler(context=ssl.create_default_context()))
        updater = refresh(root, cache, repository, lock, opener, offline=offline)
        info = updater.get_targetinfo(name)
        if info is None and transition is not None:
            # Legacy channels have only a moving target. Require the same
            # signed transition on import. Never retry another name on error.
            name = asset_name(base, plan)
            info = updater.get_targetinfo(name)
        if info is not None:
            u.require(info.path == name and type(info.length) is int and info.length > 0
                      and isinstance(info.hashes.get("sha256"), str)
                      and re.fullmatch("[0-9a-f]{64}", info.hashes["sha256"]),
                      "invalid signed update listing")
        if output is None:
            recheck()
            return dict(schema="bird-update-check-v1", base_release=base["release"],
                        status="listed" if info is not None else "unavailable",
                        archive_bytes=info.length if info is not None else None,
                        archive_sha256=info.hashes["sha256"] if info is not None else None,
                        verified="channel-metadata-only", install_eligibility="unverified")
        u.require(info is not None, "no update for installed manifest")
        u.require(expect_sha256 is None or expect_sha256 == info.hashes["sha256"],
                  "update changed since check; review the new listing")
        if offline is not None and asset is None:
            asset = offline/name
        dest, partial, present = prepare(output, info, asset)
        if asset is None:
            download(opener, repository.rstrip("/") + "/" + name, partial, info.length)
        from tuf.api.exceptions import LengthOrHashMismatchError
        with (asset or partial).open("rb") as stream:
            source = identity(os.fstat(stream.fileno()))
            try:
                info.verify_length_and_hashes(stream)
            except LengthOrHashMismatchError:
                if asset is None:
                    partial.unlink()  # A corrupt prefix cannot be resumed.
                raise
            stream.seek(0)
            unpack(stream, public, base, dest, present, transition, plan)
            u.require(identity(os.fstat(stream.fileno())) == source, "ZIP changed during import")
        recheck()
        u.require(not os.path.lexists(output), "output already exists")
        os.rename(dest, output)
        u.sync_dir(output.parent)
        u.sync_dir(dest.parent)
        partial.unlink(missing_ok=True)
        dest.parent.rmdir()
        u.sync_dir(output.parent)
    return output


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    build = commands.add_parser("pack")
    build.set_defaults(run=pack)
    build.add_argument("--repair", action="store_true", help="pack under the verified transition digest")
    for arg in ("bundle", "public", "directory"):
        build.add_argument(arg, type=Path)
    probe = commands.add_parser("check", help="refresh trusted metadata only; do not download or stage an OS")
    probe.set_defaults(run=check)
    fetch = commands.add_parser("receive", help="requires trusted UTC, persistent cache and python-tuf")
    fetch.set_defaults(run=receive)
    for command in (probe, fetch):
        for arg in ("flash", "data", "public", "root", "cache"):
            command.add_argument(arg, type=Path)
        if command is fetch:
            command.add_argument("output", type=Path)
        source = command.add_mutually_exclusive_group(required=True)
        source.add_argument("repository", nargs="?", help="HTTPS release asset directory including TUF metadata")
        source.add_argument("--offline", type=Path, help="local release directory with fresh TUF metadata; no network")
        command.add_argument("--receipt", type=Path, help="identify the same OS from saved update.json and update.sig")
    fetch.add_argument("--asset", type=Path, help="use a separately saved ZIP with the refreshed metadata")
    fetch.add_argument("--expect-sha256", help="also require this ZIP digest from an earlier check")
    for command in (build, probe, fetch):
        command.add_argument("--loader", choices=u.LOADERS, default=u.CONTROL,
                             help="independently verified trial loader SHA-256")
        command.add_argument("--selection", type=Path, help="also require this exact signed provider selection")
    args = vars(parser.parse_args())
    u.CONTRACT["bootloader"] = args.pop("loader")
    errors = (OSError, ValueError, KeyError, BadZipFile, EOFError, HTTPException)
    if args["run"] in (check, receive):
        try:
            from tuf.api.exceptions import DownloadError, RepositoryError
        except ImportError:
            parser.exit(1, "delivery.py: check and receive require python-tuf 7 and cryptography\n")
        errors += (DownloadError, RepositoryError)
    try:
        result = args.pop("run")(**args)
        print(u.encode(result).decode() if isinstance(result, dict) else result)
    except subprocess.CalledProcessError:
        parser.exit(1, "delivery.py: OS signature verification failed\n")
    except errors as error:
        parser.exit(1, f"delivery.py: stopped: {error}\n")
