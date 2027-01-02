# External app conformance coverage

**BB3, host/source review, 2027-01-02.** The visible routes and
ownership here are independent of private implementation symbols.
A named test invokes an actual executable or documented outside
CLI, with original fictional data and disposable files. A row marked
held is a behavior specification and prerequisite, not a test pass.
No network account, actual save, physical device, copyrighted game
or user media was used.

The currently offered application rows were enumerated from the
tracked app manifests on main `bf32a6b2`. Tests define literal button
routes and expected observations in their respective conformance
directories. Theme-only packages are menu renderers, not separate
ordinary task applications; the ten BB1 main menu scenarios apply to
a future replacement renderer too.

| App and source entry | Ordinary task and contract | Verified outside coverage / remaining |
| --- | --- | --- |
| [Achievements](../../apps/achievements/app.tsv) | See account/status and game progress; Back returns without changing saved games. | Held actual account SDK/service; no sign-in or award operation. |
| [Backup](../../apps/backup/app.tsv) | Inspect backup scope, leave without a write; actual backup/restore retains owner data. | Held actual approved source-system data and backup owner; no operation. |
| [Battery](../../apps/battery/app.tsv) | Now, last day, full-charge game estimates; L1/R1/page wrap and B. | [Battery views](../../kernel/rocknix/tests/test-conformance-battery-view.py) passed on original gauge/journals. Physical accuracy/energy held. |
| [Brattoi](../../apps/brattoi/app.tsv) | Open, follow its own ordinary controls, return to Tools. | Held complete matched SDL/runtime. No playable content generated for it here. |
| [Browser](../../apps/browser/app.tsv) | Browse/leave a local view; preserve the ordinary user settings. | Held actual compatible renderer and offline browsing environment. No live page or account. |
| [Calculator](../../apps/calculator/app.tsv) | Enter and calculate, edit/clear, continue a result, reopen. | [Calculator](../../kernel/rocknix/tests/test-conformance-calculator.py) passed ten sequences/13 checkpoints. |
| [Clock / Calendar](../../apps/clock/app.tsv) | Browse dates, reset to today, edit an idle timer, view stopped stopwatch, reopen preferences. | [Navigation](../../kernel/rocknix/tests/test-conformance-clock-navigation.py), [card fixtures](../../kernel/rocknix/tests/test-conformance-card-clock.py) and [ordinary crossings](../../kernel/rocknix/tests/test-conformance-card-clock-roundtrip.py) passed. Actual alarm, clock change, hardware wake/ring held. |
| [Own Cloud](../../apps/cloud/app.tsv) | View service status; leave without changing saved progress. | Held account/service and authorized isolated storage owner. No external access. |
| [File Sharing](../../apps/file-transfer/app.tsv) | Show readiness, choose authorized content and leave; transfers preserve owners. | Held actual authorized transfer environment; no network or transfers. |
| [Files](../../apps/files/app.tsv) | Open a folder, move through entries, options and Back; keep card files intact. | [Files navigation](../../kernel/rocknix/tests/test-conformance-files-navigation.py) passed. Transfer, move/delete and actual external app launch held. |
| [Free Games](../../apps/games/app.tsv) | Browse systems and games, see presence, return to root. | [Free Games navigation](../../kernel/rocknix/tests/test-conformance-free-games-navigation.py) passed. Real retrieval, installation and game launch held. |
| [Kerf](../../apps/kerf/app.tsv) | Create/edit an original project and reopen; preserve project ownership. | Held actual safe complete creator runtime and input/audio environment; no music generated or played. |
| [LittleGPTracker](../../apps/lgpt/app.tsv) | Navigate/create/edit/reopen an original project. | Held actual creator runtime; no music generated or played. |
| [Moonlight](../../apps/moonlight/app.tsv) | Picture, button mapping, delay, Help, Back/reopen. | [Offline options](../../kernel/rocknix/tests/test-conformance-moonlight-options.py) passed with a local no-Wi-Fi response. Pairing, streaming, link, frame/audio performance held. |
| [Translations](../../apps/patches/app.tsv) | Browse choices, see status and leave; chosen translation stays separate from original content. | Held approved disposable patch source-system inputs; no patch/download/real game operation. |
| [Photos](../../apps/photos/app.tsv) | Browse grid, open photo, navigate, toggle information, return; direct open. | [Photos navigation](../../kernel/rocknix/tests/test-conformance-photos-navigation.py) passed with actual pinned decoders and original PNG/BMP. HEIC, user media, external export and hardware held. |
| [Game Picture](../../apps/picture/app.tsv) | Change scoped aspect, scale/smoothing, reopen; all-systems choice is explicit. | [Picture](../../kernel/rocknix/tests/test-conformance-picture.py) passed using fictional settings. Actual game render/display hardware held. |
| [Playtime / Limits](../../apps/playtime/app.tsv) | Browse games, systems, history and year; open details, return, export an original year summary. | [Playtime UI](../../kernel/rocknix/tests/test-conformance-playtime-ui.py), [CLI fixtures](../../kernel/rocknix/tests/test-conformance-library-state.py) and [ordinary crossings](../../kernel/rocknix/tests/test-conformance-playtime-roundtrip.py) passed. Actual limit enforcement/locking/sleep held. |
| [Radio](../../apps/radio/app.tsv) | See ordinary local station list/favorites; select and leave. | [Offline CLI file examples](../../kernel/rocknix/tests/test-conformance-card-media.py) passed; complete playback, real directory and network UI held. |
| [SSH](../../apps/remote-access/app.tsv) | Inspect status; leave without authorizing an external connection. | Held authorized service/device environment; no connection or credential operation. |
| [ROMM](../../apps/romm/app.tsv) | Inspect setup/status; preserve local progress. | Held real service/account and protected data owner. |
| [Scraper](../../apps/scraper/app.tsv) | Browse source/content choices and leave; retain original game data. | Held complete native curl/image SDK and isolated offline execution. Existing isolated status checks are not this full-app route. |
| [Screen Colors](../../apps/screen/app.tsv) | Change and reverse ordinary color/vision preferences, reopen. | [Screen Colors](../../kernel/rocknix/tests/test-conformance-screen-colors.py) passed using a disposable regular-file control target, no physical display/register effects. |
| [Shortcuts](../../apps/shortcuts/app.tsv) | Review current mapping, change one choice, reopen. | [Settings](../../kernel/rocknix/tests/test-conformance-settings.py) and [ordinary crossings](../../kernel/rocknix/tests/test-conformance-settings-roundtrip.py) passed. Actual game action/configuration held. |
| [SunVox](../../apps/sunvox/app.tsv) | Navigate/edit an original project and reopen. | Held actual complete creator runtime/audio environment; no music generated or played here. |
| [Syncthing](../../apps/syncthing/app.tsv) | View service setup and status; preserve progress. | Held authorized service, private data and recovery ownership. |
| [Tailscale](../../apps/tailscale/app.tsv) | View setup/status and leave. | Held authorization/account/network; no connection or credential operation. |
| [Terminal](../../apps/terminal/app.tsv) | Enter ordinary text in a safely isolated shell, read output and leave. | Held complete safe shell/root environment; do not run the normal installed shell against this cloud workspace. |
| [TV](../../apps/tv/app.tsv) | Browse ordinary local channels and favorites. | [Offline CLI examples](../../kernel/rocknix/tests/test-conformance-card-media.py) passed. Stream playback, live guide and actual network UI held. |
| [Vulkan](../../apps/vulkan/app.tsv) | Read result information; actual GPU support must be measured with matched board. | Held actual Vulkan driver/hardware. Earlier text-only ARM64 checks are not feature conformance. |
| [Warbler Deck](../../apps/warbler-deck/app.tsv) | Change volume, repeat/shuffle and reopen; retain all other settings. | [Offline media fixtures](../../kernel/rocknix/tests/test-conformance-card-media.py) passed with no tracks and no player. Playback/audio held. |

