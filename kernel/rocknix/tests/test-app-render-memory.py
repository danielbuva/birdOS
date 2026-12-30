#!/usr/bin/env python3
"""Q2 resource counts for ordinary actual native render/return loops."""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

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
    terminal, = re.findall(r"static void draw_help\(void\)\n\{.*?\n\}",
                           (ROOT / "apps/terminal/terminal.c").read_text(), re.S)
    (temp / "terminal-help-fixture.h").write_text(terminal+"\n")
    cases = ("FILES", "PHOTOS", "NOTES", "TERMINAL")
    if sys.argv[1:] == ["--settings"]:
        cases = ("CLOCK", "CALCULATOR", "PICTURE", "SCREEN", "BATTERY")
    elif sys.argv[1:] == ["--media-display"]:
        cases = ("RADIO", "TV", "MOONLIGHT", "BROWSER", "GUIDE")
        # Current main keeps these small render blocks within larger app
        # functions. Extract the exact display statements, never the
        # player/network pairing, browser or guide search action.
        radio = (ROOT / "apps/radio/app.c").read_text()
        start = radio.index('            kit_page("LISTEN / RADIO");')
        body = radio[start:radio.index("            redraw = false;",start)]
        (temp / "radio-home-fixture.h").write_text(
            "static void home_picture(struct kit_list *arg){\n"
            "struct kit_list list=*arg;\n"+body+"\n}\n")
        tv = (ROOT / "apps/tv/app.c").read_text()
        watch = tv[tv.index("static bool watch("):]
        start=watch.index('    kit_page("TV");')
        body=watch[start:watch.index("    kit_show();",start)]
        (temp / "tv-watch-fixture.h").write_text(
            "static void watch_picture(const char *name){\n"+body+"\n}\n")
        moon = (ROOT / "apps/moonlight/app.c").read_text()
        start=moon.index('    kit_page("PAIR");')
        body=moon[start:moon.index('    kit_help("B STOP");',start)+len('    kit_help("B STOP");')]
        assert "char local[64];" in body and "snprintf(local," in body
        body=re.sub(r"    char local\[64\];\n    snprintf\(local,.*?\n","",body)
        (temp / "moonlight-pair-fixture.h").write_text(
            "static void pair_picture(const char *pin,const char *link,const char *local){\n"+body+"\n}\n")
        browser=(ROOT / "apps/browser/browse.c").read_text()
        controls,=re.findall(r"static void show_buttons\(void\)\n\{.*?\n\}",browser,re.S)
        (temp / "browser-controls-fixture.h").write_text(controls+"\n")
        guide=(ROOT / "apps/guide/guide-find.h").read_text()
        route=guide[guide.index("static void no_guide("):]
        start=route.index("    kit_page(title);")
        body=route[start:route.index("\n}",start)]
        body=body.replace("can_draw()","pdf").replace("g->stem","stem")
        (temp / "guide-phone-fixture.h").write_text(
            "static void phone_picture(const char *title,const char *link,const char *stem,bool pdf){\n"
            "char text[400];\n"+body+"\n}\n")
    elif sys.argv[1:]:
        raise SystemExit("expected --settings, --media-display or no arguments")
    for app in cases:
        exe = temp / app
        extra = []
        if app == "CLOCK":
            clock = ROOT / "apps/clock"
            extra = [clock / "clock-data.c", clock / "ring.c",
                     *["-Wl,--wrap="+n for n in ("clock_gettime","clock_next","clock_saved_as",
                                                "clock_timer_left","clock_boot_ms","clock_wakes")]]
        subprocess.run([CC, "-std=gnu11", "-O2", "-ffunction-sections",
                        "-fdata-sections", "-Wl,--gc-sections", "-I", KIT, "-I", ROOT / "tools/phone", "-I", temp,
                        f"-D{app}_CASE", "-o", exe,
                        Path(__file__).with_name("app-render-memory-host.c"),
                        KIT / "bird-kit.c", KIT / "qrcodegen.c", "-lm", "-pthread", *extra], check=True)
        print(app, flush=True)
        subprocess.run([exe], check=True, timeout=90)
