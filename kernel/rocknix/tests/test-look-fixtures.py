#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check that tours get private files even when two start at once."""
from concurrent.futures import ThreadPoolExecutor
import io
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/look"))
import demo
import host_fixtures as fixtures


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    os.environ["BIRD_TEST_FIXTURES"] = tmp
    start = Barrier(2, timeout=10)

    def create(folder):
        (root / "made-once").touch(exist_ok=False)
        folder.mkdir()
        (folder / "file").write_bytes(b"before")
        (folder / "link").symlink_to("file")

    def copy(folder):
        start.wait()
        fixtures.copy_card(root / folder, (), create)

    with ThreadPoolExecutor(2) as workers:
        list(workers.map(copy, ("a", "b")))
    assert (root / "a/link").is_symlink()
    (root / "a/link").write_bytes(b"after")
    assert (root / "a/file").read_bytes() == b"after"
    assert (root / "b/link").read_bytes() == b"before"

    def broken(path):
        path.write_bytes(b"incomplete")
        raise ValueError("failed to build")

    try:
        fixtures.once("file", (), broken)
    except ValueError as error:
        assert str(error) == "failed to build"
    else:
        raise AssertionError("a failed build succeeded")
    good = fixtures.once("file", (), lambda path: path.write_bytes(b"complete"))
    assert good.read_bytes() == b"complete"

    for style in ("games", "systems"):
        os.environ["BIRD_HOME_STYLE"] = style
        demo.make_card(root / style)
        assert (root / style / "bird-data/Bird/state/home-style").read_text() == style + "\n"

    if shutil.which("clang"):
        demo.HERE = root
        (root / "film.c").write_text(
            '#include <stdio.h>\nint main(void) { return printf("%s %d", BIRD_LOOK, VALUE) < 0; }\n')
        os.environ["BIRD_LOOK_FLAGS"] = "-DVALUE=1"
        first = demo.build_film("one", root)
        assert demo.build_film("one", root) == first
        assert subprocess.check_output([first]) == b"one/look.h 1"
        os.environ["BIRD_LOOK_FLAGS"] = "-DVALUE=2"
        assert subprocess.check_output([demo.build_film("one", root)]) == b"one/look.h 2"
        assert subprocess.check_output([demo.build_film("two", root)]) == b"two/look.h 2"
        assert subprocess.check_output([first]) == b"one/look.h 1"
    else:
        print("skip - checking film variants needs clang")

    try:
        from PIL import Image
    except ImportError:
        print("skip - reading the generated cover needs Pillow")
    else:
        art = Path("bird-data/Bird/app-files/scraper")

        def draw(card, read):
            with Image.open(io.BytesIO(read("A", "cover"))) as image:
                assert image.format == "PNG" and image.width < image.height
            (card / art).mkdir(parents=True)
            (card / art / "A.a").write_bytes(b"new")

        sample = SimpleNamespace(games=lambda: [dict(folder="A", cover="cover")], dress=draw)
        first = root / "a" / art
        first.mkdir(parents=True)
        (first / "A.b").touch()
        (first / "other.a").touch()
        fixtures.dress(root / "a", sample)
        assert not (first / "A.b").exists() and (first / "other.a").exists()
        (first / "A.a").write_bytes(b"changed")
        sample.dress = None  # A second request must use the prepared table.
        fixtures.dress(root / "b", sample)
        assert (root / "b" / art / "A.a").read_bytes() == b"new"

        # The real writer scales a large cover and rounds the size down
        # so the smaller copy still consists of whole blocks.
        picture = io.BytesIO()
        Image.new("RGB", (361, 237), (26, 100, 170)).save(picture, "PNG")
        entry = dict(folder="GB", name="Example", cover="box", year=2000, players=1, genre="", maker="")
        with patch.object(demo.library, "games", return_value=[entry]):
            demo.library.dress(root / "large", read=lambda *_: picture.getvalue())
        table = (root / "large" / art / "GB.a").read_bytes()
        assert struct.unpack_from("<HH", table, 52) == (208, 128)

print("ok - concurrent starts, private cards, failed builds and separate home settings")
