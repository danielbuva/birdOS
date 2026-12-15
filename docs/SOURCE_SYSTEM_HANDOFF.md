# Independent system handoff

The independent system is built from pinned source without a ROCKNIX image.
It is a private comparison path. Nothing from it is installed, and no
production selector, signing key, update authority or loader uses it.

Read with the [roadmap](../ROADMAP.md), the [ownership map](../ROCKNIX_AUDIT.md#stage-1-ownership-map),
the [recipes and contracts](../tools/system/README.md) and the
[runtime evidence](BOOT_TO_GAME_HANDOFF.md).

## State on 15 December 2026

- **Source.** All components, both ABIs, the kernel, SPL, BL31, U-Boot,
  early userspace and five system profiles build from declared inputs.
- **Integrated build.** `239f7e24c6d0-multilib-a5c3eea0d1f6`, profile
  console-multilib, with all 38 cores and both ABIs. Images come from badc7e8;
  239f7e2 adds only virtual boot test changes. Identity, hashes and limits are
  in the ignored `kernel/work/integration/candidate`. It is incremental: the
  base, providers, port libraries, native apps, reader and 36 cores were
  reused. A clean replay at this revision has not been run.
- **Tests.** Mac host suite at 239f7e2: 117 passed, 0 failed, 3 skipped. Two of
  the skipped tests then passed with local tools. The configurator browser test
  did not run. Linux CI at 9d26576: 114 passed, 6 skipped. Multilib and full
  boot virtually at 512, 1024 and 2048 MiB with panel and HDMI device trees,
  and native boots too. Signed and native updates, interruption, revert,
  repair and reinstall passed. **Multilib has no update rehearsal.**
- **Device.** Never installed or booted on a handheld. On C the SYSTEM mounts
  from memory and all 38 cores load under the installed kernel.
- **Left out on purpose.** The automatic save generation prototype (base 428f237,
  `kernel/work/save-generation-prototype.patch`), the [loader candidate](BOOT_CONTRACT.md#measured-on-b-not-installed-experimental)
  and unfinished recovery and trust proposals.
- **Blocking an installed trial.** [Mixed save generations](BOOT_TO_GAME_HANDOFF.md#mixed-save-generations),
  moving existing NGP and mGBA managed saves to the namespace of the rebuilt
  cores (untested), matched immutable roots, the kernel size window, signed
  trust and data migration.

### Measured on C

Installed programs against the integrated ones, from memory on the installed
kernel. CPU 480 MHz, null audio and video, n=8, medians. These are process
workloads, not launches to light or sound. The last column is a separate
experiment with partial RELRO.

| Workload | Installed | Integrated | With partial RELRO |
| --- | ---: | ---: | ---: |
| GB, one frame (ms) | 235.0 | 285.6 | 243.7 |
| GB, 600 frames (ms) | 1907.8 | 1848.9 | 1802.2 |
| MPV, five frames (ms) | 627.6 | 583.1 | 522.1 |
| MPV, peak RSS (KiB) | 42112 | 35684 | 35698 |

**Known regression:** a one-frame start is 51 ms slower. Full RELRO resolves
about 15,000 library symbols at every start, against about 2,500 on the
installed system. Partial RELRO resolves them on first use and recovers 42 ms.
It leaves the function pointer table writable, as on the installed system. It
is recommended, not applied, and needs dani's decision and a base rebuild.

## Device references

| Unit | Installed | Notes |
| --- | --- | --- |
| A with card A | Recorded as v6.23-full, slot 1 | Not rechecked |
| B with card B | Recorded as v6.23-full, slot 2 | Experimental inline loader. Used for loader work |
| C with card C | v6.23-packs1, manifest b69dec7e, GB and Listen, Linux 7.0.11, one-copy loader e739931c | 2048 MiB, layout A, DATA p2, USB slot 0. Used for runtime work |

Read `kernel/work/device-lab/README.md` before SSH. Verify SID, CID, layout,
release and the 16 MiB prefix against that unit's own backup. Never exchange
prefixes. Keep the lid closed and the 70% cap, and recheck USB limits and
the protected timer after every reconnect. The supervised minimum on stable
USB is 20%. See [screen-off charging](../DEV_WORKFLOW.md#screen-off-charging).

- C reached usable menu, storage and apps at 2060, 2592 and 7203 ms from the
  ARM counter (207, 739 and 5350 from Linux), one observation.
- The gauge held 70% for 1,005 samples over 4 h 11 min with charging paused.
  A natural restart at 68% is unobserved.
- The installed suspend script logs a missing `/tmp/.process-kill-data` when
  no content runs. The final state was correct.
- C's clock was about 41 hours ahead of the Mac. Use monotonic time, and
  check time trust before testing expiry.

## Reset evidence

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

On this Mac the ignored `kernel/work/composition` holds the six checked
archive sets. Docker images `bird-source` and `bird-source-boot` use tag
2025.02.20, linux/arm64. Volumes `bird-source-stage1` and
`bird-source-stage1-armhf` hold the caches, build trees and inventories.
Raw trials stay private under `kernel/work/a53-results/cc-journey`. The lab
scripts and test environment are in `kernel/work/retroarch/lab`. The
serial-Image is a guest diagnostic. Never substitute it for the H700 kernel.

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

For the host suite put `kernel/work/retroarch/lab/testenv/bin` first in PATH,
unset WORK and run `./run-host-tests.sh`. Assembly steps refuse to overwrite finished trees. Never deploy
`images/rootfs.squashfs` or use a private test as production provenance.

For a full replay use an unused volume pair and the same checked cache. Only
the fetch stages need network access.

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

For the [native profile](../tools/system/README.md#native-applications-without-compatibility-imports)
use fetch-native-apps and native-apps instead of fetch-providers, providers
and port-libs. Keep fetch-reader and reader. Then run system-native,
system-native-test, native-boot-test and, with full also built,
native-update-test.

## Current source assemblies

Buildroot 2025.02.20, GCC 14.4, glibc 2.41, Linux 6.12 userspace headers.
TF-A 2.12, U-Boot 2026.01 and Linux 7.0.11. The private kernel pin is
`e3d5c1acd266` (LZ4, 8,535,415 bytes). Two clean builds matched on all 114
Linux outputs. The raw Image is 16,064,520 bytes. It includes the
[charging, fault](../tools/system/README.md#battery-and-usb-current),
[USB host](../tools/system/README.md#usb-host-power),
[clock](../tools/system/README.md#clock-transitions) and
[gamepad](../tools/system/README.md#h700-gamepad) fixes. QEMU has no PMIC or
H700 clocks, so those need the device. Earlier pins are in Git.

| Private assembly | Bytes | SHA-256 prefix | Retention |
| --- | ---: | --- | --- |
| console | 162824192 | f598cd0dcd8e | Common runtime and cores |
| console-packs | 119693312 | 2bc39bca2e56 | Kept with 35 core packs and shared MPV |
| console-full | 317382656 | 4716b72f826d | Kept with optional providers |
| console-native | 224731136 | 124516099165 | Native providers only |
| console-multilib | 354983936 | a5c3eea0d1f6 | Kept with both ABIs |
| native en/es/fr | 220532736 | 55a3fe71519d | Earlier offline composition test |
| multilib en/es/fr | 350507008 | f55f69387765 | Earlier offline composition test |


SYSTEM sizes exclude the packs and the separate 256 MiB STORAGE seed
(`6d3953bc2eec`, 22,003,712 bytes used). Existing STORAGE and DATA are kept
on updates.

The frontend is RetroArch 1.22.2 with 35 AArch64 and three armhf cores.
Managed [core and metadata selection](BOOT_TO_GAME_HANDOFF.md#managed-provider-replay)
ignores user shadows in `/tmp/cores`. MPV, KOReader, PPSSPP, OpenBOR and
Box64/86 are source builds.

### Remaining imports

- ROCKNIX source patches, board data, init template, profiles and setup and
  compatibility scripts.
- Realtek firmware and shared configuration, and signed regulatory data.
- Closed DraStic, the sealed PortMaster archive, 38 compatibility binaries
  and the guest x86 shells and libraries. The native profile excludes seven
  compatibility inputs.

Licensing, redistribution, codec notices and security review are open. The
silicon boot ROM cannot be replaced.

## What the trials established

| Change | Result on C unless noted | Evidence |
| --- | --- | --- |
| Source clients, warm GB launch | 1020 → 884 ms, return unchanged. Placement and settings differed | [Comparison](BOOT_TO_GAME_HANDOFF.md#source-sdk-and-client-comparison) |
| Direct settings | 910 ms cache hit → 882, 1259 on a miss | [Sessions](BOOT_TO_GAME_HANDOFF.md#direct-source-sessions) |
| Joined save writer, scope client, gated launch | Return about 505 → 353 ms, launch 862 → 838 | [Quit](BOOT_TO_GAME_HANDOFF.md#final-quit-and-thumbnail), [scope](BOOT_TO_GAME_HANDOFF.md#foreground-scope-identity), [gate](BOOT_TO_GAME_HANDOFF.md#gated-launch) |
| Generated core options | GB process 655 → 623 ms, peak memory down in four cores | [Cores](BOOT_TO_GAME_HANDOFF.md#core-loading-and-translated-options) |
| Software standby | Blank 328 → 23 ms, ready 827 → 287 | [Standby](BOOT_TO_GAME_HANDOFF.md#software-standby) |
| Prepared reader languages | Spanish page workload 855 → 299 ms | [Languages](../tools/a53/README.md#prepared-language-catalogs) |
| Port libraries | All 59 legacy paths load, ten more from source | [Ports](../tools/system/README.md#port-library-ownership) |
| Image modes | All pass guest defaults, overrides, damage and five restart points | [Guest](../tools/system/README.md#read-only-system-and-guest) |

These are separate experiments and overlap. Never add them. Counterexamples
matter as much: direct core linking did not speed play, one corrected Listen
start took 1745 ms, and the default source AAC encoder was slower until tuned.
