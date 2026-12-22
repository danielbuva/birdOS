#!/usr/bin/env python3
"""Read-only inventory of the independent console-multilib gaming recipe."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile

import release_inputs as inputs

CORE = "tools/system/cores.sh"
CONSOLE = "tools/system/console.sh"
APPS = "tools/system/apps.sh"
PROVIDERS = "tools/system/providers.sh"
INSTALL = "tools/system/install-providers.sh"
ARMHF = "tools/system/armhf.sh"
RUN = "kernel/rocknix/stock-root/run-content.sh"
ABI64 = inputs.ABI64
ABI32 = inputs.ABI32
DIRECT = "RetroArch / direct KMS"
KIOSK = "bird-kiosk / client backend"
SOUND = "PipeWire service / device output"


def metadata_name(core):
    if core.startswith("beetle_"):
        return "mednafen_" + core.removeprefix("beetle_")
    return {"flycast2021": "flycast"}.get(core, core)


def licenses(archive, expected, cores):
    if inputs.digest(archive) != expected:
        raise ValueError("core-info archive does not match tools/system/sources")
    wanted = {metadata_name(core) + "_libretro.info" for core in cores - {"fake08"}}
    result = {}
    with tarfile.open(archive, "r:gz") as info:
        for member in info:
            name = Path(member.name).name
            if name not in wanted:
                continue
            if name in result or not member.isfile() or member.size > 65536:
                raise ValueError(f"unexpected metadata member {member.name}")
            with info.extractfile(member) as stream:
                match = re.search(r'^license\s*=\s*"([^"]+)"', stream.read().decode(),
                                  re.MULTILINE)
            if not match:
                raise ValueError(f"missing license field in {member.name}")
            result[name] = {"label": match[1], "basis": "pinned core-info hint",
                            "file": member.name}
    if result.keys() != wanted:
        raise ValueError(f"missing core-info: {', '.join(sorted(wanted - result.keys()))}")
    return result


def elf(path, readelf):
    # Never invoke ldd or run a target binary. Use the host's static reader.
    report = subprocess.run([readelf, "-h", "-dW", str(path)], check=True,
                            capture_output=True, text=True,
                            env={**os.environ, "LC_ALL": "C"}).stdout
    fields = dict(re.findall(r"^\s*(Class|Data|Machine|Flags):\s*(.+)$",
                             report, re.MULTILINE))
    abi = None
    if "little endian" in fields.get("Data", ""):
        if (fields.get("Class"), fields.get("Machine")) == ("ELF64", "AArch64"):
            abi = ABI64
        elif ((fields.get("Class"), fields.get("Machine")) == ("ELF32", "ARM")
              and "hard-float ABI" in fields.get("Flags", "")):
            abi = ABI32
    return {"abi": abi, "elf_class": fields["Class"], "machine": fields["Machine"],
            "needed": sorted(set(re.findall(r"\(NEEDED\).*\[([^\]]+)\]", report)))}


def observe(row, root, readelf):
    if root is None or row["abi"] is None:
        return None
    path = (root / row["entry"]).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"{row['entry']}: outside the extracted SYSTEM")
    if not path.is_file():
        return {"status": "missing from supplied SYSTEM"}
    evidence = elf(path, readelf)
    if evidence["abi"] != row["abi"]:
        raise ValueError(f"{row['entry']}: {evidence['machine']} / {evidence['elf_class']}"
                         f" does not match recipe ABI {row['abi']}")
    return {"status": "observed", **evidence}


def inventory(info, system=None, build=None, readelf="readelf"):
    by_file, groups, cores = inputs.locks()
    arm = {name.removesuffix(".tgz") for name in groups["armhf.sources"]
           if name != "box86.tgz"}
    meta = licenses(info, by_file["info.tgz"]["sha256"], set(cores) | arm)
    rows = []

    def add(id_, kind, abi, entry, source, license_, video, audio, execution, *recipe):
        rows.append(dict(id=id_, kind=kind, abi=abi, entry=entry, source=source,
                         license=license_, presentation=video, audio=audio,
                         execution=execution, recipe=recipe))

    for abi, owners in ((ABI64, set(cores)), (ABI32, arm | {"pcsx_rearmed"})):
        for core in sorted(owners):
            name = "pcsx_rearmed32" if core == "pcsx_rearmed" and abi == ABI32 else core
            source = ({"root": by_file[cores[core]["."]],
                       "subprojects": [by_file[cores[core][p]]
                                       for p in sorted(cores[core]) if p != "."]}
                      if core in cores else {"root": by_file[core + ".tgz"]})
            if core == "fake08":
                license_ = {"label": "MIT", "basis": "pinned in-tree metadata hint",
                            "file": "platform/libretro/fake08_libretro.info"}
            else:
                license_ = meta[metadata_name(core) + "_libretro.info"]
            execution, proof = {
                "mgba": ("CMake libretro target; DISABLE_THREADING, no worker threads", "CMakeLists.txt#L1112"),
                "flycast2021": ("ARM64 dynarec; GLES forced; OpenMP disabled",
                                "flycast2021-lr/patches/aarch64/000-platform.patch"),
                "mupen64plus_next": ("AArch64 dynarec; H700 GLES3",
                                     "mupen64plus-nx-lr/patches/000-platform.patch"),
                "gpsp": ("armhf dynarec and mmap JIT cache", "gpsp-lr/patches/000-platform.patch"),
                "pcsx_rearmed": ("ari64 dynarec, NEON GPU; synchronous threaded-render option",
                                 f"pcsx_rearmed-lr/patches/{'arm' if abi == ABI32 else 'aarch64'}/"),
                "yabasanshiro": ("rockpro64 path enables ARM dynarec and forces GLES",
                                 "yabause/src/libretro/Makefile#L151-L163"),
                "vecx": ("GPU and GLES enabled", None),
                "tic80": ("libretro-only runtime; no SDL player", None),
            }.get(core, ("core-specific worker/JIT state not established", None))
            add(name, "libretro core", abi, f"usr/lib/libretro/{name}_libretro.so",
                source, license_, DIRECT, SOUND + " via RetroArch", execution,
                CORE, CONSOLE, APPS)
            if proof:
                vendor = (
                    "https://github.com/ROCKNIX/distribution/"
                    + ("tree/" if proof.endswith("/") else "blob/")
                    + by_file["patches.tgz"]["origin"].rsplit("/", 1)[1]
                    + "/projects/ROCKNIX/packages/emulators/libretro/"
                )
                upstream = source["root"]["origin"].replace("codeload.github.com", "github.com")
                base, rev = upstream.split("/tar.gz/")
                rows[-1]["execution_source"] = vendor + proof if "-lr/" in proof else (
                    f"{base}/blob/{rev}/{proof}")


    # Exact standalone paths come from the staging scripts, not SDK LIBS.
    for id_, kind, abi, entry, lock, label, file, exec_, recipe in (
        ("retroarch", "frontend", ABI64, "usr/bin/retroarch", "source.tgz",
         "GPLv3 (upstream COPYING)", "COPYING", "KMS and PipeWire built; video threading conditional", APPS),
        ("retroarch32", "frontend", ABI32, "usr/bin/retroarch32", "source.tgz",
         "GPLv3 (upstream COPYING)", "COPYING", "KMS and PipeWire built; video threading conditional", ARMHF),
        ("ppsspp", "standalone emulator", ABI64, "usr/bin/ppsspp", "providers/ppsspp.tgz",
         "GPLv2 + bundled notices", "LICENSE.TXT", "PPSSPPSDL target; patched OpenGL launch", INSTALL),
        ("openbor", "standalone engine", ABI64, "usr/bin/OpenBOR", "providers/openbor.tgz",
         "OpenBOR license", "LICENSE", "native engine; worker model not audited", INSTALL),
        ("drastic", "staged emulator", ABI64, "usr/config/drastic/drastic", "providers/drastic.tar.gz",
         "proprietary; needs-owner-review", None, "opaque binary with birdOS SDL shim", INSTALL),
        ("box64", "translator", ABI64, "usr/bin/box64", "providers/box64.tgz",
         "MIT", "LICENSE", "ARM_DYNAREC=ON; x86-64 guest", PROVIDERS),
        ("box86", "translator", ABI32, "usr/bin/box86", "box86.tgz",
         "MIT", "LICENSE", "ARM_DYNAREC=ON; i386 guest", ARMHF),
        ("portmaster", "manager, not a game", None, "usr/config/PortMaster/release/PortMaster.zip",
         "providers/PortMaster.zip", "mixed; needs-owner-review", None,
         "pinned manager and helpers; user ports are separate", INSTALL),
    ):
        direct = kind == "frontend"
        delegated = kind in {"translator", "manager, not a game"}
        add(id_, kind, abi, entry, {"root": by_file[lock]},
            {"label": label, "basis": "upstream source terms" if file else "needs-owner-review",
             "file": file}, DIRECT if direct else "guest-dependent" if delegated else KIOSK,
            "guest-dependent" if delegated else SOUND, exec_, recipe, RUN)

    # These are routes, not claims that an engine or title ships in SYSTEM.
    for id_ in ("gmloader/gmloadernext", "Godot", "LÖVE", "Ren’Py/Pyxel",
                "Mono/FNA/MonoGame", "Java", "native source ports"):
        add(id_, "external PortMaster content", None, None, None,
            {"label": "per port; not pinned here"}, KIOSK, "client-dependent",
            "not built or staged as a game by this recipe", INSTALL, RUN)

    counts = Counter()
    core_outputs = sum(row["kind"] == "libretro core" for row in rows)
    for row in rows:
        row["elf"] = observe(row, system, readelf)
        if row["elf"] and row["elf"]["status"] == "observed":
            counts.update(row["elf"]["needed"])
    return {"profile": "console-multilib", "build_identity": build,
            "core_info": by_file["info.tgz"], "rows": rows, "core_outputs": core_outputs,
            "direct_library_counts": dict(sorted(counts.items(), key=lambda v: (-v[1], v[0])))}


def render(doc):
    def cell(value):
        return str(value).replace("|", "\\|").replace("\n", " ")

    out = [
        "# Gaming inventory", "",
        "**Source / analysis.** Generated by `tools/system/gaming-inventory.py` for",
        "the independent `console-multilib` recipe. Not installed-state evidence.", "",
        "License hints are not legal clearance or a subproject audit. The JSON includes",
        "the complete archive digests, source coordinates, metadata paths and source subprojects.", "",
        "Regenerate from the pinned `info.tgz` in `tools/system/sources`:", "",
        "```sh", "python3 -B tools/system/gaming-inventory.py --core-info /path/to/info.tgz --markdown",
        "```", "",
        "For measured linkage, run with `--system /path/to/extracted/SYSTEM --build-id ID`",
        "using GNU readelf and the canonical build identity. A wrong ABI is an error.",
        "A missing entry is reported, not counted as an ELF with zero dependencies.", "",
        "`DT_NEEDED` reports direct ELF edges only. It misses plugins loaded later, static",
        "code, the core-to-frontend interface and the translated guest's libraries.",
        "Counts are by executable/core output (32-bit and 64-bit outputs count separately).", "",
        "| Provider | ABI | Locked source | License or hint | Presentation / audio | Source execution fact | DT_NEEDED | Recipe |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in doc["rows"]:
        src = r["source"]["root"] if r["source"] else None
        pin = (f"[{src['file']}]({src['origin']}) `{src['sha256'][:12]}`" if src else "external")
        dep = r["elf"]
        needed = (", ".join(f"`{n}`" for n in dep["needed"]) or "none") if (
            dep and dep["status"] == "observed") else dep["status"] if dep else (
            "not applicable" if not r["abi"] else "not measured")
        abi = {ABI64: "arm64", ABI32: "armhf"}.get(r["abi"], "varies / n/a")
        vals = (r["id"], abi, pin, r["license"]["label"], r["presentation"] + " / " + r["audio"],
                r["execution"] + (f" ([source]({r['execution_source']}))"
                                   if "execution_source" in r else ""), needed,
                ", ".join(f"[{Path(p).name}](../{p})" for p in r["recipe"]))
        out.append("| " + " | ".join(map(cell, vals)) + " |")
    out += ["", "## Shared work", ""]
    if doc["build_identity"]:
        out += [f"Build: `{cell(doc['build_identity'])}`.", "",
                "| Direct library | Observed rows |", "| --- | ---: |"]
        for name, count in doc["direct_library_counts"].items():
            out.append(f"| `{cell(name)}` | {count} |")
    else:
        out += [
            "No canonical SYSTEM ELF readback was available for this checked-in table.",
            f"From the recipe, {doc['core_outputs']} core outputs share the two RetroArch builds and the",
            "direct KMS route. Kiosk games share compositor-side wlroots/Wayland and",
            "the standalone SDL clients are candidate shared work. Both routes meet at",
            "PipeWire; client libraries can differ. This is a source ranking by path",
            "coverage, not a ranking of observed library imports or cost.",
            "The canonical SYSTEM scan is required before choosing a library by usage count.",
        ]
    return "\n".join(out) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--core-info", required=True, type=Path)
    parser.add_argument("--system", type=Path, help="path to an extracted canonical SYSTEM")
    parser.add_argument("--build-id", help="identity of the supplied SYSTEM, recorded verbatim")
    parser.add_argument("--readelf", default="readelf", help="GNU readelf executable")
    parser.add_argument("--markdown", action="store_true", help="emit Markdown instead of JSON")
    args = parser.parse_args()
    if bool(args.system) != bool(args.build_id):
        parser.error("--system and --build-id must be supplied together")
    if args.system and not args.system.is_dir():
        parser.error("--system must be an extracted directory")
    try:
        data = inventory(args.core_info, args.system.resolve() if args.system else None,
                         args.build_id, args.readelf)
    except (ValueError, OSError, tarfile.TarError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"gaming-inventory: {exc}\n")
    if args.markdown:
        print(render(data), end="")
    else:
        print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
