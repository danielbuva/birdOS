#!/usr/bin/env python3
"""Print the name for a build of this commit, such as v0.1.0-alpha.1-iabd7fa4.

dev comes before alpha. Nothing sorts by these names, only by the signed number. People see the part from the VERSION file. The rest says which commit it is.

A person's own build (BIRD_OWN, own-build.sh) is named own.NUMBER, such as v0.1.0-own.39-iabd7fa4: an
update refuses the name of the build that runs, and theirs may come from the very same commit.
"""
from pathlib import Path
import os
import re
import subprocess

HERE = Path(__file__).resolve().parent


def build_name():
    version = (HERE/"VERSION").read_text().strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+(-(dev|alpha|beta|rc)\.\d+)?", version):
        raise SystemExit(f"unexpected VERSION: {version}")
    if os.environ.get("BIRD_OWN"):
        version = f"{version.split('-')[0]}-own.{os.environ.get('BIRD_OWN_NUMBER') or 0}"
    git = ["git", "-C", str(HERE)]
    if subprocess.check_output([*git, "status", "--porcelain", "--untracked-files=no"]):
        raise SystemExit("commit the changes first: the name must match the source")
    commit = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    return f"v{version}-i{commit[:7]}"


if __name__ == "__main__":
    print(build_name())
