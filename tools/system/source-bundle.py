#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Make the complete source of one build, to offer beside its download.

    python3 -B tools/system/source-bundle.py OUT --commit REV --fetch \\
        --volume bird-source-2025.02.21

OUT must not exist. It gets birdOS at that commit, every locked upstream input,
Buildroot's legal-info (sources, applied patches, notices), the kernel's final
configuration, MANIFEST.tsv and README.md. Anything that should be there and
isn't ends in MISSING.txt and a nonzero exit: such a bundle must not be offered.
Nothing is uploaded. --fetch only downloads locked inputs from their own pages.

After making two complete local bundles, optionally distribute fewer bytes:

    python3 -B tools/system/source-bundle.py DIFF --difference EARLIER CURRENT
    python3 -B tools/system/source-bundle.py FULL --reconstruct EARLIER DIFF

These work on the bundle directories, without fetching or changing either input.
"""
import argparse
import base64
import csv
import gzip
import hashlib
import io
import json
import lzma
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import locked

IMAGE = "bird-source:2025.02.21"
# Prebuilt libraries: their sources are locked apart, library by library.
COMPAT = "providers/compat.tar.gz"
# Locked inputs that are not source. They stay out of the bundle.
NOT_SOURCE = {
    COMPAT: "prebuilt libraries of Ubuntu 19.10 and ROCKNIX; their sources are under locked/providers/compat/",
    "providers/PortMaster.zip": "PortMaster's release; its scripts' source is PortMaster-GUI.tgz",
    "providers/koreader.zip": "PortMaster's KOReader port: not part of the image",
    "boot/rtl8761b_config.bin": "Realtek firmware: binary only, redistributed unmodified",
    "boot/rtl8821cs_fw.bin": "Realtek firmware: binary only, redistributed unmodified",
    "boot/rtw8821c_fw.bin": "Realtek firmware: binary only, redistributed unmodified",
}
# Members of an upstream archive that must not be passed on. The archive is
# repacked without them; the manifest names the original's digest.
# Box's repositories carry x86 programs without source; the image replaces them
# (x86.tsv), and the bundle does not pass them on. ParaLLEl N64's archive holds
# Angrylion, which has no license file; cores.sh builds without it. DSperate's
# holds stick codes without a license; dsperate.sh removes them. The borders in
# RetroArch's overlays are commercial game art; assets.sh leaves them out.
BOX = r"/(tests/(box64-)?bash|x8[6]lib/lib(stdc\+\+|gcc_s)\.[^/]*|x64lib/lib(stdc\+\+|gcc_s)\.[^/]*)$"
# AppleWin's repository carries Apple's and the clone makers' firmware and Apple's
# system disks. applewin-roms.patch builds without them.
APPLE = (r"/(resource/(?!Hddrvr|HDC-SmartPort)[^/]*\.(rom|ROM|bin)|resource/CHARSET[^/]*\.bmp"
         r"|firmware/(OS|BootSector)/[^/]*|bin/[^/]*\.(dsk|DSK|po)|docs/DiskII Formatter/[^/]*|docs/[^/]*\.pdf|ddraw_lib/.*)$")
# Each is a whole-screen 16:9 picture with its .cfg. The animated borders stay.
BORDERS = r"/borders/(img/|(gba?|nes-smb2|snes|tv)[^/]*\.cfg$)"
STRIP = {"patches.tgz": r"/projects/ROCKNIX/packages/emulators/libretro/retroarch/sounds/",
         "overlays.tgz": BORDERS,
         "providers/box64.tgz": BOX, "providers/box86.tgz": BOX, "box86.tgz": BOX,
         "core/mupen64plus_next.tgz": r"/mupen64plus-video-angrylion/",
         "core/applewin.tgz": APPLE,
         # Sounds and screenshots recorded from the arcade games.
         "core/hypseushw.tgz": r"/core/(sound|screenshots|midi|roms)/|/gradle-wrapper\.jar$",
         # Programs and libraries somebody built, beside the source. No build reads them.
         "core/hypseushw-SDL3.tgz": r"/gradle-wrapper\.jar$",
         "core/hypseushw-SDL3_image.tgz": r"/VisualC/external/",
         "core/np2kai.tgz": r"/np2tool/",
         "core/x1.tgz": r"/adv/agb/advlibc/lib/",
         "onscripter-deps.tar.xz": r"/(VisualC/external|Xcode/Frameworks)/|\.(dll|exe|lib|jar|zip|sea\.bin)$",
         "providers/dsperate-6e87946d.tar.gz": r"/src/core/cheat/analog_db/"}
# Buildroot host packages whose code ends up on the card (libgcc, libstdc++).
HOST_SHIPPED = ("gcc-final-",)
# Legal-info folders in the build volumes, and the volume they come from.
LEGAL = {"base": ("", "root/legal-info"), "extension": ("", "root/extension-legal-info"),
         "armhf": ("-armhf", "root/legal-info")}


def sha256(path):
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def git(*args, repo):
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          stdout=subprocess.PIPE).stdout


def download(url, path, expected):
    """A locked input from its own address. Nothing unverified stays behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name+".part")
    try:
        if not url.startswith("https://"):
            raise ValueError("not an https address")
        request = urllib.request.Request(url, headers={"User-Agent": "source-bundle/1"})
        with urllib.request.urlopen(request, timeout=120) as answer, part.open("wb") as out:
            shutil.copyfileobj(answer, out)
        if expected and sha256(part) != expected:
            raise ValueError("downloaded bytes don't match the lock")
        part.rename(path)
    finally:
        part.unlink(missing_ok=True)


