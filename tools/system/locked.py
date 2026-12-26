# SPDX-License-Identifier: GPL-2.0-or-later
"""The build's locked inputs and their source reviews, for licenses.py and
source-bundle.py. Plain standard library: it also runs in the build container."""
import json
from pathlib import Path

# lock file -> where build.sh keeps its files under the inputs directory.
LOCKS = {"sources": "", "boot.sources": "boot/", "providers.sources": "providers/",
         "reader.sources": "providers/", "dsperate.sources": "providers/", "armhf.sources": ""}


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


def compat(recipe):
    """The prebuilt libraries of others: compat.tsv for compat.tar.gz, x86.tsv
    for Box64 and Box86. Returns their rows and compat.lock's source files by
    name."""
    recipe = Path(recipe)
    libraries = [dict(zip(("name", "sha256", "package", "binary", "source", "version"),
                          line.split("\t")))
                 for table in ("compat.tsv", "x86.tsv") if (recipe/table).is_file()
                 for line in (recipe/table).read_text().splitlines()
                 if line and not line.startswith("#")]
    sources = {name: dict(sha256=sha, url=url)
               for sha, name, url in rows((recipe/"compat.lock").read_text())}
    return libraries, sources


def compat_files(sources, source, version):
    """The locked files of one source package."""
    version = version.split(":")[-1]
    stems = (f"{source}_{version}", f"{source}_{version.rsplit('-', 1)[0]}.", f"{source}-{version}.")
    return sorted(name for name in sources if name.startswith(stems))
