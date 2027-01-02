# Source code and license texts for a download

What goes with a birdOS download: the source of what is in it, the license
texts on the console. DraStic is in no download. Nothing here publishes or
uploads anything, and none of it is a lawyer's ruling.

State, January 2, 2027: on `main`. Source archives made from real builds are on
the [releases page](https://github.com/danielbuva/birdOS/releases) for the
development builds. No public download exists yet.

## The source bundle

One command, from a clean checkout, after the build:

```sh
python3 -B tools/system/source-bundle.py OUT --commit REV \
    --fetch --volume bird-source-2025.02.21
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

Left out on purpose, and listed as such in `MANIFEST.tsv`: PortMaster
and KOReader's release archive (finished programs we pass on; KOReader's source
is a lock of its own), the three Realtek firmware files (no source exists), and
RetroArch's `sounds/` folder inside `patches.tgz` (see below).

A release build (`release.sh` with the empty `release` file beside the key)
runs the command itself into `<out>/source` and prints `DO NOT PUBLISH` when
it is incomplete.

With a real build's legal-info and library lists nothing is expected to be
missing.

For a GitHub release, [source-archives.sh](../tools/system/source-archives.sh) `BUNDLE OUT NAME` makes archives below 2 GiB
and their checksums. Unpacked in one folder they are the bundle again. An update offers the difference
below as one archive, and the release of the full bundle stays up as long as a build points to it.

## Optional source difference (experimental)

Host-only review against `main` at `c4ec1b2`. Make the full source directories
for both builds first, using the ordinary command above. With those complete
directories (already obtained and trusted), optionally store just the difference:

```sh
python3 -B tools/system/source-bundle.py DIFF --difference EARLIER CURRENT
python3 -B tools/system/source-bundle.py FULL --reconstruct EARLIER DIFF
```

The difference directory is a separate package input, not a full source
bundle. It contains:

- The current `MANIFEST.tsv` and `README.md`, exactly as made by the full build.
- Files added or changed by name, byte count and SHA-256. A changed license or
  origin label alone does not require copying identical bytes again; the new
  manifest's labels still travel.
- `BASE.sha256`, the exact earlier manifest and README digests.
- `REUSED.tsv`, every unchanged payload's digest, byte count and earlier path.

Both commands require a new output directory. They read and check every
earlier payload, even those that the current bundle no longer names. They
refuse incomplete inputs, require byte counts and SHA-256 matches, and check
the copied payload before making the output directory available. They do not
write into either input. Reconstruction contains only the current manifest's
files and its README and manifest: obsolete files do not carry over. The
difference is one hop from a complete earlier bundle, not a chain.

This does not change `release.sh`, source acquisitions or full source
availability. It avoids shipping unchanged whole files, not repeated source
builds or partial archive recompression. SHA-256 checks compare supplied
content; the difference is not a release signature or a new trust mechanism.
Use only the known complete bundle directories; preserve the existing
release verification and source offer.

**Host evidence:** 19 source-bundle tests (the SourceDifference, SourceBundle,
Apps, Notices and RealLocks classes) passed on Python 3.12.16. The new tests
generate both full bundles using the existing exporter, change a config file,
add and omit a patch, and reconstruct byte-for-byte through the new CLI.
A missing or changed earlier fixture file refuses both operations without an
output directory. Repeated difference bytes match. One observed fixture
reuses 198,231 payload bytes with 2,899 bytes of difference metadata, a net
195,332 file bytes not copied to the difference. These are uncompressed
synthetic file sizes, not real release archive sizes or handheld performance.
No real build inputs, full release archives, upload or runtime tests ran.

Re-run the source tests without the unrelated native viewer:

```sh
python3 -B kernel/rocknix/tests/test-source-bundle.py \
    SourceDifference SourceBundle Apps Notices RealLocks
```

Before integrating a release flow, measure the difference and full package
sizes on two verified real source outputs, retain the exact earlier archive,
check offline reconstruction, and keep the full source offer available.

## Old port libraries

`providers/compat.tar.gz` holds old libraries that only downloaded PortMaster
ports load; nothing birdOS ships opens them. Apart from ROCKNIX's libxml2 and
SDL2 (the image leaves that SDL2 out), every one is byte for byte the file in
an Ubuntu 19.10 arm64 package. [compat.tsv](../tools/system/compat.tsv) says
which, [compat.lock](../tools/system/compat.lock) pins their sources, the
bundle carries them and the image takes their license texts from them. Nothing
was dropped. libxml2 is matched by version (2.11.5), not byte for byte.

Ubuntu 19.10 ended in 2020, so these libraries get no security fixes (OpenSSL
is 1.1.1c). Replacing them is work for after build 19.

## Box64 and Box86

Box64 and Box86 ship x86 programs ready-built in their repositories. The image
now replaces the two kinds that need source, `bash` (GPL-3.0) and the GCC
libraries, with files from Ubuntu packages ([x86.tsv](../tools/system/x86.tsv),
[x86-libs.sh](../tools/system/x86-libs.sh)), whose sources are locked. The
bundle repacks the two archives without the originals.

The eight packages ([x86.lock](../tools/system/x86.lock)) are finished programs,
and `build.sh` downloads them on the Mac in every build. The owner allowed these
eight on 2026-12-24; the rule for everything else stays official source only.

| File | x86-64 | i386 |
| --- | --- | --- |
| `bash` 5.1.16 | Ubuntu 22.04 | Ubuntu 22.04 |
| `libstdc++.so.5` | 22.04 | 22.04 |
| `libstdc++.so.6`, `libgcc_s.so.1` | 26.04 | 20.04 |

22.04 does not fit the last row: on x86-64 it is older than what Box64 ships
and drops `GLIBCXX_3.4.31` to `3.4.34`, and on i386 it calls four C library
functions Box86 has no wrapper for. The chosen files keep every versioned
symbol of the ones they replace and call nothing unwrapped, except that the
x86-64 `libstdc++.so.5` has 17 template symbols fewer. These are checks of
the files on a computer, not a run under Box64.

OpenSSL, libpng, mbedTLS and libunwind stay as shipped. Their licenses need
their text, not their source, and the image takes it from Ubuntu's sources.

**Ports to try on C.** PortMaster's own list names two that run through Box:

| Port | Runs through | Needs |
| --- | --- | --- |
| Deponia | Box64 | The bought Linux game files |
| Airline Tycoon Deluxe | Box86 | The bought game files |

Other ports may use Box without saying so. Without a bought game,
`box64 /usr/bin/bash-x64 -c 'echo $BASH_VERSION'` and the same with `box86`
and `bash-x86` show that the new shell and `libgcc_s` load.

## Apps

`--app ID` adds what an app's `upstream.tsv` pins, with the submodules of a program that has them (GitHub's archives leave them out); `release.sh` doesn't know which apps are offered and names none, so a bundle for a build with apps is made by hand; for Go programs (Syncthing,
Tailscale) every module `go.mod` requires, checked against `go.sum`. The
browser copies Ubuntu libraries, so also give
`--ubuntu browser=<built package>/LICENSES/ubuntu-sources.txt`; their sources
come from the same Ubuntu snapshot day as the build. For the full set:

```sh
for a in apps/*/app.tsv; do set -- "$@" --app "$(basename "${a%/app.tsv}")"; done
```

SunVox is closed freeware that its author allows anyone to pass on. Moonlight's
libraries taken from Ubuntu are permissive and need no source. Not yet run: a
build of the browser or of the Syncthing package with these changes. Still
needed before Brattoi ships: its author's OK for the logo.

## License texts and credits on the console

`tools/system/licenses.py` runs in the `system` step. It takes the notice files
out of the locked archives and Buildroot's `legal-info`, adds
[credits.txt](../tools/system/credits.txt), `LICENSING.md` and `LICENSE`, and
writes `/usr/share/bird-licenses`. A part without a notice is listed in
`01 MISSING.txt` there, and a release build fails on it. From the archives
fetched on a computer: 139 files, 2.6 MB, about 0.6 MB compressed.

On the console: **Settings > System > About > Licenses**. It shows the
system's texts; an app's stay in its own `LICENSES` folder on the card. The viewer,
`bird-licenses`, loads nothing until opened.

Once a download is offered, the page links the credits and the source of that
version on the releases page, and names Exophase. Until then it shows none of
the three. Uploading
the bundle there is a step the owner starts.

## Review of `assets.tgz`

219 MB, pinned by ROCKNIX (`f3262695…`). `assets.sh` copies 1,927 files, 25 MB.

| Part | License | Note |
| --- | --- | --- |
| Menu icons and fonts (`glui`, `ozone`, `xmb/monochrome`, `rgui`, `pkg`) | CC BY 4.0, fonts carry their own | Fine with credit |
| Menu sounds, 1.4 MB, mostly `bgm.ogg` | CC BY-NC 3.0 (ViRiX Dreamcore) | Non-commercial. Off by default |
| Wallpapers under `rgui/wallpaper` | Mostly stated (CC BY, CC BY-SA, CC0, Pixabay, Unsplash). Five (`gadsby_blue`, `gadsby_fires`, `gadsby_lines`, `c1902`, `jcpenny`) name an author and no license; `mystery_blocks` is a CC BY 2.0 photo that shows Nintendo imagery | The five are no longer copied. `mystery_blocks` stays, only used if a user picks it |

Separately, ROCKNIX's `patches.tgz` carried clips of game and console sounds
into the image (`usr/share/libretro/sounds`). Nothing used them. The build no
longer copies them, and the bundle repacks the archive without them.

## What build 20 added

Checked on December 24: the 33 new core archives and the three PPSSPP archives
were fetched and searched for notices. Six cores had none found, which would
have stopped a release build (Hatari, Uzem and four copies of libretro-common);
`licenses.py` now takes them from the file that states the license. Each look
is a package of its own and carries the license of the font it uses.

## To run on the Mac

1. Build as usual. The `system` step must compile `bird-licenses` and must not
   print `license texts are missing`.
2. Run the command above, with the apps, and read `MISSING.txt`. Expected:
   nothing missing.
3. On a handheld, open Settings > System > About > Licenses and page
   through one long text.

Checked on December 24 on a computer: the command fetched every lock and app
source (2.2 GB) except MuPDF's, tar's and WebKit's, whose sites were not
reachable, and a notice was found in every fetched archive. The legal-info,
the kernel configuration and the browser's library list come only from a build.

Run again the same day on `main` with every app (2.8 GB). `MISSING.txt` had
eight lines: the legal-info of the three Buildroot builds, the kernel
configuration and the browser's Ubuntu library list, which only a build has;
WebKit's and tar's archives, whose hosts the cloud cannot reach; and one
firmware license file the site refused for too many requests (fetched later,
checksum right). The Mac reaches all three. ParaLLEl N64's Angrylion folder
has no license file and is not built, so the download leaves it out.

## Open points

The default menu background is our own drawing since 2026-12-24 (`brand/`). A
build from before that, 20 included, carries a picture of unrecorded origin
and is not for release. The menu sounds (CC BY-NC) stay while birdOS is free.

The
lawyer questions stay in the private note ALPHA-release.md.

## Checks

`kernel/rocknix/tests/test-source-bundle.py`. The per-lock review records and
the older preflight, `release-license-inventory.py --source-offer-plan`, are
described in [ALPHA_SOURCE_INVENTORY](ALPHA_SOURCE_INVENTORY.md).
