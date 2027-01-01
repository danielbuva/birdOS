# Active birdOS path

This document records the launcher, readiness and runtime contracts that
every birdOS build keeps. The independent build recipes are in
[tools/system](tools/system/README.md). [Device contracts](devices/README.md)
specialize the launcher, early image, input, game presentation and apps at
build time. The [RG34XX-SP profile](DEVICE_PROFILE.md) is the base.
The RG35XX SP has its own panel, narrower layout, memory contract and pad.
Use [regression baselines](REGRESSION_BASELINES.md) for accepted behavior.
Namespace v1 is active and the runtime uses `/run/bird`, `/storage/roms`, `/storage/media` and
`/storage/bird-data/Bird`. Seatd stays warm, because starting it on demand
moved work into content launch. udevd runs only around device events.

| Responsibility | Source |
| --- | --- |
| Early initramfs launcher overlay | [`kernel/rocknix/build-stock-root-early-initramfs.sh`](kernel/rocknix/build-stock-root-early-initramfs.sh) |
| PID 1, service table and shutdown | [`tools/system/bird-init.c`](tools/system/bird-init.c) and [`bird-init.h`](tools/system/bird-init.h) |
| Built-in device records and hotplug | [`tools/system/bird-dev.c`](tools/system/bird-dev.c) |
| Final-root runtime scripts | [`kernel/rocknix/stock-root/`](kernel/rocknix/stock-root/) |
| Launcher | [`launcher/bird-launcher.c`](launcher/bird-launcher.c) and its generated catalog |
| Launcher visual source | [`firmware/assets/bird-launcher-backdrop.png`](firmware/assets/bird-launcher-backdrop.png) and [`firmware/generate-launcher-bootlogo.py`](firmware/generate-launcher-bootlogo.py) |
| Release-tree checks | [`kernel/rocknix/release_verify.py`](kernel/rocknix/release_verify.py) |
| Hardware and product policy | [`DEVICE_PROFILE.md`](DEVICE_PROFILE.md) |
| Fixed machine-readable hardware contract | [`bird-device-contract.tsv`](bird-device-contract.tsv), compiled through its generated launcher header |

[bird-init](docs/SUPERVISOR.md) is PID 1 in every build. Service names keep
their old spelling (`essway` is the menu supervisor). `systemctl` and
`systemd-run` are bird-init answering the few calls our scripts make.
Nothing reads systemd unit files, nor user units in
`/storage/.config/system.d`.

## Boot and runtime sequence

1. **Bootloader:** extlinux selects the active release's versioned kernel
   and DTB plus its `bird-initramfs.cpio.gz`, and identifies that
   release with the `bird_release` command-line parameter. The
   entry maps fbcon away from the fixed panel and disables the VT
   cursor without enabling the serial console, so compositor teardown
   cannot clear the launcher-owned framebuffer or expose a console cursor before
   the replacement launcher takes ownership.
2. **Early entry** uses a small native `/init` to start the launcher and
   hand over the second archive. The [shell continuation](docs/NATIVE_EARLY_INIT.md)
   is the interim default. Native continuation and kernel ordering remain
   paired experiments. Both must honor refusal, update, repair and shutdown.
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
   reconnect and exit work always interrupt that sequence. Its cached catalog
   does not require a boot-time ROM scan. List viewports use fixed nine-row
   pages: movement within a page redraws only the old and new rows plus status,
   while crossing a page boundary redraws the bounded content region. The
   persisted selection deterministically restores its containing page. After
   startup is complete, the one-shot storage FIFO consumes at most one read
   attempt per post-input background slot. Power uevents consume at most eight
   read attempts per slot and coalesce matching records into one sysfs snapshot
   and at most one battery render; any unread tail yields to another complete
   input sample. Generated catalog access is isolated behind fixed-index
   accessors. The generator rejects duplicate canonical game or media paths and
   emits one game-path order for logarithmic Favorites lookup. Favorites load
   publishes a fixed catalog-ordered `u16` member index in one bounded bitmap
   pass, independent of file order; browsing and saving then touch only the
   requested ordinal or the actual member count, while the persistent file
   remains exact-path based and reorder-compatible. The generated catalog
   stores exact UTF-8 strings once in an immutable NUL-terminated pool and
   represents every logical record with naturally aligned `u32` pool offsets,
   `u32` ranges and `u8` identities. Accessors return stable pointers directly
   into that pool, so rendering and handoff do no runtime decoding or path
   reconstruction and the launcher carries no catalog pointer-relocation
   table.
