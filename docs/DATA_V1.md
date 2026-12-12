# Library and state ownership v1

ROCKNIX previously put SRAM next to a ROM and tried to put states
under ROMS/savestates/<platform>. When the parent was absent, our first
fresh-card launch wrote Test.state.auto to the small ext4 volume. This
also makes unrelated games with the same stem share a state. The new
profile declares ownership at provisioning. No startup scan or launcher
configuration parser is involved.

| Location | Owner and compatibility |
| --- | --- |
| ROMS/<system>/, ROMS/bios/, ROMS/Ports/ | User content. Preserve exact filenames and sidecars. Use the existing [library aliases](LIBRARY_INDEX.md) only on import. No MUOS folder required on new media. |
| MEDIA/LISTEN, MEDIA/READ, MEDIA/WATCH | User music, books and video. Preserve position metadata with the profile. |
| Saves/<ROM-relative path>/ | User SRAM and related files. The final directory includes the ROM extension. Share only across providers with a compatible format. |
| States/<core>/<ROM-relative path>/ | User snapshots. Never implicitly import into another core or an incompatible serialization version. Keep old files on core removal. |
| ROMS/screenshots/ | User captures. The fixed RetroArch default points here. |
| Bird/state/save-profile | The bird-saves-v1 line on new media opts RetroArch into Saves and States. Absent means preserve the legacy path, unknown version stops that launch. |
| Bird/state/favorites.txt and recent.txt | UTF-8 absolute application paths, one per line. Recent is one entry. Match the full path. Preserve unavailable Favorites when editing. |
| Bird/state/battery-policy | User power preferences in their existing provider format. Keep separate from live capacity and unit calibration. |
| Bird/state/library.catalog and Bird/library/ | Derived catalog v1 and index-state.json v1. A schema, generator or identity mismatch triggers rebuild in the background. Preserve moves.tsv and keep-layout. |
| Bird/runtime/<release>/ | Replaceable SYSTEM and optional pack inventory v1. Only reclaim verified, accepted predecessors. The sibling storage.ext4 on A is irreplaceable. |
| Bird/Themes/ and Bird/Config/ | Reserved user sources and portable exports. Never modify during an update. Runtime themes remain built into each launcher. No dynamic theme or config loading. |
| STORAGE .config/, remappings/, .local/ | User settings, controller overrides, application data, system.cfg and its backup. Retain unknown keys and files. Fixed suspend and swap policy is managed. No user-editable second settings authority. |
| STORAGE .cache/ | Classify by producer. Regenerate shader and tuple caches on incompatibility. Preserve USB host identity separately on backup. Never discard the entire tree. |
| Bird/dev/, Bird/log/, /run/bird/ | Owner-authorized development access, diagnostics and temporary launch state respectively. UI and frame resume are session-only and rejected on mismatch. |
| Raw SPL and unit calibration | Device-owned. Keep out of user exports. Check SID and record version before use. Run full detection on a miss or transfer. |

The layout marker and seed .bird-storage are independent revision 1
contracts. The signed update binds the writable schema and pack epoch.
Provider files without an internal schema retain their existing syntax
under that epoch. An incompatible release needs a copy-based migration,
verified free space and a separately tested rollback before activation.
Keep controller mappings portable by input identity. Bind any analog
calibration to its specific controller. Never use a card serial or an
SD speed result as a handheld identity.

## Offline rename repair

Use the exact old and new relative paths on an exclusively mounted DATA
volume with a verified backup. Confirm the actual move first. The tool
does not identify games by basename or guess whether a missing title
has been replaced. For example, after moving a file into a subfolder:

```sh
python3 kernel/rocknix/provision/relocate.py "$DATA" GB/Old.gb GB/Folder/New.gb
python3 kernel/rocknix/provision/relocate.py "$DATA" GB/Old.gb GB/Folder/New.gb --apply
python3 bird-library-index.py --no-normalize --force "$DATA"
```