def held(path, expected):
    """These very bytes. An older download may have the same name."""
    return path.is_file() and sha256(path) == expected


def strip_members(source, dest, unwanted):
    """The same archive without some members, the same bytes every time. xz stays
    xz, since a build unpacks it by that name."""
    removed = 0
    with source.open("rb") as head:
        xz = head.read(6) == b"\xfd7zXZ\0"
    with tarfile.open(source, "r|*") as old, dest.open("wb") as raw, \
            (lzma.LZMAFile(raw, "wb", preset=6) if xz else
             gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0, compresslevel=6)) as packed, \
            tarfile.open(mode="w|", fileobj=packed, format=tarfile.PAX_FORMAT) as new:
        for member in old:
            if re.search(unwanted, "/"+member.name) and not member.isdir():
                removed += 1
                continue
            new.addfile(member, old.extractfile(member) if member.isreg() else None)
    return removed


class Bundle:
    def __init__(self, out):
        self.out, self.rows, self.missing = out, [], []

    def add(self, name, source, license_="", origin="", move=False):
        dest = self.out/name
        dest.parent.mkdir(parents=True, exist_ok=True)
        (shutil.move if move else shutil.copyfile)(source, dest)
        self.rows.append((name, sha256(dest), str(dest.stat().st_size), license_, origin))

    def note(self, name, why):
        self.rows.append((name, "-", "-", "not included", why))

    def lack(self, what, why):
        self.missing.append(f"{what}\t{why}")


def compat_sources(bundle, recipe, inputs, fetch, item):
    """Every library the image takes from the prebuilt archive must be one
    compat.tsv knows, and the source of each must be here."""
    archive = inputs/COMPAT
    if not held(archive, item["sha256"]) and fetch:
        try:
            download(item["url"], archive, item["sha256"])
        except (OSError, ValueError) as error:
            bundle.lack(COMPAT, f"could not fetch {item['url']}: {error}")
    libraries, sources = locked.compat(recipe)
    known = {row["name"]: row for row in libraries}
    if not held(archive, item["sha256"]):
        bundle.lack(COMPAT, "not in the inputs directory with the locked digest")
    else:
        with tarfile.open(archive, "r|gz") as packed:
            for member in packed:
                name = member.name.rsplit("/", 1)[-1]
                # install-providers.sh leaves the archive's SDL2 out.
                if not member.isreg() or name.startswith("libSDL2-2.0.so.0"):
                    continue
                digest = hashlib.sha256(packed.extractfile(member).read()).hexdigest()
                if known.get(name, {}).get("sha256") != digest:
                    bundle.lack("compat/"+name, "compat.tsv does not say where this library comes from")
    for row in libraries:
        if not locked.compat_files(sources, row["source"], row["version"]):
            bundle.lack("compat/"+row["name"], f"compat.lock has no {row['source']} {row['version']}")
    for name, lock in sorted(sources.items()):
        path = inputs/"providers/compat"/name
        if not held(path, lock["sha256"]) and fetch:
            try:
                download(lock["url"], path, lock["sha256"])
            except (OSError, ValueError) as error:
                bundle.lack("compat/"+name, f"could not fetch {lock['url']}: {error}")
                continue
        if not held(path, lock["sha256"]):
            bundle.lack("compat/"+name, "not in the inputs directory with the locked digest")
            continue
        bundle.add("locked/providers/compat/"+name, path, "see its debian/copyright or Copyright",
                   lock["url"])


