#!/usr/bin/env python3
"""Make and check birdOS apps (docs/APPS.md).

app.py check FOLDER                 read app.tsv and look at the programs
app.py pack FOLDER KEY OUT [BUILD_KEY]
                                    make a signed .birdapp. A theme also needs a key of the
                                    build it starts with (docs/FRONTENDS.md)
app.py show FILE [PUBLIC_KEY]       what a .birdapp says, and whether it is whole
app.py build ID KEY OUTFOLDER       fetch, patch, build and pack apps/ID
app.py try ID NAME VERSION [REF]    does a newer upstream version still take our patches?
app.py pins                         every upstream version all apps are pinned to
app.py catalogue FOLDER URL OUT     the store's list for a folder of .birdapp files

KEY is an RSA key for openssl. Use a throwaway one: the real one signs releases only.
"""
import argparse
import hashlib
from pathlib import Path, PurePosixPath
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
APPS = ROOT/"apps"
MAGIC = b"birdapp1"
FOOTER = struct.Struct("<8sIIQQ")
TEXT_LIMIT = 16 << 10
GLYPHS = r"[A-Z0-9 !%&'()*,./:>?-]"
WORD = r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?"
PLACE = r"[a-z0-9]+(?:\.[a-z0-9]+)*"
NUMBER = r"[1-9][0-9]{0,8}"
THEMES = "manage.appearance.themes"
ONCE = ("id", "number", "version", "name", "about", "license", "source", "start")


class Bad(ValueError):
    pass


def need(ok, message):
    if not ok:
        raise Bad(message)


def inside(path):
    """A plain relative path, without a way out."""
    need(re.fullmatch(r"[A-Za-z0-9_ ()+,.-]+(/[A-Za-z0-9_ ()+,.-]+)*", path)
         and not any(p.startswith(".") or p.endswith((".", " ")) for p in path.split("/")),
         f"bad path {path!r}")
    return path


def readable(value, most, what):
    need(0 < len(value) <= most and value.isprintable() and value == value.strip()
         and "\\" not in value and '"' not in value, f"{what} is empty, too long or has odd characters")
    return value


