# birdOS development plan

Agents work from this plan. The public summary is [ROADMAP.md](ROADMAP.md).
Build one coherent console experience for RG34XX-SP owners. Start with the
whole interaction, from the user's action to the result they can see,
hear or control. Use the stages to decide where to intervene and the
performance priorities to judge the outcome.

## The vision

dani, 2026-12-22. Everything below serves this.

> Our goal is to make birdOS a deeply integrated operating system built specifically
> for the RG34XX-SP, progressively turning every software component we depend on into
> our own hardware-specialized implementation. We reuse valuable upstream code while
> ruthlessly questioning every inherited assumption, including the architecture,
> organization, dependencies, interfaces, algorithms, hardware utilization, scheduling,
> ownership, when work happens, where it happens, whether it can happen concurrently,
> and whether it needs to happen at all. Because we control the entire stack, we can
> reorganize functionality across conventional boundaries, eliminate unnecessary
> abstraction layers, resolve fixed decisions at build time, and integrate software
> directly with the hardware wherever beneficial. We preserve functionality that
> genuinely serves users, make substantial optional capabilities configurable, and
> eliminate everything unnecessary. Every decision is evaluated against our four
> priorities in strict order: reducing latency everywhere, optimizing memory usage,
> minimizing battery consumption, and reducing storage usage, while preserving
> correctness, reliability and user data. The ultimate goal is for every part of
> birdOS to work together as one deliberately engineered system.

The same day, about planning our own player, and for all work:

> we aren't just building a player we are building birdOS itself. so the player can be
> completely reimagined to fit our goals and priorities because we control the whole stack.

So before improving a component, write down what a person needs from it, then ask what
it would be if birdOS were designed today with the kernel, drivers, sound, display and menu
all open to change. "It came that way" is no reason to keep a design. A better one still
has to prove itself against the current one, and saves come first.

## Reuse the implementation. Reconsider the architecture.

Treat firmware, Linux, services, applications and cores as parts of one
console. Trace a user action across them. Where do we discover the same
fact twice, translate a value back and forth, copy data or wait for a new
owner? Change both sides together when that solves the real problem.

