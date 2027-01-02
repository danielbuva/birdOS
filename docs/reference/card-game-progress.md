# Card reference: game progress

**Source-verified, 2027-01-02.** Checked against main `3fbd0da5` and
the merged review tree. This is a preservation and interoperability
reference, not a new storage schema. No card, commercial ROM, existing
save or device was used. Provider bytes not specified by the reviewed
source are opaque; knowing a filename or size is not proof that a core
can load its contents.

## Names, owners and compatibility

In the paths below, DATA is the data partition root (normally
`/storage/bird-data`), STORAGE is the writable system profile (normally
`/storage`), and `<title>` is the canonical ROM-relative path including its
extension, such as `GB/Shelf/Example.gb`. Inside that title directory,
`NAME` is the ROM basename without its last extension, e.g. `Example`.
Preserve full paths, names, bytes, times and unfamiliar sidecars. Two
titles with the same stem or two different providers are not automatically
the same save. The selected player's directories may be mounted over
the usual paths; see [player storage](../PLAYERS.md#how-it-works).

| Path, relative to DATA unless noted | Meaning and owner | Reader or migration obligation |
| --- | --- | --- |
| `Bird/state/save-profile` | ASCII text `bird-saves-v1` plus LF; provisioner selects the v1 layout. | Absent retains the legacy layout; an unknown version is not a request to import, convert or enable anything. |
| `Saves/<core>_p2/<title>/NAME.srm` | Core cartridge save memory, written through the frontend. Opaque payload; size and possible provider framing depend on the core, and a libretro stream may be compressed. | Exact provider/ROM context, preserve unknown sidecars; a read error is not absence. Never infer compatibility from the suffix. |
| `Saves/<core>_p2/<title>/NAME.rtc` | Core clock memory; written by frontend, opaque and distinct from battery bytes. | Preserve with its corresponding cartridge file, including when no clock API is supported by a new core. |
| `Saves/<core>_p2/<title>/NAME.eep`, `.eeprom`, `.flash` | PokeMini, Handy and Beetle NGP private battery formats respectively; retained filenames are part of the provider's compatibility contract. | Keep exact provider payloads; do not rename to a generic extension merely for discovery. |
| `States/<core>_p2_s<N>/<title>/NAME.state` | Manual slot zero, no numeral. Core serialization carried by RetroArch or the light player. | Same title, core and compatible epoch/options; an older incompatible state must remain available to its original owner. |
| Same directory, `NAME.state<N>` | Positive decimal slot number, no zero padding. | Enumerate the full title's own slots, not neighbors or thumbnail names. Automatic numbering follows the save history, not the currently viewed slot. |
| Same directory, `NAME.state.auto` | Automatic resume point. Current frontend pairs it with battery data (container below). | Treat automatic and manual slots as separate records; preserve an unread or unrecognized point. |
| A slot name followed by `.png`; automatic point followed by `.film` | Preview image (PNG) and optional Last time stored-picture sequence (separate derived data owned by frontend/recorder). | Sibling auxiliary data, not the state itself; preserve when present. Deleting the film is optional, not progress conversion. |
| Legacy `Saves/<title>/`, `States/<core>/<title>/`, or `<core>_p1_<binary-sha256>_<info-sha256>` directories | Earlier layouts; modern names do not imply that old roots were empty or obsolete. | Keep originals even after verified adoption, and use the reviewed core epoch for old states. |
| Legacy `ROMS/savestates/<platform>/` and battery files next to ROMs | Former layout, owned by the older frontend/provider. | Do not reconstruct ownership from a stem, activate the v1 marker by hand, or guess how a provider serialized its bytes. |

Source: [profile and legacy wrapper](../../kernel/rocknix/stock-root/run-content.sh),
[scope path construction and provider ownership](../../tools/system/bird-run.h),
[title normalization](../../tools/system/bird-owner.h),
[light player save names and encoder](../../apps/player/play-saves.h),
[slot contract](../../tools/system/bird-slots.h),
[paired core-owned data and extension choice](../../tools/system/bird-pair.h),
[Last time](../LAST_TIME.md), [film format](../../tools/system/bird-recap.h).

The current title directory uses the same canonical title for recognized
second-card and folder aliases, without putting the alias marker into the
title. The card and player selection still matters for ownership. The
managed core name, not its changing binary hash, is the primary battery
namespace. The state epoch is explicit in
[the state-format table](../../tools/system/state-formats.tsv) (for example
`mupen64plus_next` uses epoch 2 in the current launch wrapper). The table
records the reviewed source pin and patch identity: the initial epoch 1
is not itself an interoperability test.

## What the frontend writes

The light player and RetroArch share the supported save protocol. In the
small player's uncompressed state representation:

- The first eight bytes are ASCII `RASTATE` and byte 1.
- Each ordinary chunk has a four-byte tag and little-endian 32-bit payload
  length, followed by its payload and zero padding to an eight-byte
  boundary. The player's `MEM ` chunk carries the exact opaque libretro
  core serialization. A zero-length `END ` chunk closes the state.
- Automatic points also carry a `BIRD` record inside this container,
  written by the paired-state writer. The record associates the writer
  identity with its battery/clock parts and, for specified cores, related
  provider-owned files. Its native little-endian schema version is 2 in
  the reviewed source; legacy version 1 is recognized. The record has
  a version/part count, writer identity, part descriptions, and CRC
  bookkeeping for the complete representation. This is not a proof of
  serializer compatibility. Preserve the complete container, including
  unfamiliar chunks and the original stream representation.
- Older state bytes can be core-owned without a frontend container. The
  reader's deliberate legacy support is not permission to rewrite such
  a state or to treat unsupported data as a new empty state. A manual
  slot is not made equivalent to an automatic point just by renaming it.

The light player enables state compression by default. Read the supported
stream through the frontend before describing the decoded chunks; do not
assume that inspecting a file's first bytes sees the decoded header.
Detailed writer/reader sources:
[paired state](../../tools/system/bird-pair.h),
[light player](../../apps/player/play-saves.h),
[RetroArch integration](../../tools/system/bird-pair.patch).

The optional film is a compressed stream too. Its decoded native little-endian header begins
with eight ASCII bytes `BIRDFLM1`, then four 32-bit words (state checksum,
source/ring-only field, picture count and reserved field), then 48 pairs of
16-bit width and height fields. The used pictures follow contiguously in
RGB565, up to 48 of at most 240 by 160 pixels each. The state checksum
binds the film to the matching point, but the film is not needed to load
the game.

The frontend also knows about independent core-owned sidecars, which
should stay with the title and provider. The identifying names/extensions
are explicit in the paired-state source, not a general filter over all
known progress: preserve other files as well.

| Core or family | Additional provider-owned progress |
| --- | --- |
| Flycast | Per-title `.bin` and `.eeprom`; shared Dreamcast VMU records under `ROMS/bios/dc/` (`vmu_save_*`). Console NVRAM in the same provider area is also player data. |
| FinalBurn Neo | `.fs`, `.hi`, `.memcard`; also `.nv` (not specified as a paired-state member). |
| MAME 2003-Plus | `.nv`, `.hi`, `.mem`. |
| Nestopia | `.sav`, `.ups`, `.ips` for its disk-related data. |
| fake-08 | `.p8d.txt` persistent-data sidecar. |
| Historical DeSmuME | `.dsv`. Its retained files are not automatically converted. |

A native writer might sync a file while closing; the correct external
test is an ordinary exit and reopening the same title, not assuming that
the state alone captures every file. These names are a source inventory,
not verification of each opaque binary payload.

## Retained snapshots and provenance

| Sibling name/path | Meaning and writer | Reader |
| --- | --- | --- |
| `NAME.srm.before-1` through `-6` | Earlier battery images associated with user state-load history; paired-save owner. | Keep as separate recoverable battery images. |
| `NAME.srm.was-1` through `-4` | Prior battery images from ordinary play; same owner. | Same payload as the corresponding battery record. Keep its time; never confuse a historical copy with the active save. |
| `NAME.state.unload` | State and battery position before the last load (Undo load). | Separate snapshot with the title's paired-state compatibility. |
| `NAME.state.left` | Resume point retained from a start that left it unread. | Separate snapshot, not the newest numbered slot. |
| `Bird/state/saves-p2` | Empty adoption completion marker, scope/idle adoption owner. | Preserve marker with the adopted tree. |
| `Bird/state/saves-brought` | Adoption record stream: pairs of native little-endian 64-bit values, title identity digest and older-file inventory digest; latest complete record for a title counts. | Internal lookup history, not user save payload. Do not create or alter it to force adoption. |
| `Bird/unsaved/` | Owner-preserved progress awaiting recovery, potentially carrying its player association. | Treat whole directory as recovery data, not scratch; don't mix owners or publish its contents automatically via another tool. |

Source: [kept-state names](../../tools/system/bird-kept.h),
[older layout adoption](../../tools/system/bird-adopt.h),
[DATA v1 preservation rules](../DATA_V1.md),
[player ownership](../PLAYERS.md).

## Standalone providers

Provider-specific save files remain in their own layouts; the managed
libretro folder contract is not a rule for moving them.

| Path | Format and writer | Reader |
| --- | --- | --- |
| `ROMS/PSP/PSP/SAVEDATA/<game-save-folder>/` (case may follow the existing ROM directory) | Native PSP game save tree, multiple opaque files such as `PARAM.SFO`; PPSSPP owns writing. | Preserve the save directory as a whole, including unfamiliar records and media; do not parse a game's data or assume that one file is a complete save. |
| `ROMS/savestates/psp/ppsspp-sa/bird/` | PPSSPP's versioned opaque state format: `<game-prefix>_<number>.ppst`, `<game-prefix>_resume.ppst`, retained `<game-prefix>_kept.ppst`. | Use the exact provider and game identity; no implicit conversion to libretro states. Preserve older state locations too. |
| `ROMS/nds/NAME.dsv` or existing `ROMS/NDS/NAME.dsv`; existing STORAGE `.config/drastic/backup/` may own data instead | DS cartridge bytes and the compatible native save footer; the starter resolves the backup folder (it can be a link), and DraStic/DSperate write the save. | Preserve bytes including the 122-byte native footer, when present, with terminal 16-byte marker `|-DESMUME SAVE-|`; the marker alone is not the whole metadata. No overwrite or conversion based only on suffix or stem. |
| `ROMS/savestates/nds/` or existing STORAGE `.config/drastic/savestates/` | DraStic states, `NAME.dss` or `NAME_<slot>.dss`; provider binary payload. | Preserve exact files and link targets. Do not claim DraStic and DSperate states are interchangeable. |
| `ROMS/savestates/nds/dsperate/` | DSperate state namespace (`KEY.0.dss` etc.), with provider save-identity notes such as `KEY.saved` (ASCII decimal byte count, space, 16 lowercase hexadecimal digits of the save digest, LF). `NAME.dsv.first` beside the cartridge is the original-save copy. | Keep DSperate states separate from DraStic; preserve both providers' battery history and compatibility metadata. |
| STORAGE `openbor/Saves/` | OpenBOR's own save directory; native provider writes opaque progress. | Keep all files and links; no frontend state-format promise. |
| Port, adventure and DOS game trees and provider profile subdirectories | Application/provider-owned files; some games own a file in their content tree. | Preserve complete user content and writable profiles; no common save serialization or mapping known. |

Sources:
[PPSSPP paths](../../tools/system/ppsspp.patch),
[PPSSPP resume and retained files](../../tools/system/bird-psp-resume.h),
[PPSSPP state writer](../../tools/system/bird-psp-write.h),
[DraStic profile starter](../../tools/system/start_drastic.sh),
[DraStic save shim](../../tools/system/drastic-save.c),
[DSperate routing](../../tools/system/bird-dsperate.h),
[DSperate compatibility](../DSPERATE.md),
[DSperate save-identity text](../../tools/dsperate/save-ours.patch),
[OpenBOR wrapper](../../kernel/rocknix/stock-root/run-content.sh).
No standalone title or binary-provider state was loaded in this review.

Player 1 retains the ordinary paths. For another player, the managed
`Saves` and `States` roots and the standalone `savestates`, `SAVEDATA`,
`nds`, `dc` areas live under `Bird/players/ID/`; the OpenBOR path is
STORAGE `.config/bird-players/ID/openbor`. The public
[player contract](../PLAYERS.md#how-it-works) defines the mounted views,
including the first-player data view used by backup. Port and
provider-specific shared-data exceptions remain; ownership should
never be inferred from an emulator-visible absolute route alone.

## Comparison with DATA_V1.md

[DATA v1](../DATA_V1.md) remains the owner and migration policy. Its
high-level managed and legacy paths agree with the current wrapper
and scope, and its retained-copy names agree with the paired-state
source. This reference adds the distinction between decoded
RASTATE and opaque provider bytes, current state epoch in the folder,
native slot filenames, the adoption record shape and the separate
standalone PSP and DS state paths. The older broad DATA v1 statement
that standalone providers retain native layouts is refined by those
explicit provider paths, not superseded. The newer DSperate notes
clarify that its battery file can be shared with DraStic while
their state namespaces cannot be shared.

The current branch's provider pins and state epochs are source facts,
not device or backward-compatibility results. An outside conformance
reader can assert names, original generated fixture bytes and ordinary
load/write/read-back semantics; validating every opaque provider
requires its pinned emulator, a generated homebrew cartridge where
supported and matching old/new builds. Do not convert, activate, or
delete actual progress based on this reference.
