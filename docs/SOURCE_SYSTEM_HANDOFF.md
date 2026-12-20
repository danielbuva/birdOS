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
  repair and reinstall passed. **Verified (later host rehearsal):**
  [be4a5a7](https://github.com/danielbuva/birdOS/commit/be4a5a7bc58f9300dafc571d9239d105ef8e1202)
  subsequently passed six signed transitions around this December 15
  multilib candidate using real images and synthetic save data. This
  does not cover the December 16 rebuild or physical SD behavior.
- **Device.** Never installed or booted on a handheld. On C the rebuild below
  runs [as a whole system](BOOT_TO_GAME_HANDOFF.md#whole-source-system-on-c)
  with its own PID 1 from memory, under the installed kernel.
- **Left out on purpose.** The automatic save generation prototype (base 428f237,
  `kernel/work/save-generation-prototype.patch`), the [loader candidate](BOOT_CONTRACT.md#measured-on-b-not-installed-experimental)
  and unfinished recovery and trust proposals.
- **Blocking an installed trial.** [Mixed save generations](BOOT_TO_GAME_HANDOFF.md#mixed-save-generations),
  fixed in later source but not in this build, matched immutable
  roots, the kernel size window, signed trust and data migration.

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
stays an experiment. The rebuild below removes most of the lookups instead
and keeps full RELRO.

### Clean rebuild, 16 December

Every stage ran from empty volumes with the network off outside the fetch
stages, so the declared inputs are complete. RetroArch loads FFmpeg's
recorder and player only on use, libraries bind their own calls at link time,
FFmpeg uses OpenSSL and the kernel drops unused drivers. Host only, one
pinned CPU in an arm64 container, alternated runs, median (p95) ms:

| Workload | n | 15 December candidate | Rebuilt |
| --- | ---: | ---: | ---: |
| `retroarch --version` | 150 | 4.57 (5.91) | 1.69 (2.20) |
| GB, one frame | 150 | 7.31 (7.89) | 4.31 (4.78) |
| GB, 600 frames | 60 | 64.74 (67.07) | 60.66 (64.09) |
| MPV, five frames | 60 | 68.61 (72.55) | 66.37 (69.93) |

RetroArch resolves 5,031 symbols before main instead of 14,899. The rebuild
also contains the save fixes up to fd6314b, so this is not the linking change
alone. C has since [run it from memory](BOOT_TO_GAME_HANDOFF.md#whole-source-system-on-c)
under the installed kernel. It becomes the one candidate after C repeats the
process comparison above. Until then the earlier candidate is kept.

Differences from the candidate, 330 of 11,076 files in the multilib image:

- Shared libraries and programs in both ABIs: the link option and FFmpeg's
  inputs. `ld.so.cache` follows them.
- Two new files: `libretroarch-media.so`, one per ABI.
- Six cores: save fixes in beetle_ngp, gambatte, handy, mgba, pokemini and
  puae2021. TIC-80 is the only core whose build takes Buildroot's link flags.
  The other 28 AArch64 and all three armhf cores are identical.
- Those seven cores have new save owners.
- Kernel built-in module lists, and Python's record of the build flags.
- The device tree, boot firmware and STORAGE seed are identical.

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
2025.02.20, linux/arm64. Volumes `bird-source-clean` and
`bird-source-clean-armhf` hold the caches, build trees and inventories of the
16 December replay. `bird-source-replay` and `-armhf` hold the earlier
candidate and only build with the recipe at 956bb39.
Raw trials stay private under `kernel/work/a53-results/cc-journey`. The lab
scripts and test environment are in `kernel/work/retroarch/lab`. The
serial-Image is a guest diagnostic. Never substitute it for the H700 kernel.

~~~sh
git pull --ff-only
export PATH="/opt/homebrew/opt/llvm/bin:$PATH"
export BIRD_SOURCE_VOLUME=bird-source-clean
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
export BIRD_SOURCE_VOLUME=bird-source-new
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
TF-A 2.12, U-Boot 2026.01 and Linux 7.0.11. The private update rehearsals
pin `d2f7b709ffef` (LZ4, 8,439,040 bytes). A second clean build reproduced
the compressed and raw Image (`49bad7e55100`, 15,990,792 bytes). This adds
deferred page initialization to the previous `4c78a4e500b3` build. Keep
the production verifier and card unchanged. The kernel includes the
[codec](../tools/system/README.md#codec-power-up),
[charging, fault](../tools/system/README.md#battery-and-usb-current),
[USB host](../tools/system/README.md#usb-host-power),
[clock](../tools/system/README.md#clock-transitions) and
[gamepad](../tools/system/README.md#h700-gamepad) fixes. QEMU has no PMIC or
H700 clocks. Physical validation still includes the first audible sample
and any speaker pop without the 700 ms delay. Earlier pins are in Git.

| Private assembly | Bytes | SHA-256 prefix | Retention |
| --- | ---: | --- | --- |
| console | 162742272 | 0348061bf4a2 | Common runtime and cores |
| console-packs | 119615488 | 6ee906c9cc6b | Kept with 35 core packs and shared MPV |
| console-full | 317284352 | 32f29b6bfd34 | Kept with optional providers |
| console-native | 224636928 | 9c1cde622f2b | Native providers only |
| console-multilib | 354856960 | 1bceb020935e | Kept with both ABIs. Adds the [two-step device replay](../tools/system/README.md#device-replay), [split audio session](../tools/system/README.md#audio-session) and [trimmed startup](../tools/system/README.md#startup-units). Run [on C](BOOT_TO_GAME_HANDOFF.md#trimmed-startup-units) |
| native en/es/fr | 220532736 | 55a3fe71519d | Earlier offline composition test |
| multilib en/es/fr | 350408704 | 788d879f24d8 | Used by the multilib update rehearsal |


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