def parse(text, packed=False):
    """app.tsv as a dict. Refuses whatever it does not know."""
    app = dict(row=[], needs=[], folder=[], get=[], on=[], use=[], opens=[], library=False)
    need(text.endswith("\n") and "\r" not in text and "\0" not in text, "app.tsv needs plain lines")
    lines = text.split("\n")[:-1]
    need(lines and lines[0] == "birdapp\t1", "the first line is not 'birdapp<TAB>1'")
    for n, line in enumerate(lines[1:], 2):
        try:
            key, *value = line.split("\t")
            count = {"start": (2,), "row": (2, 3), "needs": (1, 2), "get": (6,), "on": (3,), "library": (0,)}
            count.update({"size": (1,), "sha256": (1,)} if packed else {})
            count.update({k: (1,) for k in (*ONCE, "folder", "use", "opens", "job", "pick", "menu") if k not in count})
            need(key in count, f"unknown line {key!r}")
            need(len(value) in count[key], f"{key} has {len(value)} values")
            if key == "library":
                app[key] = True
            elif isinstance(app.get(key), list):
                need(value not in app[key], "the same line twice")
                app[key].append(value)
            else:
                need(key not in app, f"second {key}")
                app[key] = value if key == "start" else value[0]
        except Bad as error:
            raise Bad(f"app.tsv:{n}: {error}") from None
    for key in ONCE + (("size", "sha256") if packed else ()):
        need(key in app, f"app.tsv has no {key}")
    need(re.fullmatch(WORD, app["id"]) and 2 <= len(app["id"]) <= 24 and app["id"] != "store", "bad id")
    need(re.fullmatch(NUMBER, app["number"]), "number is not a whole number from 1")
    need(re.fullmatch(r"[A-Za-z0-9.+-]{1,12}", app["version"]), "bad version")
    need(re.fullmatch(GLYPHS + "{1,18}", app["name"].upper()) and app["name"].isascii(), "name does not fit the menu")
    readable(app["about"], 60, "about")
    readable(app["license"], 80, "license")
    need(re.fullmatch(r"https://[!-~]{4,200}", app["source"]), "source is not an https address")
    need(app["start"][0] in ("screen", "window"), "start is neither screen nor window")
    inside(app["start"][1])
    need(1 <= len(app["row"]) <= 8, "an app has one to eight rows")
    for page, label, *word in app["row"]:
        need(re.fullmatch(PLACE, page) and page.split(".")[0] != "quit", f"bad page {page!r}")
        need(re.fullmatch(GLYPHS + "{1,18}", label) and label == label.strip(), f"label does not fit: {label!r}")
        need(not word or re.fullmatch(WORD, word[0]), f"bad word {word}")
        need(len(address(app, word)) <= 40, "id and word together are too long")
    need(len({address(app, r[2:]) for r in app["row"]}) == len(app["row"]), "two rows open the same thing")
    for kind, *rest in app["needs"]:
        need((kind in ("sound", "wifi", "player") and not rest) or (kind == "part" and rest and re.fullmatch(WORD, rest[0])),
             f"unknown need {kind!r}")
    for folder, in app["folder"]:
        need(inside(folder).split("/")[0] in ("CREATE", "LISTEN", "READ", "WATCH", "ROMS") and "/" in folder
             or folder.split("/")[0] == "PHOTOS",
             f"folder must be PHOTOS or inside CREATE, LISTEN, READ, WATCH, PHOTOS or ROMS: {folder}")
    for folder, in app["opens"]:
        # A music player may take all of Listen; an app named earlier in the alphabet keeps its folder.
        need(any(folder == f or folder.startswith(f + "/") for f, in app["folder"]) and not folder.startswith("ROMS/")
             or folder == "LISTEN" and any(f.startswith("LISTEN/") for f, in app["folder"]),
             f"opens needs one of the app's own media folders: {folder}")
        inside(folder)
    names = {}
    for group, label, file, size, digest, url in app["get"]:
        need(re.fullmatch(WORD, group), f"bad group {group!r}")
        readable(label, 40, "a download's label")
        need(re.fullmatch(NUMBER + r"[0-9]{0,3}", size) and re.fullmatch(r"[0-9a-f]{64}", digest)
             and re.fullmatch(r"https://[!-~]{4,400}", url), f"bad download {label!r}")
        need(names.setdefault(inside(file).lower(), group) == group, f"two groups write {file}")
    for event, *rest in app["on"]:
        # A flag of "-": no file has to be there, the program looks for itself.
        need(event in ("start", "online", "after-game", "wifi", "waiting", "fetch", "ask", "job") and len(rest) == 2
             and (rest[0] == "-" and event in ("fetch", "ask", "job") or re.fullmatch(WORD, rest[0])), f"bad hook {event!r}")
        inside(rest[-1])
    for stays in ("waiting", "wifi", "job"):
        need(sum(event == stays for event, *_ in app["on"]) <= 1, f"an app has one {stays} program")
    for name, in app["use"]:
        need(name in ("play-log", "battery-log", "vulkan"), f"unknown use {name!r}")
        need(name != "vulkan" or app["id"] == "vulkan", "only the Vulkan add-on lends its libraries to ports")
    need(("job" in app) == ("pick" in app), "job and pick belong together")
    if "job" in app:
        need(re.fullmatch(WORD, app["job"]), "bad job")
        readable(app["pick"], 60, "pick")
    if "menu" in app:
        need(app["menu"] == "1", "menu is not a contract this birdOS knows")
        need([r[0] for r in app["row"]] == [THEMES] and len(app["row"][0]) == 2,
             f"a theme has one row, on {THEMES}")
        need(app["start"][0] == "screen" and not app["library"] and
             not any(app[k] for k in ("needs", "folder", "get", "on", "use", "opens")),
             "a theme is a menu and nothing else")
    else:
        need(all(r[0] != THEMES for r in app["row"]), f"{THEMES} is for themes")
    if packed:
        need(re.fullmatch(NUMBER + r"[0-9]{0,3}", app["size"]) and int(app["size"]) % 4096 == 0
             and re.fullmatch(r"[0-9a-f]{64}", app["sha256"]), "bad size or sha256")
    return app


