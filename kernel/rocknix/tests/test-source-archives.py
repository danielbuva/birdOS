#!/usr/bin/env python3
"""Check an offline arm64 source cache without a Docker volume or previous build."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

RECIPE = Path(__file__).resolve().parents[3] / "tools/system"


def source_lock():
    # The armhf override is scoped inside its conditional in compose.sh.
    locks = re.findall(r"^lock=([0-9a-f]{64})$", (RECIPE / "compose.sh").read_text(), re.M)
    if len(locks) != 1:
        raise ValueError("cannot identify the arm64 archive lock in compose.sh")
    return locks[0]


def regular(root, *parts):
    path = root
    for part in parts:
        if not re.fullmatch(r"[a-zA-Z0-9_+][a-zA-Z0-9_.+-]*", part):
            raise ValueError(f"invalid archive component: {part!r}")
        path /= part
        if path.is_symlink():
            raise ValueError(f"unexpected archive link: {path}")
    if not path.is_file():
        raise ValueError(f"missing regular archive: {path}")
    return path


def verify(cache, packages, expected):
    # Recreate compose.sh's sorted, deduplicated sha256sum stream. Never
    # trust a cached packages.json or archives.sha256 from the builder.
    paths = {(pkg["dl_dir"], item["source"]) for pkg in packages.values()
             for item in pkg.get("downloads", [])}
    manifest = hashlib.sha256()
    for folder, name in sorted(paths, key=lambda pair: "/".join(pair)):
        digest = hashlib.sha256()
        with regular(cache, folder, name).open("rb") as archive:
            for chunk in iter(lambda: archive.read(1024 * 1024), b""):
                digest.update(chunk)
        manifest.update(f"{digest.hexdigest()}  {folder}/{name}\n".encode("ascii"))
    if not paths or manifest.hexdigest() != expected:
        raise ValueError(f"archive lock mismatch: got {manifest.hexdigest()}, expected {expected}")
    return len(paths)


def replay(inputs, cache):
    inputs, cache = inputs.resolve(strict=True), cache.resolve(strict=True)
    for line in (RECIPE / "sources").read_text().splitlines():
        _, name, _ = line.split()
        regular(inputs, name)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        source, output = work / "fresh", work / "root"
        config = RECIPE / "rg34xx_sp_defconfig"
        # Buildroot only needs its config tools. Never pass it the real
        # cache as a writable download directory or run 'make source'.
        env = dict(PATH=os.environ["PATH"], HOME=tmp, TMPDIR=tmp, LC_ALL="C",
                   TZ="UTC", BIRD_SOURCE_DIR=str(inputs), BR2_DL_DIR=str(work / "cache"))

        def run(*args, **kwargs):
            return subprocess.run(args, check=True, env=env, cwd=work, **kwargs)

        run("bash", RECIPE / "build.sh", "check")
        source.mkdir()
        run("tar", "-xJf", inputs / "buildroot.tar.xz", "--strip-components=1", "-C", source)
        run("patch", "-d", source, "-p1", "--fuzz=0", "-i", RECIPE / "buildroot.patch")
        run("make", "-s", "-C", source, f"O={output}", f"BR2_DEFCONFIG={config}", "defconfig")
        run("bash", RECIPE / "check-config.sh", config, output / ".config")
        info = run("make", "-s", "-C", output, "show-info", stdout=subprocess.PIPE)
        packages = json.loads(info.stdout)
        lock = source_lock()
        count = verify(cache, packages, lock)
        print(f"arm64: {len(packages)} selected packages, {count} archives, SHA-256 {lock}")


class ArchiveLock(unittest.TestCase):
    def test_order_shared_input_and_changed_bytes(self):
        source_lock()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            packages = {}
            # Sorting the directory and file separately gets this order wrong.
            for folder in ("x", "x-extra"):
                (root / folder).mkdir()
                (root / folder / "a").write_bytes(b"one")
                packages[folder] = dict(dl_dir=folder, downloads=[dict(source="a")])
            packages["host-x"] = packages["x"]
            digest = hashlib.sha256(b"one").hexdigest()
            lock = hashlib.sha256(f"{digest}  x-extra/a\n{digest}  x/a\n".encode()).hexdigest()
            self.assertEqual(verify(root, packages, lock), 2)
            (root / "x/a").write_bytes(b"two")
            with self.assertRaisesRegex(ValueError, "lock mismatch"):
                verify(root, packages, lock)
            (root / "x/a").unlink()
            with self.assertRaisesRegex(ValueError, "missing regular archive"):
                verify(root, packages, lock)

    def test_cache_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data").mkdir()
            (root / "data/a").touch()
            (root / "data/b").symlink_to("a")
            (root / "link").symlink_to("data")
            for parts in [("data", "b"), ("link", "a"), ("..", "a"),
                          ("data", "/a"), ("data", "../data/a"), ("data", "a\n")]:
                with self.subTest(parts=parts):
                    self.assertRaises(ValueError, regular, root, *parts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, help="top-level BIRD_SOURCE_DIR")
    parser.add_argument("--cache", type=Path, help="Buildroot download cache")
    args = parser.parse_args()
    if bool(args.inputs) != bool(args.cache):
        parser.error("supply both --inputs and --cache")
    if args.inputs:
        try:
            replay(args.inputs, args.cache)
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            raise SystemExit(str(error))
    else:
        unittest.main()
