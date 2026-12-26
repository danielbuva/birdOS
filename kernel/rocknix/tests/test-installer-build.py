#!/usr/bin/env python3
"""The installer makes the very card that the page makes, from the same link and from its short code."""
import functools
import hashlib
import http.server
import json
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import os
import gzip

ROOT = Path(__file__).resolve().parents[3]
for tool in ("go", "node"):
    if not shutil.which(tool):
        print(f"SKIP: needs {tool}")
        sys.exit(77)
rng = random.Random(11)

# The page's own scripts, and what they need of a browser.
PAGE = """
globalThis.location = {hash: '', origin: 'null', pathname: '/', href: ''};
globalThis.history = {state: null, replaceState(s) { this.state = s; }};
globalThis.localStorage = {getItem: () => null, setItem() {}, removeItem() {}};
const {readFileSync, writeFileSync} = require('node:fs');
%s
const [dir, out] = process.argv.slice(2), json = f => JSON.parse(readFileSync(dir + '/' + f));
const plan = json('card/card.json'), codes = json('codes.json');
(async () => {
  const say = [];
  for (const [n, link] of json('links.json').entries()) {
    const B = birdBuild.make(json('catalog.json'), json('apps.json'));
    B.image = plan;
    B.start();
    if (!B.arrive(link)) { say.push(null); continue; }
    const S = B.S, packs = B.parts(), apps = [...S.apps].filter(id => plan.apps[id] && B.pkgs[id]).sort();
    // As compose() in site/app.js.
    const texts = {choices: birdPlans.choiceFile(Object.keys(plan.packs), packs, B.hidden()), tiles: S.tiles.join(' ') + '\\n',
      language: S.start, look: apps.includes(S.look) ? S.look : '', ...B.words()};
    let file = '';
    try {
      texts.list = birdCompose.apps(plan, apps);
      const chosen = packs.concat(apps.map(id => 'app:' + id), [...S.langs].map(c => 'lang:' + c));
      const read = async f => new Uint8Array(readFileSync(dir + '/card/' + f)).buffer;
      file = out + '/' + n + '.gz';
      writeFileSync(file, Buffer.from(await (await birdCompose.compose(plan, chosen, texts, read)).arrayBuffer()));
    } catch (e) { file = ''; }
    const code = birdCode.encode(B.text(), codes);
    // The order of hidden rows means nothing, so the codes are compared.
    if (code && birdCode.encode(birdCode.decode(code, codes), codes) !== code) throw new Error(code + ' is ' + birdCode.decode(code, codes) + ', not ' + B.text());
    say.push({text: B.text(), code, file});
  }
  writeFileSync(out + '/said.json', JSON.stringify(say));
})();
"""


def card(page, catalog, apps):
    """A card plan with every choice in it. The pieces are tiny and hold nothing real."""
    (page/"card").mkdir()
    packs = [c["part"] for c in catalog["offer"]["choices"]] + list(catalog["offer"]["shared"])
    names = packs + [f"app:{a}" for a in apps] + [f"lang:{c}" for c in catalog["menu"]["languages"]]
    plain, at, places = bytearray(rng.randbytes(1 << 18)), 64, {}
    for n in names:
        entries = [at + 32*i for i in range(3)]
        places[n] = {"entries": entries, "bits": [200_000, 9*len(places) + 3, 7]}
        at += 128
    plan = {"schema": 1, "name": "v1", "packs": {p: places[p] for p in packs}, "parts": []}
    plan["apps"] = {a: {**places[f"app:{a}"], "lines": [f"app\t{a}\t1", *(f"row\t{a}\ttools.x\tROW {i}" for i in range(rng.randrange(1, 3)))]} for a in apps}
    plan["languages"] = {c: places[f"lang:{c}"] for c in catalog["menu"]["languages"]}
    for key, start, size in (("choices", 100_000, 4096), ("tiles", 105_000, 128), ("language", 106_000, 32), ("list", 110_000, 32768), ("look", 107_000, 32),
                             ("home", 107_100, 16), ("buttons", 107_200, 16), ("letters", 107_300, 16)):
        plan[key] = [start, size]

    def part(body, raw, **more):
        name = f"{len(plan['parts']):03}.{'bin' if 'at' in more else 'gz'}"
        (page/"card"/name).write_bytes(body)
        plan["parts"].append({"file": name, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(), "raw": raw, **more})
    part(bytes(plain), len(plain), at=0)
    for n in names:
        part(gzip.compress(rng.randbytes(500)), 500, pack=n)
    plan["raw"] = sum(p["raw"] for p in plan["parts"])
    body = json.dumps(plan).encode()
    (page/"card/card.json").write_bytes(body)
    catalog["offer"]["download"] = {"release": "v1", "sha256": hashlib.sha256(body).hexdigest()}


