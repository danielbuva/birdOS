# Active birdOS path

This document is the authority for the code that builds, installs and runs the
accepted release, **stock-root v6.23**. The independent system has its
own [handoff](docs/SOURCE_SYSTEM_HANDOFF.md#private-integration-at-08fe2b7) for B and C. Both use experimental loaders.
These installations do not change release or update eligibility.

| Accepted release | Value |
| --- | --- |
| Release | `v6.23-20260831-011812` |
| Source | `557eb377fdc3b881fb8bf6221879875d834eac6c` |
| Deploy manifest | `0083e85cfb803d72a79cb94e51265a38cf7d8fdc29c780303f47baf849de3fcb` |
| Device contract | `1664a3778abcd3687865a82fd28bba5b468f6c3c7e9a46bf90f7c3acb1e08162` |
| Catalogue | `9795aae6baddc292f5d9954a444656e303db305c639284f16eb10288c41f1f93` |
| Kernel LZ4 | `05f3b40c4d1c2b4255745b9814052b9e1d091f22f9bd1499a5841b41b24771bc` |

The complete host gate and the broad RG34XX-SP gate passed on 2026-08-30,
including all 29 Input Test checks, PortMaster Wi-Fi, suspend and shutdown.
The accepted boot recorded input, usable frame and storage at 518, 522 and
2,653 ms, and the boot before it 660, 672 and 2,824 ms. The development
units now run later layout A builds, listed in the
[source handoff](docs/SOURCE_SYSTEM_HANDOFF.md#device-references). Those are
not promoted releases.

The previous accepted release, `v6.23-20260830-233244`, is verified in the
private archive at manifest digest
`4e56439f170dd15507bc594ae0a3bf6272dd82738bdff85e0c2efd66d67081d6`. It is not
an on-card rollback. A successor becomes the baseline only when its exact
source, release, manifest, contract and catalogue pass the host and physical
gates.

birdOS targets one device: the Anbernic RG34XX-SP. Fixed paths, device names,
display geometry and hardware policy are deliberate. Older muOS stages,
source-kernel challengers and clean-root experiments remain useful evidence,
but they are not alternate active implementations.

The 128 MiB partition holds a canonical base and the mutable development
slot. During a device update the running release stays intact until the
next canonical deployment. Namespace v1 is active: the runtime uses
`/run/bird`, `/storage/roms`, `/storage/media` and
`/storage/bird-data/Bird`. The corrected canonical provider map and broad
RetroArch, Flycast, PPSSPP, DraStic, OpenBOR, Ports, media, networking,
persistence and hardware gate passed. Legacy fallback boot bytes and the old UI
are no longer installed; remaining historical source is not active-path
compatibility or ordinary production history.
Seatd and udevd stay warm. Exiting them on demand moved work into content
launch. Builds default to the panel-only DTB. Use `--hdmi` to include HDMI.

Use [the active roadmap](ROADMAP.md) for engineering priorities and
feature policy. This record describes accepted behavior. Numbered stages
below refer to the historical promotion sequence.

## Authority

| Responsibility | Canonical source |
| --- | --- |
| Complete stock-root build | [`kernel/rocknix/build-stock-root-compat.sh`](kernel/rocknix/build-stock-root-compat.sh) |
| Early initramfs overlay | [`kernel/rocknix/build-stock-root-early-initramfs.sh`](kernel/rocknix/build-stock-root-early-initramfs.sh), invoked by the complete build |
| Final-root integration | [`kernel/rocknix/stock-root/`](kernel/rocknix/stock-root/) |
| Launcher | [`launcher/bird-launcher.c`](launcher/bird-launcher.c) and its generated catalogue |
| Launcher visual source | [`firmware/assets/bird-launcher-backdrop.png`](firmware/assets/bird-launcher-backdrop.png) and [`firmware/generate-launcher-bootlogo.py`](firmware/generate-launcher-bootlogo.py) |
| Card deployment | [`firmware/mac-update-rocknix-stock-root-v6.sh`](firmware/mac-update-rocknix-stock-root-v6.sh) |
| Mutable local development | [`dev-build-and-deploy.sh`](dev-build-and-deploy.sh) and [`DEV_WORKFLOW.md`](DEV_WORKFLOW.md) |
| Legacy Ports data migration | [`firmware/mac-migrate-rocknix-ports.sh`](firmware/mac-migrate-rocknix-ports.sh), run separately before deployment |
| Accepted hardware and product policy | [`DEVICE_PROFILE.md`](DEVICE_PROFILE.md) |
| Current optimization work | [`ROADMAP.md`](ROADMAP.md) and [compatibility audit](ROCKNIX_AUDIT.md) |
| Fixed machine-readable hardware contract | [`bird-device-contract.tsv`](bird-device-contract.tsv), compiled through its generated launcher header |

The complete build emits `deploy-manifest.tsv` at the build-output root. That
manifest is the authority for every deployed regular file, required empty
directory, mode and digest, plus every immutable external byte stream consumed
by build or deployment. The updater uses the same file for preflight, staging
and installed-tree verification; a second hand-maintained copy list is not an
independent source of truth.

The manifest records the deployed device contract and its digest plus the
generated catalogue digest. The device contract never refers back to the
manifest. A promotion record created only after the physical gate binds source
SHA, immutable release ID, manifest digest, device-contract digest and
catalogue digest. Live measurements are acquired and sealed outside the source
tree before any optional import under `measurements/`.

Generated files below `kernel/work/` are build results, not source. The old
committed `launcher/bird-launcher.o`, card-side installers and historical
payload checksums were removed from the tree on 2026-12-11; see
[`docs/history/README.md`](docs/history/README.md#removed-legacy-files).

## Pinned compatibility base

The active baseline retains the exact ROCKNIX `20260701` DDR4 compatibility
base:

- the release `KERNEL` and `dtb.img`;
- the immutable ROCKNIX `SYSTEM` image;
- the captured, configured writable `STORAGE` image; and
- the release-matched H700 joypad module used by the early overlay.

The complete builder verifies these inputs before generating birdOS files.
The active canonical release uses birdOS's reproducible IRQ-button Linux
7.0.11 Image as its exact LZ4 frame while retaining the shipping-identical DTB,
accepted module set, external initramfs overlay and fixed integration layer.

For earlier kernel variants, measurements and failed trials, see the
[historical acceptance record](docs/history/ACCEPTANCE.md#pinned-compatibility-base).

## Build and deployment

Supported birdOS-owned local changes use
`./dev-build-and-deploy.sh --changed` during iteration. The one mutable
`dev-current` release is derived from a verified immutable production release,
is rebuilt only through its complete manifest, and is never an accepted
release, production rollback, previous selector or archive target.
`./dev-build-and-deploy.sh --all-local` is the complete local rebuild and
host-test gate before the final development-device physical gate. A passing
development gate still does not confer production acceptance.

Canonical production deployment requires
`./dev-build-and-deploy.sh --clean` first and fails closed if `dev-current` or
its `/flash/bird-dev` metadata remains. If malformed metadata prevents ordinary
rollback while `dev-current` is selected,
`./dev-build-and-deploy.sh --recover-production` restores only the separately
saved, fully verified production selector and preserves the damaged metadata
for diagnosis. `./dev-build-and-deploy.sh --clean-recovered` then verifies that
exact selector without parsing the damaged state and removes only the reserved
development release, attempts, metadata, and stale `.dev-current.new.*` copy
stages. Before deleting anything, both cleanup modes publish the strict
top-level `bird-dev-cleanup.tsv` authority containing the exact production
selector, production manifest digest, and fallback/recovery byte identities.
It survives partial metadata deletion and is removed only after cleanup and
production invariants verify. Production refuses that authority, interrupted
`.bird-dev-cleanup.tsv.dev-new.*` publications, and hidden copy stages until
`--recover-production` plus `--clean-recovered` completes. The complete
workflow and its supported/full-release boundary are authoritative in
[`DEV_WORKFLOW.md`](DEV_WORKFLOW.md).

Committed changes to the production builder or updater cannot be validated by
deriving `dev-current` from an older production manifest: the first development
build intentionally stops before card writes until a clean canonical release
from the current commit or a descendant has passed its own RG34XX-SP gate.

Use `./build-and-deploy.sh --release --device --trim1-kernel` on the
current Tier 1 unit. Device installs default to timestamped IDs.
`--release-id ID` chooses a preferred ID. Collisions on the card get
a timestamp suffix. Only `--archive-releases` checks remote tags.
A device dry run can still enter card mode.

1. `build-stock-root-compat.sh` validates the pinned upstream inputs and the
   exact upstream files it consumes.
2. It compiles the final-root launcher, PID waiter, controls worker and power
   worker, generates the reduced autostart coordinator, and invokes the early
   overlay builder.
3. It assembles a complete release card tree and emits the canonical
   `deploy-manifest.tsv` only after validating scripts, binaries, units and
   upstream identities.
4. The Mac updater validates the removable-card identity and immutable inputs,
   then stages the complete release in a hidden sibling below
   `/flash/bird-releases/` without modifying the active runtime.
5. It verifies the staged tree against the release manifest, atomically
   renames it to `/flash/bird-releases/<release-id>`, and records the manifest
   digest in that release's `.complete` marker. The previously selected complete
   release remains intact throughout staging, verification and activation. Only
   afterward may the canonical workflow retire it. Device handoff keeps
   the running release and SYSTEM until a later update.
6. The extlinux entry names the matching kernel, initramfs, DTB and
   `bird_release` ID. A verified rename of `extlinux.conf` activates it.
   `extlinux.previous.conf` then points to that same base.
7. Legacy same-volume Port layout conversion is an explicit card-data migration
   performed by
   [`firmware/mac-migrate-rocknix-ports.sh`](firmware/mac-migrate-rocknix-ports.sh),
   outside the runtime transaction. The updater refuses a nonempty legacy tree
   or an unverified PortMaster provider, so both conditions must be resolved
   before selector activation without producing a mixed birdOS runtime.

The accepted PortMaster provider is the exact repository-pinned managed
inventory of the official `2026.07.28-1212` tag. Its optional upstream
`pylibs.zip` is accepted only when absent or byte-identical to the recorded
nested archive. Installation and migration verify the whole managed tree.
The verifier batches size and digest reads in pinned order, checks the exact
output including filenames, then rechecks the manifest before publishing a
checkpoint. Normal launches reuse the completed installation.
Provider-local Python caches are tolerated only because every
PortMaster, Port and KOReader execution redirects Python cache lookup to a fresh
tmpfs prefix and disables bytecode writes; they are never an executable trust
source. The updater may atomically migrate an absent, empty, v1 or v2 checkpoint
after exact verification, but it never rewrites managed provider bytes. A
different v3 checkpoint or unrecognized provider state fails before stale-stage
cleanup or selector mutation.
The full managed-tree verifier runs only during host deployment or a
transactional provider bootstrap. Normal device boots and content launches
validate the exact persistent installation checkpoint, perform bounded
once-per-boot setup, and never rescan or hash the 445 MB provider tree.

The canonical installer holds the card lock during retirement. It verifies
the manifest, completion marker, files, SYSTEM and active selector locally.
When space is short, it can reclaim verified inactive releases before
staging. A previous selector naming a retirement candidate is atomically
redirected to the current base before deletion. A failed build leaves
the active source intact.

By default no remote lookup, package or backup is made. An explicit
`--archive-releases` requires private immutable GitHub releases. The installer
downloads and verifies the published payload before removing the local copy.
A failed upload or verification preserves the affected release.

The builder fixes locale, timezone, umask and generated filesystem metadata,
and it rejects a persistent source-tree change during the build. Repeatability
is tested with the current host toolchain across distinct output paths and host
settings. The Homebrew compiler and archive tools are not yet hermetically
pinned across future upgrades; that stronger cross-host guarantee belongs to
the complete-image work in the roadmap. Release and installed bytes are still
fully content-addressed by the canonical manifest.

The host transaction covers updater process interruption: before the selector
rename, the previous complete runtime remains selected; after a verified
rename, only the complete new release is selected. A partially copied tree is
never a valid activation target. The selector lives on FAT, so this is not a
claim that arbitrary power loss during a FAT metadata update is boot-atomic.
The selected policy handles an unbootable result by returning the card to the
host; it does not add a U-Boot A/B state machine.

## Boot and runtime sequence

1. **Bootloader:** extlinux selects the active release's versioned unchanged
   ROCKNIX kernel and DTB plus its `bird-initramfs.cpio.gz`, and identifies that
   release with the `bird_release` command-line parameter. The accepted
   production entry maps fbcon away from the fixed panel and disables the VT
   cursor without enabling the serial console, so Sway teardown
   cannot clear the launcher-owned framebuffer or expose a console cursor before
   the replacement launcher takes ownership.
2. **Early overlay:** the overlaid ROCKNIX init calls `bird-early.sh start`
   after the special filesystems exist. It creates the storage event channel,
   loads the exact H700 input module and starts the static framebuffer launcher.
3. **First usable menu:** the launcher installs a `/dev/input` creation watch,
   tries the measured event hint and makes one complete named-input recovery
   scan before inspecting framebuffer recovery. If input is not already
   available, it paints a launcher-owned base with no menu rows, then blocks on
   the watch and validates only newly created numbered event nodes. A queue
   overflow permits a complete rescan; unavailable inotify retains the bounded
   polling fallback. An H700 name match is accepted only when its complete
   input ID and event/key/absolute/force-feedback bitmaps match the generated
   fixed-device contract; the retained legacy mapping remains name-based. The
   launcher also installs a `/dev` watch before probing the one fixed `fb0`
   node, accepts only its create/move events and uses the prior 1 ms polling
   path only when inotify is unavailable. Queue overflow permits one exact
   reprobe. Geometry, stride, format and mapping are still validated before
   use. Only
   after input is open does it paint interactive rows, execute the framebuffer
   barrier and publish first-frame readiness. From that marker,
   every zero-time input poll and complete drain may advance at most one deferred
   profiling, logging, checkpoint, power, storage or Favorites task; input,
   reconnect and exit work always interrupt that sequence. Its cached catalogue
   does not require a boot-time ROM scan. List viewports use fixed nine-row
   pages: movement within a page redraws only the old and new rows plus status,
   while crossing a page boundary redraws the bounded content region. The
   persisted selection deterministically restores its containing page. After
   startup is complete, the one-shot storage FIFO consumes at most one read
   attempt per post-input background slot. Power uevents consume at most eight
   read attempts per slot and coalesce matching records into one sysfs snapshot
   and at most one battery render; any unread tail yields to another complete
   input sample. Generated catalogue access is isolated behind fixed-index
   accessors. The generator rejects duplicate canonical game or media paths and
   emits one game-path order for logarithmic Favorites lookup. Favorites load
   publishes a fixed catalogue-ordered `u16` member index in one bounded bitmap
   pass, independent of file order; browsing and saving then touch only the
   requested ordinal or the actual member count, while the persistent file
   remains exact-path based and reorder-compatible. The generated catalogue
   stores exact UTF-8 strings once in an immutable NUL-terminated pool and
   represents every logical record with naturally aligned `u32` pool offsets,
   `u32` ranges and `u8` identities. Accessors return stable pointers directly
   into that pool, so rendering and handoff do no runtime decoding or path
   reconstruction and the launcher carries no catalogue pointer-relocation
   table.
4. **Stock-root preparation:** the selected initramfs uses its immutable
   `bird-release-loader.sh`, not the mutable top-level compatibility hook. The
   loader requires the exact `bird_release` selector, validates the complete
   release and its manifest-listed versioned `post-flash.sh`, then sources that
   hook. The hook mounts p6, revalidates the release runtime, binds its
   `mount-storage.sh` and `bird/` tree over the fixed targets and exposes
   the pinned `SYSTEM` image for the ROCKNIX handoff. Verification failure
   records a diagnostic and stops. There is no boot-attempt journal or
   alternate boot selector. The selected mount helper publishes the
   fixed ROM/BIOS view. The replacement launcher now executes from the selected
   immutable `/flash/bird` tree and is neither copied nor rewritten on p6.
   Remaining compatibility files copied into the writable storage image have
   their exact modes repaired by the pinned BusyBox in the already-mounted
   SYSTEM tree; the smaller initramfs BusyBox intentionally has no `chmod`
   applet. Init checks the selected mount helper's result explicitly. A failed
   storage transaction leaves the interactive early launcher in control and
   records `mount-storage-latest.log` on p6 instead of continuing into a
   partially configured stock frontend.

   ROCKNIX's generic MMC rule restarts `rocknix-automount.service` when
   udev announces an unmounted filesystem such as p5. Because essway
   requires that unit, a late event could stop the supervisor mid-handoff.
   For the fixed storage view the mount helper stages a comment-only
   `/run/udev/rules.d/99-automount.rules` before switching root. This
   shadows the vendor rule for one boot. An existing runtime rule, user
   rule, storage service or service drop-in keeps its own behavior.
   `fixed-storage.sh` still validates and repairs the ROM and media mounts.
5. **Persistent launcher ownership:** after `prepare_sysroot` establishes the
   final tree, init signals the early launcher. The launcher retains exact
   storage and configuration descriptors and acknowledges them before special
   mounts move. The same process remains the input owner across `switch_root`.
6. **Final-root supervision:** systemd starts the stable birdOS supervisor at
   the graphical boundary. It adopts the early launcher through the PID waiter
   or starts a replacement directly from `/flash/bird/bird-launcher` when
   adoption is unavailable. Launcher health races
   first-frame readiness against child exit and uses bounded local recovery for
   recoverable startup failures. A usable early launcher may complete an
   authoritative content, shutdown or PortMaster handoff before
   the supervisor exists. The supervisor recognizes a completed early boot
   from the interactive marker and exact action record. Handoff dispatch
   validates the single-line action and consumes it before starting content.
7. **Application contract:** retained ROCKNIX setup continues asynchronously.
   Its final export publishes a revisioned ready marker only after every
   required profile and link is validated. A queued selection remains intact
   when that contract cannot be completed.

   Configured cards can run the six profile producers during service startup.
   The graphical job consumes one complete handoff or repeats the work
   synchronously. It retains audio, thread policy and final validation.
   First setup, user overrides and the serial test flag keep setup inline.
   Pulse can accept clients before WirePlumber publishes the speaker.
   Boot tries the saved volume immediately and retries only on failure
   with a two-second timeout. Retries leave mute, modules and the saved
   configuration alone.

   The independent build can publish `/run/bird/profile-contract-ready`
   when the profiles and game settings are stable. A panel game can use
   that handoff. The built-in player and reader also require the final
   display profile and export link before starting the kiosk early. The
   built-in reader needs the kiosk and input alone after that gate. It
   leaves audio and volume alone. MPV still requires the audio services.
   Uncertain profiles keep the full application gate. Split media still
   needs its selection and mount checks.

   The stock hwdb service ordering stays in place.
   A SYSTEM repacked with `SYSTEM_PREBUILT_HWDB=1` carries the compiled
   vendor database, and the helper then has no work unless another rule
   source exists. No accepted SYSTEM has it yet.
   `mount-storage.sh` stages a boot-local drop-in for `bird-hwdb.sh` unless
   a user unit or drop-in directory exists. A cache hit requires the same
   unique verified ROCKNIX-SYSTEM byte count and digest from the release
   manifest, plus matching writable rule names and contents. The
   helper checks the compressed data against an ext4 SHA-256 record, decodes
   it into tmpfs and publishes the complete database by rename. Missing,
   changed or damaged inputs run the stock compiler. A successful rebuild
   can populate the cache in the background after the application contract.
   `bird-volume.sh boot` prepares the audio sink while keeping the saved
   level, mute state and content-time jack reconciliation separate.

   In development both content owners pass their exact lease to the
   restore worker and cancel it on exit. Restore never writes settings.
   Keys and boot volume serialize with changes to the live output. Recheck
   the preference and selected sink before applying a restore. Confirm
   gain on every channel before unmuting or enabling the speaker.
   The independent standby worker also binds wake to its original
   output and [open standby record](tools/system/README.md#software-standby).
   An initially muted output stays muted.
8. **Content session:** `run-content.sh` maps the cached content identity to the
   pinned ROCKNIX provider, joins only the services needed by that selection
   and places the complete foreground tree inside one enforceable session
   boundary. Generic port preparation overlaps kiosk startup. Display
   readiness still gates PortMaster networking and provider execution.
   The exit helper checks the invocation and activity together, allows at
   least four seconds after TERM before escalation and rechecks ownership
   under the session lock. Normal return and the global exit chord both reap
   the entire boundary before the launcher resumes. The [development
   launcher](launcher/README.md#return-from-content) rebuilds the menu from
   a volatile snapshot once input has reopened. The installed reference
   below uses a previous return protocol.

   Before a content or PortMaster handoff, the installed launcher first
   commits authoritative UI state and
   may atomically publish a volatile descriptor bound to the exact visible RGB
   pixels of the measured one-page XRGB8888 framebuffer plus the displayed
   battery and Favorites state. An independent descriptor digest protects that
   snapshot from accidental corruption. The unused X byte is fingerprinted only
   for diagnostics because the measured format declares no transparency bits
   and DRM/fbdev ownership changes may normalize that non-visible byte. A
   replacement launcher preserves the frame only when input was already
   reopened and the exact format, UI state and all visible RGB pixels match; it
   then updates only the return-status region. A sealed descriptor with changed
   visible RGB still restores the exact Favorites and displayed-power snapshot
   before the normal full-render fallback. Missing, stale, dirty, corrupt,
   UI-mismatched or unsupported state takes the full-render path without trusting
   snapshot data. The descriptor lives only in `/run`, cannot authorize a
   content launch and is cleared after startup or any failed handoff.
   Returned hardware evidence on `v6.23-framebuffer-watch-84a2435` exercised
   this path: the replacement launcher started at 32033 ms, reopened H700 input
   at 32034 ms and published at 32091 ms with `render=recovery`, a restored
   snapshot, zero visible-region mismatches, stable unused X bytes and exact
   matching bound hashes.
9. **Fixed controls and power:** the separate controls and power workers own
   system volume, brightness, lid/power suspend and the low-battery LED policy.
   The kernel/PMIC owns charging state; the launcher only observes and displays
   it. The controls worker installs a persistent `/dev/input` watch before one
   bounded name scan, validates the exact H700 contract, and thereafter inspects
   only created nodes; reconnect or overflow permits one recovery scan. Its
   250 ms discovery timer exists only when inotify is unavailable. These
   responsibilities are not linked into the launcher. Before systemd starts,
   root preparation canonicalizes `system.suspendmode=off`, installs generated
   no-real-suspend and no-logind-input policy, and removes every competing
   `*.conf` drop-in before PID 1 starts. It also seeds either missing RetroArch
   configuration prerequisite individually, preventing retained
   `chksysconfig` recovery from restoring the complete stock configuration over
   Bird-owned policy. The generic H700 writers remain disabled; a fixed
   common/009 verifier runs after retained common/001 recovery and repairs mode
   or sleep-policy drift without writing on an accepted ordinary boot. This
   prevents split ownership with the H700 real-suspend
   path that the retained provider explicitly does not support. The persistent
   controls process continues to own the retained ROCKNIX resume transaction
   from the first accepted wake request until the wrapper explicitly reports
   core restoration, provider cleanup and Bird brightness restoration. During
   that interval it preserves at most one cancellable power or lid-close intent
   and never starts an overlapping helper.
   Optional networking is released only for direct PortMaster.
10. **Shutdown:** the supervisor blanks the backlight, boosts the
    CPU, runs the bounded configuration checkpoint and requests a single-force
    systemd poweroff or reboot. The previous checkpoint survives a failed
    save. A refused dispatch relights the screen and resumes the launcher.
    The developer flag `Bird/dev/ordered-shutdown` on BIRD-DATA selects the
    ordered target path. Both modes retain systemd's final filesystem
    teardown. The real p6 data mount lives at `/run/bird-data`,
    outside the `/storage` loop filesystem backed by a file on p6. A bind alias
    publishes it at `/storage/bird-data`, permitting shutdown to unmount nested
    aliases, then the loop filesystem, and finally p6 without a mount/backing-
    filesystem cycle. The next boot archives the prior shutdown trace before a
    later request can overwrite it.

Previous media, launcher and supervisor trials are preserved in the
[historical acceptance record](docs/history/ACCEPTANCE.md#deployed-stage-3a-and-stage-4-media-candidate).

## Launcher visual architecture

The active 720x480 launcher presentation is inspired by Mister Menu's ES-DE
layout, but it remains birdOS's freestanding direct-framebuffer implementation;
ES-DE is not a launcher runtime dependency. The original source artwork is the
pinned 720x480 RGB PNG
[`firmware/assets/bird-launcher-backdrop.png`](firmware/assets/bird-launcher-backdrop.png).
The build-time generator verifies that PNG's format and SHA-256, decodes it on
the host, and deterministically emits a fully composited bottom-up 24-bit BMP
plus a full native XRGB8888 verification page, a fixed-region wallpaper asset
and their digest contract. The verification page is exactly 720x480, top-down,
2,880-byte stride, page offset 0:0 and `B,G,R,X` memory order. The shipped
852,848-byte asset packs only the nine visible wallpaper regions through fixed
offsets and even-pixel row strides. The PNG is the only
editable wallpaper source in the repository; neither PNG nor BMP is shipped to
or decoded by the launcher. Runtime recovery maps those fixed native regions
and composes fixed chrome before one framebuffer
barrier.

The home view has a narrow vertical rail labelled `HOME`; its cream top bar is
otherwise reserved for the vertical battery icon and percentage. Nested Play, Systems,
Favorites and media views place their full path in the top bar as fixed
breadcrumbs while retaining the battery at the right. The content surface is
a fixed opaque burgundy panel over the backdrop. It does not use per-pixel
alpha or runtime alpha blending. The centered 400x288 content surface keeps
nine complete rows and the MiSTer reference's 1.39 panel aspect ratio. The
footer has no panel or visible diagnostic line: a fixed wallpaper strip is
restored before control-hint changes, with a 96,000-byte static inherited-frame snapshot as the only
fallback when no native base is mapped. The static backdrop and chrome may be painted
while the named evdev device is still unavailable, but all selectable menu rows
remain hidden until input has opened. Only that interactive overlay and its
framebuffer barrier can publish first-frame readiness.

## Readiness contracts

The first frame, storage anchor, application contract and content session are
different boundaries:

- **First frame ready** means the menu is visible and input works.
- **Storage ready** means the first launcher has retained the final content and
  configuration tree; it does not gate the first frame.
- **Application contract ready** means the retained ROCKNIX profiles and links
  required to launch content have all been validated for the expected contract
  revision.
- **Profile contract ready** (source only) means the profiles and settings a
  direct RetroArch game reads are final. It says nothing about audio routing,
  the compositor or the application contract.
- **Content session active** means one selected provider owns its supervised
  process boundary. It must become empty before birdOS resumes the menu.

No later marker may be inferred from an earlier one.

The final-root recovery payload always carries
`/flash/bird/launcher-base.xrgb`, the exact 852,848-byte fixed-region XRGB asset
generated from the pinned source. Until inherited U-Boot frame reuse is proven
on the RG34XX-SP, the early initramfs carries the same native asset at
`/opt/bird/launcher-base.xrgb`; its compressed-overlay ceiling is therefore
786,432 bytes. `BIRD_REUSE_UBOOT_FRAME=1` is accepted only with an external
hardware-verified contract byte-identical to the generated build contract. In
that verified mode the early payload omits the duplicate XRGB page and returns
to the retained 262,144-byte compressed-overlay ceiling. The final-root asset
remains present in either mode for recovery after content. No mode introduces
a runtime PNG or BMP decoder.
The builder allows 610,000 release / 670,000 profile bytes for the final
launcher and 620,000 / 680,000 for the early launcher. The optional cartridge
shelf has 16,000 extra bytes. Other limits are 786,432
compressed early-overlay bytes with the native fallback or 262,144 bytes with
verified U-Boot reuse, 2,100,000 physical framebuffer bytes for a cold Phase 5A
base-plus-menu render, 500,000 bytes for a verified inherited-base menu overlay
and one page written with no readback for a rebuilt application return.
The installed matched return allowed 65,536 bytes written after two full
page reads across launch and return. The generated boot contract
separately records 345,600 logical pixels, 1,036,800 visible bytes, one
framebuffer page and 1,382,400 physical XRGB bytes.
The current generated catalogue additionally enforces host-test ceilings of
460,000 immutable string-pool bytes, 56 KiB of fixed-width logical records and
16 KiB for the path-order index. Exact binary and section sizes remain reported
benchmark outputs rather than brittle equality contracts.

## Failure and host-repair semantics

The active boot contract has one selected release. The release loader and
post-flash hook still verify the manifest, completion marker and every exposed
runtime byte. On failure they persist `bird-loader-failure.txt`, leave the
selector unchanged and stop. They never increment a retry counter, reboot, or
select another kernel or UI. Final-root launcher startup and unexpected-exit
failures likewise log once and stop; systemd does not restart that supervisor.

- No `KERNEL.fallback`, fallback extlinux selector, root fallback DTB, alternate
  UI, or release-scoped boot-attempt journal is installed.
- A kernel, initramfs, verification, or launcher failure returns the card to the
  host for evidence collection and a verified repair or redeployment.
- B navigates back inside nested launcher views. On the main page it returns
  the selection to `PLAY` with an ordinary dirty-row update and is intentionally
  absent from the footer legend. It does **not** retire the early owner, open a
  stock ROCKNIX frontend, count as a runtime failure or select the boot
  target.

## Acceptance boundary

The accepted v6.23 baseline includes early menu/input, asynchronous fixed storage,
cached games and media, Favorites, exact-page return, supported game/media
dispatch, system volume and brightness, charging display, suspend/wake,
global foreground exit and shutdown. It also includes the canonical
`/run/bird`, `/storage/roms`, `/storage/media` and Bird-owned persistence
namespace with direct fixed provider dispatch. The v6.23 hardening pass adds deployment,
fallback, readiness, supervision and persistence correctness around those
behaviors. The physical gate also accepts movie resume, internal-speaker audio,
ROCKNIX volume/brightness notifications, Y-button Favorites, native Menu+Start
for RetroArch and PPSSPP alongside Bird's Select+Start global exit, native and
translated Ports, fMSX, standalone PSP, OpenBOR, N64 audio and DraStic's
non-striped desktop-OpenGL presentation. Brightness exposes stable 5, 3 and 1
percent low ticks. Cold boot stores the rounded 10-percent starting level before
unblanking without a timed strike; suspend/resume still strikes the panel at its
measured 10-percent threshold for 50 ms and restores the exact saved dim value.

The content boundary reconciles audio state without blocking provider launch:
it reads the exact H616 CARD headphone jack and changes the independent MIXER
speaker switch only when the live route disagrees. The RG34XX-SP physical gate
accepts headphone-only output from that correction. Crack/pop transients at
codec activation remain deferred work. An explicit muted PipeWire
prewake was tested, reported success, produced no audible improvement and is
not part of the active path.

Kernel trimming, U-Boot timing, earlier LED/display assertion, emulator and
PortMaster performance, remaining provider cold-load work, final boot effects
and the hermetic-image/fallback-only legacy boundary remain roadmap work. Their
absence is not evidence that the active stock-root path is incomplete.

See [storage, provider and build trials](docs/history/ACCEPTANCE.md#acceptance-boundary)
for the original test series. The [current workflow](DEV_WORKFLOW.md)
defines deployment requirements.

Earlier [v6.23 gate results](docs/history/ACCEPTANCE.md#accepted-v623-evidence)
predate the accepted release identified at the top of this file.

## Historical material

The rest of the repository records many deliberately superseded experiments.
Start at [`docs/history/README.md`](docs/history/README.md) before using them.
Historical files may document a result accurately for their own stage while no
longer describing the active runtime. When history and this document disagree
about what currently builds or boots, this document and the canonical build
graph win.
