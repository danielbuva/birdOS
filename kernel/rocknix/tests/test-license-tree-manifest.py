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
import locked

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

# Exercise the actual source locks for the ordinary explicit stage copies,
# not a separate, hand-maintained list of URLs.
recipe_dir = ROOT/"tools/system"
sources = locked.entries(recipe_dir)
reviews = locked.reviews(recipe_dir)
with tempfile.TemporaryDirectory(prefix="bird-stage-license-") as tmp:
    at = Path(tmp)
    for stage, copies in (
        ("birdOS apps stage", {
            "LuaJIT": "luajit.tgz", "libplacebo": "placebo.tgz", "glad": "glad.tgz",
            "Vulkan-Headers": "vulkan-headers.tgz", "RetroArch": "source.tgz", "libdeflate": "libdeflate.tgz",
            "ldacBT": "ldacbt.tgz", "libldac": "libldac.tgz",
            "libldac.NOTICE": "libldac.tgz", "libfreeaptx": "freeaptx.tgz",
            "fdk-aac": "fdk-aac.tgz", "LICENSE.GPL": "mpv.tgz",
        }),
        ("port libraries", {"openal-soft": "providers/openal-soft.tgz"}),
    ):
        tree = at/stage/"licenses"
        tree.mkdir(parents=True)
        for name in copies:
            (tree/name).write_text("Original fictional notice.\n")
        folder = licenses.Folder()
        licenses.add_tree(folder, stage, tree, recipe_dir)
        out = at/stage/"device"
        folder.write(out, "credits\n")
        for name, key in copies.items():
            lines = (out/(name+".txt")).read_text().splitlines()
            assert "Source: "+sources[key]["url"] in lines, name
            assert "License: "+reviews[key]["license"] in lines, name
            assert "Original fictional notice." in lines, name

# The compiled GCC runtime receives its exact source identity from the base
# host manifest, but its copied runtime notices are not relabeled as compiler
# licenses.
with tempfile.TemporaryDirectory(prefix="bird-gcc-runtime-notice-") as tmp:
    at = Path(tmp)
    tree = at/"licenses"
    (tree/"gcc").mkdir(parents=True)
    (tree/"gcc"/"COPYING3").write_text("Fictional GPL text.\n")
    (tree/"gcc"/"COPYING.RUNTIME").write_text("Fictional runtime exception.\n")
    with (at/"host-manifest.csv").open("w", newline="") as stream:
        csv.writer(stream).writerows([
            ["PACKAGE", "VERSION", "LICENSE", "LICENSE FILES", "SOURCE ARCHIVE", "SOURCE SITE"],
            ["gcc-final", "14.4.0", "Compiler-only fixture", "COPYING3",
             "gcc-14.4.0.tar.xz", "https://example.invalid/compiler"],
        ])
    folder = licenses.Folder()
    licenses.add_tree(folder, "port libraries", tree, recipe_dir)
    folder.write(at/"device", "credits\n")
    lines = (at/"device"/"gcc.txt").read_text().splitlines()
    for line in ("Source: gcc-final 14.4.0", "Source archive: gcc-14.4.0.tar.xz",
                 "Source site: https://example.invalid/compiler",
                 "Fictional GPL text.", "Fictional runtime exception."):
        assert line in lines, line
    assert "Declared license: Compiler-only fixture" not in lines

recipe = (ROOT/"tools/system/port-libs.sh").read_text()
# The actual per-package make invocation needs preparation before it appends
# rows; the resulting CSV must travel alongside, not inside, the notice tree.
assert recipe.index('make -C root "${opts[@]}" legal-info-prepare') < recipe.index(
    'make -C root "${opts[@]}" "${deps[@]/%/-legal-info}"')
assert 'cp root/legal-info/manifest.csv out/manifest.csv' in recipe
assert recipe.index('cp root/legal-info/manifest.csv out/manifest.csv') < recipe.index(
    'cp -a out /publish/port-libs')
assert 'gcc=/base/root/build/gcc-final-14.4.0' in recipe
assert 'cp "$gcc"/COPYING{3,.RUNTIME} out/licenses/gcc' in recipe
assert 'cp /base/root/legal-info/host-manifest.csv out/host-manifest.csv' in recipe
print("PASS: four manifest joins, 12 locked copies, GCC runtime source, generic stage and recipe ordering")