def locked_inputs(bundle, recipe, inputs, caches, fetch):
    reviewed = locked.reviews(recipe)
    for key, item in sorted(locked.entries(recipe).items()):
        if key == COMPAT:
            compat_sources(bundle, recipe, inputs, fetch, item)
        if key in NOT_SOURCE:
            bundle.note("locked/"+key, NOT_SOURCE[key])
            continue
        review = reviewed.get(key, {})
        if review.get("sha256") != item["sha256"]:
            bundle.lack(key, "no license review of the locked bytes")
        # Ports live in Buildroot's download cache, everything else in inputs.
        places = [inputs/key]
        if key.startswith("ports/"):
            places += [cache/key.removeprefix("ports/") for cache in caches]
        path = next((p for p in places if held(p, item["sha256"])), None)
        if path is None and fetch:
            try:
                download(item["url"], inputs/key, item["sha256"])
                path = inputs/key
            except (OSError, ValueError) as error:
                bundle.lack(key, f"could not fetch {item['url']}: {error}")
                continue
        if path is None:
            bundle.lack(key, "not in the inputs directory with the locked digest")
            continue
        label = review.get("license", "")
        if key in STRIP:
            with tempfile.TemporaryDirectory() as scratch:
                smaller = Path(scratch)/"stripped"
                count = strip_members(path, smaller, STRIP[key])
                bundle.add("locked/"+key, smaller, label,
                           f"{item['url']} (sha256 {item['sha256']}) without {count} files that have no source to offer")
        else:
            bundle.add("locked/"+key, path, label, item["url"])


def legal_info(bundle, name, folder):
    """Target sources, applied patches and notices of one Buildroot legal-info."""
    folder = Path(folder)
    manifest = folder/"manifest.csv"
    if not manifest.is_file():
        bundle.lack("legal-info "+name, f"no manifest.csv in {folder}")
        return
    with manifest.open(newline="") as stream:
        packages = list(csv.DictReader(stream))
    for row in packages:
        archive = row.get("SOURCE ARCHIVE", "")
        # "not saved" is Buildroot's own word for a package it could not copy.
        saved = folder/"sources"/f"{row['PACKAGE']}-{row['VERSION']}"
        if archive and "not saved" in archive:
            bundle.lack(f"{name}/{row['PACKAGE']}", "Buildroot did not save its source")
        elif archive and not (saved/archive).is_file():
            bundle.lack(f"{name}/{row['PACKAGE']}", f"legal-info holds no {archive}")
    wanted = [manifest, folder/"host-manifest.csv", folder/"buildroot.config"]
    wanted += sorted((folder/"sources").rglob("*")) + sorted((folder/"licenses").rglob("*"))
    for kind in ("host-sources", "host-licenses"):
        for package in sorted((folder/kind).glob("*")):
            if package.name.startswith(HOST_SHIPPED):
                wanted += sorted(package.rglob("*"))
    for path in wanted:
        if path.is_file():
            bundle.add(f"buildroot/{name}/{path.relative_to(folder)}", path, origin="Buildroot legal-info")


