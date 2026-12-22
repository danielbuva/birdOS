# Desktop migration utility (experimental)

The goal is a reversible, mostly automatic migration between H700 firmware
families, eventually including installation. This initial desktop prototype
works on **disposable card-directory projections**, not physical disks.
It does not require administrator privileges, a network or a running
handheld. It never flashes, formats, repartitions, removes data, overwrites
different files, or uses the existing update trust path. No deployed
installer, release, real-card or handheld validation is claimed.

## Architecture

- A source adapter recognizes evidence and classifies data into a category
  and logical relative path. A separate destination adapter selects a
  reviewed target path. The versioned manifest preserves source identity,
  original file paths, categories, logical paths when known, planned
  destinations, byte counts, modification timestamps and SHA-256 hashes.
  This separation supports additional source/target pairs without changing
  backup mechanics. Only birdOS destination policy is implemented now.
- The core snapshots the input, makes a content-addressed copy outside it,
  checks each copy, rescans the source and publishes the manifest last.
  A backup with no complete verified manifest is never restorable.
  Distinct source paths retain identity even when their bytes are identical.
- Restore requires a verified backup and an existing supported birdOS
  `Bird/layout` marker. The current adapter must still approve every
  destination. It checks all backup objects before copying any file.
  Identical files become no-ops; different files, case/Unicode aliases,
  unsupported names and unreviewed data remain in the backup with a report.
  File publication is non-overwriting on the supported POSIX projection.
  Direct FAT/exFAT restore is not implemented: the prototype fails closed
  if its no-replace operation is unsupported.
- The existing [source save importer](../../kernel/rocknix/provision/import_os_saves.py)
  is the authority for compatible saves, matching ROM and provider from
  exact installed routes. The [data ownership contract](../../docs/DATA_V1.md)
  prohibits implicit state or save merges. This prototype does not invent
  a second provider resolver or activate old executable applications.
- The [configurator](../../configurator/README.md) already produces a
  planned portable image. The eventual installer should reuse its existing
  card-parts artifact and verified release checks, not create an alternate
  production trust mechanism. A checksum or configuration export alone
  does not authenticate an OS image. The release/flash boundary requires
  separate review, including device identity, exclusive open, verified
  external backup, image authentication, readback, interruption/recovery
  and target filesystem publication.

## Read-only source evidence

| Source | Verified source documentation | Initial adapter behavior |
| --- | --- | --- |
| birdOS | [DATA_V1](../../docs/DATA_V1.md) and [image layout marker](../../kernel/rocknix/provision/image.py) | Exact supported `Bird/layout` marker; games, BIOS, captures and known media categories may map. Save/state, settings and runtime data are preserved for review. |
| KNULLI | [Pinned game storage documentation](https://github.com/knulli-cfw/knulli.org/blob/314b26f1822c8531bed8a9cea72028b229b4436e/docs/play/add-games/game-storage.md) | `system/knulli.conf` is a distinctive marker; SHARE/SD2 data root contains `roms`, `bios`, `saves`, `system`, `screenshots`, `themes`. Earlier versions may use different markers. |
| muOS | [Pinned storage documentation](https://github.com/MustardOS/mustardos.github.io/blob/a8136b3f8056c3148cc63768c7460d0b36187a03/docs/infrastructure/storage.md), [existing legacy importer](../../kernel/rocknix/provision/import_os_saves.py) | Legacy `MUOS/save/file`, or current `MUOS/pickles` and `MUOS/wasabi`; BIOS under `MUOS/bios`. Source metadata, settings, saves and states are retained; system configuration may be on a different volume. |
| ROCKNIX | [Pinned H700 RetroArch settings](https://github.com/ROCKNIX/distribution/blob/3e4ee5852e6ca5ea73a38369d2639fad2262648b/projects/ROCKNIX/packages/emulators/libretro/retroarch/sources/H700/retroarch.cfg#L659-L711), [upstream game storage](https://rocknix.org/play/add-games/) | `roms`, `roms/bios`, content-adjacent saves, separate RetroArch states; .config directories alone are not unique, so report hint and require explicit source selection. |
| Stock and other CFWs | [Anbernic firmware listing](https://win.anbernic.com/download/586.html) names versions and sizes but not a confirmed storage schema. | Unknown; preserve all regular source files without automatic restore. Generic ROM/saves labels are not identification. |

Different firmware revisions and dual-card setups are not interchangeable.
Do not infer firmware from a generic `roms` folder. Ambiguous markers stop
explicit override until the intended volume is isolated. A single projected
data volume is the current input; physical partition discovery and
cross-volume pairing are not implemented. Read-only marker detection is not
a claim of hardware/filesystem layout validation.

## Run on a simulated card

Commands are usable independently or from a desktop UI; no destructive
operation is part of this prototype:

```sh
python3 tools/migration/migrate.py detect scratch/old-card
python3 tools/migration/migrate.py plan scratch/old-card
python3 tools/migration/migrate.py backup scratch/old-card scratch/verified-backup
python3 tools/migration/migrate.py verify scratch/verified-backup
python3 tools/migration/migrate.py restore scratch/verified-backup scratch/prepared-birdos-data
```

Specify `--from rocknix` on plan/backup only when independently confirmed.
A backup must be a new directory, outside the source and target. Keep it
on trusted private storage; it can contain private settings and content.
Verification checks content integrity, not authenticity or rights to games,
BIOS or applications. Unsupported records include symlink metadata (not
followed), non-regular entries, and retained regular files with per-file
reasons. Do not erase an original just because a backup is readable: final
migration completeness and permissions are separate.

## Acceptance so far

Host-only tests exercise exact original file bytes, two firmware layout
generations, unknown firmware, source changes during migration, an
incomplete backup, independent duplicate files, save/metadata retention,
case collisions, verified publication failure and retry, existing file
conflicts, and no source mutation. Run:

```sh
python3 kernel/rocknix/tests/test-desktop-migration.py
```

**Next integration:** read-only physical partition recognition (including
multiple cards), version-specific source/target adapters and choice
generation, existing compatible battery save importer, explicit favorites
and scraped metadata conversion, safe regular-file image staging using
verified release artifacts, then platform-specific direct FAT/exFAT/actual
disk writing only after owner review and physical validation. Save states,
app settings, network credentials, themes and executable applications
remain backup-only until compatibility and privacy are proven. Both
directions need reviewed target schemas and independently tested round
trips; no generic same-name merge.
