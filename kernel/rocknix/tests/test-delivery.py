#!/usr/bin/env python3
"""Local HTTPS release assets, disposable thresholds and a real TUF client."""
import contextlib
from datetime import datetime, timedelta, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import importlib
import json
import os
import shutil
from pathlib import Path
import ssl
import subprocess
import sys
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED

try:
    from tuf.api import exceptions
    from tuf.api.metadata import Metadata, MetaFile, Root, Snapshot, TargetFile, Targets, Timestamp
    from securesystemslib.signer import CryptoSigner
    import cryptography
except ImportError:
    print("SKIP: delivery rehearsal needs python-tuf 7 and cryptography")
    sys.exit(77)

fixture = importlib.import_module("test-offline")
import delivery
import offline as u


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if not self.server.intercept or not self.server.intercept(self):
            super().do_GET()


@contextlib.contextmanager
def https(directory, intercept=None):
    cert, key = directory.parent/"server.crt", directory.parent/"server.key"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                    "-keyout", key, "-out", cert, "-days", "1", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=IP:127.0.0.1"], check=True, stderr=subprocess.PIPE)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(directory))) as server:
        server.intercept = intercept
        server.socket = context.wrap_socket(server.socket, server_side=True)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with patch.dict(os.environ, SSL_CERT_FILE=str(cert), NO_PROXY="127.0.0.1",
                            no_proxy="127.0.0.1"):
                yield f"https://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def signed(payload, keys):
    md = Metadata(payload)
    for key in keys:
        md.sign(key, append=True)
    return md.to_bytes()


class Repository:
    def __init__(self, directory, asset):
        self.directory, self.asset = directory, asset
        self.expiry = datetime.now(timezone.utc) + timedelta(days=1)
        self.root = []
        self.rotate(1)

    def rotate(self, version, *, previous=True, threshold=2):
        old = self.root
        self.root = [CryptoSigner.generate_ed25519() for _ in range(3)]
        self.keys = {role: CryptoSigner.generate_ed25519()
                     for role in ("targets", "timestamp", "snapshot")}
        root = Root(version=version, expires=self.expiry)
        root.roles["root"].threshold = threshold
        for key in self.root:
            root.add_key(key.public_key, "root")
        for role, key in self.keys.items():
            root.add_key(key.public_key, role)
        encoded = signed(root, self.root[:2] + (old[:2] if previous else old[:1]))
        (self.directory/f"{version}.root.json").write_bytes(encoded)
        return encoded

    def publish(self, version, *, expiry=None, extra=()):
        files = {p.name: TargetFile.from_file(p.name, str(p), ["sha256"]) for p in (self.asset, *extra)}
        def write(role, payload):
            buf = signed(payload, [self.keys[role]])
            name = role+".json" if role == "timestamp" else f"{version}.{role}.json"
            (self.directory/name).write_bytes(buf)
            return MetaFile.from_data(version, buf, ["sha256"])
        targets = write("targets", Targets(version, expires=self.expiry, targets=files))
        snapshot = write("snapshot", Snapshot(version, expires=self.expiry, meta={"targets.json":targets}))
        write("timestamp", Timestamp(version, expires=expiry or self.expiry, snapshot_meta=snapshot))


