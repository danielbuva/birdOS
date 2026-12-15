"""Compile a reviewed source selection. Read-only evidence, not release authorization."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
import runpy
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT/"kernel/rocknix/provision"))
import admission
import components
import languages
import selection
import split

HEX = re.compile(r"[0-9a-f]{64}")
TOKEN = re.compile(r"[a-zA-Z0-9_+][a-zA-Z0-9_.+-]*")
ABI64 = "ELF64 little-endian AArch64"
ABI32 = "ELF32 little-endian ARM hard-float"
CORE_PATH = "usr/lib/libretro"
MPV = "usr/bin/mpv"
MPV_INPUTS = {"mpv.tgz", "placebo.tgz", "glad.tgz", "luajit.tgz", "vulkan-headers.tgz"}
CORE_INPUTS = {"patches.tgz", "info.tgz", "source.tgz"}
ASSETS = {"assets.tgz", "overlays.tgz", "joypads.tgz", "controllers.tgz", "hiscore.dat"}
FIRMWARE = {"rtl8761b_config.bin", "rtl8821cs_fw.bin", "rtw8821c_fw.bin"}
FIRMWARE_TERMS = "LICENCE.rtlwifi_firmware.txt"
OPAQUE = {"drastic.tar.gz", "koreader.zip", "compat.tar.gz", "PortMaster.zip"}
MSX_BIOS_EVIDENCE = {
    "source": ("https://github.com/libretro/fmsx-libretro/blob/"
               "fbe4dfc4c3e3f7eb27089def3d663a905b181845/README.md#bios"),
    "purpose": "separate owner content, never a system image or pack input",
    "birdOS_runner_preflight": {
        "required": ["MSX.ROM", "MSX2.ROM", "MSX2EXT.ROM", "MSX2P.ROM", "MSX2PEXT.ROM", "KANJI.ROM"],
        "directory": "bios",
        "fallback": "bios/Machines/Shared Roms/<stem>.rom",
    },
    "boot_rom_sets_by_model": {"MSX1": ["MSX.ROM"], "MSX2": ["MSX2.ROM", "MSX2EXT.ROM"],
                               "MSX2+": ["MSX2P.ROM", "MSX2PEXT.ROM"]},
    "disk_content_additionally_needs": ["DISK.ROM"],
}
PUBLIC_LOCKS = ("sources", "boot.sources", "providers.sources", "reader.sources", "armhf.sources")


def require(ok, why):
    if not ok:
        raise ValueError(why)


def stable(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def records(path):
    return [line.split() for line in path.read_text().splitlines()
            if line.strip() and not line.lstrip().startswith("#")]


def token_path(value):
    return all(TOKEN.fullmatch(p) for p in value.split("/"))


def describe_archive(name, digest_, url, schema):
    require(token_path(name) and HEX.fullmatch(digest_) and url.startswith("https://"),
            "review locked source coordinates")
    leaf = name.split("/")[-1]
    kind = ("vendor-firmware" if leaf in FIRMWARE else "license-record" if leaf == FIRMWARE_TERMS else
            "mixed-or-prebuilt" if leaf in OPAQUE else "asset-or-data" if leaf in ASSETS | {"cheat.db"} else
            "source-archive")
    return dict(file=name, sha256=digest_, origin=url, lock=schema, kind=kind)


def locks():
    by_file = {}
    groups = {}
    for source in PUBLIC_LOCKS:
        prefix = "boot/" if source == "boot.sources" else (
            "providers/" if source in {"providers.sources", "reader.sources"} else "")
        group = groups[source] = set()
        for digest_, filename, url in records(HERE/source):
            name = prefix+filename
            require(name not in group, "duplicate source lock")
            row = describe_archive(name, digest_, url, source)
            prior = by_file.get(name)
            require(prior is None or (prior["sha256"], prior["origin"]) == (digest_, url),
                    "conflicting source archive coordinates")
            if prior is None:
                by_file[name] = row
            group.add(name)
    cores = {}
    for digest_, owner, package, slot, upstream, rev in records(HERE/"cores.lock"):
        require(re.fullmatch(r"[a-z0-9_]+", owner) and TOKEN.fullmatch(package)
                and (slot == "." or token_path(slot)) and token_path(upstream)
                and len(upstream.split("/")) == 2 and re.fullmatch(r"[0-9a-f]{40}", rev),
                "review core archive lock")
        suffix = "" if slot == "." else "-"+slot.rsplit("/", 1)[-1]
        name = f"core/{owner}{suffix}.tgz"
        require(name not in by_file, "duplicate core archive path")
        row = describe_archive(name, digest_, f"https://codeload.github.com/{upstream}/tar.gz/{rev}", "cores.lock")
        by_file[name] = dict(row, recipe_package=package, checkout=slot, revision=rev)
        cores.setdefault(owner, {})[slot] = name
    require(all("." in group for group in cores.values()), "missing core root input")
    return by_file, groups, cores


def provider_outputs(owner):
    if owner == "mpv":
        return [dict(path=MPV, role="player", abi=ABI64)]
    stem = f"{CORE_PATH}/{owner}_libretro"
    return [dict(path=stem+".so", role="libretro-core", abi=ABI64, api=1),
            dict(path=stem+".info", role="libretro-metadata")]


def route_facts(options, table, pack_for):
    routes = []
    selectors = set()
    for key in options:
        row = table[key]
        selector, pack, path = components.provider_route(row)
        require(selector not in selectors and pack_for.get(path) == pack,
                "review selected route and provider leaf")
        selectors.add(selector)
        routes.append(dict(choice=key, selector=selector, provider=pack, entry=path,
                           catalog_declared_bios=list(row["bios"]),
                           explicit_requirements=list(row["requires"])))
    return routes


def language_facts(plan):
    profile, spec = plan["profile"], plan["languages"]
    if profile == "packs":
        return dict(request=spec, selectable=False, providers_packaged=False,
                    preferences="not read or changed")
    reader, psp = languages.selection(spec) or languages.selection(",".join(languages.CATALOGS))
    stored = reader - {"C"}
    menu = reader - languages.HIDDEN_READER
    if spec == "all":
        stored |= languages.LEGACY_READER
        menu.add("vi_VN")
    if "vi" in reader:
        stored.add("vi_VN")
    return dict(request=spec, selectable=True, providers_packaged=True,
                preferences="not read or changed; unavailable resources fall back rather than erase settings",
                reader=dict(fallback="C", catalog_ids=sorted(stored), menu_ids=sorted(menu),
                            saved_aliases={"vi_VN": "vi"} if "vi" in reader else {}),
                ppsspp=dict(fallback="en_US", ini_ids=sorted(psp)))


def optional_facts(profile):
    if profile == "packs":
        return []
    output = [
        dict(id="ppsspp", abi=ABI64, entry="usr/bin/ppsspp",
             resources=["usr/config/ppsspp/assets", "usr/share/ppsspp-defaults"]),
        dict(id="openbor", abi=ABI64, entry="usr/bin/OpenBOR", resources=["usr/config/openbor"]),
        dict(id="koreader", abi=ABI64, entry="usr/lib/koreader/luajit",
             resources=["usr/lib/koreader/l10n"]),
    ]
    if profile in {"full", "multilib"}:
        output += [dict(id="drastic", abi=ABI64, entry="usr/config/drastic/drastic",
                        distribution="closed binary; private"),
                   dict(id="ports", distribution="upstream release, prebuilt compatibility imports; private"),
                   dict(id="box64", abi=ABI64, entry="usr/bin/box64", guest_abi="x86_64")]
    if profile == "multilib":
        output += [dict(id="box86", abi=ABI32, entry="usr/bin/box86", guest_abi="i386"),
                   dict(id="retroarch32", abi=ABI32, entry="usr/bin/retroarch32"),
                   *({"id": name, "abi": ABI32, "entry": f"{CORE_PATH}/{name}_libretro.so",
                      "metadata": f"{CORE_PATH}/{name}_libretro.info"} for name in
                     ("gpsp", "desmume", "pcsx_rearmed32"))]
    return output


def compile_plan(plan):
    selection.validate(plan)
    sources, groups, cores = locks()
    catalog = json.loads(components.CATALOG.read_bytes())
    table = {row["id"]: row for row in catalog["options"]}
    graph = split.providers()
    source_graph = admission.graph(graph)
    all_core_packs = {"core-"+k.replace("_", "-"): k for k in cores}
    require(len(all_core_packs) == len(cores) and
            graph == {row["path"]: key for key, val in {**all_core_packs, "mpv": "mpv"}.items()
                      for row in provider_outputs(val)}, "provider inventory does not match source locks")

    profile = plan["profile"]
    chosen, required = components.resolve(plan["options"])
    require(chosen == plan["options"], "incomplete explicit choices")
    routes = route_facts(chosen, table, graph)
    pack_mode = profile == "packs"
    used = required if pack_mode else sorted({*all_core_packs, "mpv"})
    providers = []
    requested_core_sources = set()
    for key in used:
        owner = "mpv" if key == "mpv" else all_core_packs[key]
        archive_names = MPV_INPUTS if key == "mpv" else CORE_INPUTS | set(cores[owner].values())
        requested_core_sources.update(archive_names)
        providers.append(dict(id=key, build=owner, sources=sorted(archive_names),
                              outputs=provider_outputs(owner), selected_by=sorted(
                                  row["choice"] for row in routes if row["provider"] == key),
                              common_resources=(["usr/config/mpv/input.conf", "usr/lib/libplacebo.so.*",
                                                 "usr/lib/libluajit-5.1.so.*"] if key == "mpv" else
                                                ["usr/bin/retroarch", "usr/config/retroarch"])))
    common = groups["sources"] | groups["boot.sources"]
    fixed_source = set()
    if not pack_mode:
        fixed_source |= groups["reader.sources"]
        if profile == "native":
            fixed_source |= {f for f in groups["providers.sources"] if f.rsplit("/",1)[-1] in
                             {"ppsspp.tgz","openbor.tgz","oga.tgz","cheat.db"}
                             or f.startswith("providers/psp-")}
        else:
            fixed_source |= groups["providers.sources"]
        if profile == "multilib":
            fixed_source |= groups["armhf.sources"] | set(cores["pcsx_rearmed"].values())
    locked = common | requested_core_sources | fixed_source
    stocked_sources = common | {item for rows in cores.values() for item in rows.values()} | fixed_source
    require(locked <= sources.keys() and stocked_sources <= sources.keys(), "incomplete reviewed source lock")
    selected_owners = sorted(v["build"] for v in providers if v["id"] != "mpv")
    # The existing compose stage still reads all 35 pairs before splitting.
    # Do not execute a subset via a global or silently change fixed coverage.
    return dict(
        schema="bird-release-inputs-v1", plan=plan, selection_sha256=selection.digest(plan),
        graph_inputs_sha256=admission.fingerprint({
            "source_graph": source_graph,
            "recipe": {n: digest(HERE/n) for n in (
                "boot.sources", "armhf.sources", "armhf.sh", "armhf_defconfig", "armhf.mk",
                "assets.sh", "build.sh", "compose.sh", "providers.sh", "port-libs.sh", "ports.sha256",
                "packs.py", "release_inputs.py")},
            "routing": {n: digest(components.HERE/n) for n in (
                "components.py", "selection.py", "split.py", "pack-mount.sh")},
            "stock_routes": digest(ROOT/"kernel/rocknix/stock-root/run-content.sh"),
            "elf_reader": digest(HERE.parent/"a53/layout.py"),
        }),
        providers=providers, routes=routes, languages=language_facts(plan), optional_outputs=optional_facts(profile),
        external_inputs={"catalog_declared_bios":sorted({z for row in routes for z in row["catalog_declared_bios"]}),
                         "additional_bios_evidence":{"sys-msx":MSX_BIOS_EVIDENCE} if "core-fmsx" in used else {},
                         "bios_policy":"user-provided where required; catalog absence is not BIOS-free proof",
                         "never_from_owner":"ROMs, saves, settings, overlays and custom firmware are not release inputs"},
        top_level_archives=[sources[k] for k in sorted(locked)],
        separate_checks=["compose.sh (Buildroot)", "providers.sh (provider extensions)",
                         "port-libs.sh and ports.sha256 (ports)", "corresponding source and licenses"],
        build_scope=dict(available_locked_cores=len(cores), requested_cores=selected_owners,
                         requested_path="isolated candidate core outputs" if pack_mode else "unchanged fixed build",
                         existing_path="system-packs (all 35 cores)" if pack_mode else "system-"+profile,
                         existing_top_level_names=sorted(stocked_sources),
                         deferred_top_level_names=sorted(stocked_sources-locked),
                         media_recipe_required_by_stock_system=True,
                         selected_media_pack="mpv" in required if pack_mode else None),
        distribution=dict(approval="not-reviewed", can_publish=False,
                          requirements=["match lock and exact output inventories", "complete corresponding source, build instructions and notices",
                                        "asset, font, shader, BIOS and firmware rights review",
                                        "review any closed, prebuilt or mixed-license imported dependency",
                                        "independent device compatibility and existing publication gates"]),
    )


def cache_matches(graph, roots):
    """Verify explicit local caches only. No fetch or cache repair; no symlinks."""
    result = {}
    for record in graph["top_level_archives"]:
        name, expected = record["file"], record["sha256"]
        slots = []
        for root in roots:
            path = Path(root)
            for part in name.split("/"):
                path /= part
                require(not path.is_symlink(), "archive cache has a symlink")
                if not path.exists():
                    break
            else:
                require(path.is_file(), "expected local archive file")
                slots.append(digest(path))
        result[name] = ("mismatch" if any(value != expected for value in slots) else
                        "verified" if slots else "missing")
    return result


def measure_outputs(archive, pack, release, outputs, load_pages):
    """Use the same unpacked leaf verifier as the component assembler."""
    def measure(name, path):
        fact = outputs[name]
        if "abi" not in fact:
            return digest(path)
        blob = path.read_bytes()
        pages = load_pages(blob)
        require(pages["bits"] == 64 and pages["executable_pages"], "expected AArch64 executable code")
        if fact["role"] == "libretro-core":
            symbols = subprocess.check_output(["nm", "-D", "--defined-only", path], text=True)
            exports = {"retro_" + key for key in (
                "api_version", "init", "deinit", "get_system_info", "load_game", "run", "serialize", "unserialize")}
            require(blob[16:18] == b"\x03\x00"
                    and exports <= {line.split()[-1] for line in symbols.splitlines() if line.strip()},
                    "missing libretro exports")
        else:
            require(path.stat().st_mode & 0o111, "player is not executable")
        return pages["sha256"]

    rows, checked = components.read_provider_pack(archive, pack, set(outputs), measure=measure)
    require(rows[:3] == ["birdpack\t1", "id\t"+pack, "release\t"+release],
            "wrong pack release or provider")
    expected = sorted(f"{path}\t{size}\t{sha}" for path, (size, sha) in checked.items())
    require(sorted(rows[3:]) == expected, "provider inventory differs from readback")
    return {name: dict(bytes=int(size), sha256=sha) for name, (size, sha) in checked.items()}


def checked_stage(graph, stage, release):
    """Read an existing private selection and its actual generated route script."""
    plan = graph["plan"]
    options = selection.split_options(plan)
    require(re.fullmatch(r"v6\.23-[A-Za-z0-9-]+", release)
            and stage.is_dir() and not stage.is_symlink()
            and {p.name for p in stage.iterdir()} == {"selection", "route.sh"},
            "expected a staged selection and route.sh")
    local = stage/"selection"
    require(local.is_dir() and not local.is_symlink()
            and {p.name for p in local.iterdir()} == {"components.json", "packs"},
            "unexpected staged selection")
    providers = {fact["id"]: fact for fact in graph["providers"]}
    request = local/"components.json"
    expected_plan = dict(schema=1, release=release, options=options, packs=sorted(providers))
    require(request.is_file() and not request.is_symlink()
            and request.read_bytes() == (json.dumps(expected_plan, sort_keys=True)+"\n").encode(),
            "staged selection differs from requested plan")
    packs = local/"packs"
    expected = {k+".birdpack" for k in providers}
    require(packs.is_dir() and not packs.is_symlink() and {p.name for p in packs.iterdir()} == expected,
            "missing or extra selected packs")
    hashes = {}
    projected = {}
    load_pages = runpy.run_path(str(HERE.parent/"a53/layout.py"))["load_pages"]
    for pack, fact in sorted(providers.items()):
        archive = packs/(pack+".birdpack")
        original = archive.lstat()
        require(stat.S_ISREG(original.st_mode) and original.st_size and original.st_nlink == 1,
                "not an immutable local pack")
        hashes[pack] = digest(archive)
        outputs = {row["path"]: row for row in fact["outputs"]}
        projected[pack] = measure_outputs(archive, pack, release, outputs, load_pages)
        last = archive.lstat()
        require((last.st_dev, last.st_ino, last.st_ctime_ns, last.st_size) ==
                (original.st_dev, original.st_ino, original.st_ctime_ns, original.st_size),
                "archive changed during readback")
    script = stage/"route.sh"
    require(script.is_file() and not script.is_symlink(), "missing staged route.sh")
    actual = script.read_bytes()
    require(actual == components.render(release, options, hashes).encode(),
            "staged route.sh differs from verified selection")
    routes = components.routes(options, hashes).splitlines()
    require(len(routes) == len(graph["routes"]), "different rendered route table")
    return dict(release=release, pack_sha256=hashes, outputs=projected, route_table=routes,
                route_script_sha256=hashlib.sha256(actual).hexdigest(),
                validation="local pair, ELF segments/exports and route.sh; not execution, compatibility or trust")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan", type=Path)
    p.add_argument("--check-inputs", action="append", default=[], type=Path,
                   help="check top-level locks only; repeat for other trusted caches")
    p.add_argument("--stage", type=Path, help="trusted local select-packs output with route.sh and selection/ (split only)")
    p.add_argument("--release", help="independently requested matching staged release ID")
    args = p.parse_args()
    if bool(args.stage) != bool(args.release):
        p.error("--stage and --release must be used together")
    try:
        graph = compile_plan(selection.read(args.plan))
        if args.check_inputs:
            roots = [path.resolve(strict=True) for path in args.check_inputs]
            require(all(p.is_dir() for p in roots), "expected cache directories")
            graph["distribution"]["local_top_level_archives"] = cache_matches(graph, roots)
        if args.stage:
            graph["stage_readback"] = checked_stage(graph, args.stage, args.release)
        print(json.dumps(graph, sort_keys=True, indent=2))
        checks = graph["distribution"].get("local_top_level_archives", {})
        return 2 if any(s != "verified" for s in checks.values()) else 0
    except (OSError, ValueError, KeyError, AttributeError, subprocess.CalledProcessError) as err:
        p.exit(2, f"release-inputs: {err}\n")


if __name__ == "__main__":
    raise SystemExit(main())
