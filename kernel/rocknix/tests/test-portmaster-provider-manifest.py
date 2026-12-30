#!/usr/bin/env python3
"""Boundary tests for birdOS's exact PortMaster provider manifest."""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import pathlib
import stat
import sys
import tarfile
import tempfile
import unittest
import zipfile
from unittest import mock


ROOT = pathlib.Path(__file__).resolve().parents[3]
SOURCE = ROOT / "generate-portmaster-provider-manifest.py"
MANIFEST = ROOT / "kernel/rocknix/stock-root/portmaster-provider.manifest.tsv"
SPEC = importlib.util.spec_from_file_location("bird_portmaster_generator", SOURCE)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"cannot load {SOURCE}")
GENERATOR = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = GENERATOR
SPEC.loader.exec_module(GENERATOR)
PACK_SPEC = importlib.util.spec_from_file_location("bird_packs", ROOT / "configurator/build-packs.py")
PACKS = importlib.util.module_from_spec(PACK_SPEC)
PACK_SPEC.loader.exec_module(PACKS)

REVISION = "2026.12.16-1557"
SOURCE_URL = (
    "https://github.com/PortsMaster/PortMaster-GUI/releases/download/"
    f"{REVISION}/PortMaster.zip"
)
PRODUCTION_MANIFEST_SHA256 = (
    "127c429ed8afa49b795045e06cc1fb2a76e5cf5709169ee466bde8c33774e7be"
)
PRODUCTION_CHECKPOINT = (
    f"bird-portmaster-v3:{REVISION}:{PRODUCTION_MANIFEST_SHA256}"
)


def unix_zip_info(name: str, mode: int = stat.S_IFREG | 0o644) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, (2026, 7, 28, 12, 12, 0))
    info.create_system = 3
    info.external_attr = mode << 16
    info.compress_type = zipfile.ZIP_STORED
    return info


def zip_bytes(entries: list[tuple[str, bytes, int]]) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for name, payload, mode in entries:
            archive.writestr(unix_zip_info(name, mode), payload)
    return output.getvalue()


def noto_archive_bytes() -> bytes:
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w:xz") as archive:
        for index, name in enumerate(
            (
                "NotoSansHK-Regular.ttf",
                "NotoSansJP-Regular.ttf",
                "NotoSansKR-Regular.ttf",
                "NotoSansSC-Regular.ttf",
                "NotoSansTC-Regular.ttf",
            )
        ):
            payload = f"font-{index}\n".encode()
            info = tarfile.TarInfo(name)
            info.size = len(payload)
            info.mode = 0o644
            info.mtime = 0
            archive.addfile(info, io.BytesIO(payload))
    return output.getvalue()


def synthetic_provider_archive(revision: str = REVISION) -> bytes:
    nested = zip_bytes(
        [
            (
                "pylibs/resources/NotoSans.tar.xz",
                noto_archive_bytes(),
                stat.S_IFREG | 0o644,
            ),
            (
                "pylibs/resources/DejaVuSans.ttf",
                b"dejavu\n",
                stat.S_IFREG | 0o644,
            ),
            (
                "pylibs/Folder Name/module file.py",
                b"value = 1\n",
                stat.S_IFREG | 0o644,
            ),
            ("exlibs/helper.py", b"pass\n", stat.S_IFREG | 0o644),
        ]
    )
    return zip_bytes(
        [
            (
                "PortMaster/version",
                f"{revision}\n".encode(),
                stat.S_IFREG | 0o644,
            ),
            (
                "PortMaster/pylibs.zip",
                nested,
                stat.S_IFREG | 0o644,
            ),
            ("PortMaster/control.txt", b"adapter", stat.S_IFREG | 0o644),
            ("PortMaster/resources/do_init", b"", stat.S_IFREG | 0o644),
            ("PortMaster/runtimes/love_11.5/love.aarch64", b"runtime", stat.S_IFREG | 0o644),
            (
                "PortMaster/Folder Name/file name.txt",
                b"spaces are canonical\n",
                stat.S_IFREG | 0o644,
            ),
        ]
    )