def address(app, word):
    return "/".join([app["id"], *word])


def programs(app):
    return [app["start"][1], *(line[-1] for line in app["on"])]


# ---- a look at the programs ----
def libraries(path):
    """(NEEDED names, highest GLIBC version) of an AArch64 ELF file, or None."""
    data = path.read_bytes()
    if data[:4] != b"\x7fELF":
        return None
    need(data[4:6] == b"\2\1" and struct.unpack_from("<H", data, 18)[0] == 183, f"{path.name} is not for AArch64")
    at, = struct.unpack_from("<Q", data, 32)
    size, count = struct.unpack_from("<HH", data, 54)
    heads = [struct.unpack_from("<IIQQQQQQ", data, at + i*size) for i in range(count)]
    loads = [(h[3], h[2], h[5]) for h in heads if h[0] == 1]
    dynamic = next((h for h in heads if h[0] == 2), None)
    if not dynamic:
        return [], (0,)
    tags = [struct.unpack_from("<qQ", data, i) for i in range(dynamic[2], dynamic[2] + dynamic[5], 16)]
    if 0 in [t for t, _ in tags]:
        tags = tags[:[t for t, _ in tags].index(0)]
    table = next((v for t, v in tags if t == 5), None)
    if table is None:
        return [], (0,)
    base = next(o + table - v for v, o, n in loads if v <= table < v + n)
    names = [data[base+v:data.index(b"\0", base+v)].decode() for t, v in tags if t == 1]
    versions = [tuple(map(int, v.split(b"."))) for v in re.findall(rb"\0GLIBC_([0-9]+(?:\.[0-9]+)+)(?=\0)", data)]
    return names, max(versions, default=(0,))


def brought(folder):
    return {p.name for p in (folder/"lib").glob("*")} if (folder/"lib").is_dir() else set()


# What ports get from the Vulkan add-on: driver, loader, SDL and the file that names the driver.
VULKAN = {"libvulkan_panfrost.so", "libvulkan.so.1", "libSDL2-2.0.so.0", "driver.json"}


def look(folder, app):
    """Everything a first start on a handheld would trip over."""
    promised = {l for l in (Path(__file__).parent/"system-1.txt").read_text().split("\n") if l and l[0] != "#"}
    own = brought(folder)
    need(any((folder/"LICENSES").glob("*")), "LICENSES/ is missing or empty")
    for path in sorted(folder.rglob("*")):
        name = path.relative_to(folder).as_posix()
        if path.is_symlink():
            target = path.parent/path.readlink()
            need(not path.readlink().is_absolute() and target.resolve().is_relative_to(folder.resolve())
                 and target.exists(), f"{name} is a link to nowhere")
        elif path.is_file():
            found = libraries(path)
            if found:
                missing = [n for n in found[0] if n not in promised | own]
                need(not missing, f"{name} needs {', '.join(missing)}: put it in lib/")
                need(found[1] <= (2, 41), f"{name} was built for a newer glibc than birdOS has (2.41)")
        else:
            need(path.is_dir(), f"{name} is neither a file nor a folder")
    for name in programs(app):
        path = folder/name
        need(path.is_file() and path.stat().st_mode & 0o111, f"{name} is missing or can't be run")
        need(path.resolve().is_relative_to(folder.resolve()), f"{name} leads out of the app")
        if path.read_bytes()[:2] == b"#!":
            first = path.read_bytes().split(b"\n")[0]
            need(re.match(rb"#! ?/(usr/)?bin/(bash|sh|python3|env (bash|python3))( |$)", first),
                 f"{name} starts with a program birdOS does not promise")