class Delivery(fixture.UpdateFixture):
    def setUp(self):
        super().setUp()
        directory = self.data.parent/"assets"
        directory.mkdir()
        self.asset = delivery.pack(self.bundle, self.pub, directory)
        self.repo = Repository(directory, self.asset)
        self.root = self.data.parent/"pinned"
        self.root.write_bytes((directory/"1.root.json").read_bytes())
        self.repo.publish(1)
        self.out = self.data.parent/"download"
        self.cache = self.data.parent/"client"
        self.requests = []
        self.respond = None
        self.url = self.enterContext(https(directory, self.intercept))

    def intercept(self, handler):
        if handler.path.endswith(".zip"):
            self.requests.append(handler.headers.get("Range"))
            if self.respond:
                self.respond(handler)
                return True
        return False

    def workspace(self):
        return delivery.workspace(self.out, TargetFile.from_file(self.asset.name, str(self.asset), ["sha256"]))

    def fetch(self, asset=None, *, receipt=None):
        return delivery.receive(self.flash, self.data, self.pub, self.root,
                                self.cache, self.url, self.out, asset=asset, receipt=receipt)

    def cli(self, *args, setup="", status=0):
        # Exercise the actual entry point in a new interpreter. Only the
        # test's isolated synthetic OS fingerprints replace hardware pins.
        code = f"""
import os, runpy, sys
sys.argv.pop(0)
sys.path.insert(0, os.path.dirname(sys.argv[0]))
import offline as u
u.PAIRINGS = {u.PAIRINGS!r}
u.SPLIT_SHA = {u.SPLIT_SHA!r}
{setup}
runpy.run_path(sys.argv[0], run_name="__main__")
"""
        r = subprocess.run([sys.executable, "-c", code, delivery.__file__, *args],
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, status, r.stderr)
        return r

    def test_check_cli_lists_only_signed_archive_metadata(self):
        args = self.flash, self.data, self.pub, self.root, self.cache
        workspace = self.workspace()
        workspace.mkdir(mode=0o700)
        (workspace/"member.part").write_bytes(b"partial from earlier receive")
        # The media itself need not have the payload yet. A listing neither
        # opens nor verifies a ZIP, including when the ZIP is unavailable.
        asset = self.asset.with_name("withheld")
        self.asset.rename(asset)

        def identities():
            return {p: delivery.identity(p.lstat()) for tree in (self.flash, self.data, workspace)
                    for p in [tree, *tree.rglob("*")]}
        before = identities()
        result = json.loads(self.cli("check", *args, self.url).stdout)
        size, sha = u.record(asset)
        self.assertEqual(result, dict(schema="bird-update-check-v1", base_release=self.base["release"],
                                      status="listed", archive_bytes=size, archive_sha256=sha,
                                      verified="channel-metadata-only", install_eligibility="unverified"))
        self.assertEqual(json.loads(self.cli("check", *args, "--offline", self.repo.directory).stdout), result)
        with self.assertRaisesRegex(ValueError, "outside download workspaces"):
            delivery.check(*args[:-1], workspace, self.url)
        # A private cache with a similar human name is not a resumable workspace.
        named = self.cache.with_name(".bird-receive-history")
        self.assertEqual(delivery.check(*args[:-1], named, self.url), result)
        self.assertEqual(identities(), before)
        self.assertTrue((self.cache/"accepted.json").is_file())
        self.assertEqual(self.requests, [])
        self.assertFalse(self.out.exists())

    def test_check_refuses_a_changed_base(self):
        refresh = delivery.refresh

        def changed(*args, **kwargs):
            updater = refresh(*args, **kwargs)
            selector = self.flash/u.SELECTOR
            when = selector.stat().st_mtime - 2
            os.utime(selector, (when, when))
            return updater

        with patch.object(delivery, "refresh", changed), self.assertRaisesRegex(ValueError, "base changed"):
            delivery.check(self.flash, self.data, self.pub, self.root, self.cache, self.url)
        self.assertEqual(self.requests, [])
        self.assertFalse(self.workspace().exists())

    def test_check_unavailable_is_not_invalid_or_expired(self):
        args = self.flash, self.data, self.pub, self.root, self.cache
        other = self.asset.with_name("different.zip")
        self.asset.rename(other)
        self.repo.asset = other
        self.repo.publish(2)
        for location in ((self.url,), ("--offline", self.repo.directory)):
            result = json.loads(self.cli("check", *args, *location).stdout)
            self.assertEqual(result["status"], "unavailable")
            self.assertIsNone(result["archive_bytes"])
            self.assertIsNone(result["archive_sha256"])
        self.repo.publish(3, expiry=datetime.now(timezone.utc)-timedelta(days=1))
        with self.assertRaises(exceptions.ExpiredMetadataError):
            delivery.check(*args, self.url)
        self.assertEqual(self.cli("check", *args, "--offline", self.repo.directory, status=1).stdout, "")
        (self.repo.directory/"timestamp.json").write_bytes(b"unfinished")
        self.assertEqual(self.cli("check", *args, self.url, status=1).stdout, "")
        self.asset.write_bytes(b"")
        self.repo.asset = self.asset
        self.repo.publish(4)
        with self.assertRaisesRegex(ValueError, "invalid signed update listing"):
            delivery.check(*args, None, offline=self.repo.directory)
        self.assertEqual(self.requests, [])

    def test_receive_rechecks_reviewed_listing_before_transfer(self):
        args = self.flash, self.data, self.pub, self.root, self.cache
        self.repo.publish(4)
        listing = delivery.check(*args, None, offline=self.repo.directory)
        digest = listing["archive_sha256"]
        # A metadata-only check advances the same rollback floor as receive.
        for role in ("timestamp", "snapshot", "targets"):
            (self.cache/(role+".json")).unlink()
        self.repo.publish(2)
        with self.assertRaisesRegex(ValueError, "accepted metadata"):
            self.fetch()
        original = self.asset.read_bytes()
        self.asset.write_bytes(original + b"changed")
        self.repo.publish(5)
        result = self.cli("receive", *args, self.out, self.url, "--expect-sha256", digest, status=1)
        self.assertIn("changed since check", result.stderr)
        self.assertEqual(self.requests, [])
        self.assertFalse(self.out.exists())
        self.assertEqual(list(self.out.parent.glob(".bird-receive-*")), [])
        self.asset.write_bytes(original)
        self.repo.publish(6)
        self.cli("receive", *args, self.out, self.url, "--expect-sha256", digest)
        self.assertEqual(self.requests, [None])
        self.assertEqual(u.inventory(self.out), u.inventory(self.bundle))

    def test_check_receipt_cannot_stage_or_repair(self):
        u.install(*self.args)
        u.install(*self.args, accept=True)
        (self.flash/u.SELECTOR).unlink()
        receipt = self.out.with_name("saved-receipt")
        receipt.mkdir()
        for name in ("update.json", "update.sig"):
            shutil.copyfile(self.bundle/name, receipt/name)
        before = u.inventory(receipt)
        args = self.flash, self.data, self.pub, self.root
        result = delivery.check(*args, self.cache, self.url, receipt=receipt)
        self.assertEqual(result["status"], "listed")
        with self.assertRaisesRegex(ValueError, "outside the receipt"):
            delivery.check(*args, receipt/"history", self.url, receipt=receipt)
        with self.assertRaisesRegex(ValueError, "off the card"):
            delivery.check(*args, self.data/"history", self.url, receipt=receipt)
        self.assertFalse((self.flash/u.SELECTOR).exists())
        self.assertEqual(u.inventory(receipt), before)
        self.assertFalse(self.out.exists())
        self.assertFalse(self.workspace().exists())
        self.assertEqual(self.requests, [])

    def test_selected_release_cli(self):
        import selection
        from selection_fixture import split_fixture
        options = ["movies", "music", "sys-gb"]
        plan = dict(schema=selection.SCHEMA, profile="packs", options=options, languages="all")
        request = self.data.parent/"plan.json"
        request.write_bytes(u.encode(plan))
        bundle = self.data.parent/"providers"
        pins = split_fixture(bundle, options)
        trial = next(k for k in u.LOADERS if k != u.CONTROL)
        self.enterContext(patch.object(u, "PAIRINGS", u.PAIRINGS | {pins}))
        self.enterContext(patch.object(u, "SPLIT_SHA", pins[-1]))
        self.enterContext(patch.dict(u.CONTRACT, bootloader=trial))
        u.sign(self.flash, self.data, bundle, self.key)
        flags = ("--selection", request, "--loader", trial)
        packed = self.cli("pack", bundle, self.pub, self.asset.parent, *flags)
        asset = Path(packed.stdout.strip())
        self.assertEqual(asset.name, delivery.asset_name(self.base, plan))
        self.assertTrue(asset.name.endswith("-"+selection.digest(plan)+".zip"))
        with patch.dict(u.CONTRACT, bootloader=u.CONTROL):
            control = self.asset.parent/delivery.asset_name(self.base, plan)
            self.assertNotEqual(asset.name, control.name)
        # A full SYSTEM can share boot files with a different runtime set.
        other_base = self.data.parent/"other-base"
        fixture.fixture(other_base/"boot", other_base/"runtime", "v1", ["sys-gb"])
        installed, _ = u.paths(self.flash, self.data, "v1")
        different = u.validate(installed, other_base/"runtime")
        self.assertNotEqual(self.base["runtime"], different["runtime"])
        self.assertNotEqual(asset.name, delivery.asset_name(different, plan))
        self.assertEqual(self.asset.name, delivery.asset_name(different))
        self.repo.asset = asset
        self.repo.publish(2)
        cmd = ("receive", self.flash, self.data, self.pub, self.root, self.cache)
        listing = self.cli("check", *cmd[1:], self.url, *flags)
        self.assertEqual(json.loads(listing.stdout)["archive_sha256"], u.record(asset)[1])
        mismatch = self.cli("check", *cmd[1:], self.url, "--selection", request)
        self.assertEqual(json.loads(mismatch.stdout)["status"], "unavailable")
        self.assertIn("no update", self.cli(*cmd, self.out, self.url, "--selection",
                                            request, status=1).stderr)
        shutil.copyfile(asset, control)
        self.repo.asset = control
        self.repo.publish(3)
        self.assertIn("incompatible update", self.cli(*cmd, self.out, self.url, "--selection",
                                                     request, status=1).stderr)
        self.assertFalse(self.out.exists())
        self.repo.asset = asset
        self.repo.publish(4)
        for output, extra in ((self.out, ()), (self.out.with_name("from-file"), ("--asset", asset))):
            self.cli(*cmd, output, self.url, *flags, *extra)
            self.assertEqual(u.inventory(output), u.inventory(bundle))
        # A valid signed ZIP placed under a different valid plan's filename
        # is still the wrong selection. Neither its name nor TUF authorizes it.
        plan["options"] = ["music"]
        request.write_bytes(u.encode(plan))
        other = self.asset.parent/delivery.asset_name(self.base, plan)
        self.assertIn("differs", self.cli("pack", bundle, self.pub, self.asset.parent,
                                          *flags, status=1).stderr)
        self.assertFalse(other.exists())
        shutil.copyfile(asset, other)
        self.repo.asset = other
        self.repo.publish(5)
        rejected = self.out.with_name("mismatched")
        self.assertIn("differs", self.cli(*cmd, rejected, self.url, *flags, status=1).stderr)
        self.assertFalse(rejected.exists())
        self.assertEqual(u.current(self.flash, self.data), self.base)

        # A saved plan alone cannot identify a previously installed target.
        # Recover this exact signed split set after its predecessor is gone.
        plan["options"] = options
        request.write_bytes(u.encode(plan))
        self.repo.asset = asset
        self.repo.publish(6)
        pair = (self.flash, self.data)
        args = (*pair, self.out, self.pub)
        u.main(["install", *map(str, (*args, *flags))])
        installed = u.current(*pair)
        self.assertEqual(installed["options"], options)
        u.main(["accept", *map(str, args), "--loader", trial])
        self.assertFalse(any(path.exists() for path in u.paths(*pair, self.base["release"])))
        receipt = self.data.parent/"receipt"
        receipt.mkdir()
        for name in ("update.json", "update.sig"):
            shutil.copyfile(self.out/name, receipt/name)
        _, runtime = u.paths(*pair, installed["release"])
        (runtime/"packs/core-gambatte.birdpack").write_bytes(b"damaged")
        (self.flash/u.SELECTOR).unlink()
        recovered = self.data.parent/"recovered"
        self.cli(*cmd, recovered, self.url, *flags, "--receipt", receipt)
        self.assertFalse((self.flash/u.SELECTOR).exists())
        u.main(["restore", *map(str, (*pair, recovered, self.pub)), "--release",
                installed["release"], "--loader", trial])
        self.assertEqual(u.current(*pair), installed)

    def test_private_source_selection_keeps_its_verifier(self):
        from selection_fixture import split_fixture
        import selection
        directory = Path(__file__).resolve().parents[3]/"tools/system"
        with patch.object(sys, "path", [str(directory), *sys.path]):
            import updates

        temp = self.data.parent
        options = ["music", "sys-gb"]
        wanted = dict(schema=selection.SCHEMA, profile="packs", options=options, languages="all")
        request = temp/"selection.json"
        request.write_bytes(u.encode(wanted))
        source = temp/"source"
        for profile, name in (("full", updates.FULL), ("packs", updates.SPLIT)):
            fixture.put(source, f"console-{profile}/SYSTEM", name.encode())
        lab = updates.laboratory(source, updates.SPLIT)
        private = updates.laboratory_delivery(lab)
        self.assertIs(delivery.u, u)
        self.assertIs(private.u, lab)
        self.assertRaisesRegex(ValueError, "incompatible update",
                               private.pack, self.bundle, self.pub, self.asset.parent)

        boot, runtime = lab.paths(self.flash, self.data, updates.FULL)
        fixture.fixture(boot, runtime, updates.FULL, [], inputs=updates.INPUT_PATHS)
        (runtime/"components.json").unlink()
        fixture.put(self.flash, u.SELECTOR, (boot/u.SELECTOR).read_bytes())
        bundle = temp/"split"
        pins = split_fixture(bundle, options, release=updates.SPLIT, inputs=updates.INPUT_PATHS)
        # Only kernel/DTB fixture triples replace the lab pins. The schema,
        # input set, split SYSTEM digest and provider checks are unmodified.
        lab.PAIRINGS = {pins, (u.record(boot/"KERNEL")[1], u.record(boot/"dtb.img")[1], lab.FULL_SHA)}
        lab.sign(self.flash, self.data, bundle, self.key)
        self.assertRaisesRegex(ValueError, "incompatible update",
                               delivery.pack, bundle, self.pub, self.asset.parent, selection=request)
        base = lab.current(self.flash, self.data)
        asset = private.pack(bundle, self.pub, self.asset.parent, selection=request)
        self.assertNotEqual(asset.name, delivery.asset_name(base, wanted))
        self.repo.asset = asset
        self.repo.publish(2)
        client = self.flash, self.data, self.pub, self.root, self.cache, self.url
        private.receive(*client, self.out, selection=request)
        args = self.flash, self.data, self.out, self.pub
        lab.install(*args, plan=wanted)
        lab.install(*args, accept=True)
        installed = lab.current(self.flash, self.data)
        self.assertEqual(installed["options"], options)

        receipt = temp/"receipt"
        receipt.mkdir()
        for name in ("update.json", "update.sig"):
            shutil.copyfile(self.out/name, receipt/name)
        _, runtime = lab.paths(self.flash, self.data, updates.SPLIT)
        (runtime/"packs/mpv.birdpack").write_bytes(b"damaged")
        (self.flash/u.SELECTOR).unlink()
        recovered = temp/"recovered"
        media = (*client[:-1], None, recovered)
        request.write_bytes(u.encode(dict(wanted, options=["movies", "sys-gb"])))
        with self.assertRaisesRegex(ValueError, "requested provider"):
            private.receive(*media, receipt=receipt, selection=request,
                            offline=self.repo.directory, asset=asset)
        self.assertFalse(recovered.exists())
        request.write_bytes(u.encode(wanted))
        private.receive(*media, receipt=receipt, selection=request, offline=self.repo.directory, asset=asset)
        lab.restore(self.flash, self.data, recovered, self.pub, updates.SPLIT)
        self.assertEqual(lab.current(self.flash, self.data), installed)
        self.assertIs(delivery.u, u)
        self.assertNotEqual(u.SPLIT_SHA, lab.SPLIT_SHA)

    def offline(self, **kwargs):
        return delivery.receive(self.flash, self.data, self.pub, self.root, self.cache, None,
                                self.out, offline=self.repo.directory, **kwargs)

    def test_offline_directory_and_separate_zip_without_network(self):
        command = ("receive", self.flash, self.data, self.pub, self.root, self.cache)
        directory = self.repo.directory
        before = u.inventory(directory)
        # Deny socket creation (urllib3 probes IPv6 loopback on import),
        # then fail hard on any DNS, connect or other networking operation.
        guard = """
import errno
def guard(event, args):
    if event == "socket.__new__":
        raise OSError(errno.EAFNOSUPPORT, "network unavailable")
    if event.startswith("socket."):
        os._exit(80)
sys.addaudithook(guard)
"""
        result = self.cli("check", *command[1:], "--offline", directory, setup=guard)
        self.assertEqual(json.loads(result.stdout)["archive_bytes"], self.asset.stat().st_size)
        self.cli(*command, self.out, "--offline", directory, setup=guard)
        self.assertEqual(u.inventory(self.out), u.inventory(self.bundle))
        self.assertEqual(u.inventory(directory), before)
        other = self.data.parent/"duplicate.zip"
        self.asset.rename(other)
        received = self.out.with_name("manual")
        self.cli(*command, received, "--offline", directory, "--asset", other, setup=guard)
        self.assertEqual(u.inventory(received), u.inventory(self.bundle))
        self.assertEqual(u.current(self.flash, self.data), self.base)
        # The offline cache floor protects later HTTPS attempts as well.
        self.out = self.out.with_name("next")
        other.rename(self.asset)
        self.repo.publish(4)
        self.offline()
        self.out = self.out.with_name("older")
        self.repo.publish(2)
        with self.assertRaises(exceptions.BadVersionNumberError):
            self.fetch()
        self.assertFalse(self.out.exists())
        self.assertFalse(self.requests)
        self.cli(*command, self.out, self.url, "--offline", directory, setup=guard, status=2)

    def test_offline_rechecks_freshness_and_signed_asset_on_retry(self):
        work = self.workspace()
        command = ("receive", self.flash, self.data, self.pub, self.root, self.cache, self.out,
                   "--offline", self.repo.directory)
        self.cli(*command, status=78, setup="""
rename = os.rename
def crash(src, dst, *a, **kw):
    if os.path.basename(dst) == "KERNEL":
        os._exit(78)
    return rename(src, dst, *a, **kw)
os.rename = crash
""")
        self.assertTrue((work/"member.part").is_file())
        self.repo.publish(2, expiry=datetime.now(timezone.utc)-timedelta(hours=1))
        with self.assertRaises(exceptions.ExpiredMetadataError):
            self.offline()
        self.repo.publish(3)
        original = self.asset.read_bytes()
        self.asset.write_bytes(original[:-1])
        with self.assertRaises(exceptions.LengthOrHashMismatchError):
            self.offline()
        self.assertEqual(self.asset.read_bytes(), original[:-1])
        self.assertFalse(self.out.exists())
        self.asset.write_bytes(original)
        self.assertEqual(u.inventory(self.offline()), u.inventory(self.bundle))
        self.assertFalse(work.exists())
        self.assertFalse(self.requests)
        self.assertEqual(u.current(self.flash, self.data), self.base)

    def test_offline_rotation_and_retired_signers(self):
        self.fetch()
        self.out = self.out.with_name("rotated")
        retired = self.repo.keys
        self.repo.rotate(2)
        self.repo.publish(2)
        with patch("delivery.build_opener", side_effect=AssertionError("unexpected network")):
            self.offline()
            self.assertEqual(Metadata.from_file(str(self.cache/"root.json")).signed.version, 2)
            self.out = self.out.with_name("stale")
            (self.repo.directory/"2.root.json").unlink()
            with patch.object(self.repo, "keys", retired):
                self.repo.publish(3)
            with self.assertRaises(exceptions.UnsignedMetadataError):
                self.offline()
            self.assertFalse(self.out.exists())
            self.repo.publish(4)
            self.assertEqual(u.inventory(self.offline()), u.inventory(self.bundle))

    def test_offline_metadata_stays_untrusted_and_read_only(self):
        directory = self.repo.directory
        with patch.object(self, "root", directory/"1.root.json"):
            self.assertRaisesRegex(ValueError, "independent trust", self.offline)
        with patch.object(self, "out", directory/"output"):
            self.assertRaisesRegex(ValueError, "independent trust", self.offline)
        self.assertFalse(self.cache.exists())
        # An unreadable next root is not a normal end of the rotation chain.
        next_root = directory/"2.root.json"
        next_root.symlink_to("missing")
        self.assertRaisesRegex(ValueError, "regular offline metadata", self.offline)
        next_root.unlink()
        timestamp = directory/"timestamp.json"
        timestamp.unlink()
        with patch("delivery.build_opener", side_effect=AssertionError("unexpected network")):
            with self.assertRaises(exceptions.DownloadHTTPError):
                self.offline()
        self.repo.rotate(2, threshold=1)
        self.repo.publish(2)
        self.assertRaisesRegex(ValueError, "multiple independent", self.offline)
        self.assertFalse(self.out.exists())
        self.assertFalse(self.requests)

    def test_atomic_pack_and_identical_retry(self):
        new = self.data.parent/"rebuilt"
        new.mkdir()
        with patch("delivery.os.fsync", side_effect=OSError("flush failed")):
            with self.assertRaisesRegex(OSError, "flush failed"):
                delivery.pack(self.bundle, self.pub, new)
        self.assertFalse(list(new.iterdir()))
        self.cli("pack", self.bundle, self.pub, new, status=71,
                 setup="os.link = lambda *args, **kwargs: os._exit(71)")
        self.assertFalse((new/self.asset.name).exists())
        rebuilt = delivery.pack(self.bundle, self.pub, new)
        self.assertEqual(list(new.iterdir()), [rebuilt])
        self.assertEqual(u.record(self.asset), u.record(rebuilt))
        with self.assertRaisesRegex(ValueError, "asset already exists"):
            delivery.pack(self.bundle, self.pub, new)
        self.assertEqual(u.record(self.asset), u.record(rebuilt))

    def test_zip_change_during_import(self):
        unpack = delivery.unpack
        def change(*args):
            unpack(*args)
            with self.asset.open("ab") as stream:
                stream.write(b"changed")
        with patch("delivery.unpack", change):
            with self.assertRaisesRegex(ValueError, "ZIP changed"):
                self.fetch(self.asset)
        self.assertFalse(self.out.exists())
        self.assertTrue(self.asset.read_bytes().endswith(b"changed"))
        self.assertEqual(u.current(self.flash, self.data), self.base)

    def test_corrupt_version_floor(self):
        self.fetch()
        self.out = self.out.with_name("again")
        floor = self.cache/"accepted.json"
        old = json.loads(floor.read_bytes())
        for version in (True, 0, "1", -1):
            old["root"][0] = version
            floor.write_bytes(u.encode(old))
            with self.assertRaisesRegex(ValueError, "invalid metadata history"):
                self.fetch()
        self.assertFalse(self.out.exists())

    def test_two_interruptions_wrong_range_then_resume(self):
        raw = self.asset.read_bytes()
        n = len(raw)
        cut = n//3
        responses = iter(((0, cut), (cut, 2*cut), (2*cut+1, 2*cut+1), (2*cut, n)))

        def reply(h):
            start, end = next(responses)
            h.send_response(206 if start else 200)
            if start:
                h.send_header("Content-Range", f"bytes {start}-{n-1}/{n}")
            h.send_header("Content-Length", str(n-start))
            h.end_headers()
            h.wfile.write(raw[start:end])
            h.close_connection = True

        self.respond = reply
        work = self.workspace()
        for size, reason in ((cut, "interrupted"), (2*cut, "interrupted"), (2*cut, "byte range")):
            with self.assertRaisesRegex(ValueError, reason):
                self.fetch()
            self.assertEqual((work/"asset.part").read_bytes(), raw[:size])
            self.assertFalse(self.out.exists())
            self.assertEqual(u.current(self.flash, self.data), self.base)
        self.assertEqual(u.inventory(self.fetch()), u.inventory(self.bundle))
        self.assertEqual(self.requests, [None, f"bytes={cut}-", f"bytes={2*cut}-", f"bytes={2*cut}-"])
        self.assertFalse(work.exists())

    def test_corrupt_prefix_and_range_ignored(self):
        raw = self.asset.read_bytes()
        work = self.workspace()
        work.mkdir(mode=0o700)
        partial = work/"asset.part"
        partial.write_bytes(b"bad")

        def reply(h):
            h.send_response(206)
            h.send_header("Content-Range", f"bytes 3-{len(raw)-1}/{len(raw)}")
            h.end_headers()
            h.wfile.write(raw[3:])
        self.respond = reply
        with self.assertRaises(exceptions.LengthOrHashMismatchError):
            self.fetch()
        self.assertFalse(self.out.exists())
        self.assertFalse(partial.exists())
        partial.write_bytes(raw[:3])
        self.respond = None  # SimpleHTTPRequestHandler sends 200, even for Range.
        self.assertEqual(u.inventory(self.fetch()), u.inventory(self.bundle))
        self.assertEqual(self.requests, ["bytes=3-", "bytes=3-"])
        self.assertFalse(work.exists())

    def test_unpack_death_and_authenticated_retry(self):
        work = self.workspace()
        cmd = ("receive", self.flash, self.data, self.pub, self.root, self.cache, self.out, self.url)
        self.cli(*cmd, setup="""
import shutil
copy = shutil.copyfileobj
def crash(src, dst, size):
    if getattr(src, "name", "") == "runtime/ROCKNIX-SYSTEM":
        dst.write(src.read(1))
        dst.flush()
        os._exit(73)
    return copy(src, dst, size)
shutil.copyfileobj = crash
""", status=73)
        self.assertFalse(self.out.exists())
        self.assertEqual((work/"member.part").stat().st_size, 1)
        kernel = work/"bundle/boot/KERNEL"
        identity = kernel.stat().st_ino
        self.repo.publish(2, expiry=datetime.now(timezone.utc)-timedelta(days=1))
        with self.assertRaises(exceptions.ExpiredMetadataError):
            self.fetch()
        self.assertFalse(self.out.exists())
        self.repo.publish(3)
        self.cli(*cmd, setup="""
rename = os.rename
def crash(src, dst, *a, **kw):
    if os.path.basename(src) == "bundle":
        os._exit(74)
    return rename(src, dst, *a, **kw)
os.rename = crash
""", status=74)
        self.assertFalse(self.out.exists())
        self.assertEqual(u.current(self.flash, self.data), self.base)
        self.cli(*cmd)
        self.assertEqual(self.requests, [None])
        self.assertEqual((self.out/"boot/KERNEL").stat().st_ino, identity)
        self.assertEqual(u.inventory(self.out), u.inventory(self.bundle))
        self.assertFalse(work.exists())

    def test_metadata_and_download_process_death(self):
        for name in ("update.json", "update.sig"):
            (self.bundle/name).unlink()
        (self.bundle/"runtime/packs/wifi.birdpack").write_bytes(b"resource" * (1 << 20))
        u.sign(self.flash, self.data, self.bundle, self.key)
        self.asset.unlink()
        delivery.pack(self.bundle, self.pub, self.asset.parent)
        self.repo.publish(2)
        cmd = ("receive", self.flash, self.data, self.pub, self.root, self.cache, self.out, self.url)
        self.cli(*cmd, status=76, setup="""
replace = os.replace
def crash(src, dst, *args, **kw):
    replace(src, dst, *args, **kw)
    if os.path.basename(dst) == "accepted.json":
        os._exit(76)
os.replace = crash
""")
        self.assertFalse(self.requests)
        self.assertFalse(self.out.exists())
        self.repo.publish(1)
        with self.assertRaises(exceptions.BadVersionNumberError):
            self.fetch()
        self.repo.publish(3)
        n = self.asset.stat().st_size
        cut = 4 << 20
        sent = []
        def reply(h):
            start, end = (cut, n) if sent else (0, cut)
            h.send_response(206 if start else 200)
            if start:
                h.send_header("Content-Range", f"bytes {start}-{n-1}/{n}")
            h.send_header("Content-Length", str(n-start))
            h.end_headers()
            sent.append(end-start)
            with self.asset.open("rb") as f:
                f.seek(start)
                h.wfile.write(f.read(end-start))
            h.close_connection = True
        self.respond = reply
        self.cli(*cmd, status=77, setup="""
import http.client
read = http.client.HTTPResponse.read
def crash(self, amt=None):
    if amt == 1 << 20 and getattr(self, "received", 0) == 4 << 20:
        os._exit(77)
    data = read(self, amt)
    self.received = getattr(self, "received", 0) + len(data)
    return data
http.client.HTTPResponse.read = crash
""")
        self.assertEqual((self.workspace()/"asset.part").stat().st_size, cut)
        self.assertFalse(self.out.exists())
        self.assertEqual(u.current(self.flash, self.data), self.base)
        self.cli(*cmd)
        self.assertEqual(self.requests, [None, f"bytes={cut}-"])
        self.assertEqual(sum(sent), n)
        self.assertEqual(u.inventory(self.out), u.inventory(self.bundle))
        self.assertFalse(self.workspace().exists())

    def test_recheck_base_and_never_replace_a_completed_import(self):
        selector = self.flash/u.SELECTOR
        original = selector.read_bytes()
        unpack = delivery.unpack
        def interrupted(*args):
            unpack(*args)
            selector.write_bytes(b"unavailable")
        with patch("delivery.unpack", interrupted):
            with self.assertRaises(ValueError):
                self.fetch()
        self.assertFalse(self.out.exists())
        selector.write_bytes(original)
        # Fail immediately after publication, before any cleanup/parent sync.
        self.cli("receive", self.flash, self.data, self.pub, self.root, self.cache, self.out, self.url,
                 status=75, setup="""
rename = os.rename
def crash(src, dst, *a, **kw):
    rename(src, dst, *a, **kw)
    if os.path.basename(src) == "bundle":
        os._exit(75)
os.rename = crash
""")
        self.assertEqual(u.verify(self.out, self.pub), u.verify(self.bundle, self.pub))
        with self.assertRaisesRegex(ValueError, "output already exists"):
            self.fetch(self.asset)
        self.assertEqual(self.requests, [None])
        self.assertEqual(u.inventory(self.out), u.inventory(self.bundle))

    def test_refuse_downgraded_redirect(self):
        def redirect(h):
            h.send_response(302)
            h.send_header("Location", self.url.replace("https:", "http:")+"/download")
            h.end_headers()
        self.respond = redirect
        with self.assertRaisesRegex(ValueError, "HTTPS release redirect"):
            self.fetch()
        self.assertFalse(self.out.exists())

    def test_space_loss_during_import_and_stale_state(self):
        work = self.workspace()
        with patch("delivery.shutil.disk_usage", side_effect=[SimpleNamespace(free=1 << 35),
                                                              SimpleNamespace(free=0)]):
            with self.assertRaisesRegex(ValueError, "extraction space"):
                self.fetch(self.asset)
        self.assertFalse(self.out.exists())
        unknown = work/"bundle/notes"
        unknown.write_bytes(b"preserve")
        with self.assertRaisesRegex(ValueError, "stale update"):
            self.fetch(self.asset)
        self.assertEqual(unknown.read_bytes(), b"preserve")
        unknown.unlink()
        other = self.data/"ROMS/GB/Test.sav"
        (work/"member.part").symlink_to(other)
        with self.assertRaisesRegex(ValueError, "regular file"):
            self.fetch(self.asset)
        (work/"member.part").unlink()
        self.assertEqual(u.inventory(self.fetch(self.asset)), u.inventory(self.bundle))
        self.assertFalse(work.exists())
        self.assertFalse(self.requests)

    def test_reject_signed_nonstandard_archives(self):
        raw = self.asset.read_bytes()
        for version, change in enumerate(("compressed", "link", "truncated", "crc"), 2):
            with self.subTest(change=change):
                with ZipFile(BytesIO(raw)) as original, ZipFile(self.asset, "w") as modified:
                    for entry in original.infolist():
                        data = original.read(entry)
                        if entry.filename == "boot/KERNEL":
                            if change == "link":
                                entry.external_attr = 0o120777 << 16
                            elif change == "compressed":
                                entry.compress_type = ZIP_DEFLATED
                            elif change == "truncated":
                                data = data[:-1]
                        modified.writestr(entry, data)
                if change == "crc":
                    data = self.asset.read_bytes()
                    self.asset.write_bytes(data.replace(b"KERNELv2", b"KERNELXX"))
                self.repo.publish(version)
                with self.assertRaises((ValueError, BadZipFile)):
                    self.fetch()
                self.assertFalse(self.out.exists())
                self.assertEqual(u.current(self.flash, self.data), self.base)

    def test_both_transports_and_rotation(self):
        self.assertEqual(u.inventory(self.fetch()), u.inventory(self.bundle))
        self.out = self.out.with_name("manual")
        self.repo.rotate(2)
        self.repo.publish(2)
        self.assertEqual(u.inventory(self.fetch(self.asset)), u.inventory(self.bundle))
        self.assertEqual(Metadata.from_file(str(self.cache/"root.json")).signed.version, 2)
        u.install(self.flash, self.data, self.out, self.pub)
        u.revert(self.flash, self.data, self.out, self.pub)
        self.assertEqual(u.current(self.flash, self.data), self.base)

    def test_even_an_authenticated_archive_needs_the_os_signature(self):
        from zipfile import ZipFile
        with ZipFile(self.asset, "a") as z:
            z.writestr("../escape", b"fail")
        self.repo.publish(2)
        with self.assertRaisesRegex(ValueError, "unexpected update archive"):
            self.fetch()
        self.assertFalse(self.out.exists())
        self.asset.unlink()
        delivery.pack(self.bundle, self.pub, self.asset.parent)
        self.repo.publish(3)
        other = CryptoSigner.generate_rsa()
        self.pub = self.data.parent/"other.pub"
        self.pub.write_text(other.public_key.keyval["public"])
        with self.assertRaises(subprocess.CalledProcessError):
            self.fetch(self.asset)
        self.assertFalse(self.out.exists())

    def test_repair_after_same_base_and_plan_advance(self):
        import selection
        from selection_fixture import split_fixture

        options = ["sys-gbc"]
        plan = dict(schema=selection.SCHEMA, profile="packs", options=options, languages="all")
        request = self.data.parent/"plan.json"
        request.write_bytes(u.encode(plan))
        first, second = (self.data.parent/name for name in ("first", "second"))
        pairs = {split_fixture(bundle, options, release=release, system=b"shared split profile")
                 for bundle, release in ((first, "v6.23-first"), (second, "v6.23-next"))}
        self.assertEqual(len(pairs), 2)
        self.enterContext(patch.object(u, "PAIRINGS", u.PAIRINGS | pairs))
        self.enterContext(patch.object(u, "SPLIT_SHA", next(iter(pairs))[-1]))
        for bundle in (first, second):
            u.sign(self.flash, self.data, bundle, self.key)
        root = self.repo.directory
        moving = delivery.pack(first, self.pub, root, selection=request)
        saved = self.data.parent/"saved"
        saved.mkdir()
        for name in ("update.json", "update.sig"):
            shutil.copyfile(first/name, saved/name)
        expected = "birdOS-repair-" + u.record(saved/"update.json")[1] + ".zip"
        repair = Path(self.cli("pack", first, self.pub, root, "--selection", request, "--repair").stdout.strip())
        self.assertEqual(repair, root/expected)
        self.assertEqual(u.record(moving), u.record(repair))
        args = self.flash, self.data, self.pub, self.root, self.cache
        flags = "--selection", request
        self.repo.asset = repair
        self.repo.publish(1)
        self.assertEqual(json.loads(self.cli("check", *args, self.url, *flags).stdout)["status"], "unavailable")
        self.repo.asset = moving
        self.repo.publish(2, extra=(repair,))
        self.cli("receive", *args, self.out, self.url, *flags)
        self.assertEqual(u.inventory(self.out), u.inventory(first))
        moving.unlink()
        self.assertEqual(delivery.pack(second, self.pub, root, selection=request), moving)
        self.assertNotEqual(u.record(moving), u.record(repair))
        self.repo.rotate(2)
        self.repo.publish(3)
        current = json.loads(self.cli("check", *args, self.url, *flags).stdout)
        self.assertEqual(current["archive_sha256"], u.record(moving)[1])
        u.install(self.flash, self.data, self.out, self.pub)
        u.install(self.flash, self.data, self.out, self.pub, accept=True)
        active = u.current(self.flash, self.data)
        self.assertFalse(any(p.exists() for p in u.paths(self.flash, self.data, self.base["release"])))
        shutil.rmtree(self.out)
        (self.flash/u.SELECTOR).unlink()
        pack = u.paths(self.flash, self.data, active["release"])[1]/"packs/core-gambatte.birdpack"
        pack.write_bytes(b"torn")
        flags += ("--receipt", saved)
        # A legacy listing now leads to a perfectly signed, wrong successor.
        result = self.cli("receive", *args, self.out, self.url, *flags, status=1)
        self.assertIn("different recovery transition", result.stderr)
        self.assertFalse(self.out.exists())
        self.repo.publish(4, extra=(repair,))
        self.requests.clear()
        for source in ((self.url,), ("--offline", root)):
            exact = json.loads(self.cli("check", *args, *source, *flags).stdout)
            self.assertEqual(exact["archive_sha256"], u.record(repair)[1])
        self.assertFalse(self.requests)
        self.assertIn("changed since check", self.cli(
            "receive", *args, self.out, self.url, *flags, "--expect-sha256",
            current["archive_sha256"], status=1).stderr)
        self.assertFalse(self.requests)
        for i, source in enumerate(((self.url,), ("--offline", root), ("--offline", root, "--asset", repair))):
            dest = self.out.with_name(f"repair-{i}")
            self.cli("receive", *args, dest, *source, *flags, "--expect-sha256", exact["archive_sha256"])
            self.assertEqual(u.inventory(dest), u.inventory(first))
            self.assertEqual(pack.read_bytes(), b"torn")
            self.assertFalse((self.flash/u.SELECTOR).exists())
        self.assertEqual(self.requests, [None])
        # Repair is still discoverable when the ordinary update is no longer listed.
        self.repo.asset = repair
        self.repo.publish(5)
        listing = self.cli("check", *args, "--offline", root, "--receipt", saved)
        self.assertEqual(json.loads(listing.stdout), exact)
        u.restore(self.flash, self.data, dest, self.pub, active["release"])
        self.assertEqual(u.current(self.flash, self.data), active)
        self.assertEqual((self.data/"ROMS/GB/Test.sav").read_bytes(), b"saved")

    def test_repair_route_requires_both_signatures_and_never_fails_over_on_error(self):
        root = self.repo.directory
        repair = delivery.pack(self.bundle, self.pub, root, repair=True)
        self.assertEqual(repair.name, delivery.repair_name(u.signed_transition(self.bundle, self.pub)))
        self.assertEqual(u.record(self.asset), u.record(repair))
        with self.assertRaisesRegex(ValueError, "asset already exists"):
            delivery.pack(self.bundle, self.pub, root, repair=True)
        other = self.data.parent/"other"
        fixture.fixture(other/"boot", other/"runtime", "v2", ["music"])
        u.sign(self.flash, self.data, other, self.key)
        different = delivery.pack(other, self.pub, root, repair=True)
        self.assertNotEqual(different.name, repair.name)
        self.repo.publish(2, extra=(repair, different))
        u.install(*self.args)
        u.install(*self.args, accept=True)
        (self.flash/u.SELECTOR).unlink()
        # Even though the old moving entry still points to the correct
        # bytes, a listed immutable entry must be used or fail closed.
        repair.unlink()
        with self.assertRaises(exceptions.DownloadHTTPError):
            self.fetch(receipt=self.bundle)
        self.assertEqual(self.requests, [None])
        repair.write_bytes(self.asset.read_bytes()[::-1])
        with self.assertRaises(exceptions.LengthOrHashMismatchError):
            self.fetch(receipt=self.bundle)
        shutil.copyfile(different, repair)
        self.repo.publish(3, extra=(repair,))
        with self.assertRaisesRegex(ValueError, "different recovery transition"):
            self.fetch(receipt=self.bundle)
        with ZipFile(self.asset) as source, ZipFile(repair, "w") as target:
            for item in source.infolist():
                raw = source.read(item)
                target.writestr(item, bytes(len(raw)) if item.filename == "update.sig" else raw)
        self.repo.publish(4, extra=(repair,))
        with self.assertRaises(subprocess.CalledProcessError):
            self.fetch(receipt=self.bundle)
        # Do not route on an unverified local receipt, even if the channel is good.
        requests = list(self.requests)
        (self.bundle/"update.sig").write_bytes(b"bad")
        with self.assertRaises(subprocess.CalledProcessError):
            self.fetch(receipt=self.bundle)
        self.assertEqual(self.requests, requests)
        self.assertFalse(self.out.exists())
        self.assertFalse((self.flash/u.SELECTOR).exists())

    def test_recover_lost_download_after_retirement(self):
        other = self.data.parent/"other"
        fixture.fixture(other/"boot", other/"runtime", "v2", ["music"])
        u.sign(self.flash, self.data, other, self.key)
        u.install(*self.args)
        u.install(*self.args, accept=True)
        target = u.current(self.flash, self.data)
        boot, runtime = u.paths(self.flash, self.data, "v2")
        for name in ("boot", "runtime"):
            shutil.rmtree(self.bundle/name)
        (runtime/u.SYSTEM).unlink()
        (boot/"KERNEL").write_bytes(b"bad")
        first = u.inventory(self.flash), u.inventory(self.data)
        with self.assertRaises(ValueError):
            self.fetch()
        self.repo.rotate(2)
        self.repo.publish(2)
        for asset in (None, self.asset):
            recovered = self.fetch(asset, receipt=self.bundle)
            self.assertEqual(u.verify(recovered, self.pub)["target"], target)
            self.assertEqual((u.inventory(self.flash), u.inventory(self.data)), first)
            self.out = self.out.with_name(self.out.name+"-next")
        # A different, signed pack selection for the same release is not a repair source.
        self.asset.unlink()
        delivery.pack(other, self.pub, self.asset.parent)
        self.repo.publish(3)
        with self.assertRaisesRegex(ValueError, "different recovery"):
            self.fetch(receipt=self.bundle)
        self.assertFalse(self.out.exists())
        (self.bundle/"update.sig").write_bytes(b"bad")
        with self.assertRaises(subprocess.CalledProcessError):
            self.fetch(receipt=self.bundle)
        u.restore(self.flash, self.data, recovered, self.pub, "v2")
        self.assertEqual(u.current(self.flash, self.data), target)

    def test_refuse_transport_and_capacity_before_payload(self):
        with patch.object(self, "cache", self.data/"client"):
            with self.assertRaisesRegex(ValueError, "off the card"):
                self.fetch()
            self.assertFalse(self.cache.exists())
        with patch("delivery.shutil.disk_usage") as usage:
            usage.return_value.free = 1
            with self.assertRaisesRegex(ValueError, "insufficient"):
                self.fetch()
        self.url = self.url.replace("https:", "http:")
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            self.fetch()
        self.assertFalse(self.out.exists())

    def test_truncation_and_tampering(self):
        raw = self.asset.read_bytes()
        for damaged in (raw[:-1], raw+b"x", raw[::-1]):
            self.asset.write_bytes(damaged)
            for source in (self.asset, None):
                with self.assertRaises((ValueError, exceptions.RepositoryError)):
                    self.fetch(source)
                self.assertFalse(self.out.exists())
        self.assertEqual(u.current(self.flash, self.data), self.base)

    def test_expiry_rollback_and_missing_quorum(self):
        self.repo.publish(2, expiry=datetime.now(timezone.utc)-timedelta(days=1))
        with self.assertRaises(exceptions.ExpiredMetadataError):
            self.fetch()
        self.repo.publish(3)
        self.fetch()
        self.out = self.out.with_name("stale")
        self.repo.publish(1)
        with self.assertRaises(exceptions.BadVersionNumberError):
            self.fetch(self.asset)
        self.repo.rotate(2, previous=False)
        self.repo.publish(4)
        with self.assertRaises(exceptions.UnsignedMetadataError):
            self.fetch()
        self.assertFalse(self.out.exists())

    def test_revoked_signers_and_lost_cache(self):
        retired = self.repo.keys
        current = self.repo.rotate(2)
        self.repo.publish(2)
        self.fetch()
        self.out = self.out.with_name("next")

        # Withhold the rotation and offer higher versions from retired roles.
        # A previously enrolled client must remember the newer root.
        (self.repo.directory/"2.root.json").unlink()
        with patch.object(self.repo, "keys", retired):
            self.repo.publish(3)
        with self.assertRaises(exceptions.UnsignedMetadataError):
            self.fetch(self.asset)
        self.assertFalse(self.out.exists())

        # Recover independently trusted current root bytes, never a root
        # supplied by the same server or ZIP after losing local history.
        shutil.rmtree(self.cache)
        self.root.write_bytes(current)
        with self.assertRaises(exceptions.UnsignedMetadataError):
            self.fetch()
        self.assertFalse(self.out.exists())
        self.repo.publish(4)
        self.assertEqual(u.inventory(self.fetch()), u.inventory(self.bundle))
        self.assertEqual(u.current(self.flash, self.data), self.base)

    def test_history_survives_partial_metadata_loss(self):
        self.repo.publish(4)
        self.fetch()
        self.out = self.out.with_name("next")
        for name in ("timestamp", "snapshot", "targets"):
            (self.cache/(name+".json")).unlink()
        self.repo.publish(2)
        with self.assertRaisesRegex(ValueError, "accepted metadata"):
            self.fetch(self.asset)
        self.assertFalse(self.out.exists())
        self.repo.publish(5)
        self.assertEqual(u.inventory(self.fetch()), u.inventory(self.bundle))
        self.out = self.out.with_name("again")
        (self.cache/"accepted.json").unlink()
        with self.assertRaisesRegex(ValueError, "accepted.json"):
            self.fetch()
        self.assertFalse(self.out.exists())

    def test_every_root_requires_quorum_and_the_original_pin(self):
        self.fetch()
        self.out = self.out.with_name("next")
        self.repo.rotate(2, threshold=1)
        valid = self.repo.rotate(3)
        self.repo.publish(3)
        with self.assertRaisesRegex(ValueError, "multiple independent"):
            self.fetch()
        self.assertFalse((self.cache/"root_history/2.root.json").exists())
        self.root.write_bytes(valid)
        with self.assertRaisesRegex(ValueError, "different pinned root"):
            self.fetch(self.asset)
        self.assertFalse(self.out.exists())

    def test_download_stays_outside_user_storage_and_cache(self):
        books = self.data/"Books"
        books.mkdir()
        alias = self.data.parent/"alias"
        alias.symlink_to(books)
        for parent in (self.flash, self.data, books, alias, self.cache):
            with self.subTest(parent=parent), patch.object(self, "out", parent/"bundle"):
                with self.assertRaises(ValueError):
                    self.fetch()
                self.assertFalse(self.out.exists())
        self.assertFalse(self.cache.exists())

    def test_cache_links_are_not_scratch_files(self):
        self.cache.mkdir(mode=0o700)
        other = self.data/"ROMS/GB/Test.sav"
        for name in ("client.lock", "accepted.json", "root_history", "targets.json"):
            link = self.cache/name
            link.symlink_to(other)
            with self.assertRaises(ValueError):
                self.fetch()
            self.assertTrue(link.is_symlink())
            link.unlink()
        self.assertFalse(self.out.exists())

    def test_interrupted_cache_replacement(self):
        self.fetch()
        self.out = self.out.with_name("after")
        self.repo.publish(2)
        replace = os.replace
        for role in ("timestamp", "snapshot", "targets", "accepted"):
            def interrupted(src, dst):
                if Path(dst) == self.cache/(role+".json"):
                    raise OSError("cache write interrupted")
                replace(src, dst)
            with self.subTest(role=role), patch("os.replace", interrupted):
                with self.assertRaisesRegex(OSError, "cache write interrupted"):
                    self.fetch()
                self.assertFalse(self.out.exists())
                self.assertEqual(u.current(self.flash, self.data), self.base)
        self.assertEqual(u.inventory(self.fetch()), u.inventory(self.bundle))
        self.assertFalse((self.cache/".accepted.new").exists())


if __name__ == "__main__":
    unittest.main()
