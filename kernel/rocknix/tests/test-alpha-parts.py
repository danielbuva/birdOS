#!/usr/bin/env python3
"""Host fixture: disjoint ownership, faithful joins and one-line embedding."""
import filecmp
from pathlib import Path
import runpy
import shutil
import tempfile


ROOT = Path(__file__).resolve().parents[3]
tool = runpy.run_path(str(ROOT/"tools/system/alpha-parts.py"))
parts, plan = tool["PARTS"], tool["plan"]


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


with tempfile.TemporaryDirectory() as d:
    tmp = Path(d)
    full = tmp/"SYSTEM"
    for part, (_, _, paths) in parts.items():
        for name in paths:
            directory = name in ("usr/lib/koreader", "usr/share/box86", "usr/share/box64",
                                 "usr/config/PortMaster", "usr/config/ppsspp",
                                 "usr/share/ppsspp-defaults", "usr/config/drastic")
            put(full, name+"/payload" if directory else name, part.encode()).chmod(0o751)
    put(full, "usr/bin/retroarch32")
    put(full, "usr/lib32/libc.so.6")
    put(full, "usr/lib/libretro/fbneo_libretro.info")
    put(full, "usr/lib/python3.13/site.py")
    put(full, "usr/config/ppsspp/assets/lang/en_US.ini")
    (full/"usr/share/ppsspp-defaults/lang").symlink_to("/usr/config/ppsspp/assets/lang")
    (full/"usr/share/box86/alias").symlink_to("payload")

    p = plan(full)["parts"]
    assert len(p) == 6
    assert p["compat32"]["requires"] == ["portmaster-runtime"]
    leaves = [name for bundle in p.values() for name in bundle["entries"]]
    assert len(leaves) == len(set(leaves))
    assert not set(leaves) & {"usr/bin/retroarch32", "usr/lib32/libc.so.6",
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

    for part, (_, requires, paths) in parts.items():
        selected = dict(parts, **{part: (False, requires, paths)})
        embedded = plan(full, selected)["parts"]
        assert not embedded[part]["links"] and not embedded[part]["packed"]
        assert all(part not in row["requires"] for row in embedded.values())
        assert sum(row["packed"] for row in embedded.values()) == 5

    cycle = dict(parts, **{"portmaster-runtime": (True, ("compat32",), ("usr/config/PortMaster",))})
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

print("PASS six disjoint parts, exact logical file replay, and embedding of each part")
