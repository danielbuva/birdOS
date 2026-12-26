# The writer queue, automatic states and PSP savedata

[Run any named check](README.md#reproduce). A and B are successive versions for the same player, title and target. The closing game leaves a directory named `unsaved-ID` under `/run/bird` in RAM. A complete `job` makes it eligible to write. A `failed` record can still supply a resume and be retried. `superseded` should leave an older failure available only for manual rescue. A successful writer retires its own directory as `done-ID`.

## ra-clock — the older session wins on a clock correction

1. Keep the writer busy. Close a game at A, set the clock back, resume, advance to B and close again while both jobs are waiting. Start the game again or let both drain.
2. [Clock](../../apps/clock/clock.c) can set real time. [bird-handover.h](../system/bird-handover.h) selects the greatest modification time in `bird_claim_find`. [bird-save-queue.h](../system/bird-save-queue.h) drains the smallest first in `next_save` and compares the same times in `newest_claim`. [bird-close.h](../system/bird-close.h) and PSP's [BirdPending](../system/bird-psp-resume.h) and [BirdPointSupersede](../system/bird-psp-job.h) use that order too. Equal timestamps also lack a common tie-break.
3. **Observed** — Backdate only B's job. Relaunch selects A and the real writer ends with **A on disk**, even after writing B. With the clock in order, `ra-control` selects and writes B. The fixture uses a state without a separate battery so a mismatched battery cannot mask the reversal.
4. **Smallest fix** — Assign an increasing per-boot sequence at the existing serialized launch. Carry it in the claim name or existing metadata, including rescue-only records. Compare that one sequence in selection, drain, retry and supersession. No card access or wait is needed. Keep the invocation ID for scope lookup.

## ra-marker — retry replaces a successful save

1. Have the card refuse A. Make space, resume A and leave at B. Exhaust space or inodes on **the RAM filesystem** just as the writer tries to mark A obsolete. Relaunch or retry failed saves.
2. [bird_job_run and bird_write_save](../system/bird-handover.h) commit B, call [bird_claim_supersede](../system/bird-close.h) and remove B's claim. The latter ignores creation errors on `superseded`, unreadable paths and directory traversal failures. [requeue_failed](../system/bird-save-queue.h) now sees A as newest. PSP's `BirdPointSupersede` has the same unchecked marker.
3. **Observed** — Force only the marker creation to fail with ENOSPC. Writer result 0, disk B, relaunch A. After retry, disk **A**.
4. **Smallest fix** — Return a status from the existing sweep. If the job date, complete enumeration, target read or invalidation is uncertain, keep B's claim eligible as the newest, and report incomplete. Only retire B after successful invalidation. Apply the same rule to the direct writer before removing its protective copy. No extra successful-path I/O.

## ra-interval — a crash makes a committed periodic save go backwards

1. Leave a failed claim A. Resume, enable automatic state intervals and advance to B. Kill the frontend just after its interval rename and before it invalidates A. Relaunch in the same boot.
2. RetroArch `runloop.c` calls `content_save_state_automatic` in `tasks/task_save.c`. [bird-handover.patch](../system/bird-handover.patch) checks `bird_state_pending` for jobs. A failed claim is held but no longer pending. [bird_record_commit](../system/bird-pair.h) protects the gap only for a closing record. [bird_state_open](../system/bird-handover.h) prefers A.
3. **Observed** — The child exits inside the rename wrapper after publication. The normal file contains B and a relaunch selects **A**. This needs an interval save and a surviving RAM directory, so it is a process crash case.
4. **Smallest fix** — Use `bird_state_held` instead of `bird_state_pending` in the interval guard. Leave B to the usual closing handoff. If intervals must continue during recovery, publish B as a newer claim before replacing the file. Also stop the closing fallback if a required protective copy fails.

## ra-keep — a refused automatic state disappears

1. Keep A on the card, for example after a core rejects it. Queue B with the instruction to keep A in a slot. Let the first lookup of A return EIO and subsequent operations succeed.
2. [bird_job_run](../system/bird-handover.h) copies only if `!lstat(path, &st)`, then records `kept` and writes B. [BirdWritePoint](../system/bird-psp-write.h) also treats any failed lookup as absence.
3. **Observed** — The RetroArch writer returns 0. B has replaced A and the available first slot is empty.
4. **Smallest fix** — Continue without a copy only on ENOENT. On other errors leave the job failed with its bytes. Use the same branch in both writers. This reuses the lookup already made.

## ra-aside — no active battery after running out of space

1. Open a longer save with a smaller core that would truncate meaningful bytes, or encounter an unreadable battery. Let the card fill before creating the new file.
2. [bird_ram_write](../system/bird-pair.h) moves the only old file to `.bird-N` via `bird_set_aside` before [bird_save_begin](../system/bird-save.h). A crash in this gap also leaves the expected path absent.
3. **Observed** — ENOSPC on stage creation leaves **only** `game.srm.bird-1`. This is recoverable. The next battery lookup at `game.srm` sees no save.
4. **Smallest fix** — Refuse the conflicting write and send the new bytes down the existing rescue path. To support automatic conversion, make the backup without removing the active file and publish only after both copies are safe. Pay that cost only during conversion.

## ra-player — an unreadable player transition permits the writer

1. During a failed profile change the folders are unmapped and the player marker is `-`. Let opening that marker fail once, with a job still waiting for a logical path.
2. [nobody and put_in_place](../system/bird-players.c) use `-` to prevent writes into the uncovered first player's folders. [nobody_plays](../system/bird-save-queue.h) returns false on **any** open error. `drain_saves` is then free to start the writer.
3. **Observed** — The predicate blocks on a readable `-` and permits a write after one EIO opening the very same file. The fixture tests this gate. An actual cross-player overwrite also requires exposed folders, a pending job and a successful later write.
4. **Smallest fix** — Allow implicit player one only on ENOENT. Treat other open errors like the existing short-read case. Keep the job for retry.

## PSP multi-file saves

[SavedataParam::Save](../system/ppsspp.patch) adds PARAM.SFO before the data and companion files. [BirdSaveFiles](../system/bird-psp.h) syncs the stages and writes a note listing the moves. It publishes in reverse order, with PARAM.SFO last. `BirdFinishSave` runs on initialization and before a new transaction. The tests start with an old pair and replace both files. `psp-control` kills the child between the moves and verifies that ordinary replay completes the **new** pair. The four failures below all leave **new DATA.BIN, old PARAM.SFO and no note** after replay. A game's own validation may reject the mixed save.

### psp-publish — a returned error discards the transaction

1. Let the data replacement succeed and the PARAM.SFO rename fail with EIO. Start the game again.
2. `BirdSaveFiles::Publish` feeds a failed result into subsequent [bird_save_end](../system/bird-save.h) calls. The failed stage and remaining stages are unlinked. The note is unlinked even on failure.
3. **Observed** — The call reports failure, but the old data has already gone and replay cannot finish the new save.
4. **Smallest fix** — Once a complete note is durable, transfer stage ownership to replay. Close handles without abort-unlink on any subsequent failure. Retire the note only after all moves and directory sync succeed. This changes cleanup on error.

### psp-read — one interrupted recovery read consumes a good note

1. Crash after replacing the data. Inject one EIO while reading the whole, previously synced note. Retry without faults.
2. `BirdFinishSave` makes a single `read`, converts a negative result to empty text and unlinks the note when parsing fails. A short read has the same risk.
3. **Observed** — The second call has nothing left to replay.
4. **Smallest fix** — Retry EINTR, keep incomplete or unreadable notes and return an unresolved status. Block reads of the affected set and new transactions until recovery. Resolve a short read in recovery only. Do not infer that no moves happened solely from a parse failure.

### psp-retry — starting the next save destroys recovery

1. Crash at the same boundary. Start another save for this title. Fail the pending PARAM.SFO rename once during constructor replay. Retry.
2. `BirdFinishSave` returns void on failure. The constructor continues sweeping `.bird-save-*` in the same directory, including the pending metadata. The next replay treats ENOENT as a completed move. A subsequent `Note` can also truncate the one shared note.
3. **Observed** — Constructing and destroying the next writer without adding any data is enough to lose the remaining stage.
4. **Smallest fix** — Propagate unresolved replay to the constructor and startup. Skip sweeping, adding, loading and publishing while unresolved. A later retry can use the existing note.

### psp-cut — the exFAT replacement order invalidates replay's assumption

1. Replace an existing pair. Cut power during the last rename after the source entry removal is flushed and before the destination entry changes.
2. [kernel.sh](../system/kernel.sh) applies [exfat-replace.patch](../system/exfat-replace.patch). For an eligible synced regular file, `exfat_replace_file` removes and flushes the source first. The destination still names the **old** bytes at this boundary. `BirdFinishSave` interprets ENOENT on the source as proof of the opposite.
3. **Observed in a cut model** — Remove just the final stage after the child dies, preserving the destination and synced note. Real replay declares the mixed set finished. This models the two flushes, without claiming a physical card was cut.
4. **Smallest containment** — Record expected identities in the existing note from bytes being staged. On recovery verify a missing source against the destination. Retain the note and quarantine a mismatch. For lossless replay keep an independent generation until the set commits, or switch the game to a single published generation pointer. Missing bytes cannot be recreated for free.

## psp-mark — a newer in-game save looks unchanged

1. Leave a point, then replace the same title's save files with different, equally long files in the same second, or restore a backup with matching dates. Resume and save again.
2. [BirdMark and BirdResume](../system/bird-psp-resume.h) compare the disc ID and a sorted list of names, lengths and whole-second `st_mtime`. An incomplete directory scan can also resemble an empty title. The point is eligible if its title matches and it was not marked as a prior crash.
3. **Observed** — With timestamps at .100 and .800 seconds the exact inputs to the mark encoder are identical. The fixture proves mistaken eligibility. A later in-game write from that point is what could overwrite newer progress.
4. **Smallest fix** — Include `st_mtim.tv_nsec` from the same stat and reject incomplete scans or missing IDs. Version the mark and keep old points as refused. For timestamp-preserving imports, invalidate the affected point while importing or use a per-title generation advanced by every writer. No reread of game data at launch.

## psp-claim — the complete exit point is deleted when scheduling fails

1. Leave a running game with resume enabled. Let serialization and `0.path` succeed in RAM but fail the final job rename.
2. [BirdLeave](../system/bird-psp-resume.h) unlinks all three parts on any error. [bird_save_finish](../system/bird-close.h) can now remove the empty directory. A subsequent launch has only the old point.
3. **Observed** — A synthetic serializer completes the payload. Injecting a single final rename error leaves **no** `0.data`. This differs from being unable to capture a state at all.
4. **Smallest fix** — Track completion of the payload separately, retain it and any target on scheduling failure, mark the claim failed for rescue and do not expose a partial job. No new work on successful exits.
