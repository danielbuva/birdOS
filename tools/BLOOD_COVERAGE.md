# Where order matters in birdOS

Start with what a person could lose. This is a source review of `d0d3d3538` and the changes
named below. It says nothing about what is installed. Results below are from Blood 0.0.21 on a host.
The existing folders are listed by subject, not certified against this revision. None of these tools
go on a card.

## How to read the list

Risk is harm times likelihood, estimated from the path to the failure. These are priorities for
review, not rates measured on handhelds. Harm is 9 for loss of progress, data or startup,
3 for an unusable control, service or screen, 1 for power or a minor inconvenience. Likelihood
is 3 for an ordinary action or interruption, 2 for a particular overlap or a less common feature,
1 for multiple faults or an experiment that is off. Break ties in favor of data, then everyday use.
A row rates the consequence if a step is wrong. It doesn't say a bug exists.

**Blood** is useful when a second event can land between two steps or a failed operation can be tried
again. **Test** means run actual code on artificial input. A real panel, radio, card or battery
is needed to measure physical behavior. A name in the third column is an existing description in
`tools/NAME-model` unless linked otherwise. A dash means no prior Blood description of that part.
The last column identifies the gap even where a neighboring protocol already has a model.

## Progress, other data and startup

| Risk | What can go wrong | Existing Blood | What to check next |
| --- | --- | --- | --- |
| 27 | Leaving a game, a full card or a crash brings an old state back over new progress | save (model, slots, players) | Blood for a refused save crossing a manual load and a periodic save. Test real serialization, timestamps and short reads. |
| 27 | A new save state never makes it to the backup, or restore replaces a live one | — | Blood for comparing, copying, pulling the card and restoring. Test equal dates and sizes with different bytes. |
| 27 | Old save files imported on first play overwrite a newer local copy | save (only the wait) | Blood for adopting, saving the displaced file and retry after a cut. Test title matching. |
| 27 | A first start stopped during card expansion leaves no usable data partition | — | Blood for the two headers, bitmap, partition size and removal of the helper. Test geometry and sector contents. |
| 27 | An update or recovery starts an incomplete build or releases blocks still in use | update, parts, loader | Blood for joining trial selection to acceptance and for repair in pieces. Test actual FAT writes and full volumes. |
| 27 | A startup job races a press or power off, leaving a dark screen or no controls | start | Blood for a second press and a late reply during the early menu handoff. Test input and storage readiness separately. |
| 18 | A checkpoint loads the new level with an old script, or part of a PSP save | — | Blood for OpenBOR's two names and PPSSPP's replayable list of files. Test the real readers after a refusal. |
| 18 | A cut during an in-place DOS save loses every slot, or a slow writer publishes an old slot last | — | Blood for ZIP append repair and the separate ScummVM and EasyRPG worker. Test actual formats, short writes and directory sync. |
| 18 | A sync interrupted between files leaves a mixture, or restores over later play | save (sync treats replacement as one step) | Blood for journal replay, missing files and a second writer. Test content matching, grouped clocks, CD memory and VMU bytes. |
| 18 | A guest or restored player inherits another person's progress or loses their identity | save (folder mounts), game (film) | Blood for backup keys, returning a player, starting fresh and changing folders. Test directory errors, names and limits. |
| 18 | Changing the emulator silently takes an older save | save (carry) | Test format conversion. Extend Blood to three-way sync, several files and copied slots. |
| 18 | Swapping the second card opens the wrong title, copies the wrong state or stalls a launch | start (cards), save (names) | Blood for the actual mount and index handoff and a pull during work. Test identical names, disc sets and partial reads. |
| 18 | A shut lid or shutdown races a save, leaves a game running or loses the last save | power, save, game | Blood across shutdown, wake, retries and transfer of ownership. Test real timer boundaries. |
| 18 | A background hook outlives a launch, writes under a new player or delays a save | — | Blood for stop, reap, retry and mutual exclusion with play. Test real process groups. |
| 18 | An interrupted copy, move, file transfer or import removes the only copy | converter (whole card only) | Blood for final publication, replacement, undo and retry. Test individual paths, collisions, failure after the last byte and free space. |
| 18 | A loader or its fallback loops before Linux, or a verified system cannot be mounted | loader, start | Test exact built layouts and failure returns. Blood for verification and mount publication, including late refusal. |
| 18 | Converting a card loses the original, or the wrong backup is restored | converter | Test file mappings and recovery on artificial images. Extend Blood to backup corruption while half converted. |
| 18 | A damaged package or deleted part prevents launch or takes app data with it | parts (emulators), update | Blood for application installation, cancellation and removal. Test manifest parsing, package bytes, space accounting and retained settings. |
| 9 | An interrupted link session gives a guest the host's save or loses a resume point | game (linked, relay, join) | Test actual emulator disconnects and incompatible formats. Extend Blood to simultaneous radio users. |
| 9 | A core, native game or creative app truncates its own file before the new one is ready | — | Test each shared file API with failed writes and cuts. Use Blood only for a multi-step recovery protocol. |
| 9 | Loss of power damages file names, blocks or allocation records | save (ext4 open files), update (abstract FAT) | Test exFAT replacement, append, rename to a fresh name and torn writes with the real filesystem. |
| 9 | A second core or late kernel block is used too early | loader, [kernel split](kernel-split/model) | Test memory ordering, cache visibility and actual unpacking. Extend Blood to a late fault after mounting. |
| 9 | A low battery interrupts shutdown or the rescue of unsaved data | power (empty), save | Blood for a stalled final copy and the second request. Test real discharge margin separately. |