def look_early(folder, app):
    """The part of a theme that starts before the card is there."""
    files = sorted((folder/"early").iterdir()) if (folder/"early").is_dir() else []
    need(all(p.is_file() and not p.is_symlink() for p in files), "early/ holds plain files only")
    program = next((p for p in files if p.name == "menu"), None)
    need(program and libraries(program) and not libraries(program)[0], "early/menu is not a static program")
    need(app["id"].encode() in program.read_bytes(), "early/menu does not write the theme's id into its marker")
    sys.path.insert(0, str(ROOT/"kernel/rocknix/provision"))
    import themes
    try:
        themes.sound_bank(folder, app["id"])
    except ValueError as error:
        need(False, str(error))
    need(not (folder/"early.tsv").exists() and not (folder/"early.sig").exists(), "early.tsv is made here")
    return {p.name: p.read_bytes() for p in files}


def load(folder):
    app = parse((folder/"app.tsv").read_text())
    look(folder, app)
    if "menu" in app:
        look_early(folder, app)
    if ("vulkan",) in map(tuple, app["use"]):
        need(brought(folder) == VULKAN, "lib/ goes to every port, so it holds only " + ", ".join(sorted(VULKAN)))
    return app


# ---- the file ----
def signature(text, key):
    out = subprocess.run(["openssl", "dgst", "-sha256", "-sign", key], input=text,
                         stdout=subprocess.PIPE, check=True).stdout
    need(len(out) in (256, 384, 512), "the key is not RSA with 2048, 3072 or 4096 bits")
    return out


def with_early(folder, app, key, copy):
    """The folder with a list of what starts early, signed for the build."""
    sys.path.insert(0, str(ROOT/"kernel/rocknix/provision"))
    import themes
    files = look_early(folder, app)
    need(all(themes.FILE.fullmatch(name) for name in files), "odd file name in early/")
    need(sum(map(len, files.values())) <= themes.UNPACKED_LIMIT, "early/ is too big")
    text = themes.listing(app["id"], app["number"], files, themes.contract(app["menu"]))
    shutil.copytree(folder, copy, symlinks=True)
    (copy/"early.tsv").write_bytes(text)
    (copy/"early.sig").write_bytes(signature(text, key))
    return copy


def pack(folder, key, out, build_key=None):
    app = load(folder)
    need(shutil.which("mksquashfs"), "needs mksquashfs (squashfs-tools)")
    need(("menu" in app) == bool(build_key), "a theme, and only a theme, needs a key of the build")
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        image = Path(tmp)/"image"
        if build_key:
            folder = with_early(folder, app, build_key, Path(tmp)/"theme")
        listed = (folder/"app.tsv").read_text()
        # One owner, no times, a fixed order: the same folder gives the same bytes.
        subprocess.run(["mksquashfs", folder, image, "-comp", "lz4", "-Xhc", "-all-root", "-no-xattrs",
                        "-all-time", "0", "-mkfs-time", "0", "-no-progress", "-quiet"],
                       check=True, stdout=subprocess.DEVNULL)
        body = image.read_bytes()
    body += bytes(-len(body) % 4096)
    text = (listed +
            f"size\t{len(body)}\nsha256\t{hashlib.sha256(body).hexdigest()}\n").encode()
    need(len(text) <= TEXT_LIMIT, "app.tsv is too long")
    parse(text.decode(), True)
    signed = signature(text, key)
    part = out.with_name("."+out.name+".part")
    part.write_bytes(body + text + signed + FOOTER.pack(MAGIC, len(text), len(signed), len(body), 0))
    part.replace(out)
    return app


