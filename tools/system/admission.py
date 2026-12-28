"""Read back a trusted local native build before pinning its private OS contract.

Not an input format: never read these sidecars or unpack SYSTEM from delivery
media. Only the resulting small measurement enters the existing signed body.
"""
import hashlib
import json
from pathlib import Path
import re
import runpy
import stat
import subprocess
import tempfile

import components
import languages
import selection
import split

HERE = Path(__file__).resolve().parent
CORES = "usr/lib/libretro"
PSP = "usr/config/ppsspp/assets/lang"
DEFAULTS = "usr/share/ppsspp-defaults"
KO = "usr/lib/koreader"
MENU = KO + "/frontend/ui/language.lua"
GETTEXT = KO + "/frontend/gettext.lua"
MAIN = KO + "/reader.lua"
START = "usr/bin/start_ppsspp.sh"
OPENBOR = "usr/bin/start_OpenBOR.sh"
APPS = {"usr/bin/retroarch", "usr/lib/libretroarch-media.so", "usr/bin/mpv", "usr/bin/bird-kiosk"}
STANDALONE = {f"usr/bin/{name}" for name in (
    "ppsspp", "OpenBOR", "oga_controls", "control-gen", "gptokeyb", "list-guid",
)} | {"usr/lib/inputfilter.so"}
NATIVE = APPS | STANDALONE | {
    "usr/bin/bird-scope", "usr/bin/bird-gain", "usr/bin/bird-standby", KO + "/luajit",
    "usr/lib/ld-linux-aarch64.so.1", "usr/lib/libc.so.6",
}
EXCLUDED = {
    "usr/lib32", "usr/lib/ld-linux-armhf.so.3", "usr/lib/compat",
    "usr/bin/box86", "usr/bin/box64",
    "usr/bin/bash-x86", "usr/bin/bash-x64", "usr/lib/libdrastouch.so",
    "usr/config/drastic", "usr/config/PortMaster",
    "usr/bin/start_drastic.sh", "usr/bin/start_portmaster.sh", "usr/lib/bird-portmaster",
}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def fingerprint(obj):
    return sha(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode())


def graph(providers):
    """No new list of cores, provider identifiers or selectable languages."""
    catalog = components.CATALOG.read_bytes()
    lock = (HERE / "cores.lock").read_bytes()
    cores = {row[1] for row in map(str.split, lock.decode().splitlines()) if row[3] == "."}
    expected = {f"{CORES}/{core}_libretro.{ext}" for core in cores for ext in ("so", "info")}
    require(set(providers) == expected | {"usr/bin/mpv"}
            and json.loads(catalog)["source"]["languages"].keys() == languages.CATALOGS.keys(),
            "review source provider or language graph")
    return fingerprint(dict(catalog=sha(catalog), providers=providers, locks=sha(lock),
                            languages=languages.CATALOGS, hidden=sorted(languages.HIDDEN_READER),
                            legacy=sorted(languages.LEGACY_READER),
                            sources={name: sha((HERE / name).read_bytes()) for name in (
                                "sources", "reader.sources", "providers.sources", "languages.py", "reader-catalogs.lua",
                                "reader.sh", "reader.patch", "install-providers.sh", "apps.sh", "console.sh",
                                "cores.sh", "image.sh", "admission.py",
                                "x86-libs.sh", "x86.tsv", "x86.lock", "portmaster-tools.sh", "sdl-resolution.c")}))


def check_languages(root, files, spec):
    reader, psp = languages.selection(spec) or languages.selection(",".join(languages.CATALOGS))
    visible = reader - languages.HIDDEN_READER
    catalogs = reader - {"C"}
    if spec == "all":
        visible.add("vi_VN")
        catalogs.update(languages.LEGACY_READER)
    if "vi" in reader:
        catalogs.add("vi_VN")
    expected = {f"{KO}/l10n/{key}/koreader.lj" for key in catalogs}
    ini = {f"{PSP}/{key}.ini" for key in psp}
    require({p for p in files if p.startswith(PSP + "/") and p.endswith(".ini")} == ini
            and all(files[p][0] for p in ini), "incorrect PPSSPP repertoire or English fallback")
    require({p for p in files if p.startswith(KO + "/l10n/") and p.endswith((".lj", ".po"))} == expected,
            "incorrect compiled reader repertoire")
    for path in expected:
        with (root / path).open("rb") as stream:
            require(stream.read(4) == b"\x1bLJ\x02" and files[path][0] > 4, "expected a LuaJIT catalog")
    if "vi" in reader:
        require(files[KO + "/l10n/vi/koreader.lj"] == files[KO + "/l10n/vi_VN/koreader.lj"],
                "reader saved-language alias differs")
    menu = languages.MENU_ITEM.findall((root / MENU).read_text())
    require(sorted(menu) == sorted(visible), "incorrect visible reader languages")
    gettext = (root / GETTEXT).read_text()
    require("if _.changeLang(lang_locale) == false then lang_locale = 'C' end" in (root / MAIN).read_text()
            and 'GetText.getPlural = nil\n    GetText.current_lang = "C"' in gettext
            and 'loadfile("/usr/lib/koreader/l10n/" .. new_lang .. "/koreader.lj", "b")' in gettext
            and 'SOURCE_DIR="/usr/share/ppsspp-defaults"' in (root / START).read_text().splitlines(),
            "missing reader or PPSSPP fallback")
    return fingerprint({p: files[p] for p in expected | ini | {MAIN, MENU, GETTEXT, START}})


