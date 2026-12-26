#!/usr/bin/env python3
"""No screen says the system's name (dani, 2026-12-25). The website, the
README, file names and code keep it; a screen says "this handheld", "the
system" or where the person is.

Reads every quoted text in the code that draws screens, and every line of the
files that are only text. A comment does not count. A name that is not a screen
text, or that another device depends on, is listed below with why."""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
# Also the name split over two calls, as one look drew it.
NAME = re.compile(r"bird[ _-]?os(?![a-z])", re.I)
SPLIT = re.compile(r'(?:word|text|length|width)\w*\([^;]*"BIRD"')
QUOTED = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'|`[^`]*`')
CODE = ("launcher/**/*.c", "launcher/**/*.h", "apps/**/*.c", "apps/**/*.h", "apps/**/*.py",
        "apps/**/*.js", "tools/phone/*.h", "tools/system/bird-*.[ch]",
        "kernel/rocknix/stock-root/*.sh", "kernel/rocknix/provision/*.py")
TEXT = ("apps/**/*.html", "apps/**/*.jsonl", "apps/*/app.tsv", "tools/phone/*.html",
        "tools/system/credits.txt", "launcher/menu.tsv", "launcher/menu-text/*.tsv",
        "launcher/screen-text/*.tsv", "launcher/screen-text/same.txt")
# What may hold it: (file, a part of the text), and None for the whole file.
ALLOWED = {
    # The web address a person needs to get help.
    "launcher/bird-rescue.c": ["GITHUB.COM/DANIELBUVA/BIRDOS/RELEASES"],
    # Tangi's first line in the welcome: the one place that says it (dani).
    "apps/welcome/cards.h": ["this is birdOS"],
    "launcher/screen-text/es.tsv": ["this is birdOS"],
    "launcher/screen-text/pt.tsv": ["this is birdOS"],
    "kernel/rocknix/provision/wireless.py": ['"-A", "birdOS"'],
    # Names other devices and saved pairings know.
    "kernel/rocknix/stock-root/bird-card-mode.sh": ["birdOS", "birdos-"],
    "kernel/rocknix/stock-root/bird-usb-link.sh": ["birdOS", "birdos-"],
    "tools/system/bird-mgmt.h": ["birdOS-link"],
    "tools/system/bird-init.c": ['"birdOS", 6'],
    "apps/tailscale/tailscale_app.py": ["--hostname=birdos", "remove birdos from your devices"],
    "apps/syncthing/syncthing_app.py": ["birdOS saves", "pick birdOS from those nearby"],
    "apps/remote-access/remote.c": ['"-C", "birdOS"'],
    # A folder on a second card, which holds saves.
    "apps/backup/backup_app.py": ['"birdOS/players"', "a folder called birdOS"],
    # What we tell servers we are.
    "apps/achievements/achievements.c": ["birdOS-Offline/"],
    # The second is the contact Wikibooks asks for, sent to it and never shown.
    "apps/guide/get.py": ["birdOS-guide/", "github.com/danielbuva/birdOS"],
    "apps/radio/radio-data.c": ["birdOS-radio/"],
    "apps/radio/radio-player.c": ["birdOS-radio/"],
    "apps/tv/app.c": ["birdOS-tv/"],
    "tools/system/bird-store.h": ["github.com/danielbuva/birdOS", '"-A", "birdOS"'],
    # Never on the screen: logs, unit names, module descriptions, a report file.
    "kernel/rocknix/stock-root/run-content.sh": ["ID=birdos", "--description='birdOS"],
    "kernel/rocknix/stock-root/prepare-ports.sh": ["that birdOS knows"],
    "tools/system/bird-scope.c": ["birdOS foreground content"],
    "tools/system/bird-clip-ve.c": ["MODULE_DESCRIPTION"],
    "tools/system/bird-dsperate.h": ["/usr/share/dsperate/birdos.ini"],
    "tools/system/bird-crashlog.c": ["birdOS problem report", "birdOS %.64s"],
    # Licence file names in a package, and the name of an update's file.
    "kernel/rocknix/provision/delivery.py": ["birdOS-"],
    "kernel/rocknix/provision/retention.py": ["birdOS-"],
    # File names, a computer's messages and the web address.
    "apps/brattoi/app.tsv": ["birdos.py"],
    "kernel/rocknix/provision/payload.py": ["github.io/birdOS/"],
    "kernel/rocknix/provision/selection.py": ["birdOS source catalog"],
    "apps/brattoi/birdos.py": ["github.com/danielbuva/birdOS"],
    "tools/system/credits.txt": ["https://github.com/danielbuva/birdOS"],
}


def texts(path, whole):
    if whole:
        for number, line in enumerate(path.read_text().splitlines(), 1):
            if path.name == "app.tsv" and line.startswith("source\t"):
                continue
            if not (path.name == "menu.tsv" and line.startswith("#")):
                yield number, line
        return
    source = path.read_text(errors="replace")
    if path.suffix in (".c", ".h", ".js"):
        source = re.sub(r"/\*.*?\*/", lambda m: "\n" * m[0].count("\n"), source, flags=re.S)
        source = re.sub(r"(?m)^\s*//.*$", "", source)
    else:
        source = re.sub(r"(?m)^\s*#.*$", "", source)
        source = re.sub(r'(?s)""".*?"""', lambda m: "\n" * m[0].count("\n"), source)
    for number, line in enumerate(source.splitlines(), 1):
        if SPLIT.search(line):
            yield number, "birdOS split: " + line
        for found in QUOTED.findall(line):
            yield number, line if NAME.search(found) else found


def main():
    wrong = []
    for patterns, whole in ((CODE, False), (TEXT, True)):
        for pattern in patterns:
            for path in sorted(ROOT.glob(pattern)):
                name = path.relative_to(ROOT).as_posix()
                if "LICENSE" in name or (name in ALLOWED and ALLOWED[name] is None):
                    continue
                for number, text in texts(path, whole):
                    if not NAME.search(text):
                        continue
                    if "LICENSES/birdOS-" in text or any(part in text for part in ALLOWED.get(name) or ()):
                        continue
                    wrong.append(f"{name}:{number}: {text.strip()[:110]}")
    for line in sorted(set(wrong)):
        print(line)
    if wrong:
        sys.exit("not ok - a screen says the system's name")
    print("ok - no screen says the system's name")


main()
