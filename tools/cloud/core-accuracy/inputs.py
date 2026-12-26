#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Pinned public author diagnostics; never copy these payloads into the repo."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import zipfile

from build import fetch, digest

# The complete source/asset archives and the individual consumed members
# are pinned independently. See README for licenses and author oracles.
LOCK = {
    "dmg-source": ("dmg-acid2.tgz", "https://codeload.github.com/mattcurrie/dmg-acid2/tar.gz/8a98ce731f96dde032ffb22ec36dc985d78fdb18", "58079658c733b4baca30ee06ef480064abdf99711f07db0af8d878a7762266b9", "MIT"),
    "dmg-rom": ("dmg-acid2.gb", "https://github.com/mattcurrie/dmg-acid2/releases/download/v1.0/dmg-acid2.gb", "464e14b7d42e7feea0b7ede42be7071dc88913f75b9ffa444299424b63d1dff1", "MIT"),
    "cgb-source": ("cgb-acid2.tgz", "https://codeload.github.com/mattcurrie/cgb-acid2/tar.gz/04c6ca40cf75b6a93513fe596de4ab797efaff97", "2b49e5023d3a9921e3a49b2631f2744fb51adb38ec3be2830b3d51fecaba05ed", "MIT"),
    "cgb-rom": ("cgb-acid2.gbc", "https://github.com/mattcurrie/cgb-acid2/releases/download/v1.1/cgb-acid2.gbc", "197fb0bcec544f0400527fc707e0a94f55435974986e6986b424ace5de81720e", "MIT"),
    "gba-source": ("gba-tests.tgz", "https://codeload.github.com/jsmolka/gba-tests/tar.gz/a7113b67e63f83a9b321696ddd7042ccfad6c881", "b9373ef18700c48ccab0940ec480517fba47accc86516df5fd43ed9ec6cdf082", "MIT"),
    "nes-source": ("calcwatch-nestests.tgz", "https://codeload.github.com/calcwatch/nestests/tar.gz/8182e4e6583ecb290bea8e7fca474e7f2b3ebefc", "ee1fd7874e40b38fb997d420a9ef723e9c72d1435f4a5f258e63a56bb6c2ed17", "MIT"),
    "nes-roms": ("nestests.zip", "https://github.com/calcwatch/nestests/releases/download/v0.1.2/nestests.zip", "765f060d2fe42d77612ba48260e54f1d4632594dd803fb6a06cfd0201d5bb127", "MIT"),
    "snes-roms": ("snes-tests.zip", "https://github.com/gilyon/snes-tests/releases/download/v1.4/snes-tests.zip", "c3a39e15a9f3789fe143e54dfa035c988204576eafacf97df8ff3546a917c5e9", "MIT"),
    "md-source": ("smd_emu_tests.tgz", "https://codeload.github.com/realmonster/smd_emu_tests/tar.gz/d8af8194bfddb72a3d5d3ad4596399631148485c", "22a19445be96396885271f319184ed98795e997abc0d0cfc9d6c47c069081ccf", "MIT"),
    "asm-source": ("clownassembler.tgz", "https://codeload.github.com/Clownacy/clownassembler/tar.gz/9db921d38f892709f345dc84027c3e300a8e2f27", "ef1a04c90f606ef9b83793118dac576c72dd2fb28b59c9332e7011e3a304f1f4", "AGPL-3.0-or-later"),
}
MEMBERS = {
    "dmg.png": ("dmg-source", "img/reference-dmg.png", "ca966d50895c7efef05838590d148c2cbfd7fba57dab986f25b35b4da71abb57"),
    "cgb.png": ("cgb-source", "img/reference.png", "9ea9c262c5383353e77d715d021a0f7c5ccbe438f88082cb225756e50c4fdf01"),
    "arm.gba": ("gba-source", "arm/arm.gba", "77ee88662552bdc885c1080c0172ff119d54db791bd73b21808cf1ff1fe5b40e"),
    "thumb.gba": ("gba-source", "thumb/thumb.gba", "b5cb2291df4ab314b31c598acd9bff2ccfa0b38efff29daadfe97422ce369b67"),
    "gba-glyphs.asm": ("gba-source", "lib/glyphs.asm", "538beb37f40b1fd56beed9253e0e9eab25444c748adba7440a2093f49e3cbcc9"),
    "mmc5_multiplier_check.nes": ("nes-roms", "mmc5_multiplier_check.nes", "259da6047f16beb84d57bbf7eb4b4244326faa52e4a468e51c25ce6afc431443"),
    "cputest-full.sfc": ("snes-roms", "cputest/cputest-full.sfc", "f61de78d346a68c166d67472a414e5d207368889d37b977d1338f9221ca6400e"),
    "cputest-basic.sfc": ("snes-roms", "cputest/cputest-basic.sfc", "d479bde706b9e16d76c0dfe98e2b2d3f5348f9dcb911e6a36b898f4201fc98bb"),
    "snes-font.bin": ("snes-roms", "cputest/font.bin", "6b1a819ad846775eb0187d5f031155c8232418036c3e970aab1800931b6d69e1"),
    "snes-tests-full.txt": ("snes-roms", "cputest/tests-full.txt", "abbd5b5afdf3a669cf16859bd2e509938e1eff1a1ac4c0deef7217c0ee35f60b"),
    "m68k_opcode_sizes.asm": ("md-source", "m68k_opcode_sizes.asm", "5c7367ad1fbf7439464aba87436c41d837d10fa9ed8f5d32caf99f328d91c7c4"),
}
GB_OPTIONS = {"gambatte_gb_colorization": "disabled",
              "gambatte_gbc_color_correction": "disabled",
              "gambatte_gb_bootloader": "disabled",
              "gambatte_mix_frames": "disabled"}
