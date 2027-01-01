# SPDX-License-Identifier: GPL-2.0-or-later
"""Build the real screen programs with the same generated input in each tree."""
import importlib.util
import os
from pathlib import Path
import platform
import subprocess
import sys
import wave
import zlib

HERE = Path(__file__).resolve().parent
MEDIA = ("radio", "tv", "warbler-deck")
SOURCES = {
    "game-menu": "game-menu ../guide/guide ../notes/notes ../patches/patches",
    "files": "files",
    "photos": "photos decode scale",
    "playtime": "screen",
    "scraper": "bird-scraper",
    "radio": "app radio-data radio-player",
    "tv": "app list guide ../radio/radio-data ../radio/radio-player",
    "warbler-deck": "deck",
    "guide": "guide-main guide",
    "notes": "notes-main notes",
    "clock": "clock clock-data ring",
    "battery": "battery",
    "calculator": "calculator",
    "picture": "picture",
    "shortcuts": "shortcuts",
    "screen": "screen",
    "games": "games",
    "patches": "patches-main patches",
    "achievements": "achievements hash disc screen",
    "terminal": "terminal",
}
LIBS = {
    "game-menu": "-lm", "guide": "-lm", "patches": "-lm", "warbler-deck": "-lm", "clock": "-lm",
    "photos": "-ljpeg -lpng -lwebp", "scraper": "-lcurl -lpng -ljpeg -lz -lm -lpthread",
    "achievements": "-lcurl -lpthread -lm", "terminal": "-lutil",
}


