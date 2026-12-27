#!/usr/bin/env python3
"""Host fixture: disjoint ownership, faithful joins and one-line embedding."""
import filecmp
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[3]
tool = runpy.run_path(str(ROOT/"tools/system/alpha-parts.py"))
parts, plan = tool["EVERY"], tool["plan"]


def put(tree, name, value=b"fixture\n"):
    p = tree/name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(value)
    return p


def fail(fn, reason):
    try:
        fn()
    except ValueError as exc:
        assert reason in str(exc), str(exc)
    else:
        raise AssertionError(reason)


# A row of the menu that needs an optional part names it, or it is a dead row
# on a card without that part.
menu = [line.split("\t") for line in (ROOT/"launcher/menu.tsv").read_text().splitlines()]
# "own:" names a file the row waits for, not a part.
named = {row[3]: row[4] for row in menu
         if len(row) > 4 and row[2] == "open" and row[4] and not row[4].startswith("own:")}
assert named == {"portmaster": "portmaster-runtime", "bluetooth": "bluetooth", "wifi": "wifi",
                 "together": "wifi", "import-saves": "save-import"}, named
assert {"portmaster-runtime", "save-import"} <= parts.keys()

# The updater and the Emulators screen name every part from one file.
titles = [line.split("\t") for line in (ROOT/"tools/system/parts.tsv").read_text().splitlines()]
assert all(len(row) == 2 and all(row) for row in titles), titles
assert {name for name, _ in titles} == parts.keys() and len(titles) == len(parts), "tools/system/parts.tsv"
assert all(name.isascii() for row in titles for name in row), titles

# A launch attaches a part under the same lock and folder as the updater deletes it.
attach = (ROOT/"tools/system/bird-part.h").read_text()
updater = (ROOT/"kernel/rocknix/provision/handheld.py").read_text()
assert '#define PART_MOUNTS BIRD_RUN "/packs"' in attach and 'PARTS = Path("/run/bird/packs")' in updater
assert 'PART_MOUNTS "/.%s.lock", name' in attach and 'self.parts/f".{name}.lock"' in updater


