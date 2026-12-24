# SPDX-License-Identifier: GPL-2.0-or-later
"""The build's locked inputs and their source reviews, for licenses.py and
source-bundle.py. Plain standard library: it also runs in the build container."""
import json
from pathlib import Path

# lock file -> where build.sh keeps its files under the inputs directory.
LOCKS = {"sources": "", "boot.sources": "boot/", "providers.sources": "providers/",
         "reader.sources": "providers/", "armhf.sources": ""}


def rows(text):
    return [line.split() for line in text.splitlines()
            if line.strip() and not line.lstrip().startswith("#")]


def entries(recipe):
    """Every locked input of a tools/system directory, by its review id."""
    recipe = Path(recipe)
    found = {}

    def add(key, sha, url, lock):
        old = found.setdefault(key, dict(key=key, sha256=sha, url=url, lock=lock))
        if (old["sha256"], old["url"]) != (sha, url):
            raise ValueError(f"{key} is locked twice with different contents")

    for lock, prefix in LOCKS.items():
        for sha, name, url in rows((recipe/lock).read_text()):
            add(prefix+name, sha, url, lock)
    for sha, owner, _package, slot, repo, revision in rows((recipe/"cores.lock").read_text()):
        suffix = "" if slot == "." else "-"+slot.rsplit("/", 1)[-1]
        add(f"core/{owner}{suffix}.tgz", sha,
            f"https://codeload.github.com/{repo}/tar.gz/{revision}", "cores.lock")
    for sha, name in rows((recipe/"ports.sha256").read_text()):
        add("ports/"+name, sha, "https://sources.buildroot.net/"+name, "ports.sha256")
    return found


def reviews(recipe):
    """id -> {sha256, license, restriction, patches, evidence}."""
    found = {}
    for path in sorted(Path(recipe).glob("*source-review.json")):
        found.update(json.loads(path.read_text()))
    return found