def from_volume(volume, scratch):
    """Copy what only the build volumes hold. They are our own build's output."""
    found = {}
    for name, (suffix, path) in LEGAL.items():
        dest = scratch/name
        dest.mkdir()
        run = ["docker", "run", "--rm", "--network", "none", "--pull", "never",
               "-v", f"{volume}{suffix}:/work:ro", IMAGE]
        if subprocess.run(["docker", "volume", "inspect", volume+suffix],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
            continue
        send(run+["tar", "cf", "-", "--dereference", "-C", "/work/"+path, "."], dest)
        found[name] = dest
    extra = scratch/"extra"
    extra.mkdir()
    ports = [name for _, name in locked.rows((HERE/"ports.sha256").read_text())]
    send(["docker", "run", "--rm", "--network", "none", "--pull", "never",
          "-v", f"{volume}:/work:ro", IMAGE, "bash", "-c",
          'cd /work; wanted=(); for f in boot/linux/config "${@/#/cache/}"; do [[ -f $f ]] && wanted+=("$f"); done; '
          'tar cf - --dereference "${wanted[@]}"', "-", *ports], extra)
    return found, extra


def send(command, dest):
    with subprocess.Popen(command, stdout=subprocess.PIPE) as sender:
        with tarfile.open(fileobj=sender.stdout, mode="r|") as stream:
            stream.extractall(dest, filter="data")
        sender.stdout.read()
    if sender.returncode:
        raise SystemExit("could not read the build volume: "+" ".join(command[:8]))


def go_hash(path):
    """The h1: hash go.sum records for a module zip."""
    with zipfile.ZipFile(path) as archive:
        listing = "".join(f"{hashlib.sha256(archive.read(name)).hexdigest()}  {name}\n"
                          for name in sorted(archive.namelist()))
    return "h1:"+base64.b64encode(hashlib.sha256(listing.encode()).digest()).decode()


def go_modules(mod, sums):
    """(module, version, go.sum hash) of everything go.mod requires."""
    hashes = {(f[0], f[1]): f[2] for f in (line.split() for line in sums.splitlines()) if len(f) == 3}
    wanted, replaced, block = [], {}, None
    for line in mod.splitlines():
        fields = line.split("//")[0].split()
        if not fields:
            continue
        if fields[0] == ")":
            block = None
        elif fields[-1] == "(":
            block = fields[0]
        else:
            kind, rest = (block, fields) if block else (fields[0], fields[1:])
            if kind == "require":
                wanted.append((rest[0], rest[1]))
            elif kind == "replace" and "=>" in rest:
                arrow = rest.index("=>")
                # "old => new" is for every version, "old v1 => new" for one.
                replaced[rest[0], rest[1] if arrow == 2 else None] = tuple(rest[arrow+1:])
    for name, version in wanted:
        new = replaced.get((name, version)) or replaced.get((name, None)) or (name, version)
        if len(new) == 2:    # a folder of the program's own tree needs no download
            yield new[0], new[1], hashes.get(new)


def add_go_modules(bundle, app, archive, scratch):
    """The source of every module a Go program is built from."""
    with tarfile.open(archive) as stream:
        texts = {name: stream.extractfile(member).read().decode()
                 for member in stream if member.isreg()
                 for name in [member.name.split("/", 1)[-1]] if name in ("go.mod", "go.sum")}
    if "go.mod" not in texts:
        return
    for module, version, expected in go_modules(texts["go.mod"], texts.get("go.sum", "")):
        leaf = f"{module}@{version}.zip"
        # The module proxy writes capitals as "!" and the small letter.
        escaped = re.sub("[A-Z]", lambda m: "!"+m[0].lower(), f"{module}/@v/{version}.zip")
        url = "https://proxy.golang.org/"+escaped
        try:
            download(url, scratch/app/leaf, None)
            if go_hash(scratch/app/leaf) != expected:
                raise ValueError("does not match go.sum")
        except (OSError, ValueError, zipfile.BadZipFile) as error:
            bundle.lack(f"{app}/{module}", f"could not fetch {url}: {error}")
            continue
        bundle.add(f"apps/{app}/go/{leaf}", scratch/app/leaf, origin=url, move=True)


def add_submodules(bundle, app, name, url, revision, archive):
    """GitHub's archive of a commit leaves its submodules out, and app.py builds with them: the whole tree beside it."""
    with tarfile.open(archive) as stream:
        if not any(member.name.count("/") == 1 and member.name.endswith("/.gitmodules") for member in stream):
            return
    leaf = f"{name}-{revision}-submodules.tar.gz"
    with tempfile.TemporaryDirectory() as folder:
        tree = Path(folder)/name
        try:
            for words in (["init", "-q", str(tree)], ["-C", str(tree), "fetch", "-q", "--depth=1", url, revision],
                          ["-C", str(tree), "checkout", "-q", "FETCH_HEAD"],
                          ["-C", str(tree), "submodule", "update", "-q", "--init", "--recursive", "--depth=1"]):
                subprocess.run(["git", *words], check=True)
        except subprocess.CalledProcessError:
            bundle.lack(f"{app}/{name}", f"could not fetch the submodules of {url} at {revision}")
            return
        whole = archive.with_name(leaf)
        with tarfile.open(whole, "w:gz") as out:
            out.add(tree, name, filter=lambda member: None if member.name.rsplit("/", 1)[-1] == ".git" else member)
    bundle.add(f"apps/{app}/{leaf}", whole, origin=f"{url} at {revision}, with its submodules", move=True)


# Where apps/browser/sysroot.sh takes its libraries from.
SNAPSHOT = "https://snapshot.ubuntu.com/ubuntu/"


def ubuntu_index(day, scratch):
    """(source, version) -> (directory, {file: sha256}) of one snapshot day."""
    found = {}
    for suite in ("noble", "noble-updates", "noble-security"):
        for part in ("main", "universe"):
            path = scratch/f"{suite}-{part}.gz"
            download(f"{SNAPSHOT}{day}/dists/{suite}/{part}/source/Sources.gz", path, None)
            for block in gzip.decompress(path.read_bytes()).decode().split("\n\n"):
                fields = dict(re.findall(r"^([A-Za-z0-9-]+):[ \t]*(.*(?:\n .*)*)", block, re.M))
                if "Package" in fields:
                    files = {line.split()[2]: line.split()[0]
                             for line in fields["Checksums-Sha256"].strip().splitlines()}
                    found[fields["Package"], fields["Version"]] = (fields["Directory"], files)
    return found


def add_ubuntu_sources(bundle, app, listed, day, scratch):
    """The sources of the Ubuntu packages an app's build copied libraries from."""
    try:
        index = ubuntu_index(day, scratch)
    except (OSError, ValueError) as error:
        bundle.lack(f"{app}/Ubuntu sources", f"could not read the snapshot of {day}: {error}")
        return
    for line in sorted(set(Path(listed).read_text().split("\n"))):
        if not line:
            continue
        source, version = line.split()
        if (source, version) not in index:
            bundle.lack(f"{app}/{source}", f"version {version} is not in the snapshot of {day}")
            continue
        directory, files = index[source, version]
        for name, expected in sorted(files.items()):
            url = f"{SNAPSHOT}{day}/{directory}/{name}"
            try:
                download(url, scratch/name, expected)
            except (OSError, ValueError) as error:
                bundle.lack(f"{app}/{name}", f"could not fetch {url}: {error}")
                continue
            bundle.add(f"apps/{app}/ubuntu/{name}", scratch/name, origin=url, move=True)


def app_sources(bundle, repo, commit, app, scratch, ubuntu=None):
    """The pins of one app's upstream.tsv. Its patches are in birdOS's archive."""
    try:
        sysroot = git("ls-tree", "--name-only", commit, f"apps/{app}/sysroot.sh", repo=repo) \
            and git("show", f"{commit}:apps/{app}/sysroot.sh", repo=repo).decode() or None
    except subprocess.CalledProcessError:
        sysroot = None
    if sysroot is not None:
        day = re.search(r"^DAY=(\w+)$", sysroot, re.M)
        if ubuntu is None or day is None:
            bundle.lack(f"{app}/Ubuntu sources", "its build copies Ubuntu libraries: give --ubuntu "
                        f"{app}=LICENSES/ubuntu-sources.txt of the built package")
        else:
            (scratch/app/"ubuntu").mkdir(parents=True)
            add_ubuntu_sources(bundle, app, ubuntu, day[1], scratch/app/"ubuntu")
    try:
        text = git("show", f"{commit}:apps/{app}/upstream.tsv", repo=repo).decode()
    except subprocess.CalledProcessError:
        git("show", f"{commit}:apps/{app}/app.tsv", repo=repo)  # fails for an unknown app
        return                                                    # all ours
    for line in text.splitlines():
        fields = line.split("\t")
        if fields[0] == "file":
            name, url, expected = fields[1], fields[2], fields[4]
        elif fields[0] == "git":
            name, url, revision, expected = fields[1], fields[2].rstrip("/"), fields[4], None
            if not url.startswith("https://github.com/"):
                bundle.lack(f"{app}/{name}", "only GitHub commits can be fetched")
                continue
            url = url.replace("https://github.com/", "https://codeload.github.com/").removesuffix(".git") \
                + "/tar.gz/" + revision
        else:
            continue
        leaf = f"{name}-{url.rsplit('/', 1)[-1]}"
        try:
            download(url, scratch/app/leaf, expected)
        except (OSError, ValueError) as error:
            bundle.lack(f"{app}/{name}", f"could not fetch {url}: {error}")
            continue
        if fields[0] == "git":
            add_go_modules(bundle, app, scratch/app/leaf, scratch)
            add_submodules(bundle, app, name, fields[2], fields[4], scratch/app/leaf)
        bundle.add(f"apps/{app}/{leaf}", scratch/app/leaf, origin=url, move=True)


README = """# Source of birdOS {version} (commit {commit})

{state}

| Folder | What it holds |
| --- | --- |
| birdos/ | birdOS's own code, patches, build scripts and configurations at the built commit |
| locked/ | Every other input of the build, byte for byte as locked, except where MANIFEST.tsv says otherwise |
| buildroot/ | Sources, applied patches, notices and configuration of the parts Buildroot built |
| config/ | The final kernel configuration |
| apps/ | Upstream sources of apps offered with this build |

MANIFEST.tsv lists each file with its SHA-256, license label and origin, and
what is left out and why. To build: unpack birdos/, follow tools/system/README.md
(and kernel/uboot-fast/README.md for the loader), and give build.sh the files of
locked/ as its inputs. The names under locked/ are the names it expects.
"""


def make(out, repo=ROOT, commit="HEAD", inputs=None, fetch=False, legal=(), caches=(),
         configs=(), apps=(), ubuntu=None):
    commit = git("rev-parse", "--verify", commit+"^{commit}", repo=repo).decode().strip()
    out.mkdir(parents=True)
    bundle = Bundle(out)
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        archive = temp/"birdos.tar"
        git("archive", "--format=tar", f"--prefix=birdos-{commit[:7]}/", "-o", str(archive), commit, repo=repo)
        with tarfile.open(archive) as stream:
            stream.extractall(temp/"tree", filter="data")
        recipe = temp/"tree"/f"birdos-{commit[:7]}"/"tools/system"
        packed = temp/"birdos.tar.gz"
        with archive.open("rb") as source, packed.open("wb") as raw, \
                gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as stream:
            shutil.copyfileobj(source, stream)
        bundle.add(f"birdos/birdos-{commit[:7]}.tar.gz", packed, "GPL-2.0-or-later",
                   "https://github.com/danielbuva/birdOS at "+commit)
        version = (recipe/"VERSION").read_text().strip()
        locked_inputs(bundle, recipe, inputs, list(caches), fetch)
        given = dict(legal)
        for name in LEGAL:
            if name in given:
                legal_info(bundle, name, given[name])
            else:
                bundle.lack("legal-info "+name, "give --volume, or --legal-info "+name+"=DIR")
        linux = next((p for p in configs if p.is_file()), None)
        if linux:
            bundle.add("config/linux.config", linux, origin="the built kernel")
        else:
            bundle.lack("config/linux.config", "give --volume, or --linux-config FILE")
        for app in apps:
            app_sources(bundle, repo, commit, app, temp/"apps", (ubuntu or {}).get(app))
    state = ("**INCOMPLETE. Do not offer this.** MISSING.txt says what is absent."
             if bundle.missing else "Holds the locked inputs, the legal-info given and the apps named with --app.")
    (out/"README.md").write_text(README.format(version=version, commit=commit, state=state))
    (out/"MANIFEST.tsv").write_text("".join(
        "\t".join(row)+"\n" for row in [("file", "sha256", "bytes", "license", "origin"), *sorted(bundle.rows)]))
    if bundle.missing:
        (out/"MISSING.txt").write_text("".join(line+"\n" for line in bundle.missing))
    return bundle


MANIFEST_HEADER = "file\tsha256\tbytes\tlicense\torigin"
BUNDLE_METADATA = {"README.md", "MANIFEST.tsv"}
DIFFERENCE_METADATA = {"BASE.sha256", "REUSED.tsv"}


def read_bundle(directory):
    """Read the existing manifest, keeping the exact target metadata bytes."""
    if (directory/"MISSING.txt").exists():
        raise ValueError(f"{directory}: source bundle is incomplete")
    manifest = (directory/"MANIFEST.tsv").read_bytes()
    readme = (directory/"README.md").read_bytes()
    header, *lines = manifest.decode().splitlines()
    if header != MANIFEST_HEADER:
        raise ValueError(f"{directory}: unknown manifest format")
    files, seen = {}, set()
    for line in lines:
        name, digest, size, license_, _ = line.split("\t")
        leaf = Path(name)
        if (not name or leaf.is_absolute() or ".." in leaf.parts or
                leaf.as_posix() != name or name in seen or
                name in BUNDLE_METADATA | DIFFERENCE_METADATA | {"MISSING.txt"}):
            raise ValueError(f"{directory}: invalid manifest file name")
        seen.add(name)
        if digest == size == "-" and license_ == "not included":
            continue
        if not re.fullmatch(r"[0-9a-f]{64}", digest) or not size.isdecimal():
            raise ValueError(f"{directory}: invalid manifest digest or byte count")
        files[name] = (digest, int(size))
    return manifest, readme, files


def check_bundle_files(directory, files, metadata=BUNDLE_METADATA):
    """All named files must be present with their exact manifest bytes."""
    present = {p.relative_to(directory).as_posix() for p in directory.rglob("*")
               if p.is_file()}
    if present != set(files) | metadata:
        raise ValueError(f"{directory}: files do not match the manifest")
    for name, (digest, size) in files.items():
        path = directory/name
        if not path.resolve().is_relative_to(directory.resolve()):
            raise ValueError(f"{directory}: not a bundle file")
        if path.stat().st_size != size or not held(path, digest):
            raise ValueError(f"{directory}: {name} does not match the manifest")


def reused_files(earlier, current):
    return {name: entry for name, entry in current.items() if earlier.get(name) == entry}


def reuse_list(files):
    # An unchanged name is read from the same path in the earlier bundle.
    return ("file\tsha256\tbytes\tbase-file\n" + "".join(
        f"{name}\t{digest}\t{size}\t{name}\n"
        for name, (digest, size) in sorted(files.items()))).encode()


def base_identity(manifest, readme):
    return "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n"
                   for name, data in (("MANIFEST.tsv", manifest), ("README.md", readme))).encode()


