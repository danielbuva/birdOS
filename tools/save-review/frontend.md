# Loading a game, choosing a slot and saving a checkpoint

[Reproduction instructions](README.md#reproduce). The RetroArch tests use the same state writer as [the queue tests](writers.md). The two launch tests additionally use the patched frontend from `RA_INPUTS`. The native provider cases exercise birdOS's adapters. They do not run a commercial title or the owner's emulator.

## ra-load — an existing battery becomes a blank one

1. Start with a good battery and no applicable automatic state. Have the first file validity check fail transiently. Leave the game with a blank or newly initialized battery of the same size after storage recovers.
2. RetroArch `save.c:content_load_ram_file` returns on `!path_is_valid(ram.path)` **before** [the birdOS failed-read branch](../system/bird-pair.patch) could protect or block it. `content_load_ram_file` can return false for a normal first run too. [bird_record_capture → bird_record_publish → bird_ram_write](../system/bird-pair.h) sees a readable, equally long file at exit and replaces it. A periodic battery flush can do the same.
3. **Observed** — Model one false validity result with EIO on a real file. The synthetic cartridge stays blank, the real publisher succeeds and the original 512 bytes are gone without a `.bird-1` copy.
4. **Smallest fix** — Replace that one validity test for these local paths with a stat that distinguishes ENOENT. On uncertainty set `bird_blocked` before the return, including for periodic saves, and surface an incomplete session. Do not rely on errno surviving a VFS wrapper. No second lookup on success.

## ra-auto — one failed lookup skips both resume and preservation

1. Close at A and wait for the automatic state to reach the card. Fail just the next startup lookup. With no claim left in RAM, start fresh and close at B.
2. `runloop.c` calls `command_event_load_auto_state`. The [early return](../system/bird-handover.patch) when no state is held and the disk lookup fails bypasses `bird_resume_state` altogether. No refusal path sets `bird_keep_auto`. The [writer](../system/bird-handover.h) receives a normal replacement.
3. **Observed** — The patched command returns false on the injected EIO. The next close writes B over A without making a slot. This also explains why testing only the state decoder misses the problem.
4. **Smallest fix** — Keep the existing RAM preference. In the disk branch distinguish a missing file from an unknown result using the existing lookup. On the latter arm the existing keep path or block automatic replacement for this run. Pair with [ra-keep](writers.md#ra-keep--a-refused-automatic-state-disappears).

## slot-select — browsing an older state makes “NEW” replace a different state

1. Enable incremental states and keep three. Have slots 0, 1 and 2 occupied, slot 3 free. In Load State move to 0. Choose Save State, shown as NEW. There is no need to actually load slot 0.
2. [bird_menu_turn → bird_menu_slot](../system/bird-menu.h) changes `settings->ints.state_slot`. [command_event_main_state → command_event_get_next_savestate_auto_index](../system/bird-pair.patch) advances the browsing selection, ignoring the free position computed at startup. The task writes the resulting path. The same issue occurs without a limit when browsing below the highest slot.
3. **Observed** — The production selection code targets occupied **1**. The ordinary `slot-control` selects 3. The overwritten bytes might be temporarily recoverable with Undo until another save or exit.
4. **Smallest fix** — Store the next free index separately when the existing scan runs. Update it only on successful publication or retirement. Use the browsing selection solely for loading. For a NEW save, refuse an occupied target using the inode already returned by `bird_save_begin`, and rescan off the input path if needed.

## slot-scan — a partial directory listing invents free slots

1. Use the same three files. Return EIO from `readdir` at startup, then allow normal reads and writes. Choose NEW.
2. [command_scan_states](../system/bird-pair.patch) treats every end of enumeration as success. A directory open failure returns the selection, and an unknown entry with a failed `fstatat` is skipped. None establish that a slot is free.
3. **Observed** — On the interrupted scan the next target is occupied **0**. The fixture stops at the path decision. A later normal publication can replace it.
4. **Smallest fix** — Distinguish EOF from errors in the existing loop, propagate an unknown index and refuse to advance until a complete scan. Maintain the occupied-target check from `slot-select`, including after a crash between a write and retirement when the ring has no gap.

## manual-undo — reported failure replaces the slot and loses Undo

1. Overwrite a manual state with Undo enabled. Allow the file sync and rename to succeed but fail the parent directory sync.
2. [bird_save_publish](../system/bird-save.h) opens the old inode, then closes that descriptor when sync fails, even though the outcome is `BIRD_VISIBLE`. `bird_save_end` reduces it to false. [task_save_handler and save_state_cb](../system/bird-publish.patch) treat this as an unpublished save. The previous Undo, if present, can refer to an unrelated operation.
3. **Observed** — The caller sees failure, the slot contains the new bytes and the old descriptor is gone. In `manual-control` the earlier file sync fails and the old slot remains intact.
4. **Smallest fix** — Return the already opened descriptor on a visible replacement too. Preserve the three outcomes in the task and install Undo on both visible outcomes, while reporting uncertain durability and withholding slot retirement until committed. No new read or sync.

## bor-crash — OpenBOR loads halves of different checkpoints

1. Use a game with changing script data. Save level 1, then save level 2. Stop the process after it publishes script 2 and before the level rename. Reopen.
2. [saveScriptFile](../system/openbor.patch) calls [bird_bor_checkpoint](../system/bird-openbor.c). It stages both, links the old script under a random `.old` name, publishes the script and then the level table. Rollback runs only on a returned error. The pending list belongs to the dead process. Neither `bird_bor_open` nor `loadGameFile` replays the interrupted pair.
3. **Observed** — A child dies at the second rename. On reopening the provider, the accepted level table says **1** and the active script says **2**. `bor-control` gives 2 and 2. The old script can survive under a hidden name.
4. **Smallest fix** — Give the existing recovery link a deterministic title/difficulty identity, record which level generation it protects and refuse to use a mixed set. Resolve it when loading the checkpoint, before the first script read. Cover a first script with no prior file too. A single versioned checkpoint containing both byte ranges, with legacy reads, avoids two independent publications and their extra barriers.

## ds-exit — the last failed DraStic battery write dies with the process

1. Fill storage just before a changed battery sector is flushed. Quit before DraStic writes another sector. Free space after leaving.
2. [drastic-save.c](../system/drastic-save.c) retains a full dirty image in thread-local memory on `cart_close → publish` failure. `fault` signals the [on-screen error](../system/drastic-touch.patch). There is no transfer to the OS claim store. [The wrapper](../system/start_drastic.sh) cannot access the image once the process exits.
3. **Observed** — The old cartridge remains intact but the final changed sector and any retry copy are absent after exit. `ds-control` frees space and writes another sector **before** exiting, which commits both.
4. **Smallest fix** — On failed publication of a complete, validated image, put that image and its resolved destination into an error-only RAM rescue claim. Retire it on a successful retry. Keep the warning on failure. Never promote a partially constructed first file.

## ds-slot — conditional exposure of a DraStic state opened for truncation

1. With a valid numbered `.dss` slot, open its live path for binary overwrite through the supplied adapter. Interrupt the process immediately.
2. [fopen and fopen64](../system/drastic-save.c) stage cartridge changes only. A slot passes directly to libc. The hook tracks `rb` for restoring cartridge bytes. [start_drastic.sh](../system/start_drastic.sh) maps the live savestates directory.
3. **Observed at the adapter boundary** — `wb` truncates the previous slot to zero before any new payload arrives. This demonstrates the missing protection if a supplied binary uses this write pattern. Its actual mode and any independent temporary-file protocol are outside the open tree. Do not count this as an observed failure of a particular binary.
4. **Smallest fix** — For a confirmed direct-write mode, redirect just the slot writer to a sibling temporary stream, publish after successful close and complete-format validation, and leave the previous slot on any error. If the provider already stages, keep its existing protocol. Move any durability work to the slot writer.
