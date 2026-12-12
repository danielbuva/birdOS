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
overlay and full ROCKNIX wrapper resolve the same paths. Shared defaults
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
