# Component sets v1

The configurator already owns the option IDs, shared dependencies and
SquashFS pack format. The previous full SYSTEM intentionally carried
the optional binaries so that existing absolute paths worked. An
offline component set now records exactly which payloads belong to
one release, separate from saves, settings and user-installed ports.

Use the existing pinned hermetic SYSTEM builder with unsquashfs.
Run from the repository root with the manifest and packs from a
trusted local build. The generated directory must be new.

```sh
python3 kernel/rocknix/provision/components.py "$PACKS" "$NEW" \
  v6.23-stage12-tier1 sys-gb music portmaster
```

The result is components.json plus packs/ containing only the required
.birdpack files. Combine with the corresponding ROCKNIX-SYSTEM before
signing the offline update. The build manifest is an input from the
trusted pack builder. A hash supplied by an untrusted download cannot
authenticate itself. Check the signed inventory before using the result.
Freeze the same catalog revision on both ends when changing the option
graph. Never recycle an option or pack ID for a different function.

The resolver closes requirements, deduplicates shared providers,
requires Wi-Fi for PortMaster, refuses unsupported options (including
the untested Bluetooth and HDMI variants), rejects missing, truncated
or altered inputs, cross-release packs and conflicting file owners.
Identical shared files are allowed. A change of selection produces a
new immutable set and release ID. Activate the complete set together
and keep old packs through explicit acceptance. Removal retires only
old release inventory. Preserve user config, game files, downloaded
ports and saves even when no installed provider can open them.

## Saved plans and updates

The configurator generates two different documents. Keep the older
`bird-config.json` for the release chooser, shelves and add-ons. The
separate `bird-selection.json` is a small, **untrusted request**, not a
signature or proof that an installation is available. For example:

```json
{"schema":"bird-selection-v1","profile":"packs","options":["movies","music","sys-gb","sys-gbc"],"languages":"all"}
```

The catalog generator derives the 25 selectable split routes and the
52 interface tags from the existing graph and source recipe. The build
and update tools reject extra fields, unknown IDs and noncanonical lists.
Both sides use `configurator/selection-vectors.json`. Check with:

```sh
tools/system/build.sh check-selection bird-selection.json
# To assemble from an existing trusted, release-matched pack set:
python3 kernel/rocknix/provision/components.py "$PACKS" "$NEW" "$RELEASE" \
  --selection bird-selection.json
```

The example has four routes but only two packs (Gambatte and MPV).
Reconfigure by saving another plan. Removing just GB or Music must
remove that route even if GBC or Movies keeps the binary. An empty list
means no split providers. The build verifies the copied pack hashes and
headers before publishing a new directory. For a split core it also
requires exactly the canonical executable and matching metadata. It
reads both back against the inventory, refusing extra files such as a
basename-only `core_info.cache`. Generate the release-specific runner
from those same bytes. Never edit an active runtime in place.

For a signed layout-A lab transition pass the same `--selection PATH` to
`delivery.py pack` and `receive` and to `offline.py verify`, `plan` and
`install` (see [offline procedure](OFFLINE_UPDATE.md)). A plan restricts
the exact signed options, provider inventory and known split SYSTEM.
The legacy unscoped route still works. Neither a browser hash nor a file
name replaces TUF, the signed transition, independent loader choice or
verified base. No runtime planner, account, or per-boot dependency scan.

`native`, `full` and `multilib` are **fixed source build profiles**, not
names for the legacy full SYSTEM. They require empty options and either
`all` or sorted unique UI tags including `en`. The split profile requires
`all` because it has no selectable reader or PSP catalogs. Do not infer
a fixed profile or language set from a release ID: the installed verifier
refuses those requests until a trusted, matching SYSTEM binding exists.
The source rehearsal, reference layout A and any future release policy remain
separate trust domains. The source update driver keeps its own split
SYSTEM pin through ZIP packing, extraction, plan checks, installation
and repair. Neither verifier accepts the other's signed transition,
even with the same test key. No CLI can supply a replacement pin.
These tests do not authorize redistribution.

**Measured native source only.** The optional
[`native-update-test PLAN`](../tools/system/README.md) requires a trusted
local producer and the independent chooser plan. Before admitting a new
private contract it reads back the SquashFS: the complete expected core
and info inventory, AArch64 load segments and libretro exports, provider
executability, defaults link and fallback, language menus, regional INIs,
hidden catalogs and saved Vietnamese alias. It checks projected hashes
against the builder manifest and separately checks 128 provider inputs
at their original build paths, including the 35 core pairs, wrappers and
the unpruned PSP resource set. Unchosen INIs must not be in the image.
The project catalog, provider map, source locks, language rules, plan,
exact SYSTEM, independently rebuilt native runner and release identity
are bound into the same signed source
transition, under the usual kernel, DTB, layout and state checks.
A changed graph requires remeasurement, even if only catalog text changed.