def links(catalog, apps):
    menu, offer = catalog["menu"], catalog["offer"]
    ids = [o["id"] for o in catalog["options"]] + [c["id"] for c in offer["choices"]]*3 + offer["hidden"] + ["nothing"]
    roots, rows = [r["id"] for r in menu["roots"]], [r["id"] for r in menu["rows"]]
    some = lambda all_, n: rng.sample(all_, min(len(all_), rng.randrange(n)))
    out = [f"#p={p['id']}" for p in catalog["presets"]] + ["#p=gone", "#p=standard&tiles=play,quit", "#p=standard&name=Tangi%20%26%20me"]
    for _ in range(80):
        q = {"add": some(ids, 9), "del": some(ids, 9), "apps": some(apps, rng.choice((4, 20, 70))), "hide": some(rows, 6), "lang": some(menu["languages"], 3)}
        if rng.random() < .3:
            free = [r for r in roots if r not in menu["fixed"]]
            q["tiles"] = rng.sample(menu["fixed"] + rng.sample(free, len(menu["tiles"]) - len(menu["fixed"])), len(menu["tiles"]))
        q["look"] = [a for a in q["apps"] if a in offer["looks"]][:1]
        q["start"] = q["lang"][:1]
        q["home"] = some(["games", "systems", "none"], 2)
        q["buttons"] = some([c["id"] for c in menu["controllers"]] + ["none"], 3)[:1]
        q["letters"] = some(["plain", "colour", "purple", "no-letters", "none"], 3)[:1]
        out.append("#p=" + rng.choice(catalog["presets"])["id"] + rng.choice(("", "&own=1")) + "".join(f"&{k}={','.join(v)}" for k, v in q.items() if v))
    out += [f"#p=standard&buttons={c['id']}&letters={s}" for c in menu["controllers"] for s in c["styles"]]
    # A part leaves only when a link names all that it covers.
    for c in offer["choices"]:
        out += [f"#p=full&del={','.join(c['covers'])}", f"#p=full&del={c['covers'][0]}"]
    return out


def unpacked(path):
    return gzip.decompress(Path(path).read_bytes())


def main():
    subprocess.run([sys.executable, "-B", ROOT/"configurator/build-codes.py", "--check"], check=True)
    with tempfile.TemporaryDirectory() as name:
        work = Path(name)
        page, js, go = work/"page", work/"js", work/"go"
        for d in (page, js, go):
            d.mkdir()
        app = work/"installer"
        subprocess.run(["go", "build", "-o", app, "."], cwd=ROOT/"converter", env={**os.environ, "CGO_ENABLED": "0", "GOTOOLCHAIN": "local"}, check=True)
        catalog = json.loads((ROOT/"site/catalog.json").read_text())
        apps = sorted({p.parent.name for p in ROOT.glob("apps/*/app.tsv")} & {i[5:] for i in json.loads((ROOT/"site/codes.json").read_text())["items"] if i.startswith("apps ")})
        apps = [a for a in apps if not catalog["offer"]["looks"].get(a, {}).get("off")]
        card(page, catalog, apps)
        meta = {a: {"name": a, "about": "", "needs": [], "rows": [["tools.x", "X"]], **({"menu": 1} if a in catalog["offer"]["looks"] else {})} for a in apps}
        all_ = links(catalog, apps)
        for file, value in (("catalog.json", catalog), ("apps.json", meta), ("links.json", all_)):
            (page/file).write_text(json.dumps(value))
        shutil.copy(ROOT/"site/codes.json", page)
        (work/"page.js").write_text(PAGE % "\n".join((ROOT/f"site/{f}.js").read_text() for f in ("plans", "compose", "build", "code")))
        subprocess.run(["node", work/"page.js", page, js], check=True)
        said = json.loads((js/"said.json").read_text())

        class Quiet(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *_):
                pass
        web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=page))
        threading.Thread(target=web.serve_forever, daemon=True).start()
        env = {**os.environ, "BIRD_PAGE": f"http://127.0.0.1:{web.server_port}/", "HOME": name}

        def get(build):
            r = subprocess.run([app, "get", "-build", build, go], env=env, capture_output=True, text=True)
            return r.stdout.strip() if r.returncode == 0 else None
        made = coded = 0
        for link, there in zip(all_, said, strict=True):
            here = get(link)
            if there is None or not there["file"]:
                assert here is None, f"the page refuses {link}, the installer doesn't"
                continue
            assert here, f"the installer refuses {link}"
            assert unpacked(here) == unpacked(there["file"]), f"another card from {link}"
            assert get("https://example.org/birdOS/" + there["text"]) == here, there["text"]
            made += 1
            if there["code"]:
                assert get(there["code"]) == here == get(there["code"].lower().replace("0", "o").replace("-", " ")), there["code"]
                assert get(there["code"][:-1] + ("2" if there["code"][-1] != "2" else "3")) is None
                coded += 1
        web.shutdown()
        assert made > 70 and coded == made, (made, coded)
        print(f"ok - {made} builds come out the same from the page, the link and the code, {len(all_) - made} are refused by both")


main()
