# P1: which owner reads game settings

**Verified / source analysis, main 2f0e2eb5.** This is the local birdOS
contract, not a list of every optional upstream emulator's private
configuration key. The corresponding source check is
`python3 kernel/rocknix/tests/test-game-settings-owners.py`.

## Menu and game/system choices

State paths start at `/storage/bird-data/Bird/state/`. The menu's
generated setting declarations establish the exact file names (not display
labels). The launch owner reads the stored value instead of the label.

| Setting id | State file | Consumer |
| --- | --- | --- |
| `power-mode` | `power-mode` | tools/system/bird-perf.h |
| `resume-game` | `resume-game` | tools/system/bird-standby.c |
| `read-ahead` | `read-ahead` | tools/system/bird-ready.c |
| `game-start` | `game-start` | tools/system/bird-kept.h |
| `ds-3d` | `ds-3d` | tools/system/start_drastic.sh |
| `game-language` | `game-language` | tools/system/bird-session.h, bird-dsperate.h, start_drastic.sh; apps/player/play-fit.h |

The four game/system choice rows in `launcher/bird-choices.h`
share `play-choices`, not the files above. Row identity is the full
game address or `system:FOLDER`; fields are independently
inherited, not a whole-row overwrite.

| Choice | Field | Reader |
| --- | --- | --- |
| Emulator | core or `-` | tools/system/bird-choice.h, managed provider |
| Power | balanced/performance/saver or `-` | bird-choice.h then bird-perf.h |
| Open with | extras/fastest or `-` | bird-choice.h then bird-run.h |
| Starts at | title/resume | tools/system/bird-kept.h |

Other local game-setting owners:

- Picture (`apps/picture/picture.c`): aspect ratio, integer scaling
  and smoothing are `<platform>.ratio`, `<platform>.integerscale`,
  `<platform>.smooth` in
  `/storage/.config/system/configs/system.cfg`. All-system choice
  updates supported platform fields; provider fallback is system,
  unprefixed, global. The five Picture choices are not all in that file:
  bezel and screen effect use `picture-look` scoped by `*`, folder
  or folder/filename, read by `tools/system/bird-frame.h`.
- D-pad-as-stick: `dpad-stick` records a full path and mode override,
  read by `tools/system/bird-dpad.h`; the generated normal default
  is not stored merely by reading it.
- Game shortcuts: `apps/shortcuts/shortcuts.c` action/button table
  writes `shortcuts` in the state directory; `tools/system/bird-session.h`
  reads it. This is not a per-emulator remap. Keep externally chosen
  mappings separate from the installed default.
- Performance display level: `perf-look`, scope `*`, folder or
  folder/file, read/written by `tools/system/bird-stats-choice.h`.
- Music while in games: `music-in-games` is owned by the separate
  music service, not an emulator preference.
- Live zoom level/pan, fast-forward and currently selected state
  slot use the in-game owner (`tools/system/bird-menu.h` and
  `apps/player/bird-play.c`). `bird_zoom_word` is called from the
  ZOOM row with the left/right navigation; therefore zoom level is
  already reachable without stick clicks (Menu+D-pad pans). The menu
  shortcut hint still needs H3 capability review. Persistence of
  the slot and provider session values is the provider's responsibility;
  this local row mapping does not establish a separate file to migrate.
- DraStic: profile config `drastic.cfg` and `drastic.gptk`, copied
  from provider inputs by `tools/system/start_drastic.sh`; that
  script resolves five platform/game settings from system.cfg
  (hires_3d, threaded_3d, follow_3d_renderer, microphone_sensitivity,
  shader). Firmware language and user choices have separate handling.
- DSperate: `tools/dsperate/birdos.ini` establishes defaults; its
  own user/game config is a separate owner. The exact current source
  includes its pad, video, timing and save preferences.
- RetroArch's own settings/remaps/core options/overrides and standalone
  PPSSPP/DraStic menus are provider-owned. They cannot be represented
  exhaustively by the birdOS menu; preserve their files, not just values
  from the following table.

## Native RetroArch system.cfg reader

The complete declared key list in `tools/system/bird-session.h:bird_keys`.
These keys may be inherited provider settings rather than visible birdOS
UI rows. The reader has platform, system, unprefixed and global ranks;
the first two keys are global calls and do not use the platform rank.
The provider fallback owns unsupported combinations and file-dependent
policy. A key recognized here is not proof all its values are admissible.