def module(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = mod
    spec.loader.exec_module(mod)
    return mod


def run(*command, **kwargs):
    subprocess.run(command, check=True, timeout=180, **kwargs)


def export_media(ref, dest):
    """Read only the sources the three media programs use. Leave both checkouts alone."""
    commit = subprocess.check_output(["git", "rev-parse", "--verify", "--end-of-options", ref + "^{commit}"],
                                     cwd=HERE, text=True).strip()
    files = ["apps/kit", "apps/radio", "apps/tv", "apps/warbler-deck", "tools/system/bird-music.h",
             "tools/phone/bird-wifi-ask.h", "tools/phone/bird-online.h", "launcher/bird-device-contract.h",
             "launcher/bird-menu-dim.h", "launcher/bird-label.h", "launcher/bird-words.h", "launcher/bird-hint.h",
             "launcher/bird-layout.h"]
    archive = subprocess.check_output(["git", "archive", commit, "--", *files], cwd=HERE.parents[2])
    dest.mkdir()
    run("tar", "-xf", "-", cwd=dest, input=archive)
    return commit


def catalog():
    return "".join(f"{system}\tSample{i}.gb\t16\t{'0' * 64}\tMIT\tSample {i}\tTest\thttps://example.invalid/{i}\t-\n"
                   for system in ("GB", "GBC") for i in range(165))


def compile_common(root, out, cc):
    # Don't alter the production kit, the baseline tree or the app's on_show.
    kit = root / "apps/kit"
    source = (kit / "bird-kit.c").read_text()
    for old, new in [
        ("void kit_show(void)", '#include "probe.h"\nvoid kit_show(void)'),
        ("        on_show();", "        on_show();\n    picture();"),
        ("        int ready = poll(files,", "        buttons(wait);\n        int ready = poll(files,"),
        ("    return box_ask(title, text, yes, no);", "    dialog();\n    return box_ask(title, text, yes, no);"),
        ('    box_ask(title, text, "OK", NULL);', '    dialog();\n    box_ask(title, text, "OK", NULL);'),
    ]:
        if source.count(old) != 1:
            raise ValueError(f"Check the probe location in {kit} for {old}")
        source = source.replace(old, new)
    out.mkdir()
    (out / "kit.c").write_text(source)
    for path in (out / "kit.c", kit / "qrcodegen.c"):
        run(*cc, "-c", path, "-o", out / (path.stem + ".o"))


def dependencies(app, src, out, cc):
    """Pinned C dependencies, compiled serially in the temporary directory."""
    objects = []

    def add(files, *flags):
        for source in files:
            obj = out / (app + str(len(objects)) + ".o")
            run(*cc, "-w", *flags, "-c", source, "-o", obj)
            objects.append(obj)

    if app == "achievements":
        ra, chd = src / "rcheevos", src / "chdr"
        cc.extend(["-DRC_DISABLE_LUA", "-Wno-unused-function"])
        cc.extend(f"-I{d}" for d in [ra / "include", ra / "src", ra / "src/rapi", chd, chd / "include",
                                    *sorted((chd / "deps").glob("*/include")), *sorted((chd / "deps").glob("*"))])
        add([*sorted((ra / "src").glob("rapi/*.c")), *sorted((ra / "src").glob("rhash/*.c")),
             *sorted((ra / "src").glob("rcheevos/*.c")), ra / "src/rc_util.c", ra / "src/rc_compat.c",
             ra / "src/rc_version.c", chd / "unity.c"])
    elif app == "terminal":
        vt = src / "libvterm"
        cc.extend([f"-I{vt}/include", f"-I{vt}/src", f"-I{out}"])
        (out / "encoding").mkdir(exist_ok=True)
        for table in (vt / "src/encoding").glob("*.tbl"):
            with (out / "encoding" / table.with_suffix(".inc").name).open("wb") as f:
                run("perl", "-CSD", vt / "tbl2inc_c.pl", table, stdout=f)
        add(sorted((vt / "src").glob("*.c")), "-std=c99")
    return objects


def program(app, folder, out):
    """Observe asynchronous results without changing what the apps draw or wait for."""
    sources = [folder / (f + ".c") for f in SOURCES[app].split()]
    if app not in ("scraper", "terminal"):
        return sources
    source = sources[0].read_text()
    if app == "scraper":
        # The planner can finish before or after the first poll. Compare
        # the finished empty library, not a random intermediate progress bar.
        old = "struct kit_event e = kit_wait(alone ?"
        new = "probe_pending = !over;\n        " + old
    else:
        # The generated shell profile uses a dollar sign as its prompt.
        old = "vterm_input_write(term, text, (size_t)n);"
        new = old + "\n        if (memchr(text, '$', (size_t)n)) probe_pending = 0;"
    if source.count(old) != 1:
        raise ValueError(f"Check the ready marker in {sources[0]}")
    sources[0] = out / sources[0].name
    sources[0].write_text("int probe_pending = 1;\n" + source.replace(old, new))
    return sources


def compile_tree(root, out, src, names, scratch):
    out.mkdir()
    apps, kit = root / "apps", root / "apps/kit"
    flags = [os.getenv("CC", "cc"), "-std=gnu11", "-Os", "-g",
             f"-I{kit}", f"-I{HERE}", f"-I{root}/launcher", f"-I{root}/tools/system", f"-I{root}/tools/phone",
             f"-I{apps}/radio", f"-I{out}"]
    if platform.machine() == "aarch64":
        flags.append("-mcpu=cortex-a53")
    for app in names:
        cc = flags.copy()
        lib = LIBS.get(app, "").split()
        folder = apps / app
        common = out / "kit-Os"
        if app not in MEDIA:
            cc.extend(["-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections"])
            common = out / "kit-sections"
        if app in ("files", "playtime"):
            # Use the host's musl compiler with the Linux and Valgrind headers.
            cc[0] = os.getenv("MUSL_CC", "musl-gcc")
            target = subprocess.check_output([flags[0], "-dumpmachine"], text=True).strip()
            cc.extend(["-static", "-idirafter", "/usr/include/" + target, "-idirafter", "/usr/include"])
            common = out / "kit-musl"
        elif app in ("photos", "scraper"):
            cc.append("-O2")
            common = out / "kit-O2"
        if not common.exists():
            compile_common(root, common, cc)
        if app == "terminal":
            with (out / "font.h").open("wb") as f:
                run(sys.executable, "-B", apps / "terminal/font.py", src / "spleen", stdout=f)
        if app == "files":
            cc.append(f'-DFILES_ROOT="{scratch}/card"')
        if app in ("radio", "tv", "scraper", "achievements", "notes", "game-menu", "guide"):
            cc.append(f'-DBIRD_PHONE="{scratch}/bird-phone"')
        if app == "photos":
            cc.append("-I/usr/include/stb")
        if app == "games" and (folder / "pack.py").exists():
            (out / "catalog.tsv").write_text(catalog())
            with (out / "games-catalog.h").open("wb") as f:
                run(sys.executable, "-B", folder / "pack.py", out / "catalog.tsv", stdout=f)
        if app == "calculator" and " -lm" in (folder / "build.sh").read_text():
            lib.append("-lm")
        if app == "warbler-deck":
            run(sys.executable, "-B", folder / "skin.py", out / "own.skin")
        objects = dependencies(app, src, out, cc)
        run(*cc, "-iquote", folder, *program(app, folder, out), *objects,
            common / "kit.o", common / "qrcodegen.o", *lib, "-Wl,--wrap=clock_gettime",
            "-Wl,--wrap=time", "-Wl,--wrap=fstatvfs", "-o", out / app)


def returning(app, tmp):
    """A remembered station or channel, or an album of silent recordings."""
    home, media = tmp / "home", tmp / "media"
    if app == "radio":
        (home / "last.m3u").write_text("#EXTM3U\n#EXTINF:-1,Sample\nhttps://example.invalid/radio\n")
        cache = home / "cache"
        cache.mkdir()
        (cache / "countries-.csv").write_text("name,iso_3166_1,stationcount\nFrance,FR,200\n")
        (cache / "country-FR.csv").write_text(
            "stationuuid,name,url,url_resolved,countrycode,tags,codec,bitrate\n" +
            "".join(f"u{i},Station {i},,https://example.invalid/{i},FR,,MP3,128\n" for i in range(200)))
        for path in cache.iterdir():
            os.utime(path, (1800000000, 1800000000))
    elif app == "tv":
        folder = media / "WATCH/TV"
        folder.mkdir(parents=True)
        channels = [f'#EXTINF:-1 tvg-id="c{i}" group-title="Group {i % 10}",Channel {i}\n'
                    f'https://example.invalid/{i}.ts\n' for i in range(1000)]
        (folder / "Sample.m3u").write_text("#EXTM3U\n" + "".join(channels))
        (home / "last.m3u").write_text("#EXTM3U\n" + channels[0])
        (home / "quality").write_text("best\n")
    elif app == "warbler-deck":
        album = media / "LISTEN/Example"
        album.mkdir(parents=True)
        for i in range(20):
            with wave.open(str(album / f"Track {i:02}.wav"), "wb") as file:
                file.setparams((1, 2, 8000, 0, "NONE", "none"))
                file.writeframes(bytes(16000))
        (home / "last").write_text(str(album / "Track 00.wav") + "\n")
        (home / "state").write_text("volume 75\nrepeat 1\nshuffle 0\neq 0\ngain" + " 0" * 11 + "\nskin warbler\n")
        (home / "help-seen").touch()
        (home / "no-spectrum").touch()


def example(app, root, out, tmp, case):
    """Only generated inputs. No mounted card, web service or installed player."""
    for sub in ("home", "state", "media", "roms/GB", "roms/GBA", "notes/GB", "art", "jobs", "run",
                "card/MEDIA", "card/ROMS", "card/Saves", "card/Downloads"):
        (tmp / sub).mkdir(parents=True, exist_ok=True)
    game = tmp / "roms/GB/Example.gb"
    game.write_bytes(bytes(16))
    (game.with_suffix(".txt")).write_text("A short guide.\n" + "Use the buttons to turn a page.\n" * 600)
    (tmp / "notes/GB/Example.txt").write_text("First note\nA second note\n")
    (tmp / "light").write_text("900\n")
    (tmp / "state/capacity").write_text("60\n")
    (tmp / "state/status").write_text("Discharging\n")
    (tmp / "state/left").write_text("127\n")
    (tmp / "state/dpad").write_text("0\n")
    (tmp / "keys").touch()
    (tmp / "volume").touch()
    (tmp / "state/regs").write_bytes(bytes(4096))
    (tmp / "state/system.cfg").write_text("global.ratio=core\n")
    (tmp / "state/usual.cfg").write_text("global.ratio=core\n")
    (tmp / "bird-phone").write_text("#!/bin/sh\nexit 69\n")
    (tmp / "bird-phone").chmod(0o755)
    (tmp / "player").write_text(PLAYER)
    (tmp / "player").chmod(0o755)
    home, state = tmp / "home", tmp / "state"
    if app == "battery":
        (state / "battery-log").write_text("".join(
            f"a 00000001 {i * 180} {1799992800 + i * 180} {100 - i} d\n" for i in range(41)))
        (state / "play-log").write_text("g 00000001 0 1799992800 /storage/roms/GB/Example.gb\n"
                                         "e 00000001 3600 1799996400\n")
    if app == "playtime":
        (home / "playtime-totals").write_text("bird-playtime 1\n" + "".join(
            f"t {900+i} 1 1799997000 /storage/roms/GB/Test{i}.gb\n"
            f"f 1799996100 /storage/roms/GB/Test{i}.gb\n"
            f"p 20270115 {900+i} /storage/roms/GB/Test{i}.gb\n" for i in range(1000)))
        # Completed sessions from this boot. No fold or rewrite on either side.
        (state / "play-log").write_text("".join(
            f"g ffffffff {i * 60} {1799990000 + i * 60} /storage/roms/GB/Test{i}.gb\n"
            f"e ffffffff {i * 60 + 50} {1799990050 + i * 60} 0\n" for i in range(150)))
    if app == "photos":
        for name in ("Dawn", "Day"):
            album = tmp / "media/Photos" / name
            album.mkdir(parents=True)
            # Valid single-pixel BMPs. The album picker need not decode them.
            (album / "view.bmp").write_bytes(bytes.fromhex(
                "424d3a0000000000000036000000280000000100000001000000010018000000000004000000"
                "0000000000000000000000000000000010203000"))
    if app == "achievements":
        (home / "on").write_text("Sample\t0\t42\n")
        (home / "account").touch()
        (home / "games").write_text("".join(
            f"/storage/roms/GB/Test{i}.gb\t1\t0\t{'0'*32}\t1\t2\t0\n" for i in range(1000)))
    if app == "scraper":
        index = module(root / "apps/scraper/picture-index.py")
        launcher = module(root / "generate-launcher-catalog.py")
        (state / "library.catalog").write_bytes(launcher.render_binary([], []))
        sets = {name: {} for name in index.collections_used()}
        (tmp / "database").mkdir()
        (tmp / "pictures").write_bytes(index.build(sets, {k: b"0"*40 for k in sets}, tmp / "database", index.Tool(tmp)))
    if app == "games":
        (tmp / "catalog.tsv").write_text(catalog())
    if app == "warbler-deck":
        (tmp / "own.skin").symlink_to(out / "own.skin")
    if case == "saved":
        returning(app, tmp)
    if app == "patches":
        content = (bytes(range(250)) * 280)
        (tmp / "roms/GBA/Example.gba").write_bytes(content)
        match = (f"{zlib.crc32(content):08x}\t70000\tGBA\tENGLISH TRANSLATION\tby Example version (1.0)"
                 "\texample.invalid/translations/1234/\t00000001\t70000\n")
        text = match.replace("\tGBA\t", "\tGB\t") * 900 + match
        (tmp / "patch-index.tsv").write_text(text)
        (state / "index.tsv").write_text(text)
    if app == "terminal":
        (home / "seen").touch()
        (home / ".bash_profile").write_text("PS1='$ '\n")
    env = dict(PATH=f"{tmp}:/usr/bin:/bin", LANG="C", TZ="UTC", TERM="linux", KIT_FB=tmp/"panel", KIT_PAD=tmp/"pad",
               KIT_RUN=tmp/"run", KIT_LOOK=tmp/"look", KIT_LIGHT=tmp/"light", KIT_DIMMING=tmp/"dim",
               KIT_LAYOUT=tmp/"layout", KIT_LAYOUT_STYLE=tmp/"style", KIT_VOLUME=tmp/"volume", KIT_LANGUAGE="",
               HOME=home, BIRD_HOME=home, BIRD_WARBLER_LIGHT=tmp/"light", MENU_DPAD=state/"dpad",
               MENU_BATTERY=state/"capacity", MENU_LEFT=state/"left", MENU_ROMS=tmp/"roms", MENU_ART=tmp/"art",
               BIRD_APP=tmp, BIRD_FILES=tmp/"art", BIRD_MEDIA=tmp/"media", BIRD_ROMS=tmp/"roms", BIRD_STATE=state,
               BIRD_CHANGED=tmp/"changed", BIRD_NOTES=tmp/"notes", BIRD_LOCK=tmp/"lock", MENU_KEYS=tmp/"keys",
               BIRD_GUIDE_STATE=tmp/"places", BIRD_GUIDE_SHARE=tmp, BIRD_PAGE=tmp/"no-page",
               BIRD_PATCH_INDEX=state/"index.tsv", BIRD_PATCH_QUEUE=tmp/"queue", BIRD_PATCH_RECORDS=tmp/"records",
               BIRD_PICTURE_INDEX=tmp/"pictures", BIRD_JOBS=tmp/"jobs", BIRD_STAY_AWAKE=tmp/"awake",
               BIRD_BATTERY_STATE=state, BIRD_BATTERY_SYS=state, BIRD_BATTERY_EPOCH="1800000000",
               BIRD_CONFIG=state/"system.cfg", BIRD_CONFIG_USUAL=state/"usual.cfg", BIRD_LOOK=state/"picture-look",
               BIRD_PLAYTIME_STATE=state, BIRD_PLAYTIME_BOOT="ffffffff", BIRD_PLAYTIME_UPTIME="10000",
               BIRD_PLAYTIME_EPOCH="1800000000", BIRD_SCREEN_REGS=state/"regs", TERMINAL_HOME=home,
               BIRD_RADIO_KEEPER=tmp/"keeper", BIRD_RADIO_SETTING=tmp/"keep", BIRD_RADIO_LID_SETTING=tmp/"lid")
    for name in ("TV", "RADIO", "WARBLER"):
        env[f"BIRD_{name}_MPV"] = tmp / "player"
        env[f"BIRD_{name}_RUN"] = tmp / "run"
        env[f"BIRD_{name}_CURL"] = "/bin/false"
    return env, [str(game)] if app in ("guide", "notes") else []


# An idle local socket. No media or access to a network.
PLAYER = """#!/usr/bin/python3 -B
import os, socket, sys
server = socket.socket(socket.AF_UNIX)
server.bind(next(word.split("=", 1)[1] for word in sys.argv if word.startswith("--input-ipc-server=")))
server.listen()
peer, _ = server.accept()
open(os.path.join(os.environ["HOME"], "connected"), "w").close()
while True:
    data = peer.recv(4096)
    if not data or b'quit' in data:
        break
"""
