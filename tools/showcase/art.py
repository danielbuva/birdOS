#!/usr/bin/env python3
"""Box art and details for the video's card, fetched by our own scraper (apps/scraper),
built for this computer and run as on a handheld.

usage: art.py INDEX KEPT    INDEX is apps/scraper/picture-index.py's file.
                            KEPT gets the scraper's own stores, for film.py.
Needs the network, clang, and the development files of curl, libpng, libjpeg and zlib."""
import os
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "apps/kit"), str(ROOT / "tools/showcase")]
import card as showcase  # noqa: E402
import try_app  # noqa: E402

GREEN, WAIT = struct.pack("<I", 0x36d17d), 900


def build(folder):
    program = folder / "scraper"
    app, kit = ROOT / "apps/scraper", ROOT / "apps/kit"
    subprocess.run(["clang", "-std=gnu11", "-O2", "-I", kit, "-I", ROOT / "tools/phone", "-o", program,
                    app / "bird-scraper.c", kit / "bird-kit.c", kit / "qrcodegen.c",
                    "-lcurl", "-lpng", "-ljpeg", "-lz", "-lm", "-lpthread"], check=True)
    return program


def main():
    index, kept = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        program = build(tmp)
        showcase.games_and_media(tmp / "storage")
        for name in ("files", "state", "home"):
            (tmp / name).mkdir()
        shutil.copy(tmp / "storage/bird-data/Bird/state/library.catalog", tmp / "state/library.catalog")
        (tmp / "phone").write_text("#!/bin/sh\necho ready 10.0.0.2 locked; cat >/dev/null\n")
        (tmp / "phone").chmod(0o755)
        (tmp / "home/settings").write_text("descriptions off\n")
        app = try_app.App([str(program)], env={
            "BIRD_ROMS": str(tmp / "storage/roms"), "BIRD_FILES": str(tmp / "files"), "BIRD_STATE": str(tmp / "state"),
            "BIRD_PHONE": str(tmp / "phone"), "BIRD_STAY_AWAKE": str(tmp / "awake"), "BIRD_JOBS": str(tmp / "jobs"),
            "BIRD_WIFI_SCREEN": str(tmp / "wifi"), "BIRD_PICTURE_INDEX": str(index), "HOME": str(tmp / "home"),
            "BIRD_CERTIFICATES": os.environ.get("SSL_CERT_FILE", "/etc/ssl/certs/ca-certificates.crt"),
            "BIRD_SCRAPER_FORM": str(tmp / "form")})
        end = time.monotonic() + WAIT
        while GREEN not in app.pixels()[720 * 4 * 364:720 * 4 * 391]:  # the count turns green at the end
            if time.monotonic() > end or app.process.poll() is not None:
                app.shot(kept.parent / "scraper-stuck.png")
                sys.exit("art: the scraper did not finish")
            time.sleep(1)
        time.sleep(1)
        app.shot(kept.parent / "scraper.png")
        app.press("x")  # the games without a picture
        time.sleep(1)
        app.shot(kept.parent / "scraper-missing.png")
        app.press("b")
        app.press("b")
        app.process.wait(timeout=30)
        shutil.copytree(tmp / "files", kept, dirs_exist_ok=True)


if __name__ == "__main__":
    main()