This is **local laboratory trust**, not a certificate supplied by a ZIP.
The authorizing lab must trust the producer, compiler, sidecars and input
volume; the same authority cannot independently vouch for its own build
pipeline. Byte and ABI checks do not prove that every game, application
or language works. Use the guest checks separately. A complete native
source build still needs qualification. No full or multilib assertion,
new split choice, on-device database, boot work or production pin is added.

**Cloud integration check (2b2e830).** Chromium exported GB + GBC,
GBC only, neither, then both. The [source-built Gambatte pack](../configurator/README.md)
went through the component assembler, ephemeral OS signing, loopback
HTTPS or browser ZIP import, and read-only planning. Each set installed,
reverted, reinstalled and retired the previous set. A different plan was
rejected before staging. After retirement the signed receipt recovered a
damaged pack and missing selector. The save and customized 256 MiB ext4
image stayed byte-identical. The kernel, DTB and SYSTEM identities were
synthetic. No boot, gameplay or public trust claim.

### Review release inputs before composing

The fixed builds keep every core so their existing paths work. To inspect
the smaller set requested by a source plan without building or installing it:

```sh
tools/system/build.sh release-inputs bird-selection.json
tools/system/build.sh release-inputs bird-selection.json --check-inputs "$CACHE"
# Optional: cross-check a trusted, local select-packs result on Linux.
tools/system/build.sh release-inputs bird-selection.json --stage "$SELECTED" --release "$RELEASE"
```

The first command emits the exact request, separate routes and shared build
owners, expected binary interfaces, resources, optional outputs and fallback
catalogs. The graph digest identifies these input facts, not trust or build
provenance. `--check-inputs` hashes **top-level locks only**. It accepts
multiple caches by repeating the flag, never downloads replacements and
exits nonzero on missing or different bytes. Keep the separate Buildroot,
provider-extension, port-library, license and rights checks. The fixed
profiles still build all 35 cores. The current `system-packs` path also
builds everything before splitting; the smaller projection is not an
instruction to skip dependencies. An empty core request means skip that
step, **not** invoke `cores` with no arguments (which builds all).

For split plans, `--stage` takes the parent with `route.sh` and
`selection/`, not a signed ZIP or a mounted card. It needs `unsquashfs`
and a GNU `nm` capable of reading AArch64. It checks the actual staged
script against the selected pack hashes, exact provider and metadata
leaves, executable ELF segments and required core exports. It does not
run those binaries or prove loader closure, API behavior, compatibility
or publisher identity. Recompose a fresh stage after runner changes.

Owner files are not release inputs. For example, the current fMSX runner
requires all six BIOS files, including `KANJI.ROM`, even though the option's
catalog list is empty. Upstream model-specific requirements are separate.
The projection neither reads owner settings nor merges saved progress.

## Runtime boundary

An empty selection still needs the verified kernel, panel and input
drivers, storage checks, power and suspend policy, launcher, supervisor,
indexer and its Python interpreter, recovery controls and update verifier.
The catalog base estimate is 717,418,998 unpacked bytes. It excludes
Python that today's indexer and maintenance tools still use. Keep that
dependency in base until removed or split. Never strip an eligible base
by simply subtracting every pack manifest.

Use a generated map for direct lookup after the application contract.
On first request check the exact release, verify the requested image
and mount read-only for the provider. Keep ports under bird-kiosk.
Wi-Fi must be available before a PortMaster network session. HDMI
requires a compatible boot set. A pack copied onto DATA alone cannot
enable it. No pack enumeration, mount, or network work belongs on the
menu path.

The matched A/B/C timing images still run the full pruned SYSTEM.
The separate split experiment below removes cores and MPV. Standalone
providers, shared ELF and firmware dependencies, radio startup and
a measured minimal SYSTEM remain open. Validate the largest selection
and physical first-use and repeat timings before accepting a split base.

## Local split experiment

In the pinned hermetic Linux builder use the checked-out source tree
read-only at /repo, the verified Tier 1 SYSTEM at /SYSTEM, and a private
writable output at /out. Use the same new release ID for the compatibility
build and the pack build. The latter is a derivative with its own SYSTEM
digest and inventory. No change to the canonical SYSTEM pin is permitted.

