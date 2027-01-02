# Card settings: shared preferences and compatibility (BA1)

Historical links to revision `42b42f23` are evidence only; the files
were removed from current main and are not current commands or inputs.

**Source-verified** against integrated main `3fbd0da5` (2027-01-02 UTC),
not measured hardware behavior. This is a file-format reference, not an
instruction to edit an installed card. Only disposable fictional profiles
belong in conformance fixtures.

## Namespace and ownership

In the tables, `state/` means DATA `Bird/state/`, normally
`/storage/bird-data/Bird/state/` at runtime. STORAGE means the separate
writable filesystem mounted at `/storage`, not the DATA root. Keep logical
paths, exact names and the meaning of absence. Preserve unknown provider
settings, unrecognized future choice values, and settings for currently
uninstalled capabilities. Never replace an existing profile with a seed.
Do not include private account data, device-bound identity or lock secrets in
public fixtures or portable exports. See [DATA_V1](../DATA_V1.md).

### Menu word settings

The current literal file names and values are declared in
[menu.generated.h](../../launcher/menu.generated.h). The
[launcher](../../launcher/bird-launcher.c) reads each ordinary setting on
entering its page and writes explicit choices. For the simple word files the
writer emits the word **without a line ending**, using a sibling temporary
file and replacement; selecting the empty choice removes the file. A reader
must also accept trailing LF and spaces (including older configurator
padding). Values are case-sensitive stored words, not translated display
labels. A missing, empty or unrecognized ordinary value displays the first
choice, except where the table explicitly says otherwise. That is an
interpretation, not a reason to overwrite the original. Several values are
consumed by other owners after a launch, so a menu interpretation alone is
not evidence of a hardware effect.

In the following table, **absent** denotes the ordinary default represented
by no file, and a slash separates alternatives (not bytes in a record).
All writes are by the menu unless another owner is named.