def check_inputs(folder, files, providers):
    """Compare to independent builder outputs, not just the projected image."""
    origins = {f"cores/{pack}/{p}": p for p, pack in providers.items() if pack.startswith("core-")}
    for prefix, paths in (("apps/root", APPS), ("reader/root", {KO + "/luajit"}),
                          ("native-apps/root", STANDALONE | {START, OPENBOR})):
        origins.update({prefix + "/" + p: p for p in paths})
    _, psp = languages.selection(",".join(languages.CATALOGS))
    for key in psp:
        path = f"{PSP}/{key}.ini"
        origins["native-apps/root/" + path] = path
    receipt = folder / "provider-inputs.sha256"
    require(stat.S_ISREG(receipt.lstat().st_mode), "expected local provider inputs")
    hashes = {}
    for line in receipt.read_bytes().splitlines():
        entry = re.fullmatch(rb"([0-9a-f]{64})  (.+)", line)
        require(entry is not None, "malformed provider input")
        path = entry[2].decode("ascii")
        require(path not in hashes, "duplicate provider input")
        hashes[path] = entry[1].decode()
    require(hashes.keys() == origins.keys(), "unexpected provider input inventory")
    for path, output in origins.items():
        # Unchosen INIs stay in the independently built app, not in SYSTEM.
        if output not in files:
            require(output.startswith(PSP + "/"), "missing native input")
        else:
            require(hashes[path] == files[output][1], "provider differs from its build origin")
    return fingerprint(hashes)


def readback(image, root, providers, spec):
    # The source builder already validated the loaders, caches and catalogs.
    # Recheck the actual image, not mounted content or a history of recipes.
    select = NATIVE | EXCLUDED | {CORES, PSP, DEFAULTS, KO + "/l10n", MAIN, MENU, GETTEXT,
                                  START, OPENBOR}
    subprocess.run(["unsquashfs", "-quiet", "-no-progress", "-no-xattrs", "-strict-errors",
                    "-no-wildcards", "-processors", "1", "-d", root, image, *sorted(select)], check=True)
    binaries = NATIVE | {p for p in providers if p.endswith(".so")}
    required = NATIVE | set(providers) | {MAIN, MENU, GETTEXT, START, OPENBOR}
    files = {}
    links = {}
    for path in root.rglob("*"):
        name = path.relative_to(root).as_posix()
        mode = path.lstat().st_mode
        require(name not in EXCLUDED, "incompatible provider in native SYSTEM")
        if stat.S_ISLNK(mode):
            links[name] = str(path.readlink())
        elif not stat.S_ISDIR(mode):
            require(stat.S_ISREG(mode), "unexpected source file type")
            # load_pages also returns the hash; don't read a large ELF twice.
            files[name] = [path.stat().st_size, None if name in binaries else split.digest(path)]
    require({p for p in files if p.startswith(CORES + "/")} == set(providers) - {"usr/bin/mpv"}
            and all(files.get(p, [0])[0] for p in required), "incomplete or unexpected native providers")
    require(not links, "incorrect native links")
    require(any(p.startswith(DEFAULTS + "/PSP/") for p in files)
            and not any(p.startswith(DEFAULTS + "/assets/") for p in files), "incorrect PPSSPP defaults")
    require(all((root / script).stat().st_mode & 0o111 for script in (START, OPENBOR)),
            "non-executable standalone wrapper")
    locales = check_languages(root, files, spec)
    load_pages = runpy.run_path(str(HERE.parent / "a53/layout.py"))["load_pages"]
    exports = {"retro_" + key for key in (
        "api_version", "init", "deinit", "get_system_info", "load_game", "run", "serialize", "unserialize")}
    identities = set()
    for name in sorted(binaries):
        path = root / name
        blob = path.read_bytes()
        pages = load_pages(blob)
        files[name][1] = pages["sha256"]
        require(pages["bits"] == 64 and pages["executable_pages"], "expected AArch64 executable code")
        if name.startswith(CORES + "/"):
            symbols = subprocess.check_output(["nm", "-D", "--defined-only", path], text=True)
            require(blob[16:18] == b"\x03\x00" and pages["sha256"] not in identities
                    and exports <= {line.split()[-1] for line in symbols.splitlines() if line.strip()},
                    "missing libretro contract or duplicated core")
            identities.add(pages["sha256"])
        elif name.startswith("usr/bin/") or name.endswith("/luajit"):
            require(path.stat().st_mode & 0o111, "non-executable provider")
            if name == "usr/bin/retroarch":
                require(b"--bird-session" in blob, "missing frontend session protocol")
        del blob
    # Undo only the known defaults rewrite when comparing the launcher
    # to the original native-apps build. Both digests remain committed.
    projected = (root / START).read_bytes()
    marker = b'SOURCE_DIR="/usr/share/ppsspp-defaults"'
    require(projected.count(marker) == 1, "ambiguous PPSSPP defaults")
    old = projected.replace(marker, b'SOURCE_DIR="/usr/config/ppsspp"')
    inputs = check_inputs(image.parent, {**files, START: [len(old), sha(old)]}, providers)
    return files, locales, inputs


