#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The scraper's library operations on generated data, without Linux or a network."""
import contextlib
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def build(work):
    compiler = shutil.which("clang") or shutil.which("gcc")
    if not compiler:
        print("SKIP: the scraper needs a C compiler")
        sys.exit(77)
    flags = ["-std=gnu11", "-O2", "-Wno-parentheses", "-ffunction-sections",
             "-I", ROOT / "apps/kit", "-I", ROOT / "tools/phone", "-I", ROOT / "apps/scraper"]
    link = ["-lm", "-lpthread", "-lcurl", "-lpng", "-ljpeg", "-lz"]
    if sys.platform == "darwin":
        # Only the unused Linux entry point needs this include.
        (work / "sys").mkdir(exist_ok=True)
        (work / "sys/eventfd.h").touch()
        flags.extend(["-I", work, "-Wno-deprecated-declarations"])
        link += ["-Wl,-dead_strip"]
        for base in ("/opt/homebrew/opt", "/usr/local/opt"):
            for lib in ("libpng", "jpeg-turbo"):
                if not (pathlib.Path(base) / lib).is_dir():
                    continue
                flags.append(f"-I{base}/{lib}/include")
                link.append(f"-L{base}/{lib}/lib")
    else:
        link += ["-Wl,--gc-sections"]
    probe = "#include <curl/curl.h>\n#include <png.h>\n#include <stdio.h>\n#include <jpeglib.h>\n#include <zlib.h>\n"
    if subprocess.run([compiler, *flags, "-E", "-x", "c", "-"], input=probe, text=True, capture_output=True).returncode:
        print("SKIP: the scraper needs the development headers for curl, PNG, JPEG and zlib")
        sys.exit(77)
    exe = work / "scraper-library"
    subprocess.run([compiler, *flags, HERE / "scraper-library-host.c", "-o", exe, *link], check=True)
    return exe


def run(work):
    exe = build(work)
    for case in ("sharing", "completed", "queue"):
        subprocess.run([exe, case], check=True, cwd=work)
        print("ok -", case)


if __name__ == "__main__":
    keep = "--keep" in sys.argv
    with (contextlib.nullcontext(tempfile.mkdtemp()) if keep else tempfile.TemporaryDirectory()) as folder:
        if keep:
            print("Working directory", folder)
        run(pathlib.Path(folder).resolve())