```sh
python3 -B /repo/kernel/rocknix/provision/split.py /SYSTEM /out/set \
  v6.23-packs1 sys-gb music
```

For layout A pass the resulting set directory to image.py with
--providers, keeping the original verified SYSTEM as its positional
source. The selection can be empty. Only supported RetroArch and MPV
options are accepted. In this trial other provider requests fail before
service startup. No network or port support is claimed. The main
development payload has no new launch checks.

The split builder verifies the input, gathers the requested packs from
it, and compares each selected provider leaf to the original. The new
SYSTEM replaces 35 core binaries, their 35 information files and the MPV
executable with fixed links into /run/bird/packs. The existing core
overlay and full ROCKNIX wrapper use those paths **only in the absence
of a shadowing upper**. Shared defaults
remain installed. The provider password default is disabled. The builder
checks every changed inventory entry and compares a full extraction
after compression. Two builds produced the same 372,379,648-byte SYSTEM
(b2590024), down from 414,867,456 bytes. The Tier 1 kernel has built-in
LZ4 SquashFS support.

Only the derived runner receives a generated folder and core dispatch
table. It checks the requested option after application readiness, hashes
its pack once before read-only mounting, checks the embedded release
and ID, then reuses that mount until reboot. A missing provider returns
a failed request without starting the emulator. A separate user-facing
missing-provider message remains open. Never retire a mounted release
before reboot into the new one.

