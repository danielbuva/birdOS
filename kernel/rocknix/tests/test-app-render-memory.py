#!/usr/bin/env python3
"""Q2 resource counts for ordinary actual native render/return loops."""
from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import tarfile

ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT / "apps/kit"
CC = shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform != "linux":
    print("SKIP: app resource counts need Linux and compiler")
    sys.exit(77)
probe = subprocess.run([CC, "-x", "c", "-fsyntax-only", "-"], input=
                       "#include <malloc.h>\nint main(void){return mallinfo2().uordblks==0;}\n",
                       text=True, capture_output=True)
if probe.returncode:
    print("SKIP: glibc mallinfo2 unavailable")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-app-render-memory-") as tmp:
    temp = Path(tmp)
    (temp / "terminal-help-fixture.h").write_text(
        f'#include "{ROOT / "apps/terminal/terminal-help.h"}"\n')
    cases = ("FILES", "PHOTOS", "NOTES", "TERMINAL")
    if sys.argv[1:] == ["--settings"]:
        cases = ("CLOCK", "CALCULATOR", "PICTURE", "SCREEN", "BATTERY")
    elif sys.argv[1:] == ["--media-display"]:
        cases = ("RADIO", "TV", "MOONLIGHT", "BROWSER", "GUIDE")
    elif sys.argv[1:] == ["--tools-display"]:
        cases = ("SCRAPER", "PATCHES", "SHORTCUTS", "GAMES",
                 "ACHIEVEMENTS_HELP", "FILE_TRANSFER", "REMOTE_OFF")
        # The optional home display runs the actual screen.c with pinned headers.
        # No account, SDK code, service or data action is started.
        archive = os.environ.get("BIRD_RCHEEVOS_ARCHIVE")
        if archive:
            pinned = next(line.split("\t") for line in
                          (ROOT / "apps/achievements/upstream.tsv").read_text().splitlines()
                          if line.startswith("file\trcheevos\t"))
            with open(archive, "rb") as source:
                assert hashlib.sha256(source.read()).hexdigest() == pinned[-1], "rcheevos source pin differs"
            include = temp / "rc-include"
            include.mkdir()
            with tarfile.open(archive, "r:gz") as source:
                for member in source.getmembers():
                    parts = member.name.split("/")
                    if len(parts) == 3 and parts[1] == "include" and parts[2].endswith(".h") and member.isfile():
                        (include / parts[2]).write_bytes(source.extractfile(member).read())
            cases += ("ACHIEVEMENTS_HOME",)
        else:
            print("skip - Achievements home display: set BIRD_RCHEEVOS_ARCHIVE to the pinned source archive")
        print("skip - Achievements full app: SDK runtime and account/service routes are not part of this display fixture")
        catalogue = temp / "catalog.tsv"
        catalogue.write_text("".join(
            f"GB\tOriginal{i}.gb\t1\t" + "0"*64 +
            f"\tCC0\tOriginal game {i}\tOriginal author\thttps://example.invalid/game{i}\t-\n"
            for i in range(10)))
        with (temp / "games-catalog.h").open("wb") as header:
            subprocess.run([sys.executable, "-B", ROOT / "apps/games/pack.py", catalogue],
                           stdout=header, check=True)
        subprocess.run([sys.executable, "-B", ROOT / "apps/file-transfer/make-page.py",
                        temp / "page.generated.h"], check=True)
        (temp / "empty-library").mkdir()
    elif sys.argv[1:]:
        raise SystemExit("expected --settings, --media-display, --tools-display or no arguments")
    for app in cases:
        exe = temp / app
        extra = []
        if app == "ACHIEVEMENTS_HOME":
            extra = ["-I", include]
        if app == "CLOCK":
            clock = ROOT / "apps/clock"
            extra = [clock / "clock-data.c", clock / "ring.c",
                     *["-Wl,--wrap="+n for n in ("clock_gettime","clock_next","clock_saved_as",
                                                "clock_timer_left","clock_boot_ms","clock_wakes")]]
        subprocess.run([CC, "-std=gnu11", "-O2", "-ffunction-sections",
                        "-fdata-sections", "-Wl,--gc-sections", "-I", KIT, "-I", ROOT / "apps/radio", "-I", ROOT / "tools/phone", "-I", temp,
                        f"-D{app}_CASE", "-o", exe,
                        Path(__file__).with_name("app-render-memory-host.c"),
                        KIT / "bird-kit.c", KIT / "qrcodegen.c", "-lm", "-pthread", *extra], check=True)
        print(app, flush=True)
        subprocess.run([exe], env={**os.environ, "BIRD_GAMES_FIXTURE": str(temp / "empty-library")},
                       check=True, timeout=90)
