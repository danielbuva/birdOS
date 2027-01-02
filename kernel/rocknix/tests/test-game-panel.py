#!/usr/bin/env python3
"""Exercise the game overlays and device-specific recipe outputs on both panels."""
import os
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile
from unittest.mock import patch

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parents[2]
SYSTEM = ROOT / "tools/system"
PANEL = ROOT / "devices/rg35xxsp/bird-device-contract.h"
cc = os.environ.get("CC") or shutil.which("cc")
if not cc:
    print("SKIP: no C compiler")
    sys.exit(77)


def between(source, first, last):
    start = source.index(first)
    return source[start:source.index(last, start)]


def drawing(folder):
    # Leave out Linux event handling, mpv and networking. Use the real kit
    # measurements, word lookup, button shapes, line breaks and letters.
    kit = (ROOT / "apps/kit/bird-kit.c").read_text()
    moon = (ROOT / "apps/moonlight/app.c").read_text()
    (folder / "stream.h").write_text(between(moon, '        args[n++] = "-width"', '        args[n++] = "-fps"'))
    (folder / "drawing.h").write_text(
        between(kit, 'uint32_t *kit_replace_rows(', 'uint32_t *kit_canvas(') +
        # Check the small glyph writes as well as the fallback to paint().
        '#define KIT_TEXT_AUDIT\n' +
        between(kit, 'static void paint_square(', 'typedef uint8_t u8;') +
        '#undef KIT_TEXT_AUDIT\n' +
        between(kit, 'typedef uint8_t u8;', '#undef string_length') +
        '#undef string_length\nconst char *kit_word(const char *s) { return words_of(s); }\n' +
        between(kit, 'static int letters(', '/* The person') +
        between(kit, 'int kit_hint_width(', '#if KIT_NARROW') +
        between(kit, 'static int line_end(', 'void kit_image(') +
        between(moon, '#define NOTICE_H', '\n') + '\n' +
        between(moon, 'static void notice(', 'struct sums {'))


def recipes(folder, env, width):
    # Run the actual selection blocks against the patched line and template.
    if width == 640:
        shutil.copyfile(PANEL, folder / "panel.h")
    psp = folder / "SDL/SDLMain.cpp"
    psp.parent.mkdir(exist_ok=True)
    early = (SYSTEM / "psp-early.patch").read_text()
    psp.write_text(next(line[1:] for line in early.splitlines() if line.startswith("+\tg_DesktopWidth = 720")) + "\n")
    control = folder / "control.txt"
    shutil.copyfile(SYSTEM / "portmaster-control.txt", control)
    (folder / "etc/profile.d").mkdir(parents=True, exist_ok=True)
    for name in ("providers.sh", "install-providers.sh"):
        source = (SYSTEM / name).read_text()
        indent = "" if name == "install-providers.sh" else "    "
        block = between(source, "if [[ -f /contract/panel.h ]]; then", "\n" + indent + "fi\n")
        block = block.replace("/contract/panel.h", "panel.h").replace("sed -i ", "sed -i.bak ")
        subprocess.run(["bash", "-euc", "pm=.\n" + block + "\nfi"], cwd=folder, env=env, check=True)
    contract = PANEL if width == 640 else ROOT / "launcher/bird-device-contract.h"
    subprocess.run(["bash", "-euc", 'source "$1"; console_quirk_device "$2"',
                    "fixture", SYSTEM / "console.sh", contract], cwd=folder, env=env, check=True)
    assert psp.read_text().strip() == f"g_DesktopWidth = {width};"
    model = "RG35XX SP" if width == 640 else "RG34XX-SP"
    assert (folder / "etc/profile.d/002-autostart").read_text() == f"export QUIRK_DEVICE='Anbernic {model}'\n"
    output = control.read_text()
    if width == 720:
        assert output == (SYSTEM / "portmaster-control.txt").read_text()
    subprocess.run(["bash", "-n", control], check=True)
    device = between(output, "bird_device_info() {", "# PortMaster's .NET")
    device = device.replace("/proc/meminfo", "meminfo").replace("/proc/sys/kernel/osrelease", "version")
    (folder / "meminfo").write_text("MemTotal: 1048576 kB\nSwapTotal: 0 kB\n")
    (folder / "version").write_text("test\n")
    for version in ("0.1.15", "0.2.9"):
        (folder / "device_info.txt").write_text(f'DEVICE_INFO_VERSION="{version}"\n')
        show = 'echo "$DEVICE_NAME $DISPLAY_WIDTH $DISPLAY_HEIGHT $ASPECT_X:$ASPECT_Y $ANALOG_STICKS $DEVICE_CAPABILITIES"'
        info = subprocess.check_output(["bash", "-ec", "controlfolder=.\n" + device + show], cwd=folder, text=True).split()
        shape, sticks = ("4:3", "0") if width == 640 else ("3:2", "2")
        assert info[:5] == [model.replace(" ", "-"), str(width), "480", shape, sticks]
        if version == "0.2.9":
            assert shape in info[5:] and f"{width}x480" in info
            for tag in ("wide", "analog_1", "analog_2"):
                assert (tag in info) == (width == 720)
    init = (ROOT / "kernel/rocknix/build-stock-root-early-initramfs.sh").read_text()
    awk = between(init, "/^    hres=.*fbset", "\t# Keep upstream identity")
    result = subprocess.check_output(["awk", awk], input="    hres=$(fbset | grep geometry)\n", env=env, text=True)
    assert f"= {width},480 ]" in result and f"      hres={width}\n" in result


with tempfile.TemporaryDirectory(prefix="game-panel-") as temp:
    folder = Path(temp)
    drawing(folder)
    source = (TESTS / "test-source-system.sh").read_text()
    (folder / "bird_defaults.h").write_text(source.split("cat >bird_defaults.h <<'EOF'\n")[1].split('EOF')[0])
    languages = sorted((ROOT / "launcher/screen-text").glob("*.tsv"))
    assert len(languages) == 9
    for width in (720, 640):
        env = dict(os.environ, BIRD_CC=cc)
        env.pop("BIRD_DEVICE", None)
        compiler = cc
        if width == 640:
            env["BIRD_DEVICE"] = "rg35xxsp"
            compiler = ROOT / "tools/device/cc.sh"
        recipes(folder, env, width)
        base = [compiler, "-std=gnu11", "-I.", "-O1", "-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
        subprocess.run([*base, "-ffunction-sections", "-fdata-sections",
                        "-Wl,-dead_strip" if sys.platform == "darwin" else "-Wl,--gc-sections",
                        f"-DEXPECTED_WIDTH={width}", "-I", ROOT / "apps/kit", "-I", ROOT / "apps/guide",
                        TESTS / "game-panel-host.c", "-o", "game"], cwd=folder, env=env, check=True)
        subprocess.run(["./game", *languages], cwd=folder, check=True)
        subprocess.run([*base, "-D_GNU_SOURCE", "-Wall", "-Wextra", "-Werror",
                        "-I", ROOT / "apps/achievements/emulator", SYSTEM / "check-session.c",
                        "-o", "session"], cwd=folder, env=env, check=True)
        subprocess.run(["./session"], cwd=folder, check=True)
        with patch.dict(os.environ, env, clear=True):
            png = runpy.run_path(str(SYSTEM / "unit-ui.py"))["png"](bytes(width * 480 * 4))
            assert struct.unpack(">II", png[16:24]) == (width, 480)
print("PASS game guides, video overlays in ten languages, RetroArch and recipe settings at 720 and 640")
