#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only inventory of the app store's declared licenses, pins and notices.

No builds, downloads, archive extraction or publication. A recipe reference is
not a verified copy of the text shipped in an app.
"""
import argparse
import importlib.util
import json
import re
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True

# The first element is the notice filename (glob for SunVox). The second
# is a literal appearing at the notice-producing site in the recipe; it
# does not assert which version of an external notice is actually shipped.
# Unknown labels stay unknown: a filename alone is not an SPDX declaration.
UPSTREAM_NOTICES = {
    "kerf": {"kerf": ("Kerf-MIT.txt", "Kerf-MIT.txt")},
    "lgpt": {"lgpt": ("LittleGPTracker-GPL-3.0.txt", "LittleGPTracker-GPL-3.0.txt")},
    "moonlight": {
        "moonlight": ("Moonlight-GPL-3.0.txt", "Moonlight-GPL-3.0.txt"),
        "ffmpeg": ("FFmpeg-LGPL-2.1.txt", "FFmpeg-LGPL-2.1.txt"),
        "curl": ("curl.txt", 'curl/COPYING'),
    },
    "patches": {
        "libretro-database": ("DATA", "patch-index.tsv: made from libretro-database"),
        "libchdr": ("libchdr-BSD-3-Clause.txt", "libchdr-BSD-3-Clause.txt"),
    },
    "photos": {
        "libjpeg-turbo": ("libjpeg-turbo.md", "libjpeg-turbo/LICENSE.md"),
        "zlib": ("zlib.txt", "zlib/LICENSE"),
        "libpng": ("libpng.txt", "libpng/LICENSE"),
        "libwebp": ("libwebp-BSD-3-Clause.txt", "libwebp-BSD-3-Clause.txt"),
        "stb": ("stb-MIT.txt", "stb-MIT.txt"),
        "libde265": ("libde265-LGPL-3.0.txt", "libde265-LGPL-3.0.txt"),
        "libheif": ("libheif-LGPL-3.0.txt", "libheif-LGPL-3.0.txt"),
    },
    "scraper": {
        "zlib": ("zlib", "zlib/LICENSE"),
        "libpng": ("libpng", "libpng/LICENSE"),
        "libjpeg-turbo": ("libjpeg-turbo", "libjpeg-turbo/LICENSE.md"),
        "mbedtls": ("mbedtls", "mbedtls/LICENSE"),
        "curl": ("curl", "curl/COPYING"),
        "certifi": ("DATA", "cacert.pem: Mozilla's certificate list"),
    },
    "sunvox": {"sunvox": ("*", "sunvox/docs/license/*")},
    "syncthing": {"syncthing": ("syncthing-MPL-2.0.txt", "syncthing-MPL-2.0.txt")},
    "tailscale": {"tailscale": ("tailscale-BSD-3-Clause.txt", "tailscale-BSD-3-Clause.txt")},
    "terminal": {
        "libvterm": ("libvterm-MIT.txt", "libvterm-MIT.txt"),
        "spleen": ("Spleen-BSD-2-Clause.txt", "Spleen-BSD-2-Clause.txt"),
    },
    "achievements": {
        "rcheevos": ("rcheevos-MIT.txt", "rcheevos-MIT.txt"),
        "chdr": ("libchdr-BSD.txt", "libchdr-BSD.txt"),
    },
    "brattoi": {
        "brattoi": ("Brattoi.txt", "brattoi/LICENSE"),
        "llama": ("llama.cpp.txt", "llama/LICENSE"),
        "ttf": ("SDL2_ttf.txt", "ttf/LICENSE.txt"),
        "font": ("DejaVu.txt", "font/LICENSE"),
    },
    "vulkan": {
        "mesa": ("Mesa.txt", "mesa/docs/license.rst"),
        "vulkan-loader": ("Vulkan-Loader-Apache-2.0.txt", "Vulkan-Loader-Apache-2.0.txt"),
        "sdl": ("SDL-Zlib.txt", "SDL-Zlib.txt"),
    },
    "browser": {"webkit": ("WebKit.txt", "WebCore/LICENSE-LGPL-2.1")},
    "guide": {
        "spleen": ("Spleen-BSD-2-Clause.txt", "Spleen-BSD-2-Clause.txt"),
        "mupdf": ("MuPDF-AGPL-3.0.txt", "MuPDF-AGPL-3.0.txt"),
    },
}

# Named remaining review items, separate from direct upstream pins. Some
# are build-only inputs; do not assume their code or data is on a card.
UNRESOLVED = {
    "brattoi": {
        "sdl": "recipe says it is built to link against; confirm no copied SDL or generated material",
    },
    "vulkan": {
        "wayland-protocols": "review generated protocol material and its notices",
        "vulkan-headers": "review the generated/compiled material and its notices",
        "meson": "build input; confirm it supplies no distributed material",
    },
}
OTHER = {
    "achievements": ["libchdr bundled lzma/miniz/zstd notices and exact separate source identity from the locked archive"],
    "browser": ["Ubuntu source/version list and Skia bundled notice from a real package"],
    "kerf": ["dr_libs and font8x8 notices from pinned Kerf tree"],
    "moonlight": ["Ubuntu packages and exact linked library versions from a real package"],
    "patches": ["libchdr bundled lzma/miniz/zstd notices and source identity from the locked archive"],
    "scraper": ["picture-index build inputs: libretro-database master, libretro-thumbnails names and Wikidata facts (exact snapshots not declared in upstream.tsv)"],
    "sunvox": ["unchanged freeware binary; README states it is not open source, so review the exact upstream distribution terms separately"],
    "syncthing": ["Go module source and generated module notice text from exact build"],
    "tailscale": ["Go module source and generated module notice text from exact build"],
    "vulkan": ["Zstandard system package source and notice from exact build"],
    "guide": ["optional titles.txt source inventory and actual embedded package notices"],
}
DELEGATED = {
    "backup": "tools/apps/sync/build.sh",
    "cloud": "tools/apps/sync/build.sh",
    "romm": "tools/apps/sync/build.sh",
    "syncthing": "tools/apps/sync/build.sh",
    "browser": "apps/browser/package.sh",
}

def model():
    spec = importlib.util.spec_from_file_location("app_metadata", ROOT / "tools/apps/app.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def enumerate_apps():
    for line in (ROOT / "tools/apps/list.tsv").read_text().splitlines():
        if line and not line.startswith("#"):
            state, name, *_ = line.split("\t")
            yield name, state
    # Guide is embedded by the system rather than listed in the app store.
    yield "guide", "embedded"

def notice_paths(name, recipe_text):
    """Top-level copied notice references, without trying to interpret shell."""
    refs = set()
    for line in recipe_text.splitlines():
        if not line.lstrip().startswith(("#", "mkdir")):
            refs.update(re.findall(r'LICENSES/([A-Za-z0-9_.-]+)(?:["\s]|$)', line))
    if name == "sunvox" and "sunvox/docs/license/*" in recipe_text:
        refs.add("*")
    return sorted(refs)

def inventory():
    app = model()
    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    rows, missing = [], []
    for name, state in sorted(enumerate_apps()):
        rel = f"apps/{name}"
        recipes = [f"{rel}/build.sh"]
        if name in DELEGATED:
            recipes.append(DELEGATED[name])
        text = "\n".join((ROOT / path).read_text() for path in recipes)
        metadata = (None if state == "embedded" else
                    app.parse((ROOT / rel / "app.tsv").read_text()))
        if metadata is not None:
            assert metadata["id"] == name
        upstream = app.upstream(name)
        reviewed = UPSTREAM_NOTICES.get(name, {})
        unresolved = UNRESOLVED.get(name, {})
        assert set(reviewed) | set(unresolved) <= {r["name"] for r in upstream}, name
        inputs = []
        for row in upstream:
            record = dict(row)
            source = row["name"]
            notice = reviewed.get(source)
            if notice and notice[1] in text:
                # Preserve the recipe's label literally (if it has one),
                # without claiming an SPDX expression from a filename.
                hint = re.search(r"(?:AGPL|LGPL|GPL)-[0-9.]+(?:-or-later|-only)?|BSD-[23]-Clause|MIT|Apache-2\.0|MPL-2\.0|Zlib", notice[0])
                record["notice"] = {"file": notice[0], "recipe_anchor": notice[1],
                                    "filename_label": hint[0].rstrip(".") if hint else None}
                record["status"] = "notice-declared"
            else:
                reason = unresolved.get(source, "no matched recipe notice reference")
                record.update(notice=None, status="needs-review", reason=reason)
                missing.append({"app": name, "component": source, "reason": reason})
            inputs.append(record)
        extras = []
        for group, label, file, size, digest, url in metadata["get"] if metadata else ():
            extras.append(dict(group=group, label=label, file=file, bytes=int(size),
                               sha256=digest, url=url, license=None, notice=None))
            missing.append({"app": name, "component": file,
                            "reason": "separate download has pin but no per-file license/notice declaration"})
        paths = notice_paths(name, text)
        if not paths:
            missing.append({"app": name, "component": "package",
                            "reason": "no literal notice output found"})
        for reason in OTHER.get(name, []):
            missing.append({"app": name, "component": "additional inventory", "reason": reason})
        rows.append(dict(app=name, state=state, recipe=recipes,
                         license=metadata["license"] if metadata else "GPL-2.0-or-later and mixed upstream (see apps/guide/README.md)",
                         source=metadata["source"] if metadata else "https://github.com/danielbuva/birdOS",
                         source_revision=revision if metadata is None or metadata["source"] == "https://github.com/danielbuva/birdOS" else None,
                         notice_text_verified=False,
                         notice_paths=paths, upstream=inputs, extra_downloads=extras))
    return dict(schema="bird-app-license-declarations-v1", revision=revision, apps=rows, gaps=missing,
                scope="app store list/hold and embedded Guide; declarations only, not actual package notices",
                can_publish=False)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true",
                   help="exit 1 for unresolved declaration gaps; never release approval")
    args = p.parse_args()
    report = inventory()
    print(json.dumps(report, indent=2, sort_keys=True))
    return int(args.check and bool(report["gaps"]))

if __name__ == "__main__":
    sys.exit(main())
