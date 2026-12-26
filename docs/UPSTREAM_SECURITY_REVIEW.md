# Upstream security review: source baseline

**Analysis / needs-owner-review**, 2026-12-21, source snapshot `13d4d6f`.
This is an initial review of published fixes, not an exhaustive advisory
inventory, a finding about installed cards, or a decision to change pins.
Treat archive tags, included backports, resolved build options and installed
artifacts as separate evidence. No vulnerability was exercised.

**Verified (host):** the Buildroot 2025.02.20 archive matched the digest in
[the source lock](../tools/system/sources). On rootless Linux, `make defconfig`
and `make show-info` against the checked-in ARM64 and ARMHF defconfigs returned
206 and 146 entries respectively, including build-host dependencies. This
checks selection and versions, not the inventory of a finished SYSTEM.
The separate [boot lock](../tools/system/boot.sources) and
[early recipe](../tools/system/early.sh) supply Linux, firmware and early libc.

| Component | Pin | Published fix evidence and birdOS scope (needs-owner-review) |
| --- | --- | --- |
| Linux | 7.0.11 | The [7.0.12 stable log](https://www.kernel.org/pub/linux/kernel/v7.x/ChangeLog-7.0.12) contains a follow-up to CVE-2026-43500. The resolved H700 config has `AF_RXRPC` off, so that follow-up does not apply to this kernel configuration. This is one screened case, not a complete stable-branch review. Prioritize enabled filesystem, peripheral and network code for the next pass. |
| U-Boot | v2026.01 | Upstream landed [ext4](https://github.com/u-boot/u-boot/commit/fc16c847a1c9c6e0ee1f605849cc500a04c21602) and [ZFS](https://github.com/u-boot/u-boot/commit/c8f0294285f6588322363e1711bc57118e6fc9a3) bounds fixes. The [independent loader base config](../kernel/uboot-fast/base.config) excludes those features and the handoff uses FAT. This narrows the review of the source build only; it does not establish scope for every retained loader. |
| TF-A | v2.12.0 | [TFV-14 through TFV-17](https://tf-a.docs.trustedfirmware.org/en/latest/security_advisories/index.html) are outside this recipe's documented configuration: TFV-14/15 concern BL1/BL2, neither built by [firmware.sh](../tools/system/firmware.sh); TFV-16/17 list CPU families that do not include the H700 Cortex-A53. This is not a full TF-A changelog review. |
| musl | 1.2.6 | **Backported in source recipe.** Buildroot's musl patches record CVE-2026-6042 (0003), CVE-2026-40200 (0004–0006) and [CVE-2026-107891](https://lists.busybox.net/pipermail/buildroot/2026-October/815229.html) (0007); the early recipe applies the full musl patch set. The ordinary SYSTEM libraries on both ABIs are glibc. |
| BusyBox | 1.37.0 | **Backported in source recipe.** The locked Buildroot package includes CVE-2026-29004 (0019/0020), CVE-2024-58251 (0015) and CVE-2023-39810 (0016 plus follow-ups). See [the branch's CVE-2026-29004 record](https://lists.buildroot.org/pipermail/buildroot/2026-August/807842.html). Early applies the full package patch set. Retained prebuilt inputs are not characterized by this result. |
| Buildroot | 2025.02.20 | [2025.02.21 security entries](https://gitlab.com/buildroot.org/buildroot/-/raw/2025.02.21/CHANGES) intersect the ARM64 target package graph at Expat, glibc, GnuTLS, OpenSSL, OpenSSH and zstd; on ARMHF, Expat, glibc and OpenSSL. Build-host matches are Expat, OpenSSL, setuptools and zstd on ARM64, and the first three on ARMHF. These are upgrade-review candidates selected by package name, not confirmed vulnerability findings; test final staged inventories and ABI/configuration before deciding. |
| Mesa | 24.0.9 | Both ABIs select Panfrost/KMSRO and EGL/GLES. [Later upstream Panfrost notes](https://docs.mesa3d.org/relnotes/26.2.6.html) show correctness and resource fixes, but the notes checked here do not establish security applicability for the selected drivers. Keep unresolved; don't treat a generic Mesa result or an unbuilt driver as evidence about this path. |
| SDL2 | 2.30.12 | Both ABIs select SDL2 with KMSDRM and X11. [Upstream 2.32.10](https://github.com/libsdl-org/SDL/releases/tag/release-2.32.10) records an audio correctness fix, not a security advisory. [GHSA-rvfg-86cr-5r6p](https://github.com/FreeRDP/FreeRDP/security/advisories/GHSA-rvfg-86cr-5r6p) applies to FreeRDP's SDL frontend, not the SDL2 library itself. No SDL2-specific post-pin advisory was confirmed in this first pass; not a clearance. |
| PipeWire | 1.6.12 with three patches | [CVE-2026-5674](https://github.com/CVEProject/cvelistV5/blob/main/cves/2026/5xxx/CVE-2026-5674.json) covers the PulseAudio compatibility service and lists patched downstream builds. CVE-2026-14330 (unbounded stack use in the Pulse server) is in no 1.6 release either, 1.6.12 included. [pipewire-alloca.patch](../tools/system/pipewire-alloca.patch) fixes it. [pipewire-midi.patch](../tools/system/pipewire-midi.patch) stops a write to freed memory when Bluetooth goes off. [What changed](AUDIO_SESSION.md#pipewire-1612). |
| wlroots | 0.19.3 (birdOS Buildroot overlay) | [CVE-2026-121604](https://github.com/CVEProject/cvelistV5/blob/main/cves/2026/121xxx/CVE-2026-121604.json) lists versions before 0.20.2, and ARM64 selects Xwayland support. Prioritize owner review of patch and configuration before deciding between a scoped backport and an ABI-changing upgrade. The ARMHF defconfig does not select wlroots. |

Next: compare actual source manifests and staged binaries with this ledger,
trace candidate fixes only into supported configurations, and review stable
Linux and the remaining project branches beyond this sample. Preserve
offline/recovery operation, peripheral and accessibility support, and the
native audio and Xwayland compatibility paths. Do not change pins or trust
settings based solely on this source matrix.

## Taken for the build after 20

**On main since 2026-12-24, for the build after 20. The Docker build passed on
2026-12-25** (**guest**), on `8d04ab9c`: both bases, kernel, emulators, apps,
ports libraries and reader, with all SYSTEM tests. It is a trial signed with the
development key and goes on no handheld, so nothing here is on a unit. Build 20
is frozen at `b151eed7`, which has none of it. The tables here still describe the
pins of builds up to 20.

| Change | What it is | How it was checked (**host**) |
| --- | --- | --- |
| Buildroot 2025.02.21 | OpenSSL 3.5.10, GnuTLS 3.8.14, Expat 2.11.0, zstd 1.6.0, glibc 2.41-194 (see below), three OpenSSH backports, Linux 6.12.119 userspace headers | Signature of key 18C7DF28…E540, which also signed 2025.02.20. New archive locks in `compose.sh`, computed by a method that first gave both old locks exactly |
| wlroots | [wlroots-class.patch](../tools/system/wlroots-class.patch), the one line of CVE-2026-121604, taken from wlroots 0.20.2 | Applies with zero fuzz to the pinned 0.19.3 archive |
| FFmpeg 6.1.7 | In `buildroot.patch`, with Buildroot's patches 0001, 0005, 0006 and 0007 dropped: 6.1.7 has 0005 to 0007, and 0001 is for x86 only | Release signature of key FCF986EA…58D8, which also signed 6.1.5. The other two patches and [the decoder patch](VIDEO_DECODE.md) apply. [check-movie.c](../tools/system/check-movie.c) gives the same frame counts as with 6.1.5 (x86-64, its own build) |
| curl 8.24.0 | Buildroot's f0cda000bc in `buildroot.patch`: 14 CVEs, two of them use-after-frees in the OpenSSL backend (CVE-2026-111878, -111952). NTLM is gone, nothing of ours uses it | The same version the scraper and Moonlight already pin |
| glibc 2.41-194 | Buildroot's e6cc93e60b: CVE-2026-121757, -136270, -145112, -146837, -148716. Each needs a hostile setting or a failed allocation, taken because the volumes are rebuilt anyway | `elf/dynamic-link.h` is unchanged, our relocation patch applies |
| libarchive 3.8.12 | Not on Buildroot's branch, which has 3.8.10. mpv reads a file by its content, so a "video" that is an archive reaches it | Release signature of key 659C84C0…2B36, which also signed 3.8.10 |
| Book reader: MuPDF 1.25.6 | CVE-2026-3308, a very wide image in a PDF overran its row buffer. Two size checks in [reader.patch](../tools/system/reader.patch), after MuPDF 1.28.6's | On x86-64, with MuPDF's own library: the old code accepted a row that wraps, the new one refuses it, and four normal depths decode to the same bytes. The reader stage built with it |
| Book reader: libarchive 3.8.12 | It had its own 3.7.9 (`reader.sources`), which reads CBR, CB7 and CBT books: faults fixed since include out-of-bounds reads and double frees in the RAR readers. **Not in the `8d04ab9c` build** | x86-64 with the reader's cmake options: both versions read the 210 ZIP, RAR, 7-Zip and tar files of libarchive's own tests. The new one refuses more broken files, and lists non-ASCII names as the old one does. ABI and soname unchanged. The rebuilt arm64 reader opens CBZ, CBT and CBR as the old one does ([below](#comics-in-the-book-reader)) |
| `btmon` left out | [prune.sh](../tools/system/prune.sh): nothing runs it, and leaving it out answers CVE-2026-105460. The Bluetooth guest check uses Ubuntu's own | By reading the callers |
| Linux: two backports | [bluetooth-index-list.patch](../tools/system/bluetooth-index-list.patch) (CVE-2026-143781, from 7.3.8) and [rtw88-sdio-tx-padding.patch](../tools/system/rtw88-sdio-tx-padding.patch) (CVE-2026-139688, from 7.3.6). Both faults are in 7.0.11; 7.0.y ended at 7.0.14 without either | Apply with zero fuzz (no vendor patch touches the two files), and the kernel built with them. Not booted on a handheld |

**Cross-built on an x86-64 Linux host** with the recipe's own preparation and
defconfig (Buildroot's own cross compiler; before the native Docker build): the new
glibc with our relocation patch, OpenSSL, OpenSSH, GnuTLS, Expat, zstd, curl,
FFmpeg and wlroots with its patch all built for arm64, and Expat, OpenSSL, curl and
FFmpeg for armhf. Against the old versions
built the same way, the stripped libraries grow by 102 KB in all: libavcodec,
libavfilter and libavformat 57 KB, the rest 4 to 12 KB each. sshd, curl and
wlroots keep their size. Of the files read before applications are ready,
libcrypto, libssl, zstd and Expat grow by 24 KB together.

The second round (curl 8.24.0, glibc 2.41-194, libarchive 3.8.12) was cross-built
the same way: glibc with our patch and curl for both kinds, libarchive for arm64.
The sizes above are from the first round.

What could show up on a handheld:

- **Wi-Fi:** the SDIO padding now copies no more than before but zeroes the
  tail; its author measured about 2% less upload on an RTL8723BS.
- **Start:** `system-boot-order.txt` names the new `libexpat.so.1.14.0` and
  `libzstd.so.1.6.0`; with the old names both would have left their place among
  the files read first. glibc's changes are in scanf, gettext, regex, glob,
  iconv, resolver, locale paths and maths, none in program loading. Expat builds with
  `-fno-strict-aliasing` again, so D-Bus, fontconfig and Mesa may parse their
  XML very slightly slower.
- **SYSTEM size:** zstd 1.5.7 and 1.6.0 gave the same number of compressed bytes
  for 57 MB of arm64 programs in 128 KiB blocks at level 19 (14,475,090 each),
  and unpacked them equally fast (x86-64).
- **Films:** 6.1.7 reads on after a source says "not yet", and h264, demuxer and
  subtitle code changed. A PSP movie that refills is covered by check-movie.c
  on the host only.

Not taken, on purpose:

- wlroots 0.20 also checks the length of other X11 window properties. 0.19.3
  does not. An X11 client here is a port running as root, so it gains nothing
  by that; it is the same for CVE-2026-121604.
- The reader's other libraries (MuPDF's smaller faults, LibreSSL 4.1.0) are as
  they were.
- The book reader builds its own zstd 1.5.7 and others from
  `reader.sources`, which Buildroot does not touch. CVE-2026-124851 (zstd up to
  1.5.7, leftover memory in unpacked output) covers that copy; the reader has no
  network service that would send the output back.
- mpv stays as the tables say.
- libffi 3.8.3 (Buildroot marks it security): a large jump under Python and
  Wayland, and what reaches it is program code, not data from outside. The
  changes read are hardening and fixes for other calling cases.
- D-Bus CVE-2026-143951 and -143952 (fixed in 1.16.6, we have 1.14.10): both need
  a program already on the local bus. Ports run as root, so little is gained.

### The kernel series (a recommendation, not decided)

Stay on 7.0 with backports for the alpha, then move to **7.3**, the 2026
long-term series (supported to October 2028). 7.0 gets nothing more, so every
later fault has to be found and backported by us.

A dry run of the patches on 7.3.11 (**host**, `patch` only, nothing compiled):
of the 23 vendor patches, 0005 (RTL8733BU), 0003 (TCON top) and 0110 (panel
driver) stop applying, beside one that the same script also fails on 7.0.11; of
29 of our own, `h700-dma-position`, `h700-uart`, `page-records` and
`sysfs-activate` need rework. Then the config, the out-of-tree drivers, and
every start cut measured again on A.

`8d04ab9c` holds every change in the table, and the build checks what it
downloads against the two archive locks in `compose.sh`, which are the ones
computed for these versions. That is from the sources and the pass. The built
files themselves were then opened on the Mac: `btmon` is absent, both libcurl
libraries say 8.24.0, `libarchive.so.13.8.12` is there, the reader's MuPDF has
the new check, and SYSTEM without parts is 427,237,376 bytes against build 20's
427,024,384 (213 KB more, with everything else on main since).

Still to show:

1. `load-map.py --system` accepts the image. A new reader stage for its
   libarchive.
2. Guest tests of the boot and update stages.
3. On C, with the first build that may go on it: applications ready and Game Boy hand-over to sound, 8 starts each,
   against the build before; an SSH and SFTP login, and a wrong password; a
   PortMaster download over TLS (ports find the new libraries); Wi-Fi and a
   Bluetooth gamepad with the new kernel patches; a film; a PSP
   game with a movie (WipEout Pure or Burnout Legends on B); one X11 port; a PDF
   with pictures in the book reader.

### Comics in the book reader

2026-12-25, both arm64 readers (libarchive 3.7.9 and 3.8.12) in a container on the Mac, small comics made for this, every page drawn
and its colour compared. Both readers do the same:

| Comic | Page names | Result |
| --- | --- | --- |
| CBZ, CBT, CBR in the RAR 5 form | plain, accented, Japanese | Opens, pages right and in order |
| CBR in the older RAR 4 form | plain | Opens |
| CBR in the older RAR 4 form | accented | **Doesn't open, or ends the reader with a crash**, depending on how the names are stored |
| CB7 | any | Doesn't open: this MuPDF doesn't know the ending |

Repaired on `main` for build 23 (2026-12-26), and the menu lists comics now. The reader never sets a locale, so its libarchive turned names into ASCII.
A name with an accent then came with a warning, which MuPDF took for a damaged file, or didn't come at all, which it didn't expect.
MuPDF 1.27.2 still does the same. Now libarchive's names are UTF-8 whatever the locale
(`bird-names.patch`), and MuPDF goes on after a warning and gives a name in an old PC's letters a readable one (`bird-comic-names.patch`, both in
[reader.patch](../tools/system/reader.patch)). No locale data is needed. On a PC, with both libraries built from the reader's own sources: the comics of the table,
11 files, all pages right, where 4 stayed shut and 1 crashed before; and 30,000 damaged ones without a crash. `check-reader.lua` opens two such comics at every build.
CB7 isn't listed.

## Linux 7.0 stable follow-up — analysis / needs-owner-review

The [kernel.org 7.x archive](https://www.kernel.org/pub/linux/kernel/v7.x/)
lists 7.0.12, 7.0.13 and 7.0.14 after our 7.0.11 pin. The
[stable maintainer's 7.0.14 announcement](https://lists.openwall.net/linux-kernel/2026/06/27/325)
marks 7.0.y end-of-life. Even the final point release is not a maintained
destination. Agree on a supported target with the kernel owner and replay
the H700-specific build and boot checks before discussing a pin change.

A host scan found 333, 381 and 42 change entries respectively (756 excluding
the three release headers). The table covers all explicit CVE references
in those public changelogs, not all security-relevant fixes: stable commit
messages often omit CVE IDs, and later assignments are a separate source.

| Source | Explicit reference | Applicability to the pinned H700 recipe |
| --- | --- | --- |
| [7.0.12](https://www.kernel.org/pub/linux/kernel/v7.x/ChangeLog-7.0.12) | CVE-2026-43500 follow-up | Not selected: `AF_RXRPC` is off in the H700 config. |
| [7.0.13](https://www.kernel.org/pub/linux/kernel/v7.x/ChangeLog-7.0.13) | CVE-2025-10263, two ARM64 follow-up entries | Not selected: the [vendor's affected-core list](https://tf-a.docs.trustedfirmware.org/en/latest/security_advisories/security-advisory-tfv-17.html) does not include the H700 Cortex-A53. |
| [7.0.13](https://www.kernel.org/pub/linux/kernel/v7.x/ChangeLog-7.0.13) | CVE-2026-46300 follow-up | The [kernel CVE team's record](https://kernel.googlesource.com/pub/scm/linux/security/vulns/+/104f5df494e2b3a98cefcda25ff01cdead552511/cve/published/2026/CVE-2026-46300.mbox) places the original fix in 7.0.10, before the pin. Keep the later follow-up in the owner's compatibility review rather than treating the reference as an unfixed original CVE. |
| [7.0.14](https://www.kernel.org/pub/linux/kernel/v7.x/ChangeLog-7.0.14) | No explicit CVE reference in the changelog | Not a clearance: FUSE, USB, Bluetooth, DRM and MMC are relevant families in the three logs, and per-driver review is still needed. |

No pins or runtime settings changed. This is source analysis, not installed
device evidence or a security clearance.

## Task 8 disposition — analysis / needs-owner-review

Each disposition is for the named evidence above and the source recipe,
not the component as a whole. **Applies** can mean a fix is already
carried or a selected configuration needs follow-up; it is not a claim
of an unpatched installed vulnerability.

| Pin | Disposition | Handoff |
| --- | --- | --- |
| Linux 7.0.11 | **Needs owner:** the reviewed RxRPC and ARM64 follow-ups do not apply to H700; the original XFRM fix predates the pin. | Choose a maintained branch and replay the H700 checks. Do not promote 7.0.14 as a maintained baseline. |
| U-Boot v2026.01 | **Doesn't apply** to the independent recipe for the reviewed ext4/ZFS fixes: those features are not selected. | Match each retained loader to its own built configuration before carrying this conclusion over. |
| TF-A v2.12.0 | **Doesn't apply** for TFV-14–17 to the reviewed BL31-only Cortex-A53 configuration. | Recheck if the firmware stages, CPU families, or input recipe change. |
| musl 1.2.6 | **Applies, already carried** in the locked early-runtime patch set. | Check the same patch set appears in the canonical early build record. |
| BusyBox 1.37.0 | **Applies, already carried** in the locked source recipe. | Account for retained prebuilt inputs separately; the source backports do not attest those bytes. |
| Buildroot 2025.02.20 | **Applies to package selection**, not yet to every final artifact. | Compare the named 2025.02.21 intersections against ARM64, ARMHF and host-tool build inventories separately. |
| Mesa 24.0.9 | **Needs owner:** published evidence reviewed here does not resolve the selected graphics paths. | Match Mesa's built feature inventory to driver-specific fixes; do not infer coverage from the upstream version alone. |
| SDL2 2.30.12 | **Needs owner:** no direct post-pin advisory confirmed in this pass. | Separate SDL2 from FreeRDP's SDL frontend, SDL add-on libraries and SDL3 compatibility code in future checks. |
| PipeWire 1.6.12 | **Updated in source.** The Pulse server runs inside the audio process, for local root clients only. | Check the first full build with it ([how](AUDIO_SESSION.md#pipewire-1612)). |
| wlroots 0.19.3 | **Applies at source selection level** on ARM64: the published affected range includes this pin and Xwayland is selected. Not selected on ARMHF. | Confirm the staged version and patch provenance, then test native Wayland and the Xwayland path with the candidate fix. |

This completes the board's per-pin disposition review. Keep the listed
owner follow-ups open; no pins or installed state changed.

## Task 23: compatibility-service follow-up

**Host source analysis / needs-owner-review, Dec 21, 2026.** Checked the
SHA-256-pinned sources and public upstream fix diffs with `git apply --check`.
No compiler, patch installation or vulnerable-input test. These are
supported source routes, not observations of an installed handheld.

| Advisory | Disposition |
| --- | --- |
| [PipeWire CVE-2026-5674](https://security-tracker.debian.org/tracker/CVE-2026-5674) | **Fixed by the [update to 1.6.12](AUDIO_SESSION.md#pipewire-1612).** Neither this nor CVE-2026-14330 crosses a boundary on birdOS, so 1.2.8 was not an emergency. The Pulse server listens on one Unix socket in `/run/0-runtime-dir` (mode 0700, root), and `pipewire-0` is writable by root only; an unprivileged user was refused on both in the audio guest, and no network socket is open. Games, ports and emulators run as root, so they can connect, but could already do anything the audio process can. The daemons with their own users (dbus, resolved, timesyncd) are refused. Text a media file supplies, such as a title, reaches the server only as a stream's name, which the unbounded code uses only for a client with no application name. This changes if ports ever run as another user, or if a network audio module is loaded. Its five upstream commits did not apply to 1.2.8, so the update takes the supported 1.6 series instead. |
| [wlroots CVE-2026-121604](https://github.com/CVEProject/cvelistV5/blob/main/cves/2026/121xxx/CVE-2026-121604.json) | **Reachable for X11 clients; fix applies cleanly.** ARM64 enables wlroots Xwayland; Buildroot selects the Xwayland binary. bird-kiosk creates it in lazy mode, so native Wayland without a connecting X11 client does not start the server. The [two upstream references](https://gitlab.freedesktop.org/wlroots/wlroots/-/commit/4412992469540b1d578cb94a5cd4e6e5829812dc) have the same stable patch ID; each independently passes on wlroots 0.19.3. Use one, not both. |

The pinned Buildroot base recipe says wlroots 0.18.2, but
`tools/system/buildroot.patch` changes both the version and archive digest
to 0.19.3; the apply check used that archive. PipeWire has since moved to 1.6.12. For
acceptance, the owner should verify the staged package and policy, then run
ordinary PulseAudio/ALSA and native Wayland/Xwayland application checks
on the selected fix. No package versions, policies, or releases changed.

## Media dependencies: follow-up source review (task 79)

**Analysis** at `447be4c` (2026-12-22). These entries extend the
ledger; no newly verified incident, exploit test, target build or
release clearance.

| Component and current pin | Supported update evidence | Integration decision |
| --- | --- | --- |
| FFmpeg 6.1.5 (both target ABIs) | [Official downloads](https://ffmpeg.org/download.html) list same-series 6.1.7; [changelog](https://github.com/FFmpeg/FFmpeg/blob/n6.1.7/Changelog) records further robustness/correctness changes. [Security list](https://ffmpeg.org/security.html) does not establish a specific later CVE mapping for all of them. | Prioritize an owner-reviewed 6.1.7 candidate using exact verified sources and lock closure. Libraries are used by MPV, the deferred RetroArch media module and PPSSPP; CLI disabled is not non-applicability. Run ordinary media/codec checks on both ABIs, retain existing formats and settings. |
| MPV 0.38.0, locked commit 02254b92 | [Upstream policy](https://github.com/mpv-player/mpv/blob/master/SECURITY.md) supports current stable only; [v0.42.0](https://github.com/mpv-player/mpv/releases/tag/v0.42.0) is available. Upstream reports an advisory affecting older releases; no clearance for the pinned route. | Not a drop-in bump: [new build requirements](https://github.com/mpv-player/mpv/blob/v0.42.0/meson.build) need newer libplacebo than our 7.342.0 and separate SDL options. Review the actual output/control routes and replay the local durable playback-position integration before updating. Treat retained pin as unsupported until migration verified. |
| PipeWire 1.2.8 | The [update to 1.6.12](AUDIO_SESSION.md#pipewire-1612), since taken, already records the relevant owner work; no additional distinct fix was verified in this slice. | Keep the existing reviewed update and matched audio/accessory tests, not a separate parallel proposal. |

These are update candidates and ownership decisions, not judgments
that a feature is safe to remove or that a particular file triggers a
fault. No publication or pin change follows.

### Graphics/input maintenance follow-up (analysis)

Source at `14c0853`, upstream status checked 2026-12-22.
This is support and migration evidence, not exploit or device testing.

- **SDL2 2.30.12:** [upstream SDL2 policy](https://wiki.libsdl.org/SDL2/FrontPage)
  says only occasional critical maintenance is expected. Evaluate the
  classic 2.32.10 interim candidate already in the ledger separately from
  [SDL2 compatibility on SDL3](https://github.com/libsdl-org/sdl2-compat)
  (current stable series 2.32.76). An ABI claim alone does not validate
  our local input/joystick patches and existing prebuilt providers. Match
  both ABIs, controller hotplug, SDL audio, Wayland/KMSDRM/X11 and
  accessibility routes before deciding.
- **Wayland 1.23.1:** exact [Buildroot base recipe](https://github.com/buildroot/buildroot/blob/2025.02.20/package/wayland/wayland.mk)
  remains the pin; local protocols overlay differs from libwayland.
  [Upstream releases](https://wayland.freedesktop.org/releases.html)
  list 1.26.0 stable. Align host scanner, target generated protocol
  code, wlroots and SDL; no individual new advisory applicability
  established here.
- **libxkbcommon 1.9.2:** [base recipe](https://github.com/buildroot/buildroot/blob/2025.02.20/package/libxkbcommon/libxkbcommon.mk);
  [upstream release notes](https://xkbcommon.org/doc/current/release-notes.html)
  list 1.13.3 compatibility and validation fixes. New include-path
  packaging needs matched local compose hook, dual ABI keyboard maps,
  actual X11/Wayland layouts and external controls; avoid beta versions.
- **libinput 1.27.0:** the [exact base package recipe](https://github.com/buildroot/buildroot/blob/2025.02.20/package/libinput/libinput.mk)
  documents carried fixes and some excluded code. This is branch evidence,
  not verification of installed target libraries or all exposure. Keep
  peripheral compatibility; verify actual selected closure separately.

Official latest libinput/wlroots release endpoints were unavailable in
this review; no unsupported latest version claim. No pin update,
build, release clearance or feature removal.

### Common library maintenance follow-up (analysis)

Exact upstream Buildroot 2025.02.20 recipe text (source tree reviewed
at `f07f2f8`), not an assertion about a particular installed SYSTEM.

| Selected library | Official release status | Candidate and boundary |
| --- | --- | --- |
| libarchive 3.8.10 | [3.8.11](https://github.com/libarchive/libarchive/releases/tag/v3.8.11) is described as a security/bugfix release. | Evaluate same-series upgrade; the CLI pruning does not remove the library or MPV use. Verify actual staged library/dependents and ordinary archive/media behavior. No specific affected-range assertion. |
| OpenSSL 3.5.9 | [3.5.10 notes](https://openssl-library.org/news/openssl-3.5-notes/) describe a security patch release, largest severity Low; [3.5 LTS](https://openssl-library.org/source/index.html) continues through 2030. | Same-branch owner review, ordinary TLS/Python/SSH/media and update/rescue checks. No production signature or trust policy change. |
| Expat 2.10.0 | [2.11.0 release](https://github.com/libexpat/libexpat/releases/tag/R_2_11_0) describes security corrections and XML support changes. | Verify both ABIs and host dependency separately, ordinary configuration/ABI cases, no affected-endpoint inference. |
| zlib 1.4 | [Upstream](https://zlib.net/) lists 1.4 current in this review. | Retain current stable unless new source-matched evidence; not security clearance. |

The source package recipes contain no libarchive/libzlib/Expat local
patch files at this tag; OpenSSL's listed patches are portability,
reproducibility and installation related. This is an update-readiness
inventory, not a change to pinned inputs, a rehearsal or a release claim.