**Keeping a capability leaves its placement open.** For every valuable
part of the path, ask who should own it, what form it should take, when
it should run and how its consumers should get the result. Where is the
answer first known? What can invalidate it? Who must react when it changes?
Revisit those questions even when keeping the same code or interface.
See [value and placement examples](#value-and-placement-examples).

| Decision | Example |
| --- | --- |
| Eliminate | Remove a profile lookup when a verified built-in mapping supplies the same answer. |
| Simplify | Pass a validated selection once instead of reconstructing it in several scripts. |
| Integrate | Compile the same device definitions into independent consumers without a resident broker. |
| Relocate | Put fixed defaults in the build and leave the final user override with the consumer. |
| Retain | Keep process isolation for crash recovery or an efficient callback for synchronization. |

Combine these choices as needed. Preserve useful upstream implementations.
Neither a rewrite nor a smaller interface count demonstrates progress on its
own. Compare complete interactions, including users who never open the app.

## Full-stack objective

Build the complete supported system and selectable components from declared,
pinned inputs without a preassembled ROCKNIX image or extracted SYSTEM.
Own assembly, configuration, maintenance, updates and recovery. Pin and
review unavoidable binary exceptions individually. Record why each remains.
Prove the result with a clean build, isolated runtime checks and matched
workloads. Distinguish automated evidence from pending physical acceptance.
RetroArch is one integration milestone. Apply the stages to every supported
component and core, including those whose existing interfaces we retain.

## Performance priorities

**The user never waits for work that can run in the background** (dani,
2026-12-21). Do only what the next screen or sound needs, then finish the rest
safely behind it. Work that protects data must survive the next action and hold
back power-off. [Saving behind the menu](docs/RETURN_PATH.md#saving-behind-the-menu)
is the model.

1. **Decrease latency everywhere.** Boot to usable controls, navigation,
   launch, gameplay, media response, return, wake and shutdown share one tier.
2. **Reduce memory usage.** Measure working sets, peaks and idle residency.
3. **Reduce battery consumption.** Measure energy for the same useful work
   and during idle or sleep.
4. **Reduce storage usage.** Count installed bytes, shared packs, caches and
   peak space required for a safe update.

A lower-priority gain cannot justify a higher-priority regression. Never
hide a delay by moving it to another interaction. Preserve accuracy, user
data, reliability, security, supported features and recovery at every stage.

## Engineering stages

Apply these stages to each workstream, boot and apps alike. Start at the highest layer that can
solve the problem. Follow evidence deeper and revisit earlier decisions as
needed. Workstreams can be at different stages simultaneously.

| Stage | Question | Typical intervention |
| --- | --- | --- |
| 1. System cohesion and integration | Who should own the capability? | Align firmware, services, apps and hardware. Give each resource a clear owner and failure path. |
| 2. Minimal system composition | What can safely disappear or become optional? | Remove redundant dependencies and separate meaningful capabilities into selectable packs. |
| 3. Execution and lifecycle | When must the work happen? | Eliminate waits, defer, overlap or reuse work across transitions. |
| 4. Hardware utilization | Which device resources suit the job? | Evaluate CPU, GPU, I/O, DMA, display and audio paths. |
| 5. Algorithms and data structures | Can we do less computation? | Compare codecs, indexing, verification and emulation strategies. |
| 6. Memory and data movement | Which transfers or allocations can we avoid? | Improve locality, buffer reuse, copies and working sets. |
| 7. Compilation and binary layout | What did the toolchain actually emit? | Compare compiler flags, linking, inlining and placement. |
| 8. Microarchitecture | How does the H700 execute the hot path? | Test scheduling, instruction alignment, cache effects and stalls. |

## Value and placement examples

Read each row across. Identify the outcome worth keeping, challenge how
we deliver it, then redesign the division of work. These are experiments
unless identified as existing behavior.

| Value to preserve | Assumption to challenge | Where the work could go | What would expose a bad move? |
| --- | --- | --- | --- |
| Correct controls and remaps | Each consumer must identify the built-in pad and parse a profile. | Compile one verified board definition into each consumer. Let the core consume button bits directly where possible. Apply remaps when they change and discover external pads on connection. | Lost overrides, stuck buttons after reconnect, slower navigation or gameplay input. |
| Accurate emulation and responsive audio | The frontend must receive and convert every audio block. | Let a core write into a bounded buffer owned by the audio backend. Keep proven pacing logic and perform any necessary conversion once at the output. | Underruns, drift, excess buffering, stale audio after pause or broken fast-forward. |
| Fast movie playback and reliable return | Each player must set the display mode again. | Test keeping the mode across handoff while transferring exclusive drawing rights. Let the next owner reconfigure on HDMI changes or invalid state. | A blank frame, delayed first input on return, or failure to recover after a player crash. |
| A current offline library | The device must discover every title during startup. | Let the installer generate catalog entries while it already handles files. Reconcile manual card edits in the background. Keep launch-time checks for missing content. | Stale games, missed offline additions, slower browsing or excessive writes. |
| Safe updates | Every boot must repeat all package preparation. | Build the file manifest during packaging and check staged bytes while writing them. Keep mandatory boot verification and activation safeguards. | Corruption after staging goes undetected, interrupted activation strands the device, or user data changes. |

Compare against the current path under matched conditions. Adopt a move
only with a measured gain in at least one [priority](#performance-priorities)
and no regression in a higher priority or another interaction's latency.
Report tradeoffs across all four and mark unmeasured effects explicitly.
Reject any design that breaks a required behavior. A surprising location
deserves the same test as a conventional one.

## Challenge the current design

**What would we build if we controlled both sides?** A caller may need a
file only because another component chose that interface. Trace the need
back to the user. Separate genuine constraints from choices we can change.

The early menu is the model. Browsing needs a catalog, working controls and
a drawable screen. Opening a game needs the file. birdOS puts the launcher
and a usable catalog in the early initramfs, accepts input while storage
comes online, and allows one cancellable selection. Moving the menu earlier
changed which work the user waits for. A static screenshot would fail the
same test because it cannot respond.

Use these examples to generate alternatives. Proposed experiments still
need matched measurements before adoption.

| Stage | Example answer that crosses a boundary |
| --- | --- |
| 1. Integration | RetroArch needs the right settings. Could the build supply board defaults and the frontend layer user overrides directly? Compare against the generator after changing a controller and a core option. |
| 2. Composition | A handheld-only trace misses the TV user. Keep HDMI selectable. Test both profiles and switching back without losing settings. |
| 3. Lifecycle | A queued game needs its core before play. Could we prepare the selected core while storage finishes, leaving display and input with the menu? Test cancellation, contention and time to playable content. |
| 4. Hardware | SD reads and decoding share a CPU in the polling loader. Could independent transfers feed the decoder concurrently? Compare total load time including setup and error handling. Linux overlap alone cannot answer this. |
| 5. Algorithms | The library must reflect changes. Could installation supply an index and a background pass reconcile later card edits? Test stale entries, missing files and offline browsing before requiring a boot scan. |
| 6. Data movement | A new selection needs changed pixels. Can the renderer update the previous and next rows and reuse the rest? Compare pixels with a full redraw, including wrapping, view changes and recovery. |
| 7. Compilation | A faster render loop may enlarge the early image. Compare both linked launchers, compressed bytes, load time and response before changing flags globally. |
| 8. Microarchitecture | The wide decoder benefited from a four-byte shift in isolation. Inline barely changed. Compare final addresses and repeat across layouts before adopting padding or choosing a less sensitive implementation. |

When keeping an expensive step, explain which constraint rules out the
best alternative or what evidence is still missing. Count work moved onto
another path, including a user who cancels or never opens the app.

## Feature policy

Design for all RG34XX-SP owners. A personal preset or a quiet trace cannot
establish that nobody needs a feature.

| Evidence | Decision |
| --- | --- |
| Required for normal operation, accessibility, integrity or recovery | Keep available. Protect rare failure paths. |
| No supported use after checking hardware, consumers, accessories, optional configurations and recovery | Remove with focused tests. Document the evidence. |
| Useful to some owners and substantial enough to affect capability, dependencies or compatibility | Offer a reversible choice on the [GitHub Pages configurator](configurator/README.md). Group related options into presets. |
| Routine preference or implementation detail | Keep everyday controls on device. Derive internal flags from selected capabilities. |
| Uncertain | Preserve the path and identify the test needed to decide. |

HDMI is already listed as untested. A meaningful emulator core or settings
profile could be a grouped choice. Avoid a switch for every core flag.
Validate add, omit, upgrade and re-enable paths, including shared dependencies.
Keep saves and preferences when a component is removed. Preserve existing
installs and distinguish planned options from published support.

## Where things stand (25 December)

dani paused development on 2026-12-22 and ended the pause on 2026-12-23: close the open work, make one
latest build, then boot latency again.

| What | State |
| --- | --- |
| A | [Build 20](docs/SOURCE_SYSTEM_HANDOFF.md#installed-build-v010-alpha1-i1bb4ab6) (`1bb4ab6a`) since 25 December, with 18 (`52d1f6ba`) beside it as the way back until dani says keep, 20 themes and 9 apps. The loader with [bird-boot](kernel/bird-boot/README.md) (`1c9d2aa6`), on trial |
| C | Build 20 since 25 December, with 17 (`9d5b19a8`) beside it as the way back until dani says keep, 20 themes and 12 apps. Loader `fe50103b` |
| B | Build 20 since 25 December, with 18 beside it as the way back until dani says keep, 19 themes and 8 apps. Loader `fe50103b`. PaperPlane was wiped, its [measurements](docs/PAPERPLANE_BOOT.md) stay the baseline |
| Build 18 (`52d1f6ba`) | The way back on A and B. Applications ready 470 ms, menu 131, storage 343, Linux time (measured, one ordinary start, n=1). From memory before, ten starts each: 490 against 620 with build 17. Its [power-cut check](docs/SOURCE_SYSTEM_HANDOFF.md) passed except Keep: remove 17 only over USB with `main`'s `bird-update.py accept`, once dani says keep. Keep with that updater passes at every cut; repair fails at one, on its own log only |
| Build 20 (`1bb4ab6a`) | On A, B and C, a development build. Menu 93 ms, applications ready 360 to 390 ms, Linux time ([measured](docs/BASELINE.md)) |

**What came with builds 19 and 20**, checked on a computer or in the emulator unless a page says it ran on A:
[BIRD's files as one pack](docs/BIRD_PACK.md), one program for the hand-over from the early start, the
kernel start cuts and page records, the first game's files read ahead, saves written sooner after a game,
an [exFAT fix](docs/ALPHA.md#what-blocks-each-release) for a save lost in a power cut, the charge limit while
switched off, [games on a second card](docs/SECOND_CARD.md) and [added themes](docs/FRONTENDS.md).

**For build 20**, host-tested and on no unit: [screen colours](apps/screen/README.md) and [battery history](apps/battery/README.md)
(apps), and [a picture of one's own behind the menu](docs/START_PICTURE.md)
(2026-12-24: with the menu's colors from it, off by default; host-tested, SP5).

**What is running:** start-up work ([BOOT_STAGES](docs/BOOT_STAGES.md#next-boot-work), with three cloud
studies: Linux starting while the card still copies, apps ready sooner, and
[four Linux cuts before the menu](docs/LINUX_BEFORE_MENU.md#four-cuts-that-wait-for-a), written, off, waiting for A), [heavy and light games](docs/GAMING_STACK.md#resume-here), and a comparison of the save and
start models with real recordings. The [safety checks of the handhelds](docs/HANDHELD_CHECKS.md) are one list.

**Branches that stay until their work lands:**

- `claude/project-thread-o6pfff`: scripts from the start-up trials, not for `main`.
- `dani/project-thread-kjzht6`: saving before the battery is empty, written and off ([state](docs/LOW_BATTERY.md#where-it-stands)).

## Current state

| State | What it is |
| --- | --- |
| Installed | See [where things stand](#where-things-stand-25-december). Both birdOS units run bird-init as PID 1 and have the updater on the handheld ([one-build updates](docs/ONE_BUILD_UPDATE.md)). The [baseline](docs/BASELINE.md) is build 12's. |
| Integrated development build | `main`, named `v0.1.0-alpha.1-i<commit>` ([rules](docs/ALPHA.md#version-and-build-name)). What it has beyond build 17 is in `git log 9d5b19a8..`. |
| Retired | The stock ROCKNIX release chain left `main` on 2026-12-20 (last at `fc41e3c`), the systemd build on 2026-12-21. |
| Loader | [`fe50103b`](kernel/uboot-fast/README.md) for both memory types is the one for new cards, on B and C ([memory types](docs/LPDDR3.md)). A runs `1c9d2aa6` on trial since 24 December, [Loader 2](docs/FIRST_STAGE_RESULTS.md) (`3b970cbb`, its way back) with [bird-boot](kernel/bird-boot/README.md#on-a). Cold starts on C are open. |

Stage 1 stays open for update and rescue qualification, device coverage
and the C reset investigation. Keep the pre-release architecture review
deferred.

## Phases

Set by dani on 2026-12-22. The [active work](#active-work) table keeps the
detail; this says what each phase is for and when it ends. Phases overlap in
the cloud. On the handhelds phase 1 goes first, because later results need its
baseline.

**Where birdOS stood on 2026-12-22.** Boot, launch and return were measured and mostly done:
menu about 1.05 s after the counter starts (A with Loader 2 is at about
[0.63 s after a restart](docs/LOADER_STUDY.md#how-low-it-can-go) since), a Game Boy game heard 0.24 to 0.28 s
after the menu hands over, menu back 0.3 to 0.4 s after a Dreamcast exit. The
largest latency left is inside play: about 25 ms from press to flip on the six
RetroArch cores with the short queue, about 40 ms on the rest, up to two
refreshes in the installed kiosk, then a 16.7 ms scanout for all of them. Press
to [sound](docs/AUDIO_SESSION.md#press-to-sound) is about 50 ms in RetroArch and
130 to 150 in an SDL game that names no size (guest). The
changes since build 13 mostly have host, guest or isolated evidence only. Power has no
milliwatt reading, only battery voltage against a paired control. No unit has
shown a refresh other than 60 Hz.

| Phase | Ends when |
| --- | --- |
| 1. Integrated baseline | One build of `main` runs on A, B and C through Manage > Software > Updates ([build 12](docs/BASELINE.md) does), the open [handheld checks](docs/HANDHELD_CHECKS.md) have results, and G1 to G7 are recorded on it |
| 2. Interactive responsiveness | Press to flip and press to sound are measured and cut on both display paths, and 120 Hz and matched rates are adopted or rejected per panel |
| 3. Sustained execution | Every preferred emulator has a frame budget on B, and the slow ones a fix or a named limit |
| 4. Whole-system efficiency | Each running thread has a known core, priority and wakeup rate, and every copy of a frame has a reason |
| 5. Remaining inherited architecture | Each dependency is owned, kept with a reason, or gone. [The ranked plan](docs/OWN_STACK.md) covers the whole stack |
| 6. Pre-release review | The [deferred decisions](docs/BOOT_CONTRACT.md#pre-release-architecture-pass-deferred) are made with what phases 1 to 5 taught us |
| 7. Final qualification | Recovery, updates, cards and units pass the [alpha checklist](docs/ALPHA.md) and then the public one |

**Who does what.** Dot takes cloud work from
[issue #5](https://github.com/danielbuva/birdOS/issues/5), and the Mac threads
build, install and measure. The Duet threads finished on 2026-12-22, and what they left
for the cloud is in the issue's backlog. It holds the current split, so check it
before starting anything.

**Open questions phase 2 starts with** (source, 2026-12-22):

- **Panel revisions.** Units ship with two screens, and A, B and C all have the
  original. A unit with the revised one would stay dark with today's builds. Written and off (`PANEL2`, for a
  build after 20): the release carries both trees, a new card [asks once](docs/UNIT_SETUP.md), and updates, repair,
  going back and themes keep the answer. Next: U1 and U2 of [HANDHELD_CHECKS](docs/HANDHELD_CHECKS.md) on a known
  unit, then a unit with that screen.
- **120 Hz without turning the panel off.** 26 and 52 MHz can share one PLL rate with
  two dividers (156 MHz by 6 and by 3), and doubling the clock of each
  [console record](docs/DISPLAY_REFRESH_PROPOSAL.md#the-records) gives 119.457
  and 100.003 Hz with the same totals. Built behind `panel_rates=2`
  ([h700-reclock.patch](tools/system/h700-reclock.patch)), waits for a unit.
  The 60 and 50 Hz console rates come first: A's panel took all six
  ([check B5](docs/HANDHELD_CHECKS.md)), and games with them on are next (B5d).
- **The first light.** The panel driver waits 120 ms after waking the panel and
  120 ms more before the backlight. The menu may be ready before anyone can see
  it. Mainline's driver for this panel waits only once, so
  [a trial build](docs/KERNEL_SPECIALIZATION.md#first-light) may show the menu
  115 ms sooner.
- **Games without the GPU.** The display engine scales planes itself, so a
  software core's picture may not need a texture, a draw and a GPU wakeup.
  [A kernel patch and a RetroArch driver](docs/PLANE_DISPLAY.md) pass host tests.
  Not in the build, waits for a trial on B.
- **Page tables and page size.** [Three-level page tables](docs/KERNEL_SPECIALIZATION.md#three-level-page-tables)
  (`va39=1`) save 8 KiB for each process and run in the guest, off until B has
  played on them. The same page says why larger pages for emulated RAM should matter
  more. Nobody has started on that.

**How birdOS plays games, proposed 2026-12-22 (dani asked for the plan).** [One design](docs/PLAYING_GAMES.md)
for menu, game, picture, sound and saves in place of RetroArch: the menu stays alive on its own
screen layer, and a small program draws each game just ahead of the panel's light. dani approved
step 0 on 2026-12-23: two [lab programs](docs/PLAYING_GAMES.md#step-0-the-two-lab-programs), written and tried off the handheld. They run on A after
the next install and the start-up work ([A1](docs/HANDHELD_CHECKS.md#3-on-b-speed-and-power)). Their result decides whether drawing ahead of the light follows.
Since 2026-12-25 [a study with its lab](docs/AHEAD_OF_LIGHT.md) says what that would gain: 1 to 4 ms over late reading on five
cores, with a flip so that a late row can never show. Its kit for a unit (AL1 to AL4) draws and installs nothing. Building it stays parked.
A first [`bird-play`](apps/player/README.md) with whole pictures is on `main` since 2026-12-24, off, for the light consoles: it aims at a first
game under one second. Host and guest tests pass. **C owes [SP1 to SP9](docs/HANDHELD_CHECKS.md#the-small-player)**, not for build 20.

**[Quick panel on Menu](docs/MENU.md#the-quick-panel), built 2026-12-24 (dani asked).** Search, Random game,
Brightness, Wi-Fi and Sleep over any look; Menu no longer opens Recent. Host-tested, on no unit, in no build.
Next: M10.

**[Recent games](docs/RECENT_GAMES.md), built 2026-12-22 (dani asked).** Its root opens
the list, each game going on where it stopped, and Manage > Content > RECENT LIST sets how many
show or hides it. Host-tested, on no unit yet ([B21](docs/HANDHELD_CHECKS.md)). Since
2026-12-23 it holds everything that is opened and has its own root. It is in build 17.
[From one game straight to another](docs/GAME_SWITCH.md) without the menu, built 2026-12-24 (dani
asked): host-tested and tried in a guest, off, in no build. Next: GS1 to GS8 on C.

**[The last 30 seconds as a video](docs/CLIPS.md), built 2026-12-24 (dani asked).** The H700's own encoder reads
the picture on the screen, so no game program changes. Host-tested and tried in an emulated Linux, off, hidden, in no build.
Next: a build with the module, then CL1 on C, which finds the one number nobody has published.

**[Players](docs/PLAYERS.md), built 2026-12-24 (dani asked).** Several people on one handheld, each with
their own saves, states, Recent, Favorites and play time, and a guest instead of a lending mode. The first person's
files stay where they are. The second-card backup covers everybody. Host-tested, in no build. Next: PL1 to PL10 on a unit, PL2 first.

**[The menu's tree](docs/MENU.md), built 2026-12-23 (dani asked).** Nine roots, one file for
every frontend, simple settings as rows instead of apps, home tiles a person can change, and
favorites of any kind. In build 17 on A, its check still owed ([M1](docs/HANDHELD_CHECKS.md)). The release
page sets tiles and rows for a new card. Changed tiles in the first picture wait for [M2](docs/HANDHELD_CHECKS.md).
Next: M1. [Rows that installed apps bring](docs/MENU.md#rows-of-installed-apps) (M3) and [game pictures](docs/MENU.md#game-pictures) (M4) are in build 17 and not run yet.

**What PaperPlane offers and birdOS doesn't, planned 2026-12-23 (dani asked).** [The ranked list](docs/PAPERPLANE_FEATURES.md)
starts with Wi-Fi transfer (decided), going on in a game after power-off, and box art. Box art is built as [an app](docs/SCRAPER.md), in no build yet, and waits for
dani's choice of how the menu shows it. Holding Power to save and go on at the next start, sleep times,
letter jump and [chosen shortcuts](apps/shortcuts/README.md) are host-tested and in build 17 on A,
not tried there ([checks H1 to H5](docs/RECENT_GAMES.md#going-on-after-power-off)). This work
follows the boot work.

## Active work

Ranked by demonstrated importance. Every item can proceed without dani
except where the last column says otherwise.

| # | Work | Why now | Next step | Needs |
| --- | --- | --- | --- | --- |
| 1 | **Save integrity** | [Mixed generations](docs/BOOT_TO_GAME_HANDOFF.md#mixed-save-generations), held and refused resumes, [NGP and GBA flash](docs/DATA_V1.md#managed-core-ownership), nested managed saves and rewind refusals and wraparound have source fixes. Saves no longer depend on the exact core build, and older folders are [brought over in the idle menu](docs/DATA_V1.md#managed-core-ownership) (made-up saves passed on C and B). Both frontends checked interrupted publication, failed loads, Undo, rotation, shared cards and nested files in containers. Preferred [DraStic](docs/BOOT_TO_GAME_HANDOFF.md#drastic-on-the-full-system) preserves player directories and publishes complete cartridge updates. It and [optional DS](docs/BOOT_TO_GAME_HANDOFF.md#ds-cartridge-saves) keep recognized restored cartridges private until the game saves. | Quit now drains [outstanding slot callbacks](docs/BOOT_TO_GAME_HANDOFF.md#mixed-save-generations) before capture on the host. Host checks cover [failed publication, directory sync retries and shutdown holds](tools/system/README.md#foreground-save-completion). A guest blocked three failed exFAT closes and dispatched a writable control with isolated binaries. Check integrated rescue and shared and disk saves across real cores. Repeat manual recovery on C. Extend the passing DraStic cartridge checks to commercial content and manual states. Test real flash saves and power cuts on exFAT. Prior C tests found about 5 ms extra at exit for a changed battery. Flycast resumed on C in isolation. | Autonomous on C |
| 2 | **Integrated build** | B and C booted the independent [multilib build](docs/SOURCE_SYSTEM_HANDOFF.md#private-integration-at-08fe2b7). Both frontends and the actual migrated profiles passed guest checks. Full RELRO stays. | Builds 12 and 13 went on whole, through the updater where a unit had it. Build the [next one](docs/SOURCE_SYSTEM_HANDOFF.md#on-main-not-in-build-13) from an empty volume pair. Investigate unpaced DS timing and variation in cold storage and first sound. Keep [stage input checks](docs/SOURCE_SYSTEM_HANDOFF.md#reuse-before-rebuilding) before reuse. Qualify future update and rescue paths separately. | Disposable data and supervised device checks |
| 3 | **Loader** | On the earlier B system the [experimental safe-mode loader](docs/BOOT_CONTRACT.md#the-safe-mode-loader-on-b-2026-12-19-superseded) reached the menu in 1311.6 ms from counter start (n=5 power-ons) and 1177.4 ms on restart (n=60). The [smaller source archive](kernel/uboot-fast/jump/README.md#early-archive-comparison) saved 53.5 ms for load and unpack in ten paired harness trials. The source tools ran in a guest and separately in RAM on B. [A loader without the first stage's byte copy](docs/LOADER_START.md) may save tens of ms on every start: built on the Mac, on no card. **Saved for later, waiting for dani:** approval of the digest and five power-ons on B. | [Deferred to the pre-release architecture pass](docs/BOOT_CONTRACT.md#pre-release-architecture-pass-deferred). Compare complete cold and restart builds, locate intermittent SD waits across firmware and Linux and qualify recovery. | Physical access and dani’s decision on persistent hardware and layout changes |
| 4 | **Own startup path** | In an isolated C trial (n=5) [bird-init as PID 1](docs/SUPERVISOR.md#first-result-on-c) reached the application contract at 866 ms instead of 1348, a queued game's first frame at 1271 ms instead of 1875, and used 6.5 MB less idle PSS. Game exit, standby and shutdown saves work under it. Restoring the built-in devices' recorded udev records and starting udevd later brought the game frame to 1213 ms; stopping udevd while devices are quiet saves another 5.3 MB idle, and D-Bus now starts only for Bluetooth or the network (first frame 1195 ms). It passes the real-SYSTEM handoff guest, and since 2026-12-21 C boots with it as the real PID 1 ([test build](docs/SUPERVISOR.md#installed-test-build-on-c)): application contract 2490 ms instead of 2990 over cold boots, 13 MB less idle PSS. A random seed, fewer mounts and an ordered SYSTEM image then brought the contract to 1740 ms (n=3). B runs it too. This decides what the kernel and early archive must contain, the input to the loader and BIRD size decision. | bird-init and bird-dev are now the only PID 1 in the SYSTEM build. With dani: a game chosen with the buttons, USB and Bluetooth pads, power button, lid and jack on C; fix forward. Then take udevd and hwdb out of SYSTEM ([milestones](docs/SUPERVISOR.md#milestones)). Trial the kernel that [probes the power chip early](docs/KERNEL_SPECIALIZATION.md#kernel-entry-to-init) on C; guest only so far. Power off and the way out of a game were [counted](docs/POWER_OFF.md) and cut on 2026-12-24 for the build after 19: time them on A and C, then turn on the two trials. | Autonomous on C |
| 5 | **Readiness by selected action** | C reached menu at 1.13–1.17 s and apps at 3.84–3.97 s from the counter on three independent restarts. In [isolated source trials](docs/BOOT_TO_GAME_HANDOFF.md#what-start-up-still-waits-for), a [fresh profile](docs/STORAGE.md) reaches queued game PCM at 2052 ms from PID 1 with the built-in pad and 2468 ms with two. The [rebuilt menu](docs/BOOT_TO_GAME_HANDOFF.md#returning-to-the-selected-row) reduced exit-to-menu from 218 to 178 ms with 112 KiB more launcher PSS. | The [source frontend](docs/BOOT_TO_GAME_HANDOFF.md#direct-source-sessions) now attaches automatic hotkeys per pad. Repeat the two-pad timing. Time the [quicker app starts and exits](docs/BOOT_TO_GAME_HANDOFF.md#applications-beside-the-compositor) on the installed independent system. After that the largest known costs are PPSSPP's own start (about 0.94 s to its window), KOReader's plugins and modules (275 ms) and SDL's udev scan (21 ms). Build the kernel with [parallel SYSTEM reads](docs/SD_CARD.md) and run its C checks. Check cold wallpaper reads and [SYSTEM read-ahead](docs/SOURCE_SYSTEM_HANDOFF.md#cold-application-reads-on-b) against first content and return. Check [first sound](docs/BOOT_TO_GAME_HANDOFF.md#first-sound) and jack transitions with the integrated B mixer paths. Time the shorter [exit path](docs/RETURN_PATH.md#needs-c) on C; host tests pass. | Autonomous on C except physical boot |
| 6 | **Restore and core correctness** | [Nestopia](docs/BOOT_TO_GAME_HANDOFF.md#nestopia-input-and-stereo) and [fMSX](docs/BOOT_TO_GAME_HANDOFF.md#synthetic-core-controls) continue authored input, picture and audio checks. [Stella and Fuse](docs/BOOT_TO_GAME_HANDOFF.md#stella-and-fuse-resume-with-their-sound) now carry their sound in states and matched every picture and sample after a resume, host only. So do [Saturn](docs/GAMING_STACK.md#saturn-save-states) and [Gearsystem, Genesis Plus GX, Beetle PCE Fast and Gambatte](docs/RETROARCH_LATENCY.md#what-our-patches-add-to-the-state), guest only and in no build. Gambatte and PUAE refuse broken states. PUAE passes timeout and retry checks, but its restore runs up to two frames, so both output streams still differ. | Run `build.sh cores stella fuse` for the AArch64 check, then resume a 2600 and a Spectrum 128K game on C and listen for a click or gap. The newer states are B18 and [B26](docs/HANDHELD_CHECKS.md#3-on-b-speed-and-power). Restore PUAE at the frame boundary. Check handheld audio and disk persistence against program progress and reset. | Autonomous; C for listening |
| 7 | **Update and recovery** | [One-build design](docs/ONE_BUILD_UPDATE.md) proposed: one signed bundle installs, updates and repairs. Signed updates, repair and restart points pass in guests with lab keys, including [profile, language and pack changes](tools/system/README.md) around the two-ABI image. | The [blank spare image](docs/CARD_LAB.md#independent-first-boot) passed guest mount and startup. The single signed bundle per build passes host tests. [Manage > Software > Updates](docs/ONE_BUILD_UPDATE.md#updating-on-the-handheld) installs one on the handheld and [works on C](docs/ONE_BUILD_UPDATE.md#on-c) and A. The [rescue tool](docs/ONE_BUILD_UPDATE.md#rescue-tool) went back a build on A; repairing one ran only in a guest. Test the printed buttons, a real power cut and full media. | dani for public trust, kernel-size limits, data migration and automatic rollback |
| 8 | **Independent construction** | The source build still imports compatibility binaries and closed components. Six unused ROCKNIX files left the recipe (2876618, host only). | Each [named import](docs/SOURCE_SYSTEM_HANDOFF.md#remaining-imports) now has a verdict. Next: own the launch scripts and profile files once the frame latency and mode work lands; confirm the six on a console-multilib build. | dani for licensing |
| 9 | **Graphics and audio as one path** | The first game sound can stall about 640 ms. The cause is a [700 ms sleep in the codec driver](docs/BOOT_TO_GAME_HANDOFF.md#first-sound), removed in the source kernel. MPV waits without display feedback. A callback does not prove a frame or sample reached the user. A [guest check](tools/system/README.md#audio-session) covers an outstanding unmute during close. [One audio process](docs/AUDIO_SESSION.md) with birdOS's own session replaces WirePlumber and pipewire-pulse in an emulated guest: about half the PSS and under a third of the start-up CPU. It runs on C in build 11: 8.5 MB instead of 15.6 MB, but applications were ready 0.19 s later. Since build 12 the daemon [starts beside the codec's job](docs/AUDIO_SESSION.md#start-up), and applications are ready at about 1.56 s again. | Run the remaining [C checks](docs/AUDIO_SESSION.md#needs-c) and refresh the boot order. Identify each frame and sample through birdArch, then the kiosk. The kiosk now offers presentation-time feedback, verified headless only. B confirmed speaker playback and [standby mute recovery](docs/SOURCE_SYSTEM_HANDOFF.md#installed-development-system-on-b). Check physical jack transitions. | Physical light and sound |
| 10 | **Power** | Standby is fast in software. [Deep sleep](docs/DEEP_SLEEP.md) is written and host-tested only, off on today's loader. **Saved for later, waiting for dani:** after the trial of the [faster loader start](docs/LOADER_START.md), it is rebuilt on that loader, then needs dani's approval of the digest and dani's hands at B. [Idle cores that power down](docs/IDLE_POWER.md#idle-cores-that-power-down) are written for the same loader and not in any build. C reset once for an unknown reason. Source fixes stop a replug from leaving USB input at 100 mA, keep battery warnings off a sleeping device and stop stick movement from waking the controls daemon. [Simulated and guest results only](tools/system/README.md#power-owners). | Finish the [crash log trial](docs/CRASH_LOG.md#device-trial); it already tells a crash from a restart on A and C. Finish [Manage > System > Diagnostics](docs/CRASH_LOG.md#problem-report): one report passed on C. RAM [survives a restart on A, not on C](docs/CRASH_LOG.md#ram-across-a-restart); a note on the card covers the rest. B needs one round. Measure the initial USB limit before C settles to 500 mA. Repeat the 68% crossing. [Stick polling and a 1008 MHz floor showed no difference on B](docs/IDLE_POWER.md#first-unplugged-run-on-b), so the [stick pause](docs/IDLE_POWER.md#sticks-rest-without-a-reader-not-merged) was not merged. [One session of 45 minutes](docs/IDLE_POWER.md#the-one-session-with-dani) should give milliwatts for each setting. [Predicting each frame's work](docs/FRAME_POWER.md) would save little (model: under 1% with no delay, saver's 3 to 5% is the ceiling): study closed, nothing to build; its cable test (B43) is optional and not planned. Apps, music and paused films dim like the menu, from the build after 16 on. The [speaker amplifier in standby](docs/IDLE_POWER.md#speaker-amplifier-in-standby) is written and off. Check [menu dimming](docs/IDLE_POWER.md#menu-dimming), installed and on by default; Manage > Hardware > Display > MENU DIMMING turns it off and on. Keep C's CPU mask fixed. [Decisions are deferred](tools/system/README.md#power-decisions-for-the-pre-release-pass). | [B reached the 70% cutoff and resumed at 68%](docs/SOURCE_SYSTEM_HANDOFF.md#installed-development-system-on-b). Check real interrupts and any deep sleep trial physically. |
| 11 | **Emulator architecture** | Direct linking alone did not speed play. Startup tables and unused memory did matter. [Source OpenBOR](docs/BOOT_TO_GAME_HANDOFF.md#provider-checks-before-retained-data) now preserves Paks and checks paired checkpoint publication. | Finish the [N64 ring](docs/BOOT_TO_GAME_HANDOFF.md#resident-core-pages) first-play check and FBNeo lazy names. Keep RetroArch as the control, and [easy to pull in](docs/GAMING_STACK.md#retroarch-upstream-now-and-later). Check path-keyed PSP slots with real titles, legacy ownership and cancellation. | Autonomous |
| 12 | **Media, reading and ports** | Isolated C launches cover MPV, two original port scripts and [reading during delayed audio](docs/BOOT_TO_GAME_HANDOFF.md#opening-a-book). B confirmed a clear tone, video and a readable page. First audible sample timing remains open. In source, not built: [the pieces ports expect](tools/system/README.md#what-ports-expect-everywhere), PortMaster without the Wi-Fi wait and new ports in the menu at once. | Check the prepared UTF-8 table and [displayed-page cache](tools/system/README.md#read-without-an-imported-port) in multilib. Verify real content and return. Then [films on the video decoder](docs/VIDEO_DECODE.md#trial-on-b), a separate trial build. | Autonomous, then physical |
| 13 | **Configurator and distribution** | Plans, packs and repair work privately. The public page is a preview without a download. [A card made from your choices](docs/CHOICES.md) joins on a host. No public image or trust root exists. | Build SYSTEM without the optional packs and measure their launches on C. Teach the updater to accept [any signed set](docs/CHOICES.md). | dani for release, redistribution and trust |
| 14 | **Gaming experience** (pillar set by dani on 2026-12-21, listed last only to keep the numbers stable) | Sustained play runs on inherited settings: three video buffers, a video thread, frame skipping and full CPU speed for every game. Since build 12 the CPU slows at 60 and 70 °C ([cooling maps](docs/GAMING_THERMAL_PROPOSAL.md)), not yet checked under load. | [First baselines on B](docs/GAMING_STACK.md#first-baselines-on-b) cover nine systems. [Every stage of a press and what can go, ranked](docs/PRESS_PATH.md): late reading, a queue that shrinks and shorter sound are written and off, trials on C first. A shorter frame queue saved about 15 ms from press to flip and is [installed for six cores](docs/GAMING_STACK.md#retroarch-frame-queue-on-b). Follow the [order of work](docs/GAMING_STACK.md#order-of-work): run the thermal limit's [B comparison](docs/GAMING_THERMAL_PROPOSAL.md), RetroArch frame latency, one sound path, kiosk (latest-moment commit [measured in games, no clear gain, off](docs/FRAME_LATENCY.md#the-kiosk-that-waits-only-while-it-helps-a-build-13)), then [no second drawing of each kiosk picture](docs/FRAME_PATH.md) (proposed, guest only), then profiles. Performance, balanced and saver [modes](docs/GAMING_STACK.md#modes-in-the-launch-owner) are in the launch owner and [passed on C](docs/GAMING_STACK.md) in part: Manage > Hardware > Battery > POWER chooses one. Finish their B checks. The [faster pad driver](docs/INPUT_LATENCY.md#needs-c) is installed, its checks are open. Every thread in play is [mapped from source](docs/SCHEDULING.md), nothing is moved yet: trace the baseline games on B with `play-trace`, then try games on cores 1 to 3. | Autonomous on B. A person for light, sound and any new refresh mode |

### Open defects

What is wrong today, and where the fix stands. Testers' wording is in
[ALPHA](docs/ALPHA.md#known-problems).

| Defect | Seen | State |
| --- | --- | --- |
| C restarted once by itself | 2026-12-14, C | [Cause unknown](docs/C_RESTART.md). It did not come back in a [stress run](docs/C_RESTART.md#the-stress-run-on-c) on 2026-12-24, so C has no limits of its own any more |
| A renamed save can carry a wrong exFAT checksum, so a repair tool may offer to delete it | Guest, all builds up to 13 | Fixed on `main` (d727405e), in build 17 on A. On older builds answer no to such a tool ([P4](docs/HANDHELD_CHECKS.md#3-on-b-speed-and-power)) |
| A power cut while a save is replaced can leave no save of that name, or an older one that comes back later | Emulator, all builds up to 18, not seen on a unit | Fixed on `main` ([exfat-replace.patch](tools/system/exfat-replace.patch), [check](tools/cloud/README.md#exfat-replace-check)), in no build. Its cost on A is not timed |
| A power cut while a save is written can leave a half-made file on blocks marked free. When that leftover is deleted later, two files can share blocks | Emulator, all builds up to 20, not seen on a unit | Fixed on `main` for the build after 20 ([exfat-new-file.patch](tools/system/exfat-new-file.patch), [check](tools/cloud/README.md#exfat-replace-check)). No card write more. Not timed on a handheld |
| A power cut can bring a file back that was deleted just before a save, on blocks marked free. Saving over it later frees another file's blocks | Emulator, every build, not seen on a unit | Fixed for the build after 20 ([exfat-deleted-name.patch](tools/system/exfat-deleted-name.patch), [check](tools/cloud/README.md#exfat-replace-check)), also for files that a program empties. Same times on A with and without. An ordinary power off right after deletes is owed on a handheld (P4b) |
| A start without its storage shows a menu that opens nothing | A, a trial packed wrongly | Fixed on `main` (16f06d2): a message, then off. In build 17 on A |
| Start-up logs are never cleaned up | C, build 12 | Fixed on `main` (fee893a2) |
| Saturn, Master System, Game Gear, Mega Drive, PC Engine and Game Boy games can resume with wrong sound or slightly off | Host and guest | Fixed on `main` (0d428c19, e544eae3, 933356cb, 67a72c48, ae751bc1), in build 17 on A |
| A rare SNES file, one with a title a letter too long, takes the game program down while loading | Host | Fixed on `main` (d8acccff), in build 17 on A |
| N64 games run slow and sound broken (Super Mario 64 at half speed, F-Zero X at a quarter) | All builds up to 13 | Fixed. [ParaLLEl N64](tools/a53/gaming-trial/PARALLEL.md) in build 20 runs both at full speed, F-Zero X at 97% |
| Yoshi's Story (N64) shows its texts as bands of dots | C, build 20 | One line gives the game the renderer that draws them, in the N64 core for the build after 20 |
| The first PSP game on a card, or after its settings were changed, doesn't keep its place | C, build 20 | Fixed on `main` for the build after 20 ([bird-psp-ready.h](tools/system/bird-psp-ready.h)) |
| Soulcalibur shows about 38 pictures a second and its sound breaks up in the intro | All builds up to 16 | [Fixed on `main`](docs/GAMING_STACK.md#soulcaliburs-sound), measured on A, in build 20 |
| Games under the kiosk can repeat pictures when the CPU is busy | B, builds 12 and 13 | [The wait is off on `main`](docs/FRAME_LATENCY.md#the-kiosk-that-waits-only-while-it-helps-a-build-13), in the next build |
| If the sound process dies in a game, only RetroArch reconnects | C | Others stay silent until left |
| PUAE's resume runs up to two frames ahead | Host | Open, row 6 |
| If storage fails to mount, the menu stays but does nothing | A, 2026-12-22, with a trial packed wrongly | Fixed on `main` (16f06d2a: a message, then power off), guest only, in build 17 on A |
| A unit with the revised panel would probably stay dark | Inferred, no unit | [Written, off](docs/UNIT_SETUP.md), waits for such a unit |
| Low Energy pads can pair late or not at all | 8BitDo Ultimate 2 | [Open](docs/BLUETOOTH_LE_PAIRING.md) |

### Unfinished fixes kept as files

No build uses these. Keep each file until its fix lands or dani drops it.

| Files in `tools/system/` | Fix | Waits on |
| --- | --- | --- |
| `h700-sticks.patch`, `h700-sticks-users.patch` | [Sticks rest without a reader](docs/IDLE_POWER.md#sticks-rest-without-a-reader-not-merged), guest-tested | A measured power saving |
| `flycast-wait.patch` | Waits for a Dreamcast picture instead of dropping it | [A reason](docs/GAMING_STACK.md#soulcaliburs-sound): it adds nothing beside the range patch |
| `sound-ports.patch` | [1,024 samples for ports](docs/AUDIO_SESSION.md#review-of-the-smaller-buffers) that name no sound buffer: about 85 ms sooner in the guest | A trial on a unit, headphones by a person |
| `h700-sticks-between.patch` | [A held stick is read twice as often](docs/INPUT_LATENCY.md#sticks): 1.6 ms sooner, guest-tested | The next kernel built for a trial |
| `mgba-rest.patch` | [A loaded GBA state goes on just as it did when it was saved](docs/GO_BACK.md#the-answer): 9 of 82 free games didn't, now all do, on a computer. The state grows by 532 bytes, older ones load | Build 22: `mgba_rest=1` in cores.sh, then [GB1 to GB4 on C](docs/GO_BACK.md#the-repair-alone) |
| `bird-back.h` | [Go back to any second](docs/GO_BACK.md): the recorder, tested by itself | Earlier features to be tried on a handheld |
| `flycast-kept.patch` | The laboratory core for [kept code](docs/KEPT_CODE.md), on top of the optimizer's shorter Dreamcast translation: 25% fewer cycles in translated code in the model, 27% of a picture's cycles on B, both with test programs only. Counted on B, it could replace 48 to 63% of the work in three games' openings, where half was the line to go on | Stopped (dani, 2026-12-25), stays off. It comes back only if the 15 Dreamcast games on C show one that its game thread holds back; [the order then](docs/KEPT_CODE.md#what-a-handheld-has-to-show) |

Settled for now: no silent audio prewake, no signed-offset opcode tables, no
O3 launcher, no OpenSSL digest in the service path, no global early-ready
flag, no blanket maximum state size and no automatic rollback journal. The
measurements are in the linked evidence. Reopen one only with a new reason.

## Decisions for dani

1. **The loader for the public release.** It is to be [exhausted, then locked](docs/LOADER_LOCK.md) before the
   alpha. BIRD's size is decided: [128 MiB for good](docs/UPDATE_SPACE_BUDGET.md#a-builds-half-of-bird) (dani, 2026-12-25).
2. **An LPDDR3 unit.** The loader for [both memory types](docs/LPDDR3.md)
   passed 60 restarts and 5 power-ons on B, an LPDDR4 unit. No LPDDR3 unit has
   run it. Getting one is the only real proof before the public release. One bought new
   in 2026 may settle [the revised screen](docs/UNIT_SETUP.md#what-only-a-unit-can-show) too.
3. **Save recovery wording.** The newer in-game save wins and the resume point
   moves to a numbered slot, as dani asked on 2026-12-15. Settled on 2026-12-18:
   the two on-screen messages are for development. Before a public release,
   normal play and exit must never reach that state, and users must not see
   them. Power loss can still cause it, so since 2026-12-19 every build except
   our test builds recovers quietly in source and keeps the state in a slot.
4. **Dreamcast cards.** All Dreamcast games share one set of memory cards, so
   saving in one moves another's resume point to a slot. Per-game cards would
   avoid that and need existing saves copied. Recommended: keep sharing for now.
5. **X and Y.** Three components disagree on which raw key is X. One labelled
   press on a device settles it. Favorites stay on Y.
6. **Boot files and records.** Contiguous boot files, a versioned boot record
   and SPL-to-Linux boot are [proposals](docs/BOOT_CONTRACT.md#open-decisions).
7. **Going public.** The current goal is a small [alpha](docs/ALPHA.md), which
   holds its decisions, its checklist and who does what. Settled: birdOS is
   always free and public; never sell birdOS or preinstalled cards. DraStic is
   in the alpha without permission yet and comes out if its author objects.
   Still dani's: create the release keys, and say when to publish.

## Needs a person at the device

The one list is in [HANDHELD_CHECKS](docs/HANDHELD_CHECKS.md#what-needs-a-person),
grouped by what has to be at hand.

## Promotion and evidence

Name the workload, stage, baseline, changed path and rollback boundary.
Compare matched devices, cards, builds, content and environmental conditions.
Use paired or alternating runs. Keep outliers. Separate warm counters, Linux
markers, isolated experiments and physical observations. Host results alone
cannot establish device latency. Monitor every affected transition.

Use the metric definitions below. Establish margins from control variation and
instrument resolution. Screen with 20 boots, require at least 60 for boot
promotion, 100 events per UI scenario and repeated cold/warm provider runs
as applicable. Require a demonstrated target gain with higher priorities
and other latency paths preserved. Neutral correctness and measurement
work must preserve performance. Investigate missed milestones, duplicate
launches, ownership loss and failures before promotion. Fault-test recovery
separately. Follow [deployment rules](DEV_WORKFLOW.md) and the
[accepted behavior](REGRESSION_BASELINES.md).

**One build (dani, 2026-12-21).** A change that proves stable on a device
becomes the build, not an option beside it. Consolidate other work into
that one latest build, which then serves as its own recovery image. Keep a
previous build only while a change is being verified, then remove it.

Update each workstream in place with the latest result and next decision.
Use Git for history.

### Metrics

All latency metrics form one tier. A candidate targeting one of them
promotes only if every other latency metric stays inside its margin.

| ID | Metric | Start | End |
|---|---|---|---|
| L1 | Power-to-usable | Power key edge (or SoC reset) | `usable_frame_ready` |
| L1a | Pre-kernel | SoC reset | Linux `start_kernel` |
| L1b | Kernel-to-usable | `start_kernel` | `usable_frame_ready` |
| L1c | Storage readiness | `start_kernel` | storage ready (gates early launches) |
| L1d | Application readiness | `start_kernel` | application readiness published |
| L2 | Shutdown | Bird accepts the shutdown action | Last kernel record before power-off |
| L2p | Perceived shutdown | Bird accepts the shutdown action | Backlight off |
| L3 | Content launch | evdev timestamp of the launching press | First content frame presented |
| L3c | First launch after boot | as L3, first launch of the boot | as L3 |
| L4 | Return to menu | evdev timestamp of the exit chord | Bird regains responsive input on a correct frame |
| L5 | Navigation | evdev timestamp of a D-pad press | Launcher framebuffer commit for that press |
| M1 | Menu-idle memory | `MemAvailable`, `Slab`, per-process PSS/USS at settled menu idle ([current state](docs/IDLE_MEMORY.md)) | |
| M2 | In-content memory | Same, during each provider's representative state | |
| M3 | Kernel footprint | Kernel `Memory:` line and reserved regions | |
| P1 | State energy | Battery-path average power per fixed state over ten-minute windows | |
| P2 | Wakeups | IRQs/s, context switches/s and per-task runtime | |

Report median and spread per metric. Report L3 and L4 per provider
(RetroArch with at least two cores, PPSSPP, DraStic, OpenBOR, MPV, one
native port), cold and warm separately.