def read(path, public=None):
    """The app a .birdapp holds, after checking all of it."""
    with path.open("rb") as f:
        total = f.seek(0, 2)
        need(total >= FOOTER.size, "not an app file")
        f.seek(total - FOOTER.size)
        magic, text_size, sig_size, size, zero = FOOTER.unpack(f.read())
        need(magic == MAGIC and not zero and 0 < text_size <= TEXT_LIMIT and sig_size in (256, 384, 512)
             and total == size + text_size + sig_size + FOOTER.size, "not a whole app file")
        f.seek(0)
        digest = hashlib.sha256()
        left = size
        while left:
            chunk = f.read(min(left, 1 << 20))
            left -= len(chunk)
            digest.update(chunk)
        text, signature = f.read(text_size), f.read(sig_size)
    if public:
        with tempfile.NamedTemporaryFile() as sig:
            sig.write(signature)
            sig.flush()
            need(not subprocess.run(["openssl", "dgst", "-sha256", "-verify", public, "-signature", sig.name],
                                    input=text, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode,
                 "signed by another key")
    app = parse(text.decode(), True)
    need(int(app["size"]) == size and app["sha256"] == digest.hexdigest(), "damaged app file")
    return app


def show(app):
    print(f"{app['name']} {app['version']} (number {app['number']}, id {app['id']})\n{app['about']}")
    print(f"start: {' '.join(app['start'])}")
    for page, label, *word in app["row"]:
        print(f"row: {page} > {label}  app:{address(app, word)}")
    for key in ("needs", "folder", "opens", "on", "use"):
        for value in app[key]:
            print(f"{key}: {' '.join(value)}")
    for group, label, file, size, *_ in app["get"]:
        print(f"download: {group}: {label}, {int(size)/1e6:.1f} MB, {file}")
    if "size" in app:
        print(f"mounted size: {int(app['size'])/1e6:.2f} MB")


def installed(app, size):
    """Its lines in Bird/apps/installed.tsv, as the store writes them (bird-store.h)."""
    return ["\t".join(["app", app["id"], app["number"], app["version"], str(size), app["name"].upper()]),
            *("\t".join(["row", address(app, r[2:]), r[0], r[1]]) for r in app["row"]),
            *("\t".join([key, app["id"], *v]) for key in ("on", "use", "opens") for v in app[key])]


# ---- upstream ----
def upstream(app_id):
    """apps/ID/upstream.tsv: what we take from others, at which version, with which patches."""
    path = APPS/app_id/"upstream.tsv"
    if not path.is_file():
        return []
    sources = []
    lines = path.read_text().splitlines()
    need(lines and lines[0] == "upstream\t1", f"{path.name}: the first line is not 'upstream<TAB>1'")
    for n, line in enumerate(lines[1:], 2):
        if not line or line.startswith("#"):
            continue
        kind, *v = line.split("\t")
        where = f"apps/{app_id}/{path.name}:{n}"
        if kind == "git":
            need(len(v) == 4 and re.fullmatch(WORD, v[0]) and v[1].startswith("https://")
                 and re.fullmatch("[0-9a-f]{40}", v[3]), f"{where}: git NAME URL VERSION COMMIT")
        elif kind == "file":
            need(len(v) == 4 and re.fullmatch(WORD, v[0]) and v[1].startswith("https://")
                 and re.fullmatch("[0-9a-f]{64}", v[3]), f"{where}: file NAME URL VERSION SHA256")
        elif kind == "patch":
            need(len(v) == 3 and sources and v[0] in [s["name"] for s in sources] and v[2],
                 f"{where}: patch NAME FILE WHY, after its source")
            need((path.parent/inside(v[1])).is_file(), f"{where}: no {v[1]}")
            next(s for s in sources if s["name"] == v[0])["patches"].append((v[1], v[2]))
            continue
        else:
            raise Bad(f"{where}: unknown line {kind!r}")
        need(v[0] not in [s["name"] for s in sources], f"{where}: {v[0]} twice")
        sources.append(dict(kind=kind, name=v[0], url=v[1], version=v[2], pin=v[3], patches=[]))
    return sources


def git(*args, cwd=None, **kw):
    return subprocess.run(["git", "-c", "advice.detachedHead=false", *args], cwd=cwd, check=True, **kw)


def fetch(source, into, ref=None):
    """One source at its pin, or at another ref to try it. Returns what it turned out to be."""
    if source["kind"] == "git":
        into.mkdir(parents=True)
        git("init", "-q", cwd=into)
        git("fetch", "-q", "--depth=1", source["url"], ref or source["pin"], cwd=into)
        git("checkout", "-q", "FETCH_HEAD", cwd=into)
        got = git("rev-parse", "HEAD", cwd=into, stdout=subprocess.PIPE).stdout.decode().strip()
        need(ref or got == source["pin"], f"{source['name']}: got another commit")
        if (into/".gitmodules").is_file():
            git("submodule", "update", "-q", "--init", "--recursive", "--depth=1", cwd=into)
        return got
    into.mkdir(parents=True)
    name = into/PurePosixPath(source["url"].split("?")[0]).name
    digest = hashlib.sha256()
    with urllib.request.urlopen(ref or source["url"]) as answer, name.open("wb") as out:
        while chunk := answer.read(1 << 20):
            digest.update(chunk)
            out.write(chunk)
    need(ref or digest.hexdigest() == source["pin"], f"{source['name']}: got other bytes")
    if tarfile.is_tarfile(name):
        with tarfile.open(name) as archive:
            archive.extractall(into, filter="data")
        name.unlink()
        inner = list(into.iterdir())
        if len(inner) == 1 and inner[0].is_dir():  # the usual project-1.2/ around everything
            moved = into.with_name(into.name+".inner")
            inner[0].rename(moved)
            into.rmdir()
            moved.rename(into)
    return digest.hexdigest()


def apply(app_id, source, tree):
    """Our patches in order. Returns those that no longer fit; later ones are still tried."""
    failed = []
    for name, why in source["patches"]:
        # The tree may sit inside birdOS's own checkout: git must not look for that one.
        done = subprocess.run(["patch", "-p1", "--fuzz=0", "--no-backup-if-mismatch", "--dry-run", "-s", "-f",
                               "-i", APPS/app_id/name], cwd=tree, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if done.returncode:
            failed.append((name, why, done.stdout.decode().strip()))
        else:
            subprocess.run(["patch", "-p1", "--fuzz=0", "--no-backup-if-mismatch", "-s", "-f",
                            "-i", APPS/app_id/name], cwd=tree, check=True)
    return failed


def build(app_id, key, out):
    recipe = APPS/app_id
    need(re.fullmatch(WORD, app_id) and (recipe/"build.sh").is_file(), f"no recipe apps/{app_id}/build.sh")
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="birdapp-") as tmp:
        work, folder = Path(tmp)/"src", Path(tmp)/"out"
        work.mkdir()
        folder.mkdir()
        for source in upstream(app_id):
            print(f"fetch {source['name']} {source['version']}", flush=True)
            fetch(source, work/source["name"])
            failed = apply(app_id, source, work/source["name"])
            need(not failed, "these patches do not fit: " + ", ".join(f[0] for f in failed))
        shutil.copy(recipe/"app.tsv", folder/"app.tsv")
        subprocess.run(["bash", recipe/"build.sh", folder], cwd=work, check=True)
        need(parse((folder/"app.tsv").read_text())["id"] == app_id, "app.tsv has another id than its folder")
        app = parse((folder/"app.tsv").read_text())
        file = out/f"{app_id}-{app['number']}.birdapp"
        pack(folder, key, file)
    return file


def attempt(app_id, name, version, ref):
    source = next((s for s in upstream(app_id) if s["name"] == name), None)
    need(source, f"{app_id} takes nothing called {name!r}")
    need(source["kind"] == "git" or ref, "a file needs its new address as the last word")
    with tempfile.TemporaryDirectory(prefix="birdapp-") as tmp:
        pin = fetch(source, Path(tmp)/"src", ref or version)
        failed = apply(app_id, source, Path(tmp)/"src")
    for patch, why, said in failed:
        print(f"DOES NOT FIT  {patch}: {why}\n    " + said.replace("\n", "\n    "))
    for patch, _ in source["patches"]:
        if patch not in [f[0] for f in failed]:
            print(f"fits          {patch}")
    if not failed:
        print("To take it, put this line in upstream.tsv, raise number in app.tsv, build and try the app:\n" +
              "\t".join([source["kind"], name, ref if source["kind"] == "file" else source["url"], version, pin]))
    return bool(failed)


# ---- languages ----
def languages(folder, url, key, out):
    """The list a release build looks at (docs/LANGUAGES.md): each language file
    of the folder, then the signature, with the key updates are signed with."""
    lines = ["bird-languages\t1"]
    for path in sorted(folder.glob("*.birdlang")):
        data = path.read_bytes()
        need(re.fullmatch(r"[a-z]{2,3}", path.stem) and data[:8] == b"BIRDLANG", f"{path.name} is not a language file")
        lines.append("\t".join(["language", path.stem, str(len(data)), hashlib.sha256(data).hexdigest(),
                                url.rstrip("/")+"/"+path.name]))
    need(len(lines) > 1, "no language file in the folder")
    lines.append(f"end\t{len(lines) - 1}")
    text = ("\n".join(lines) + "\n").encode()
    out.write_bytes(text + signature(text, key))


# ---- the store's list ----
def catalogue(folder, url, out):
    """One static file. Every line but the first is found by its app's id."""
    apps = {}
    for path in sorted(folder.glob("*.birdapp")):
        app = read(path)
        need(path.name == f"{app['id']}-{app['number']}.birdapp", f"{path.name} should carry its id and number")
        if app["id"] not in apps or int(apps[app["id"]][0]["number"]) < int(app["number"]):
            apps[app["id"]] = app, path
    lines = ["bird-catalogue\t1"]
    for app, path in sorted(apps.values(), key=lambda a: a[0]["name"].upper()):
        lines.append("\t".join(["app", app["id"], app["number"], app["version"], str(path.stat().st_size),
                                hashlib.sha256(path.read_bytes()).hexdigest(), app["name"], app["about"],
                                app["row"][0][0], app["license"], url.rstrip("/")+"/"+path.name]))
        if "job" in app:
            lines.append("\t".join(["job", app["id"], app["job"], app["pick"]]))
        lines += ["\t".join(["needs", app["id"], *v]) for v in app["needs"]]
        lines += ["\t".join(["get", app["id"], *v]) for v in app["get"]]
    lines.append(f"end\t{len(lines) - 1}")
    out.write_text("\n".join(lines) + "\n")


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("check", "pack", "show", "build", "try", "pins", "catalogue", "languages"))
    ap.add_argument("words", nargs="*")
    args = ap.parse_args(argv)
    sizes = dict(check=(1,), pack=(3, 4), show=(1, 2), build=(3,), pins=(0,), catalogue=(3,), languages=(4,))
    sizes["try"] = (3, 4)
    if len(args.words) not in sizes[args.command]:
        ap.error("wrong number of words for " + args.command)
    w = args.words
    try:
        if args.command == "check":
            show(load(Path(w[0])))
        elif args.command == "pack":
            show(pack(Path(w[0]), w[1], Path(w[2]), w[3] if w[3:] else None))
        elif args.command == "show":
            show(read(Path(w[0]), *w[1:]))
            print("whole" + (", signed by that key" if w[1:] else ", signature not checked"))
        elif args.command == "build":
            print(build(w[0], str(Path(w[1]).resolve()), Path(w[2]).resolve()))
        elif args.command == "try":
            return int(attempt(w[0], w[1], w[2], w[3] if w[3:] else None))
        elif args.command == "pins":
            for path in sorted(APPS.glob("*/upstream.tsv")):
                for s in upstream(path.parent.name):
                    print("\t".join([path.parent.name, s["kind"], s["name"], s["url"], s["version"], s["pin"],
                                     str(len(s["patches"]))]))
        elif args.command == "languages":
            languages(Path(w[0]), w[1], w[2], Path(w[3]))
        else:
            catalogue(Path(w[0]), w[1], Path(w[2]))
    except (Bad, OSError, subprocess.CalledProcessError) as error:
        print(f"app.py: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