class PortMasterZipContractTests(unittest.TestCase):
    def validate_member(
        self, name: str, mode: int = stat.S_IFREG | 0o644
    ) -> None:
        archive_bytes = zip_bytes([(name, b"payload", mode)])
        with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
            GENERATOR.validate_zip_members(
                archive, "synthetic PortMaster", ("PortMaster",)
            )

    def test_canonical_ascii_spaces_are_accepted(self) -> None:
        path = "PortMaster/Folder Name/file name.txt"
        self.assertTrue(GENERATOR.safe_relative(path))
        self.validate_member(path)

    def test_noncanonical_paths_are_rejected(self) -> None:
        paths = (
            "PortMaster\\backslash.txt",
            "PortMaster/control\nbyte.txt",
            "PortMaster/control\x1fbyte.txt",
            "PortMaster//repeated.txt",
            "PortMaster/./dot.txt",
            "PortMaster/../parent.txt",
            "PortMaster/ leading.txt",
            "PortMaster/trailing.txt ",
            "PortMaster/nested/ leading.txt",
            "PortMaster/nested/trailing.txt ",
        )
        for path in paths:
            with self.subTest(path=repr(path)):
                self.assertFalse(GENERATOR.safe_relative(path))
                with self.assertRaisesRegex(ValueError, "unsafe path"):
                    self.validate_member(path)

    def test_symlinks_and_special_members_are_rejected(self) -> None:
        for mode in (stat.S_IFLNK | 0o777, stat.S_IFIFO | 0o600):
            with self.subTest(mode=oct(mode)):
                with self.assertRaisesRegex(
                    ValueError, "symlink or special member"
                ):
                    self.validate_member("PortMaster/provider-node", mode)

    def test_unknown_zip_roots_are_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "unknown root"):
            self.validate_member("Unexpected/file.txt")

    def test_build_manifest_accepts_canonical_spaced_entries(self) -> None:
        files, optional_files = GENERATOR.build_manifest(
            synthetic_provider_archive(), REVISION
        )
        self.assertIn("Folder Name/file name.txt", files)
        self.assertIn("pylibs/Folder Name/module file.py", files)
        self.assertEqual(set(optional_files), {"pylibs.zip"})


