#!/usr/bin/env python3
"""Choose packs the way the page does and check the card that comes out.

A real layout A image from image.py is cut into parts, joined again by
site/compose.js, and must be the same image when everything is chosen. With
fewer packs it must be a clean exFAT volume with exactly the other files.
"""
import gzip
import hashlib
import importlib.util
import json
import mmap
from pathlib import Path
import random
import runpy
import shutil
import subprocess
import sys
import tempfile
import types

ROOT = Path(__file__).resolve().parents[3]
PROVISION = ROOT/"kernel/rocknix/provision"
sys.path.insert(0, str(PROVISION))


def skip(why):
    print(f"SKIP: {why}")
    sys.exit(77)


if not importlib.util.find_spec("FATtools"):
    skip("FATtools missing")
for tool in ("node", "mksquashfs", "openssl", "clang", "mformat", "fsck.fat", "fsck.exfat", "sfdisk", "bsdcat"):
    if not shutil.which(tool, path="/usr/sbin:/sbin:" + __import__("os").environ["PATH"]):
        skip(f"{tool} missing")

import card_parts  # noqa: E402
import offline  # noqa: E402
import themes  # noqa: E402
sys.path.insert(0, str(ROOT/"kernel/rocknix/tests"))
updates = importlib.import_module("test-offline")
fixture, start_archive, with_late = updates.fixture, updates.archive, updates.with_late
from image import assemble_files, empty_data, put_apps  # noqa: E402
from layout import geometry  # noqa: E402

RELEASE = "v0.1.0-alpha.1-i0000000"
PACKS = f"Bird/runtime/{RELEASE}/packs"
CHOICES = "Bird/choices.txt"
TILES = "Bird/state/home-tiles"
APPS = "Bird/apps"
LANGUAGES = "Bird/languages"
LANGUAGE = "Bird/state/language"
LOOK = "Bird/state/start-look"
WORDS = {"home-style": "systems", "button-layout": "playstation", "button-style": "no-letters"}
NODE = r"""
const {readFile, writeFile} = require('node:fs/promises');
const [dir, out, chosen, text, tiles, apps, lang, fast] = process.argv.slice(2);
(async () => {
  const plan = JSON.parse(await readFile(dir + '/card.json'));
  const read = async f => { const b = await readFile(dir + '/' + f); return b.buffer.slice(b.byteOffset, b.byteOffset + b.length); };
  let last = 0, sum = 0;
  const texts = {choices: text, tiles}, ids = apps ? apps.split(',') : [];
  const codes = lang ? lang.split(',') : [];
  if (tiles.startsWith('quit games')) Object.assign(texts, {home: 'systems', buttons: 'playstation', letters: 'no-letters', testers: 'where key'});
  else Object.assign(texts, {home: '', buttons: '', letters: ''});
  if (plan.languages) texts.language = codes.length === 1 ? codes[0] : '';
  if (plan.apps) texts.list = birdCompose.apps(plan, ids);
  if (plan.look) texts.look = ids.includes('clock') ? 'clock' : ids.includes('xmbird') ? 'xmbird' : '';
  const blob = await birdCompose.compose(plan, (chosen ? chosen.split(',') : []).concat(ids.map(i => 'app:' + i), codes.map(c => 'lang:' + c)), texts, read, (n, all) => { last = n; sum = all; }, fast === 'fast');
  if (last !== sum) throw new Error('progress');
  await writeFile(out, Buffer.from(await blob.arrayBuffer()));
})().catch(e => { console.error(e.message); process.exit(3); });
"""


def files(image):
    """Every file on DATA with its digest, read by walking the directories."""
    with open(image, "rb") as f:
        data, out = card_parts.Data(f), {}

        def walk(prefix, clusters):
            for name, (_, attributes, first, size, flat) in data.listing(clusters).items():
                chain = data.chain(first, size, flat) if size else []
                if attributes & 0x10:
                    walk(f"{prefix}{name}/", chain)
                else:
                    body = b"".join(data.read(data.at(c), data.cluster) for c in chain)[:size]
                    out[prefix+name] = hashlib.sha256(body).hexdigest()
        walk("", data.root_clusters())
        return out


def prefix_digest(image, bytes_):
    digest = hashlib.sha256()
    with image.open("rb") as f:
        while bytes_:
            chunk = f.read(min(1 << 20, bytes_))
            assert chunk, "truncated fixed prefix"
            digest.update(chunk)
            bytes_ -= len(chunk)
    return digest.digest()


