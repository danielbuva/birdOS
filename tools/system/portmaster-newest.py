#!/usr/bin/env python3
"""Is the PortMaster a new card gets still the newest one? Run for each release
(release.sh). It tells and never stops a build: a newer version has to be tried
before it is pinned.

To move to it: the two PortMaster lines in providers.sources, the manifest
(generate-portmaster-provider-manifest.py), the gptokeyb and gptokeyb2 commits
that version was built from, alpha-additional-source-review.json, and the
opening timed on a handheld."""
import json
import pathlib
import sys
import urllib.request

MANIFEST = pathlib.Path(__file__).resolve().parents[2] / "kernel/rocknix/stock-root/portmaster-provider.manifest.tsv"
LATEST = "https://github.com/PortsMaster/PortMaster-GUI/releases/latest/download/version.json"
CHANNEL = "beta"  # the one the PortMaster we ship asks (install-providers.sh)


def message(url):
    pinned = next(line.split("\t")[1] for line in MANIFEST.read_text().splitlines() if line.startswith("revision\t"))
    try:
        with urllib.request.urlopen(url, timeout=15) as answer:
            newest = json.load(answer)[CHANNEL]["version"]
        if not isinstance(newest, str):
            raise ValueError("no version")
    except (OSError, ValueError, KeyError, TypeError) as error:
        return f"PortMaster: {pinned} is pinned. Whether a newer one is out could not be checked ({error})."
    if newest == pinned:
        return f"PortMaster: {pinned} is the newest."
    return (f"PortMaster: {newest} is out and birdOS still ships {pinned}, so a new card asks to update "
            "on its first opening. See tools/system/portmaster-newest.py.")


if __name__ == "__main__":
    print(message(sys.argv[1] if len(sys.argv) > 1 else LATEST))