CASES = [
    dict(id="GB/dmg-acid2", core="gambatte", rom="dmg-acid2.gb", oracle="reference",
         reference="dmg.png", frames=240, options={**GB_OPTIONS, "gambatte_gb_hwmode": "GB"}),
    # Author-provided 4-shade palette control, separate from the untouched
    # disabled-colorization run. The core accepts this through its frontend
    # palette API; no core source or expected reference bytes are changed.
    dict(id="GB/dmg-acid2-reference-palette", core="gambatte", rom="dmg-acid2.gb",
         oracle="reference", reference="dmg.png", frames=240, dmg_palette=True,
         options={**GB_OPTIONS, "gambatte_gb_hwmode": "GB", "gambatte_gb_colorization": "custom"}),
    dict(id="GBC/cgb-acid2", core="gambatte", rom="cgb-acid2.gbc", oracle="reference",
         reference="cgb.png", frames=240, options={**GB_OPTIONS, "gambatte_gb_hwmode": "GBC"}),
    dict(id="GBA/arm", core="mgba", rom="arm.gba", oracle="gba",
         glyphs="gba-glyphs.asm", frames=1200, options={"mgba_use_bios": "OFF"}),
    dict(id="GBA/thumb", core="mgba", rom="thumb.gba", oracle="gba",
         glyphs="gba-glyphs.asm", frames=1200, options={"mgba_use_bios": "OFF"}),
    dict(id="NES/mmc5-multiplier", core="nestopia", rom="mmc5_multiplier_check.nes",
         oracle="nes", frames=3600, options={"nestopia_favored_system": "ntsc"}),
    dict(id="SNES/65c816-full", core="snes9x", rom="cputest-full.sfc", oracle="snes",
         glyphs="snes-font.bin", frames=2400, final=0x649),
    dict(id="SNES/65c816-basic", core="snes9x", rom="cputest-basic.sfc", oracle="snes",
         glyphs="snes-font.bin", frames=2400, final=0x452),
    dict(id="MD/68k-opcode-sizes", core="genesis_plus_gx", rom="m68k_opcode_sizes.bin",
         oracle="md", frames=7200),
]


def member(path, member_name):
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            matches = [i for i in z.infolist() if i.filename == member_name]
            if len(matches) != 1 or matches[0].file_size > 8 << 20:
                raise ValueError("missing/ambiguous/large ZIP member")
            return z.read(matches[0])
    with tarfile.open(path) as t:
        # Match the full relative path inside the single upstream root, not
        # a basename that might select a different payload.
        matches = [m for m in t.getmembers()
                   if m.name.partition("/")[2] == member_name and m.isfile()]
        if len(matches) != 1 or matches[0].size > 8 << 20:
            raise ValueError("missing/ambiguous/large tar member")
        return t.extractfile(matches[0]).read()


def extract_member(path, member_name, sha, dst):
    body = member(path, member_name)
    if hashlib.sha256(body).hexdigest() != sha:
        raise ValueError("test member hash mismatch: " + member_name)
    dst.write_bytes(body)


