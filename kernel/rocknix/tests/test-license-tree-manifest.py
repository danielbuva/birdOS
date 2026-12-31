#!/usr/bin/env python3
"""Original Buildroot-style notices retain their declared source and license."""
import csv
from pathlib import Path
import sys
import tempfile

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/"tools/system"))
import licenses

with tempfile.TemporaryDirectory(prefix="bird-license-source-") as tmp:
    at = Path(tmp)
    for stage, version, directory in (
        ("base", "1.2", "fixture-1.2"),
        ("extension", "release/2: candidate", "fixture-release_2__candidate"),
        ("armhf", "1.3", "fixture-1.3"),
        ("port-libs", "2.0", "fixture-2.0"),
    ):
        legal = at/stage if stage == "port-libs" else at/stage/"legal-info"
        tree = legal/"licenses"
        notice = tree/directory/"nested"/"LICENSE"
        notice.parent.mkdir(parents=True)
        notice.write_bytes(b"Original fictional license notice.\n")
        with (legal/"manifest.csv").open("w", newline="") as stream:
            csv.writer(stream).writerows([
                ["PACKAGE", "VERSION", "LICENSE", "LICENSE FILES", "SOURCE ARCHIVE", "SOURCE SITE"],
                ["fixture", version, "Fixture notice", "nested/LICENSE",
                 "fixture.tar.gz", "https://example.invalid/project"],
            ])
        folder = licenses.Folder()
        licenses.add_tree(folder, stage, tree)
        out = at/stage/"device"
        folder.write(out, "original credits\n")
        text = (out/(directory+".txt")).read_text()
        for line in (f"Built by: {stage}", f"Source: fixture {version}",
                     "Declared license: Fixture notice",
                     "Source archive: fixture.tar.gz",
                     "Source site: https://example.invalid/project",
                     f"---- {directory}/nested/LICENSE ----",
                     "Original fictional license notice."):
            assert line in text.splitlines(), (stage, line)
        assert notice.read_bytes() == b"Original fictional license notice.\n"
        assert set(p.name for p in out.iterdir()) == {"00 birdOS.txt", directory+".txt"}

    # A generic stage has no manifest; do not invent an upstream identity.
    generic = at/"apps"/"licenses"
    generic.mkdir(parents=True)
    (generic/"fixture").write_text("Local fictional notice.\n")
    folder = licenses.Folder()
    licenses.add_tree(folder, "apps", generic)
    folder.write(at/"generic", "credits\n")
    assert (at/"generic"/"fixture.txt").read_text() == (
        "fixture\nBuilt by: apps\n\n---- fixture ----\nLocal fictional notice.\n\n\n")

recipe = (ROOT/"tools/system/port-libs.sh").read_text()
# The actual per-package make invocation needs preparation before it appends
# rows; the resulting CSV must travel alongside, not inside, the notice tree.
assert recipe.index('make -C root "${opts[@]}" legal-info-prepare') < recipe.index(
    'make -C root "${opts[@]}" "${deps[@]/%/-legal-info}"')
assert 'cp root/legal-info/manifest.csv out/manifest.csv' in recipe
assert recipe.index('cp root/legal-info/manifest.csv out/manifest.csv') < recipe.index(
    'cp -a out /publish/port-libs')
print("PASS: four manifest/notice joins, generic stage and port-libs recipe ordering")
