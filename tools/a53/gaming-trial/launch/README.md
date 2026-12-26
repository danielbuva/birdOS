# Two trials on the way from A to a game's first picture and sound

From a source study by Codex (2026-12-26). **Tried once on a handheld and closed: neither is in a build.** No sound piece was
refused at the start (75 of 75 taken at once), so there is no lost opening sound to fix. The copy arm was not sooner by more
than the spread between starts (one pass each, a Game Boy and a SNES game). Both apply
to RetroArch's pinned source after the patches of [apps.sh](../../../system/apps.sh); each patch's head says what was checked
on a computer. A third idea, the lost sound's fix, waits for what the first trial shows.

| Arm | Patches | Answers |
| --- | --- | --- |
| probe | `first-write.patch` | Is sound dropped at a game's start? RetroArch's PipeWire driver returns 0 for a write before the stream runs, and RetroArch counts it as played. The probe prints, when the game closes, how many writes and bytes were refused, at the start and after a saved place was loaded |
| copy | `first-write.patch`, `stock-copy.patch` | How much sooner is the first picture when the stock chain no longer builds a copy shader that only frame history (presets) and padded input (cores that draw on the GPU) use? |

**Run.** Build one RetroArch for each arm, bind it over `/usr/bin/retroarch` from memory, and alternate the two, ten warm starts
each, of a Game Boy and a SNES game, fresh and resumed, then three cold ones. The [opening kit](../opening) times them
(`run.sh split`), and RetroArch's log holds the probe's lines (`pwire-`).

**Keep** `stock-copy.patch` only if the first picture comes at least 5 ms sooner and the first picture, a screenshot, a preset
switched on and off, and a game that draws on the GPU look the same pixel for pixel. **Sound:** any refused byte with sound in it
is a fault to fix whatever it costs; `accepted_us` after `attempt_us` says how long the stream was not ready.

Judged and left out, by estimate, until something shows more: one PipeWire round trip less at a 64 ms buffer (a few ms, and it
risks the list of sound outputs), and not clearing 18 MB of new Dreamcast memory a second time (about 10 ms of a 1.5 s start,
with a saved-state format to check).
