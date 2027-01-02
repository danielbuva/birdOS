"""Disposable build of the pinned historical public Notes executable."""
from pathlib import Path
import os
import shutil
import subprocess
import tarfile

REVISION = "927bb4fd454e49d5fad4b26cc6b837e856fd1b50"
ROOT = Path(__file__).resolve().parents[5]


def build_previous(workspace):
    old = workspace / "historical-source"
    old.mkdir()
    archive = workspace / "historical.tar"
    with archive.open("wb") as out:
        subprocess.run(["git", "-C", str(ROOT), "archive", REVISION,
                        "apps/notes", "apps/kit", "tools/phone", "launcher"],
                       stdout=out, check=True, timeout=60)
    with tarfile.open(archive) as tar:
        tar.extractall(old, filter="data")
    archive.unlink()
    program = workspace / "bird-notes-old"
    compiler = os.environ.get("CC") or shutil.which("cc")
    assert compiler
    subprocess.run([compiler, "-std=gnu11", "-O1",
                    f"-I{old}/apps/kit", f"-I{old}/tools/phone",
                    "-o", str(program),
                    *(str(old / p) for p in ("apps/notes/notes-main.c", "apps/notes/notes.c",
                                             "apps/kit/bird-kit.c", "apps/kit/qrcodegen.c"))],
                   check=True, timeout=90)
    return program
