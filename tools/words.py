#!/usr/bin/env python3
"""What is left to translate, and a sheet for each language somebody can check.

  python3 tools/words.py                 the texts screens show that a language lacks
  python3 tools/words.py --sheets FOLDER one CSV for each language (docs/LANGUAGES.md)

Screens and apps are written in English in the code, so their texts are read
from it: every string in capitals in the files that draw. A new app is one line
in SCREENS.
"""
import argparse
import csv
import importlib.util
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]

# The files that put words on the screen, and what a person calls that screen.
SCREENS = {
    "apps/achievements/screen.c": "Achievements", "apps/achievements/achievements-help.h": "Achievements",
    "apps/battery/battery.c": "Battery",
    "apps/screen/screen.c": "Screen colors", "apps/screen/colour.h": "Screen colors",
    "apps/battery/history.h": "Battery", "apps/browser/browse.c": "Web browser",
    "apps/browser/starter.c": "Web browser", "apps/calculator/calculator.c": "Calculator",
    "apps/clock/clock.c": "Clock", "apps/clock/clock-data.c": "Clock", "apps/clock/ring.c": "Alarm",
    "apps/file-transfer/transfer.c": "File sharing", "apps/files/files.c": "Files",
    "launcher/bird-goodbye.h": "Switching off",
    "apps/games/games.c": "Games", "apps/guide/guide-main.c": "Game guides", "apps/guide/guide.c": "Game guides",
    "apps/guide/page.c": "Game guides", "apps/kit/bird-kit.c": "Every app", "apps/kit/bird-preview-words.h": "Menu introductions", "apps/moonlight/app.c": "PC games",
    "apps/moonlight/pc.c": "PC games", "apps/notes/notes-main.c": "Notes", "apps/notes/notes.c": "Notes",
    "apps/patches/patches.c": "Patches",
    "apps/photos/photos.c": "Photos", "apps/photos/decode.c": "Photos", "apps/photos/heic.c": "Photos",
    "apps/picture/picture.c": "Game picture", "apps/playtime/playtime.c": "Playtime",
    "apps/playtime/screen.c": "Playtime", "apps/radio/app.c": "Radio", "apps/remote-access/remote.c": "SSH",
    "apps/scraper/auto-words.h": "Box art", "apps/scraper/settings.h": "Box art",
    "apps/scraper/settings-screen.h": "Box art", "apps/scraper/bird-scraper.c": "Box art", "apps/shortcuts/shortcuts.c": "Button shortcuts",
    "apps/sunvox/help-lines.h": "SunVox", "apps/terminal/terminal.c": "Terminal",
    "apps/welcome/welcome.c": "Welcome", "apps/welcome/cards.h": "Welcome",
    "launcher/bird-input-tester.c": "Button test and messages", "launcher/bird-wifi-screen.h": "Wi-Fi",
    "tools/phone/bird-wifi-ask.h": "Wi-Fi",
    "tools/system/bird-bluetooth.c": "Bluetooth", "tools/system/bird-drastic.h": "Messages", "tools/system/bird-licenses.c": "Licenses",
    "tools/system/bird-carry-screen.h": "Saves and emulators",
    "tools/system/bird-part.h": "Messages", "tools/system/bird-pair.h": "Play together",
    "tools/system/bird-playlimit.c": "Screen time limit", "tools/system/bird-players.c": "Players",
    "tools/system/bird-run.h": "Messages",
    "tools/system/bird-stats.h": "Speed display in a game", "tools/system/bird-store-screen.h": "App store",
    "tools/system/bird-store.h": "App store", "tools/system/bird-together.c": "Play together",
    "tools/system/bird-players.c": "Players", "apps/game-menu/game-menu.c": "Menu in a game", "apps/game-menu/switcher.h": "Menu in a game",
    "apps/game-menu/game-menu.h": "Menu in a game", "apps/game-menu/power.h": "Menu in a game", "tools/system/bird-menu.h": "Menu in a game",
    "kernel/rocknix/stock-root/bird-kiosk.c": "Menu in a game",
}
LINE = 51  # letters on the help or status line of a screen (bird-kit.c)
TOKEN = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:[^"\\\n]|\\.)*"(?:\s*"(?:[^"\\\n]|\\.)*")*|\'(?:[^\'\\\n]|\\.)*\'', re.S)
STRING = re.compile(r'"((?:[^"\\\n]|\\.)*)"')
NAMES = {"es": "Spanish", "pt": "Brazilian Portuguese", "fr": "French", "de": "German", "it": "Italian",
         "ru": "Russian", "zh": "Chinese (simplified)", "ja": "Japanese", "ko": "Korean"}


