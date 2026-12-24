# Source code and license texts for a download

What goes with a birdOS download: the source of what is in it, the license
texts on the console and a credit for DraStic. Nothing here publishes or
uploads anything, and none of it is a lawyer's ruling.

State, 24 December: integrated on `main`, host-tested. **No system build, no
full bundle from a real build and no handheld has run it yet.**

## The source bundle

One command, from a clean checkout, after the build:

```sh
python3 -B tools/system/source-bundle.py OUT --commit REV \
    --fetch --volume bird-source-2025.02.20
```

`OUT` must be new. It gets:

| In `OUT` | What |
| --- | --- |
| `birdos/birdos-<commit>.tar.gz` | birdOS itself at that commit, with every patch, recipe and lock |
| `locked/` | every archive the locks name, checked against its SHA-256, under its lock name |
| `buildroot/base`, `extension`, `armhf` | Buildroot's own `legal-info`: manifests, sources, patches, license files, configuration |
| `config/linux.config` | the kernel configuration as built |
| `apps/<id>/` | with `--app ID`, an app's recipe and sources |
| `MANIFEST.tsv`, `README.md` | each file, where it came from, its license and checksum |
| `MISSING.txt` | only when something is absent. The command then exits 1 |

`--fetch` downloads archives that are not in the input cache. `--volume` takes
`legal-info` and the kernel configuration out of the build's Docker volumes.
Without a Mac, name them with `--legal-info NAME=DIR` and `--linux-config`.

Left out on purpose, and listed as such in `MANIFEST.tsv`: DraStic, PortMaster
and KOReader's release archive (finished programs we pass on; KOReader's source
is a lock of its own), the three Realtek firmware files (no source exists), and
RetroArch's `sounds/` folder inside `patches.tgz` (see below).

A release build (`release.sh` with the empty `release` file beside the key)
runs the command itself into `<out>/source` and prints `DO NOT PUBLISH` when
it is incomplete.

**It is incomplete today.** `providers/compat.tar.gz` is a prebuilt set of old
libraries (x264, x265, Xvid, FFmpeg, SDL2 and others) without source or
notices. The build replaces ten of them with its own; about forty ship as they
are. The command names the file as missing until they are replaced or dropped.

## License texts and credits on the console

`tools/system/licenses.py` runs in the `system` step. It takes the notice files
out of the locked archives and Buildroot's `legal-info`, adds
[credits.txt](../tools/system/credits.txt), `LICENSING.md` and `LICENSE`, and
writes `/usr/share/bird-licenses`. A part without a notice is listed in
`01 MISSING.txt` there, and a release build fails on it. From the archives
fetched on a computer: 139 files, 2.6 MB, about 0.6 MB compressed.

On the console: **Manage > System > Information > Licenses**. The viewer,
`bird-licenses`, loads nothing until opened.

Once a download is offered, the page links the credits and the source of that
version on the releases page, and names Exophase. Until then it shows none of
the three. Uploading
the bundle there is a step dani starts.

## Review of `assets.tgz`

219 MB, pinned by ROCKNIX (`f3262695…`). `assets.sh` copies 1,927 files, 25 MB.

| Part | License | Note |
| --- | --- | --- |
| Menu icons and fonts (`glui`, `ozone`, `xmb/monochrome`, `rgui`, `pkg`) | CC BY 4.0, fonts carry their own | Fine with credit |
| Menu sounds, 1.4 MB, mostly `bgm.ogg` | CC BY-NC 3.0 (ViRiX Dreamcore) | Non-commercial. Off by default |
| Wallpapers under `rgui/wallpaper` | Mostly stated (CC BY, CC BY-SA, CC0, Pixabay, Unsplash). Five (`gadsby_blue`, `gadsby_fires`, `gadsby_lines`, `c1902`, `jcpenny`) name an author and no license; `mystery_blocks` is a CC BY 2.0 photo that shows Nintendo imagery | Only used if a user picks a theme |

Separately, ROCKNIX's `patches.tgz` carried clips of game and console sounds
into the image (`usr/share/libretro/sounds`). Nothing used them. The build no
longer copies them, and the bundle repacks the archive without them.

## To run on the Mac

1. Build as usual. The `system` step must compile `bird-licenses` and must not
   print `license texts are missing`.
2. Run the command above and read `MISSING.txt`. Expected: `compat.tar.gz`
   only.
3. On a handheld, open Manage > System > Information > Licenses and page
   through one long text.

Some notice extraction is unverified: the reader archives for dkjson, lpeg,
MuPDF, SQLite, GLib, Spore and tar could not be fetched where this was written.
Go apps' module dependencies are not collected by `--app`; the app store is off.

## Open questions for dani

| Question | Reading | Recommendation |
| --- | --- | --- |
| The old libraries in `compat.tar.gz` | GPL and LGPL code without its source cannot go in a public download | Before the alpha, build what ports need from source and drop the rest |
| Box64 and Box86 carry a prebuilt x86 `bash` and x86 libraries | `bash` is GPL-3.0; we pass on a binary we cannot tie to a source | Find the source they were built from and add it, or build our own |
| The five wallpapers without a license | No license means no permission | Remove them |
| The non-commercial menu sounds | Fine while birdOS is free | Keep, or drop to save 1.4 MB |
| The default menu background (`firmware/assets/bird-launcher-backdrop.png`) | Its origin is not recorded | Say where it came from, so it can be credited or replaced |

Permission for DraStic is still unasked; that message is dani's to send. The
lawyer questions stay in [DISTRIBUTION_READINESS](DISTRIBUTION_READINESS.md).

## Checks

`kernel/rocknix/tests/test-source-bundle.py`. The per-lock review records and
the older preflight, `release-license-inventory.py --source-offer-plan`, are
described in [ALPHA_SOURCE_INVENTORY](ALPHA_SOURCE_INVENTORY.md).
