#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Collect the license texts and credits an image carries, as plain text files
in one folder, one file for each part. The image build runs it (console.sh) and
Manage > System > Information > Licenses reads the folder.

Notices come from the locked archives themselves and from the folders the build
stages made (Buildroot's legal-info among them). A locked input without any
notice, unless listed here with the reason, is named in "01 MISSING.txt" and on
stderr; --strict stops instead. release.sh refuses a release build then.
"""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import zipfile
import io

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import locked

NOTICE = re.compile(r"(?i)^(un)?(copying|licen[cs]e|notice|copyright)s?([._-].*)?$")
CODE = (".c", ".h", ".cpp", ".py", ".js", ".sh", ".go", ".java", ".lua", ".cmake", ".in", ".m4",
        ".png", ".svg", ".gif", ".wav", ".ogg", ".json", ".xml", ".cfg", ".pdf", ".rtf", ".html")
# How deep below the archive's top folder a notice is looked for.
DEPTH = 4
# Archives whose notice has another name, or sits in a source file.
ALSO = {
    "providers/psp-aemu_postoffice.tgz": r"gpl-3\.0\.txt$",
    "providers/psp-debugger.tgz": r"^static/js/main\..*LICENSE\.txt$",
    "providers/psp-lua.tgz": r"^lua\.h$",
    "providers/reader-leptonica.tar": r"^leptonica-license\.txt$",
    "providers/reader-libk2pdfopt.tar": r"^gpl\.txt$",
    "core/fake08-z8lua.tgz": r"^lua\.h$",
    "core/picodrive-libpicofe.tgz": r"^(README|arm/neon_scale_license\.txt)$",
    "core/tic80-lpeg.tgz": r"^lptree\.c$",
    "core/tic80-lua.tgz": r"^lua\.h$",
    "boot/linux.tar.xz": r"^LICENSES/(preferred|exceptions)/",
    # The credits the shipped wallpapers and bitmap fonts ask for.
    "assets.tgz": r"^(rgui/(wallpaper|font)/.*\.txt|fonts/.*(LICENSE|OFL|License).*|sounds/Licence\.txt)$",
}
# Only these members, for archives of which little is used.
ONLY = {
    "patches.tgz": r"^(LICENSE\.md|licenses/GPL-2\.0-only\.txt)$",
    "assets.tgz": r"^(COPYING|" + ALSO["assets.tgz"][2:],
}
# Locked inputs that need no file of their own.
SKIP = {
    "buildroot.tar.xz": "builds the system; its packages bring their own notices",
    "providers/koreader.zip": "not in the image",
}
# Locked inputs that carry no notice. Their license label is shown instead.
NO_NOTICE = {
    "providers/drastic.tar.gz", "providers/compat.tar.gz", "providers/PortMaster.zip", "providers/cheat.db",
    "providers/reader-sqlite.tar", "boot/rtl8761b_config.bin", "boot/rtl8821cs_fw.bin",
    "boot/rtw8821c_fw.bin", "boot/LICENCE.rtlwifi_firmware.txt", "hiscore.dat",
}
NOTES = {
    "providers/drastic.tar.gz": "DraStic is the Nintendo DS emulator by Exophase. It is closed software. "
                                "Exophase has not given birdOS permission to include it.",
    "providers/PortMaster.zip": "PortMaster's own release. Its scripts' notices are under PortMaster-GUI.",
}


def members(path):
    """(name below the archive's top folder, reader) for every file."""
    with open(path, "rb") as stream:
        magic = stream.read(4)
    if magic == b"PK\x03\x04":
        with zipfile.ZipFile(path) as archive:
            names = [n for n in archive.namelist() if not n.endswith("/")]
            tops = {n.split("/", 1)[0] for n in names}
            for name in names:
                inner = name.split("/", 1)[1] if len(tops) == 1 and "/" in name else name
                # A rock wraps its source archive.
                if name.endswith(".tar.gz"):
                    with tarfile.open(fileobj=io.BytesIO(archive.read(name))) as nested:
                        for member in nested:
                            if member.isreg():
                                yield member.name.split("/", 1)[-1], lambda m=member: nested.extractfile(m).read()
                else:
                    yield inner, lambda n=name: archive.read(n)
        return
    source = None
    if magic == b"LZIP":
        source = subprocess.Popen(["xz", "-dc", "--format=lzip", str(path)], stdout=subprocess.PIPE)
    with tarfile.open(path if source is None else None,
                      fileobj=None if source is None else source.stdout, mode="r|*") as archive:
        for member in archive:
            if member.isreg():
                yield member.name.split("/", 1)[-1], lambda m=member: archive.extractfile(m).read()
    if source is not None:
        source.stdout.close()
        if source.wait():
            raise ValueError(f"cannot unpack {path}")


def wanted(key, name):
    if key in ONLY:
        return re.search(ONLY[key], name) is not None
    if key in ALSO and re.search(ALSO[key], name):
        return True
    leaf = name.rsplit("/", 1)[-1]
    return name.count("/") < DEPTH and bool(NOTICE.match(leaf)) and not leaf.lower().endswith(CODE)


def archive_notices(key, path):
    found = [(name, read()) for name, read in members(path) if wanted(key, name)]
    return sorted(found)


class Folder:
    def __init__(self):
        self.parts = {}

    def add(self, part, head, notices):
        entry = self.parts.setdefault(part, ([], []))
        entry[0].extend(line for line in head if line not in entry[0])
        entry[1].extend(notices)

    def write(self, dest, front):
        """A long text that already stands in another file is named, not repeated."""
        dest.mkdir(parents=True)
        (dest/"00 birdOS.txt").write_text(front, encoding="utf-8")
        seen = {}
        for part, (head, notices) in sorted(self.parts.items(), key=lambda p: p[0].lower()):
            text, here = [part, *head, ""], set()
            for name, data in notices:
                digest = hashlib.sha256(data).digest()
                if digest in here:
                    continue
                here.add(digest)
                text.append(f"---- {name} ----")
                if len(data) > 2048 and digest in seen:
                    text.append(f"The same text as {seen[digest][1]} in \"{seen[digest][0]}\".")
                else:
                    seen.setdefault(digest, (part, name))
                    text.append(data.decode("utf-8", "replace").replace("\r", ""))
                text.append("")
            (dest/(part+".txt")).write_text("\n".join(text)+"\n", encoding="utf-8")


def part_name(key):
    name = key.rsplit("/", 1)[-1]
    name = re.sub(r"\.(tgz|zip|rock|db|dat|bin|txt|tar(\.(gz|xz|bz2))?)$", "", name)
    return {"patches": "ROCKNIX", "source": "RetroArch", "info": "libretro core info",
            "assets": "RetroArch assets", "overlays": "RetroArch overlays"}.get(name, name)


def collect(recipe, inputs, require):
    folder, missing = Folder(), []
    reviews = locked.reviews(recipe)
    for key, item in sorted(locked.entries(recipe).items()):
        if key in SKIP:
            continue
        path = inputs/key
        if key.startswith("ports/"):
            continue    # Buildroot's port-libs legal-info holds these notices.
        if not path.is_file():
            if require:
                missing.append(f"{key}: not in the inputs")
            continue
        label = reviews.get(key, {}).get("license")
        head = [f"License: {label or 'see below'}", f"Source: {item['url']}"]
        if key in NOTES:
            head.append(NOTES[key])
        if key == "boot/LICENCE.rtlwifi_firmware.txt":
            folder.add("Realtek firmware", head, [("LICENCE.rtlwifi_firmware.txt", path.read_bytes())])
            continue
        notices = []
        if key not in NO_NOTICE or key in ONLY:
            try:
                notices = archive_notices(key, path)
                if not notices:
                    missing.append(f"{key}: no license file found")
            except (OSError, ValueError, tarfile.TarError, zipfile.BadZipFile) as error:
                missing.append(f"{key}: unreadable ({error})")
        folder.add(part_name(key), head, notices)
    return folder, missing


def add_tree(folder, label, tree):
    """A folder of notices a build stage made: one part for each entry in it."""
    for child in sorted(tree.iterdir()):
        files = sorted(p for p in child.rglob("*") if p.is_file()) if child.is_dir() else [child]
        if child.is_file() and child.name in {"manifest.csv", "host-manifest.csv"}:
            continue
        folder.add(child.name, [f"Built by: {label}"],
                   [(str(p.relative_to(tree)), p.read_bytes()) for p in files])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("--recipe", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--require-all", action="store_true", help="every locked input must be present")
    parser.add_argument("--tree", action="append", default=[], metavar="LABEL=DIR",
                        help="notices of a build stage; DIR must exist")
    parser.add_argument("--front", type=Path, action="append", default=[],
                        help="text for the first file: the credits, then birdOS's license")
    parser.add_argument("--strict", action="store_true", help="stop when a notice is missing")
    args = parser.parse_args()
    folder, missing = collect(args.recipe, args.inputs, args.require_all)
    for item in args.tree:
        label, path = item.split("=", 1)
        if not Path(path).is_dir():
            missing.append(f"{label}: no folder {path}")
        else:
            add_tree(folder, label, Path(path))
    report = "license texts are missing:\n"+"\n".join(missing)
    if missing and args.strict:
        raise SystemExit(report)
    folder.write(args.out, "\n".join(p.read_text(encoding="utf-8") for p in args.front))
    if missing:
        print(report, file=sys.stderr)
        (args.out/"01 MISSING.txt").write_text(report+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