def write_bundle_copy(out, manifest, readme, files, origins, extra, inputs):
    """Create a new directory only after checking every copied payload."""
    if out.exists():
        raise ValueError(f"{out}: output already exists")
    # No writes inside either input bundle.
    if any(out.resolve().is_relative_to(origin.resolve())
           for origin in inputs):
        raise ValueError(f"{out}: output must be separate from the inputs")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as scratch:
        stage = Path(scratch)/"bundle"
        stage.mkdir()
        for name in sorted(files):
            dst = stage/name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(origins[name]/name, dst)
        (stage/"MANIFEST.tsv").write_bytes(manifest)
        (stage/"README.md").write_bytes(readme)
        for name, data in extra.items():
            (stage/name).write_bytes(data)
        check_bundle_files(stage, files, BUNDLE_METADATA | set(extra))
        stage.rename(out)


def difference(out, earlier, current):
    """Offer only changed files, bound to the earlier full manifest."""
    base, base_readme, old = read_bundle(earlier)
    manifest, readme, new = read_bundle(current)
    check_bundle_files(earlier, old)
    check_bundle_files(current, new)
    reused = reused_files(old, new)
    changed = {name: entry for name, entry in new.items() if name not in reused}
    extra = {"BASE.sha256": base_identity(base, base_readme), "REUSED.tsv": reuse_list(reused)}
    write_bundle_copy(out, manifest, readme, changed, dict.fromkeys(changed, current),
                      extra, (earlier, current))