def unpack_sources(path, dest):
    with tarfile.open(path) as t:
        t.extractall(dest, filter="data")
    roots = list(dest.iterdir())
    if len(roots) != 1 or not roots[0].is_dir():
        raise ValueError("unexpected source archive root")
    return roots[0]


def materialize(cache, out, jobs, enabled):
    out.mkdir(parents=True, exist_ok=False)
    # Per-case acquisition failures never become accuracy passes.
    errors = {}
    acquired = {}
    groups = {"dmg": ("dmg-source", "dmg-rom"), "cgb": ("cgb-source", "cgb-rom"),
              "gba": ("gba-source",), "nes": ("nes-source", "nes-roms"),
              "snes": ("snes-roms",), "md": ("md-source", "asm-source", "asm-common")}
    selected_groups = set(x["id"].split("/", 1)[0].lower() for x in enabled)
    selected_groups = {"dmg" if x == "gb" else "cgb" if x == "gbc" else x for x in selected_groups}
    for group, keys in groups.items():
        if group not in selected_groups:
            continue
        try:
            for key in keys:
                filename, url, sha, _ = LOCK[key]
                acquired[key] = fetch(cache, filename, url, sha)
            for dst, (key, item, sha) in MEMBERS.items():
                if key in keys:
                    extract_member(acquired[key], item, sha, out / dst)
            for key in ("dmg-rom", "cgb-rom"):
                if key in keys:
                    shutil.copyfile(acquired[key], out / LOCK[key][0])
            if group == "md":
                build_md(acquired, out, jobs)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            errors[group] = type(exc).__name__ + ": " + str(exc)[:300]
            print(group, "BLOCKED", exc, flush=True)
    (out / "manifest.json").write_text(json.dumps(
        {"lock": {k: list(LOCK[k]) for k in acquired}, "errors": errors,
         "files": {p.name: digest(p) for p in sorted(out.iterdir()) if p.is_file()}},
        indent=2, sort_keys=True) + "\n")
    return errors


def build_md(acquired, out, jobs):
    # Build only the portable assembler's asm68k frontend. Deliberately skip
    # its unrelated test suite and game-related submodules.
    with tempfile.TemporaryDirectory(prefix="md-assembler-", dir=out) as d:
        work = Path(d)
        src = work / "asm"
        src.mkdir()
        assembler = unpack_sources(acquired["asm-source"], src)
        common_dir = work / "common"
        common_dir.mkdir()
        common = unpack_sources(acquired["asm-common"], common_dir)
        dest = assembler / "source/clowncommon"
        if any(dest.iterdir()):
            raise ValueError("unexpected embedded clowncommon")
        shutil.copytree(common, dest, dirs_exist_ok=True)
        build = work / "build"
        with (out / "assembler.log").open("wb") as log:
            for args in (["cmake", "-S", assembler, "-B", build, "-DCMAKE_BUILD_TYPE=Release"],
                         ["cmake", "--build", build, "--target", "clownassembler_asm68k",
                          "--parallel", str(jobs)]):
                subprocess.run(list(map(str, args)), check=True, stdout=log,
                               stderr=subprocess.STDOUT, timeout=600)
            hashes = []
            # asm68k-compatible CLI treats a leading slash as a DOS option;
            # use basename arguments in its private working directory.
            shutil.copyfile(out / "m68k_opcode_sizes.asm", work / "m68k_opcode_sizes.asm")
            for n in range(2):
                rom = work / f"test-{n}.bin"
                subprocess.run([build / "clownassembler_asm68k", "/p",
                                "m68k_opcode_sizes.asm," + rom.name],
                               check=True, cwd=work, stdout=log, stderr=subprocess.STDOUT, timeout=60)
                hashes.append(digest(rom))
            if len(set(hashes)) != 1 or hashes[0] != MD_ROM_SHA:
                raise RuntimeError("assembled MD test did not match pinned bytes")
            shutil.copyfile(rom, out / "m68k_opcode_sizes.bin")

LOCK["asm-common"] = ("clowncommon.tgz",
    "https://codeload.github.com/Clownacy/clowncommon/tar.gz/d0f100b029a55de05b0ab91d16146354abf08d5b",
    "f735bf1d980665061a1ccaf90081b0a264d5e65d4776d8b4ad2b5e0c451780b7", "ISC")
MD_ROM_SHA = "3ddc62fbb8efba31fe5c38eef304d3d6f1715b55fb50db3085adc8f3141f59fe"
