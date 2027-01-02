#!/usr/bin/env python3
"""CK: preserve the existing translated next-item prefix in TV's format."""
from pathlib import Path
import runpy
import struct

ROOT = Path(__file__).resolve().parents[3]
tool = runpy.run_path(str(ROOT/"tools/wording-audit.py"))
menu = tool["menu_module"](ROOT)
home, settings, words = menu.parse(menu.SOURCE.read_text(encoding="utf-8"))
order = menu.live(home, settings)
key = menu.keys(menu.slots(order, settings, words), menu.texts(order, settings, words))
LANGUAGES = ('de', 'es', 'fr', 'it', 'ja', 'ko', 'pt', 'ru', 'zh')
for code in LANGUAGES:
    own = menu.translated(code, (menu.TEXTS/f"{code}.tsv").read_text(encoding="utf-8"),
                         order, settings, words)
    screens = menu.screen_words(code)
    package = menu.language_file(key, own, screens)
    assert package[:8] == b"BIRDLANG"
    menu_len, text_len, glyph_len = struct.unpack_from("<III", package, 8)
    assert 20+menu_len+text_len+glyph_len == len(package)
    raw = package[20+menu_len:20+menu_len+text_len]
    assert raw.endswith(b"\0")
    rows = dict(line.split("\t") for line in raw[:-1].decode("utf-8").splitlines())
    prefix, fmt = rows["NEXT "], rows["NEXT: %s"]
    assert fmt == prefix+"%s"
    # Title is original fictional text, not a network or playback request.
    title = "Morning Trail"
    assert fmt % title == prefix+title
    assert all(rows[k] == v for k, v in screens.items())
    print(f"PASS {code}: exact original next prefix and fictional program title")