class PortMasterGeneratorIdentityTests(unittest.TestCase):
    def generator_args(
        self,
        archive: pathlib.Path,
        output: pathlib.Path,
        revision: str = REVISION,
        source_url: str = SOURCE_URL,
    ) -> list[str]:
        payload = archive.read_bytes()
        return [
            str(SOURCE),
            str(archive),
            str(output),
            "--revision",
            revision,
            "--source-url",
            source_url,
            "--archive-sha256",
            hashlib.sha256(payload).hexdigest(),
            "--archive-md5",
            hashlib.md5(payload).hexdigest(),
        ]

    def test_exact_revision_and_source_url_generate_deterministically(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            archive = root / "PortMaster.zip"
            first = root / "first.tsv"
            second = root / "second.tsv"
            archive.write_bytes(synthetic_provider_archive())

            for output in (first, second):
                with mock.patch.object(
                    sys, "argv", self.generator_args(archive, output)
                ), contextlib.redirect_stdout(io.StringIO()):
                    GENERATOR.main()

            self.assertEqual(first.read_bytes(), second.read_bytes())
            text = first.read_text(encoding="utf-8")
            self.assertIn(f"revision\t{REVISION}\n", text)
            self.assertIn(f"source-url\t{SOURCE_URL}\n", text)
            self.assertEqual(text.count("optional-file\tpylibs.zip\t"), 1)

    def test_fresh_pack_matches_installed_layout_and_keeps_adapters(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            archive, manifest = root / "PortMaster.zip", root / "manifest.tsv"
            archive.write_bytes(synthetic_provider_archive())
            with mock.patch.object(sys, "argv", self.generator_args(archive, manifest)), \
                    contextlib.redirect_stdout(io.StringIO()):
                GENERATOR.main()
            for name in ("one.zip", "two.zip"):
                PACKS.portmaster_bootstrap(archive, root / name, manifest)
            self.assertEqual((root / "one.zip").read_bytes(), (root / "two.zip").read_bytes())
            with zipfile.ZipFile(root / "one.zip") as payload:
                self.assertNotIn("PortMaster/pylibs.zip", payload.namelist())
                self.assertNotIn("PortMaster/resources/do_init", payload.namelist())
                self.assertEqual(payload.read("PortMaster/control.txt"), b"adapter")
                love = payload.getinfo("PortMaster/runtimes/love_11.5/love.aarch64")
                self.assertTrue((love.external_attr >> 16) & 0o111)
                for path in ("pylibs/", ""):
                    for font in GENERATOR.NOTO_FONT_NAMES | {"DejaVuSans.ttf"}:
                        self.assertTrue(payload.read("PortMaster/" + path + "resources/" + font))
                for row in manifest.read_text().splitlines():
                    if row.startswith("file\t"):
                        _, path, size, digest = row.split("\t")
                        data = payload.read("PortMaster/" + path)
                        self.assertEqual((len(data), hashlib.sha256(data).hexdigest()), (int(size), digest))

            manifest.write_text(manifest.read_text().replace("file\tversion\t", "file\twrong-version\t"))
            with self.assertRaisesRegex(ValueError, "expanded PortMaster"):
                PACKS.portmaster_bootstrap(archive, root / "wrong.zip", manifest)
            archive.write_bytes(b"stock or otherwise unpinned")
            with self.assertRaisesRegex(ValueError, "pinned"):
                PACKS.portmaster_bootstrap(archive, root / "bad.zip", manifest)
            self.assertFalse((root / "bad.zip").exists())

    def test_our_builds_replace_the_archives_and_unsourced_programs_are_left_out(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            archive, manifest = root / "PortMaster.zip", root / "manifest.tsv"
            upstream = io.BytesIO(synthetic_provider_archive())
            with zipfile.ZipFile(upstream, "a") as added:
                for name in (*GENERATOR.BUILT, "oga_controls", "retrodeck/unsquashfs"):
                    added.writestr(unix_zip_info("PortMaster/" + name, stat.S_IFREG | 0o755), b"upstream")
            archive.write_bytes(upstream.getvalue())
            folders = [root / "aarch64", root / "armhf"]
            for folder in folders:
                folder.mkdir()
            for name in GENERATOR.BUILT:
                (folders[name.endswith((".armhf", ".armhf.so"))] / name).write_bytes(f"ours {name}".encode())
            built = [item for folder in folders for item in ("--built", str(folder))]
            with mock.patch.object(sys, "argv", self.generator_args(archive, manifest) + built), \
                    contextlib.redirect_stdout(io.StringIO()):
                GENERATOR.main()
            self.assertNotIn("retrodeck", manifest.read_text())
            PACKS.portmaster_bootstrap(archive, root / "boot.zip", manifest, built=folders)
            with zipfile.ZipFile(root / "boot.zip") as payload:
                for name in GENERATOR.BUILT:
                    self.assertEqual(payload.read("PortMaster/" + name), f"ours {name}".encode())
                for name in ("oga_controls", "retrodeck/unsquashfs"):
                    self.assertNotIn("PortMaster/" + name, payload.namelist())
            # The archive's own programs never pass for ours.
            with self.assertRaisesRegex(ValueError, "expanded PortMaster"):
                PACKS.portmaster_bootstrap(archive, root / "upstream.zip", manifest)
            (folders[1] / "gptokeyb.armhf").unlink()
            with self.assertRaisesRegex(ValueError, "exactly one built gptokeyb.armhf"):
                PACKS.portmaster_bootstrap(archive, root / "half.zip", manifest, built=folders)

    def test_malformed_revision_and_nonexact_source_url_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            archive = root / "PortMaster.zip"
            output = root / "manifest.tsv"
            archive.write_bytes(synthetic_provider_archive())

            with mock.patch.object(
                sys,
                "argv",
                self.generator_args(
                    archive, output, revision="2026-07-28", source_url=SOURCE_URL
                ),
            ), self.assertRaisesRegex(SystemExit, "revision is malformed"):
                GENERATOR.main()

            mutable_url = (
                "https://github.com/PortsMaster/PortMaster-GUI/releases/"
                "latest/download/PortMaster.zip"
            )
            with mock.patch.object(
                sys,
                "argv",
                self.generator_args(archive, output, source_url=mutable_url),
            ), self.assertRaisesRegex(SystemExit, "explicit pinned revision"):
                GENERATOR.main()


class ProductionManifestContractTests(unittest.TestCase):
    def test_checked_in_manifest_is_canonical_and_content_addressed(self) -> None:
        payload = MANIFEST.read_bytes()
        self.assertTrue(payload.endswith(b"\n"))
        self.assertNotIn(b"\r", payload)
        self.assertEqual(
            hashlib.sha256(payload).hexdigest(), PRODUCTION_MANIFEST_SHA256
        )

        lines = payload.decode("ascii").splitlines()
        self.assertEqual(lines[0], f"schema\t{GENERATOR.SCHEMA}")
        self.assertEqual(lines[1], f"revision\t{REVISION}")
        self.assertEqual(lines[2], f"source-url\t{SOURCE_URL}")
        self.assertRegex(
            lines[3], r"^archive\t[0-9]+\t[0-9a-f]{64}\t[0-9a-f]{32}$"
        )

        records = [line.split("\t") for line in lines[4:]]
        self.assertTrue(records)
        self.assertTrue(all(len(record) == 4 for record in records))
        file_records = [record for record in records if record[0] == "file"]
        optional_records = [
            record for record in records if record[0] == "optional-file"
        ]
        self.assertEqual(records, file_records + optional_records)
        self.assertEqual(
            optional_records,
            [
                [
                    "optional-file",
                    "pylibs.zip",
                    "11622921",
                    "828146f2b7bd89c6ec64ba7ca1d04d2728c0d705ae9384ce32a74fa6abf20c1c",
                ]
            ],
        )

        paths = [record[1] for record in records]
        self.assertEqual(len(paths), len(set(paths)))
        self.assertEqual(
            [record[1] for record in file_records],
            sorted(record[1] for record in file_records),
        )
        self.assertEqual(
            [record[1] for record in optional_records],
            sorted(record[1] for record in optional_records),
        )
        for kind, path, size, digest in records:
            with self.subTest(path=path):
                self.assertIn(kind, ("file", "optional-file"))
                self.assertTrue(GENERATOR.safe_relative(path))
                self.assertRegex(size, r"^[0-9]+$")
                self.assertRegex(digest, r"^[0-9a-f]{64}$")

        checkpoint = f"bird-portmaster-v3:{REVISION}:{hashlib.sha256(payload).hexdigest()}"
        self.assertEqual(checkpoint, PRODUCTION_CHECKPOINT)


if __name__ == "__main__":
    unittest.main()