Additional built-in or in-game views:

- [Shared input mapping](../../kernel/rocknix/tests/conformance/kit-input/README.md):
  original valid controller and keyboard event transport through both
  device contracts; 8,640 controller and 386 keyboard events passed.
  [Text-dialog equivalence](../../kernel/rocknix/tests/conformance/kit-ask/README.md)
  compares 12 actual standalone command invocations, six matched full
  rasters and exact answers. Actual USB/Bluetooth discovery, hotplug,
  mouse input and per-app keyboard navigation remain held.
- [Guide](../../kernel/rocknix/tests/test-conformance-guide-text.py):
  original text, reversible line/page/text-size controls and same
  saved place after reopen. PDF/EPUB, search/download and return to a
  real game remain held.
- [Notes](../../kernel/rocknix/tests/test-conformance-card-notes.py)
  and [ordinary crossings](../../kernel/rocknix/tests/test-conformance-notes-roundtrip.py):
  original empty/non-ASCII/boundary/historical files, completed notes
  creation and both earlier/current directions. No deletion, phone or
  actual game route.
- [Licenses](../../kernel/rocknix/tests/test-conformance-licenses.py):
  two original notices, reversible line/page navigation and reopen.
  This is not a license inventory or legal review.
- [In-game menu](../../kernel/rocknix/tests/test-conformance-in-game-menu.py):
  eight detached menu cases; actual switch and owner behaviors held.
- [Main menu](../../kernel/rocknix/tests/test-conformance-menu.py):
  ten outside scenarios recorded, actual guest run explicitly skipped.

This list distinguishes external conformance from implementation-specific
unit/benchmark tests and records the held remainder for later integrated
or host-capable validation. Passing a view does not establish its
underlying service, save, hardware or recovery contract.
