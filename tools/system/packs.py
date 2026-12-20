"""Generate lab packs from the source staging tree before root compression."""
import argparse
import json
import os
import re
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / "kernel/rocknix/provision"))
import components
import selection
import split


def build(root, output, release):
    files = split.providers()
    writer = runpy.run_path(str(PROJECT / "configurator/build-packs.py"))["build_pack"]
    output.mkdir()
    records = {}
    for pack in sorted(set(files.values())):
        paths = sorted(p for p, owner in files.items() if owner == pack)
        for path in paths:
            if (root / path).is_symlink() or not (root / path).is_file():
                raise ValueError(f"missing source leaf {path}")
        records[pack] = writer(pack, paths, root, {}, release, output, "mksquashfs")
        for path in paths:
            payload = subprocess.check_output(["unsquashfs", "-cat", output / (pack + ".birdpack"), path])
            leaf = root / path
            if payload != leaf.read_bytes():
                raise ValueError(f"damaged pack leaf {path}")
            leaf.unlink()
            leaf.symlink_to(f"/run/bird/packs/{pack}/{path}")
    (output / "packs-manifest.json").write_text(json.dumps(
        dict(schema=1, release=release, packs=records), sort_keys=True) + "\n")
    print(f"Checked {len(records)} packs and {len(files)} provider links")


def select(source, dest, release, options):
    if dest.exists() or dest.is_symlink():
        raise ValueError("use a new selection directory")
    # Publish the whole selection, not an empty destination that blocks retry.
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp) / "result"
        stage.mkdir()
        core_facts = {}
        plan, hashes = components.assemble(source, stage / "selection", release, options,
                                           with_hashes=True, core_facts=core_facts)
        # Bind to the verified copies, not a second read of a replaceable manifest.
        route = components.render(release, plan["options"], hashes)
        (stage / "route.sh").write_text(route)
        native = components.render_native(release, plan["options"], hashes, core_facts)
        (stage / "core-routes.tsv").write_bytes(native.encode("ascii"))
        subprocess.run(["bash", "-n", stage / "route.sh"], check=True)
        stage.rename(dest)


def stage_selected(plan_path, roots, dest, release):
    """Pack only selected existing AArch64 core outputs, never mutate a build root."""
    import release_inputs
    graph = release_inputs.compile_plan(selection.read(plan_path))
    options = selection.split_options(graph["plan"])
    if (not re.fullmatch(r"v6\.23-[A-Za-z0-9-]+", release) or len(release) >= 64
            or any(not p["id"].startswith("core-") for p in graph["providers"])):
        raise ValueError("expected a private core-only split selection and release")
    if dest.exists() or dest.is_symlink():
        raise ValueError("use a new selection directory")
    writer = runpy.run_path(str(PROJECT/"configurator/build-packs.py"))["build_pack"]
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        source = Path(tmp)
        records = {}
        for provider in graph["providers"]:
            pack = provider["id"]
            root = roots/pack
            paths = sorted(row["path"] for row in provider["outputs"])
            for path in paths:
                leaf = root/path
                if leaf.resolve() != roots.resolve()/pack/path or not leaf.is_file():
                    raise ValueError(f"missing or indirect core leaf {leaf}")
            records[pack] = writer(pack, paths, root, {}, release, source, "mksquashfs")
        (source/"packs-manifest.json").write_text(json.dumps(
            dict(schema=1, release=release, packs=records), sort_keys=True)+"\n")
        stage = source/"stage"
        select(source, stage, release, options)
        release_inputs.checked_stage(graph, stage, release)
        stage.rename(dest)


def from_plan(argv):
    parser = argparse.ArgumentParser(description="Check or compose one chooser plan in the private builder")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check-selection", action="store_true")
    mode.add_argument("--compose-selection", action="store_true")
    parser.add_argument("plan", type=Path)
    parser.add_argument("name", nargs="?")
    args = parser.parse_args(argv)
    plan = selection.read(args.plan)
    languages = plan["languages"]
    if args.check_selection:
        if args.name is not None:
            parser.error("check-selection needs only the plan")
        _, packs = components.resolve(plan["options"])
        print(json.dumps(dict(plan=plan, sha256=selection.digest(plan), packs=packs), sort_keys=True))
        return
    if os.environ.get("BIRD_LANGUAGES", languages) != languages:
        parser.error("conflicting BIRD_LANGUAGES and saved selection")
    if plan["profile"] == "packs":
        if not args.name or not re.fullmatch("[a-z][a-z0-9-]{0,31}", args.name):
            parser.error("supply a new selection name for the split profile")
        command = ["select-packs", args.name, *plan["options"]]
    else:
        if args.name is not None:
            parser.error("fixed profiles do not take a selection name")
        import languages as recipe
        recipe.selection(languages)
        command = ["system-" + plan["profile"]]
    # Consume a validated snapshot. No second read, shell interpolation, or
    # user-supplied argument can replace the subcommand or choose a mount.
    subprocess.run([PROJECT / "tools/system/build.sh", *command], check=True,
                   env=dict(os.environ, BIRD_LANGUAGES=languages))


if __name__ == "__main__":
    profile = Path("/work/console-packs")
    release = "v6.23-source"
    if sys.argv[1:2] == ["--stage-selected-cores"]:
        stage_selected(*map(Path, sys.argv[2:5]), sys.argv[5])
    elif sys.argv[1:2] in (["--check-selection"], ["--compose-selection"]):
        from_plan(sys.argv[1:])
    elif len(sys.argv) == 1:
        build(Path.cwd(), profile / "packs", release)
        select(profile / "packs", profile / "lab", release, ["sys-gb", "music"])
    else:
        if not re.fullmatch("[a-z][a-z0-9-]{0,31}", sys.argv[1]):
            raise ValueError("expected a new local selection name")
        select(profile / "packs", profile / sys.argv[1], release, sys.argv[2:])