| File under `state/` | Stored alternatives | Meaning / consumer |
| --- | --- | --- |
| `recent-games` | decimal 0 through 36 | Recent list length, absent 9, 0 off. Menu choices 9/18/36/0; accepts one or two decimal digits and optional single LF, clamps at 36; keep exact supported intermediate counts. |
| `menu-dim` | `D11` / `D10` | On / off. Dimming state is distinct from saved brightness; see [Idle power](https://github.com/danielbuva/birdOS/blob/42b42f231ccb94d2b82f309e07a94623f7bdd33a/docs/IDLE_POWER.md#menu-dimming). |
| `brightness-step` | absent / `10` / `2` | 5 / 10 / 2 percent per press. |
| `volume-step` | absent / `10` / `2` | 5 / 10 / 2 percent per press; read by [volume owner](../../kernel/rocknix/stock-root/bird-volume.sh). |
| `power-mode` | absent / `performance` / `saver` | Balanced / performance / saver; [game performance owner](../../tools/system/bird-perf.h). Game/system override separate below. |
| `plug-in` | `on` / `off` | Start on external power or charge dark. Default is build-selected, not one assumed word for all handhelds. |
| `auto-sleep` | `0` / `5` / `10` / `30` | Off or minutes idle; absent is build-selected. |
| `off-after` | absent / `30` / `60` / `240` / `5` | 15 / 30 / 60 / 240 / 5 minutes asleep. |
| `resume-game` | absent / `always` / `off` | Resume when shut down from game / always last game / menu. |
| `language` | absent / `es` / `pt` / `fr` / `de` / `it` / `ru` / `zh` / `ja` / `ko` | English or selected menu language; missing language data is not permission to discard the preference. |
| `game-language` | absent / `off` | Use chosen system language where supported / provider default. |
| `power-light` | absent / `off` | Power indicator shown / hidden. |
| `low-light` | absent / `40` / `45` / `50` / `5` / `10` / `15` / `20` / `25` / `30` / `off` | Low-battery light threshold, absent 35%; off still permits warnings. |
| `pictures` | absent / `behind` / `rows` / `off` / `video` | Box art beside / behind / in rows / hidden / video. |
| `menu-sound` | absent / `clicks` / `music` / `both` | Off, clicks, music or both. |
| `bar-battery` | absent / `percent` / `icon` / `off` | Icon and percentage, percentage, icon or hidden except low battery. |
| `bar-wifi`, `bar-bluetooth`, `bar-clock` | absent / `off` | Show / hide each top-bar item. Not a radio switch. |
| `haptics` | absent / decimal `1` through `10` | Off or intensity. Legacy `light`, `medium`, `strong` correspond to steps 1, 4, 10 in the menu reader. |
| `keep-playing` | absent / `off` | Keep listening after leaving app / stop. |
| `notifications` | absent / `off` | On / off ordinary notifications; warnings remain. |
| `lid-sound` | absent / `off` | Continue audio with lid shut / sleep and pause. |
| `pip` | absent / `off` | Allow picture-in-picture / off. |
| `screensaver` | absent / `on` | Off / on. |
| `read-ahead` | absent / `on` | Off / prefetch as browsing. |
| `game-start` | absent / `title` | Last position / title screen; game/system choice may override. |
| `ds-3d` | absent / `sharper` | Native / higher resolution renderer choice. |
| `look-theme` | absent / `1` / `2` | First / second / third in the generic row; theme-specific owners below may use a different file. |
| `home-style` | absent / `games` / `systems` / `everything` | Everything / games / systems; a look with its own default stores explicit `everything`. |

The lock settings are separate owner-managed files (`state/lock-mode`,
`state/lock`, `state/lock-code`) for a menu's mode and its active state.
Preserve them privately, without normalizing, exporting, logging or adding
unlock-code fixture contents. Menu access is not a data-encryption format.

### Structured menu records

| File | Exact ordinary record; writer/reader and compatibility |
| --- | --- |
| `state/battery-policy` | Four binary bytes: ASCII `B1`, an unsigned percent from 50 to 100 in steps of five, and 0 or 1 for the passthrough choice. The menu/Battery owner edits a single combined record; [decoder](../../launcher/bird-battery-policy.h) shared with the power owner. Absent menu value 80/0 when policy available; absence of capability is not a new preference. This is stored user policy, not live battery capacity or device calibration. |
| `state/button-layout` | Older controller layout word: absent/`nintendo`, `xbox`, `playstation`, `dreamcast`, `gamecube`, `neogeo`. |
| `state/button-style` | Older hint style word: absent/`plain`, `colour`, `purple`, `no-letters`. If unsupported by selected legacy layout, use its first style. |
| `state/button-controls` | New `1 TYPE APPEARANCE COLOR\n` with ASCII spaces. Type: `normal`, `swap-ab`, `swap-xy`, `swap-both`, legacy `legacy-cube`. Appearance: `nintendo`, `xbox`, `playstation`, `dreamcast`, `gamecube`, `neogeo`, `nes`, `famicom`, `no-letters`; color: `plain`, `colour`, `purple`. A complete version-1 tuple takes precedence; otherwise read the old two words. Menu saves this on explicit change, not on read; keep both old files for older builds. [Layout reader](../../launcher/bird-layout.h), [BUTTONS](../BUTTONS.md). |
| `state/theme-choice-LOOK` | Per-look index: single ASCII digit, index less than that look's theme count; current menu writes digit and LF. Look owns index meaning. |
| `state/view-LOOK` | Single ASCII digit, index less than that look's view count. Read/write by look-enabled menu. Per-look file meaning does not follow another look. [Theme/view owner](../../launcher/bird-look-theme.h). |
| `state/home-tiles` | Two to 18 ordered tiles using stable root IDs separated by spaces; a system or game tile is a line of its own, address, TAB and display name (for example `system:SNES<TAB>SNES`). Settings and Quit must appear; current file bound is 4,094 bytes. Written by menu; keep absent-content addresses and names intact. Not translated labels or generated numeric indexes. See [Home](../MENU.md) and [writer](../../launcher/bird-home.h). |
| `state/quick-settings` | Experimental opt-in editor. Header `bird-quick 1\n`, then 1–6 distinct stable words each ending LF. Supported words: `search`, `random`, `brightness`, `wifi`, `settings`, `sleep`, `button-type`. Missing/unsupported record uses current defaults; no boot-time migration. Preserve when experiment is unavailable. [Owner](../../launcher/bird-quick-edit.h). |

Some looks have extra private state, e.g. `state/lyrebird`,
`state/swift`, `state/magpie.txt`, and `state/robin.txt`. Their renderer
owns the representation; do not translate the files into another look's
format. Preserve `Bird/Themes/`, `Bird/Config/`, user music and pictures
independently of built-in look selection. Theme/startup staging and runtime
copies are not additional user preference stores.

## Games and scoped preferences

| File | Ordinary record and scope |
| --- | --- |
| `state/play-choices` | One entry per LF-separated line: `ADDRESS<TAB>CORE<TAB>POWER[<TAB>OPEN[<TAB>START]]`. Address is the full game path or `system:FOLDER`. Power is `balanced`, `performance`, `saver` or `-`; OPEN is `extras`, `fastest` or `-`; START is `title`, `resume` or inherited. CORE is an installed provider's core ID or `-`. Older two-choice rows remain readable. Apply game overrides before system defaults **field by field**. Launcher and game menu write, [launch owner](../../tools/system/bird-choice.h) and [start owner](../../tools/system/bird-kept.h) read; don't change a choice just because its provider is temporarily unavailable. |
| `state/picture-look` | `FRAME EFFECT SCOPE\n`; FRAME `off`, `slate`, `shell`, `glow` or `-`; EFFECT `off`, `scanlines`, `grid` or `-`; SCOPE `*`, ROM folder or folder/file. Each field inherits independently from wider scope. No file means no effect/frame. Picture app writes, [frame owner](../../tools/system/bird-frame.h) reads. |
| `state/perf-look` | `LEVEL SCOPE\n`; LEVEL `off`, `small`, `medium`, `large`. Scope as above. Narrowest matching scope wins; no file is off. In-game menu writes; [stats owner](../../tools/system/bird-stats-choice.h) reads. |
| `state/dpad-stick` | `0<TAB>FULL-GAME-PATH\n` or `1<TAB>FULL-GAME-PATH\n` per exceptional game; no matching row means device/game default. Game owner stores a changed selection. Keep complete paths and exact case, and distinguish from global mode. [Source](../../tools/system/bird-dpad.h). |
| `state/dpad-mode` | On supported stickless handheld, exactly digit 0/1/2 and LF: directions / stick / per game. Missing means per game. Global mode does not overwrite exceptions. [Owner](../../launcher/bird-dpad-mode.h). |
| `state/shortcuts` | `ACTION BUTTON\n`, one per assigned action; unique actions and buttons, hold required. Action IDs: `hold`, `save`, `load`, `menu`, `fps`, `fast`, `fast-held`, `rewind`, `picture`, `next-slot`, `last-slot`. Buttons: `select`, `l1`, `r1`, `l2`, `r2`, `l3`, `r3`, `a`, `b`, `x`, `y`, `up`, `down`, `left`, `right`. Absent record means usual bindings; optional actions omitted are unassigned. [Shortcuts app](../../apps/shortcuts/shortcuts.c) writes, [session](../../tools/system/bird-session.h) reads. A device's available inputs and a provider's capabilities determine actual use. |
| `state/last-time`, `state/keep-song` | Word `on` enables each; absent off; [recap](../../tools/system/bird-recap.h), [song](../../tools/system/bird-song.h). They are preferences, not the associated captured media. |
| `state/clips` | Presence enables clip work in [game owner](../../tools/system/bird-run.h). Keep apart from captured clips. |
| `state/music-in-games` | ASCII word `keep`, `pause`, `quieter`; the music service stores it without LF, accepts one line, and defaults to quieter. [Music owner](../../tools/music/bird-music.c). |
| `state/wifi-on`, `state/wifi-off` | Persisted Wi-Fi preference markers, not signal or connection records. The Wi-Fi page owns on/off preference; ordinary apps/background jobs can acquire the radio without changing it. Preserve both marker paths as stored; [policy](../WIFI.md). |

The canonical owner and complete recognized local key list for emulator and
picture settings outside the menu are in
[GAME_SETTINGS_OWNERS](../GAME_SETTINGS_OWNERS.md). Preserve provider-owned
overrides; settings remain distinct from the actual save/state files.

## STORAGE preferences and data owners

- `.config/system/configs/system.cfg` (and existing backups) is text:
  `KEY=VALUE\n`. A value can be empty; use the complete key, and do not
  interpret the text as executable commands. Provider lookup ranks platform
  prefix, system prefix, bare key, then global prefix for normal
  platform-specific lookups. The existing indexed reader preserves the
  first occurrence and the established fallback. The [settings
  writer](../../tools/system/retroarch-settings.sh) edits just the requested
  field in ordinary set/delete operations. Typical user values include
  brightness, volume, picture ratio/scaling, controller and emulator
  options. Keep unknown names and order, comments and any existing backup;
  don't regenerate the file from the menu word table. See the exact
  local key list in GAME_SETTINGS_OWNERS above and [Picture
  app](../../apps/picture/picture.c).
- `.config/retroarch/retroarch.cfg`, provider config/overrides/remaps/core
  options, `remappings/`, and accessibility settings are the provider's
  formats and remain opaque to a generic importer. `.config/ppsspp/`,
  `.config/drastic/`, `.config/koreader/`, `.config/mpv/`,
  `.local/state/mpv/`, `.local/` have independent owners. Keep unknown
  upstream files and old versions, matching providers rather than converting
  them heuristically. Do not claim every upstream format is a birdOS schema.
- Native apps have owner-specific homes supplied by the [app
  runner](../../tools/system/bird-app-run.h), e.g. `.config/bird-apps/`
  and `.config/bird-guide/places`. Preserve original files independently
  of the installed app package. App-private schemas are not all a single
  system format; per-application conformance work must establish the
  specific public representation from that owner. Private browser/account
  stores, wireless profiles, controller-specific calibration, bonds and
  identity are not portable examples.
- DATA radio switch files, mixer snapshot, and related generated copies
  must not be inferred from top-bar display choices. Preserve the user
  preference separately from runtime connection state. In particular
  `state/click-level` belongs to [chime](../../tools/system/bird-chime.c);
  it is the retained mixer snapshot, not the menu-sound choice. Keep its
  native representation with the matching owner.

## Difference from the older data overview

[DATA_V1](../DATA_V1.md) correctly covers the storage boundaries and
preservation rules, and already names `perf-look`, `last-time`,
`keep-song`, `recent-games` and `battery-policy`. It does not enumerate
the ordinary menu words, combined button version-1 record and legacy pair,
per-look selection, scoped play/picture/D-pad records, shortcut grammar,
or the binary battery policy identity and allowed values. This page adds
those contracts without changing the older overview.

There are deliberately no card writes, conformance execution, hardware
validation, fault trials, or claims about proprietary provider bytes in
this reference. Separate positive fixtures must use original fictional
settings and observe the actual reader.