with tempfile.TemporaryDirectory() as d:
    tmp = Path(d)
    full = tmp/"SYSTEM"
    for part, (_, _, _, paths) in parts.items():
        for name in paths:
            directory = name in ("usr/lib/koreader", "usr/lib32", "usr/share/box86", "usr/share/box64",
                                 "usr/config/PortMaster", "usr/config/ppsspp",
                                 "usr/share/ppsspp-defaults", "usr/config/drastic",
                                 "usr/lib/bird-import", "usr/share/scummvm-core",
                                 "usr/share/scummvm-cjk", "usr/share/scummvm-ultima",
                                 "usr/share/retroarch/filters")
            put(full, name+"/payload" if directory else name, part.encode()).chmod(0o751)
    put(full, "usr/bin/retroarch32")
    # ScummVM links into two parts it can do without (cores.sh).
    for name, part in (("fonts-cjk.dat", "cjk"), ("ultima.dat", "ultima")):
        (full/"usr/share/scummvm-core"/name).symlink_to(f"/usr/share/scummvm-{part}/{name}")
    # The loader's name for 32-bit programs stays in the base and dangles
    # on a card without the part.
    put(full, "usr/lib/keep")
    (full/"usr/lib/ld-linux-armhf.so.3").symlink_to("../lib32/payload")
    put(full, "usr/lib/libretro/fbneo_libretro.info")
    put(full, "usr/lib/python3.13/site.py")
    put(full, "usr/config/ppsspp/assets/lang/en_US.ini")
    (full/"usr/share/box86/alias").symlink_to("payload")
    (full/"usr/lib/koreader/empty").mkdir(mode=0o750)
    (full/"usr/lib/koreader/hardlink").hardlink_to(full/"usr/lib/koreader/payload")

    p = plan(full, parts)["parts"]
    assert p.keys() == parts.keys()
    assert p["compat32"]["requires"] == ["portmaster-runtime"]
    # What build 22 had comes with every update. A part that is new since is only offered,
    # or a card would get systems that nobody chose (docs/CHOICES.md).
    assert {name for name, row in tool["PARTS"].items() if row[0]} - set(tool["OFFERED"]) <= {
        "arcade", "compat32", "ds", "koreader", "portmaster-runtime", "ppsspp", "save-import",
        "scummvm", "scummvm-cjk", "scummvm-ultima"}
    assert {name for name, row in p.items() if row.get("extra")} == set(tool["OFFERED"]) >= {"dsperate", "core-opera"}
    leaves = [name for bundle in p.values() for name in bundle["entries"]]
    assert len(leaves) == len(set(leaves))
    assert not set(leaves) & {"usr/bin/retroarch32", "usr/lib/ld-linux-armhf.so.3",
                              "usr/lib/libretro/fbneo_libretro.info", "usr/lib/python3.13/site.py"}
    original = []
    for path in sorted(full.rglob("*")):
        path = path.relative_to(full)
        if not (full/path).is_dir() or (full/path).is_symlink():
            original.append(path)

    # Rehearse the same directory-level links and mount contents as the recipe
    # will use. Link a directory as one unit, not each of its defaults.
    base = shutil.copytree(full, tmp/"BASE", symlinks=True)
    for part, bundle in p.items():
        for name, target in bundle["links"].items():
            data = tmp/"packs"/part/name
            data.parent.mkdir(parents=True, exist_ok=True)
            (base/name).rename(data)
            assert target == f"/run/bird/packs/{part}/{name}"
            (base/name).symlink_to(target)
    for path in original:
        origin = full/path
        found = base/path
        for part, bundle in p.items():
            if path.as_posix() in bundle["entries"]:
                found = tmp/"packs"/part/path
        if origin.is_symlink():
            assert found.readlink() == origin.readlink()
        else:
            assert filecmp.cmp(origin, found, shallow=False)
            assert found.stat().st_mode == origin.stat().st_mode

    for part, (_, compression, requires, paths) in parts.items():
        selected = dict(parts, **{part: (False, compression, requires, paths)})
        embedded = plan(full, selected)["parts"]
        assert not embedded[part]["links"] and not embedded[part]["packed"]
        assert all(part not in row["requires"] for row in embedded.values())
        assert sum(row["packed"] for row in embedded.values()) == len(parts) - 1

    # The three layouts (docs/CHOICES.md). What stays in SYSTEM is no one's prerequisite.
    alone = {"compat32", "koreader", "portmaster-runtime", "save-import", "ds", "dsperate", "ppsspp",
             "arcade", "scummvm", "scummvm-cjk", "scummvm-ultima"}
    for layout, packed in (("parts", parts.keys()), ("retroarch-in-system", parts.keys() - {"retroarch"}),
                           ("in-system", alone | tool["CHOSEN"])):
        rows = plan(full, tool["lay_out"](parts, layout))["parts"]
        assert {name for name, row in rows.items() if row["packed"]} == packed, layout
        assert all(set(row["requires"]) <= packed for row in rows.values()), layout

    packed, _, deps, roots = parts["ppsspp"]
    mixed = dict(parts, ppsspp=(packed, "zstd", deps, roots))
    invalid = dict(parts, ppsspp=(packed, "bad-codec", deps, roots))
    # What a game or book starts from has SYSTEM's codec (docs/CHOICES.md).
    assert {name for name, row in p.items() if row["compression"] != "zstd"} == {
        "save-import"}
    # Every core is a part or in one, and brings RetroArch with it.
    cores = {row.split()[1] for row in (ROOT/"tools/system/cores.lock").read_text().splitlines()
             if row.split()[3] == "."}
    # The second GBA emulator has no part of its own: it is in SYSTEM, on every card.
    cores.remove("arq_gba")
    held = {path for row in parts.values() for path in row[3]}
    assert cores and all(f"usr/lib/libretro/{core}_libretro.so" in held for core in cores)
    assert all(p[name]["requires"] == ["retroarch"] for name in p
               if name.startswith("core-") or name in ("arcade", "scummvm"))
    assert plan(full, mixed)["parts"]["ppsspp"] == dict(p["ppsspp"], compression="zstd")
    fail(lambda: plan(full, invalid), "unsupported part compression")

    if shutil.which("mksquashfs") and shutil.which("unsquashfs"):
        tree = shutil.copytree(full, tmp/"staged", symlinks=True)
        # Copytree doesn't preserve hardlinks; set up the finalized fakeroot shape.
        (tree/"usr/lib/koreader/hardlink").unlink()
        (tree/"usr/lib/koreader/hardlink").hardlink_to(tree/"usr/lib/koreader/payload")
        out = tmp/"real-packs"
        writer = runpy.run_path(str(ROOT/"configurator/build-packs.py"))["build_pack"]
        report = tool["split"](tree, out, "v0.1.0-alpha.1-ifixed", writer, parts=mixed)
        assert set(report["archives"]) == set(parts)
        assert report["archives"]["compat32"]["requires"] == ["portmaster-runtime"]
        for part, bundle in p.items():
            readback = tmp/"readback"/part
            readback.parent.mkdir(exist_ok=True)
            archive = out/f"{part}.birdpack"
            stats = subprocess.check_output(["unsquashfs", "-s", archive], text=True)
            assert f"Compression {mixed[part][1]}" in stats.splitlines(), stats
            assert report["parts"][part]["compression"] == mixed[part][1]
            subprocess.run(["unsquashfs", "-quiet", "-no-progress", "-d", readback,
                            archive], check=True)
            assert {x.relative_to(readback).as_posix() for x in readback.rglob("*")
                    if not x.is_dir() or x.is_symlink()} == {
                        path for path in bundle["entries"]
                        if not (full/path).is_dir() or (full/path).is_symlink()
                    } | {"pack.tsv"}
            for path in bundle["entries"]:
                expected, actual = full/path, readback/path
                if expected.is_symlink():
                    assert expected.readlink() == actual.readlink()
                else:
                    assert expected.stat().st_mode == actual.stat().st_mode
                    if expected.is_file():
                        assert filecmp.cmp(expected, actual, shallow=False)
            for path, link in bundle["links"].items():
                assert (tree/path).readlink().as_posix() == link
        books = tmp/"readback/koreader/usr/lib/koreader"
        assert (books/"payload").samefile(books/"hardlink")
        verify = lambda: tool["verify"](full, tree, tmp/"readback", mixed)
        assert verify()["packs"] == len(parts)
        assert tool["verify"](full, tree, tmp/"readback", mixed,
                              release="v0.1.0-alpha.1-ifixed")["packs"] == len(parts)
        fail(lambda: tool["verify"](full, tree, tmp/"readback", mixed, release="v0.1.0-alpha.1-iother"),
             "wrong pack build label")
        header = tmp/"readback/koreader/pack.tsv"
        original_header = header.read_bytes()
        header.write_bytes(original_header.replace(b"id\tkoreader\n", b"id\tppsspp\n", 1))
        fail(verify, "wrong pack identity")
        header.write_bytes(original_header.replace(b"release\tv0.1.0-alpha.1-ifixed\n",
                                                   b"release\tv0.1.0-alpha.1-iother\n", 1))
        fail(verify, "wrong pack build label")
        header.write_bytes(original_header)
        # Header IDs alone do not demonstrate a consistent generated
        # file inventory. The extracted payload is unchanged in these
        # cases; readback must still reject incorrect metadata.
        header_lines = original_header.splitlines(keepends=True)
        header.write_bytes(b"".join(header_lines[:-1]))
        fail(verify, "wrong pack file manifest")
        header.write_bytes(original_header + header_lines[-1])
        fail(verify, "wrong pack file manifest")
        path, size, digest = header_lines[-1].rstrip(b"\n").split(b"\t")
        header.write_bytes(b"".join(header_lines[:-1]) + path + b"\t" + size + b"\t" +
                           (b"0" * len(digest)) + b"\n")
        fail(verify, "wrong pack file manifest")
        header.write_bytes(original_header)
        extra = put(books, "extra")
        fail(verify, "pack file inventory differs")
        extra.unlink()
        old_data = (books/"payload").read_bytes()
        (books/"payload").write_bytes(b"0" * len(old_data))
        fail(verify, "changed file bytes")
        (books/"payload").write_bytes(old_data)
        # Init is compiled for a build split into parts, so only its bytes may
        # differ from the whole tree's. No other file may.
        assert tool["COMPILED_FOR_PARTS"] == ("usr/lib/systemd/systemd",)
        for name in (*tool["COMPILED_FOR_PARTS"], "usr/bin/third"):
            made = [put(root, name) for root in (full, tree)]
            made[1].write_bytes(b"compiled another way")
            if name == "usr/bin/third":
                fail(verify, "changed file bytes")
            else:
                assert verify()["packs"] == len(parts)
                made[1].write_bytes(b"")
                fail(verify, "changed file bytes")
                made[1].write_bytes(b"compiled another way")
                made[1].chmod(made[1].stat().st_mode ^ 0o100)
                fail(verify, "changed file metadata")
            for path in made:
                path.unlink()
        removed = tree/"usr/lib/keep"
        removed.rename(tmp/"saved-base")
        fail(verify, "base file inventory differs")
        (tmp/"saved-base").rename(removed)
        link = tree/"usr/lib/koreader"
        link.unlink()
        link.symlink_to(tmp)
        fail(verify, "wrong canonical mount link")
        print("PASS mixed LZ4/Zstd SquashFS readbacks; empty directory and hardlink preserved")
    else:
        print("skip - real pack readback needs mksquashfs and unsquashfs")

    def failed_writer(*args, **kwargs):
        raise ValueError("build failed")
    fail(lambda: tool["split"](full, tmp/"failed", "v0.1.0-alpha.1-ifixed", failed_writer), "build failed")
    assert (full/"usr/bin/ppsspp").is_file() and not (full/"usr/bin/ppsspp").is_symlink()
    assert not (tmp/"failed").exists()

    cycle = dict(parts, **{"portmaster-runtime": (True, "lz4", ("compat32",), ("usr/config/PortMaster",))})
    fail(lambda: plan(full, cycle), "circular")
    bad = full/"usr/lib/koreader/bad"
    bad.symlink_to("/usr/config/drastic/payload")
    fail(lambda: plan(full), "undeclared part prerequisite")
    bad.unlink()
    bad.symlink_to("../not-in-part")
    fail(lambda: plan(full), "relative link leaves part")
    bad.unlink()
    (full/"usr/bin/ppsspp").unlink()
    fail(lambda: plan(full), "missing or indirect part root")

print("PASS disjoint parts, exact logical file replay, and embedding of each part")