**Effective provider is a separate gate.** Earlier runners validated the
immutable links in `/usr/lib/libretro` but opened `/tmp/cores`. The latter
can retain an overriding executable, metadata or basename-only cache under
`/storage/cores`. Managed launches now pass the verified directory directly
to birdArch and both shell routes, including re-entry. The two SHA-256
fields in pack.tsv identify the [save owner](DATA_V1.md#managed-core-ownership).
Keep the exact matching .info beside each binary and preserve user overrides
separately. The assembly check cannot prove which files the frontend consumes.
Require [foreground replay](BOOT_TO_GAME_HANDOFF.md#managed-provider-replay)
on each new runner and SYSTEM pair. No pack format change is needed.

Two unpersonalized 8 GiB images passed readback. In an offline directory
fixture, a signed update switched from the complete lab2 SYSTEM to
Game Boy and Music, then to Game Boy Advance and Movies. Both updates
resumed after interruption at runtime staging and retired the old sets
after acceptance. The save fixture and full STORAGE digest survived.
The host mount double checked selection, shared cores, one mount across
repeated use, bad checksums and stale headers.

On the physical A spare, a signed full-to-packs1 update booted with
neither pack mounted. The core link resolved through the existing
overlay after first launch. Gambatte mounted read-only with nodev and
nosuid. The core digest matched the original, the pre-update state
loaded, and the next launch reused the same mount. Observed first
framebuffer log and exit-to-menu times were 2608/583 ms on first use
and 1537/538 ms on reuse. These are single probes with different cache
states. A seven-second silent WAV selected through Listen mounted MPV
separately, reached player IPC, exited with status 0 and returned to
the same entry. The test file was removed and the catalog regenerated.
No audible output, battery or video timing claim follows from this test.
Standalone, wireless and firmware separation remain open.

## Load map

Every process, library and data folder of SYSTEM: who starts or opens it, when, and
a first verdict. It is the input to roadmap phase 5. The verdicts are proposals. None
of them has changed the recipe or a default.

| Verdict | Meaning |
| --- | --- |
| ours | Already birdOS's own code |
| own | Replace with our own code, or fold into a program we already run |
| keep | Upstream code that earns its place, with the reason |
| part | Not everyone needs it: an optional part in the configurator |
| remove | Nothing in birdOS needs it, or one named change ends the need |

**State: source and host.** The package list is resolved from the pinned Buildroot with
our patch. Who loads what is read from the recipe, our scripts and the upstream sources.
The files of a real start on C ([boot order](../tools/system/system-boot-order.txt)) all
have a row. No built SYSTEM was at hand, so sizes marked ≈ come from the same projects
in Ubuntu 24.04 for ARM or from an earlier reference image, and ? has no size yet.
A run on a real SYSTEM replaces them all ([check](HANDHELD_CHECKS.md#1-build-mac)).

The rules are in [load-map.tsv](../tools/system/load-map.tsv), and the first path that
matches wins. Edit the rules, never the table.

```sh
python3 tools/system/load-map.py                  # check the rules, write the table
python3 tools/system/load-map.py --system SYSTEM  # a built image or its folder: real sizes
```

The second form stops on a file that no row claims. It also lists what still links
to each library marked remove (`blocked`), libraries with no loader found, and how much
each program opens at start. A new package stops the first form until it has a row.

### First cuts

In the order of the priorities. Each is one build option or one small change. The gains
are not measured, and each needs its own before and after on a handheld.

| | Cut | What it ends | Check first |
| ---: | --- | --- | --- |
| 1 | Build PipeWire with `gsettings=disabled` | GLib, GIO, GObject and PCRE2 in the resident audio process, at every start. Its Pulse module links them for a settings store birdOS doesn't have | Sound on C. Fits the 1.6 update |
| 2 | Build coreutils without OpenSSL and GMP | Two libraries mapped by every `mkdir`, `rm`, `cat` and `timeout`, because all of them are one program | `sha256sum` then uses its own code. Time it on a large pack, or let bird-pack do the hashing |
| 3 | Build RetroArch without SDL2, PulseAudio, ALSA and Wayland | Libraries opened at each game start. Its settings use udev, KMS and PipeWire | Messages on screen need their font. The settings still name ALSA for MIDI |
| 4 | Build wlroots without XWayland | Eight X libraries opened at each kiosk start | Which ports open an X display. They would need an XWayland kiosk in portmaster-runtime |
| 5 | Send the volume and brightness message from bird-fixed-controls | A shell and socat for every step in a film, PSP or DS game | The message on screen looks the same |
| 6 | Build kmod without OpenSSL, HarfBuzz without GLib, Bash without readline | Libraries opened for module loads, films and scripts | Modules are not signed. The SSH shell loses line editing |
| 7 | Move `usr/lib/compat` to portmaster-runtime | 47 old libraries, 40.6 MB unpacked, on cards without ports | One port that uses them |
| 8 | Leave out files nobody calls: the kiosk copy, iw, bsdtar, the XML tools, console keymaps, disk tools, and the spare sound, Bluetooth and network tools | Storage and update size only | `blocked` is empty for each |
| 9 | Make RetroArch's other menus and its bezels a part | Storage only | The text menu and its icons stay |

After 1 and 6, only Wi-Fi and Bluetooth need GLib, so it can leave the base with them.

<!-- load-map: generated by tools/system/load-map.py -->

| Verdict | Components | Unpacked size | Not sized yet |
| --- | ---: | ---: | ---: |
| ours | 9 | ≈0.0 MB | 9 |
| own | 10 | ≈4.4 MB | 3 |
| keep | 43 | ≈256 MB | 6 |
| part | 29 | ≈476 MB | 3 |
| remove | 27 | ≈53.1 MB | 6 |

### Started by PID 1 and birdOS's own programs

| Component | Size | Started or loaded by, and when | Verdict | Why, and what next |
| --- | ---: | --- | --- | --- |
| bird-init | ? | Kernel, first program. Also answers systemctl and systemd-run | ours | PID 1 |
| bird-dev | ? | PID 1 at start, then resident | ours | Writes the built-in devices' records, runs udevd only around device events |
| bird-scope | ? | Supervisor, each launch, save and return | ours | Owns a game's processes |
| bird-gain | ? | bird-volume.sh, boot and each volume key | ours | Sets volume without pactl |
| bird-standby, bird-dim | ? | Lid, power key, menu dimming | ours | Software standby |
| bird-crashlog | ? | PID 1 after the coldplug, Tools > Problem report | ours | Crash log |
| bird-bluetooth | ? | PID 1 once after the coldplug, Tools > Bluetooth | ours | Switch and pairing. Stays in the base when Bluetooth becomes a part |
| bird-kiosk copy | ? | Nobody. Every launch path runs /flash/bird/bird-kiosk | remove | A second copy of the compositor |
| Audio session | ? | The pipewire process, at start | ours | Session and routes inside the daemon |
| Import saves | 0.0 MB | Tools > Import saves | part | Already the save-import part |
| Core identities, first-use copy | ? | Each RetroArch launch; first start of a card | ours | One small read for each core; seeds settings |

### Games and media

| Component | Size | Started or loaded by, and when | Verdict | Why, and what next |
| --- | ---: | --- | --- | --- |
| RetroArch, 64-bit | ? | bird-scope, each 64-bit core game | keep | The direct display path. Its settings use KMS, udev and PipeWire, yet every game start also links SDL2, Pulse, ALSA, fontconfig and Wayland. Build it without them, after checking the on-screen message font |
| RetroArch, 32-bit | ? | bird-scope for gpSP, DeSmuME, PCSX (32-bit) | remove | Goes when those three cores are 64-bit or replaced |
| RetroArch media module | ? | RetroArch, only for a film, recording or camera | keep | Keeps FFmpeg out of every game start |
| Arcade cores | ≈111 MB | RetroArch, arcade games | part | Already the arcade part |
| 32-bit cores | ? | RetroArch 32-bit, GBA (gpSP), DS and PS1 choices | own | Move to 64-bit builds or DSperate, which ends the second frontend |
| Other cores | ≈104 MB | RetroArch, one per game | keep | Each is under 5 MB packed, so a part would cost a mount and save little |
| MPV, placebo, LuaJIT | ≈2.1 MB | bird-mpv-player.sh, Listen and Watch | keep | Films and music. Lua serves only MPV's own scripts: check an MPV without it |
| PPSSPP | ≈57.2 MB | bird-scope, PSP | part | Already the ppsspp part |
| DraStic | 17.5 MB | bird-scope through start_drastic.sh, DS | part | Already the ds part. DSperate is the planned replacement |
| OpenBOR | ≈1.3 MB | bird-scope, OpenBOR | keep | About 0.7 MB packed, too small for a part |
| KOReader | ≈109 MB | bird-scope, Read | part | Already the koreader part. Carries its own libraries |
| PortMaster | ≈24.1 MB | Library > PortMaster, and once to prepare ports | part | Already the portmaster-runtime part |
| Box64, Box86 | ? | x86 ports, through binfmt or the port's script | part | Already the compat32 part |
| Old port libraries | 40.6 MB | PortMaster's control.txt offers the folder to downloaded ports. No birdOS program opens it | part | In the base today. Belongs with portmaster-runtime |
| gptokeyb, oga_controls | ? | OpenBOR starts gptokeyb; PortMaster copies oga_controls | own | Two pad-to-key helpers for one built-in pad. OpenBOR can read the pad itself |
| list-guid, control-gen | ? | list-guid: PortMaster's control.txt for an extra pad. control-gen: nobody | remove | control-gen's one caller was replaced. Move list-guid to the PortMaster part |
| SDL2 | ≈2.0 MB | PPSSPP, DraStic, OpenBOR, ports, and today every RetroArch start | keep | The kiosk games' toolkit. Drop its X11 half with XWayland |
| SDL2 image, mixer, net | ≈0.4 MB | PortMaster's screens and ports | part | No program in the base opens them |
| SDL2 ttf | ≈0.1 MB | PPSSPP and PortMaster | part | Two parts use it, so it can move only when a part may bring a shared file |
| JPEG | ≈0.9 MB | SDL2 image; MPV's screenshots if its build found it | part | Goes with SDL2 image after MPV is built without it |
| Ogg, Vorbis, VPX | ≈3.8 MB | OpenBOR music and films, ports | keep | Small. vorbisenc has no user in the base |

### Sound

| Component | Size | Started or loaded by, and when | Verdict | Why, and what next |
| --- | ---: | --- | --- | --- |
| PipeWire daemon | ≈1.0 MB | PID 1, one process from start, resident | keep | All sound. Turn off its gsettings option first: the Pulse module links GLib, GIO, PCRE2 and more for settings birdOS does not have |
| PipeWire modules in use | ≈2.1 MB | The daemon, its clients and the Bluetooth session | keep | Named in bird.conf, client-rt.conf or by the Pulse server |
| PipeWire plugins in use | ≈1.8 MB | The daemon and each client | keep | Conversion, codec and event loop |
| Bluetooth sound plugins | ≈1.3 MB | The Bluetooth session, with a headset | part | Goes with Bluetooth. AAC, LDAC and aptX are our builds |
| Other PipeWire files | ≈6.0 MB | Nobody. The pw- and spa- tools, the stock configs, and network, camera, video, X11, JACK and test modules | remove | One process reads one config, and none of these are in it |
| Pulse client library | ≈0.9 MB | bird-gain, PPSSPP, SDL2 and MPV's fallback, ports, and today every RetroArch start | keep | Ports speak Pulse |
| pactl | ≈0.1 MB | bird-suspend.sh and the old suspend script mute with it; bird-volume.sh only without bird-gain | own | bird-gain already sets the volume and knows how to mute |
| Other Pulse files | ≈0.4 MB | Nobody. pacat, pacmd and friends, the GLib binding, libltdl | remove | Pulse's server is not used, and libltdl served only that |
| WirePlumber, Lua 5.4 | ≈3.3 MB | PID 1, only while Bluetooth is on | part | Goes with Bluetooth. Our session can take headsets over later |
| ALSA library and data | ≈1.6 MB | PipeWire, aplay, SDL2 and ports | keep | The codec |
| aplay | ≈0.1 MB | PID 1 once at start, to power the codec up | own | A few lines in bird-init's child could open and prepare the codec |
| amixer | ≈0.1 MB | bird-volume.sh, jack and speaker checks | own | Three processes for each check; bird-gain can read the controls |
| Other ALSA tools | ≈2.7 MB | Nobody | remove | Mixer screens, sequencer and test tools |
| Sound file and codec libraries | ≈1.0 MB | Pulse's client library; FFmpeg, ports and Bluetooth | keep | Small |
| SBC codec | ≈0.1 MB | Bluetooth sound | part | Goes with Bluetooth |
| FFmpeg | ≈31.8 MB | MPV, RetroArch's media module, PPSSPP films | keep | Build only what we play: no encoders, devices, network servers or filters nobody calls |

### Picture

| Component | Size | Started or loaded by, and when | Verdict | Why, and what next |
| --- | ---: | --- | --- | --- |
| Mesa | ? | Every GPU program: RetroArch, kiosk, MPV, SDL2 games | keep | Panfrost for the G31 only, already one driver file. The upgrade question is task 57 |
| DRM library | ≈0.1 MB | Mesa, RetroArch, kiosk, MPV | keep | Small |
| Other GPU DRM libraries | ? | Nobody | remove | Helpers for GPUs this board lacks |
| wlroots | ≈1.2 MB | bird-kiosk: films, PSP, DS and ports | own | A general compositor for one full-screen window on one panel. Build it without XWayland first, which also drops eight X libraries from each kiosk start |
| Kiosk's input and display helpers | ≈1.6 MB | bird-kiosk, each start; seatd is resident from start | own | One built-in pad, no touchpad or monitor list. They go when the compositor is ours |
| Wayland | ≈0.4 MB | bird-kiosk, MPV, SDL2, and today every RetroArch start | keep | The kiosk's protocol |
| Keyboard layouts | ≈4.8 MB | bird-kiosk and its clients, each start | keep | Only the default US layout is read. Cut the data to those files; xkbcli and xkbregistry have no user |
| Keyboard layout tools | ≈0.9 MB | Nobody | remove | xkbregistry is why the recipe has libxml2 here |
| XWayland and X11 libraries | ≈7.5 MB | bird-kiosk starts XWayland when a port opens an X display. wlroots, SDL2, D-Bus and PipeWire link or open pieces | part | No birdOS program is an X program. Goes with portmaster-runtime once wlroots and the rest are built without X |
| Fonts and text | ≈12.5 MB | MPV subtitles and messages, RetroArch, SDL2 ttf | keep | Build HarfBuzz without GLib so films don't load it. Keep DejaVu Sans; the serif, condensed and mono faces have no user |
| PNG | ≈0.3 MB | RetroArch, SDL2 image, FreeType, PPSSPP | keep | Small |
| RetroArch menus and bezels | 13.7 MB | RetroArch only when someone picks another menu, or a bezel or effect | part | The text menu and one icon set are the default. The rest is choice, not system |
| RetroArch menu, pads, filters, sounds | 12.7 MB | RetroArch, each start or in its menu | keep | The rgui menu, on-screen icons, pad profiles. The 32-bit filters go with the 32-bit frontend |

### Devices and system services

| Component | Size | Started or loaded by, and when | Verdict | Why, and what next |
| --- | ---: | --- | --- | --- |
| udev | ≈11.9 MB | bird-dev starts udevd after the menu and around device events | keep | USB and Bluetooth pads, cards and sound devices still need its rules. A small birdOS handler can replace it after the accessory list is known |
| Network helpers from systemd | ≈0.7 MB | bird-network.sh, PortMaster and Tools > Wi-Fi | part | resolved, timesyncd and rfkill go with Wi-Fi |
| systemd's private library | ≈6.1 MB | udevadm, systemd-hwdb, resolved, timesyncd, rfkill and sysctl | remove | The largest system library, for six small programs. Goes when they do |
| libsystemd | ≈1.0 MB | D-Bus, seatd's library, PipeWire, bluetoothd, NetworkManager, bird-scope | keep | 25 programs link it (Mac scan). bird-scope uses it only when systemd is PID 1, which no build has: drop that half and each launch loads one library less |
| systemd unit files and settings | ? | Nobody. bird-init runs a fixed table. mount-storage.sh still binds over some paths | remove | A few hundred small files. End the early binds first |
| D-Bus | ≈0.8 MB | PID 1, only for Bluetooth or the network; bird-init calls dbus-send | keep | Both daemons need it. Build without X11 |
| Other D-Bus tools | ≈0.3 MB | Nobody | remove | Session and debugging tools |
| Kernel module tools | ≈0.3 MB | bird-dev, bird-bluetooth and udevd, when a driver loads | keep | Links OpenSSL to print module signatures. Build without it |
| Kernel modules: Wi-Fi | ? | bird-dev's coldplug, about 1 s after the menu | part | Goes with Wi-Fi, over 1 MB of memory for people who never use it |
| Kernel modules: Bluetooth | ? | bird-bluetooth, when switched on | part | Goes with Bluetooth |
| Kernel modules: servers and discs | ? | Nobody | remove | Bridges, WireGuard, tunnels, packet filters, extra TCP controls, SAS and RAID disks, CD drives and usbmon came with the reference configuration |
| Kernel modules: USB and the rest | ? | bird-dev, when an accessory is plugged in; crash log and zram at start | keep | USB pads, drives, sound and network adapters. Later the usb-host part |
| Bluetooth daemon | ≈2.0 MB | PID 1, when Bluetooth is switched on | part | Goes with Bluetooth |
| Bluetooth tools | ≈3.4 MB | Nobody. bird-bluetooth pairs by itself | remove | bluetoothctl, btmon, hcitool, obexd and test tools |
| NetworkManager | ≈6.5 MB | bird-network.sh, only for PortMaster and Tools > Wi-Fi | part | Goes with Wi-Fi. iwd alone could join a network and get an address, which would also end the GnuTLS row |
| Other NetworkManager files | ≈2.6 MB | Nobody, or only NetworkManager itself | remove | Phone modems, ADSL, teams, the text screen, cloud and start-up generators. libndp stays as long as NetworkManager does |
| GnuTLS and its helpers | ≈4.8 MB | NetworkManager only, to read certificates (nettle also libarchive) | remove | A second TLS library beside OpenSSL. NetworkManager has no OpenSSL option, so it goes with NetworkManager |
| GMP | ≈0.5 MB | coreutils, so every mkdir, rm, cat and timeout; nettle | remove | Only expr and factor use it, for huge numbers. Build coreutils without it |
| iwd | ≈1.8 MB | PID 1 for the network; bird-network.sh asks iwctl for the radio | part | Goes with Wi-Fi |
| iw, iwmon, netlink library | ≈2.2 MB | Nobody | remove | iw is the netlink library's only user |
| ip | ≈0.8 MB | Wi-Fi, PortMaster and the developer link | keep | BusyBox's ip does these calls too, so this can end as one build option |
| Other iproute2 tools | ≈2.4 MB | Nobody | remove | Traffic shaping, bridges, RDMA |
| curl | ≈1.1 MB | PortMaster's update check, NetworkManager, the old suspend script | part | Goes with Wi-Fi and PortMaster |
| Root certificates | ≈0.2 MB | PortMaster, curl | part | Goes with Wi-Fi |
| OpenSSL | ≈6.7 MB | Updates and rescue check signatures with it; Python, sshd. Today also coreutils, kmod, socat and rsync | keep | Needed for signatures. The four small tools should stop linking it |
| Developer link | ≈2.1 MB | PID 1's USB link job, only with an owner's key on the card | part | sshd, its session and the key maker. A developer choice, not something every card needs |
| SSH client and agent | ≈3.1 MB | Nobody on the handheld | remove | scp from the Mac uses sftp-server |

### Shells, tools and base libraries

| Component | Size | Started or loaded by, and when | Verdict | Why, and what next |
| --- | ---: | --- | --- | --- |
| ROCKNIX launch and power scripts | ? | Exceptional RetroArch games and ports, settings, old suspend | own | Planned in steps in the source handoff's import table |
| C library | ≈4.8 MB | Everything | keep | The ABI for ports, Box64 and DraStic |
| Compiler libraries | ≈3.1 MB | Every C++ program, OpenMP ports | keep | Runtime of the compiler |
| Bash | ≈1.6 MB | Supervisor (resident), application set-up, volume, network and every port script | keep | Ports need Bash. The supervisor should be ours: 1.3 MB resident |
| Readline, ncurses | ≈2.4 MB | Bash, so each script start; SSH shells | keep | Scripts never edit a line. A Bash built without readline links three libraries less at each script start. Keep an interactive one with the developer link |
| coreutils | ? | All scripts: supervisor, start-up, volume, network, ports | keep | Ports expect GNU behaviour. Build it without OpenSSL and GMP: one program serves every small command, so each one maps and links a crypto library that only the checksum commands and sort -R use |
| BusyBox | ? | Early start, awk, sed, grep, find, tar, PID 1's helpers, the USB address server | keep | Already the second copy of most small commands |
| util-linux tools in use | ≈1.7 MB | flock, ionice, mount, umount, mountpoint, dmesg, rfkill, unshare; lscpu for PortMaster | keep | BusyBox has most of them. Compare options, then keep only what differs |
| Other util-linux tools | ≈6.0 MB | Nobody | remove | Partitioning, logins, fsck front ends and Python's libmount |
| Disk repair tools | ≈2.7 MB | Nobody in SYSTEM. The early archive carries its own fsck.fat | remove | Repair happens before SYSTEM is mounted or on a computer |
| com_err library | ≈0.1 MB | One old port library links to it | part | Goes with the old port libraries |
| Python | ≈32.4 MB | Library index 8 s after the menu, Tools > Update, the developer link, save import, PortMaster | keep | The index should become a small native program; then Python follows PortMaster and updates out of the base |
| SQLite | ≈1.9 MB | Python's sqlite3 module; no birdOS or PortMaster file imports it | remove | Check the ports' own Python use first |
| libffi | ≈0.1 MB | Python's ctypes (updates, PortMaster), GLib, Wayland | keep | Small |
| GLib | ≈5.3 MB | The pipewire process at every start, through its unused GSettings module; bluetoothd, NetworkManager, WirePlumber; MPV through HarfBuzz | part | Build PipeWire without GSettings and HarfBuzz without GLib. Then only Wi-Fi and Bluetooth need it |
| Compression libraries | ≈3.1 MB | Python, OpenSSL-free tools, kmod, FFmpeg, FreeType, bird-hwdb.sh (zstd) | keep | Small and shared. The bzip2 and xz commands have no user but PortMaster's xz |
| libarchive, bsdtar | ≈1.1 MB | Nobody runs bsdtar; MPV links the library if its build found it | remove | Build MPV without it |
| XML libraries and xmlstarlet | ≈2.9 MB | Two profile functions for EmulationStation, which nothing calls | remove | No remaining caller. xkbregistry and libarchive are the other links |
| jq | ≈1.1 MB | setsettings.sh, only when a game runs the script way with a bezel folder on the card | remove | The script reads back a small JSON that it wrote itself. Pass the path directly |
| socat | ≈0.6 MB | bird-control-osd.sh, once per volume or brightness step in the kiosk | own | A shell and socat, with OpenSSL, to send one short message. bird-fixed-controls can send it itself |
| rsync | ≈0.7 MB | First start of a card, once; a ROCKNIX settings check | own | A copy that skips existing files. cp or a small helper does it |
| evtest | ≈0.1 MB | The old suspend script, which bird-standby replaced | remove | Goes with that script |
| Console fonts and keymaps | ≈2.0 MB | Nobody. The recipe keeps one font for a diagnostic screen | remove | BusyBox can load a font |
| unzip | ≈0.6 MB | PortMaster and the old KOReader port | part | BusyBox has unzip for the rest |
| USB library | ≈0.1 MB | SDL2, for USB pads | keep | Small |
| Password and capability libraries | ≈0.6 MB | sshd, BusyBox; PipeWire, coreutils, ip | keep | Small |
| XML parser | ≈0.4 MB | Mesa, fontconfig, D-Bus, Python | keep | Small |
| Time zones | ≈0.7 MB | The C library, for file times and logs | keep | Every zone is there two or three times (posix, right). Keep one copy |
| Accounts and names | ≈0.0 MB | The C library and daemons | keep | A few small files |

### 32-bit copies

| Component | Size | Started or loaded by, and when | Verdict | Why, and what next |
| --- | ---: | --- | --- | --- |
| 32-bit libraries | ≈68.9 MB | RetroArch 32-bit, Box86 and 32-bit ports | part | Goes to the compat32 part when no 32-bit core is left in the base |

<!-- load-map: end -->
