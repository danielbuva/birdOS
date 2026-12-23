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
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile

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
from image import assemble_files, empty_data  # noqa: E402
from layout import geometry  # noqa: E402

RELEASE = "v0.1.0-alpha.1-i0000000"
PACKS = f"Bird/runtime/{RELEASE}/packs"
CHOICES = "Bird/choices.txt"
TILES = "Bird/state/home-tiles"
APPS = "Bird/apps"
NODE = r"""
const {readFile, writeFile} = require('node:fs/promises');
const [dir, out, chosen, text, tiles, apps] = process.argv.slice(2);
(async () => {
  const plan = JSON.parse(await readFile(dir + '/card.json'));
  const read = async f => { const b = await readFile(dir + '/' + f); return b.buffer.slice(b.byteOffset, b.byteOffset + b.length); };
  let last = 0, sum = 0;
  const texts = {choices: text, tiles}, ids = apps ? apps.split(',') : [];
  if (plan.apps) texts.list = birdCompose.apps(plan, ids);
  const blob = await birdCompose.compose(plan, (chosen ? chosen.split(',') : []).concat(ids.map(i => 'app:' + i)), texts, read, (n, all) => { last = n; sum = all; });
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
    (work/"uboot.bin").write_bytes(b"not a loader\n"*100)
    data = empty_data(work, "A")
    (data/PACKS).mkdir(parents=True)
    for pack, body in bodies.items():
        (data/PACKS/f"{pack}.birdpack").write_bytes(body)
    (data/PACKS).parent.joinpath("SYSTEM").write_bytes(rng.randbytes(4 << 20))
    (data/CHOICES).write_bytes(b" "*4095 + b"\n")
    (data/TILES).parent.mkdir(parents=True, exist_ok=True)
    (data/TILES).write_bytes(b" "*127 + b"\n")
    # Two apps, signed with a throwaway key.
    spec = importlib.util.spec_from_file_location("app", ROOT/"tools/apps/app.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    subprocess.run(["openssl", "genrsa", "-out", work/"key", "2048"], check=True, stderr=subprocess.DEVNULL)
    (data/APPS).mkdir(parents=True)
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
        tool.pack(source, work/"key", data/APPS/f"{app}-3.birdapp")
    (data/APPS/"installed.tsv").write_bytes(b" "*8191 + b"\n")
    parts = geometry("A", (144 + 2048)*2048)
    assemble_files(work, parts, work/"full.img", host_fs=True, grow=True)

    card_parts.CHUNK = 2 << 20  # make several parts of one pack
    plan = card_parts.split(work/"full.img", work/"parts", "birdOS-fixture", PACKS, CHOICES, TILES, APPS)
    assert set(plan["packs"]) == set(bodies) and set(plan["apps"]) == {"clock", "radio"}
    assert sum(p["raw"] for p in plan["parts"]) == (work/"full.img").stat().st_size
    (work/"run.js").write_text((ROOT/"site/compose.js").read_text() + NODE)

    def compose(chosen, text="", ok=True, tiles="", apps=()):
        out = work/"chosen.img.gz"
        result = subprocess.run(["node", work/"run.js", work/"parts", out, ",".join(chosen), text, tiles, ",".join(apps)],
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
    blank = compose(bodies, apps=("clock", "radio"))
    assert {k: v for k, v in files(blank).items() if k != APPS + "/installed.tsv"} == {
        k: v for k, v in everything.items() if k != APPS + "/installed.tsv"}
    room, length = plan["list"]
    with open(blank, "rb") as a, open(work/"full.img", "rb") as b:
        assert a.read(room) == b.read(room), "all packs must give the original image"
        assert a.read(length) != b.read(length), "the list of apps is written"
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
        image = compose(chosen, text, tiles=tiles, apps=apps)
        assert handheld_reads(image) == [f"{a} 3 {size_of[a]}" for a in apps]
        want = {k: v for k, v in everything.items()
                if (not k.startswith(PACKS) or Path(k).stem in chosen) and
                (not k.endswith(".birdapp") or Path(k).stem[:-2] in apps)}
        want[APPS + "/installed.tsv"] = files(image)[APPS + "/installed.tsv"]
        want[CHOICES] = hashlib.sha256(text.encode().ljust(4095) + b"\n").hexdigest()
        want[TILES] = hashlib.sha256(tiles.encode().ljust(127) + b"\n").hexdigest()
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
