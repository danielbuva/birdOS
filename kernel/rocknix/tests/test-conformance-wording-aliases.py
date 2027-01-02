#!/usr/bin/env python3
"""CK: ordinary generated title and search wording in reviewed locales."""
from pathlib import Path
import runpy
import struct

ROOT = Path(__file__).resolve().parents[3]
tool = runpy.run_path(str(ROOT/"tools/wording-audit.py"))
menu = tool["menu_module"](ROOT)
home, settings, words = menu.parse(menu.SOURCE.read_text(encoding="utf-8"))
order = menu.live(home, settings)
key = menu.keys(menu.slots(order, settings, words), menu.texts(order, settings, words))
# Existing approved GUIDE and SEARCH labels, reused without changing font/case.
EXPECTED = {
    'de': ('GUIDE', 'SUCHEN'),
    'fr': ('GUIDE', 'CHERCHER'),
    'it': ('GUIDA', 'CERCA'),
    'ja': ('攻略', '検索'),
    'ko': ('공략', '검색'),
    'pt': ('GUIA', 'BUSCAR'),
    'ru': ('ГАЙД', 'ПОИСК'),
    'zh': ('攻略', '搜索'),
}
for code, (guide, search) in EXPECTED.items():
    own = menu.translated(code, (menu.TEXTS/f"{code}.tsv").read_text(encoding="utf-8"),
                         order, settings, words)
    screens = menu.screen_words(code)
    assert screens["Guide"] == screens["GUIDE"] == guide
    assert screens["Search"] == screens["SEARCH"] == search
    package = menu.language_file(key, own, screens)
    assert package[:8] == b"BIRDLANG"
    menu_len, texts_len, glyphs_len = struct.unpack_from("<III", package, 8)
    assert 20+menu_len+texts_len+glyphs_len == len(package)
    text = package[20+menu_len:20+menu_len+texts_len]
    assert text.endswith(b"\0")
    records = dict(line.split("\t") for line in text[:-1].decode("utf-8").splitlines())
    assert records["Guide"] == records["GUIDE"] == guide
    assert records["Search"] == records["SEARCH"] == search
    assert all(records[k] == v for k, v in screens.items())
    print(f"PASS {code}: four exact title/search keys, all ordinary screen words retained")
