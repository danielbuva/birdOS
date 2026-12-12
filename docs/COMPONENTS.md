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

The trial images still run the full pruned SYSTEM. Mount routing,
shared ELF and firmware dependencies and a measured minimal SYSTEM
are open. The signed selection controls file ownership only. It cannot
disable a binary still built into SYSTEM. Validate with the smallest
and largest sets, a missing provider, an add/remove/update cycle,
and first-use and repeat timings before accepting a split base.
