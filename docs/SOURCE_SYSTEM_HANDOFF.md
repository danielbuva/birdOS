# Independent system handoff · 14 December 2026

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
prefix to C's backup. After reboot on this reference verify the late
USB guard per the lab guide. Keep the lid closed and 70% cap. Last check
showed USB online, 52%, CPU0, blank 4, three evtest grabs, protected
timer, no failed services or pstore files. No test mounts or active
content remained. The runner, frontend, prefix and 22 compared state,
ROM, cache and configuration digests matched. No card writes for testing
the new SYSTEM. Historical installed comparisons used disposable state.

Two reference caveats remain. With no content, fake suspend line 235
logged a missing /tmp/.process-kill-data when reading the optional
freeze list. The final state checks passed. Also C read 16 Dec 14:15 UTC
when the Mac read 14 Dec 21:00 UTC. Use monotonic measurements. Check
time trust before testing expiry or chronology. The device clock was
left untouched.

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
composition/verification.txt, pad, settings, reader and codec. The lab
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
unset WORK and run ./run-host-tests.sh. All 111 passed before the final
wrapper and Bluetooth changes. Seven passed on the final implementation,
covering a53, dev-build-and-deploy, launcher boot frame, catalog, launcher
runtime, provisioning and source-system. The assembly steps refuse to
overwrite finished trees. A repeat of the combined image uses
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
             fetch-providers providers fetch-reader reader \
             system-full system-full-test system-packs system-packs-test \
             fetch-armhf armhf apps-armhf system-multilib system-multilib-test \
             boot-test update-test
do
    tools/system/build.sh "$stage" || exit 1
done
)
~~~

## What exists at b5ed86e

- Buildroot 2025.02.20, GCC 14.4, glibc 2.41, Linux 6.12 userspace
  headers, 149 locked base downloads, seven extensions and a 101-archive
  armhf SDK. TF-A 2.12, U-Boot 2026.01, SPL, Linux 7.0.11, modules,
  DTB, BusyBox and early archive build from declared inputs. Earlier
  independent builds matched kernel, LZ4, DTB and base archive hashes.
  The latest apps tree was updated incrementally. Reproduce the entire
  final graph twice before claiming deterministic images.
- Board hook → SquashFS SYSTEM, separate blank 256 MiB ext4 STORAGE
  seed from 13 defaults, existing user DATA outside both. Keep /storage
  and its settings on updates. The seed used 21,872,640 bytes. Private
  SYSTEM sizes exclude the seed and detached packs.

| Private assembly | Bytes | SHA-256 prefix | Retention |
| --- | ---: | --- | --- |
| console-packs | 120868864 | 8f39bce89135 | Kept with 35 core packs and shared MPV |
| console-full | 319868928 | be606068ea4c | Kept with optional providers |
| console-multilib | 357457920 | 58b6076f951a | Verified, SDK and payload retained for reassembly |

- Source systemd, udev, D-Bus, Mesa Panfrost/KMSRO, seatd, wlroots,
  ALSA, PipeWire, WirePlumber, BlueZ, IWD, NetworkManager and OpenSSH.
  The freestanding early launcher owns framebuffer and evdev. Storage
  readiness and application readiness are distinct. The supervisor owns
  cancellation and return. RetroArch owns direct DRM. MPV, native
  KOReader and ports use bird-kiosk. Clients share the audio server.
- RetroArch 1.22.2, 35 AArch64 core pairs, both filter sets, matched
  assets and mappings. Three armhf cores share /tmp/cores with the
  64-bit set. Source MPV, KOReader, PPSSPP, OpenBOR, Box64/86 and port
  helpers. Existing Pages IDs drive private core and media packs.
  Keep old installed choices, mappings, imported reader and saves.
- The installed runtime still depends on pruned ROCKNIX SYSTEM. The
  candidate uses ROCKNIX source patches, board data, init template,
  profiles, setup, power and compatibility scripts. Preserve upstream
  implementations as needed. Audit signed regulatory data, Realtek
  firmware and shared config, closed DraStic, sealed PortMaster and
  legacy KOReader imports, 48 compatibility libraries and guest x86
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
  All 35 candidates loaded. Only GB has game and state evidence. Eager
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
- All three image modes passed QEMU defaults and overrides. Virtual
  512/1024/2048 MiB FAT and damage checks passed. The 2048 guest reached
  services through real mounts with substitute DATA, input and hardware
  workers. USB used veth, SSH owner keys and SFTP. Bluetooth agent and
  bond directory checks used no adapter. The separate private verifier
  rehearsed five interruption points, revert, retry, pack restore,
  selector repair and retirement. The reference rejects that schema.
  Never replace existing trust, provision a card or infer power safety.

## Resume with consolidation

1. Stages 1–2. Trace one GB selection and one cancellation from button to
   affected frame, save and exact return. Compare a generated board map
   consumed directly by the frontend with the one-profile control. Keep
   hotplug, remapping, accessibility and external scoring. Challenge the
   shell generator, persistent session flags, cache and fallback together.
   Their measured optimizations may disappear. Keep the launcher independent.
2. Stages 1–4. Compare Watch and Listen against GB before sharing any
   more setup. Identify who must acquire input, sound, display and seat,
   when the first consumer needs each, and who restores them after failure.
   Cover first-use sound stalls, return tails, lid and rapid resuspend,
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
