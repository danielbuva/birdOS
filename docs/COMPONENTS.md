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