def menu_tool():
    spec = importlib.util.spec_from_file_location("menu", ROOT/"generate-launcher-menu.py")
    menu = importlib.util.module_from_spec(spec)
    sys.modules["menu"] = menu
    spec.loader.exec_module(menu)
    return menu


def is_text(value: str, marks: str) -> bool:
    """Words for a person, not a name the code uses: capitals only outside the
    %-marks, or a sentence. Lines for a log start with Bird or end a line, and
    a text with a line break in it can't stand in a .tsv."""
    bare = re.sub(marks, "", value)
    if value.startswith("@"):  # a line of button marks (game-menu.h)
        return False
    if value == "WARN ":  # the kiosk shows only what follows the command
        return False
    if "\\n" in value or re.match(r"Bird |Accepted |Disconnected from user|Server listening", bare):
        return False
    if re.match(r"[A-Z][A-Za-z'-]*([.,:?]? [A-Za-z0-9]|\.\.\.$)", bare) and re.search("[a-z]", bare):
        return not re.search(r"[_\\{}]|=%", value)
    return (len(re.findall("[A-Z]", bare)) >= 2 and not re.search(r"[a-z_\\=<{}\[\]#]|^[-/>]|/$|\.ROM$", bare)
            and bare not in ("XX:XX:XX:XX:XX:XX", "0123456789ABCDEF", "KILL", "HUP", "CONT", "USR1", "USR2", "SIG", "PATH"))


def shown(marks: str) -> dict[str, str]:
    """Each English text a screen shows, and the first screen it is on."""
    out = {}
    for name, screen in SCREENS.items():
        source = (ROOT/name).read_text(encoding="utf-8")
        for match in TOKEN.finditer(source):
            if match.group(0).startswith('"'):
                value = "".join(STRING.findall(match.group(0)))
                # A file of nothing but words may hold half a sentence on a line.
                if value and (name.endswith("-words.h") or is_text(value, marks)):
                    out.setdefault(value.replace('\\"', '"'), screen)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sheets", type=pathlib.Path, metavar="FOLDER")
    args = ap.parse_args()
    menu = menu_tool()
    same = set((menu.SCREENS/"same.txt").read_text(encoding="utf-8").split("\n"))
    english = {t: screen for t, screen in shown(menu.FORMAT).items() if t not in same}
    codes = sorted({p.stem for p in [*menu.TEXTS.glob("*.tsv"), *menu.SCREENS.glob("*.tsv")]})
    for code in codes:
        screens = menu.screen_words(code)
        missing = [t for t in english if t not in screens]
        gone = [t for t in screens if t not in english]
        long = [said for text, said in screens.items() if len(text) <= LINE < menu.columns(said)]  # a wide letter takes two
        print(f"{code}: {len(missing)} of {len(english)} texts of screens and apps lack a translation"
              + (f", {len(long)} would be cut off on a line: {long[:3]}" if long else "")
              + (f", {len(gone)} translations are of texts no screen has: {gone[:5]}" if gone else ""))
        if not args.sheets:
            continue
        args.sheets.mkdir(parents=True, exist_ok=True)
        language = NAMES.get(code, code)
        with (args.sheets/f"{language}.csv").open("w", encoding="utf-8-sig", newline="") as out:
            sheet = csv.writer(out)
            sheet.writerow(["Where it shows", "English", language, "Better wording (leave empty if it is right)"])
            lines = (menu.TEXTS/f"{code}.tsv").read_text(encoding="utf-8").splitlines()
            for line in lines:
                if line and not line.startswith("#"):
                    text, said = line.split("\t")
                    # "word.back:PAGE" is one place's own word for PAGE.
                    sheet.writerow(["Menu", text.rsplit(":", 1)[-1] if re.match(r"[a-z]", text) else text, said, ""])
            for text, screen in english.items():
                if text in screens:  # a sheet holds only what there is to check
                    sheet.writerow([screen, text, screens[text], ""])
    return 0


if __name__ == "__main__":
    sys.exit(main())