4. **Stock-root preparation:** the selected initramfs uses its immutable
   `bird-release-loader.sh`, not the mutable top-level compatibility hook. The
   loader requires the exact `bird_release` selector, validates the complete
   release and its manifest-listed versioned `post-flash.sh`, then sources that
   hook. The hook mounts the data partition, revalidates the release runtime, binds its
   `mount-storage.sh` and `bird/` tree over the fixed targets and exposes
   the pinned `SYSTEM` image for the handoff to PID 1. Verification failure
   records a diagnostic and stops. There is no boot-attempt journal or
   alternate boot selector. The selected mount helper publishes the
   fixed ROM/BIOS view. The replacement launcher now executes from the selected
   immutable `/flash/bird` tree and is neither copied nor rewritten there.
   The mount helper only mounts: the STORAGE image, the data partition's final
   place and the library binds. It reads no settings and nothing in the
   release's `bird/` folder. The fixed settings on `/storage` are compared by
   [bird-ready](tools/system/bird-ready.c) behind the menu, and repaired by
   `bird-storage-policy.sh` when one differs. Init checks the selected mount helper's result explicitly. A failed
   storage transaction leaves the interactive early launcher in control and
   records `mount-storage-latest.log` on it instead of continuing into a
   partially configured system.

   `fixed-storage.sh` still validates and repairs the ROM and media mounts.
5. **Persistent launcher ownership:** once `mount_storage` has the complete
   tree at `/storage`, init signals the early launcher. The launcher retains exact
   storage and configuration descriptors and acknowledges them beside init's next
   steps, before `prepare_sysroot` moves the mount below the final root. The same process remains the input owner across `switch_root`.
6. **Final-root supervision:** bird-init mounts `/tmp` and `/var`, writes the
   built-in devices' recorded udev records and starts the menu supervisor as
   soon as storage and seatd are up. It adopts the early launcher through the PID waiter
   or starts a replacement directly from `/flash/bird/bird-launcher` when
   adoption is unavailable. Launcher health races
   first-frame readiness against child exit and uses bounded local recovery for
   recoverable startup failures. A usable early launcher may complete an
   authoritative content, shutdown or PortMaster handoff before
   the supervisor exists. The supervisor recognizes a completed early boot
   from the interactive marker and exact action record. Handoff dispatch
   validates the single-line action and consumes it before starting content.
