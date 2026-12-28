#!/usr/bin/env python3
"""Print the name for a build of this commit, such as v0.1.0-alpha.1-iabd7fa4.

dev comes before alpha. Nothing sorts by these names, only by the signed number. People see the part from the VERSION file. The rest says which commit it is.
"""
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent


def build_name():
    version = (HERE/"VERSION").read_text().strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+(-(dev|alpha|beta|rc)\.\d+)?", version):
        raise SystemExit(f"unexpected VERSION: {version}")
    git = ["git", "-C", str(HERE)]
    if subprocess.check_output([*git, "status", "--porcelain", "--untracked-files=no"]):
        raise SystemExit("commit the changes first: the name must match the source")
    commit = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    return f"v{version}-i{commit[:7]}"


if __name__ == "__main__":
    print(build_name())
