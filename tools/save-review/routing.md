# Choosing the right save

[Run the checks](README.md#reproduce) by name, or run the `routes` and `switches` groups. The tests use the [generated provider tables](../system/content-tuples.sh), the production path and migration functions, real files, and the carry helper's own host decision screen. No player folders are mounted. The native path in [bird-run.h](../system/bird-run.h) calls `save_paths`, `adopted`, `owned_saves`, and then `carried` for a RetroArch game. [run-content.sh](../../kernel/rocknix/stock-root/run-content.sh) has its own calls to the scope commands.

These are routing errors unless an overwrite is stated. A different game or profile still has to write at the shared path to destroy the original. An omitted copy can make a game look fresh even while its prior progress remains on the card.

## Second card

[bird-owner.h](../system/bird-owner.h) removes the card-specific prefix so a moved game can continue. A note under `Saves/.games` records which game uses the untagged path. Different games can get an @ suffix. An ambiguous first use can copy pre-existing progress to `@was`.

### card-retry — the backup can be the wrong game

1. Remove a game from the first card, leaving its old save. Use a different game of that name on card two. Let the background copy fail with ENOSPC, free space, save in the new game and start it again.
2. `owned_saves → keep_was` writes WAS_DUE and the owner, double-forks and lets the game run. The worker's result is not returned to the game. A retry reopens the original **path**, whose contents can now be different. A sufficiently late first copy has the same problem.
3. **Observed** — Force the first backup rename to fail. Wait on the copy lock, simulate the new game writing, then retry. WAS_KEPT is now set but `@was` contains **the new game's bytes**. `card-control` preserves the original normally.
4. **Smallest fix** — Keep the old path read-only for an ambiguous owner until the worker succeeds. Assign new writes a tagged destination or an error-only claim if copying is still due. On retry compare against the pinned original generation. A successful copy of a new source cannot settle the old debt. Keep launch asynchronous.

### card-owner — an unreadable ownership note grants the original path

1. Establish different games under the same title on two cards. Change the first-card game and make the note unreadable just for its next open.
2. `owned_saves → owner_tag → owner_of` maps missing, short, malformed and failed reads to zero. For a first-card game that means no comparison. The initial `access` shortcut also accepts any error.
3. **Observed** — A single EIO allows the changed game to run untagged in the original save folder although a note exists.
4. **Smallest fix** — Propagate missing, valid and unknown separately from both lookups. Only ENOENT permits the no-owner shortcut. Leave both sets alone and refuse the affected launch on uncertainty.

### card-read — a short read gives the same game a different identity

1. Read a title normally. During recognition on the next insertion, return only one byte for the first sample of a longer file.
2. `game_mark` uses the file length from `fstat` but accepts every nonnegative `pread` count, even zero. `owner_tag` can then choose a new place for the same game.
3. **Observed** — The same file has two distinct, nonzero results. A hard EIO on an ordinary single-file game already returns zero.
4. **Smallest fix** — Require exactly the expected bytes remaining in that sample, up to PIECE. Retry EINTR or finish a short read, and refuse on premature EOF. No extra read for a complete sample.

### card-disc — removing a referenced file changes the playlist's owner

1. Start with a playlist and its referenced disc. Leave the list readable but remove its first member, as during an incomplete card copy or removal of a linked target. Try recognition again.
2. `named_file → game_mark` returns the partial identity when `depth && gone(now) && !access(path, R_OK)`. The [library index](../../bird-library-index.py) also omits unavailable members from `fingerprint`.
3. **Observed** — A different nonzero identity is accepted. Whether the emulator can continue on other media is provider-dependent. Even a failed launch can have created a misleading note.
4. **Smallest fix** — Treat an explicitly named but unavailable component as unresolved. Do not create an owner or allocate a replacement path from a partial observation. Leave the old note intact.

### card-samples — two editions can share a save without a warning

1. Play an edition on a second card. Substitute another second card with the same title and length whose content differs only between the sampled ranges.
2. `game_mark` samples eight 4 KiB pieces. `owner_tag` accepts matching observations as proof of identity. The index reads the same pieces. No complete comparison of the two games is made at launch.
3. **Observed** — A change at offset 8192 in a 128 KiB fixture does not alter the selected save or state path. Both editions are assigned the original folder.
4. **Smallest containment** — Treat a newly seen card's matching sample as ambiguous. Preserve the old generation until identity is settled. Compare full content during the existing background catalogue work on ambiguous titles, or default a new edition to a separate tagged path. Do not read a whole disc on launch.

### card-cores — one emulator's copy suppresses another's

1. Have different games of the same name on the two cards and pre-existing batteries for two cores. Open the second game first with Gambatte and then with mGBA.
2. `owned_saves → own_place` records the completed copy using title and game tag alone. The source and destination folders, however, include the emulator.
3. **Observed** — The Gambatte copy succeeds. The mGBA call reports success without copying its pre-existing battery to the tagged folder. It is still in the untagged folder. A separate carry decision may offer a different core's save.
4. **Smallest fix** — Key completion by the destination provider as well as title and tag. Honor old markers only for a verified copy. Apply the same scoping to deferred `@was` work.

## Player profiles and title names

### profile-ds — another player's file is backed up

1. Give players one and two different DS batteries for the same name. With two active, introduce a second-card title needing an original backup.
2. [start_drastic.sh](../system/start_drastic.sh) chooses `Bird/players/2/nds` for the second player. [places](../system/bird-players.c) covers savestates but does not bind that directory over ROMS/NDS. [keep_was and owned_saves](../system/bird-owner.h) hardcode `DATA/ROMS/NDS` for both the original and the tagged copy. An old real profile backup directory can diverge too.
3. **Observed** — The fixture marks the backup complete after copying **one** beside player one's battery. Player two has no backup of **two**. A new save can replace two's original without that protection.
4. **Smallest fix** — Resolve the effective DS backup directory once and pass that same path to both ownership operations and the provider. For DS states, preserve the corresponding stem's numbered slots on an ambiguous transition as well. Refuse on unresolved legacy directories.

### profile-name — two distinct first-card titles share a provider stem

1. Put different titles at `NDS/A/Pair.nds` and `NDS/B/Pair.nds` on the first card. Play each as the same person.
2. [build_model](../../bird-library-index.py) appends both first-card entries. The by-name duplicate filter is inside `SecondCard.files`. [owned_saves](../system/bird-owner.h) reduces both to `NDS/Pair.dsv` and skips first-card ownership with no note. DraStic sees the same stem for the battery and numbered slots. [bird_bor_open](../system/bird-openbor.c) likewise derives the title from the archive basename.
3. **Observed** — Both DS launches pass the router with the same provider filename. This checks the name decision. No supplied binary is needed for it.
4. **Smallest fix** — Apply the existing by-name conflict detection to first-card entries during indexing, including case folding. Disambiguate later titles with a stable alias or refuse the conflicting title with an actionable rename prompt. Preserve the existing owner's path and do not silently reassign it when listing order changes.

### profile-lock — profile setup can proceed without the writer lock

1. Have a writer holding its lock while the supervisor is restoring a profile. Let the profile process fail to open the same lock once.
2. [enter → after_the_writer](../system/bird-players.c) loops only while the fd is valid and the error is EWOULDBLOCK or EINTR. An open error or other lock failure falls through to true. `put_in_place` can then uncover the old folders during a path-based write.
3. **Observed** — A real exclusive lock remains held while the gate returns success after an injected open error.
4. **Smallest fix** — Require a valid fd and a successful flock for both locks. Use the existing blocked transition on every other error. Keep both held through remapping.

### profile-scan — a job disappears from the switch check

1. Leave a job in RAM. Fail a directory read during a player change.
2. [change_to → saves_finished → saves_waiting](../system/bird-players.c) accepts a failed enumeration of the runtime or claim directory as EOF. It can skip the retry entirely. A path-only job still refers to the logical folder after remapping.
3. **Observed** — The check sees a job without faults and says no save is waiting on one EIO with the same contents.
4. **Smallest fix** — Reset and check errno at each enumeration boundary. Treat incomplete scans as waiting. Hold the same writer locks through the final check and transition. Longer term, bind each claim to the profile at capture and verify it in the worker. Also see [ra-player](writers.md#ra-player--an-unreadable-player-transition-permits-the-writer).

## Emulator switching

The [switch gate](../system/bird-carry.h) checks the last core and launches [bird-carry](../system/bird-carry.c) on a change. `carry-control` verifies that the normal helper can ask and a Back decision prevents launch. The failures below can strand the last core's progress even though its files initially remain intact.

### carry-note — a failed read selects the wrong last core

1. Play on mGBA with current progress there and stale Gambatte progress. Switch back to the default while the `.cores/GB/Pair.gb` read fails.
2. `carried` uses `load(...) > 0` as a presence check and assumes the usual core otherwise. It skips the helper entirely when starting that core.
3. **Observed** — EIO on the mGBA note permits launch with the stale Gambatte path and no prompt.
4. **Smallest fix** — Distinguish a truly absent note from an unreadable or incomplete one. Treat the latter as unknown, as the helper already does for sync's `?`, or return to the menu. No extra successful read.

### carry-name and carry-exec — launch proceeds on helper error

1. Switch cores for a title whose valid leaf is 235 bytes including the extension, or make the helper unavailable during the switch.
2. `bird-carry.c:main` copies the whole leaf before removing the extension. A `NAME_MAX - 20` buffer rejects this input with 2. A failed `execv` exits 127. `carried` stops only on 3 or an interrupted user session, and even permits spawn, wait and abnormal child failures. The scripted route checks only 3 as well.
3. **Observed** — Both 2 and 127 permit the game to start without a carry decision. The title is within [the catalogue bound](../../generate-launcher-catalog.py).
4. **Smallest fix** — Require a normal zero exit to proceed after requesting carry. Propagate a blocked result through the scripted route too, including failure of its adoption precondition. Check final derived names individually, as the copy code already does, rather than rejecting an otherwise valid leaf before removing its extension.

### carry-resume and carry-claim — unavailable evidence is treated as no progress

1. Have the old emulator's only current progress inside a paired automatic point, or in a RAM claim. Fail opening that point or the claim's `0.path` during a switch.
2. `has_some → resume_knows_more` conflates failed reads with an absent state. `on_its_way` also maps failed directory, open and read operations to no matching job. `who_had_it` can find nothing, and `settle` records the new core.
3. **Observed** — The production readers recognize both fixtures before the fault. With EIO on the selected evidence, both switch runs return success and write the new last-core note despite a test screen configured to go back on any question.
4. **Smallest fix** — Carry unknown status through both functions. Use the existing trouble/Back route on I/O errors. Keep genuine ENOENT distinct and do not record a switch on uncertainty. No extra successful read.

### carry-regions — agreement in one region replaces the other two

1. Have a PicoDrive Sega CD save A. Give Genesis Plus GX U=A, E=B and J=B. Switch to Genesis Plus GX without agreeing to an overwrite.
2. `look_cd` chooses the differing region U. `main` compares that file to `need[0]` and treats the destination as equal. `unfinished` spots that the other regions differ and `carry` replaces them without asking. The equal branch also skips `resume_aside`.
3. **Observed** — The helper returns success even with Back as the only screen answer. E and J become A. The displaced regional contents remain under `.bird-1`. This is recoverable and may coincide with finishing an interrupted transfer, but there is no proof that this was one.
4. **Smallest fix** — In the existing `unfinished` comparison distinguish absent members from differing nonempty members. Ask before replacing a different member unless a matching transaction is known to be pending. Reuse the existing unequal branch to protect the destination point.

## Updates and migration

[forget_adopted](../../kernel/rocknix/provision/offline.py) invalidates a migration marker on a build switch. [bird-adopt.h](../system/bird-adopt.h) brings files from old per-binary directories to shared folders for a core. It can run at idle or per title. The old trees remain a recovery source. These checks start at that migration boundary. They do not install an update.

### adopt-scan — a partial migration is marked complete

1. Put a game with a battery under an older Gambatte directory. Fail the first read of the Saves directory. Finish migration and launch the game.
2. `adopt_all` does not distinguish readdir failure from EOF. It goes on to sync the volume and create `Bird/state/saves-p2`. `adopted` sees that marker and skips the title. Nested scans in `adopt_below`, `older_files`, `adopt_title`, `newest_state` and `adopt_states` can also silently omit files. A failed state-root open can skip the loop entirely.
3. **Observed** — The marker exists, launch proceeds, and the old battery is absent at the active path. `adopt-control` copies it.
4. **Smallest fix** — Propagate every incomplete scan to `adopting.failed` or the global result, including missing permission to read a known root. Withhold both the per-title record and global marker until a complete pass. The existing retry needs no additional normal pass.

### adopt-name — a real save is mistaken for a backup

1. Migrate the game `Pair.bird-edition.gb` with its genuine battery `Pair.bird-edition.srm`.
2. `progress_name` excludes any occurrence of `.bird-`. `look`, `bring` and `adopt_states` reuse this predicate.
3. **Observed** — The global marker is created but the game starts without the old battery.
4. **Smallest fix** — Match the precise backup suffix at the end of the name, including its numeric component. Preserve ordinary stems containing that text.

### adopt-aside — publication leaves no active copy

1. Migrate newer progress over a nonempty, different existing battery. Let staging succeed and fail the final rename after the backup move.
2. `place` uses `set_aside` to move the previous file, then tries to rename the stage into its place. On failure it unlinks the stage. No rollback restores the canonical name.
3. **Observed** — The active path is absent. The old active contents remain in `.bird-1` and the migration source remains in its original folder. A later successful retry may repair the omission.
4. **Smallest fix** — Restore the displaced name on a returned error if still absent. For power-cut coverage use a copy for this exceptional conflict before the final replacement, or refuse automatic replacement and surface the conflict. Keep the usual first copy unchanged.
