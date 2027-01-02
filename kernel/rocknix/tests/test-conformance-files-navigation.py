#!/usr/bin/env python3
"""BB3: ordinary read-only Files navigation (docs/TRANSFER.md#the-file-browser)."""
import json
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
DATA = Path(__file__).resolve().parent / "conformance/files-navigation"
sys.path.insert(0, str(DATA))
sys.dont_write_bytecode = True
from adapter import FilesUI, build


def snapshot(card):
    """Don't count read-side access times. No application file may be written."""
    return {str(p.relative_to(card)): (p.stat().st_mode, p.stat().st_mtime_ns,
            None if p.is_dir() else p.read_bytes())
            for p in [card, *sorted(card.rglob("*"))]}


def main():
    if sys.platform != "linux" or not (shutil.which("gcc") or shutil.which("clang")):
        print("SKIP: Files needs Linux and a native compiler")
        return 77
    meaning = json.loads((DATA / "meaning.json").read_text())
    with tempfile.TemporaryDirectory(prefix="bird-conformance-files-") as tmp:
        work = Path(tmp)
        card = work / "card"
        for name in meaning["folders"]:
            (card / name).mkdir(parents=True, exist_ok=True)
        for name, data in meaning["files"].items():
            (card / name).write_text(data, encoding="utf-8")
        # Files' normal startup ensures Downloads exists. The fixture already
        # has it, so startup doesn't need to change any directory.
        before = snapshot(card)
        exe = build(ROOT, work, card)

        with FilesUI(exe, work) as ui:
            top_roms = ui.frame()
            roms_alpha = ui.changed("a")
            alpha = ui.changed("a")
            # On a file, A and X open the same list of actions. Back cancels
            # it without choosing any action; no job is ever invoked.
            options_alpha = ui.changed("a")
            assert ui.changed("b") == alpha
            assert ui.changed("x") == options_alpha
            assert ui.changed("b") == alpha
            assert ui.changed("b") == roms_alpha

            roms_beta = ui.changed("down")
            beta = ui.changed("a")
            options_beta = ui.changed("a")
            assert ui.changed("b") == beta
            assert ui.changed("b") == roms_beta
            assert ui.changed("up") == roms_alpha
            assert ui.changed("down") == roms_beta
            roms_empty = ui.changed("down")
            empty = ui.changed("a")
            assert ui.changed("b") == roms_empty
            assert ui.changed("up") == roms_beta
            assert ui.changed("up") == roms_alpha
            assert ui.changed("b") == top_roms
            top_media = ui.changed("down")
            media = ui.changed("a")
            assert ui.changed("b") == top_media
            assert ui.changed("up") == top_roms
            ui.close()
        assert len({top_roms, roms_alpha, alpha, options_alpha, roms_beta,
                    beta, options_beta, roms_empty, empty, top_media, media}) == 11

        # The documented CLI opens the given file already highlighted.
        # Compare the whole stable panel with the controller route, then
        # reverse directly to the same list and top. Neither absolute
        # coordinates nor a private renderer function are an oracle.
        for path, opened, options, parent in (
            ("ROMS/Alpha/Aurora.txt", alpha, options_alpha, roms_alpha),
            ("ROMS/Beta/Beacon.txt", beta, options_beta, roms_beta),
        ):
            with FilesUI(exe, work, str(card / path)) as ui:
                assert ui.frame() == opened
                assert ui.changed("a") == options
                assert ui.changed("b") == opened
                assert ui.changed("b") == parent
                assert ui.changed("b") == top_roms
                ui.close()
        assert snapshot(card) == before, "read-only Files routes altered the fixture"
    print("PASS 11 distinct Files pictures; controller inverses, A/X equivalence, empty folders, direct highlighted-path equivalence, and unchanged card contents")
    return 0


if __name__ == "__main__":
    sys.exit(main())
