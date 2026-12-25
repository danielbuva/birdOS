# Private candidate: distribution readiness

This is not release approval. The current list of what blocks the alpha, beta
and full release is in [ALPHA](ALPHA.md#what-blocks-each-release). The evidence below was gathered at
`da32cd54f3262079217f89270b03c8d43a5b980f`, before bird-init replaced systemd
and before the [one-build update design](ONE_BUILD_UPDATE.md). Repeat the
gates on the current build. The builds on each unit are in the
[source handoff](SOURCE_SYSTEM_HANDOFF.md#device-references). Prior device observations belong to their owners;
this handoff adds Linux host evidence only.

| Gate | Evidence and remaining work |
| --- | --- |
| Clean construction | **Verified** at component scope: the ARM64 Gambatte pack and fresh STORAGE seed have separate byte comparisons. Earlier clean integrated builds and guest boots are not two clean builds of current main. **Experimental:** the first independent CI pair failed before checksums. Use the [stage-localized replay](COMPOSITION_REPRODUCIBILITY.md#experimental--failure-localized-native-replay), then compare two clean builds from the same commit. Inspect earlier late-stage runtime, early userspace and kernel changes against that output, not against the older candidate. |
| Base-to-target install and repair | **Verified** in earlier lab guests with project-built artifacts and lab trust. The current target needs a complete cycle using its own kernel, DTB, early archive, SYSTEM and resolved provider inventory, plus a separately identified earlier base. Install, update, interrupt, revert, repair offline, remove/restore an option and apply a subsequent update without reseeding STORAGE. An identical pair of builds proves repeatability, not this lifecycle. |
| Loader and automatic recovery | **Verified** host: updates are refused on unlisted loaders. The list is `fe50103b` and, on `main` since build 15, [two trial loaders](ONE_BUILD_UPDATE.md#supported-loaders); images use `fe50103b`. **Experimental:** its watchdog safe mode is not OS rollback. No current production retry journal or alternate selector. **Needs-owner-review:** any changed loader/partition/trust or durable acknowledgement contract. |
| User progress | **Verified** host signed fixtures preserve a real disposable ext4 profile, `bird-config.json`, opaque generation files, displaced slots, nested arcade files and shared card bytes across rollback and repair. **Requires source integration:** exercise the exact prior and new writers on incoming data; preserve both provider namespaces and unknown files. A successful core load or valid pack digest never proves state compatibility. Do not automatically merge progress. |
| Selection and languages | **Verified** host signed pack/plan round trip, real SquashFS and missing-pack browser export. Pack plans cover catalog-selected Libretro and media routes; fixed native/full/multilib plans cover different app/ABI sets and optional KOReader/PPSSPP resources. They are not interchangeable. Preserve English fallback and user preferences separately. A browser ZIP is not a signed installer or a physical card write. Verify the resolved selection against the latest real build before advertising it. |
| Publication and provenance | **Verified** host-only pack manifest, exact asset set, staged bytes, and mock draft gating. Earlier lab repair receipts survived retention/rotation/offline tests. **Needs-owner-review:** production keys and withdrawal policy, redistribution of named firmware/compatibility inputs, approved tag and exact candidate inventory. No draft upload, public image or website deployment in this pass. |

## Owner decisions (dani, 2026-12-20)

- birdOS is always free and public. PortMaster, linux-firmware Realtek
  files and non-commercial libretro cores are not distribution blockers.
  Ship their license notices and never sell birdOS or preinstalled cards.
- DraStic has no permission, and its author did not answer. On 2026-12-25 dani
  chose to leave it out of every build; a person [adds their own](DSPERATE.md#adding-your-own-drastic).
- The never-reflash rule starts at the full public release. Alpha and beta
  images may require a reflash.
- BIRD size for the public release stays deferred until the pre-release
  architecture pass. The alpha uses loader `fe50103b` and 128 MiB.

## Licence duties once images are published

birdOS's own code is GPL-2.0-or-later ([LICENSING.md](../LICENSING.md)).
This is not legal advice.

- Offer the complete source matching each published image next to the
  download: birdOS at the exact commit, every upstream source and patch, and
  the build scripts and configs. A link to `main` is not enough.
  [ALPHA_SOURCE_OFFER](ALPHA_SOURCE_OFFER.md) holds the plan.
- Ship the licence texts and copyright notices with the image and configurator
  downloads, including for packs and themes.
- Put a licence line on new files copied from elsewhere, and keep theirs.

A lawyer should confirm:

- `libdrastouch.so` loads GPL code (`drastic-save.c`, `bird-save.h`) into the
  closed DraStic. Whether that needs a linking exception or a separate design.
- RetroArch (GPL-3.0-or-later) loading cores with non-commercial terms.
- How far copyright covers code written with AI tools, which limits what the
  GPL can enforce against a copier.

## Verified — current component and selection evidence

At the baseline above, the source-input projection accepted native, full and
multilib with UI resources `en,es,fr`; it kept all three fixed recipes distinct.
The split plan `movies,music,sys-pce` requested two pack identities
(`mpv` once and `core-beetle-pce-fast`) but three route permissions. That is
read-only plan evidence, not an independently installed SYSTEM.

A clean Debian ARM64 cross-build of the locked Beetle PCE Fast source
(`7e9b257b8a59`) used the BirdOS generated option table and locked .info.
QEMU Cortex-A53 user mode loaded the stripped ELF
(`1e3cb0756ca83fc06bc5fbf2c15582bc934d333b07ca6ad5614864f44e63e488`)
and reported Libretro ABI 1 and library metadata. This is not the Buildroot
SDK or a gameplay test. The catalog writer emitted a 598,016-byte v20 pack
(`12341d777a73866ff9a858364d990c1641649ee18f2791e64eafec3b9d060341`).
The actual pack bytes passed signed host staging, interrupted retry, activate,
revert, accept and exact-byte repair. Accepted removal kept the save and
ext4 image; a separately emitted v22 pack restored the route without changing
either. Boot and SYSTEM were stand-ins with throwaway keys and host
directories for the signed paths. No target boot or physical durability
is implied by this result.

**Verified (virtual media, separate test):** QEMU 10.0.13 TCG with Debian
Linux 6.12.121 staged the same ARM64 pack as opaque bytes on 128 MiB FAT32
and 384 MiB exFAT images, with a real 256 MiB ext4 file on DATA. It repeated
the cases independently with the x86-64 pack. For each pack: a post-runtime
cut (plus a second cut during retry) returned to v1; a post-activation cut
left v20 selected; and interrupted selector repair recovered v20. The
512, 1,024 and 2,048 MiB guest cases retried and retired cleanly after
verifying only a FAT dirty-bit change. Read-only checks and final FAT/exFAT
checks passed. The full ext4 file, a save and an unknown user file stayed
byte-identical. The Debian guest did not boot birdOS or mount the pack for
gameplay. A separate ARM64-pack case filled the exFAT volume to at most
128 KiB free: preflight left the base selected and published no complete or
partial release tree. Deleting only the expendable filler let the same
bundle activate, with the pack and user files verified. This is not
SD-controller power-loss evidence or proof for fragmented modern SYSTEM.

## Proposed recovery comparison

| Approach | What it covers | What it cannot establish |
| --- | --- | --- |
| One-use preselection | An already consumed trial returns to the retained base on the next boot; candidate services do not own the fallback pointer. Limit durable work to explicit acknowledgement outside the ordinary boot path. | Failure before the consumer executes, common loader/media damage, and whether power loss preserves the handoff. A watchdog reset is not evidence that the known-good OS was selected. |
| Permanent duplicate slots | Can isolate most payload writes and support repeated trials if a reliable selector exists. Compare temporary peak space and each filesystem write first. | Does not protect a damaged shared prefix or data writer. Adds permanent space and a new activation contract; not proposed for production. |
| Stop and recover offline | Existing fail-closed behavior keeps staged data and verified payloads distinct; exact retained release bytes can repair supported damage without the original download. | Without a verified selector/committed base, no safe automatic guess; operator intervention may still be necessary. |

Keep the original raw prefix and accepted [layout](OFFLINE_UPDATE.md#compatibility-matrix-what-changes-without-reflashing).
Test stops before consumption, during filesystem metadata changes, after
consumption before Linux, after Linux before required mounts and drivers,
after first menu frame, during the selected provider's readiness, and
during acknowledgement and cleanup. Test a repeated cut and missing
selector directory separately. A menu frame is not acceptance: require the
same release's input, data and required provider readiness. Report each
missing driver/app or ambiguous identity as failed, not a successful boot.
If neither selector nor independently committed identity is valid, stop
and use verified offline repair. See [trial data](DATA_V1.md#trial-writes-and-automatic-recovery-experiment-only).
Don't add polling, verification or writes to ordinary boot solely for trials.

**Physical gates:** matched kernel/DTB and safe-mode B rollback on a spare
card only if approved; cold first light/input/sound on matched releases;
repeated SD cuts around selector and save writes, fragmentation and ENOSPC;
real legacy/imported saves and changed Dreamcast cards across provider
restore; actual peripheral readiness. Compare latency first, then memory,
battery and storage. VM or host results cannot substitute for these.
