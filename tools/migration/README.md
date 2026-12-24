# Desktop migration utility (experimental)

**Replaced by the [converter](../../docs/CONVERTER.md)**, which works without Linux tools. This prototype stays until
what only it knows has moved there. Don't add to it.

The goal is a reversible, mostly automatic migration between H700 firmware
families, eventually including installation. This initial desktop prototype
works on **disposable card-directory projections and simulated regular-file
images**, not physical disks.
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
  backup mechanics. birdOS is the default destination; a conservative
  KNULLI reverse-content adapter is available as a separate preview/apply
  command without rewriting the backup manifest or objects.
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
- For large quiescent projections, restore indexes each touched directory
  before publication and reconciles its expected names, entry identities
  and metadata afterward. It still checks each exact file, verifies bytes
  and publishes with no replacement. Detected namespace changes stop
  further copies and make the result unverified; this is not a filesystem
  lock or a guarantee about concurrent live writes. Callers must check
  `namespace_verified` and `all_mapped_files_verified`, not interpret an
  ordinary report as installation approval. The staged image workflows
  refuse publication on an unverified result; the desktop holds follow-up
  save/favorites imports until a clean retry.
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
| PaperPlane menu | [Pinned menu data template](https://github.com/PaperPlaneOS/paperplane-menu/blob/180538abfb30188631dcec55fad827ab7491290d/frontend/templates/games-readme.txt.in), [v0.1.0 OS architecture](https://github.com/PaperPlaneOS/paperplane/blob/c056c46c974363c6fb807107eee2e76b04d6cb8e/docs/architecture.md) | Menu-specific `PaperPlane/settings.txt` with `Roms`; `Bios`, `Saves`, boxart/video and screenshots. Other frontends may choose different locations; the v0.1.0 README listed RG34XXSP as in testing. |
| MinUI | [Pinned data layout](https://github.com/shauninman/MinUI/blob/dbf89435a5179788418ff3573042cf9c7e75d9e0/skeleton/BASE/README.txt), [rg35xxplus launcher](https://github.com/shauninman/MinUI/blob/dbf89435a5179788418ff3573042cf9c7e75d9e0/skeleton/SYSTEM/rg35xxplus/paks/MinUI.pak/launch.sh) | Family-specific launcher/userdata markers; `Roms/Display Name (TAG)` classified by reviewed alias of TAG, not display name. `Bios`, `Saves`, collections and userdata. |
| NextUI | [Pinned H700 launcher](https://github.com/LoveRetro/NextUI/blob/b6ec1343c0a2636ddaf2502fde52cff237c67377/skeleton/SYSTEM/h700/paks/MinUI.pak/launch.sh) | Shared MinUI-family layout; generic marker is only a hint; explicit selection required. Exact device/release support is not established. |
| plorpOS on BaseOS | [Pinned H700 install guide](https://github.com/thwonp/plorpOS/blob/bc1a73f9fd3f5dcb91a2e1f6dff33f65b4980b62/docs/install-h700.md), [data layout](https://github.com/thwonp/plorpOS/blob/bc1a73f9fd3f5dcb91a2e1f6dff33f65b4980b62/README.md) | `plorpOS/`, `Roms`, `Saves` markers; `Bios`, `Music`, `Audiobooks`, .media, userdata. No inference about default core compatibility across releases. |
| Stock and other CFWs | [Anbernic firmware listing](https://win.anbernic.com/download/586.html) names versions and sizes but not a confirmed storage schema. | Unknown; preserve all regular source files without automatic restore. Generic ROM/saves labels are not identification. |

Different firmware revisions and dual-card setups are not interchangeable.
Do not infer firmware from a generic `roms` folder. Ambiguous markers stop
explicit override until the intended volume is isolated. A single projected
data volume is the current restore input; physical partition discovery and
automatic cross-volume restoration are not implemented. Read-only marker
detection is not proof of the last mounted volume.

For KNULLI, the read-only dual-card evidence probe uses the exact boot
contract at [57afa662's RG34XX-SP boot config](https://github.com/knulli-cfw/knulli-linux/blob/57afa662009641d181f57241bcc480119b131530/board/allwinner/h700/rg34xx-sp/knulli-boot.conf#L1-L17),
[sharedevice parser and branches](https://github.com/knulli-cfw/knulli-linux/blob/57afa662009641d181f57241bcc480119b131530/board/fsoverlay/etc/init.d/S11share#L20-L35)
and [same-disk internal next partition](https://github.com/knulli-cfw/knulli-linux/blob/57afa662009641d181f57241bcc480119b131530/package/system/knulli-scripts/scripts/knulli-part#L17-L32):
```sh
python3 tools/migration/knulli_share.py scratch/sd1.img scratch/sd2.img --workdir scratch/private
```
Explicit `INTERNAL` selects the verified partition immediately after
the actual SD1 boot partition, not the first SHARE label. `DEV <FSUUID>`
requires an exact unique filesystem UUID on the presented SD2. Both
must have the exact KNULLI data marker. Missing, conflicting or duplicate
evidence, `ANYEXTERNAL`, unsupported layouts and device/network/RAM
modes stop rather than falling back to stale internal progress. This
probes configured intent, not proof of the last successful runtime mount.
Two normal fixture cards hold same-named saves with different bytes; the
read-only selector identifies the active extent without rewriting either
card. The simulated KNULLI card-pair workflow then takes the same exact
selection evidence, verifies the active image/partition/extent again
before backup, and must preserve **both** presented source-role images
before staging a new target:
```sh
python3 tools/migration/simulate_knulli.py scratch/sd1.img scratch/seed-card.img     EXPECTED_SEED_SHA256 scratch/pair-backup scratch/new-card.img     --sd2 scratch/sd2.img --workdir scratch/private
python3 tools/migration/simulate_knulli.py verify-backup scratch/pair-backup --workdir scratch/private
```
Active data is classified and migrated; inactive same-path progress is
retained only in its verified original raw image. The selected active
raw file is reused, not duplicated. A role receipt binds both source
hashes, active SHARE evidence and the active card data manifest, and is
rechecked before publication. Missing/ambiguous share or incomplete
inactive backup prevents any target output. No cross-card save/state
merge or last-boot claim. Back up both source cards before any eventual
destructive operation; selected-files migration and whole-source backup
are separate guarantees.

## Run on a simulated card

Commands are usable independently or from the optional Tkinter desktop UI; no destructive
operation is part of this prototype:

```sh
python3 tools/migration/migrate.py detect scratch/old-card
python3 tools/migration/migrate.py plan scratch/old-card
python3 tools/migration/migrate.py backup scratch/old-card scratch/verified-backup
python3 tools/migration/migrate.py verify scratch/verified-backup
python3 tools/migration/migrate.py restore scratch/verified-backup scratch/prepared-birdos-data
python3 tools/migration/desktop.py
```

The desktop wizard is local: inspect source, specify a new backup, verify,
then restore to a separate prepared target.
It can also preview positive installation choices from the verified backup:
```sh
python3 tools/migration/migrate.py recommend scratch/verified-backup
```
The result reads the same current `site/catalog.json` as the configurator,
reports its SHA-256, observed system/media options, deduplicated shared
card parts and dependencies, required BIOS file names found or missing,
and hidden/untested or unsupported choices. Download availability is
only what the catalog declares, not authorization or authentication.
It makes no negative selections and never deselects an unobserved
capability or changes the user's config. It gates restore on the exact
verified backup and reports retained data and conflicts. The desktop UI
needs Tk and a graphical display; the cloud verification is headless.

For a compatible battery-save migration, explicitly supply the target
release's reviewed route file in the simulated projection. Preview before
apply; the existing importer checks ROM/provider compatibility and never
overwrites differing saves. For KNULLI favorites, the preview resolves
only exact system-relative gamelist paths to restored, hash-matching game
files; conflicting/existing differing favorites stay untouched. Custom
collections remain preserved.
```sh
python3 tools/migration/migrate.py save-import scratch/verified-backup scratch/prepared-birdos-data path/to/core-routes.tsv
python3 tools/migration/migrate.py save-import scratch/verified-backup scratch/prepared-birdos-data path/to/core-routes.tsv --apply
python3 tools/migration/migrate.py favorites scratch/verified-backup scratch/prepared-birdos-data
python3 tools/migration/migrate.py favorites scratch/verified-backup scratch/prepared-birdos-data --apply
```

KNULLI favorite syntax is source-verified against its
[pinned EmulationStation](https://github.com/knulli-cfw/batocera-emulationstation/tree/10834d004ec3de0808703b46220b6a8574d53218):
`roms/<system>/gamelist.xml` or the per-system configured gamelist,
`./relative-rom.ext` against that system root (or exact
`/userdata/roms/<system>/...` card namespace), and exact
`<favorite>true</favorite>`. Existing differing favorites are a report,
not an implicit merge. No source route authentication is supplied by
the desktop adapter; the eventual release integration must verify the
actual signed target before offering compatible save migration.

For read-only layout inventory on ordinary regular image files (Linux
util-linux):
```sh
python3 tools/migration/layout_probe.py scratch/card.img
```
It reports MBR/GPT and filesystem geometry/labels without assuming
firmware from a label. No mounts, raw devices, or data writes.

A separate regular-file simulation driver uses mtools/dosfstools to
project a small unpartitioned FAT image, verify the backup before
creating a staged copy of a known simulated seed, restore and read back
all projected bytes, check filesystem consistency, and publish a new
output without overwriting. It verifies that the original source and
seed have not changed:
```sh
python3 tools/migration/simulate_image.py scratch/source.img scratch/seed.img     EXPECTED_SEED_SHA256 scratch/backup scratch/new-output.img
```
Caller-supplied seed hash checks bytes only, not release authenticity.
This is **not** a production flasher or partitioned birdOS image handler.
Conflicts or failed restore prevent output publication, with verified
backup kept for retry.

The regular-file **partitioned** simulation also supports small normal
MBR/GPT fixtures with a uniquely recognized FAT32/ext4/exFAT source
data partition and a uniquely marked birdOS FAT32 or fresh exFAT target
data partition. Supported paths are FAT32→FAT32 and FAT32/ext4/exFAT→exFAT;
other combinations stop without output:
The optional desktop wizard's **Rehearse whole-card migration…** action
uses these same regular-image backends. Choose a known single-data source,
or configured KNULLI SHARE with SD1 and SD2 if present; give a prepared
seed image and its independently reviewed SHA-256, then select a new
backup directory and new output image. The seed digest checks bytes, not
production authenticity. The app confirms the simulation before
creating anything and selects the backup for further review only after
the backend verifies the new image and original escrow. It never flashes
a physical card and never auto-merges inactive saves.

```sh
python3 tools/migration/simulate_card.py scratch/source-card.img scratch/seed-card.img     EXPECTED_SEED_SHA256 scratch/backup scratch/new-card.img
```
This uses the same content-backup, original-image escrow, filesystem
projection and restore engine on private data extents, stages only a
new regular-file seed copy, and verifies that every byte outside the
target data extent (including its boot partition, raw prefix and
partition table) remains unchanged. For a fresh exFAT target, it reuses
the existing provisioning `image.exfat` builder for actual partition
offset and both boot-region checksums, then independently checks the
result's filesystem and exact projected file bytes/names. This verifies
ordinary synthetic ext4 KNULLI→exFAT and exFAT KNULLI→exFAT whole-card
paths without claiming the seed filesystem's original metadata is
preserved. Timestamps and DOS attributes are not reproduced by the
fresh exFAT build; raw original image escrow retains the source bytes. The verified local backup retains the **complete original image** in
`source.img` and publishes `card-backup.json` last, binding source bytes,
selected partition geometry and the exact content manifest. Verify the
full escrow independently:
```sh
python3 tools/migration/simulate_card.py verify-backup scratch/backup
```
Other source partitions are preserved byte-for-byte in that original
image but their files are not classified by the selected data adapter. It
does not replace a loader or authenticate a production image.
Ambiguous/no markers, incomplete backup, conflicts and unsupported
geometry stop output publication. Keep the original whole source card.
FAT modification times are preserved at filesystem precision where
mtools supports it; byte readback is the integrity contract.

To inspect the files in other retained source volumes after a successful
simulated whole-card or KNULLI pair backup, run the **read-only** inventory
against the verified backup, not a different card:
```sh
python3 tools/migration/inventory_volumes.py scratch/pair-backup --workdir scratch/private
```
It checks the complete raw backup receipt(s), projects each supported
FAT/ext4/exFAT partition privately, and records the original role, actual
partition number, geometry, filesystem UUID, extent SHA-256 and original
relative file paths, sizes, hashes and categories. The selected data extent
is marked separately; no target path or merge is proposed for inactive
volumes. Identical filenames in different volumes remain separate
records, even where their bytes differ. Unknown firmware is inventoried
without guessing categories; unsupported/unreadable filesystems explicitly
have no complete file inventory claim. Nonregular metadata is reported,
not recreated. Every archived source image is rechecked before returning
the report. The verified original raw images remain the complete recovery
reference, and this inventory does not authorize a physical flash or
inactive-save import. The optional desktop wizard's **Inspect retained
card volumes…** button invokes the same read-only inventory on the
currently verified backup, with a separate private workspace. Save the
full JSON to retain the exact per-volume identities. **Preview volume
recovery…** lets you select an inventoried volume and a separate new
folder. **Recover reviewed volume** remains disabled until the
matching preview succeeds, and the backend repeats all verification at
apply. No files are merged into an active installation. The equivalent
explicit CLI action follows.

To retrieve one explicitly reviewed original volume into a new separate
directory, use its role, actual partition number, and extent SHA-256
from that inventory:
```sh
python3 tools/migration/recover_volume.py scratch/pair-backup scratch/old-share \
  --workdir scratch/private --role SD1 --partition 3 --extent-sha256 <inventory-sha256>
# After reviewing the preview, repeat with --apply.
```
The complete backup is verified before projection and again around
recovery. The extracted extent must match the selected inventory digest.
Recovery reuses the verified original-tree publisher rather than the
active SHARE migration adapter. Existing output directories are
refused; retry to a new directory if an operation fails. Original
regular filenames and bytes remain separate even when another volume
contains the same path. Held or nonregular metadata is reported and
the original raw archive remains the recovery authority. This is not
a physical disk restore or a provider save import.

For the reverse route to a prepared KNULLI data projection, a complete
reviewed collection can be published after its games have been restored
with the existing content adapter:
```sh
python3 tools/migration/migrate.py collections-knulli scratch/verified-backup scratch/knulli-target
# Review the proposed collections; repeat with --apply to publish new files.
```
This reuses exact game identities and existing target folders. A missing,
changed, duplicate or ambiguous game holds the entire collection. Native
custom and filtered collection name collisions, built-in or incompatible
names, and differing existing target files are kept rather than replaced.
Only MinUI or KNULLI collection records with reviewed source paths are
eligible. The original backup stays unchanged. The native KNULLI format
is established by the pinned [writer at lines 333–356](https://github.com/knulli-cfw/batocera-emulationstation/blob/10834d004ec3de0808703b46220b6a8574d53218/es-app/src/CollectionSystemManager.cpp#L333-L356),
[collection filename discovery at lines 1437–1454](https://github.com/knulli-cfw/batocera-emulationstation/blob/10834d004ec3de0808703b46220b6a8574d53218/es-app/src/CollectionSystemManager.cpp#L1437-L1454)
and [root/user paths](https://github.com/knulli-cfw/batocera-emulationstation/blob/10834d004ec3de0808703b46220b6a8574d53218/es-core/src/Paths.cpp#L48-L51).
File references retain the source order, but the frontend's default
sort may differ. The adapter deliberately does not change
[collection activation settings](https://github.com/knulli-cfw/batocera-emulationstation/blob/10834d004ec3de0808703b46220b6a8574d53218/es-app/src/CollectionSystemManager.cpp#L386-L395),
scraped artwork, display names or the birdOS runtime. Enable the new
collections in KNULLI if needed. This is host-only target projection
evidence, not a physical firmware interoperability test.

For current MustardOS Pickles progress, review the raw persistent-memory
identities before any import:
```sh
python3 tools/migration/migrate.py pickles-preview scratch/verified-backup scratch/birdos-target scratch/core-routes.tsv
```
This read-only review requires one selected verified muOS projection.
It matches a live `.srm` or `.rtc` to its exact original ROM parent and
stem, verified raw save length and CRC sidecar, exact restored ROM
bytes, and the existing target route's core identity. It uses the
existing save importer's route grammar and provider aliases rather than
a second provider resolver. Missing or changed checksums, ambiguous
ROMs, differing target bytes and providers are held. Other state files,
rotated backups, legacy saves, core-owned files and Pickles metadata
remain in the original backup. A reviewable record is not an automatic
import, a core-build compatibility decision, or release authentication.

For an explicitly prepared, quiescent birdOS v1 DATA projection, use
the existing save owner's additional conflict review and publication:
```sh
python3 tools/migration/migrate.py pickles-import scratch/verified-backup scratch/birdos-target scratch/core-routes.tsv
# Review the result; repeat with --apply --expected-plan PLAN_SHA256
# from that exact preview to publish only matching raw memory saves.
```
The desktop bridge stages only reviewable raw Pickles objects in a
private directory for the existing importer. It requires that importer's
planned destination to equal the exact reviewed game destination; its
normal cross-owner conflict, no-replace, readback and retry behavior
remain in control. Before applying, the bridge rechecks selected source
and target ROM identities, source checksums, route and namespace. It
does not stage any rotated copies, legacy muOS progress or save states.
The optional desktop **Preview Pickles saves** and **Apply Pickles
saves** controls use this exact plan digest; changed candidates or routes
require a new preview. Legacy save review is a separate action.

This host-only path does not demonstrate that a real handheld/core
will consume the resulting raw bytes; matching core provider is not
proof of identical memory serialization semantics across versions.

Source-backed at [Pickles paths](https://github.com/MustardOS/frontend/blob/4968ac87a4884324b5c295174a537d356ac9ff1a/retro/core/paths.h#L6-L10),
[core and exact content parent](https://github.com/MustardOS/frontend/blob/4968ac87a4884324b5c295174a537d356ac9ff1a/retro/core/core.c#L210-L248),
[raw memory regions and path construction](https://github.com/MustardOS/frontend/blob/4968ac87a4884324b5c295174a537d356ac9ff1a/retro/state/persistent.c#L550-L605),
and [CRC/length sidecar format](https://github.com/MustardOS/frontend/blob/4968ac87a4884324b5c295174a537d356ac9ff1a/retro/state/persistent.c#L153-L181).
The sidecar's source inode and time are not portable to a projected
backup; only its content CRC and length are used alongside the
verified SHA-256. [MustardOS storage binding](https://github.com/MustardOS/internal/blob/0cab6b2dd8c062b678bc1f99b4556668c58bebd6/script/device/bind.sh#L245-L277)
may use SD2 rather than SD1. This command does not infer last active
storage or combine stale copies. No physical device operation.

For MinUI and NextUI, a raw save is named in a flat system-tag
directory, not by its historical core. The read-only review identifies
the current stock launcher and exact source ROM filename, but requires
a separate explicit declaration of the core that actually made the save:
```sh
python3 tools/migration/migrate.py minarch-preview scratch/verified-backup scratch/birdos-target scratch/core-routes.tsv
# After confirming the historical provider, repeat with e.g. --source-core GB=gambatte.
```
The initial reviewed path is a plain full-ROM-name `.sav` or `.rtc`
under `Saves/<TAG>` for the pinned rg35xxplus MinUI or H700 NextUI
stock launcher. A current stock script and present core binary are
evidence of current configuration, not proof of the previous writer.
The user-declared historical provider must agree with that evidence
and the target route. Override launchers with unreviewed bytes do not
fall back to stock. Duplicate basenames within a tag, playlist/archive
alternate names, differing games or saves, and other formats are
retained. In particular NextUI's `.srm` can be compressed or raw;
this review does not guess its format or decompress it. No save is
published by this command.

For a prepared, quiescent birdOS v1 DATA projection, the confirmed raw
candidates can then be reviewed by the same owner publisher used for
Pickles:
```sh
python3 tools/migration/migrate.py minarch-import scratch/verified-backup scratch/birdos-target scratch/core-routes.tsv --source-core GB=gambatte
# Repeat with --apply --expected-plan PLAN_SHA256 from the exact review.
```
The desktop wizard exposes the same sequence: **Inspect MinUI-family
saves**, **Confirm writers and preview…**, then **Apply MinUI saves**
only after the exact plan is reviewed. Confirm only tags for which
you know the historical writer; the stock launcher name is not
automatic permission to copy.

Only raw verified full-name candidates are privately staged for the
existing save importer, converting the filename extension from
`.sav` to `.srm` (not converting the bytes). Exact owner destination
and SHA must match the review; stale plans and conflicting progress
are not overwritten. No compressed, ambiguous, historical or state
files are staged. The user declaration is still not proof of identical
memory semantics across core versions.

MinUI source: pinned [raw SRAM/RTC filename and reads/writes](https://github.com/shauninman/MinUI/blob/dbf89435a5179788418ff3573042cf9c7e75d9e0/workspace/all/minarch/minarch.c#L385-L475),
[tag save directory](https://github.com/shauninman/MinUI/blob/dbf89435a5179788418ff3573042cf9c7e75d9e0/workspace/all/minarch/minarch.c#L2938-L2945),
[custom launcher priority](https://github.com/shauninman/MinUI/blob/dbf89435a5179788418ff3573042cf9c7e75d9e0/workspace/all/common/utils.c#L75-L107),
and [GB stock launcher](https://github.com/shauninman/MinUI/blob/dbf89435a5179788418ff3573042cf9c7e75d9e0/skeleton/SYSTEM/rg35xxplus/paks/Emus/GB.pak/launch.sh).
NextUI source: pinned [save formats and raw/optional compressed writer](https://github.com/LoveRetro/NextUI/blob/b6ec1343c0a2636ddaf2502fde52cff237c67377/workspace/all/minarch/ma_saves.c#L19-L103),
[alternate archive/game names](https://github.com/LoveRetro/NextUI/blob/b6ec1343c0a2636ddaf2502fde52cff237c67377/workspace/all/minarch/ma_game.c#L19-L74),
and [H700 GB stock launcher](https://github.com/LoveRetro/NextUI/blob/b6ec1343c0a2636ddaf2502fde52cff237c67377/skeleton/SYSTEM/h700/paks/Emus/GB.pak/launch.sh).
Only fixed launcher content hashes and provider names are retained
as source evidence, not upstream implementation code. These are host
projection checks, not actual handheld or core-build compatibility.

PaperPlane's nested game-local media are also reviewed from the
verified source object store. The pinned
[media index contract](https://github.com/PaperPlaneOS/paperplane-menu/blob/180538abfb30188631dcec55fad827ab7491290d/src/features/media_index.h#L2-L15)
and [candidate precedence](https://github.com/PaperPlaneOS/paperplane-menu/blob/180538abfb30188631dcec55fad827ab7491290d/src/features/media_index.c#L28-L35)
select picture, clip, label and indexed screenshot independently in
the same ROM directory. The report records selected and alternate
objects with exact hashes; case-equivalent winning ties and multiple
ROMs with a matching stem are retained as ambiguous. Unassociated
media is explicitly retained. ASCII case matching is used without
guessing locale-specific non-ASCII equivalence. No media is decoded
or installed, and target runtime support is not implied.

To preview original organization and artwork relationships:
```sh
python3 tools/migration/migrate.py metadata scratch/verified-backup
```
The desktop wizard exposes the same verified-backup-only preview with
local report export. The KNULLI adapter reuses the pinned EmulationStation
[custom collection reader](https://github.com/knulli-cfw/batocera-emulationstation/blob/10834d004ec3de0808703b46220b6a8574d53218/es-app/src/CollectionSystemManager.cpp#L1169-L1186)
for exact ordered card path references, and its
[metadata fields](https://github.com/knulli-cfw/batocera-emulationstation/blob/10834d004ec3de0808703b46220b6a8574d53218/es-app/src/MetaData.cpp#L49-L69)
and [game-list root resolution](https://github.com/knulli-cfw/batocera-emulationstation/blob/10834d004ec3de0808703b46220b6a8574d53218/es-app/src/Gamelist.cpp#L163-L177)
for normal artwork/video/manual path references. MinUI uses the exact
[pinned Collections and display map format](https://github.com/shauninman/MinUI/blob/dbf89435a5179788418ff3573042cf9c7e75d9e0/skeleton/BASE/README.txt#L192-L207).
The proposal keeps list order, duplicate/unresolved rows, source metadata
and asset object hashes, canonical logical game routes and the original
game identity. Paths refer only to the verified inventory; no host absolute
path is opened. Unknown syntax and non-game entries are held. No collection,
artwork or display-map metadata is installed into a birdOS runtime that has
not yet implemented a matching schema. Future target adapters can consume
the portable relationship report only after matching restored game and
asset bytes. The original lists, artwork, metadata and unmatched objects
remain in backup.

**Verified source / host:** CoverPlayer (KNULLI stable and test launchers)
uses separate [XDG state roots](https://github.com/heilmic/CoverPlayer/blob/350dd4ecf15dd745f56399abdcd2982cf74ac353/packaging/knulli/CoverPlayer.sh#L8-L11)
and [test root](https://github.com/heilmic/CoverPlayer/blob/350dd4ecf15dd745f56399abdcd2982cf74ac353/packaging/knulli/CoverPlayer-Test.sh),
with [SDL's organization/application suffix](https://github.com/libsdl-org/SDL/blob/release-2.32.10/src/filesystem/unix/SDL_sysfilesystem.c#L281-L324).
Its [state writer](https://github.com/heilmic/CoverPlayer/blob/350dd4ecf15dd745f56399abdcd2982cf74ac353/src/persistence/file_progress_store.cpp#L13-L35),
[collections and bookmarks](https://github.com/heilmic/CoverPlayer/blob/350dd4ecf15dd745f56399abdcd2982cf74ac353/src/persistence/file_progress_store.cpp#L65-L123)
and [progress versions 1–3](https://github.com/heilmic/CoverPlayer/blob/350dd4ecf15dd745f56399abdcd2982cf74ac353/src/persistence/file_progress_store.cpp#L153-L205)
are represented by a read-only preview. The application uses the exact
[track path as media identity](https://github.com/heilmic/CoverPlayer/blob/350dd4ecf15dd745f56399abdcd2982cf74ac353/src/app/application.cpp#L814-L820).
Match only verified `/userdata/` inventory paths, retain decimal positions,
completion, bookmark ordering, language and collection roots, and keep
the two profiles separate. An existing v2 collection file takes precedence
even when empty. Unmatched/external tracks, unreviewed rows, and app state
are explicitly held. The default `audiobooks/` MP3 and cover bytes map to
`MEDIA/LISTEN/audiobooks/`; this does not install CoverPlayer, validate audio
decoding, or translate player state to a different app. Application state
is recoverable from its original verified objects. The ext4 SHARE simulation
checks exact audio restoration to a separate target and unchanged source
image and backup. muOS storage-role resolution and actual destination player
compatibility require separate review.

A first reverse-content adapter can reuse the same verified backup
without changing its stored mapping. It matches canonical game systems
to a unique existing KNULLI system directory and maps portable games,
BIOS bytes and captures only; saves, settings, applications and other
unsupported content remain held.
```sh
python3 tools/migration/migrate.py retarget-knulli scratch/verified-backup scratch/prepared-knulli
python3 tools/migration/migrate.py retarget-knulli scratch/verified-backup scratch/prepared-knulli --apply
```
No implicit creation of missing platform folders, overwrite or migration
of progress into a different provider. Tests re-inventory the resulting
KNULLI projection and round-trip the exact portable files back into a
separate birdOS projection.

For settings, the first narrowly reviewed value is KNULLI's global
`audio.volume` saved in its current config, a 0–100 PulseAudio percentage
([KNULLI implementation](https://github.com/knulli-cfw/batocera-emulationstation/blob/10834d004ec3de0808703b46220b6a8574d53218/es-core/src/VolumeControl.cpp#L123-L136)).
The target [birdOS volume reader](../../kernel/rocknix/stock-root/bird-volume.sh)
uses corresponding percent semantics; this does not imply equal
acoustic loudness. Preview or explicitly apply only to a separate,
offline prepared birdOS STORAGE projection with marker `.bird-storage`:
```sh
python3 tools/migration/migrate.py settings-volume scratch/verified-backup scratch/prepared-storage
python3 tools/migration/migrate.py settings-volume scratch/verified-backup scratch/prepared-storage --apply
```
Only a wholly absent target configuration may be created; an existing
matching setting is unchanged, and a differing or otherwise existing
config is left untouched. High percentages receive a review cue. The
full source config remains verified in backup. Other firmware mixer
levels, brightness curves, device calibration and language preferences
are not assumed equivalent; settings on another volume are not covered
by a single data-volume backup.

To recover the original regular files, not translated firmware paths,
from the verified content backup, preview then explicitly apply into a
completely new directory:
```sh
python3 tools/migration/migrate.py recover-original scratch/verified-backup scratch/original-tree
python3 tools/migration/migrate.py recover-original scratch/verified-backup scratch/original-tree --apply
```
Recovery includes held saves, states, settings, applications, original
names, and empty directories. Regular file timestamps are preserved
where supported. Link/special metadata and unportable/case-equivalent
names remain reported in the backup; no link or special-file recreation,
no overwrite. For whole-card simulation the byte-exact original
`source.img` is separately available for filesystem-level recovery.

Additional cloud-verifiable filesystem adapters operate on standalone
small regular-file extents, not real disks:
```sh
python3 tools/migration/ext4_projection.py scratch/source-ext4.img scratch/projected-ext4
python3 tools/migration/exfat_projection.py project scratch/source-exfat.img scratch/projected-exfat
python3 tools/migration/exfat_projection.py build scratch/restored-data scratch/new-exfat.img --mib 64
```
The ext4 adapter uses read-only e2fsck/debugfs on a private copy and
publishes only verified ordinary projections; it is also used by
partitioned-image migration. Keep its JSON inventory
alongside the backup; nonregular entries are metadata-only, ACLs/xattrs,
directory timestamps and hard-link identity are not guaranteed. The
exFAT adapter reuses birdOS's existing `DataImage` and `fill` construction
path plus FATtools readback and independent fsck. It verifies complete
regular files and empty directories and refuses name collisions; DOS
attributes and modification times on exFAT are not preserved yet.
Physical device/filesystem writing and automatic multi-volume
classification are not part of this prototype. For production all
source volumes need a verified backup and explicit completeness gate
before any destructive operation.

Specify `--from rocknix` on plan/backup only when independently confirmed.
A backup must be a new directory, outside the source and target. Keep it
on trusted private storage; it can contain private settings and content.
Verification checks content integrity, not authenticity or rights to games,
BIOS or applications. Unsupported records include symlink metadata (not
followed), non-regular entries, and retained regular files with per-file
reasons. Do not erase an original just because a backup is readable: final
migration completeness and permissions are separate.

## Acceptance so far

Host-only tests exercise exact original file bytes, source-backed layout
generations, unknown firmware, source changes during migration, incomplete
backup, independent duplicate files, save/metadata retention, case
collisions, verified publication failure and retry, existing file
conflicts, and no source mutation. The integrated CLI tests verify
portable content first, then a known-compatible battery save and KNULLI
favorite from the backup after the original source is removed. Simulated
ordinary MBR/GPT FAT/exFAT/ext4 images test read-only layout inventory;
the unpartitioned FAT workflow verifies readback and publishes only a
new file image. No real device, release image or graphical display was
used. Separate regular exFAT/ext4 projection tests and complete source
image verification explicitly cover recoverability, not production
hardware or media metadata parity. Run:

```sh
python3 kernel/rocknix/tests/test-desktop-migration.py
```

**Next integration:** read-only physical partition recognition (including
multiple cards), version-specific source/target adapters and choice
generation, exact authenticated target route selection, additional source
save and favorites adapters, scraped metadata and collections conversion,
partitioned image staging using verified release artifacts, then platform-specific direct FAT/exFAT/actual
disk writing only after owner review and physical validation. Save states,
app settings, network credentials, themes and executable applications
remain backup-only until compatibility and privacy are proven. Each additional destination needs reviewed target schemas and independently
tested round trips; no generic same-name merge.

### Physical installer review gate (proposed, not implemented)

Before any actual card replacement, independently verify a stable selected
removable-device identity and geometry, require the source to be
quiescent, preserve the full source or all source volumes with explicit
unsupported-media handling, and verify a backup stored outside that card.
The image must come from the existing signed release authority; metadata,
hashes embedded in a configurator or a caller digest alone cannot
authorize writing. Recheck identity before publication, verify bytes
afterwards, retain the complete original backup until the user has
confirmed their games and progress, and report any interrupted or
incomplete operation as repair-required. Test both full card restoration
and safe recovery on disposable images first; owner-reviewed physical
trials must validate media behavior, install/eject and failed-write
recovery. These are production acceptance gates, not claims from the
cloud simulations.

### Local scale rehearsal (host only)

The synthetic 10,000-file single-folder fixture uses 1 KiB non-executed
test payloads, repeated across 1,000 distinct objects. On this cloud
workspace the original CLI backed up 10,240,019 logical bytes in 3.025 s
(1,024,019 unique bytes plus the manifest; 1,001 objects), verified in
0.256 s and restored all 10,000 exact files in 107.993 s. Reusing the
same verified backup on a new target after adding a bounded namespace
index restored all 10,000 exact files in 31.596 s, with both namespace
and mapped-file verification true (about 3.4× faster). This is a single
matched host smoke comparison, not a controlled physical SD benchmark
or a claim that real ROM libraries compress by 90%. No bytes or checks
were skipped in the verified copy. The operation-count regression
independently verifies two enumerations of the large target folder
(initial and final), instead of one per file. A repeatable disposable
fixture is available:
```sh
python3 tools/migration/bench_restore.py --files 10000 --distinct 1000 --bytes 1024
```