| system.cfg key | Native owner or consumer |
| --- | --- |
| `system.autohotkeys` | session hotkey policy / small-player admission |
| `system.loglevel` | session admission; verbose falls back |
| `cpugovernor` | session admission; provider handles override |
| `retroarch.menu_driver` | native menu policy |
| `showFPS` | fps_show |
| `retroachievements` | session admission / achievements provider |
| `ai_service_enabled` | session admission / ai_service_enable |
| `ai_target_lang` | session admission |
| `ai_service_url` | session admission |
| `ratio` | aspect_ratio_index / small-player fit |
| `rotation` | video_rotation |
| `smooth` | video_smooth |
| `integerscale` | video_scale_integer |
| `integerscaleoverscale` | video_scale_integer_overscale |
| `shaderset` | shader admission / video_shader_enable |
| `videofilter` | filter admission / video_filter |
| `rgascale` | video_ctx_scaling |
| `bezel` | overlay admission / input_overlay_enable |
| `overlayset` | overlay admission |
| `rewind` | rewind_enable, platform policy |
| `incrementalsavestates` | savestate_auto_index / small-player keep policy |
| `maxincrementalsaves` | savestate_max_keep / small-player keep limit |
| `autosave` | automatic state / small-player resume policy |
| `netplay` | native admission, provider owns active netplay |
| `runahead` | run_ahead_enabled, run_ahead_frames |
| `secondinstance` | run_ahead_secondary_instance |
| `audiolatency` | audio_latency |
| `analogue` | input_player1_analog_dpad_mode / small-player fit |
| `renderer.colorization` | Gambatte provider admission |

**Coverage limit / needs-owner-review:** source scan of current local
declarations only. The pinned vendor script generates additional
platform defaults, and upstream core/remap/standalone menu declarations
may extend this table. Obtain their exact pinned source/defaults
before calling this every possible provider preference. P2–P6 must
exercise only original isolated positive records and exact scope/owner
behavior; no physical card, real saves or external account.

## P2: ordinary settings on fresh launch readers

**Verified / host.** `python3 kernel/rocknix/tests/test-game-settings-reopen.py`
uses the existing check-session command-line fixture and its existing
provider-table stand-in. Three original platform/core pairs (GB, GBA,
SNES) each start the mapping process twice against the same original
settings file. All 84 value comparisons pass, including inherited
global values, independent platform values, aspect/scale, rotation,
audio latency, analogue mode, run-ahead/rewind and save-state preference
values. Complete mapped settings match on each reopen and the original
config bytes remain identical. This tests the real local native mapping
with a host stand-in, not a launched emulator or all upstream settings.

The four existing ordinary Picture app tests
(`test_looking_changes_nothing`, `test_one_system`,
`test_all_systems_and_back`, `test_frame_and_effect`) also passed
with original card placeholders, real app reopen and exact retained
choices. Their source fixture touches only its disposable tree.
Other provider/application settings still need matched tests.

## P3: inherited defaults leave no per-game override

**Verified / host.** `python3 kernel/rocknix/tests/test-game-choice-default.py`
uses the existing plain-menu film's disposable-card adapter and actual
`choices_scan` / `choices_write` functions. A single original game
starts with explicit core, power, opening mode and title-start values
different from its system. Selecting all four inherited defaults
removes only the game row. The system row and an unrelated GBA row
match byte for byte. Rescanning recovers the inherited extras and title
values, zero core/power override, and a second identical reset produces
the same complete file. No other choice record, temporary file or actual
user data is touched. The four Picture app tests in P2 also exercise
returning Picture fields and looks to the normal defaults. Other
provider-owned reset semantics remain separate.

## P5: equal names in two systems

**Verified / host.** `python3 kernel/rocknix/tests/test-game-choice-identity.py`
uses two original identity strings named Original.bin under GB and
GBA. Each has different explicit and system values. The actual menu
writer changes the GB power choice while preserving every GBA byte;
both menu selections reopen independently. The actual native
`bird-choice.h` reader section, isolated before provider activation,
reads the respective core, power and opening decisions from the
same generated file in two fresh processes. All checks pass and
the file stays byte-exact across native reads. This verifies the
shared game-choice namespace rather than all provider-specific
settings; no game content or emulator runs.

## P6: provider changes retain the namespace identity

**Verified / host path decision only.**
`python3 kernel/rocknix/tests/test-game-provider-choice.py` generates
the real default/alternate tuples using the existing content-tuples
generator and current run-content declarations. The positive fixture
compiles the actual native choice/apply and save-path functions, with
an isolated original managed-profile marker and a stand-in for core
availability. Gambatte -> mGBA -> Gambatte for one original GB name
produces three expected namespace decisions: the two providers have
different save and state folders, and returning to Gambatte reproduces
both original paths exactly. Every read preserves the original choice
file including its unrelated GBA record. No save file or directory
is created by the pure path decision. This does not execute an emulator,
restore or migrate actual saves, or prove provider verification,
mounted packs or the full device persistence lifecycle.