The first invocation previews changes. The second copies recognized
save and state files, checks hashes, then atomically replaces each
affected list. A repeat continues after interruption. Both source and
destination present, wrong schema, cross-system moves, a conflicting
save or an unrecognized layout stop the operation. Keep originals
until actual load and save are proven. Recover from the backup after
filesystem damage. Never infer moves from an absent second card.

### Importing an existing save

The former shared state directories cannot establish which duplicate
game originally wrote a file. Confirm ownership on the source before
copying. Preserve the original and record SHA-256 for the exact game,
save and, for a snapshot, the exact core binary that wrote it. A file
copied with different provider options may still be incompatible.

Use an exclusive v1 destination before the game's first launch. Supply
one verified backup file with the original basename. Preview first,
then repeat with `--apply` after checking the destination. For example:

```sh
python3 kernel/rocknix/provision/import_save.py "$DATA" GB/Test.gb \
  "$BACKUP/Test.state.auto" "$GAME_SHA" "$STATE_SHA" \
  --core-file "$CORES/gambatte_libretro.so" --core-sha "$CORE_SHA"
```

For .srm and .rtc sidecars omit the core arguments and establish save
format compatibility separately. Import numbered, manual or automatic
states only with the matching core. The helper verifies the input and
new copy, accepts an identical destination on retry and refuses a
conflict. It never enables a profile, deletes a source or guesses a
mapping. Keep the backup until successful load, play, save and reload.

On the spare the full-build control wrote ROMS/savestates/gb/Test.state.auto.
The 3,471-byte backup matched the mounted card after eject. The import
verified both the GB game and Gambatte core before copying to
States/gambatte/GB/Test.gb/Test.state.auto. On fresh A the direct
launcher loaded the state, saved and reloaded after 20 warm boots.
An empty bezels directory then triggered the full wrapper. It loaded
and saved the same path and used Saves/GB/Test.gb for SRAM. The empty
directory was removed. This proves the state path for that title.
Actual SRAM writes and other provider formats need separate coverage.

Per-game settings can route a title through the full ROCKNIX wrapper.
On fresh trial builds, both direct and wrapper RetroArch launches use
the same function to set title paths after provider settings. The
builder pins the original wrapper (9d654a46), retains its settings
and controller logic, omits the deletion of adjacent NVRAM, and adds
the derived copy to the verified release inventory. The function edits
the temporary launch config only. Standalone providers and external
scripts that bypass RetroArch still own their native paths. Keep
ROMS/savestates for legacy cards. Do not opt existing cards into
this profile by writing a marker. Import former ext4 and adjacent
saves only with confirmed ownership, a backup and provider testing.
Second-card ingestion, per-core serialization compatibility, standalone
providers and theme export remain open. Reserve a separate source
namespace for removable libraries, mounted after first frame, with
no automatic deletion on removal.

## Optional TF2 experiment

The fixed single-card binds avoided discovery before input. Keep them.
The local secondary.py maintenance helper runs only on request after
the application marker. On a separate exFAT content volume with ROMS or
MEDIA, use --mark PATH once to create Bird/library-id. It refuses a
recognized OS layout or existing ID. A cloned library retains its save
identity. Assign unrelated libraries separate IDs.

On the v1 save trial, run the trusted helper from RAM at an idle menu
with --attach. It checks the fixed TF2 controller and p1, mounts read-only,
and binds supported RetroArch and MPV folders under TF2-<library UUID>
in both DATA and application views. BIOS, executable ports and native
providers remain on TF1. The index lock excludes concurrent indexing.
A forced refresh and Quit → Reload make changes visible. Use --detach at
idle before removal, then reload. No hotplug daemon or boot hook is
installed. An interrupted maintenance session may require reboot and
re-index. Never pull a card during content.

Tests simulate the two directory views and removal with duplicate
names. Physical TF2 naming, mount propagation, hot removal, mixed
save routing and add/remove timings remain unverified. The helper
is a trial tool. Keep it outside the production payload.