def measure(folder, plan):
    selection.validate(plan)
    require(plan["profile"] == "native", "only native has a private fixed-profile verifier")
    providers = split.providers()
    revision = graph(providers)
    image = folder / "SYSTEM"
    before = image.lstat()
    require(stat.S_ISREG(before.st_mode), "need a local SYSTEM file")
    h = hashlib.sha256()
    with image.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    with tempfile.TemporaryDirectory() as work:
        files, locales, inputs = readback(image, Path(work) / "tree", providers, plan["languages"])
    after = image.lstat()
    require((before.st_dev, before.st_ino, before.st_size, before.st_ctime_ns) ==
            (after.st_dev, after.st_ino, after.st_size, after.st_ctime_ns), "SYSTEM changed during readback")
    manifest, tags = folder / "manifest.sha256", folder / "languages"
    require(stat.S_ISREG(manifest.lstat().st_mode) and stat.S_ISREG(tags.lstat().st_mode)
            and tags.read_bytes() == (plan["languages"] + "\n").encode(), "wrong builder language record")
    content = manifest.read_bytes()
    matched = set()
    for line in content.splitlines():
        entry = re.fullmatch(rb"([0-9a-f]{64})  \./(.+)", line)
        if entry:
            name = entry[2].decode("utf-8", errors="surrogateescape")
            if name in files:
                require(name not in matched and files[name][1] == entry[1].decode(),
                        "build manifest differs from SYSTEM")
                matched.add(name)
    require(matched == files.keys(), "build manifest lacks measured files")
    return dict(schema="bird-native-readback-v1", selection=selection.digest(plan),
                system=[after.st_size, h.hexdigest()], graph=revision, manifest=sha(content),
                abi="aarch64", inputs=inputs, providers=fingerprint(files), locales=locales)


def bind(lab, folder, native, plan, runner):
    """Only on an isolated source verifier. No pack, CLI or network can supply pins."""
    require(lab.CONTRACT["schema"] == "bird-source-rehearsal-v1" and "measured" not in lab.CONTRACT,
            "expected unbound source policy")
    evidence = measure(folder, plan)
    lab.CONTRACT["measured"] = dict(evidence, release=native, runner=runner)
    compatible = lab.compatible
    expected = {lab.SYSTEM: evidence["system"]}

    def check(files, managed, *, release=None, pinned=True):
        require(pinned, "measured source rehearsal requires pinned compatibility")
        compatible(files, managed, release=release)
        if release == native or managed[lab.SYSTEM][1] == evidence["system"][1]:
            require(release == native and managed == expected,
                    "wrong measured source release or inventory")
            require(files.get("bird/run-content.sh") == runner, "wrong native provider policy")

    def match(request, target):
        require(selection.digest(selection.validate(request)) == evidence["selection"]
                and target["release"] == native and target["runtime"] == expected and target["options"] == []
                and target["boot"].get("bird/run-content.sh") == runner,
                "different measured source profile, languages or release")

    lab.compatible = check
    lab.match_selection = match
    return evidence["system"][1]
