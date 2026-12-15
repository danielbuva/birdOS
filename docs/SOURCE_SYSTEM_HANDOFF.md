# Independent system handoff · 15 December 2026

Resume on main at Stage 1. Read [the active roadmap](../ROADMAP.md),
[the ownership diagram](../ROCKNIX_AUDIT.md#stage-1-ownership-map),
[the device evidence](BOOT_TO_GAME_HANDOFF.md) and
[the recipes](../tools/system/README.md). Follow AGENTS.md and the local
Obsidian index. The original stock root preserved a working hardware,
accessory and recovery baseline. Keep it installed. The independent
runtime is a private comparison path. No production selector, signing
key, update authority or loader changed.

## Hardware and local state

Only C with TF1 C was exercised. H700 RG34XX-SP, 2048 MiB, SA64G
121561088 sectors, layout A DATA p2, USB 0, v6.23-packs1 b69dec7e,
GB and Listen, Linux 7.0.11, one-copy e739931c with live probes.
A/A and B/B are recorded as v6.23-full, slots 1 and 2. Neither was
rechecked. B uses a different experimental loader. Never exchange
prefixes. Preserve the private device lab, matching backups, host
keys and known-good release inputs. Do not deploy from this checkpoint.

Read kernel/work/device-lab/README.md before SSH. Use the lab wrapper
to verify SID, CID, layout and release. Separately compare the 16 MiB
prefix to C's backup. Recheck the live USB limits and protected timer
after any reconnect. Keep the lid closed and 70% cap. At pause the lid
switch was closed, CPU0 at 480 MHz, blank 4, three grabs, one protected
timer and no failed units, test roots, active content or pstore files.
Both boot ranges, manifest, all 77 release files and the 22 existing
data checks matched. USB and PMIC retained the volatile 500 mA setup.
In 1,005 samples over 4 h 11 min the gauge stayed at 70%, 4098–4102 mV,
charging paused. Natural restart at 68% remains unobserved.

Two reference caveats remain. With no content, fake suspend line 235
logged a missing /tmp/.process-kill-data when reading the optional
freeze list. The final state checks passed. Also C read 16 Dec 16:47 UTC
when the Mac read 14 Dec 23:32 UTC. Use monotonic measurements. Check
time trust before testing expiry or chronology. The device clock was
left untouched. The prior 46% reading with a charging label was part of
a falling trend. Check [live power](../DEV_WORKFLOW.md#screen-off-charging)
before interactive work. The supervised minimum on stable USB is 20%.
Before the restart one boot yielded 2056 ms usable, 2513 storage and
7080 apps. The later installed boot yielded 2060, 2592 and 7203 ms
from the ARM counter (207, 739 and 5350 from Linux). Separate single
observations, no controlled delta. No new SYSTEM ran as the installed OS.

### Reset evidence

C restarted during repeated [standby trials](BOOT_TO_GAME_HANDOFF.md#software-standby).
The fresh Linux log has PSCI 1.1, CPU_IDLE with the menu governor but
no registered idle driver, a 16 s sunxi watchdog and panic=5. Neither
the current log nor an empty pstore distinguishes a reset, a panic or
a supply event. There is no RAM or block pstore backend. Preserve the
existing recovery media. Keep C's CPU mask fixed. No hotplug or
system sleep cycles on that unit.

Separate the following checks. None identifies a cause for C's reset.

- [Linux clock order](../tools/system/README.md#clock-transitions).
  In the linked 7.0.11 control both muxes returned before the PLL
  callbacks. Test the ordered kernel on a separate disposable system
  before considering real transitions. Leave the wider gate policy
  separate. The PHY2 vote leak also reproduces independently.
- PSCI. C advertises PSCI 1.1 via SMC. Only s2idle was exposed under
  mem_sleep. A successful CPU-off entry in the log says nothing about
  subsequent CPU-on, reset reason or deep sleep support.
- TF2. The second slot uses a separate PE4 supply. The live regulator
  was disabled. The keep-power property belongs to SDIO Wi-Fi. Reconcile
  ROCKNIX 0159 with card-present, card-absent and rail measurements before
  changing the DTB. Confirm firmware pin handling with the loader owner.
- Wake. The installed DT marks the lid switch as a wake source. Verify
  lid, power button, USB and PMIC wake independently from standby grabs.
- Before moving display probes, inject a DE33 planes device with no
  driver data, then bind, unbind and retry. Balance clocks, reset and
  device references on every exit. Establish supplier readiness and
  lifetime before the mixer retains a pointer. No reset attribution.

Coordinate reset reason capture and any future ramoops window with
the firmware owner. A window would have to survive DRAM initialization,
avoid the loader, decompression, DTB, initrd and active Linux ranges
on both memory sizes, and be reserved consistently in the final DTB.
Do not assume DRAM retention or repurpose an address. A firmware
observation of reset status before clearing it could avoid a RAM
reservation. The current ABI, boot layout and release pins are unchanged.

## Reuse before rebuilding

On this Mac the ignored kernel/work/composition holds the six checked
archive sets. Keep its boot, core and providers directories. Docker
images bird-source and bird-source-boot use tag 2025.02.20, linux/arm64.
Volumes bird-source-stage1 and bird-source-stage1-armhf hold /work/cache,
root/host, root/target, root/packages.json, root/archives.sha256,
legal-info and build trees. Keep the existing reference toolchain and
kernel/work/retroarch for the older extracted control. The unlisted
serial-Image is a PL011 guest diagnostic only. Never substitute it for
the pinned H700 kernel. Raw trials stay private under
kernel/work/a53-results/cc-journey, including
composition/verification.txt, pad, settings, reader and codec. Under
direct-map keep reference binaries, controlled measurements, policy,
languages and games evidence. Keep private material outside Git. The lab
scripts and testenv remain in kernel/work/retroarch/lab.

~~~sh
git pull --ff-only
export PATH="/opt/homebrew/opt/llvm/bin:$PATH"
export BIRD_SOURCE_VOLUME=bird-source-stage1
tools/system/build.sh check
tools/system/build.sh system-packs-test
tools/system/build.sh system-full-test
tools/system/build.sh boot-test
tools/system/build.sh update-test
~~~

Use host Python 3, Homebrew LLVM and qemu-system-aarch64. For the host
suite prepend "$PWD/kernel/work/retroarch/lab/testenv/bin" to PATH,
unset WORK and run ./run-host-tests.sh. All 112 passed in 984 seconds
during the provider comparison. Nine focused gates covered both launcher
builds, catalog, power, A53, options, source and development transactions.
The assembly steps refuse to overwrite finished trees. A repeat of the combined image uses
system-multilib then system-multilib-test with the retained armhf volume.
Keep only the two main test images after comparisons. Never deploy
images/rootfs.squashfs or use a private test as production provenance.

For a full replay use an unused volume pair and the same checked cache.
The fetch stages alone need network access for missing inputs. Build the
basic comparison before adding optional headers. Preserve recovery assets
and clean up redundant comparison outputs after verification.

~~~sh
(
export BIRD_SOURCE_VOLUME=bird-source-replay
for stage in fetch check base fetch-boot firmware kernel early \
             fetch-cores cores apps clients system system-test \
             fetch-providers providers port-libs fetch-reader reader \
             system-full system-full-test system-packs system-packs-test \
             fetch-armhf armhf apps-armhf system-multilib system-multilib-test \
             boot-test update-test
do
    tools/system/build.sh "$stage" || exit 1
done
)
~~~

For the [native alternative](../tools/system/README.md#native-applications-without-compatibility-imports)
use fetch-native-apps and native-apps instead of fetch-providers,
providers and port-libs. Keep fetch-reader and reader. Use system-native
and system-native-test, then native-boot-test to reach PID 1 directly
from the private layout A fixture. For an update rehearsal add the native stages
alongside full, then native-update-test. On the retained volume only
reassemble the native image. Both provider build trees are present.

## Current source assemblies

- Buildroot 2025.02.20, GCC 14.4, glibc 2.41, Linux 6.12 userspace
  headers, 149 locked base downloads, seven extensions, 13 isolated port inputs and a 101-archive
  armhf SDK. TF-A 2.12, U-Boot 2026.01, SPL, Linux 7.0.11, modules,
  DTB, BusyBox and early archive build from declared inputs. Earlier
  independent builds matched kernel, LZ4, DTB and base archive hashes.
  The [AXP717 fixes](../tools/system/README.md#firmware-kernel-and-early-userspace)
  moved the private kernel pin from 1f2a41dcb38e to bcc888279d88.
  Live charger control readback moved it to ab74674eeeb6. Two fresh
  compilations matched across all 114 Linux outputs. Image remains
  16,064,520 bytes, LZ4 8,539,601 → 8,539,722 → 8,539,817. DTB, config,
  built-in module list and exported symbol versions match. Both signed
  update rehearsals, the standalone native handoff and three virtual
  RAM layouts passed against the new image.
  The [fixed input driver](../tools/system/README.md#h700-gamepad)
  moves the private LZ4 pin to `2de2b96285da` (8,533,152 bytes).
  Image size and DTB are unchanged. CONFIG_INPUT_POLLDEV and
  CONFIG_KEYBOARD_ADC are gone. Rebuild the modules metadata, SYSTEM
  and manifest together. The v1 paths are stable. Keep the generated
  launcher contract current before building the kernel and frontends.
  The [USB cable detector](../tools/system/README.md#usb-host-power)
  replaces vendor patch 0151. Two new builds matched across all 114
  Linux files. LZ4 was `52b78b673002` (8,533,358 bytes, +206).
  Only Image, Image.lz4, System.map and the vendor patch list changed.
  PHY object text grew by 696 bytes. Image length and linked kernel
  boundaries stayed fixed. No measured boot delta.
  The [current limits and gauge IRQ](../tools/system/README.md#battery-and-usb-current)
  move the pin to `2521d5c17023` (8,534,442 bytes, +1,084).
  Both clean Linux builds matched on all 114 files. Image is still
  16,064,520 bytes. These tests have no PMIC. The installed kernel
  remains the control. Correcting clock ownership changed only Image,
  Image.lz4 and System.map out of 114 files. The compressed private
  kernel was `d7c5d3699ae4` (8,534,443 bytes, +1). The clean build
  matched the isolated link. The DTB and config did not change.
  [Non-consuming health reads and guarded fault recovery](../tools/system/README.md#fault-ownership)
  move the private pin to `e3d5c1acd266` (8,535,415 bytes, +972).
  Two clean builds matched across all 114 files. Raw Image size is unchanged.
  The retained replay images below predate this kernel, the final MPV
  changes and the managed frontend in 428f237. Treat the incremental
  apps tree as build input only. Rebuild both ABIs, modules, roots and
  packs together, repeat the clean graph, then repeat signed guest tests.
- Board hook → SquashFS SYSTEM, separate blank 256 MiB ext4 STORAGE
  seed from 13 defaults, existing user DATA outside both. Keep /storage
  and its settings on updates. The seed used 22,003,712 bytes
  (`6d3953bc2eec`). Private
  SYSTEM sizes exclude the seed and detached packs.

| Private assembly | Bytes | SHA-256 prefix | Retention |
| --- | ---: | --- | --- |
| console | 162824192 | 288b2749db76 | Common runtime and cores |
| console-packs | 119697408 | 094034ec7af7 | Kept with 35 core packs and shared MPV |
| console-full | 317382656 | 446a32f9a3d8 | Kept with optional providers |
| console-native | 224731136 | 7d3aee14c881 | Native providers only |
| console-multilib | 354983936 | ea3657a458c2 | Kept with both ABIs |
| native en/es/fr | 220532736 | 55a3fe71519d | Earlier offline composition test |
| multilib en/es/fr | 350507008 | f55f69387765 | Earlier offline composition test |

- Source systemd, udev, D-Bus, Mesa Panfrost/KMSRO, seatd, wlroots,
  ALSA, PipeWire, WirePlumber, BlueZ, IWD, NetworkManager and OpenSSH.
  The freestanding early launcher owns framebuffer and evdev. Storage
  readiness and application readiness are distinct. The supervisor owns
  cancellation and return. RetroArch owns direct DRM. MPV, native
  KOReader and ports use bird-kiosk. Clients share the audio server.
- RetroArch 1.22.2, 35 AArch64 core pairs, both filter sets, matched
  assets and mappings. Three armhf cores share the library. Managed
  [core and metadata selection](BOOT_TO_GAME_HANDOFF.md#managed-provider-replay)
  bypasses user shadows in /tmp/cores. Source MPV, KOReader, PPSSPP,
  OpenBOR, Box64/86 and port
  helpers. Existing Pages IDs drive private core and media packs.
  Keep old installed choices, mappings, imported reader and saves.
- The installed runtime still depends on pruned ROCKNIX SYSTEM. The
  candidate uses ROCKNIX source patches, board data, init template,
  profiles, setup, power and compatibility scripts. Preserve upstream
  implementations as needed. Audit signed regulatory data, Realtek
  firmware and shared config, closed DraStic, sealed PortMaster and
  legacy KOReader imports, 38 remaining compatibility binaries and guest x86
  shells/libraries. Keep licensing, redistribution and security review
  open, including codec notices. No replacement for silicon ROM.

## Evidence and counterexamples

C used the installed kernel and services for isolated trials. See the
[comparison table](BOOT_TO_GAME_HANDOFF.md#source-sdk-and-client-comparison)
and [A53 evidence](../tools/a53/README.md) for ranges, controls and
counterexamples. Medians in ms below are separate experiments.

- Four per arm on one warm boot, GB selection to audio and buffers
  1020 → 884, return 492 → 499, frontend RSS 65424 → 50162 KiB. Listen
  1067 → 1000 with a 1745 first corrected run. Preserve that tail. The
  source RAM roots and settings differed. Missing passwd prevented shader
  reuse. The wrong Lua headers let playback proceed with scripts broken.
- CPU0 480 MHz headless GB 60 frames through exit 920 → 694, 12 each.
  H700 lookup 518 → 1 opens with no overrides. Settings miss 4258 → 1794,
  hit 144 → 145 with a stub frontend, eight each. The inherited profile
  masked errors via EXIT and split a write into delete and append. Scoped
  edits removed absent-key replacements, 72.8 → 48.1. An earlier mktemp
  variant slowed real writes. A single save policy now covers the source
  fallback. The card wrapper remains necessary on the reference.
- Kiosk teardown stopped aborting in four headless repetitions. Source
  KOReader turned pages and restored position with injected events.
  All 38 ABI candidates loaded. See
  [cartridge replay](BOOT_TO_GAME_HANDOFF.md#cartridge-replay) for
  content, cross-load limits and failure controls. Eager
  binding caught a missing Flycast2021 definition. The guest shells
  needed terminfo even though their version probes worked.
- Three server-side Bluetooth codecs cost 966656 extra compressed bytes
  in full. At 48 kHz the default source AAC build regressed 124.3 → 139.7
  ms per 32 packets. A53 -O3 brought it to 122.0. LDAC overlapped the
  reference after tuning. All 108 offline vectors matched. No measured
  battery, physical audio, display or installed boot improvement.
- The optimizer checks runtime maps beyond ELF dependencies, shared
  mappings, eager symbols, replay and state, reader output, settings
  equivalence and codec vectors. Retain exact profiles and outliers.
  Neither virtual instruction counts nor isolated deltas predict a
  whole interaction. Never add overlapping gains.
- All four image modes passed QEMU defaults and overrides. Virtual
  512/1024/2048 MiB FAT and damage checks passed. The 2048 guest reached
  services through real mounts with substitute DATA, input and hardware
  workers. USB used veth, SSH owner keys and SFTP. Bluetooth agent and
  bond directory checks used no adapter. The separate private verifier
  rehearsed five interruption points, revert, retry, pack restore,
  selector repair and retirement. The reference rejects that schema.
  Never replace existing trust, provision a card or infer power safety.

## Consolidation results

- 0b70b36. C/C with the H700 profile compiled into each frontend opened
  zero profiles on the known, unmodified board. Retain the one-profile
  control. The 60-frame process times overlapped, 679.797 → 678.374 ms.
  Accessory scoring and user overrides stay dynamic.
- 1e69679 and da841d1. Direct linkage had overlapping GB replay times.
  Keep replaceable cores. Generate translated option differences for
  Gambatte, Nestopia and Beetle PCE Fast. GB headless through exit
  655.474 → 622.927 ms, peak RSS 25958 → 23488 KiB, 12 per arm.
- 532155d. The [Genesis Plus GX comparison](BOOT_TO_GAME_HANDOFF.md#genesis-plus-gx)
  extends the option generator to C. One core pack changed from 1888256
  to 1642496 bytes. The packs base stayed byte-identical. The full
  manifest changed only for that core. Peak RSS 16734 → 10876 KiB over
  a Mega Drive state load, 240 calls and exit.
- 1e9ed72. DeSmuME on armhf restores empty RAM backup states without
  wrapping the cursor. A separate interpreter title matched across
  builds. Video divergence and file-backed saves still need checking.
- 2ba7e29 and 627828c. Launch arguments carry netplay mode. Remove 25
  forks and an executable scratch file on a settings miss. Restore 40
  wrongly filtered keys. With corrected controls, miss 1764 → 1030 ms
  and hit 151.9 → 152.1 ms. A stand-in frontend and sync isolate setup.
- ebda3e0. Kiosk owns fullscreen geometry. The MPV wrapper with stand-ins
  took 167.3 → 124.0 ms. Real guest playback tested the Wayland surface.
- f6dfd82, f06a104 and 0cca28b. [Compose offline catalogs](../tools/system/README.md#language-resources)
  and build KOReader tables with its own parser. Omitting languages
  alone did not speed the Spanish menu. Preparing translations reduced
  the Spanish page workload 855 → 299 ms. C verified German omission,
  English fallback and restoration in KOReader and PPSSPP's translation
  code. Keep content fonts and separate existing user preferences.
- e1609ff. [Port dependencies](../tools/system/README.md#port-library-ownership)
  use ten fewer imported libraries. Eager loads on C found 13 failures in
  the initial source root. All 59 paths then loaded. The SDK and ordinary
  client loader stay separate. The ext4 seed retained prefix 95763881326f.
- 1bad847 and ea6bb8c. Replays negotiate AV, support a registered
  unpaced frame interval and check for silence. See the separate
  [synthetic diagnostics](BOOT_TO_GAME_HANDOFF.md#synthetic-core-controls)
  for seven more core implementations, including a persistent-only
  TIC-80 state. Keep diagnostic, game and frontend evidence separate.
- 491a2d0. Build both verified startup suspend variants with the existing
  transform. Stock and guarded shell selection took 54.5 → 30.8 and
  54.8 → 31.1 ms. The real lid, power and audio gates remain open.
- 87ec7ee. The native provider branch excludes seven inputs. All 228 common
  provider files and 10614 regular files shared with full matched by
  digest after compiler path normalization. The former manifest was
  the last reason to open PortMaster for this profile. The private
  [source inventory](../tools/system/README.md#firmware-kernel-and-early-userspace)
  now covers ten actual inputs. A clean native build reached the verified
  FAT handoff and PID 1 before full providers or port libraries existed.
  Existing installed release and recovery contracts are unchanged.
  The native provider rejects missing routes before resource setup. Protect
  installed reader profiles and alternate emulator saves. Both all and
  en/es/fr passed full → native → signed full reinstallation. Modified
  routes failed even after rebuilding the local inventory. Separate
  extracted-profile checks preserved links and custom translations.
  The signed fixture used the blank seed plus a sentinel.
- Final image checks covered defaults and overrides, both panel and HDMI
  virtual boot, five signed restart points, repair and independent hashes
  of extracted regular files. No physical or battery acceptance follows.

## Resume with consolidation

1. Stages 1–2. Separate early intent adoption from readiness of the
   selected provider. Trace first accepted input, useful frame, first
   audio, cancellation, save and exact return on matched roots. Keep
   [mixed saves](BOOT_TO_GAME_HANDOFF.md#mixed-save-generations) out of
   recovery trials. Check content-specific overrides, remaps,
   reconnect, real display ownership and audio tails. Resolve UI default
   inheritance across emulators before propagating a system preference.
   Keep the launcher independent.
2. Stages 1–4. Compare Watch and Listen against GB before sharing any
   more setup. Identify who must acquire input, sound, display and seat,
   when the first consumer needs each, and who restores them after failure.
   Cover first-use sound stalls, return tails, simulated lid transitions,
   guide reader and cloud backup dependencies, real controllers and bonds.
   Keep the clean early instruction-cache and SD timing questions active.
3. Verify matched immutable roots, all supported core and provider paths,
   ABI, license and optional pack removal and restoration. Revisit stages
   5–8 only for work that survives. Resolve kernel window, signed trust
   rotation, data migration and reader repair before any installed trial.
   The [physical checklist](BOOT_TO_GAME_HANDOFF.md#deferred-physical-checklist)
   stays deferred, including real cold boot, pixels, audio, HDMI, radios,
   sustained gameplay, battery, wake, shutdown and isolated media recovery.
   No destructive power tests, release or loader freeze.
