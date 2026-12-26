# Save reliability review

Source baseline [6f8651ca](https://github.com/danielbuva/birdOS/tree/6f8651ca4afd6f69f8fd84048c225d006da82081), independent build on main. These are host reproductions and proposed fixes. No firmware changes, device tests or claims about an installed image. File names under `tools/system` refer to the source or patch installed by the build. For RetroArch the call sites were checked after applying the build's patches to the two pinned inputs in [sources](tools/system/sources) with [apps.sh](tools/system/apps.sh).

## Results at the review cutoff

**37 findings across 39 failing checks. All nine controls passed.** The 48 checks ran on Linux with the pinned RetroArch inputs. Some tests demonstrate an overwrite directly. Others show an incorrect choice of file, an inaccessible backup, a missing recovery copy or an unsafe decision before a write. Two pairs of tests share a finding because they reach the same failure through different inputs.

| Where to start | What the host checks showed |
| --- | --- |
| [Writer queue](#the-writer-queue-automatic-states-and-psp-savedata) | Clock rollback or a failed marker let an older version replace newer progress on disk. |
| [PSP multi-file saves](#psp-multi-file-saves) | Four interruptions left new game data beside old metadata with no replay note. |
| [Loading and manual saves](#loading-a-game-choosing-a-slot-and-saving-a-checkpoint) | One failed lookup allowed a blank battery to replace a good one. Browsing Load State could redirect NEW to an occupied slot. |
| [Second card](#second-card) | A retry could mark the new game's data as the original backup. |
| [Players](#player-profiles-and-title-names) | A DS backup for player two copied player one's bytes. |
| [Emulator changes](#emulator-switching) | Missing evidence could let a switch proceed without asking which progress to use. |
| [Updates](#updates-and-migration) | A failed directory read could mark migration complete and leave a battery in the old tree. |

**Scope** — The review stopped after these cases. Sleep, shutdown and sync were not fully reviewed. Update coverage is limited to save migration. Power loss is modeled at a specific file-system boundary. The DraStic slot case is conditional on how the supplied binary opens its file. The proposed fixes aim to avoid new waits on normal play and launch. They have not been implemented or timed.

## Reproduce

On Linux with glibc, Python 3, GCC, G++, GNU ld and zlib development files, from the repository root, run

```sh
python3 -B tools/save-review/check.py
python3 -B tools/save-review/check.py ra-marker psp-cut
```

Two more tests run with the local source cache. Set `RA_INPUTS` to a directory containing `source.tgz` and `patches.tgz` as pinned by the build. The runner verifies both and applies the frontend recipe in a temporary directory using Bash, GNU tar, sed, patch and git. No fetch is performed.

```sh
RA_INPUTS=kernel/work/composition python3 -B tools/save-review/check.py
```

Each finding gives its test name for the [host runner](tools/save-review/check.py). The checks enforce the desired outcome. A regression prints `FAIL` and exits 1, a passing case exits 0, and unsupported hosts skip with 77. A compile error, unexpected exit, assertion on the setup or timeout is a harness error. The tests are separate from the passing host suite. They use temporary files and synthetic saves. They do not mount cards, change the clock or run a power command. The writer fixtures include the production headers and reuse the simulated core of [check-commit.c](tools/system/check-commit.c). The runner extracts some file-local functions verbatim so it can exercise them without starting an emulator or service.

## How to read the results

A replacement destroys an earlier generation at its normal path. A stranded copy can still be recovered from the stated location. A refused write can cost the latest progress even while the previous save remains safe. A wrong selection only becomes permanent if another save follows. A check at a decision boundary establishes only the decision made there. The power-cut check models the stated persistent file layout, without assuming arbitrary disk damage.

The latency requirement rules out a new wait on input, launch, resume or return to the menu. Fixes below use checks on results already obtained, defer work to an existing writer, or stop on the exceptional path. Where recovery needs bytes that were never durably stored, detection and refusal are the smallest safe changes. Surviving sudden power loss requires durable storage before acknowledging progress. No host timing can establish zero cost on the handheld.

## The writer queue, automatic states and PSP savedata

[Run any named check](#reproduce). A and B are successive versions for the same player, title and target. The closing game leaves a directory named `unsaved-ID` under `/run/bird` in RAM. A complete `job` makes it eligible to write. A `failed` record can still supply a resume and be retried. `superseded` should leave an older failure available only for manual rescue. A successful writer retires its own directory as `done-ID`.

### ra-clock — the older session wins on a clock correction

1. Keep the writer busy. Close a game at A, set the clock back, resume, advance to B and close again while both jobs are waiting. Start the game again or let both drain.
2. [Clock](apps/clock/clock.c) can set real time. [bird-handover.h](tools/system/bird-handover.h) selects the greatest modification time in `bird_claim_find`. [bird-save-queue.h](tools/system/bird-save-queue.h) drains the smallest first in `next_save` and compares the same times in `newest_claim`. [bird-close.h](tools/system/bird-close.h) and PSP's [BirdPending](tools/system/bird-psp-resume.h) and [BirdPointSupersede](tools/system/bird-psp-job.h) use that order too. Equal timestamps also lack a common tie-break.
3. **Observed** — Backdate only B's job. Relaunch selects A and the real writer ends with **A on disk**, even after writing B. With the clock in order, `ra-control` selects and writes B. The fixture uses a state without a separate battery so a mismatched battery cannot mask the reversal.
4. **Smallest fix** — Assign an increasing per-boot sequence at the existing serialized launch. Carry it in the claim name or existing metadata, including rescue-only records. Compare that one sequence in selection, drain, retry and supersession. No card access or wait is needed. Keep the invocation ID for scope lookup.

### ra-marker — retry replaces a successful save

1. Have the card refuse A. Make space, resume A and leave at B. Exhaust space or inodes on **the RAM filesystem** just as the writer tries to mark A obsolete. Relaunch or retry failed saves.
2. [bird_job_run and bird_write_save](tools/system/bird-handover.h) commit B, call [bird_claim_supersede](tools/system/bird-close.h) and remove B's claim. The latter ignores creation errors on `superseded`, unreadable paths and directory traversal failures. [requeue_failed](tools/system/bird-save-queue.h) now sees A as newest. PSP's `BirdPointSupersede` has the same unchecked marker.
3. **Observed** — Force only the marker creation to fail with ENOSPC. Writer result 0, disk B, relaunch A. After retry, disk **A**.
4. **Smallest fix** — Return a status from the existing sweep. If the job date, complete enumeration, target read or invalidation is uncertain, keep B's claim eligible as the newest, and report incomplete. Only retire B after successful invalidation. Apply the same rule to the direct writer before removing its protective copy. No extra successful-path I/O.

### ra-interval — a crash makes a committed periodic save go backwards

1. Leave a failed claim A. Resume, enable automatic state intervals and advance to B. Kill the frontend just after its interval rename and before it invalidates A. Relaunch in the same boot.
2. RetroArch `runloop.c` calls `content_save_state_automatic` in `tasks/task_save.c`. [bird-handover.patch](tools/system/bird-handover.patch) checks `bird_state_pending` for jobs. A failed claim is held but no longer pending. [bird_record_commit](tools/system/bird-pair.h) protects the gap only for a closing record. [bird_state_open](tools/system/bird-handover.h) prefers A.
3. **Observed** — The child exits inside the rename wrapper after publication. The normal file contains B and a relaunch selects **A**. This needs an interval save and a surviving RAM directory, so it is a process crash case.
4. **Smallest fix** — Use `bird_state_held` instead of `bird_state_pending` in the interval guard. Leave B to the usual closing handoff. If intervals must continue during recovery, publish B as a newer claim before replacing the file. Also stop the closing fallback if a required protective copy fails.

### ra-keep — a refused automatic state disappears

1. Keep A on the card, for example after a core rejects it. Queue B with the instruction to keep A in a slot. Let the first lookup of A return EIO and subsequent operations succeed.
2. [bird_job_run](tools/system/bird-handover.h) copies only if `!lstat(path, &st)`, then records `kept` and writes B. [BirdWritePoint](tools/system/bird-psp-write.h) also treats any failed lookup as absence.
3. **Observed** — The RetroArch writer returns 0. B has replaced A and the available first slot is empty.
4. **Smallest fix** — Continue without a copy only on ENOENT. On other errors leave the job failed with its bytes. Use the same branch in both writers. This reuses the lookup already made.

### ra-aside — no active battery after running out of space

1. Open a longer save with a smaller core that would truncate meaningful bytes, or encounter an unreadable battery. Let the card fill before creating the new file.
2. [bird_ram_write](tools/system/bird-pair.h) moves the only old file to `.bird-N` via `bird_set_aside` before [bird_save_begin](tools/system/bird-save.h). A crash in this gap also leaves the expected path absent.
3. **Observed** — ENOSPC on stage creation leaves **only** `game.srm.bird-1`. This is recoverable. The next battery lookup at `game.srm` sees no save.
4. **Smallest fix** — Refuse the conflicting write and send the new bytes down the existing rescue path. To support automatic conversion, make the backup without removing the active file and publish only after both copies are safe. Pay that cost only during conversion.

### ra-player — an unreadable player transition permits the writer

1. During a failed profile change the folders are unmapped and the player marker is `-`. Let opening that marker fail once, with a job still waiting for a logical path.
2. [nobody and put_in_place](tools/system/bird-players.c) use `-` to prevent writes into the uncovered first player's folders. [nobody_plays](tools/system/bird-save-queue.h) returns false on **any** open error. `drain_saves` is then free to start the writer.
3. **Observed** — The predicate blocks on a readable `-` and permits a write after one EIO opening the very same file. The fixture tests this gate. An actual cross-player overwrite also requires exposed folders, a pending job and a successful later write.
4. **Smallest fix** — Allow implicit player one only on ENOENT. Treat other open errors like the existing short-read case. Keep the job for retry.

### PSP multi-file saves

[SavedataParam::Save](tools/system/ppsspp.patch) adds PARAM.SFO before the data and companion files. [BirdSaveFiles](tools/system/bird-psp.h) syncs the stages and writes a note listing the moves. It publishes in reverse order, with PARAM.SFO last. `BirdFinishSave` runs on initialization and before a new transaction. The tests start with an old pair and replace both files. `psp-control` kills the child between the moves and verifies that ordinary replay completes the **new** pair. The four failures below all leave **new DATA.BIN, old PARAM.SFO and no note** after replay. A game's own validation may reject the mixed save.

#### psp-publish — a returned error discards the transaction

1. Let the data replacement succeed and the PARAM.SFO rename fail with EIO. Start the game again.
2. `BirdSaveFiles::Publish` feeds a failed result into subsequent [bird_save_end](tools/system/bird-save.h) calls. The failed stage and remaining stages are unlinked. The note is unlinked even on failure.
3. **Observed** — The call reports failure, but the old data has already gone and replay cannot finish the new save.
4. **Smallest fix** — Once a complete note is durable, transfer stage ownership to replay. Close handles without abort-unlink on any subsequent failure. Retire the note only after all moves and directory sync succeed. This changes cleanup on error.

#### psp-read — one interrupted recovery read consumes a good note

1. Crash after replacing the data. Inject one EIO while reading the whole, previously synced note. Retry without faults.
2. `BirdFinishSave` makes a single `read`, converts a negative result to empty text and unlinks the note when parsing fails. A short read has the same risk.
3. **Observed** — The second call has nothing left to replay.
4. **Smallest fix** — Retry EINTR, keep incomplete or unreadable notes and return an unresolved status. Block reads of the affected set and new transactions until recovery. Resolve a short read in recovery only. Do not infer that no moves happened solely from a parse failure.

#### psp-retry — starting the next save destroys recovery

1. Crash at the same boundary. Start another save for this title. Fail the pending PARAM.SFO rename once during constructor replay. Retry.
2. `BirdFinishSave` returns void on failure. The constructor continues sweeping `.bird-save-*` in the same directory, including the pending metadata. The next replay treats ENOENT as a completed move. A subsequent `Note` can also truncate the one shared note.
3. **Observed** — Constructing and destroying the next writer without adding any data is enough to lose the remaining stage.
4. **Smallest fix** — Propagate unresolved replay to the constructor and startup. Skip sweeping, adding, loading and publishing while unresolved. A later retry can use the existing note.

#### psp-cut — the exFAT replacement order invalidates replay's assumption

1. Replace an existing pair. Cut power during the last rename after the source entry removal is flushed and before the destination entry changes.
2. [kernel.sh](tools/system/kernel.sh) applies [exfat-replace.patch](tools/system/exfat-replace.patch). For an eligible synced regular file, `exfat_replace_file` removes and flushes the source first. The destination still names the **old** bytes at this boundary. `BirdFinishSave` interprets ENOENT on the source as proof of the opposite.
3. **Observed in a cut model** — Remove just the final stage after the child dies, preserving the destination and synced note. Real replay declares the mixed set finished. This models the two flushes, without claiming a physical card was cut.
4. **Smallest containment** — Record expected identities in the existing note from bytes being staged. On recovery verify a missing source against the destination. Retain the note and quarantine a mismatch. For lossless replay keep an independent generation until the set commits, or switch the game to a single published generation pointer. Missing bytes cannot be recreated for free.

### psp-mark — a newer in-game save looks unchanged

1. Leave a point, then replace the same title's save files with different, equally long files in the same second, or restore a backup with matching dates. Resume and save again.
2. [BirdMark and BirdResume](tools/system/bird-psp-resume.h) compare the disc ID and a sorted list of names, lengths and whole-second `st_mtime`. An incomplete directory scan can also resemble an empty title. The point is eligible if its title matches and it was not marked as a prior crash.
3. **Observed** — With timestamps at .100 and .800 seconds the exact inputs to the mark encoder are identical. The fixture proves mistaken eligibility. A later in-game write from that point is what could overwrite newer progress.
4. **Smallest fix** — Include `st_mtim.tv_nsec` from the same stat and reject incomplete scans or missing IDs. Version the mark and keep old points as refused. For timestamp-preserving imports, invalidate the affected point while importing or use a per-title generation advanced by every writer. No reread of game data at launch.

### psp-claim — the complete exit point is deleted when scheduling fails

1. Leave a running game with resume enabled. Let serialization and `0.path` succeed in RAM but fail the final job rename.
2. [BirdLeave](tools/system/bird-psp-resume.h) unlinks all three parts on any error. [bird_save_finish](tools/system/bird-close.h) can now remove the empty directory. A subsequent launch has only the old point.
3. **Observed** — A synthetic serializer completes the payload. Injecting a single final rename error leaves **no** `0.data`. This differs from being unable to capture a state at all.
4. **Smallest fix** — Track completion of the payload separately, retain it and any target on scheduling failure, mark the claim failed for rescue and do not expose a partial job. No new work on successful exits.

## Loading a game, choosing a slot and saving a checkpoint

[Reproduction instructions](#reproduce). The RetroArch tests use the same state writer as [the queue tests](#the-writer-queue-automatic-states-and-psp-savedata). The two launch tests additionally use the patched frontend from `RA_INPUTS`. The native provider cases exercise birdOS's adapters. They do not run a commercial title or the owner's emulator.

### ra-load — an existing battery becomes a blank one

1. Start with a good battery and no applicable automatic state. Have the first file validity check fail transiently. Leave the game with a blank or newly initialized battery of the same size after storage recovers.
2. RetroArch `save.c:content_load_ram_file` returns on `!path_is_valid(ram.path)` **before** [the birdOS failed-read branch](tools/system/bird-pair.patch) could protect or block it. `content_load_ram_file` can return false for a normal first run too. [bird_record_capture → bird_record_publish → bird_ram_write](tools/system/bird-pair.h) sees a readable, equally long file at exit and replaces it. A periodic battery flush can do the same.
3. **Observed** — Model one false validity result with EIO on a real file. The synthetic cartridge stays blank, the real publisher succeeds and the original 512 bytes are gone without a `.bird-1` copy.
4. **Smallest fix** — Replace that one validity test for these local paths with a stat that distinguishes ENOENT. On uncertainty set `bird_blocked` before the return, including for periodic saves, and surface an incomplete session. Do not rely on errno surviving a VFS wrapper. No second lookup on success.

### ra-auto — one failed lookup skips both resume and preservation

1. Close at A and wait for the automatic state to reach the card. Fail just the next startup lookup. With no claim left in RAM, start fresh and close at B.
2. `runloop.c` calls `command_event_load_auto_state`. The [early return](tools/system/bird-handover.patch) when no state is held and the disk lookup fails bypasses `bird_resume_state` altogether. No refusal path sets `bird_keep_auto`. The [writer](tools/system/bird-handover.h) receives a normal replacement.
3. **Observed** — The patched command returns false on the injected EIO. The next close writes B over A without making a slot. This also explains why testing only the state decoder misses the problem.
4. **Smallest fix** — Keep the existing RAM preference. In the disk branch distinguish a missing file from an unknown result using the existing lookup. On the latter arm the existing keep path or block automatic replacement for this run. Pair with [ra-keep](#ra-keep--a-refused-automatic-state-disappears).

### slot-select — browsing an older state makes “NEW” replace a different state

1. Enable incremental states and keep three. Have slots 0, 1 and 2 occupied, slot 3 free. In Load State move to 0. Choose Save State, shown as NEW. There is no need to actually load slot 0.
2. [bird_menu_turn → bird_menu_slot](tools/system/bird-menu.h) changes `settings->ints.state_slot`. [command_event_main_state → command_event_get_next_savestate_auto_index](tools/system/bird-pair.patch) advances the browsing selection, ignoring the free position computed at startup. The task writes the resulting path. The same issue occurs without a limit when browsing below the highest slot.
3. **Observed** — The production selection code targets occupied **1**. The ordinary `slot-control` selects 3. The overwritten bytes might be temporarily recoverable with Undo until another save or exit.
4. **Smallest fix** — Store the next free index separately when the existing scan runs. Update it only on successful publication or retirement. Use the browsing selection solely for loading. For a NEW save, refuse an occupied target using the inode already returned by `bird_save_begin`, and rescan off the input path if needed.

### slot-scan — a partial directory listing invents free slots

1. Use the same three files. Return EIO from `readdir` at startup, then allow normal reads and writes. Choose NEW.
2. [command_scan_states](tools/system/bird-pair.patch) treats every end of enumeration as success. A directory open failure returns the selection, and an unknown entry with a failed `fstatat` is skipped. None establish that a slot is free.
3. **Observed** — On the interrupted scan the next target is occupied **0**. The fixture stops at the path decision. A later normal publication can replace it.
4. **Smallest fix** — Distinguish EOF from errors in the existing loop, propagate an unknown index and refuse to advance until a complete scan. Maintain the occupied-target check from `slot-select`, including after a crash between a write and retirement when the ring has no gap.

### manual-undo — reported failure replaces the slot and loses Undo

1. Overwrite a manual state with Undo enabled. Allow the file sync and rename to succeed but fail the parent directory sync.
2. [bird_save_publish](tools/system/bird-save.h) opens the old inode, then closes that descriptor when sync fails, even though the outcome is `BIRD_VISIBLE`. `bird_save_end` reduces it to false. [task_save_handler and save_state_cb](tools/system/bird-publish.patch) treat this as an unpublished save. The previous Undo, if present, can refer to an unrelated operation.
3. **Observed** — The caller sees failure, the slot contains the new bytes and the old descriptor is gone. In `manual-control` the earlier file sync fails and the old slot remains intact.
4. **Smallest fix** — Return the already opened descriptor on a visible replacement too. Preserve the three outcomes in the task and install Undo on both visible outcomes, while reporting uncertain durability and withholding slot retirement until committed. No new read or sync.

### bor-crash — OpenBOR loads halves of different checkpoints

1. Use a game with changing script data. Save level 1, then save level 2. Stop the process after it publishes script 2 and before the level rename. Reopen.
2. [saveScriptFile](tools/system/openbor.patch) calls [bird_bor_checkpoint](tools/system/bird-openbor.c). It stages both, links the old script under a random `.old` name, publishes the script and then the level table. Rollback runs only on a returned error. The pending list belongs to the dead process. Neither `bird_bor_open` nor `loadGameFile` replays the interrupted pair.
3. **Observed** — A child dies at the second rename. On reopening the provider, the accepted level table says **1** and the active script says **2**. `bor-control` gives 2 and 2. The old script can survive under a hidden name.
4. **Smallest fix** — Give the existing recovery link a deterministic title/difficulty identity, record which level generation it protects and refuse to use a mixed set. Resolve it when loading the checkpoint, before the first script read. Cover a first script with no prior file too. A single versioned checkpoint containing both byte ranges, with legacy reads, avoids two independent publications and their extra barriers.

### ds-exit — the last failed DraStic battery write dies with the process

1. Fill storage just before a changed battery sector is flushed. Quit before DraStic writes another sector. Free space after leaving.
2. [drastic-save.c](tools/system/drastic-save.c) retains a full dirty image in thread-local memory on `cart_close → publish` failure. `fault` signals the [on-screen error](tools/system/drastic-touch.patch). There is no transfer to the OS claim store. [The wrapper](tools/system/start_drastic.sh) cannot access the image once the process exits.
3. **Observed** — The old cartridge remains intact but the final changed sector and any retry copy are absent after exit. `ds-control` frees space and writes another sector **before** exiting, which commits both.
4. **Smallest fix** — On failed publication of a complete, validated image, put that image and its resolved destination into an error-only RAM rescue claim. Retire it on a successful retry. Keep the warning on failure. Never promote a partially constructed first file.

### ds-slot — conditional exposure of a DraStic state opened for truncation

1. With a valid numbered `.dss` slot, open its live path for binary overwrite through the supplied adapter. Interrupt the process immediately.
2. [fopen and fopen64](tools/system/drastic-save.c) stage cartridge changes only. A slot passes directly to libc. The hook tracks `rb` for restoring cartridge bytes. [start_drastic.sh](tools/system/start_drastic.sh) maps the live savestates directory.
3. **Observed at the adapter boundary** — `wb` truncates the previous slot to zero before any new payload arrives. This demonstrates the missing protection if a supplied binary uses this write pattern. Its actual mode and any independent temporary-file protocol are outside the open tree. Do not count this as an observed failure of a particular binary.
4. **Smallest fix** — For a confirmed direct-write mode, redirect just the slot writer to a sibling temporary stream, publish after successful close and complete-format validation, and leave the previous slot on any error. If the provider already stages, keep its existing protocol. Move any durability work to the slot writer.

## Choosing the right save

[Run the checks](#reproduce) by name, or run the `routes` and `switches` groups. The tests use the [generated provider tables](tools/system/content-tuples.sh), the production path and migration functions, real files, and the carry helper's own host decision screen. No player folders are mounted. The native path in [bird-run.h](tools/system/bird-run.h) calls `save_paths`, `adopted`, `owned_saves`, and then `carried` for a RetroArch game. [run-content.sh](kernel/rocknix/stock-root/run-content.sh) has its own calls to the scope commands.

These are routing errors unless an overwrite is stated. A different game or profile still has to write at the shared path to destroy the original. An omitted copy can make a game look fresh even while its prior progress remains on the card.

### Second card

[bird-owner.h](tools/system/bird-owner.h) removes the card-specific prefix so a moved game can continue. A note under `Saves/.games` records which game uses the untagged path. Different games can get an @ suffix. An ambiguous first use can copy pre-existing progress to `@was`.

#### card-retry — the backup can be the wrong game

1. Remove a game from the first card, leaving its old save. Use a different game of that name on card two. Let the background copy fail with ENOSPC, free space, save in the new game and start it again.
2. `owned_saves → keep_was` writes WAS_DUE and the owner, double-forks and lets the game run. The worker's result is not returned to the game. A retry reopens the original **path**, whose contents can now be different. A sufficiently late first copy has the same problem.
3. **Observed** — Force the first backup rename to fail. Wait on the copy lock, simulate the new game writing, then retry. WAS_KEPT is now set but `@was` contains **the new game's bytes**. `card-control` preserves the original normally.
4. **Smallest fix** — Keep the old path read-only for an ambiguous owner until the worker succeeds. Assign new writes a tagged destination or an error-only claim if copying is still due. On retry compare against the pinned original generation. A successful copy of a new source cannot settle the old debt. Keep launch asynchronous.

#### card-owner — an unreadable ownership note grants the original path

1. Establish different games under the same title on two cards. Change the first-card game and make the note unreadable just for its next open.
2. `owned_saves → owner_tag → owner_of` maps missing, short, malformed and failed reads to zero. For a first-card game that means no comparison. The initial `access` shortcut also accepts any error.
3. **Observed** — A single EIO allows the changed game to run untagged in the original save folder although a note exists.
4. **Smallest fix** — Propagate missing, valid and unknown separately from both lookups. Only ENOENT permits the no-owner shortcut. Leave both sets alone and refuse the affected launch on uncertainty.

#### card-read — a short read gives the same game a different identity

1. Read a title normally. During recognition on the next insertion, return only one byte for the first sample of a longer file.
2. `game_mark` uses the file length from `fstat` but accepts every nonnegative `pread` count, even zero. `owner_tag` can then choose a new place for the same game.
3. **Observed** — The same file has two distinct, nonzero results. A hard EIO on an ordinary single-file game already returns zero.
4. **Smallest fix** — Require exactly the expected bytes remaining in that sample, up to PIECE. Retry EINTR or finish a short read, and refuse on premature EOF. No extra read for a complete sample.

#### card-disc — removing a referenced file changes the playlist's owner

1. Start with a playlist and its referenced disc. Leave the list readable but remove its first member, as during an incomplete card copy or removal of a linked target. Try recognition again.
2. `named_file → game_mark` returns the partial identity when `depth && gone(now) && !access(path, R_OK)`. The [library index](bird-library-index.py) also omits unavailable members from `fingerprint`.
3. **Observed** — A different nonzero identity is accepted. Whether the emulator can continue on other media is provider-dependent. Even a failed launch can have created a misleading note.
4. **Smallest fix** — Treat an explicitly named but unavailable component as unresolved. Do not create an owner or allocate a replacement path from a partial observation. Leave the old note intact.

#### card-samples — two editions can share a save without a warning

1. Play an edition on a second card. Substitute another second card with the same title and length whose content differs only between the sampled ranges.
2. `game_mark` samples eight 4 KiB pieces. `owner_tag` accepts matching observations as proof of identity. The index reads the same pieces. No complete comparison of the two games is made at launch.
3. **Observed** — A change at offset 8192 in a 128 KiB fixture does not alter the selected save or state path. Both editions are assigned the original folder.
4. **Smallest containment** — Treat a newly seen card's matching sample as ambiguous. Preserve the old generation until identity is settled. Compare full content during the existing background catalogue work on ambiguous titles, or default a new edition to a separate tagged path. Do not read a whole disc on launch.

#### card-cores — one emulator's copy suppresses another's

1. Have different games of the same name on the two cards and pre-existing batteries for two cores. Open the second game first with Gambatte and then with mGBA.
2. `owned_saves → own_place` records the completed copy using title and game tag alone. The source and destination folders, however, include the emulator.
3. **Observed** — The Gambatte copy succeeds. The mGBA call reports success without copying its pre-existing battery to the tagged folder. It is still in the untagged folder. A separate carry decision may offer a different core's save.
4. **Smallest fix** — Key completion by the destination provider as well as title and tag. Honor old markers only for a verified copy. Apply the same scoping to deferred `@was` work.

### Player profiles and title names

#### profile-ds — another player's file is backed up

1. Give players one and two different DS batteries for the same name. With two active, introduce a second-card title needing an original backup.
2. [start_drastic.sh](tools/system/start_drastic.sh) chooses `Bird/players/2/nds` for the second player. [places](tools/system/bird-players.c) covers savestates but does not bind that directory over ROMS/NDS. [keep_was and owned_saves](tools/system/bird-owner.h) hardcode `DATA/ROMS/NDS` for both the original and the tagged copy. An old real profile backup directory can diverge too.
3. **Observed** — The backup is marked complete beside player one's battery and contains player one's bytes. A new save can replace player two's original without that protection.
4. **Smallest fix** — Resolve the effective DS backup directory once and pass that same path to both ownership operations and the provider. For DS states, preserve the corresponding stem's numbered slots on an ambiguous transition as well. Refuse on unresolved legacy directories.

#### profile-name — two distinct first-card titles share a provider stem

1. Put different titles at `NDS/A/Pair.nds` and `NDS/B/Pair.nds` on the first card. Play each as the same person.
2. [build_model](bird-library-index.py) appends both first-card entries. The by-name duplicate filter is inside `SecondCard.files`. [owned_saves](tools/system/bird-owner.h) reduces both to `NDS/Pair.dsv` and skips first-card ownership with no note. DraStic sees the same stem for the battery and numbered slots. [bird_bor_open](tools/system/bird-openbor.c) likewise derives the title from the archive basename.
3. **Observed** — Both DS launches pass the router with the same provider filename. This checks the name decision. No supplied binary is needed for it.
4. **Smallest fix** — Apply the existing by-name conflict detection to first-card entries during indexing, including case folding. Disambiguate later titles with a stable alias or refuse the conflicting title with an actionable rename prompt. Preserve the existing owner's path and do not silently reassign it when listing order changes.

#### profile-lock — profile setup can proceed without the writer lock

1. Have a writer holding its lock while the supervisor is restoring a profile. Let the profile process fail to open the same lock once.
2. [enter → after_the_writer](tools/system/bird-players.c) loops only while the fd is valid and the error is EWOULDBLOCK or EINTR. An open error or other lock failure falls through to true. `put_in_place` can then uncover the old folders during a path-based write.
3. **Observed** — A real exclusive lock remains held while the gate returns success after an injected open error.
4. **Smallest fix** — Require a valid fd and a successful flock for both locks. Use the existing blocked transition on every other error. Keep both held through remapping.

#### profile-scan — a job disappears from the switch check

1. Leave a job in RAM. Fail a directory read during a player change.
2. [change_to → saves_finished → saves_waiting](tools/system/bird-players.c) accepts a failed enumeration of the runtime or claim directory as EOF. It can skip the retry entirely. A path-only job still refers to the logical folder after remapping.
3. **Observed** — The check sees a job without faults and says no save is waiting on one EIO with the same contents.
4. **Smallest fix** — Reset and check errno at each enumeration boundary. Treat incomplete scans as waiting. Hold the same writer locks through the final check and transition. Longer term, bind each claim to the profile at capture and verify it in the worker. Also see [ra-player](#ra-player--an-unreadable-player-transition-permits-the-writer).

### Emulator switching

The [switch gate](tools/system/bird-carry.h) checks the last core and launches [bird-carry](tools/system/bird-carry.c) on a change. `carry-control` verifies that the normal helper can ask and a Back decision prevents launch. The failures below can strand the last core's progress even though its files initially remain intact.

#### carry-note — a failed read selects the wrong last core

1. Play on mGBA with current progress there and stale Gambatte progress. Switch back to the default while the `.cores/GB/Pair.gb` read fails.
2. `carried` uses `load(...) > 0` as a presence check and assumes the usual core otherwise. It skips the helper entirely when starting that core.
3. **Observed** — EIO on the mGBA note permits launch with the stale Gambatte path and no prompt.
4. **Smallest fix** — Distinguish a truly absent note from an unreadable or incomplete one. Treat the latter as unknown, as the helper already does for sync's `?`, or return to the menu. No extra successful read.

#### carry-name and carry-exec — launch proceeds on helper error

1. Switch cores for a title whose valid leaf is 235 bytes including the extension, or make the helper unavailable during the switch.
2. `bird-carry.c:main` copies the whole leaf before removing the extension. A `NAME_MAX - 20` buffer rejects this input with 2. A failed `execv` exits 127. `carried` stops only on 3 or an interrupted user session, and even permits spawn, wait and abnormal child failures. The scripted route checks only 3 as well.
3. **Observed** — Both 2 and 127 permit the game to start without a carry decision. The title is within [the catalogue bound](generate-launcher-catalog.py).
4. **Smallest fix** — Require a normal zero exit to proceed after requesting carry. Propagate a blocked result through the scripted route too, including failure of its adoption precondition. Check final derived names individually, as the copy code already does, rather than rejecting an otherwise valid leaf before removing its extension.

#### carry-resume and carry-claim — unavailable evidence is treated as no progress

1. Have the old emulator's only current progress inside a paired automatic point, or in a RAM claim. Fail opening that point or the claim's `0.path` during a switch.
2. `has_some → resume_knows_more` conflates failed reads with an absent state. `on_its_way` also maps failed directory, open and read operations to no matching job. `who_had_it` can find nothing, and `settle` records the new core.
3. **Observed** — The production readers recognize both fixtures before the fault. With EIO on the selected evidence, both switch runs return success and write the new last-core note despite a test screen configured to go back on any question.
4. **Smallest fix** — Carry unknown status through both functions. Use the existing trouble/Back route on I/O errors. Keep genuine ENOENT distinct and do not record a switch on uncertainty. No extra successful read.

#### carry-regions — agreement in one region replaces the other two

1. Have a PicoDrive Sega CD save A. Give Genesis Plus GX U=A, E=B and J=B. Switch to Genesis Plus GX without agreeing to an overwrite.
2. `look_cd` chooses the differing region U. `main` compares that file to `need[0]` and treats the destination as equal. `unfinished` spots that the other regions differ and `carry` replaces them without asking. The equal branch also skips `resume_aside`.
3. **Observed** — The helper returns success even with Back as the only screen answer. E and J become A. The displaced regional contents remain under `.bird-1`. This is recoverable and may coincide with finishing an interrupted transfer, but there is no proof that this was one.
4. **Smallest fix** — In the existing `unfinished` comparison distinguish absent members from differing nonempty members. Ask before replacing a different member unless a matching transaction is known to be pending. Reuse the existing unequal branch to protect the destination point.

### Updates and migration

[forget_adopted](kernel/rocknix/provision/offline.py) invalidates a migration marker on a build switch. [bird-adopt.h](tools/system/bird-adopt.h) brings files from old per-binary directories to shared folders for a core. It can run at idle or per title. The old trees remain a recovery source. These checks start at that migration boundary. They do not install an update.

#### adopt-scan — a partial migration is marked complete

1. Put a game with a battery under an older Gambatte directory. Fail the first read of the Saves directory. Finish migration and launch the game.
2. `adopt_all` does not distinguish readdir failure from EOF. It goes on to sync the volume and create `Bird/state/saves-p2`. `adopted` sees that marker and skips the title. Nested scans in `adopt_below`, `older_files`, `adopt_title`, `newest_state` and `adopt_states` can also silently omit files. A failed state-root open can skip the loop entirely.
3. **Observed** — The marker exists, launch proceeds, and the old battery is absent at the active path. `adopt-control` copies it.
4. **Smallest fix** — Propagate every incomplete scan to `adopting.failed` or the global result, including missing permission to read a known root. Withhold both the per-title record and global marker until a complete pass. The existing retry needs no additional normal pass.

#### adopt-name — a real save is mistaken for a backup

1. Migrate the game `Pair.bird-edition.gb` with its genuine battery `Pair.bird-edition.srm`.
2. `progress_name` excludes any occurrence of `.bird-`. `look`, `bring` and `adopt_states` reuse this predicate.
3. **Observed** — The global marker is created but the game starts without the old battery.
4. **Smallest fix** — Match the precise backup suffix at the end of the name, including its numeric component. Preserve ordinary stems containing that text.

#### adopt-aside — publication leaves no active copy

1. Migrate newer progress over a nonempty, different existing battery. Let staging succeed and fail the final rename after the backup move.
2. `place` uses `set_aside` to move the previous file, then tries to rename the stage into its place. On failure it unlinks the stage. No rollback restores the canonical name.
3. **Observed** — The active path is absent. The old active contents remain in `.bird-1` and the migration source remains in its original folder. A later successful retry may repair the omission.
4. **Smallest fix** — Restore the displaced name on a returned error if still absent. For power-cut coverage use a copy for this exceptional conflict before the final replacement, or refuse automatic replacement and surface the conflict. Keep the usual first copy unchanged.
