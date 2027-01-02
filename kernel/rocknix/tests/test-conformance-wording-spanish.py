#!/usr/bin/env python3
"""CK: ordinary Spanish guide title and search label exact-key coverage."""
from pathlib import Path
import runpy
import struct

ROOT = Path(__file__).resolve().parents[3]
tool = runpy.run_path(str(ROOT/"tools/wording-audit.py"))
menu = tool["menu_module"](ROOT)
home, settings, words = menu.parse(menu.SOURCE.read_text(encoding="utf-8"))
order = menu.live(home, settings)
key = menu.keys(menu.slots(order, settings, words), menu.texts(order, settings, words))
own = menu.translated("es", (menu.TEXTS/"es.tsv").read_text(encoding="utf-8"),
                     order, settings, words)
screens = menu.screen_words("es")
package = menu.language_file(key, own, screens)
assert package[:8] == b"BIRDLANG"
menu_len, texts_len, glyphs_len = struct.unpack_from("<III", package, 8)
assert 20+menu_len+texts_len+glyphs_len == len(package)
text = package[20+menu_len:20+menu_len+texts_len]
assert text.endswith(b"\0")
records = dict(line.split("\t") for line in text[:-1].decode("utf-8").splitlines())
# Same approved Spanish vocabulary, exact keys used by Guide's UI.
assert records["Guide"] == records["GUIDE"] == "GUÍA"
assert records["Search"] == records["SEARCH"] == "BUSCAR"
assert all(records[k] == v for k, v in screens.items())
print("PASS generated Spanish language: Guide/GUIDE and Search/SEARCH exact keys, all screen catalog text retained")