## A working screen, buttons, audio and connections

| Risk | What can go wrong | Existing Blood | What to check next |
| --- | --- | --- | --- |
| 9 | A game starts twice, or a crash or switch leaves the display or controls with a dead owner | start, game (life) | Blood for recording the launch, starting the child, cleanup, switching and a supervisor restart. Test return to the right row. |
| 9 | Menu taps, a hold or a shortcut also trigger a different action | — | Blood for the tap deadline, second press, button order and consumption. Test exact times, key repeats and remaps. |
| 9 | Power or the lid leaves the screen black or awake in a bag | power | Blood inside dispatch and cancellation, including a second request in transit. Test bounce and measured wake times. |
| 9 | A finished picture is reused too early, never displayed or held after a failed flip | — | Blood for user-space frame ownership, release and retry. Test pixel equality, tearing and actual light. Graphics driver excluded. |
| 9 | A sound route never unmutes, or the codec is taken twice | sound | Test physical output and volume. Blood for a service restart during an active session. |
| 6 | A Wi-Fi job turns off another app's connection, or a wake leaves it on or unusable | — | Blood for temporary users, explicit on and off, cancellation and wake. Test real joins, driver recovery and DHCP. |
| 6 | Bluetooth stays on, drops an active pad or headset, or never reconnects | game (link only), sound (output only) | Blood for session ownership, off, sleep and reconnect. Test pairing and actual devices. |
| 6 | A download, update or background index blocks a game or makes a partial file look complete | parts (mounts), update (already received) | Blood for cancel, final rename, foreground launch and shutdown. Test transfer errors and validation. |
| 6 | Music stops, plays twice or continues over a game after another app ends | sound (menu chime only) | Blood for background playback, pause, resume, termination and lid policy. Test decoding and mixing. |
| 6 | A disconnected controller leaves a held button or steals input on return | game (in-game menu) | Blood for grabs, release, sleep and reconnect. Test mappings, dead zones and event loss. |
| 6 | A bad look, catalog refresh or late storage reply loses the requested action | start (theme, early) | Blood for pending selection, cancellation and replacement. Test malformed indexes, fallback, navigation and redraws. |
| 6 | Screen-time limits charge idle time or ignore play, or an alarm rings twice | — | Blood for session ownership, sleep, end and snooze. Test calendar math, day changes and clock jumps. |
| 6 | A player cannot return from an app, a phone transfer or a network session | start (jobs), game (link) | Blood for owned services and cleanup. Test stream formats, timeouts, reconnection and error screens. |
| 3 | TV hotplug, screen choice or a game overlay leaves a blank display | sound (TV events), power, update (screen) | Test physical modes, scale, frame composition and hotplug. Blood for handoff across a mode change. |
| 3 | Clip, song, achievement or recent-game records land with the wrong player or appear twice | game (clips and films) | Blood for queued publication and retry after a crash. Test encoding, journal parsing and deduplication. |

## Battery and smaller losses

| Risk | What can go wrong | Existing Blood | What to check next |
| --- | --- | --- | --- |
| 3 | Charging runs past 70% or never comes back below the limit | power (logical cap) | Blood for a failed write, restart and restoration. Test actual voltage, readings and charging hardware separately. |
| 3 | A background job, menu animation, sleep lock or active radio drains the battery | power (one lock) | Blood for the last user leaving. Test idle wakeups, polling, throttling, heat and power on hardware. |
| 3 | Preferences, lists, favorites, notes or artwork disappear after a cut | — | Test the shared atomic writer, file formats and a full card. Blood for competing deferred writes and a player change. |
| 2 | A clock, queue or cache drifts, repeats work or claims stale results | — | Test clock math, media queues, scrapers, library indexes and cache invalidation with generated fixtures. |
| 1 | A cable starts a dark unit that cannot wake or keeps restarting | power (charger start, off) | Blood for the start decision, handoff and cable withdrawal. Test the actual power source and lid. |

## Reading the new work

Each new folder records rules, the source of each step, assumptions, bounds and a deliberately
broken variant. Some tests require a specific fault to remain reproducible. Read the verdicts in each README.
A source mark only records which source was read. It cannot establish that a model compiles
or describes every path. No existing model or shipping source is changed.

### Limits

Use [limit.py](backup-model/limit.py) from each new README to run **one package at a time**.
Each search stops at 100,000 states. The wrapper stops
the whole command after 60 seconds or 512 MiB of resident memory, sampled about every 100 ms
for its process group. Linux also gets a per-process address space limit. The sampled bound can
overshoot between looks. A timeout, cap, compiler error or missing verdict is inconclusive.

In `model_tests.blood`, the last argument to `explore` is whether a violation is expected.
A test with `true` needs a counterexample, including the deliberately broken controls. A test
with `false` demands a completed safety search with no counterexample. Terminal states are
intentional. These checks do not prove liveness or hardware timing.

The new packages have source marks for the revision reviewed. From the repo root,
`python3 -B tools/backup-model/limit.py python3 -B tools/model-marks.py` compares source text only.

### Added descriptions

| Folder | Specific question | Source issues |
| --- | --- | --- |
| [backup](backup-model) | Can a changed state be skipped, corrupted or restored over a live one? | [Findings](backup-model/FINDINGS.md) |
| [grow](grow-model) | Can an interrupted first-start expansion be retried with one damaged header? | [Findings](grow-model/FINDINGS.md) |
