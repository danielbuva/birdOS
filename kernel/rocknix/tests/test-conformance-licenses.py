#!/usr/bin/env python3
"""BB3: browse actual standalone Licenses with original read-only notice inputs."""
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parent / "conformance/licenses"
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
from adapter import Licenses, build, compiler


def snapshot(folder):
    return {p.name: p.read_bytes() for p in sorted(folder.iterdir())}


def main():
    if sys.platform != "linux" or not compiler():
        print("SKIP: Licenses needs Linux and native compiler")
        return 77
    with tempfile.TemporaryDirectory(prefix="bird-conformance-licenses-") as tmp:
        work = Path(tmp)
        exe = build(work)
        notices = work / "notices"
        notices.mkdir()
        (notices / "Alpha.txt").write_text("".join(f"Original alpha chapter {n:02d}\n" for n in range(1, 46)))
        (notices / "Beta.txt").write_text("A fictional beta notice.\n")
        before = snapshot(notices)
        ui = Licenses(exe, work, notices)
        try:
            listing = ui.frame()
            first = ui.changed("a")
            second = ui.changed("right")
            assert ui.changed("left") == first
            one_line = ui.changed("down")
            assert one_line != second
            assert ui.changed("up") == first
            assert ui.changed("right") == second
            third = ui.changed("right")
            assert third not in (first, second, one_line)
            assert ui.changed("left") == second
            assert ui.changed("b") == listing
            selected_beta = ui.changed("down")
            beta = ui.changed("a")
            assert beta not in (first, second, third, one_line)
            assert ui.changed("b") == selected_beta
            assert ui.changed("up") == listing
            assert ui.changed("a") == first
            assert ui.changed("b") == listing
            ui.close()
        finally:
            if ui.app.process.poll() is None:
                ui.app.end(0)
        assert snapshot(notices) == before

        # Compare same ordinary route in a new process, not a direct renderer.
        fresh = Licenses(exe, work, notices)
        try:
            assert fresh.frame() == listing
            assert fresh.changed("a") == first
            assert fresh.changed("b") == listing
            fresh.close()
        finally:
            if fresh.app.process.poll() is None:
                fresh.app.end(0)
        assert snapshot(notices) == before
        print("PASS: real standalone Licenses, two notices, reversible line/page navigation, reopened first page, original bytes unchanged")
    return 0


if __name__ == "__main__":
    sys.exit(main())