7. **Application contract:** profile and audio setup continues asynchronously.
   Its final export publishes a revisioned ready marker only after every
   required profile and link is validated. A queued selection remains intact
   when that contract cannot be completed.

   `rocknix-autostart` runs `bird-ready start` (`tools/system/bird-ready.c`).
   On a card in its normal state it only compares files and sets fixed
   controls, and publishes the profile contract half way. At any difference it
   runs `bird-autostart`: `--prepare` for the six profile producers, then the
   rest, or everything again when that handoff is not complete.
   `rocknix-automount` runs `bird-ready storage`, which checks the two folders
   the early start mounted and leaves any difference to `fixed-storage.sh`.
   One audio process ([AUDIO_SESSION](docs/AUDIO_SESSION.md)) sets the
   saved volume on each route as its card appears, and its Pulse socket,
   its readiness, appears after the speaker exists.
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

   After the contract, bird-init compiles user hardware rules only if a
   nonempty file exists in `/storage/.config/hwdb.d`. Otherwise the image's
   prebuilt database is used. Then udevd starts, replays the remaining
   devices and stops after 30 quiet seconds. D-Bus, Bluetooth and the network
   stack start only on request.
   When the scripts run (first start, repair), `bird-volume.sh boot` prepares
   the audio sink while keeping the saved level, mute state and content-time
   jack reconciliation separate. The quick start leaves that to the audio
   session.

   In development both content owners pass their exact lease to the
   restore worker and cancel it on exit. Restore never writes settings.
   `bird-gain restore` looks first: level, mute, jack and speaker as they
   should be end it there. Only a difference, or what can't be read, starts
   `bird-volume.sh`, which looks again by itself.
   Keys and boot volume serialize with changes to the live output. Recheck
   the preference and selected sink before applying a restore. Confirm
   gain on every channel before unmuting or enabling the speaker.
   The independent standby worker also binds wake to its original
   output and [open standby record](tools/system/README.md#software-standby).
   An initially muted output stays muted.
8. **Content session:** `run-content.sh` maps the cached content identity to the
   provider, joins only the services needed by that selection
   and places the complete foreground tree inside one enforceable session
   boundary. Generic port preparation overlaps kiosk startup. Display
   readiness still gates PortMaster networking and provider execution.
   PortMaster and its network then start together.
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
   system volume, brightness, lid/power suspend and the green or red power light.
   The kernel/PMIC owns charging state; the launcher only observes and displays
   it. The launcher alone [dims an idle menu](docs/IDLE_POWER.md#menu-dimming);
   every other brightness writer first takes its RAM record. The controls worker installs a persistent `/dev/input` watch before one
   bounded name scan, validates the exact H700 contract, and thereafter inspects
   only created nodes; reconnect or overflow permits one recovery scan. Its
   250 ms discovery timer exists only when inotify is unavailable. These
   responsibilities are not linked into the launcher. Before PID 1 starts,
   root preparation canonicalizes `system.suspendmode=off`, installs generated
   no-real-suspend and no-logind-input policy, and removes every competing
   `*.conf` drop-in. It also seeds either missing RetroArch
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
    CPU, runs the bounded configuration checkpoint and asks bird-init for a
    forced poweroff or reboot. The previous checkpoint survives a failed
    save. A refused dispatch relights the screen and resumes the launcher.
    The developer flag `Bird/dev/ordered-shutdown` on BIRD-DATA stops every
    service in reverse order first. Both modes end with the same
    [final stage](docs/SUPERVISOR.md#installed-test-build-on-c): TERM, up to
    21 s for programs to exit, KILL, sync and unmount. The real data mount lives at `/run/bird-data`,
    outside the `/storage` loop filesystem backed by a file on that partition. A bind alias
    publishes it at `/storage/bird-data`, permitting shutdown to unmount nested
    aliases, then the loop filesystem, and finally remount the data partition,
    which holds the running SYSTEM image, read-only. The next boot archives the prior shutdown trace before a
    later request can overwrite it.

Previous media, launcher and supervisor trials are preserved in the
historical acceptance record (`git show b9ba081:docs/history/ACCEPTANCE.md`).

## Launcher visual architecture

The RG34XX-SP 720x480 launcher presentation is inspired by Mister Menu's ES-DE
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

The home view has a narrow vertical rail labeled `HOME`; its cream top bar is
otherwise reserved for the vertical battery icon and percentage. Nested Play, Systems,
Favorites and media views place their path in the top bar as fixed
breadcrumbs, without its first names when it would not fit, while retaining the battery at the right. The content surface is
a fixed opaque burgundy panel over the backdrop. It does not use per-pixel
alpha or runtime alpha blending. The centered 400x288 content surface keeps
nine complete rows and the MiSTer reference's 1.39 panel aspect ratio. The
footer has no panel or visible diagnostic line: a fixed wallpaper strip is
restored before control-hint changes. It comes from the native base during
startup, then from a static copy of the two strips that change. An inherited
frame fills that copy when no native base is mapped. The static backdrop and chrome may be painted
while the named evdev device is still unavailable, but all selectable menu rows
remain hidden until input has opened. Only that interactive overlay and its
framebuffer barrier can publish first-frame readiness.

## Readiness contracts

The first frame, storage anchor, application contract and content session are
different boundaries:

- **First frame ready** means the menu is visible and input works.
- **Storage ready** means the first launcher has retained the final content and
  configuration tree; it does not gate the first frame.
- **Application contract ready** means the profiles and links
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
The builder allows 646,000 release / 678,000 profile bytes for the final
launcher and 644,000 / 688,000 for the early launcher. The early launcher is read
before the first picture and stays the menu until the first game, so it can't drop
features; instead code that runs rarely is marked `minsize` (and `noinline`, so it
isn't folded into a fast caller). Mark new setup, storage and settings code the same
way; drawing and navigation stay at `-O2`. The optional cartridge
shelf has 16,000 extra bytes. Other limits are 786,432
compressed early-overlay bytes with the native fallback or 262,144 bytes with
verified U-Boot reuse, 2,100,000 physical framebuffer bytes for a cold Phase 5A
base-plus-menu render, 500,000 bytes for a verified inherited-base menu overlay
and one page written with no readback for a rebuilt application return.
The installed matched return allowed 65,536 bytes written after two full
page reads across launch and return. The generated boot contract
separately records 345,600 logical pixels, 1,036,800 visible bytes, one
framebuffer page and 1,382,400 physical XRGB bytes.
The current generated catalog additionally enforces host-test ceilings of
460,000 immutable string-pool bytes, 56 KiB of fixed-width logical records and
16 KiB for the path-order index. Exact binary and section sizes remain reported
benchmark outputs rather than brittle equality contracts.

## Ports that do not run

Added on 2026-12-23, in build 20 and later. After a port returns, `port_notice` in
`supervisor.sh` compares two uptimes. Only a port that closed within 10 s, or within
60 s when its script fetches a runtime, starts `bird-port-notice.py`. It reads the
port's own `port.json` and either exits quietly or shows one screen until A or B:

- the port's instructions (`inst`), when it is not ready to run (`rtr` false). On
  2026-12-22 all 807 such ports of PortMaster's 1,553 had that text, at most 1,133
  characters. Without a text it says so in general;
- the runtime's name, when the script fetches it itself and it is not in
  `PortMaster/libs`. Wi-Fi is off during a port, so that download cannot work.

Leaving with Select + Start, or a session ended by a shutdown, shows nothing. A port
without `port.json` shows nothing either.

`prepare-ports.sh` leaves word in `/run/bird/port-notice` for the same screen. A plain
`ROMS/Ports/PortMaster` without birdOS's mark is renamed to `PortMaster-old` once our
copy is complete beside it. Nothing is deleted. Its downloaded runtimes
(`libs/*.squashfs`) move to the new folder, because ports look only there. Its settings
and themes stay in the old one. None of the 1,593 start scripts read on 2026-12-22
keeps a save inside that folder. A link, a mount or a mark that no birdOS build writes
is left alone, and the screen says so. A new copy is synced to the card before it is
renamed into place, so a power cut leaves no half copy under that name. A folder marked by another birdOS build is used
as it is: PortMaster updates itself there, and a build is no reason to replace it.

## Failure and host-repair semantics

The active boot contract has one selected release. The release loader and
post-flash hook still verify the manifest, completion marker and every exposed
runtime byte. On failure they persist `bird-loader-failure.txt`, leave the
selector unchanged and stop. They never increment a retry counter, reboot, or
select another kernel or UI.

A menu that crashes, or draws no first frame, is started again by the supervisor.
The third crash in a row, without a minute of use or a normal choice between them, shows "THE MENU KEEPS STOPPING"
for up to 60 s with the L2 and R2 way to repair, then switches off. A menu ended
on purpose (hangup, interrupt or terminate) still stops the supervisor, and
bird-init does not restart that supervisor. A normal start runs none of this.
[check-menu-crash-guest.sh](tools/cloud/check-menu-crash-guest.sh) runs all cases
under the real bird-init, with stand-ins for the menu, game and message screen.
A menu that is [not ours](docs/FRONTENDS.md#adding-one) gets one crash, then ours starts.

- No `KERNEL.fallback`, fallback extlinux selector, root fallback DTB, alternate
  UI, or release-scoped boot-attempt journal is installed.
- A kernel, initramfs or verification failure returns the card to the
  host for evidence collection and a verified repair or redeployment.
- B navigates back inside nested launcher views. On the main page it returns
  the selection to `PLAY` with an ordinary dirty-row update and is intentionally
  absent from the footer legend. It does **not** retire the early owner, open
  another frontend, count as a runtime failure or select the boot
  target.
