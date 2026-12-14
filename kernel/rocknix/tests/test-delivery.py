#!/usr/bin/env python3
"""Local HTTPS release assets, disposable thresholds and a real TUF client."""
import contextlib
from datetime import datetime, timedelta, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import importlib
import os
import shutil
from pathlib import Path
import ssl
import subprocess
import sys
import threading
import unittest
from unittest.mock import patch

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


@contextlib.contextmanager
def https(directory):
    cert, key = directory.parent/"server.crt", directory.parent/"server.key"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                    "-keyout", key, "-out", cert, "-days", "1", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=IP:127.0.0.1"], check=True, stderr=subprocess.PIPE)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(directory))) as server:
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

    def rotate(self, version, *, previous=True):
        old = self.root
        self.root = [CryptoSigner.generate_ed25519() for _ in range(3)]
        self.keys = {role: CryptoSigner.generate_ed25519()
                     for role in ("targets", "timestamp", "snapshot")}
        root = Root(version=version, expires=self.expiry)
        root.roles["root"].threshold = 2
        for key in self.root:
            root.add_key(key.public_key, "root")
        for role, key in self.keys.items():
            root.add_key(key.public_key, role)
        encoded = signed(root, self.root[:2] + (old[:2] if previous else old[:1]))
        (self.directory/f"{version}.root.json").write_bytes(encoded)
        return encoded

    def publish(self, version, *, expiry=None):
        target = TargetFile.from_file(self.asset.name, str(self.asset), ["sha256"])
        def write(role, payload):
            buf = signed(payload, [self.keys[role]])
            name = role+".json" if role == "timestamp" else f"{version}.{role}.json"
            (self.directory/name).write_bytes(buf)
            return MetaFile.from_data(version, buf, ["sha256"])
        targets = write("targets", Targets(version, expires=self.expiry, targets={target.path:target}))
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
        self.url = self.enterContext(https(directory))

    def fetch(self, asset=None, *, receipt=None):
        return delivery.receive(self.flash, self.data, self.pub, self.root,
                                self.cache, self.url, self.out, asset=asset, receipt=receipt)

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


if __name__ == "__main__":
    unittest.main()