def excludes(image, markers):
    if not markers:
        return
    keep = max(map(len, markers)) - 1
    with image.open("rb") as f:
        tail = b""
        while chunk := f.read(1 << 20):
            window = tail + chunk
            assert not any(marker in window for marker in markers), "an unchosen pack is still on the card"
            tail = window[-keep:] if keep else b""


with tempfile.TemporaryDirectory(prefix="bird-card-parts.") as name:
    work = Path(name)
    rng = random.Random(1)
    bodies = {"small": rng.randbytes(5000), "games": rng.randbytes(3 << 20), "books": rng.randbytes((2 << 20) + 1),
              "a-pack-with-a-rather-long-name": rng.randbytes(131072)}
    (work/"boot").mkdir()
    (work/"boot/notice.txt").write_text("fixture\n")
    (work/"boot/bird").mkdir()
    (work/"boot/bird/run-content.sh").write_text("#!/bin/sh\nexit 0\n")
    (work/"boot/bird/core-routes.tsv").write_text("fixture routes must not follow choices\n")
    # A build on BIRD, whose start archive a theme's first start is made from.
    kernel, archive = with_late(start_archive(RELEASE), b"KERNEL")
    fixture(work/"boot/bird-releases"/RELEASE, work/"runtime", RELEASE, ["music"], kernel=kernel, start_archive=archive, speeds=True)
    shutil.copytree(work/"boot/bird-releases"/RELEASE/"extlinux", work/"boot/extlinux")
    (work/"uboot.bin").write_bytes(b"not a loader\n"*100)
    data = empty_data(work, "A")
    (data/PACKS).mkdir(parents=True)
    for pack, body in bodies.items():
        (data/PACKS/f"{pack}.birdpack").write_bytes(body)
    (data/PACKS).parent.joinpath("SYSTEM").write_bytes(rng.randbytes(4 << 20))
    (data/CHOICES).write_bytes(b" "*4095 + b"\n")
    (data/TILES).parent.mkdir(parents=True, exist_ok=True)
    (data/TILES).write_bytes(b" "*127 + b"\n")
    for name in WORDS:
        (data/f"Bird/state/{name}").write_bytes(b" "*15 + b"\n")
    (data/"Bird/state/testers").write_bytes(b" "*511 + b"\n")
    (data/LOOK).write_bytes(b" "*31 + b"\n")
    # Two apps, signed with a throwaway key.
    spec = importlib.util.spec_from_file_location("app", ROOT/"tools/apps/app.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    subprocess.run(["openssl", "genrsa", "-out", work/"key", "2048"], check=True, stderr=subprocess.DEVNULL)
    (work/"packages").mkdir()
    for app in ("clock", "radio"):
        source = work/app
        (source/"LICENSES").mkdir(parents=True)
        (source/"LICENSES/x").write_text("GPL\n")
        (source/"bin").mkdir()
        (source/"bin/x").write_text("#!/bin/sh\n")
        (source/"bin/x").chmod(0o755)
        (source/"noise").write_bytes(rng.randbytes(300000))
        (source/"app.tsv").write_text(
            f"birdapp\t1\nid\t{app}\nnumber\t3\nversion\t1.3\nname\t{app.title()}\nabout\tTest\nlicense\tMIT\n"
            f"source\thttps://example.org/\nstart\tscreen\tbin/x\nrow\ttools\t{app.upper()}\non\tstart\tflag\tbin/x\n")
        tool.pack(source, work/"key", work/"packages"/f"{app}-3.birdapp")
    # And a theme, as the release builds and signs it.
    subprocess.run(["openssl", "genrsa", "-out", work/"build-key", "2048"], check=True, stderr=subprocess.DEVNULL)
    subprocess.run([sys.executable, "-B", ROOT/"tools/apps/card-themes.py", work/"themes",
                    work/"key", work/"build-key", "xmbird", "welcome"], check=True, stdout=subprocess.DEVNULL)
    # With them the program a new card starts with in place of that theme, as the release packs it.
    for name in ("xmbird", "welcome"):
        shutil.copy(work/f"themes/{name}-1.birdapp", work/"packages")
    # A release that lacks it stops.
    release = (ROOT/"tools/system/release.sh").read_text().splitlines()
    check, = [line.strip() for line in release if "along/apps/welcome-$number.birdapp" in line]
    for packed, ends in ((True, 0), (False, 1)):
        (work/"out/along/apps").mkdir(parents=True)
        if packed:
            shutil.copy(work/"themes/welcome-1.birdapp", work/"out/along/apps")
        done = subprocess.run(["bash", "-euc", check], env={"out": str(work/"out"), "number": "1"}, capture_output=True)
        assert done.returncode == ends, (packed, done)
        shutil.rmtree(work/"out")
    public = work/"apps.pub"
    subprocess.run(["openssl", "rsa", "-in", work/"key", "-pubout", "-out", public], check=True, stderr=subprocess.DEVNULL)
    subprocess.run(["openssl", "rsa", "-in", work/"build-key", "-pubout", "-out", work/"build.pub"],
                   check=True, stderr=subprocess.DEVNULL)
    subprocess.run(["openssl", "genrsa", "-out", work/"third-key", "2048"], check=True, stderr=subprocess.DEVNULL)
    subprocess.run(["openssl", "rsa", "-in", work/"third-key", "-pubout", "-out", work/"other.pub"],
                   check=True, stderr=subprocess.DEVNULL)
    try:
        put_apps(work/"packages", work/"other.pub", work/"build.pub", data)
        raise AssertionError("a package of another key went in")
    except ValueError:
        pass
    try:
        put_apps(work/"packages", public, work/"other.pub", data)
        raise AssertionError("a theme of another build key went in")
    except ValueError:
        pass
    update = work/"boot/bird-releases"/RELEASE/"update"
    update.mkdir(exist_ok=True)
    shutil.copyfile(work/"build.pub", update/"trust.pubs")
    shutil.rmtree(data/APPS)
    put_apps(work/"packages", public, work/"build.pub", data)
    (data/LANGUAGES).mkdir(parents=True)
    for code in ("es", "pt"):
        (data/LANGUAGES/f"{code}.birdlang").write_bytes(b"BIRDMENU " + code.encode()*400)
    (data/LANGUAGE).write_bytes(b" "*15 + b"\n")
    parts = geometry("A", (144 + 2048)*2048)
    assemble_files(work, parts, work/"full.img", host_fs=True, grow=True)

    card_parts.CHUNK = 2 << 20  # make several parts of one pack
    plan = card_parts.split(work/"full.img", work/"parts", RELEASE, PACKS, CHOICES, TILES, APPS, LANGUAGES, LANGUAGE,
                            unsigned_fixture=True)
    assert set(plan["languages"]) == {"es", "pt"}
    assert set(plan["packs"]) == set(bodies) and set(plan["apps"]) == {"clock", "radio", "xmbird"}
    assert plan["apps"]["xmbird"]["menu"] == "1" and "menu" not in plan["apps"]["clock"]
    assert sum(p["raw"] for p in plan["parts"]) == (work/"full.img").stat().st_size
    (work/"run.js").write_text((ROOT/"site/compose.js").read_text() + NODE)

    def compose(chosen, text="", ok=True, tiles="", apps=(), lang="", fast=False):
        out = work/"chosen.img.gz"
        result = subprocess.run(["node", work/"run.js", work/"parts", out, ",".join(chosen), text, tiles, ",".join(apps), lang, "fast" if fast else ""],
                                capture_output=True, text=True)
        assert (result.returncode == 0) == ok, result.stderr
        if not ok:
            return result.stderr
        # libarchive is what Raspberry Pi Imager reads downloads with.
        with open(work/"chosen.img", "wb") as f:
            subprocess.run(["bsdcat", out], stdout=f, check=True)
        assert (work/"chosen.img").stat().st_size == plan["raw"]
        return work/"chosen.img"

    everything = files(work/"full.img")
    blank = compose(bodies, apps=("clock", "radio", "xmbird"), lang="es,pt")
    # The package a new card's first start is made from is on no card.
    assert not any("welcome-1" in k for k in files(blank))
    everything.pop(next(k for k in everything if k.endswith("/welcome-1.birdapp")))
    assert set(plan["unused"]) == {"app:welcome"}
    written = (APPS + "/installed.tsv", LOOK)
    assert {k: v for k, v in files(blank).items() if k not in written} == {
        k: v for k, v in everything.items() if k not in written}
    room, length = plan["list"]
    # The image as it is, but for that package: its entries, blocks and bytes.
    shutil.copyfile(work/"full.img", work/"expected.img")
    gone = plan["unused"]["app:welcome"]
    with open(work/"expected.img", "r+b") as f:
        def poke(at, change):
            f.seek(at)
            byte = f.read(1)[0]
            f.seek(at)
            f.write(bytes([change(byte)]))
        for offset in gone["entries"]:
            poke(offset, lambda byte: byte & 0x7f)
        base, start_bit, count = gone["bits"]
        for bit in range(start_bit, start_bit + count):
            poke(base + bit//8, lambda byte, bit=bit: byte & ~(1 << bit % 8) & 255)
    with open(work/"expected.img", "r+b") as f, mmap.mmap(f.fileno(), 0) as image:
        body = (work/"packages/welcome-1.birdapp").read_bytes()
        at = image.find(body)
        assert at > 0 and image.find(body, at+1) < 0
        image[at:at+len(body)] = bytes(len(body))
    with open(blank, "rb") as a, open(work/"expected.img", "rb") as b:
        changed = sorted([plan["list"], plan["look"]])
        for at, size in changed:
            assert a.read(at - a.tell()) == b.read(at - b.tell()), "all packs must give the original image"
            assert a.read(size) != b.read(size), "the list of apps and the look are written"
        while x := a.read(1 << 20):
            assert x == b.read(1 << 20), "all packs must give the original image"
    print("ok - every pack chosen gives the original image back")

    start = parts["DATA"].start*512
    fixed = prefix_digest(work/"full.img", start)
    header = (ROOT/"tools/system/bird-app.h").as_posix()
    (work/"read.c").write_text(f'''#define _GNU_SOURCE
#include "{header}"
int main(void) {{
    static char list[APP_LIST_TEXT + 1];
    unsigned long number;
    uint64_t bytes;
    if (!app_list(list)) return 1;
    for (char *id = strtok((char[]){{"clock radio"}}, " "); id; id = strtok(NULL, " "))
        if (app_find(list, id, &number, &bytes)) printf("%s %lu %llu\\n", id, number, (unsigned long long)bytes);
    return 0;
}}''')
    subprocess.run(["clang", f'-DDATA="{work}/card"', "-Wno-unused-function", "-o", work/"read", work/"read.c"], check=True)
    (work/"card/Bird/apps").mkdir(parents=True)

    def handheld_reads(image):
        """The list as the starter on the handheld reads it."""
        with open(image, "rb") as f:
            view = card_parts.Data(f)
            (_, _, _, size, _), chain = view.find(APPS + "/installed.tsv")
            (work/"card/Bird/apps/installed.tsv").write_bytes(view.read(view.at(chain[0]), size))
        return subprocess.run([work/"read"], check=True, capture_output=True, text=True).stdout.split("\n")[:-1]

    size_of = {a: (data/APPS/f"{a}-3.birdapp").stat().st_size for a in ("clock", "radio")}
    for chosen in ([], ["games"], ["books", "small"], ["a-pack-with-a-rather-long-name"]):
        text = "choices " + " ".join(chosen) + "\n"
        tiles = "quit " + " ".join(chosen) + "\n"
        apps = ["radio"] if "books" in chosen else ["clock", "radio"] if "games" in chosen else []
        lang = "es" if "games" in chosen else ""
        image = compose(chosen, text, tiles=tiles, apps=apps, lang=lang)
        assert handheld_reads(image) == [f"{a} 3 {size_of[a]}" for a in apps]
        want = {k: v for k, v in everything.items()
                if (not k.startswith(PACKS) or Path(k).stem in chosen) and
                (not k.endswith(".birdapp") or Path(k).stem[:-2] in apps) and
                (not k.endswith(".birdlang") or Path(k).stem == lang)}
        want[APPS + "/installed.tsv"] = files(image)[APPS + "/installed.tsv"]
        want[CHOICES] = hashlib.sha256(text.encode().ljust(4095) + b"\n").hexdigest()
        want[TILES] = hashlib.sha256(tiles.encode().ljust(127) + b"\n").hexdigest()
        want[LOOK] = hashlib.sha256((b"clock" if "clock" in apps else b"").ljust(31) + b"\n").hexdigest()
        for name, word in WORDS.items():
            want[f"Bird/state/{name}"] = hashlib.sha256((word if "games" in chosen else "").encode().ljust(15) + b"\n").hexdigest()
        want["Bird/state/testers"] = hashlib.sha256((b"where key" if "games" in chosen else b"").ljust(511) + b"\n").hexdigest()
        want[LANGUAGE] = hashlib.sha256(lang.encode().ljust(15) + b"\n").hexdigest()
        assert files(image) == want, chosen
        assert prefix_digest(image, start) == fixed, "choice changed the raw prefix or the BIRD boot volume"
        excludes(image, [body[:4096] for pack, body in bodies.items() if pack not in chosen])
        # bird-grow changes only the size, so check DATA as it is written.
        with open(image, "rb") as f, open(work/"data.check", "wb") as out:
            f.seek(start)
            shutil.copyfileobj(f, out, 1 << 20)
        check = subprocess.run(["fsck.exfat", "-n", work/"data.check"], capture_output=True, text=True)
        assert check.returncode == 0 and "clean" in check.stdout, check.stdout + check.stderr
    print("ok - chosen packs give a clean card with the same whole BIRD, routes and SYSTEM")

    # The look to start with is in the first start already, with the very files
    # that themes.py would write on the handheld.
    bird = parts["BIRD"]
    def boot_drive(image, name):
        with open(image, "rb") as f, open(work/name, "wb") as out:
            f.seek(bird.start*512)
            out.write(f.read(bird.length*512))
        subprocess.run(["fsck.fat", "-n", work/name], check=True, stdout=subprocess.DEVNULL)
        shutil.rmtree(work/"seen", ignore_errors=True)
        (work/"seen").mkdir()
        subprocess.run(["mcopy", "-i", work/name, "-s", "::*", work/"seen"], check=True)
        return {p.relative_to(work/"seen").as_posix(): p.read_bytes() for p in (work/"seen").rglob("*") if p.is_file()}
    before = boot_drive(work/"full.img", "bird.before")
    seen = boot_drive(compose([], apps=["xmbird"]), "bird.after")
    assert themes.chosen(work/"seen") == ("xmbird", "1") and offline.selected(work/"seen"/offline.SELECTOR) == RELEASE
    made = f"{offline.THEMES}/{RELEASE}/xmbird-1.cpio.gz"
    subprocess.run(["unsquashfs", "-quiet", "-no-progress", "-d", work/"look", work/"packages/xmbird-1.birdapp"],
                   check=True, stdout=subprocess.DEVNULL)
    head, late = offline.apart(archive)
    assert late and seen.pop(made) == offline.together(
        themes.with_theme(head, themes.early(work/"look", "xmbird", "1", work/"build.pub")), late)
    assert "welcome" not in plan["first"]["looks"], "a card without the mark greets nobody"
    selector = seen.pop(offline.SELECTOR)
    assert selector.replace(made.encode(), f"bird-releases/{RELEASE}/{themes.ARCHIVE}".encode()) == before.pop(offline.SELECTOR)
    assert seen == before, "something else on the boot drive changed"
    # The faster card speed is the build's other start file, and nothing else on the card changes.
    start_files = work/"boot/bird-releases"/RELEASE
    usual, other = ((start_files/name).read_bytes() for name in (offline.SELECTOR, offline.FASTER[offline.SELECTOR]))
    assert usual != other and offline.CARD_FAST in other.split()
    ours = f"bird-releases/{RELEASE}/{themes.ARCHIVE}".encode()
    for apps in ([], ["xmbird"]):
        slow = boot_drive(compose([], apps=apps), "bird.usual")
        with open(work/"chosen.img", "rb") as f:
            slow_image = hashlib.sha256(f.read()).hexdigest()
        fast = boot_drive(compose([], apps=apps, fast=True), "bird.fast")
        with open(work/"chosen.img", "rb") as f:
            assert hashlib.sha256(f.read()).hexdigest() != slow_image
        for card, signed_start in ((slow, usual), (fast, other)):
            assert card.pop(offline.SELECTOR) == signed_start.replace(ours, made.encode() if apps else ours)
        assert slow == fast, "the card speed changed another file"
    check = runpy.run_path(str(ROOT/"configurator/check-card.py"))["check"]
    def checked(change):
        shutil.rmtree(work/"checked", ignore_errors=True)
        shutil.copytree(work/"parts", work/"checked")
        other_plan = json.loads(json.dumps(plan))
        change(other_plan)
        raw = json.dumps(other_plan).encode()
        (work/"checked/card.json").write_bytes(raw)
        return check(work/"checked", dict(choices=[dict(part=p) for p in plan["packs"]], cleared=["xmbird"],
                                          download=dict(release=RELEASE, sha256=hashlib.sha256(raw).hexdigest())))
    checked(lambda p: None)
    for change in (lambda p: p.pop("fast"), lambda p: p["first"]["looks"]["xmbird"].pop("fast"),
                   lambda p: p["fast"][0].__setitem__(0, p["fast"][0][0] + 1), lambda p: p["fast"][0].__setitem__(1, "313030"),
                   lambda p: p["first"]["looks"]["xmbird"]["fast"][0].__setitem__(0, p["fast"][0][0])):
        try:
            checked(change)
        except SystemExit as error:
            assert "speed" in str(error), error
        else:
            raise AssertionError("a damaged card speed passed")
    print("ok - the faster card speed is the build's other start file, with and without a look")
    assert "" not in plan["first"]["looks"], "our own menu needs no archive without a note"
    # A note of Home goes into every start, and our own menu gets an archive for it.
    note = b"games\n"
    (work/"state/Bird/state").mkdir(parents=True)
    (work/"state"/themes.HOME_SETTING).write_bytes(note)
    # A new card's mark: the welcome's program is made only for such a card.
    (work/"state/Bird/state/welcome").write_text("1\n")
    subprocess.run(["unsquashfs", "-quiet", "-no-progress", "-d", work/"start", work/"packages/welcome-1.birdapp"],
                   check=True, stdout=subprocess.DEVNULL)
    program = themes.early(work/"start", "welcome", "1", work/"build.pub")
    import first_start  # noqa: E402
    with open(work/"full.img", "rb") as f:
        noted, pieces, _ = first_start.first_starts(
            f, RELEASE, [(work/"packages/xmbird-1.birdapp", dict(id="xmbird", number="1"))], work/"state",
            (work/"packages/welcome-1.birdapp", dict(id="welcome", number="1")))
    whole = {look: b"".join(pieces[key] if key else bytes(size) for key, size in row["pieces"])
             for look, row in noted["looks"].items()}
    assert whole[""] == offline.together(themes.with_home(head, note), late)
    files_ = themes.early(work/"look", "xmbird", "1", work/"build.pub") | {themes.HOME_FILE: note}
    assert whole["xmbird"] == offline.together(themes.with_theme(head, files_), late)
    assert whole["welcome"] == offline.together(themes.with_theme(head, program | {themes.HOME_FILE: note}), late)
    # The page puts that program in the chosen look's place on every such card.
    noted["files"] = {}
    for key, raw in pieces.items():
        body = gzip.compress(raw, 9, mtime=0)
        (work/f"parts/first-{key}.gz").write_bytes(body)
        noted["files"][key] = dict(file=f"first-{key}.gz", bytes=len(body), raw=len(raw),
                                   sha256=hashlib.sha256(body).hexdigest())
    (work/"parts/card.json").write_text(json.dumps(plan | dict(first=noted)))
    boot_drive(compose([], apps=["xmbird"]), "bird.greets")
    assert themes.welcoming(work/"seen") and themes.chosen(work/"seen") is None
    assert offline.selected(work/"seen"/offline.SELECTOR) == RELEASE
    (work/"parts/card.json").write_text(json.dumps(plan))
    print("ok - the chosen look is in the very first start, as the handheld would write it")

    assert "isn't in this version" in compose(["nothing"], ok=False)
    assert "Too many" in compose([], "x"*5000, ok=False)
    assert "Too many" in compose([], tiles="x"*129, ok=False)
    victim = next(p for p in plan["parts"] if p.get("pack") == "games")
    body = bytearray((work/"parts"/victim["file"]).read_bytes())
    body[50] ^= 1
    (work/"parts"/victim["file"]).write_bytes(body)
    assert "damaged" in compose(["games"], ok=False)
    compose(["books"])  # never fetched, so its damage does not matter
    print("ok - unknown packs, long choices and damaged parts are refused")


def extract(image, out):
    """Copy the DATA volume of a card image into a folder."""
    with open(image, "rb") as f:
        data = card_parts.Data(f)

        def walk(folder, clusters):
            folder.mkdir(exist_ok=True)
            for name, (_, attributes, first, size, flat) in data.listing(clusters).items():
                chain = data.chain(first, size, flat) if size else []
                if attributes & 0x10:
                    walk(folder/name, chain)
                    continue
                with open(folder/name, "wb") as to:
                    for i, cluster in enumerate(chain):
                        block = data.read(data.at(cluster), data.cluster)[:size - i*data.cluster]
                        # Storage is mostly zeros. Keep the copy sparse.
                        to.write(block) if block.strip(b"\0") else to.seek(len(block), 1)
                    to.truncate(size)
        walk(out, data.root_clusters())


# The same path with a signed build: sign it with parts, make the image the way
# a release would, choose in the page's code, and hand the card that comes out to
# the updater.
import image as imager  # noqa: E402
from layout import STORAGE  # noqa: E402

planner = runpy.run_path(str(ROOT/"tools/system/alpha-parts.py"))
catalog = runpy.run_path(str(ROOT/"configurator/build-catalog.py"))
offer = catalog["offer"](catalog["build_model"]())
packed = {name for name, row in planner["PARTS"].items() if row[0]}
PARTS = {name: sorted(set(row[2]) & packed)
         for name, row in planner["PARTS"].items() if name in packed}
choices = offer["choices"]
shared = set(offer["shared"])
assert {row["part"] for row in choices} | shared == packed
EXTRA = "experimental-fixture"
assert EXTRA not in PARTS

def without(name):
    """A dependent cannot stay if one of its prerequisites was left out."""
    wanted = set(PARTS) - {name}
    wanted -= {part for part in wanted if name in offline.closure(PARTS, {part})}
    return sorted(offline.closure(PARTS, wanted - shared))

with tempfile.TemporaryDirectory(prefix="bird-card-signed.") as name:
    work = Path(name)
    key, pub = work/"key", work/"key.pub"
    subprocess.run(["openssl", "genrsa", "-out", key, "3072"], check=True, capture_output=True)
    subprocess.run(["openssl", "pkey", "-in", key, "-pubout", "-out", pub], check=True)

    def signed(release, number, needs, extras=()):
        """A small build with these parts, signed by the command a release uses."""
        bundle = work/release
        fixture(bundle/"boot", bundle/"runtime", release, ["music"])
        shutil.rmtree(bundle/"runtime/packs")
        (bundle/"runtime/components.json").unlink()  # a build with parts has none
        (bundle/"runtime/packs").mkdir()
        for part in needs:
            (bundle/"runtime"/offline.pack_file(part)).write_bytes(f"{part} of {release}\n".encode()*5000)
        layout = work/f"{release}.json"
        layout.write_text(json.dumps({"parts": {
            part: {"packed": True, "requires": wants, "extra": part in extras} for part, wants in needs.items()}}))
        offline.main(["build-sign", "--build", str(number), "--follows", str(number-1),
                      "--packs", str(layout), str(bundle), str(key)])
        return bundle

    first = signed(RELEASE, 1, PARTS)
    seed, loader = work/"seed", work/"loader"
    with seed.open("wb") as f:
        f.truncate(256 << 20)
        f.seek(1080)
        f.write(b"\x53\xefuser settings")
    loader.write_bytes(b"not a loader\n"*100)
    # Only the pinned storage and loader are stand-ins.
    imager.SOURCE_SEED = imager.digest(seed)
    imager.stage_source_loader = lambda source, sha, to, start: shutil.copyfile(source, to)
    (work/"made").mkdir()
    imager.assemble(types.SimpleNamespace(
        layout="A", sectors=(144 + 2048)*2048, boot_mib=imager.BOOT_MIB, signed=pub, build=first, storage=seed,
        fresh_loader=loader, loader_sha256=offline.LOADER, growable=None, output=work/"full.img",
        host_fs=True), work/"made")
    packs = f"Bird/runtime/{RELEASE}/packs"
    plan = card_parts.split(work/"full.img", work/"parts", RELEASE, packs, CHOICES, TILES, None, LANGUAGES, LANGUAGE)
    assert plan["model"] == offline.CONTRACT["model"]
    assert {"es", "pt"} <= set(plan["languages"]), "the signed image carries the menu's languages"
    assert set(plan["packs"]) == set(PARTS)

    # The page's own code writes the choices. Each currently offered part and
    # each shared physical prerequisite is omitted in a signed, disposable
    # image. Shared packs have no row and come only with their consumers.
    (work/"run.js").write_text(
        (ROOT/"site/plans.js").read_text().replace("window.birdPlans", "globalThis.birdPlans")
        + (ROOT/"site/compose.js").read_text() + NODE)
    original = files(work/"full.img")
    # Pack data positions and bitmap bits are the real splitter output.
    spans = {}
    offset = 0
    for piece in plan["parts"]:
        if piece.get("pack") in packed:
            spans.setdefault(piece["pack"], []).append((offset, piece["raw"]))
        offset += piece["raw"]
    assert set(spans) == packed
    fixed_start = geometry("A", (144 + 2048)*2048)["DATA"].start*512
    fixed = prefix_digest(work/"full.img", fixed_start)
    cases = [("all-present", sorted(offline.closure(PARTS, packed-shared)))]
    cases += [("omit-"+name, without(name)) for name in sorted(packed)]
    # Last case will feed the existing signed update/recovery test. Keep one
    # choice with its full dependency closure, when any such choice exists.
    selected = next((n for n in sorted(packed-shared) if PARTS[n]), sorted(packed-shared)[0])
    cases += [("all-omitted", []), ("one-choice", sorted(offline.closure(PARTS, {selected})))]
    for label, chosen in cases:
        text = subprocess.run(["node", "-e", "globalThis.window = globalThis;" + (ROOT/"site/plans.js").read_text()
                               + f";process.stdout.write(birdPlans.choiceFile({json.dumps(sorted(PARTS))}, "
                                 f"{json.dumps(chosen)}, []))"], check=True, capture_output=True, text=True).stdout
        tiles = "play quit\n"
        subprocess.run(["node", work/"run.js", work/"parts", work/"card.img.gz", ",".join(chosen), text,
                        tiles, ""], check=True)
        image_path = work/"card.img"
        with open(image_path, "wb") as f:
            subprocess.run(["bsdcat", work/"card.img.gz"], stdout=f, check=True)
        assert image_path.stat().st_size == plan["raw"]
        actual = files(image_path)
        expected = {path: digest for path, digest in original.items()
                    if not path.startswith(packs+"/") or Path(path).stem in chosen}
        for field, value in (("choices",text), ("tiles",tiles), ("language","")):
            path = {"choices":CHOICES, "tiles":TILES, "language":LANGUAGE}[field]
            size = plan[field][1]
            expected[path] = hashlib.sha256(value.encode().ljust(size-1)+b"\n").hexdigest()
        # Language packs were not selected. Their omission is incidental to
        # this pack test, so don't attribute it to any choice.
        expected = {k:v for k,v in expected.items() if not k.endswith(".birdlang")}
        assert actual == expected, (label, set(actual)^set(expected))
        assert prefix_digest(image_path, fixed_start) == fixed
        with image_path.open("rb") as f:
            for name in packed-set(chosen):
                for at, size in spans[name]:
                    f.seek(at)
                    assert not any(f.read(size)), (label, name, "omitted bytes")
                bitmap, bit, count = plan["packs"][name]["bits"]
                for pos in range(bit, bit+count):
                    f.seek(bitmap + pos//8)
                    assert not f.read(1)[0] & (1 << (pos%8)), (label, name, "allocated cluster")
        print("ok - signed card", label, "retained", len(chosen), "omitted", len(packed-set(chosen)), flush=True)
    flash, data = work/"flash", work/"card-data"
    flash.mkdir()
    bird = geometry("A", (144 + 2048)*2048)["BIRD"].start*512
    subprocess.run(["mcopy", "-i", f"{work/'card.img'}@@{bird}", "-s", "::*", flash], check=True)
    extract(work/"card.img", data)
    held = lambda release: sorted(p.stem for p in (data/f"Bird/runtime/{release}/packs").glob("*.birdpack"))
    assert held(RELEASE) == chosen
    assert offline.installed_build(flash, data, pub)["release"] == RELEASE
    print("ok - the card the page makes from a signed build passes the updater's check")

    # An update holds every part. The card takes the ones it chose, and no part
    # that is new to it and marked extra.
    second = signed("v0.1.0-alpha.2-i1111111", 2, {**PARTS, EXTRA: []}, extras=[EXTRA])
    offline.install_build(flash, data, second, pub)
    release = "v0.1.0-alpha.2-i1111111"
    assert held(release) == chosen, held(release)
    assert offline.installed_build(flash, data, pub)["release"] == release
    offline.accept_build(flash, data, pub)
    assert not (data/f"Bird/runtime/{RELEASE}").exists()
    assert (data/STORAGE).stat().st_size == 256 << 20
    print("ok - that card updates with the parts it chose")