def reconstruct(out, earlier, delta):
    """Rebuild the exact full target; the earlier bundle is never modified."""
    base, base_readme, old = read_bundle(earlier)
    manifest, readme, new = read_bundle(delta)
    check_bundle_files(earlier, old)
    if (delta/"BASE.sha256").read_bytes() != base_identity(base, base_readme):
        raise ValueError("difference needs the exact earlier manifest and README")
    reused = reused_files(old, new)
    if (delta/"REUSED.tsv").read_bytes() != reuse_list(reused):
        raise ValueError("difference reuse list does not match both manifests")
    changed = {name: entry for name, entry in new.items() if name not in reused}
    check_bundle_files(delta, changed, BUNDLE_METADATA | DIFFERENCE_METADATA)
    write_bundle_copy(out, manifest, readme, new,
                      {name: earlier if name in reused else delta for name in new}, {}, (earlier, delta))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("--commit", default="HEAD", help="the commit the build was made from")
    parser.add_argument("--inputs", type=Path, default=Path(os.environ.get(
        "BIRD_SOURCE_DIR", ROOT/"kernel/work/composition")), help="build.sh's inputs directory")
    parser.add_argument("--fetch", action="store_true", help="download locked inputs that are absent")
    parser.add_argument("--volume", help="build volume; its -armhf sibling is read as well")
    parser.add_argument("--legal-info", action="append", default=[], metavar="NAME=DIR",
                        help="a legal-info folder instead of --volume: "+", ".join(LEGAL))
    parser.add_argument("--linux-config", type=Path)
    parser.add_argument("--app", action="append", default=[], help="an app offered with this build")
    parser.add_argument("--ubuntu", action="append", default=[], metavar="APP=FILE",
                        help="LICENSES/ubuntu-sources.txt of an app built from Ubuntu libraries")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--difference", nargs=2, metavar=("EARLIER", "CURRENT"), type=Path,
                       help="offer a difference between two complete bundle directories")
    modes.add_argument("--reconstruct", nargs=2, metavar=("EARLIER", "DIFF"), type=Path,
                       help="restore a full source bundle into a new directory")
    args = parser.parse_args()
    if args.difference or args.reconstruct:
        try:
            if args.difference:
                difference(args.out, *args.difference)
            else:
                reconstruct(args.out, *args.reconstruct)
        except (OSError, ValueError) as error:
            parser.error(str(error))
        return 0
    if args.out.exists():
        parser.error("OUT already exists")
    legal = dict(item.split("=", 1) for item in args.legal_info)
    if set(legal) - set(LEGAL):
        parser.error("unknown legal-info name")
    caches, configs = [], [args.linux_config] if args.linux_config else []
    with tempfile.TemporaryDirectory() as scratch:
        if args.volume:
            found, extra = from_volume(args.volume, Path(scratch))
            legal = {**found, **legal}
            caches.append(extra/"cache")
            configs.append(extra/"boot/linux/config")
        bundle = make(args.out, commit=args.commit, inputs=args.inputs, fetch=args.fetch,
                      legal=legal.items(), caches=caches, configs=configs, apps=args.app,
                      ubuntu=dict(item.split("=", 1) for item in args.ubuntu))
    total = sum(int(row[2]) for row in bundle.rows if row[2] != "-")
    print(f"{args.out}: {len(bundle.rows)} entries, {total/1e6:.0f} MB, {len(bundle.missing)} missing")
    for line in bundle.missing[:20]:
        print("missing:", line, file=sys.stderr)
    return 1 if bundle.missing else 0


if __name__ == "__main__":
    sys.exit(main())
