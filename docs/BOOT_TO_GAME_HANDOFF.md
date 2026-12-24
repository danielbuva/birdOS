# Runtime evidence on C

Measurements from 13 to 15 December 2026 of launching, playing, saving,
standing by and returning. These are isolated trials on C under its installed
kernel, not results from an installed independent system. State, builds and
next steps are in the [source handoff](SOURCE_SYSTEM_HANDOFF.md) and the
[dev plan](../DEV_PLAN.md).

| Question | Answer so far | Section |
| --- | --- | --- |
| What can lose progress? | Mixed save generations, core-owned flash, refused loads | [Mixed saves](#mixed-save-generations), [publication](#save-publication), [early exit](#resume-and-early-exit) |
| Where does launch and return time go? | Settings, ownership records and save teardown, now reduced in source | [Sessions](#direct-source-sessions), [scope](#foreground-scope-identity), [gate](#gated-launch), [quit](#final-quit-and-thumbnail) |
| Which cores restore faithfully? | Several differ in audio or input. See conditions | [Cartridges](#cartridge-replay), [other cores](#other-replay-controls), [synthetic](#synthetic-core-controls) |
| What do cores cost to load? | Pointer tables and unused memory | [Loading](#core-loading-and-translated-options), [pages](#resident-core-pages) |
| What does a complete boot of our system cost on C? | 5.7 s to apps against 8.1 s installed, on one CPU | [Whole system](#whole-source-system-on-c) |
| What does a queued game gain from starting earlier? | 9.28 to 7.48 s on one CPU, source only, then 6.41 s with the [audio](#smaller-audio-session) and [unit](#trimmed-startup-units) changes | [Earlier start](#two-step-replay-and-an-earlier-game-start) |
| Why does the first sound stall? | The codec driver slept 700 ms. Fixed in source | [First sound](#first-sound) |
| How fast is standby? | 23 ms to blank, 287 ms to ready in software | [Standby](#software-standby) |

**Conditions.** C with card C, RG34XX-SP, 2048 MiB, layout A, Linux 7.0.11,
v6.23-packs1 (b69dec7e), loader e739931c. Lid closed, USB power, 70% cap,
software wake and injected input. C/C means device C with card C. Values are
medians [min, max] in ms unless stated. No section measures physical cold
power, light, sound or button to pixel. Fixtures and temporary binds were
removed and user file digests matched after the runs.

## What changed

ROCKNIX rebuilds hwdb when it cannot validate override inputs. The missing
override directory on C forced repeated rebuilds. Retain the existing
verified hit path and carry the small initramfs hash worker through
switch_root for hits (ab1a0e1). Only absence or unsupported operation
permits BusyBox fallback. Errors or mismatches rebuild. Test staging used
a temporary unit and the same worker. The real release handoff still needs
a verified build. Restoring the original C setup means misses again.

ROCKNIX's settings generator supports a wide range of platforms, options
and accessories. Its literal GAMBATTECONF test rewrites the options file.
RetroArch expands it again on exit. Reuse was repeatedly invalidated.
305f803 recognizes a previously checked fingerprint only after an exact
successful round trip. f8a3ff8 ignores only the temporary sleep governor
lines alongside volume and brightness. Three wake cycles changed the
unfiltered digest while the filtered snapshot stayed identical. Preserve
invalidation for changed core options, hardware and settings.

## Timings and limits

All times in ms. Medians [min, max] unless specified. Warm ARM counter
and Linux BOOTTIME have different origins. There are no physical cold
power, audible onset, affected-pixel or genuinely playable frame timings.
The early journey proxy is the third KMS framebuffer log after audio
startup with separate gamepad, PCM, state and return checks. A later
dispatch probe found stalls even after these markers.

| Objective and software proxy | Reference | Isolated comparison |
|---|---:|---:|
| Counter to input-ready menu, quiet | 2040.49 [2008.77–2058.58], n=7 | 2017.03 [2007.72–2053.94], n=5, no attributable gain |
| Counter to queued buffers | 13780 [13727–13964], n=5 degraded | 8268 [8218–8369], n=4 verified hits |
| Queued selection to buffers | 9651 [9557–9799], n=5 degraded | 4104 [4044–4252], n=4 verified hits |
| Queued token exit to exact interactive menu | 585 [536–609], n=5 | 576 [535–582], n=4, overlapping |

Do not subtract these columns as a clean causal speedup. Three of five
original queued boots timed out applying boot volume (124). The optimizer
correctly refused this cohort. All five completed the launch and return.
The early observer and closed-lid work coincided with late hwdb, D-Bus
and app readiness (8240 vs quiet 5260). Causation is unresolved. C had
no embedded test title before the card catalog. Selection occurred around
2.1 s after usable, while apps were pending. Immediate selection remains
modeled. Cancellation has host coverage, no new timed device result.

- Quiet control n=7, counter offset 1833.49 [1804.58–1856.58].
  Linux input 203, usable 205, storage 652, entropy 4535, D-Bus 4729,
  apps 5260 [5200–5310], volume 5910. Loop to ext4 took 22.74 and
  hwdb 2488.77. These intervals overlap. Keep release checks and entropy.
- One fill reached apps at 5290. Five warm boots per hit recipe gave
  hwdb/apps 625/3730 stock, 720/3760 OpenSSL, 585/3700 worker,
  593/3710 staged worker. OpenSSL reversed an isolated B win with extra
  reads. Staged hits reached storage 649, entropy 3089, D-Bus 3206,
  apps 3710 [3620–3730], volume 4240. Modeled immediate gate from
  usable 5053 → 3508. Most of the change is enabling verified hits.
- Prebuilt hwdb, 2026-12-15, n=5 per arm, warm reboots. The closed-lid
  script was overridden, all four CPUs stayed online. Medians from Linux:

  | Arm | hwdb | entropy | D-Bus | apps |
  |---|---:|---:|---:|---:|
  | Installed, before | 2395 | 4985 | 5119 | 5480 [5420–5530] |
  | Prebuilt hwdb | 54 | 3145 | 3268 | 3680 [3630–3700] |
  | RNG read at 1.55 s | 2482 | 4145 | 4669 | 5220 [5160–5400] |
  | Both | 67 | 2895 | 3066 | 3580 [3500–3640] |
  | Installed, after | 2429 | 5015 | 5140 | 5570 [5480–5860] |

  Menu stayed at 204–206 and storage at 648–657. The database was staged
  on STORAGE, not built into an installed SYSTEM. A repacked SYSTEM with
  it is built twice identically, adds only that file and 1.2 MB, and has
  not booted. The verified cache hits
  above already reach 3700–3710, so against current source the gain is
  the first boot and each boot after an update, and no cache to verify.
  Entropy is now the limit. A read behind the menu is untested.
- On the installed release an earlier entropy completion also releases the
  closed-lid script. In one traced boot it took CPU1–3 offline at 3.5 s,
  autostart-era work brought them back at 7.9 s and apps took 8250. Five
  untraced boots with the same arm took 8390 [7900–8490]. This is a likely
  cause of the late 8240 boots above. Source waits for the application
  contract before parking (11f21c5). On C, override the lid helper
  for boot trials, since each closed-lid boot otherwise parks CPUs and can
  leave the stock 900 s power-off timer unprotected.
- Queued staged hwdb with original settings n=5 reached buffers in
  4978 [4902–5217] from selection, 9218 [9134–9370] from counter.
  Combined first computation 4966/9221 n=1. Four combined hits split
  into selection to provider 1985, provider to core log 1023, core to
  KMS 460, KMS to audio 551, then buffers. Compare whole rows, never
  sum independent medians. Settings alone on uncached boots gave 8639
  [8272–8699] n=4 under the slower service conditions.
- Settled stock frontend n=3 first/repeat 3266 [3262–3273] /
  1997 [1993–1998] to buffers. Exit 586 [546–590] / 502 [502–504].
  Two verified reuse screens 2290–2310 / 986–987, exit 530–535 /
  502–510. Small samples, service variants and copied state. No exit win.
- A shell lookup experiment reduced warm misses roughly 1961 → 1532
  (four each). Both versions emitted conflicting video_ctx_scaling keys
  in variable order. Discard the duplicate parser. A silent audio wake
  after idle moved first dispatch 992 → 1450 but sustained cadence
  1665 → 1450 (three each). Avoid another player or permanent audio hold.
  Three warmed ~20 s runs had 1189–1190 dispatches, p99 ≤16.695 ms,
  no gap over 25 ms and 0/1/2 frontend drops. First uses showed pauses
  near 640 ms. A log alone cannot establish gameplay.

## Whole source system on C

18 December 2026. [trial.sh](../tools/system/README.md#isolated-trial-on-a-handheld)
runs a complete SYSTEM with its own PID 1 on C's real panel, GPU, input and
codec, beside the paused installed services. Both arms start from the same
fresh configured seed in RAM, on CPU0 only at full clock, under the
**installed** kernel. Alternated runs, n=5 each, ms from PID 1.

| | Installed | Source rebuild |
| --- | ---: | ---: |
| Pulse socket | 6093 [6024–6239] | 3783 [3525–3915] |
| Replacement launcher's first frame | 6586 [6517–6652] | 4089 [3757–4336] |
| Application contract | 8064 [8036–8118] | 5746 [5693–6055] |
| PSS after six idle seconds, KiB, n=1 | 39778 | 43194 |

The installed arm spends 2.27 s rebuilding hwdb, which explains most of the
difference. That one sample put the early source system about 3.4 MB above
the reference. See the [settled comparison](#what-start-up-still-waits-for)
on a later system with four CPUs.
WirePlumber (12.2 MB), systemd (6.9) and PipeWire (5.9) are the largest.
In the source arm the CPU went to PID 1 (1.2–1.5 s), udevd (1.0), WirePlumber
(0.6), bird-autostart (0.5), the udev trigger (0.4), profiles (0.2) and
seatd (0.2). C had one CPU online for this test, so it measures work,
not the parallel critical path. There is no loader, firmware, real restart, entropy
wait, powerstate or USB link in it. Do not compare with the boot times above.

### Two-step replay and an earlier game start

Same method, source arm only, alternated, n=5 each. The change is the
[two-step device replay](../tools/system/README.md#device-replay) plus a
[profile contract](../ACTIVE_PATH.md#readiness-contracts) that lets a direct
RetroArch game start before the full application contract.

| From PID 1, ms | Before | After |
| --- | ---: | ---: |
| Pulse socket | 3772 [3540–3805] | 3067 [3046–3073] |
| Replacement launcher's first frame | 4076 [3965–4107] | 3236 [3220–3253] |
| Application contract, at the menu | 5856 [5728–5957] | 4542 [4529–4567] |
| Queued Gambatte game: PCM running | 9140 [9074–9177] | 7331 [7309–7381] |
| Queued Gambatte game: second page flip | 9283 [9228–9320] | 7479 [7463–7542] |

The game is queued before PID 1 and runs through the real supervisor, scope
and birdArch. The second flip is the first game frame handed to the display,
not light. No unit failed. A single run of each step alone suggests about
1.4 s from the replay and 0.4 s from the contract. C loaded the replay units
as a runtime fragment. The SYSTEM that has them built in passes its guests
and has not run on C. Until the game starts, PID 1 (0.8 s), WirePlumber
(0.6), the supervisor script (0.5) and bird-autostart (0.4) use the most CPU.

### Smaller audio session

Same method, n=5 each, on top of the replay and the early contract. The
change is the [split audio session](../tools/system/README.md#audio-session).

| | Before | After |
| --- | ---: | ---: |
| Application contract, at the menu, ms | 4587 [4553–4595] | 4312 [4306–4339] |
| Queued Gambatte game: PCM running, ms | 7363 [7335–7426] | 7151 [7091–7164] |
| Queued Gambatte game: second page flip, ms | 7513 [7491–7582] | 7299 [7251–7326] |
| WirePlumber CPU, ms | 605 [601–609] | 429 [420–430] |
| WirePlumber PSS, KiB | 11820 [11772–11909] | 7618 [7557–7630] |
| All processes PSS, KiB | 44447 [43817–45226] | 41808 [38241–42713] |

The total includes the shell that reads it, so compare it only within this
table. Card, port and sink listings match before and after except for the
profile-set name. Two earlier rounds are discarded: a test setting had
reached the "before" runs through the seeded storage.

### Trimmed startup units

Same method, n=5 each, on top of both changes above. The change is
[units.sh](../tools/system/README.md#startup-units). The "after" arm is the
composed SYSTEM `1bceb020935e` itself, with no fragments.

| | Before | After |
| --- | ---: | ---: |
| Replacement launcher's first frame, ms | 3226 [3174–3273] | 2366 [2319–2387] |
| Application contract, at the menu, ms | 4320 [4307–4360] | 3628 [3592–3637] |
| Queued Gambatte game: PCM running, ms | 7147 [7078–7163] | 6257 [6203–6302] |
| Queued Gambatte game: second page flip, ms | 7296 [7227–7304] | 6411 [6353–6451] |
| All processes PSS at the menu, KiB | 43158 [42853–43225] | 42852 [42724–43022] |

In two screening runs per arm the seatd sandbox accounted for about 0.2 s and the
unused units for about 0.35 s. A higher priority for the profile producer did
nothing. All of this is CPU work on one core. On four cores the units on the
longest chain matter most and the gain will be smaller.

### Glue in front of a warm game

The source image starts a managed RetroArch game through
[one native owner](../tools/system/README.md#one-game-one-process) instead of
`run-content.sh`. Both arms ran in the same trials of SYSTEM `56538e137d77` on
C, alternating order, Gambatte, one CPU, n=9 each after a discarded first
launch. Times start when the owner or script is started, not at the button.
The card was closed before every launch. "Sound" is the PCM reporting
RUNNING, not a person hearing it.

| ms | Script | Native owner |
| --- | ---: | ---: |
| Request to sound | 995 [992-1016] | 553 [550-563] |
| Request to the provider-start stage | 271 [266-278] | 6 [0-8] |
| Frontend exit after the stop signal | 156 [148-185] | 157 [149-181] |
| Frontend gone to owner returned | 166 [164-169] | 6 [1-6] |

The script runs about 60 short commands for locks, records and moves, plus a
`systemd-run` crash guard. A shell trace (n=1, which itself adds time) blamed
about 0.65 s on them. That was too high for an untraced launch. The whole
saving is 0.44 s on one core.

C later came up with all four CPUs. The same comparison, n=9 each: request to
sound 813 [800-825] against 439 [420-453] ms, and frontend gone to owner
returned 165 against 1 ms. What remains is the frontend's own start.

A card without the `save-profile` marker declines and still uses the script.
The first trial declined every launch for that reason.

### Expedited grace periods

Closing an evdev node waits for an RCU grace period. On C each close takes 9
to 33 ms with no CPU use. RetroArch probes several input nodes while starting,
so about 70 ms of its start was waiting. The same wait sits behind unmounts
and other teardown. Linux expedites grace periods until it starts `/init`,
then stops. `/init` now turns them back on through
`/sys/kernel/rcu_expedited`, right after it mounts sysfs.

Isolated trials on C, installed kernel, four CPUs, the same SYSTEM in both
arms, native owner. Warm launches n=9 each, boots n=5 each, alternating. Boot
times count from PID 1.

| ms | Normal | Expedited |
| --- | ---: | ---: |
| Warm: request to sound | 439 [430-470] | 354 [350-364] |
| Warm: stop signal to frontend exit | 192 [163-196] | 132 [129-134] |
| Boot: application contract, at the menu | 1570 [1532-1840] | 1507 [1501-1513] |
| Boot: queued game, PCM running | 2218 [2184-2234] | 2089 [2079-2129] |
| Boot: queued game, second page flip | 2295 [2252-2306] | 2160 [2159-2207] |

The replacement launcher's first frame did not change beyond noise. An
expedited grace period interrupts the CPUs that are awake and leaves idle ones
alone. Battery use and frame pacing during play are not measured. The trials
set the value just before PID 1, so the part of `/init` before that is not in
these numbers.

### What start-up still waits for

Isolated trial on C, installed kernel, four CPUs, expedited grace periods,
n=3, 19 December 2026. Milliseconds from the start of systemd, about 40 after
PID 1 itself. Every row repeated within 50 ms.

| Step | Start | Ready |
| --- | ---: | ---: |
| systemd reads its units, before it starts any | 0 | 406-411 |
| Device daemon, device replay and temporary files | 490 | 734 |
| Supervisor (`essway`) | 871-885 | 871-885 |
| `bird-codec.service` | 586-604 | 1364-1401 |
| WirePlumber, ordered after it | 1368-1405 | |
| Application contract, from PID 1 | | 1867-1904 |

Two waits stand out. systemd takes 0.4 s before any work begins. Audio then
waits about 0.5 s for `bird-codec.service`, which sits out the speaker's
700 ms sleep in the installed kernel. [The patched driver](#first-sound) has no
such sleep, but it has not run on a device. A small supervisor can only win
the first wait and part of the second row.

Repeated on C with private device nodes, fixed CPUs 0–3, expedited
grace periods and the installed kernel. RAM-backed launches in alternating
order, n=5 each. Source SYSTEM `573c7cac297c` is a later experiment.
The reference column runs the installed userspace in the same isolation.
Times are ms from observed PID 1, except systemd's own unit-load timestamp.

| Median [range] | Reference | Source | Source without generators |
| --- | ---: | ---: | ---: |
| Unit load complete from systemd | 301 [300–303] | 374 [374–379] | 340 [338–341] |
| Replacement menu frame | 3359 [3326–3401] | 933 [928–964] | 898 [892–922] |
| Profiles | absent | 1065 [1047–1085] | 1030 [1018–1044] |
| Application contract | 3898 [3843–3998] | 1777 [1752–1825] | 1740 [1724–1759] |
| Process PSS at 17 s after readiness, KiB | 39108 [39048–39367] | 35144 [34852–35308] | 35013 [34969–35164] |

No failed units. WirePlumber and PipeWire account for most of the memory
difference. The observer stayed out of the guest until after sampling.
The guest cgroup charged 0.52–0.71 ms of CPU over five seconds on the
reference and zero on both source arms. This excludes kernel and hardware
power. [Composition](../tools/system/README.md#startup-units) now drops
the eight system generators. The old getty generator was already masked.
Only a local SSH socket and a skipped remount had been generated.

The same source trial without generators still repeated first-boot
presets. The service now [persists the local machine ID](../tools/system/README.md#startup-units).
One missing file and five pending first boots matched the generated ID
underneath the mount. Seven starts with an existing ID preserved its bytes
and skipped the writer. With the pending marker, unit load finished at 338
[338–341] ms and applications at 1746 [1739–1772]. With the persisted ID
these were 219 [219–221] and 1618 [1595–1633]. The profile marker moved
from 1048 [1043–1061] to 910 [901–939]. This is a repeated-start result
with the same RAM image and installed codec.

A new [source seed](STORAGE.md) also avoids the first game detour
through the settings script. In six alternating pairs with fresh RAM
storage on C (multilib `e6d02005c73a`, installed kernel, four CPUs, at
least eight seconds between trials), changing only the panel and frontend
defaults moved queued Gambatte PCM progress from 3232 to 2188 ms and the
second framebuffer change from 3270 to 2228 ms. The general marker came
27 ms later during play. The final seed with an empty machine-ID file
gave 2070 [2047–2098] ms to PCM, 2113 [2086–2146] ms to the second change
and 1611 [1586–1682] ms to general readiness in five separate fresh trials.
All times start at PID 1. Five distinct IDs, two repeat boots unchanged.
Older profiles keep their settings and first-use repair.

A queued game could fail after the profile marker while a settled game
worked. The runner subscribed to systemd twice when it had to start audio.
Forcing WirePlumber inactive reproduced the refusal. Reusing the first
subscription let one verified scope start. Five immediate Gambatte runs
with a synthetic ROM, established ID and the rebuilt runner reached an
advancing PCM pointer at 2175 [1862–2215] ms from PID 1 and the second
display flip at 2222 [1907–2261]. The exit helper to a fresh menu marker
took 210 [210–230] ms at 10 ms clock resolution. All five returned success.
Neither a flip nor a PCM pointer establishes perceived latency.

**Codec ordering on C.** Start the existing codec job alongside local
mounts if initramfs already sees the playback node. Keep the original
ordering for a later probe. In five alternating pairs on the same
isolated system, allow eight seconds for the amplifier to power down.
The open took 803 ms in both arms (medians), including the installed
driver's delay. Times below are from PID 1 in ms.

| Queued Replay | Original ordering | When the node exists |
| --- | ---: | ---: |
| Start of codec job | 426 [417–440] | 303 [302–305] |
| Profiles | 917 [900–927] | 927 [915–943] |
| Game process | 1318 [1303–1328] | 1199 [1169–1220] |
| General applications | 1724 [1716–1768] | 1603 [1558–1636] |
| Advancing PCM | 2169 [2144–2200] | 2055 [2035–2087] |

Shorter gaps sometimes gave a 70–109 ms open. Do not mix those runs
into this comparison. Removing the job entirely let the game start even
earlier but ALSA failed in five of six runs. Active service units alone
did not prove audio readiness. Recheck the need for this job on the
independent kernel before removing it.

### Opening a book

The native reader used the same audio gate and restore as MPV. Its SDL
initialization uses video, events and controllers. Keep the display,
input, profile, content and scope checks. Skip both audio operations.

Queued book on isolated C, installed kernel, RAM multilib `03c6cb28bfdc`,
rebuilt launcher pair below. Changed only the runner. With a five-second
delay before WirePlumber, the original returned to the menu without
opening the book three times. The new runner started LuaJIT at 1455–1481 ms
from PID 1 in all three, before Pulse at 6212–6262 ms. MPV still declined
playback under that delay and launched with healthy audio. Four healthy
pairs gave LuaJIT medians 1635.5 and 1632 ms with overlapping ranges.
Every return preserved the row and took input after reconnection.
Process start and framebuffer changes leave first-page latency open.

### Returning to the selected row

Isolated C, four CPUs, installed kernel, RAM multilib `03c6cb28bfdc`.
Swapped only the [launcher pair](../launcher/README.md#return-from-content)
(`4ddcc3edf155` / `39bf87aa4a4f` to `494298fb4d7c` / `efd0abe383f1`).
Four alternating pairs of fresh starts, three launches per start with
eight seconds of idle audio before each. Synthetic Gambatte game, fixed
title and private input. Medians [range] in ms unless marked.

| Boundary | Read both frames | Rebuild on return |
| --- | ---: | ---: |
| Request to launcher exit | 38 [37–38] | 0 [0–1] |
| Replacement launcher start to usable frame | 39 [38–40] | 3 [2–3] |
| Exit helper invocation to usable menu | 218 [207–226] | 178 [173–186] |
| Launcher peak RSS, KiB | 248 [248–252] | 954 [916–1040] |
| Returned launcher PSS, KiB | 244 [244–248] | 356 [356–364] |

All 24 returned images matched the visible RGB reference. Three additional
returns per arm matched the moving title sampled just before selection.
The new path touches the wallpaper again. Cold card reads after cache
eviction and physical button-to-photon latency remain unmeasured.

In six more alternating pairs, queue A before signalling storage readiness
to the real early launcher. The data was already mounted. Both the test
pad and built-in pad remained visible to the settings helper. From observed
PID 1, RetroArch started at 1193 → 1192 ms, PCM advanced at 2490 → 2494 ms
and the second display change was at 2535 → 2537 ms. The handoff saving
precedes PID 1 in this harness. Every run launched once, returned to the
right row and accepted B after controller reconnection. Separate trials
covered cancellation, a missing file, keeping or replacing an intent and
returning from music, video and books.

**Controller count matters.** Four more alternating pairs on C with
the same queued ZIP, fresh storage, new launcher pair and reader-aware
runner. Remove only the simulated pad after handoff or keep both pads.
All eight requests launched once and restored the row. Medians [range]
in ms from PID 1, after at least eight seconds of audio idle.

| Boundary | Built-in pad only | Two pads |
| --- | ---: | ---: |
| RetroArch process | 1181.5 [1172–1194] | 1188 [1169–1201] |
| Advancing PCM | 2051 [2024–2064] | 2488 [2474–2503] |
| Second display change | 2091 [2063–2110] | 2534 [2514–2550] |

The built-in pad used direct settings in all four trials. The extra pad
required computed settings in all four. Record the controller set when
comparing launch paths. Keep per-controller setup for accessories.

### Who starts applications

Keep the early launcher ahead of the manager. Keep service ownership
with the trimmed systemd, and use the selected application's prerequisites
to decide when to run it. The normal menu can block on input during
setup. A request can join a running job. Neither needs a second resident
supervisor. The early profile contract is optional on customized cards.

| Approach | Tradeoff for this device |
| --- | --- |
| All clients after general startup | Simple ordering. Leaves stable profiles and the panel unused during unrelated work. |
| Replace PID 1 with a fixed supervisor | Could avoid the remaining manager startup and some resident memory. Needs new owners for device events, cgroups, crash cleanup, shutdown ordering, local overrides and recovery. No timing or idle evidence for a reliable replacement. |
| Early menu, selected jobs and systemd | Retains those owners and the measured idle behavior. Keep verifying which files must be stable before each consumer runs. |
| Construction or first install | Eliminate fixed generators. Commit the per-card machine ID once. Keep live device probes and user configuration repair. |

[BaseOS main at 55cddb5](https://github.com/pvaibhav/BaseOS/blob/55cddb5bb5b1e93b17ac1737bc6ec212b341ab72/rootfs/src/baseos-init.c)
runs independent read-only steps concurrently and joins before writable
work. BusyBox init owns startup and respawn. Its C initializer replaces
the earlier shell sequence. The input helper limits coldplug to the
devices SDL needs. The same H700 does not imply the same service needs
or timings, especially for PipeWire.

### Frontend work nobody uses

A 0.5 ms sampler on C put RetroArch's own start at about 300 ms before its
first loop. Three parts of it served nothing in a direct game:

- The glcore driver compiled six animated menu backgrounds. RGUI never draws
  them. Each is now compiled when a menu first draws it.
- The audio and microphone drivers listed every device. Only the settings menu
  reads the lists, so it now builds them.
- Mesa parsed its 64 KB file of per-application workarounds several times. No
  entry names RetroArch. The native owner sets `DRIRC_CONFIGDIR=/dev/null` for
  the frontend it starts. Other applications keep the file.

The first two are [bird-start.patch](../tools/system/bird-start.patch).
Isolated trial on C, installed kernel, four CPUs, expedited grace periods,
native owner, one warm game, n=9 each, rotating:

| ms | Before | Patch | Patch, no Mesa file |
| --- | ---: | ---: | ---: |
| Request to sound | 313 [307-317] | 270 [265-278] | 249 [242-254] |
| Stop signal to frontend exit | 120 [110-122] | 107 [104-117] | 108 [105-109] |

About 200 ms remain before the first loop: 80 in video setup, 47 connecting to
PipeWire, and 31 loading two fonts. On C all six backgrounds still draw, and
the device setting still cycles and lists its devices.

The composed SYSTEM with every step so far, against the script, the earlier
RetroArch and normal grace periods. Same conditions, one run, alternating,
n=9 each. This game resumes a saved state, which the table above left out:

| ms | Before | Now |
| --- | ---: | ---: |
| Request to sound | 811 [789-825] | 294 [288-421] |
| Stop signal to frontend exit | 194 [173-198] | 162 [131-163] |
| Frontend exit to owner done | 165 [165-165] | 1 [1-3] |

A game queued at boot runs its PCM at 2024 [2001-2046] ms from PID 1 and shows
its second frame at 2071 [2039-2090] ms, n=5.

### Applications beside the compositor

Three changes, measured 2026-12-19 on C in isolated trials of the independent
comparison SYSTEM: installed kernel, four CPUs, expedited grace periods, warm,
alternating arms, medians, n=4 in each cell. "Window" is the first mapped
surface with content. Files are small authored ones, and the PSP file is not a
real game, so its window is PPSSPP's own.

1. The owner opens the display socket, so a Wayland program starts beside the
   kiosk instead of after it. The kiosk also compiles its keymap once, in a
   thread, instead of once for each of three keyboards.
2. DraStic has a native owner. Its starter no longer reads `/etc/profile`, and
   kills the key mapper instead of waiting out its 1 s sleep.
3. Mesa built every GLSL built-in function before looking in its disk cache:
   29 ms in the kiosk and again in its client. Now only a cache miss does.

| ms from the request | Before | 1 and 2 | With 3 |
| --- | ---: | ---: | ---: |
| DraStic window | 1331 | 471 | 423 |
| DraStic sound | 1193 | 360 | 342 |
| DraStic exit request to owner done | 1414 | 203 | 129 |
| Music sound | 443 | 322 | 315 |
| Video window | 642 | 522 | 513 |
| Book window | 464 | 342 | 293 |
| PSP window | 1088 | 987 | 943 |

The last column comes from a separate run against column 2, whose medians
there were within 31 ms of those shown. The kiosk alone went from 160 ms to
128 ms with its keymap change, and to 92 ms with Mesa's. The first launch in a
new storage tree is slower in every arm. Nobody has watched or listened, and
none of this is installed.

Later the same day, same method, each against the column 1 and 2 build:

| Change | Before | After | n |
| --- | ---: | ---: | ---: |
| Kiosk leaves GL teardown to the kernel: DraStic exit | 193 | 147 | 4 |
| Same: PSP exit | 461 | 391 | 4 |
| mpv wrapper skips the profile already applied: music sound | 320 | 288 | 3 |
| Same: music exit | 135 | 104 | 3 |
| SDL indexes controller mappings: joystick start | 79 | 51 | 4 |
| KOReader ships compiled Lua: request to last page commit | about 1360 | about 945 | 3 |

A killed kiosk leaves the panel without a framebuffer for up to 10 ms, so it
still stops cleanly. Of the book's remaining time, SDL's udev enumeration is
about 21 ms, its GL renderer 88 ms without the Mesa change, the document
87 ms and the plugins and reader modules about 275 ms.

Leaving a book while it was still opening, about its first 1.5 s, took 4 s and
ended in a kill. KOReader turned the exit signal into Alt+F4 and discards keys
while a document loads. It is now an event of its own. On C 13 of 13 exits
between 0.1 and 3 s after the request, two with a new settings folder, ended
cleanly: as soon as the book had loaded, otherwise within 190 ms.

From exit request to the menu's first frame through the real supervisor, n=3:
music 114 to 150 ms, DraStic 149 to 165 ms, a book 200 to 217 ms. The menu
itself is drawn about 13 ms after the owner ends.

### PSP games

The script path spends about 1.2 s before PPSSPP starts. The native owner now
runs PSP games too, with the kiosk as its child and no Mesa workaround file,
which names neither program. Isolated trial on C, installed kernel, four CPUs,
expedited grace periods, one 11 MB game, warm, alternating, two runs:

| ms | Script, n=7 | Native owner, n=8 |
| --- | ---: | ---: |
| Request to sound | 1796 [1780-1803] | 479 [469-485] |
| Exit request to owner done | 746 [706-750] | 507 [480-511] |

The kiosk is ready about 165 ms in. Without a compositor sound came at about
387 ms (n=3), but the kiosk draws the volume display, so it stays. No larger
game was timed, and nobody has watched or listened to one.

### Ports

Same trial method. The port is a stand-in: a script with the usual PortMaster
steps (`control.txt`, `get_controls`, `gptokeyb`) around a small program that
plays sound. A real port adds its own loading time to both columns.

| ms | Script, ROCKNIX `control.txt`, n=7 | Native owner, birdOS `control.txt`, n=8 |
| --- | ---: | ---: |
| Request to sound | 1717 [1708-1737] | 495 [489-502] |
| Exit request to owner done | 1409 [1317-1412] | 224 [193-225] |

`control.txt` and `get_controls` alone fell from 452-459 to 59-61 ms, with the
same exported device facts. The first port after a boot still takes the script
path: 2846 ms before, about 2380 ms with the new `control.txt`.

PortMaster's own installer ran in a container on the pinned release: after it
updated itself and after it installed a new port, `control.txt` and the
release marker were unchanged. An update to a later PortMaster release is
covered only by the version check above. Later starts of two real ports are in
the [source handoff](SOURCE_SYSTEM_HANDOFF.md). Play one by hand and check its
buttons, sound and exit.

### First sound

`sun4i_codec_spk_event` in Linux calls `msleep(700)` whenever the speaker
widget powers up. DAPM runs it inside prepare, so the player, and any game
synchronized to audio, waits. Silent playback on C's `hw:0,0`, n=3, with the
blocked stack sampled:

| Codec state | hw_params and prepare |
| --- | ---: |
| Cold, speaker on | 751–759 ms, 478 of 478 blocked samples in the sleep |
| Warm | 47–49 ms |
| Cold, speaker switched on 120 ms later by another process | 59 ms |

In the last row DMA kept its 10 ms cadence while the other process slept, so
the stream does not need the wait. The remaining 47 ms is mostly the common
clock framework searching every PLL and divider for a rate that is already
set. [h700-codec.patch](../tools/system/h700-codec.patch) removes the sleep and
skips the search while the clock still holds the rate it was last given.
Built and booted virtually, where no codec exists. **C has not run it.** How
fast the amplifier becomes audible, and any pop, need a person listening.
bird-codec.service hides one such wait behind the menu. It can go once the
patched kernel is confirmed on a device.

## Rebuilt frontend on the original system

[Recipe, exact prerequisites, patch decisions and license boundaries](../tools/retroarch/README.md)
at 4cfec4f. Run fetch once, then check, control and game offline.
The source and 36 SDK package checks passed from a fresh fetch.
Two clean control extractions produced identical stripped bytes. Stock
and control matched version, all reported features, direct SONAMEs and
eager symbol resolution on C. This is a functional reference with limited
coverage. Byte identity to stock and full ABI equivalence remain open.

| AArch64 ELF | SHA-256 prefix | Bytes | .text bytes | Direct libraries |
|---|---|---:|---:|---:|
| Installed | fb5993d3 | 15930256 | 6031392 | 27 |
| Source control | 347f1400 | 16061360 | 6135872 | 27 |
| Direct game experiment | e7040ab4 | 15993552 | 6079024 | 17 |

The game build dropped 67808 bytes relative to the rebuilt control.
It is still larger than stock. Wayland and FFmpeg were the only removed
features visible to --features. SSA was disabled with FFmpeg. Keep the
original for all general use. No evidence supports deleting capabilities
from user installations.

**Device screen.** One valid warm boot, both binaries verified in tmpfs
with LD_BIND_NOW preflight, same generated card dispatch, same existing
Gambatte core, disposable binds of saves, states, Bird/state, settings
cache and RetroArch configuration. Use the existing --retroarch runner
with only the frontend path switched and the [A53 probe](../tools/a53/README.md#retroarch-pacing-probe-isolated-lab-only)
scoped to that process. Verify /proc/PID/exe, capture shared paths from
maps during play, then exit by the matching token. Use the same auto-state
across runs. Reject any mismatch in the exact five-word resume record,
launcher evdev reacquisition, provider gamepad, PCM, state load or save.
All seven passed, including both directions of state handoff. Core option
digest returned unchanged. This does not establish SRAM writes, pixel
accuracy, individual menu controls or in-game suspend compatibility.

First control with settings generation reached ALSA write at 2469,
dispatch 2575, then a 625 ms gap and short continuous cadence at 3233.
Cached order control/game/game/control/game/control, last two ~20 s.
One boot is below the five-boot comparison gate. Use the validated
journey join and per-session pacing only. Do not pool with cold or queued
groups. There was no matched first-use game build sample.

| Warm repeat screen | Rebuilt control, n=3 | Game trial, n=3 |
|---|---:|---:|
| Selection to observer constructor | 473 [456–482] | 460 [456–463] |
| Selection to first positive ALSA write | 900 [896–932] | 885 [878–914] |
| Selection to start of 12 dispatches after audio, gaps ≤25 ms | 1004 [990–1033] | 987 [979–1011] |
| Exit to menu | 499 [498–499] | 504 [494–540] |
| Injected event to read, 10 events each | 8.31 [1.50–19.42] | 14.94 [1.25–16.53] |
| Injection to next queued dispatch | 41.03 [34.23–52.33] | 46.08 [33.88–49.26] |
| Sustained p50 / p99 / max interval, one each | 16.666 / 16.696 / 19.916 | 16.666 / 19.327 / 23.861 |
| Sustained pushed / dropped, observed ALSA EPIPE | 1191 / 2, zero | 1189 / 3, zero |
| Sampled median RSS KiB, shared pages included | 65432 | 61212 |
| Distinct mapped .so paths including observer | 78 | 63 |

No clear latency win. The slower game-build input median and pacing tail
deserve replication before promotion. First submitted frame after a read
can contain old pixels. No EPIPE does not rule out audible starvation.
Observed mapping reduction is consistent across this screen. A snapshot
misses short-lived modules and resources loaded on other paths.

## Ownership and elimination order

1. **Selection.** Freestanding launcher owns framebuffer, evdev, catalog,
   single pending intent and resume location. Keep the storage/UI split,
   cancellability and exclusive transfer. Runner owns identity, guard,
   provider resolution, application contract, direct KMS, services,
   performance policy, logging, token termination and cleanup. Leave the
   kiosk and native ports separate.
2. **Provider.** Ordinary 64-bit direct launches already skip runemu.sh.
   The wrapper still covers exceptional systems, custom per-title
   settings, controller, bezel, netplay and other policy. On a cache miss
   the profile and setsettings.sh run, look up settings, rewrite options
   and create append config, options and governor data. A hit still
   fingerprints config, devices and mutable inputs. The save profile
   validates the path and maps Saves by title and States by core/title.
   [Source sessions](#direct-source-sessions) now skip this cache on
   the common H700 route. Installed images keep their existing provider.
3. **Frontend.** retroarch.c processes arguments and initializes core
   and drivers. configuration.c already layers --config, pipe-separated
   --appendconfig files and then overrides. libretro-common/file/config_file.c
   prioritizes the later layer. The private frontend now consumes the
   board layer and validated paths directly before loading overrides.
   Keep the general file reader for the user's base and extra layers.
4. **Runtime.** ELF loader → dynamic core under /tmp/cores (Gambatte
   resolved to its birdOS pack) → content, options and auto-state →
   udev input and GL core over DRM/GBM/EGL → threaded ALSA through a
   PipeWire PCM plugin. Initialization overlaps. Logs do not order all
   work. Actual maps included Mesa Gallium, DRI GBM, PipeWire modules,
   SPA, Pulse, X11/XCB, SDL2 and libwayland-client even in the trial.
   Losing direct Wayland support does not eliminate the client library.
   FFmpeg's removal also removed mapped codecs, SSL/crypto, GLib and
   HarfBuzz in this workload. Inspect dependencies before pruning.
5. **Return.** Preserve state flush, process teardown, service and CPU
   restoration, exact page/row, input reacquisition and recovery on
   failed launch. Keep one process per game for isolation. No evidence
   justifies resident core state, idle audio or a permanent frontend.
   Starting executable or core work before the global contract remains
   unproven. First demonstrate verified mounts, pack, save, input, display,
   controller and audio prerequisites separately. Neither volume completion
   nor optional networking should be assumed equivalent to playable audio.

## Optimizer and loader boundaries

5d2805d, 126c0bc, 8f8c11b and 06d5e31 extend tools/a53 with fresh log
readers, boot-ID and token joins, chronology and health checks, disjoint
slowest-path ranking, controlled delay tests and a lab-only DRM, input
and audio observer. Use tune.py profile, journey and pacing as documented
in the [optimizer guide](../tools/a53/README.md). Match clocks, source,
ELF, power and cache conditions. Keep raw rows private. Tooling remains
offline, optional and unable to install a candidate.

Earlier C attribution (56c3307, 0106, n=10) found about 431 ms before
proper entry, 399 startup including selection, 484 transfers, 64 decode,
8 placement, 12 before fixup and 127 final. Separate instrumented runs
showed early I-cache 284.58 → 157.91 → 284.59 in its initialization
window, five per arm. e39c057 keeps the clean 0109 experiment isolated.
Two builds matched, linked MMC movement corrected from 68 to 64 bytes,
three guest RAM sizes passed. No new hardware or clean gain claimed.
See [loader controls and recovery](../kernel/uboot-fast/README.md).
Linux TF1/decode overlap saved about 90 ms in a separate experiment.
The bootloader polls a FIFO. DMA, cache coherence, abort/drain guarantees
and block independence must precede extrapolation. No evidence yet favors
extra cores or a custom loader. Keep slow boots and the earlier immediate
lid resuspend restart open. Repeated delayed software reclosure did not
reproduce that restart. No destructive testing.

## Stage 1 update · isolated composition

ef92310 and 4d64643. The 43-ELF SDK reproduced the complete control without
a SYSTEM mount during compilation. The [recipe](../tools/retroarch/README.md#isolated-gb-root-and-smaller-link-sdk)
still imports 42 SDK libraries and 75 of the 78 runtime ELFs. The other
three runtime files are source-built RetroArch, Gambatte and shared zlib.
Runtime data includes keyboard tables, an H700 profile, core info, RGUI
assets, GLVND, ALSA and PipeWire client settings. Removing libz.so.1
prevented eager binding and a real supervised launch. The runner recorded
failure and cleanup. Restoring it allowed the next launch and exact return.

**One warm boot, C/C packs1, USB, lid physically closed, software wake,
no preload observer.** A temporary runner retained the installed dispatch,
pack checks and token exit, using the current source's direct function.
All sessions used the same frontend bytes and disposable auto-state chain.
The control used installed libraries and the installed core. The isolated
groups used tmpfs including content, the controlled root and rebuilt zlib.
This comparison changes both placement and composition. Keep it out of
installed latency and total memory claims. Setup, transfer and hash costs
were outside the clock. Each row has four interleaved repeats.

| Path | Selection → audio log and three buffers, ms | Token → menu, ms | Process RSS KiB |
| --- | ---: | ---: | ---: |
| Control, cached settings | 1016 [1009–1030] | 521 [485–545] | 65402 [65396–65416] |
| Isolated, installed core, cached | 921 [908–962] | 503 [488–505] | 54024 [54008–54024] |
| Isolated, source core, cached | 942 [927–946] | 500 [451–535] | 54080 [54080–54084] |
| Isolated, source core, native layers | 901 [881–947] | 495 [445–501] | 54070 [53968–54080] |

All 16 passed PCM running, gamepad descriptor identity, state reload/save,
threaded video counters and exact five-word return with reacquired input.
There were 0–3 dropped frames per short session. No SRAM banks in this
fixture. The native preset skipped settings generation and tuple I/O.
Selection to core log moved 505 → 478 ms (ranges 501–512 and 465–505).
A separate override of 80 ms over 64 ms changed the logged ALSA buffer
from 2822 to 3528 frames. The changed colorization option survived exit.
A controller display-name edit retained input ownership. Neither mapping
semantics nor the visible palette was verified. Keep the production path.

Retain the negative screen. The first 24 repeats lacked XKB and the
screenshot folder. Gamepad, sound and states passed despite the keyboard
error. Adding XKB and full RGUI assets increased the payload by 6,214,187
bytes and eliminated that error. All 512 regular files matched on C.
The executable graph reached 46 files recursively, including the entry
point. The rebuilt process mapped 31 more (33,962,056 bytes of files),
all within the root. SPA journal was packaged but absent in that sample.
No claim of sandboxing, all-feature coverage or total working-set savings.

**Listen control.** Three launches of a temporary silent 44.1 kHz stereo
WAV after an initial observer error. MPV used bird-kiosk and native PipeWire.
It mapped 62 executable files, 54 paths shared with the isolated game
after removing the root prefix. Equal paths do not imply equal bytes.
The original IPC observer mistook events for replies. Match the request
ID. Selection to IPC was 952 [936–971] ms, advancing position with
running PCM 1096 [1094–1835], exit 554 [554–558]. Pause, five-second seek,
resume, position persistence and exact return passed. Token termination
reported 143. A separate natural end reported 0. Switching the disposable
catalog identity in either direction correctly returned to Home.

After removing fixtures and rebooting, all 22 compared user and cache
files matched. Verified the original manifest, prefix, runner, frontend,
late USB guard, charge service and idle state. Stock counter to usable was
2016 before and 2048 ms after, Linux apps 5320 both (one each).
No product boot change. No power measurement or physical verification.

## Source SDK and client comparison

79ab5bb, e477ed7 · C/C packs1 on one warm boot with the original
kernel and services. The first SDK build used the earlier 145-download
base with the seatd backend rebuilt. This experiment predates the expanded
console configuration. The installed game executable ran from tmpfs
with the original libraries and cached settings. The new root used tmpfs,
source-built libraries and Gambatte with a fixed KMS profile. The media
control used the installed pack. Keep these differences explicit.

| Selection or return in ms, four repeats each | Installed stack median [range] | Source clients median [range] |
| --- | --- | --- |
| GB selection to audio and buffers | 1020 [999–1026] | 884 [878–906] |
| GB exit request to menu marker | 492 [489–499] | 499 [489–552] |
| Listen to advancing playback position and running PCM | 1067 [1049–1082] | 1000 [981–1745] |
| Listen exit request to menu marker | 555 [552–558] | 496 [462–502] |

The GB crossover used ABBA BAAB after setup. Selection to buffers on
the first reference launch with computed settings took 2916 ms. Mesa
could not cache shaders without account lookup. A first cache fill took
1159 ms, a hit 898, removing passwd and group 1151 and restoring passwd
alone 890. HOME by itself was insufficient. Median frontend RSS after
buffers was 65,424 vs 50,162 KiB. The source process mapped 70 executable
files, 13 beyond the recursive loader graph. Verified evdev, running
PCM, state reload, frame logs, state write and exact return on repeats.
Two separate disposable catalogue replacements intentionally returned
home and tripped the unchanged-selection assertion. The original identity
returned on restoration.

Listen used a generated silent 45 s stereo WAV. Initial control took
2450 ms. An early build reached playback in 992 ms but failed all Lua
scripts. Forcing LuaJIT headers fixed the ABI mismatch. Keep the first
corrected start at 1745 ms in the four trials. All four resumed, paused,
sought five seconds and returned exactly. Median MPV RSS was 38,216 vs
30,174 KiB and kiosk 28,930 vs 23,878 KiB. Do not sum RSS as private
memory. The source pair mapped 89 distinct executable files including
18 shared. The observer did not measure audible or visible onset, PSS,
power or storage latency. The return tail and slow first resume need
new matched samples before any promotion.

Removed the temporary mounts and generated track resume records. All 22
tracked ROM, save, state and configuration file digests matched. After
software reboot the original prefix, USB guard and charge service matched.
The warm counter to usable menu was 2059 ms, storage 2516 ms and app
readiness 7083 ms (n=1, reference only).

## Source runtime follow-up

The [source recipes](../tools/system/README.md) now build a private runtime
without a SYSTEM extraction. 6a604d9 verifies its manifest and the linked
decoder with synthetic FAT and damage checks at 512, 1024 and 2048 MiB.
A separate 2048 MiB guest reached PID 1 and application readiness through
the actual mount and post-flash scripts with memory-backed data. A missing
suspendmode helper initially passed the readiness check. Check the policy,
log and resulting files too. This does not establish physical boot timing.

The fresh optional multilib root (f7bc485 and 6a604d9) was 325,865,472 bytes
with 6,990 regular files. Both guest configurations passed. On C with lid
closed, CPU0 only, a RAM-only extraction of its hard-float subtree and loader
cache ran RetroArch 1.22.2 --version, eager gpSP, PCSX-ReARMed and DeSmuME
metadata calls, four plugin loader checks and Box86 guest arithmetic. No
gameplay, sound, hotplug or display inference. C remained on packs1.

## Private source selections and interaction

61f20e4, 212dfff, 015c30b, 499b8e8 · Both panel and HDMI fixtures
reached the guest. The split build produces 36 packs directly from
source installs. GB and Listen are the C selection. Verify missing
and corrupt pack refusal, shared MPV and unselected Watch rejection.
Both frontend ABIs use the mounted cores directory. The isolated
layout A rehearsal used its own trust policy, five restart points,
revert, pack and selector repair, a restored guest and simulated
retirement. Never authorize these outputs with deployed keys.

df7c5b4, b15db0e · H700 settings generation repeatedly scanned one
profile, depended on an invalid grep flag and overwrote Gambatte
preferences. On C/C at 480 MHz the corrected control and indexed
candidate took 4258 and 1794 ms median respectively on misses, n=8
each. Hit medians 144 and 145 ms. Stand-ins replaced the frontend
and global sync. Recheck unusual settings, title and device overrides.

ae087d9 · Source SYSTEM matches C on 517 controller mappings, 2,869 menu
assets and 598 overlay files by path and hash. The real udev path on C
selected the same H700 pad with 518 vs one directory and file opens.
Twelve headless GB runs per arm, including auto-load and save through
exit, took 920 vs 694 ms median. See [controls](../tools/a53/README.md#controller-lookup).
These experiments overlap other launch work. Never sum their deltas.

## Managed provider replay

The writable overlay allows user cores and metadata. The old launch
checked the lower filesystem but used overlay paths at execution.
The new runner carries the selected pair through direct and fallback
launch, state lookup and return. Verified selections bypass the overlay.
Keep the user's configuration on disk, even with save-on-exit enabled.
See [managed core ownership](DATA_V1.md#managed-core-ownership).

On C/C, closed CPU0 at 480 MHz, an unprivileged RAM fixture with a
substitute governor file ran source Gambatte via explicit -L and
--bird-session. A retained same-name binary, retained .info denying
state support and both together all left automatic saves and second
launch resume working. Direct sessions used SIGTERM for normal exit.
In the AArch64 build guest, changing only the provider's metadata to
deny states suppressed saving and loading. Both full and minimal config
saves preserved user paths. No observations of actual user files.

At fixed paths without shadows, eight alternating pairs per encoding
on C measured process start through 32 calls and exit with null drivers.
Raw fresh/resume medians were 376.45/377.39 → 377.12/378.02 ms.
RZIP was 389.94/392.21 → 389.26/394.11 ms. Ranges overlap. This isolates
the frontend, excluding pack mount, directory creation and menu latency.

## Playback position ownership

The old MPV launch scrubbed saved track choices to prevent silent playback.
Even a filtered migration changed unrelated files. Both players already
receive explicit controls. Leave input.conf, preferences and both legacy
trees intact. The [position reader](DATA_V1.md#playback-positions) needs
only the selected title. Test the retained hook separately from source
MPV, including explicit live saves when automatic saving is disabled.
That last case remains open for the retained provider.

808266c · C/C, closed, CPU0 480 MHz, RAM, generated media, stub controls
and null sinks. Eight pairs per case, process start to advancing playback
observed over IPC. Source audio with an existing bookmark took 1087 → 778
ms, warm audio 822 → 785, warm video 739 → 690. Retained player with
the hook took 875 → 704, 743 → 709 and 668 → 629 respectively. No
measurement of visible video, audible output or selection through kiosk.
Keep the earlier 1745 ms first corrected Listen run as a separate control.

## Direct source sessions

bdd7d38 · The old cache amortized repeated configuration lookups and
provider side effects. It also required a child shell, fingerprint,
per-launch append file and sometimes a global sync. For the private
frontend `run-content.sh` owns the checked title paths and scope.
`--bird-session` applies the fixed defaults and scoped
user settings to the normal in-memory configuration. Core options,
user overrides, saves and independent core selection stay with their
existing owners. Fresh roots seed Gambatte's missing correction default.

Custom readers or paths, layered base files, explicit player binds,
legacy saves and a missing first-use option stay on the shell route.
Before touching the core or display the frontend can exec that same
route for title settings, shader, filter, network,
achievement or core-specific work. No second launch after a runtime
failure. Both frontends and the compatibility wrappers agree on the
filter ABI, including the two PCSX names and DeSmuME.

Automatic hotkeys now follow the pad chosen at attachment. A custom
mapping or second controller alone no longer sends a game through the
generator. The linked arm64 entry shrank from 2,404 to 2,176 bytes and
lost the extra directory and input inventory reads. The executable and
writable page counts did not change. A ten-launch multilib guest sequence
kept the same fixed slot on Load after a shoulder swap, removal, conflicting
buttons and two same-name pads. Reconnect during play also respected the
new assignment. This used a rebuilt frontend, virtual keyboard and pads,
null output and a substitute governor file. Repeat the two-pad timing on
the handheld. The C measurements below predate this change.

On C both ELF classes ran the configuration checker. The 50 tuples
from 38 cores agreed with the corrected provider on 48 ordinary
configurations. MAME 2003 Plus and Atomiswave deliberately fell back.
This covers settings only. Both stripped binaries grew 12,288 bytes.

One C/C packs1 boot, four CPUs, raw 250, GB test fixture, source SDK and
Gambatte in tmpfs, disposable state. The installed runner used temporary
binds for both arms, identical chroot and real managed scopes. After a
three-launch pilot, repeat all six orderings twice. Values are median
[min, max], n=12 each. Time runs from injected selection to observing
audio startup and the third KMS buffer, or from the token-checked exit
request to the fresh interactive marker. PSS sums the foreground scope
at the same 900 ms offset after observing buffers.

| Settings | Selection to buffers ms | Exit to menu ms | Scope PSS KiB |
| --- | --- | --- | --- |
| Forced miss | 1259.0 [1226.8–1287.2] | 502.4 [485.7–538.9] | 48407 [47787–48719] |
| Cache hit | 909.8 [871.2–937.4] | 500.7 [485.4–545.7] | 48389 [47987–48795] |
| Direct | 881.8 [856.1–915.4] | 499.0 [489.0–549.0] | 46909 [46639–47035] |

The direct provider-to-core span was 243.8 [234.2–250.5] ms vs
282.8 [263.0–291.7] for a hit. All 36 sessions acquired the pad, ran
ALSA, reported auto-load and save success and restored identical UI bytes.
The original auto-load marker only proved a request (11cae47).
Direct left the base and tuple cache untouched and needed no append
file. Pushed/dropped counts were 1654/4, 1696/7 and 1695/7. Return
and short-run pacing remain unresolved. Keep this separate from the
480 MHz stub, installed-image, first-use, photon and audio onset tests.

## Resume and early exit

The frontend deferred a file read until two video frames to give the
core time to initialize. It could then overwrite the file on exit
before the worker even opened it. Both runner handoffs reproduced this
on C/C. The source frontend overlaps the read with initialization.
Only a live core iteration after two video frames applies the buffer
before starting the periodic writer. The exit path preserves the old state and thumbnail while
waiting. A failed load keeps automatic replacement disabled. Explicit
successful loads can recover. Preserve ordinary saves when no load
was requested. See the [evidence rules](../tools/a53/README.md#boot-to-direct-kms-and-back).

Same GB setup, copied state, exit within 1 ms of observing registration.
The original saved before reading in 8/8 with four explicit load
failures. Repeating from identical input bytes, the original replaced
all eight states, the candidate preserved all eight and their thumbnails.
Both returned to the exact row. A malformed block length also preserved
the old bytes. Exiting after successful play saved and reloaded.

The first build, 12 per arm, moved selection to buffers from 857.5 to
877.6 ms. The final build moved the success notification to actual
application. Across 16 pairs the control took 860.7 [816.7–910.7] ms
and the candidate 864.3 [830.0–883.3]. Paired difference +1.8
[−53.2, +59.2] ms. Exit 501.5 → 496.4 ms. Scope PSS 46725 → 46701
KiB. Neither stripped ELF grew. Keep the data protection. No demonstrated
overall speedup. Investigate the repeated KMS-to-audio difference
(paired +6.8 and +7.2 ms).

**Late reads in the source build.** Overlap used to allow arbitrary
play before the read finished. With a 72 ms injected delay, a test core
that saves on close lost its next save. A core that writes during play
could instead cause a false conflict. After warmup the main thread now
waits for the worker's finished queue, with a 16 ms timeout to service
input. Synchronous tasks advance through the ordinary main loop.
No extra wait when the result is ready. On both ABIs, in the container,
the two test cores reached frame 62 with save 2 and then 92 with save 3.
Quitting during the read preserved all files. Repeat on C with a large
compressed state, checking exit, the first resumed frame and sound.

### Save publication

The frontend used to truncate the destination on open and read the
entire old state for Undo. With a 512-byte process limit C wrote 512
bytes over a 3817-byte RZIP state and reported success. The source
frontend now checks the stream, sync and close before replacing the
file from the same directory. It then syncs and closes the directory
of the resolved target. A failure at this last step leaves the complete
replacement visible but reports uncertain durability. The DraStic adapter
retains its dirty image against that new inode for retry. Linux arm64
fault tests cover both sides of rename. Repeat on exFAT and measure
this additional directory operation separately from the earlier C runs.
Undo pins the prior encoded file until
needed. Failed SRAM autosaves retry even without another change. No
guarantee against power loss on exFAT. A second copy must fit while
writing. Preserve explicit symlinks and fail closed on ambiguous links.

C/C, real Gambatte, disposable data. Both raw and compressed failures
retained the original bytes. Both manual replacements and Undo worked.
Same KMS journey in RAM, 16 pairs, selection 872.3 → 867.7 ms and
return 501.7 → 496.6 ms, overlapping ranges. Scope PSS 46819 → 46643
KiB. The stripped binaries grew by 4112 and 4120 bytes (64 and 32 bit).
On the card instead, CPU0 at 480 MHz and null drivers, the compressed
slot command to publication took 21.2 → 26.6 ms and raw 8.4 → 12.6 ms
(12 each). Exit request to automatic publication took 9.6 → 14.3 and
2.3 → 12.8 ms respectively (four each). The old endpoint was close,
the new one rename after sync. These runs excluded thumbnails.

### Mixed save generations

Per-file replacement keeps a failed write from truncating an old file.
It also leaves a valid older automatic state when only battery progress
commits. Reproduced with Gambatte on C/C and in an AArch64 container
using a disposable MBC1 program. Advance one counter in SRAM and mirror
a CPU register into a second. Run 32 calls, resume for 96, permit SRAM
and fail state publication, then reopen separate copies for 32 calls.
Test raw and RZIP. Both counters reached 7951. Ordinary resume dropped
both to 3909. Blocking SRAM overwrite gave 9967 and 3909. A battery-only
copy advanced both to 9967 in this diagnostic. Never infer that choice
for an unfamiliar game.

**In source since 2026-12-15, installed since the source builds.** [bird-pair.h](../tools/system/bird-pair.h)
resolves this. The battery file is published first, then one automatic
state that also identifies the exact battery bytes, the hash of the battery
file they replaced and a checksum of the whole container. Most cores
already store the battery whole in a state, so the block points at those
bytes and carries a copy only when they are not there. The worker that
reads the state compares them while the core starts. A coherent launch
adds one small file read, a compare and a checksum. No content or core is
hashed and nothing extra is written. Ordinary readers skip the new block.

| What the next launch finds | What it does |
|---|---|
| State and battery match | Resume. |
| Battery is the file the state was replacing, or is missing or blank | Publication stopped halfway. Resume. The battery is written again at exit. |
| Any other battery | It is newer. Start from it, move the state to a numbered slot. Always logged. Shown on screen only in test builds. |
| State damaged or refused by the core | Same, with its own message. |
| State without the block, battery bytes found inside it | Resume, and keep the original in a slot when a new state replaces it. |
| Battery unreadable | Rename it aside as `.bird-N`. Resume from the verified copy in the state. |

A test build is one whose `bird_release` starts with `dev-` or `source-`. Any
other name, or none, recovers quietly, so the tested frontend is the
released one and a new release name can't turn the message on.

Kept states take the next slot, or count down from 999 when slots are
fixed or limited. Avoid occupied state and picture names. If no slot
outside rotation is reachable from the menu, keep the automatic file
in place, including across a later manual load. Loading a slot first
publishes the current battery and refuses if
that fails. The slot's older battery does not replace the newer file until
the game saves again, including across later resumes. Undo restores both.

The reader checks the envelope, checksum, lengths and offsets before
restoring the machine. Both the first layout (full copies) and the
current layout (copies or offsets) are checked. A recognized older
layout keeps its original on replacement. An unknown version or a
damaged writer block is kept for recovery. Treating it as a legacy
state without a block could skip validation. The container tests include
the earlier layout and lengths which would wrap on armhf.

An RTC base alone is not treated as progress. Core options and content are
deliberately not part of the decision. A core that keeps its own save file
can export `retro_bird_resume` and refuse an automatic state older than
that file. Beetle NGP does.

Host evidence only: `tools/system/build.sh saves` runs the built frontend
and Gambatte in the arm64 container with authored MBC1 and MBC3 clock
cartridges, raw and RZIP. It kills the process before every write, sync,
rename and unlink of a first session, a second one, a session with
periodic battery writes (every other step) and the recovery itself. Total
progress never fell below the battery on disk and a state that conflicted
always survived byte for byte. It also covers rolled back, missing,
damaged and unreplaceable files, refused and chosen slots and limited slot
ranges. These are process kills. Power loss on exFAT remains a device test.

**Manual loads and Undo, host.** Previously a failed second load could
replace the Undo snapshot while leaving the first Undo battery intact.
One test ended on machine 1 with machine 2's battery. Both frontends
now use the same operation for a slot, RAM or Undo. Capture the current
machine before replacing it, publish the battery and check the chosen
state. Commit both Undo buffers and notify the frontend only after
acceptance. A rejected restore gets the old battery before rollback.
If rollback also fails or the core disabled Undo, reset with that
battery and inhibit automatic replacement. Keep a pending RAM save
through a failed replacement capture.

`saves` and `saves-armhf` use the built objects with test-only command
bindings. Run the same sequence on C with disposable saves and the
ordinary menu. Save in-game, load a different numbered slot, try a
damaged slot, then Undo Load. Check the original scene and cartridge
after relaunch. Repeat with overwrite protection enabled. Test Undo Save
separately by comparing the original slot bytes before and after.

**Quit during a slot read, Linux arm64 host.** The running queue can
lose sight of a job before the main thread receives its callback.
Count admitted state operations until callback delivery. Close drains
them before final capture and teardown, using the existing completion
signal. Startup reads still only deliver buffers. Report a successful
resume after cartridge protection succeeds.

With null drivers, synthetic Gambatte, a 120 ms slot read delay and
Load on frame 18 followed by Quit on 20, the packaged frontend crashed
9/12 raw and 9/12 RZIP. The isolated rebuild crashed 0/12 each.
The regression holds the read until Quit and checks the older state,
newer cartridge, original slot and reopen with and without RTC. Repeat
with real inputs and storage. These counts describe a forced ordering.

**Closing after a load.** After draining callbacks, the final writer
can take the exact-sized Undo allocation. Serialize the current machine
again. If sizes differ, release the old buffer before allocating. Keep
Undo during play and periodic saves. The delayed Gambatte load above
used two overlapping 35080-byte allocations before and one after in
three arm64 Linux trials per encoding. Stripped executable and writable
spans stayed at 4013 and 420 pages. This measures allocation lifetime,
not a device peak or latency gain.

**Limited slot rotation, host.** A failed save used to retire a slot
and its picture before publication. A second game named `Pair.state-copy`
could even lose its own state during a save of `Pair`. Match the complete
basename and a canonical decimal suffix. Slot zero has no suffix. Only
a published auto-increment save advances the selection and retires an
old slot when the range is full. RAM saves retain their chosen destination
until written or superseded there. Both save suites exercise failed
captures and writes, neighbours, long names and recovery at the menu limit.

**Rewind after a load or reset, host.** The old ring included frames
from the previous session, even after the player had selected a slot.
Reset its indices and capture cadence on an accepted state or reset.
Keep the two working blocks and the history allocation. After a failed
first capture, holding the key at the boundary must never restore the
previous block. In the frontend test, rewind after reset formerly ran
4, 3, 2, 1, 0, 11, 10, 9. It now stays at zero. A slot captured at
frame 32 similarly holds at 32. On C repeat with rewind enabled, confirm
the reset, run a few frames, then hold rewind through the boundary.

**Rewind refusal, host.** A test core that changed battery 202 to 999
before returning false left 999 on disk, even when the following frame
loaded correctly. Reuse the idle forward-capture buffer for one rollback
point per hold. During movie recording or playback refresh it each step
because accepted steps can truncate the recording. Advance movie and
reverse audio only after acceptance. A refused restore invalidates the
chain and restores the checkpoint and cartridge. If rollback fails,
reset with the original cartridge and inhibit automatic replacement.

On both ABIs first-step, second-step and double refusals kept 202. An
11-step hold with unchanged cartridge made no file changes. With an
in-game write before rewind, one rename preserved 203 on disk while
the selected frame held 102. A read-only cartridge instead kept the
live 203 and the disk's 202. This covers frontend-owned memory. A core
that writes its own files still needs a separate check. The movie
and audio order checks use callback counters.

**History capacity, host.** On ARM a changed word followed by one
unchanged word could start a new run costing two words. A 4096-byte
alternating pattern produced 6150 bytes in a 4106-byte reservation.
The encoder now skips at least a pair between runs and used 4104 bytes
for that input. Wrapping also used to follow an unwritten link when
only one full difference fit. Each difference now carries its length at
both ends. The older segment's end is kept separately. An undersized
buffer leaves rewind off instead of replaying the first capture forever.
The format is private to the live process. Disk states are unchanged.

`check-rewind.c` compares retained frames byte for byte after 150
captures per capacity, partial rewinds and new branches. It also checks
long runs across the 16-bit boundaries. Both target ABIs and native
sanitizers passed. For device checks use a disposable title with visible
progress, a small buffer and rewind enabled. Cross the first wrap,
rewind partway, play a different sequence and rewind through the join.

**Periodic saves and refused restores, host, 2026-12-19.** The writer
used to copy its baseline before the automatic state supplied the
cartridge. A held slot could then look like a new in-game save. Start
the writer after the decision and compare only after the first interval.
Take the rollback copy before installing the state's battery. With an
MBC1 counter at 8821 and a held state at 4096, 88 paced frames with no
in-game writes left 4096 before the fix and 8821 after it. Refusing that
same state and restarting advanced the disk counter to 8192 before and
13546 after. The test checks both MBC1 and MBC3, raw and RZIP, and
requires distinct periodic and exit publications when play advances.

Both rebuilt ABIs passed 66 interruption points with private-file test
cores. On armhf two DS controls each resumed three times per encoding
with a seeded 256 KiB backup. A changed backup survived and the displaced
state was byte-identical. See [DS cartridge saves](#ds-cartridge-saves)
for explicit loads.

**Cost of the first version, isolated on C.** 784659b's layout, which always
carried a copy, against the frontend before it. Both were the merged source
build in tmpfs with null drivers, Gambatte, an authored cartridge, 32 calls
through exit by wait4, and scratch saves on the card. Balanced pairs, ondemand,
44 to 45% charge, one boot. Wall time in ms, paired median [range].

| Case | Difference |
|---|---|
| Launch, 8 KiB, n=32 | −0.5 [−22.8, +37.7] |
| Launch and exit, 8 KiB changed, n=32 then 64 | +6.5 [−16.7, +28.4], then +2.5 [−14.3, +231.7] |
| Launch and exit, 8 KiB unchanged, n=64 | +1.3 [−158.8, +24.0] |
| Launch and exit, 128 KiB changed, n=64 | +21.3 [−6.7, +264.6] |
| Launch and exit, 128 KiB unchanged, n=64 | +14.1 [−18.3, +188.3] |

The copy made that state 289,216 bytes instead of 157,960. Pointing at the
bytes instead (fd6314b) was not enough. `memmem` took 6 to 10 ms to find
128 KiB and the generic SHA-256 took 9 ms. The frontend now tries the place
the resumed state had the battery, then looks for a short piece, and hashes
with the SHA-2 instructions (2 ms, same digest).

**C with its lid closed: one core, powersave, 480 MHz.** The stock lid script had
parked the others, so compare rows only with each other. Same method, n=64
each, 50 to 60% charge. Wall paired median in ms, then CPU.

| Case, 128 KiB | fd6314b | Faster search and hash |
|---|---|---|
| Launch and exit, unchanged | +17.4, CPU +12.6 | +5.6, CPU +2.9 |
| Launch and exit, changed | +29.5, CPU +19.0 | +11.1, CPU +3.7 |
| Launch, exit without a state, changed | +11.4, CPU +11.4 | +4.3, CPU +4.9 |

**C awake, four cores, ondemand.** The final build, same method, n=64 each, 61 to
62% charge. The last column counts pairs where the new build was slower.

| Case | Wall paired median [range] | CPU | Slower |
|---|---|---|---|
| Launch and exit, 8 KiB unchanged | +1.3 [−36.5, +109.1] | −0.1 | 35 |
| Launch and exit, 8 KiB changed | +3.7 [−42.5, +44.7] | −1.5 | 42 |
| Launch and exit, 128 KiB unchanged | +3.2 [−146.8, +199.8] | +1.7 | 35 |
| Launch and exit, 128 KiB changed | +5.0 [−264.8, +32.6] | +0.3 | 44 |
| Launch, exit without a state, 8 KiB changed | +2.5 [−41.1, +41.7] | +0.4 | 33 |
| Launch, exit without a state, 128 KiB changed | −0.3 [−37.5, +108.8] | +2.2 | 30 |

Unchanged batteries are within noise. What remains on a changed battery
is mostly the second write waiting for the first, which the recovery rule
needs. Null drivers leave out display and audio teardown, which overlaps
the writer in a real exit.

PokeMini and Handy used to write the cartridge themselves on close, so an
older state followed by a quit replaced newer progress. Their patches hand
the EEPROM to the same writer under the existing `.eep` and `.eeprom`
names. PokeMini games that only save when switched off still do. The
frontend asks for that after taking the state and before taking the battery,
unless a chosen slot is still unsaved. An old PokeMini state carries a
different clock from its file, so its first launch starts from the file and
keeps the state in a slot.

**Files a core writes itself.** Reading the pinned sources found more cores
that put the same progress in a private file and in a state:

| Core | Files | Written | Effect of loading an older state |
| --- | --- | --- | --- |
| DeSmuME | `.dsv` | During play | Stock core immediately rewrites it. Source build keeps the restored bytes in memory. |
| Flycast | Shared `system/dc/vmu_save_*.bin`, per-game VMU `.bin`, Naomi `.eeprom` | During play | Old card in memory, newer blocks on the card, then mixed writes |
| FBNeo, MAME 2003-Plus | `.fs`, `.hi`, `.memcard`, `.nv`, `.mem` | On close | Replaced on close |
| Nestopia disk games | `.sav`, `.ups`, `.ips` | On close | Replaced on close |
| fake-08 | `cdata/*.p8d.txt` | On close | Replaced on close |

DeSmuME is the worst case. Save in the game, lose power before quitting,
and the next automatic resume replaced that save with the previous
session. For these cores an automatic state now also carries one SHA-256
over the names and contents of those files. The state reader compares it
on its worker. A difference, or a state without the hash, starts from the
files and keeps the state in a slot. Cores that write on close commit the
state after they close. If such a core crashes while closing, that
session's state is lost and the previous one remains. Other cores skip all
of this. In a folder shared by several games only files named after the
content count, so fake-08 and shared VMUs rely on the per-game session
folder.

`build.sh saves` proves the rule with stand-in cores for both kinds,
stopped before every write. The frontend without it failed that test after
an in-game save. The real fake-08 resumed its own pairs and refused an old
state. Explicit slots and torn writes still need separate checks outside
DeSmuME. Naomi `.nvmem` is unqualified.

Our default Flycast options share one set of memory cards between all
Dreamcast games, in the system folder. Until 2026-12-19 the rule looked only
in the save folder, so an older state could take back every game's newer
saves. The hash now includes those cards, except for archives, which are
arcade sets. The cost is that saving in one Dreamcast game moves another
game's resume point to a slot. Per-game cards would avoid that but need a
migration of existing cards.

Real cores in the container on 2026-12-19, null drivers, scratch saves:
DeSmuME on the rebuilt 32-bit frontend (Anguna and a 256 KiB Brain Age save)
and FinalBurn Neo (Metal Slug) resumed their own pairs, and a changed file
always beat the state. Anguna and Metal Slug were also stopped before every
file change the frontend makes. Writes a core makes through stdio were not
stopped. FinalBurn Neo's `.nv` is left out of its states, so it needs no
hash. Galaga on MAME 2003-Plus showed that the scan stopped one folder above
its `hi` and `nvram` files, so they were never compared. It now goes two
folders down, and a changed score file beats the state. Nestopia was only
read.

**Flycast on C.** Crazy Taxi, the source-built core and frontend, isolated,
scratch saves on the card, 2026-12-19. A changed shared card beat the state
and both were kept. It also showed that Flycast never resumed. The frontend
saves an undo copy before it loads a state. That parks Flycast's emulation
thread on a lock the load then holds, while the load waits 5 s for the thread
to run and gives up. `flycast-lock.patch` relies on the lock alone. Loading a
state by hand during play failed 4 of 4 times before and 0 of 5 after. Four
coherent relaunches resumed. An automatic resume now skips the undo copy,
because a refused one restarts the core instead. That cut the load step from
103 [102, 105] to 36 [34, 38] ms, n=8 each, alternating. Audio and input were
off, and only this game was run.

**More real cores in the container, 2026-12-19.** Eighteen games on Gambatte,
mGBA, Beetle NGP, Nestopia, Snes9x, Genesis Plus GX, Beetle PCE Fast and
PCSX ReARMed each resumed on three relaunches. In the 14 with a battery file,
a changed battery beat the state. The batteries were edited from outside, not
by saving in the game. The three NGP games never wrote flash without input.
Snes9x draws nothing with the null video driver, so it needs a frontend that
reports video as enabled, or `--max-frames` never ends.

**Refused states.** Gambatte and PUAE reported success after refusing a
state, so the frontend announced a resume and then replaced the automatic
state. Gambatte now walks every field and its length before it changes the
machine, and fails unless all are there. PUAE used to treat EOF after a
valid header as success even partway through RAM. Walk the hunk bounds,
including the alignment bytes, CPU, chipset, chip RAM and end markers,
before submitting the restore. Preserve the optional configuration and
fixed-capacity padding. This checks framing. A change within a well-formed
hunk still needs the outer checksum. `build.sh saves` feeds each real core
four broken states without that checksum. Check refusal, preservation in
a slot and a subsequent good resume.

**PUAE lifecycle, container.** Stopping before game initialization used
to call an unset input close callback. Pair UAE shutdown with the actual
UAE start. `check-puae.c` first closes without content, then starts a
blank disk with AROS. It stalls the CPU calls for the entire 50-call
restore limit, once with a pending request and once simulating a reader
which has claimed the file. Both must cancel, forget both file pointers,
resume execution and restore a chip RAM marker on the next request.
With that disk the previous and corrected cores each read both builds'
1,176,576-byte snapshots. All four restores produced the same 240-call
video and audio digests. Both streams differed from uninterrupted play
and from reset. This leaves exact continuation and writes to disks open.

Genesis Plus GX (Sega CD), YabaSanshiro and the second PCSX ReARMed card
keep their files out of states. NeoCD duplicates its `.srm`, which the pair
covers. PUAE, VICE, Caprice32 and DOSBox Pure write disk images or archives
and were not judged. Keep the
[trial gate](DATA_V1.md#trial-writes-and-automatic-recovery-experiment-only)
closed for unqualified pairs.

An earlier prototype also hashed content, core and options and only
refused. On C it cost 5 to 10 ms per 32-call launch. It is superseded.

### DS cartridge saves

The pinned core used the live `.dsv` as its working memory, including
while unpacking an unverified machine. A slot load alone changed byte 33
from 168 to 166. The independent armhf core now runs the cartridge bus
against a private image. It publishes through the frontend's checked
file writer after a quiet frame, at 60 frames of continuous writes or
before switching machines or closing. A failed write leaves the old file
and the live image. Refuse another load until pending progress publishes.
Restoring a state alone never replaces a nonempty file. Only an accepted
automatic resume can regenerate a missing backup without a game write.

`tools/system/build.sh saves-armhf` exercises the real core and frontend
with an authored cartridge (`check-ds.py`, removed with DeSmuME in 5e4edec6). In the armhf
container, raw and RZIP, the old slot retained 168 on disk across the
next resume. At guest frame 64 the program read 166 from its cartridge
and saved 167. Raw import, malformed and empty backups, four process
stops and a 4 KiB partial write also passed. Copying from the earlier
core into the new managed pair kept both originals and advanced the
guest counters. These are scratch tests. Keep user snapshots pinned to
their own providers.

On C use a disposable copy, the same two-frame warmup and fixed CPU
mask. Compare first play, frames around a real save burst and exit
before and after. Check the backup after a manual load, after reopening
and after an actual in-game save. Measure the added live backup memory
and the longest frame during publication before promoting this core.

### Final quit and thumbnail

Synchronous autosave kept the core and its last frame alive for the
encoder. On final quit an initialized frontend now settles outstanding
slot writes, serializes once and captures owned pixels on the video
thread. A single writer publishes the state, releases its payload,
then converts and publishes the thumbnail during shutdown. Join before
leaving content deinit. A thread creation failure runs the same writer
inline. In-process changes of game retain synchronous ownership.
State and PNG each have a checked replacement. A thumbnail failure can
leave the old picture beside a new state. The two files are not atomic
as a pair. A failed state must leave both old files in place.

C/C, one new boot, real Gambatte, KMS, PCM, temporary exFAT state
directory with other writes redirected to RAM. Two priming launches,
then 16 alternating pairs against 1848cf0. Timings in ms use
[matched events](../tools/a53/README.md#boot-to-direct-kms-and-back).

| Span | Synchronous median | Joined median | Paired difference [range] |
|---|---:|---:|---:|
| Selection to buffers | 890.0 | 887.2 | +1.6 [−27.8, +27.2] |
| Exit request to state publication | 112.8 | 115.1 | +1.6 [−15.7, +15.3] |
| State to thumbnail | 38.1 | 44.0 | +6.2 [+2.1, +11.8] |
| Thumbnail to frontend exit | 186.7 | 139.4 | −44.9 [−81.6, −21.8] |
| Exit request to menu | 505.3 | 465.2 | −42.9 [−100.1, +9.3] |

Every run reloaded and saved, reacquired input and restored the exact
row. Scope PSS 46747 → 46765 KiB during play, anonymous 17768 in both.
The 64 and 32 bit binaries grew by 4096 bytes each. Keep the checked
worker for return. No selection, peak memory or physical timing claim.
Verify larger cores, GPU readback, a full card and exit during suspend.

### Foreground scope identity

The runner used separate systemctl queries to publish the manager's
invocation and group. Exit repeatedly queried the unit name to avoid
signalling a replacement or releasing the display with live descendants.
The source image now uses [bird-scope](../tools/system/README.md#foreground-owner)
for that observation and exit. Keep the crash guard, final locked check
and the fallback for a child which exits before registration.

C/C on the same boot as the joined writer, KMS, GB, PCM and scratch
exFAT. Two priming launches then 16 balanced pairs with the same
observer in both arms. All times in ms. The active record and core
startup overlap. Positive lead means the record appeared first.

| Span | Prior median | Client median | Paired difference [range] |
|---|---:|---:|---:|
| First record to active | 232.2 | 130.3 | −101.6 [−119.1, −92.8] |
| Active lead over core log | −26.8 | 59.9 | +87.1 [+74.3, +93.6] |
| Selection to buffers | 889.5 | 864.8 | −26.5 [−63.9, +7.1] |
| Exit to state publication | 118.8 | 49.3 | −67.7 [−86.7, +64.5] |
| Frontend exit to menu | 181.1 | 136.5 | −44.2 [−60.8, −8.3] |
| Exit to menu | 501.3 | 353.1 | −113.7 [−176.5, −63.6] |

Scope PSS 46749 → 46803 KiB in play, median paired +2. Anonymous
17768 KiB both. Dropped frames 2/2273 and 5/2209 in short sessions,
insufficient to infer a pacing change. Repeated after fixing a partial
publication retry, eight new pairs. First record to active 237.1 → 128.0,
return 480.1 → 376.9, paired −116.2 [−149.1, −66.5]. Every trial loaded
and saved, restored the exact row and returned input. These are warm
observations with temporary bindings, without physical acceptance.

The launch child now supplies a second use of the same ownership proof
for [standby](../tools/system/README.md#foreground-owner). A blank-panel
C/C probe used CPU0 at 480 MHz, two warmups then 64 balanced pairs.
Each fresh scope acknowledged launch, answered an active check and
exited on TERM. Against the gated client, using the invocation property
resolver directly gave median paired launch +0.03, active −1.29 and
exit −0.87 ms, including the standby coordination. Exit medians
41.44 → 40.46 ms. This is an isolated operation, with no game or saves.
Asking for three properties before confirming presence cost +3.09 ms
on exit when the invocation had already gone. Checking first then
batching gave −0.11 ms. A private PID 1 connection per action took
+4.21, +13.87 and +7.86 ms respectively. Retain the simpler shared
connection and recheck missing-invocation handling on manager updates.

### Gated launch

The prior `systemd-run` child moved itself into the scope. Another
process then asked the manager about the same child. Keep one child
from the guard's lease through exec. The runner releases it once to
create the scope and again to run the provider, after publishing its
invocation. Preserve the old control on reference systems.

On C/C, CPU0 480 MHz with a blank panel, 12 fresh `true` launches per
arm in balanced triples. Launch through wait4 took 84.865 [81.130–89.461]
ms with systemd-run, 71.228 [68.258–74.825] with a self-registering child,
70.720 [67.257–75.317] over the manager's private socket. Child CPU
medians 33.545, 19.143, 19.362 ms. No major faults. These initial probes
exclude the runner handshake. Keep the normal bus. The private socket
did not justify special connection or peer handling.

With KMS and the same scratch exFAT protocol, a self-registering child
still polling for the gate gave paired +2.6 ms to buffers in eight
pairs. Blocking channels brought the first record to active down
130.8 → 95.5 ms. That trial lacked confirmation that both records
were published before exec. With confirmation, 16 fresh pairs against
a5fb61d on the same boot gave the following ms.

| Span | Prior median | Gated median | Paired difference [range] |
|---|---:|---:|---:|
| First record to active | 128.5 | 93.0 | −33.1 [−50.5, −20.9] |
| Provider to core log | 223.5 | 206.7 | −18.6 [−27.0, −1.9] |
| Selection to buffers | 861.6 | 837.9 | −27.0 [−58.7, +13.7] |
| Exit to menu | 362.0 | 366.5 | +0.1 [−16.8, +45.8] |

All reloaded, saved and returned to the same row. PSS 46851 → 46797
KiB, anonymous 17768 in both. Short sessions dropped 8/2208 vs 7/2207.
Native SYSTEM stayed 224727040 bytes. The only changed file in its
regular-file inventory was the 14224-byte client. C and guest cancellation
tests include rejected releases, an immediate exit, literal arguments,
a duplicate unit, surviving children and TERM resistance. Check other
providers and storage readiness separately. Discarded an earlier trial
that picked the wrong frontend and missed the rename marker.

## Provider checks before retained data

- The ROCKNIX OpenBOR starter cleared unrelated files, directories and
  links under Paks in a disposable fixture. The independent provider now
  pins the selected archive and derives existing filenames from the original
  basename. Its linked check reads across a pathname replacement. With
  the older engine, the updated runner keeps runemu settings and passes
  a private short link to an inherited descriptor. The original arm64
  engine selected it with dummy SDL and left Paks intact. This does not
  upgrade stock save writes. [Source checkpoint checks](../tools/system/README.md#foreground-save-completion) cover failed writes, retries and rollback. Check real startup, hotkeys, cancellation
  and return under the compositor. Avoid older unmodified starters.
- Independent PPSSPP slots, previews and load Undo now use a separate
  `bird/` directory under `/storage/roms/savestates/psp/ppsspp-sa`.
  The provisional prefix is lowercase SHA-256 of the exact start path
  bytes including extension. Moving a title changes its key. Replacing
  content in place does not. Keep originals and verify ownership and
  compatibility before copying any legacy slot to a free new name.
  No automatic migration or change to PSP memory-stick saves.
  The writer checks close, replacement and directory sync before
  success. Undo keeps the prior file by link or a checked copy. Preserve
  a leftover `.previous` for explicit recovery. Thumbnails are best effort.
  Linked arm64 helper trials cover collisions, failed close, both renames
  and redo. Check real titles, full exFAT and interruption separately.
  Inspect the effective H700 frame skip first. A seed
  of 3 with automatic skipping off can select fixed skipping.
- The [bank fix](DATA_V1.md#managed-core-ownership) passes its build check.
  Still exercise mGBA 128 KiB flash with bank 1 through mask, write, deferred
  unmask and a second write. Check both halves after close and reopen,
  including immediate exit. Keep run-ahead off. Compare asymmetric raw
  inputs across consumers before resolving conflicting X/Y labels.
  Preserve Y Favorites.

### DraStic on the full system

NDS selects standalone DraStic through runemu. The native-only image
omits it. The old starter removed real backup and savestates trees on
launch. The [source starter](../tools/system/start_drastic.sh) leaves
them in place, links only missing paths and stops on conflicting stores
for the same game. It reaps its own mapper. The mapper and SDL still
use the controller database. The old extra discovery step produced no
bindings consumed by this command. Test setup failures, custom links,
cancellation and exit status with [check-drastic.py](../tools/system/check-drastic.py).

The starter reads the five feature settings together. On three warm
launches per variant with the stock system.cfg and idle stand-ins for
both programs, Linux strace counted 25 → 1 system.cfg opens and 49 → 4
clone calls. The previous combined sed still replaced drastic.cfg on
each launch. The new reader made zero replacements and produced the
same bytes. Check settings changes, an unchanged relaunch and a game
name with punctuation on the target. These counts exclude runemu and
the emulator itself.

The pinned arm64 executable and touch shim ran the authored DS cartridge
in an isolated X11 container with Mesa software GLES2, dummy audio and
an idle mapper stand-in. Captured changing 256×192 textures and nonzero
stereo samples. A probe cartridge added the number of frames with A down
to save byte 33. Two completed raw launches with virtual joystick button
1 held across 18 presentations gave 18 then 36 with frame skip off.
Seven successive launches reached 126 in a separate traced run. An
extra test binding saved a numbered state. Some launches timed out even
before input. Reliability, durability, pacing and controls remain open.

The executable updates 512-byte sectors in place. Its first save probes
for a file, creates a zero-byte one and reopens it. The source shim now
keeps both cases private until a [complete write](DATA_V1.md#standalone-ds).
The arm64 build test stops at write, sync, close and rename. It also
fails a write after 100 bytes, then checks both sectors after retry.
With a 64 KiB cartridge supplied to the 512 KiB fixture, merely refusing
the retry crashed the program. A stream that reports failure instead
preserved every byte while SDL drew the save warning. The warning needs
a subsequent presentation and cannot cover failure after the last one.
Measure page changes, fsync and exit separately on exFAT. Replacing the
whole file can cost more than the former sector writes.

The probe saved a numbered state at 18, then played to 27. Loading that
slot after an earlier cartridge transaction in the session twice
flushed 18 over 27 without a new in-game save. Turning off inclusion
before loading did not protect old slots. The source shim uses the
already decoded bytes. It kept 27 and then 36 across loads. A menu
preview decoded just the screenshot. Loading a second slot without
cartridge data in the same session also kept 36 on disk, with and
without compression. A real later write still advanced from the chosen
slot. This is file and program evidence for the fixture. There is no
general success callback from the closed emulator.

For C use a disposable profile and game copy. Compare fresh and repeated
launch, exit, relaunch, mapper teardown, screen swap, audio and the same
orientation and title as the [DS display baseline](../REGRESSION_BASELINES.md).
Confirm the actual SDL renderer first. The source SDK tested here lacks
desktop OpenGL in SDL. The prior GLES2 column corruption on hardware is
a blocker until checked. Test the physical pad and an external pad and
compare an in-game save after loading a previous slot. Keep retained
profiles out of these trials.

## Deferred physical checklist

Moved to [HANDHELD_CHECKS](HANDHELD_CHECKS.md#what-needs-a-person), the only list.
Only with separately authorized disposable media and verified external recovery,
validate clean loader timing, interrupted updates, a failed first boot, signed
repair, early recovery controls and data migration.

## Core loading and translated options

The loader must resolve references before the frontend can start the
core. Original source binaries at 2ba7e29, private tmpfs on C/C, CPU0
480 MHz at both ends, panel blank 4, USB power. Six passes alternating
forward and reverse. Time from before spawning chroot through exit after
eager symbol checks and retro_get_system_info. Use the matching loader
and libraries for each ABI, including libpcap for DeSmuME. Metadata was
stable per binary with zero major faults. This ranks work for follow-up.
It does not test BIOS, gameplay, saves, input, pacing or emulation accuracy.

| Original provider | ABI | ms median [range] | Median minor faults |
| --- | --- | ---: | ---: |
| desmume | armhf | 27.32 [27.16–31.18] | 280.5 |
| gpsp | armhf | 10.50 [10.11–10.78] | 113.5 |
| pcsx_rearmed | armhf | 11.75 [11.24–11.79] | 146 |
| a5200 | A64 | 10.84 [10.46–10.96] | 125 |
| beetle_ngp | A64 | 21.77 [21.56–22.07] | 178 |
| beetle_pce_fast | A64 | 39.01 [38.75–39.47] | 879 |
| beetle_vb | A64 | 21.40 [21.22–21.58] | 175.5 |
| beetle_wswan | A64 | 26.23 [26.20–26.60] | 378 |
| cap32 | A64 | 10.61 [10.33–10.76] | 117.5 |
| dosbox_pure | A64 | 24.56 [24.11–25.19] | 240.5 |
| fake08 | A64 | 27.53 [27.30–28.26] | 217.5 |
| fbneo | A64 | 138.23 [137.93–154.50] | 3857 |
| flycast2021 | A64 | 78.42 [77.72–81.32] | 2316 |
| fmsx | A64 | 10.06 [9.62–10.25] | 109 |
| freeintv | A64 | 10.40 [10.00–10.49] | 115.5 |
| fuse | A64 | 11.37 [11.25–11.61] | 138 |
| gambatte | A64 | 40.17 [39.87–40.44] | 926 |
| gearcoleco | A64 | 21.97 [21.48–22.20] | 176 |
| gearsystem | A64 | 22.02 [21.81–22.61] | 186 |
| genesis_plus_gx | A64 | 52.79 [52.54–56.36] | 1745 |
| gw | A64 | 10.61 [10.25–10.72] | 118 |
| handy | A64 | 23.41 [23.26–23.59] | 253 |
| mame2003_plus | A64 | 97.89 [97.71–105.94] | 3234 |
| mgba | A64 | 17.62 [17.49–18.24] | 395.5 |
| mupen64plus_next | A64 | 85.06 [84.79–85.86] | 3893 |
| neocd | A64 | 23.06 [22.53–23.28] | 195.5 |
| nestopia | A64 | 45.51 [45.36–45.88] | 1296.5 |
| pcsx_rearmed | A64 | 13.01 [12.86–13.31] | 186 |
| picodrive | A64 | 12.98 [12.92–13.36] | 141.5 |
| pokemini | A64 | 10.97 [10.60–11.24] | 132.5 |
| prosystem | A64 | 10.53 [10.40–10.63] | 117 |
| puae2021 | A64 | 17.18 [16.92–17.76] | 309.5 |
| snes9x | A64 | 25.05 [24.74–25.48] | 260 |
| stella | A64 | 41.99 [41.71–45.05] | 649 |
| tic80 | A64 | 14.38 [14.22–14.69] | 128.5 |
| vecx | A64 | 11.75 [11.50–11.80] | 141 |
| vice_x64 | A64 | 24.93 [24.71–25.51] | 276 |
| yabasanshiro | A64 | 25.45 [25.14–25.75] | 229 |

Direct GB linkage saved about 4 ms here. [RELR varied by provider](../tools/a53/README.md#direct-linkage-control).
A larger cost came from fixing thousands of pointers before language
selection. [Generating the differences](../tools/system/README.md#core-option-ownership)
keeps independent core replacement and cuts eager work. Repeat the process
test ABBA BAAB three times per pair. Each artifact matched a second build.

| A64 | Control ms | Generated ms | Relative relocations | Stripped bytes |
| --- | --- | --- | --- | --- |
| Gambatte | 40.101 [39.767–43.647] | 22.806 [22.295–23.101] | 41054 → 2280 | 4641208 → 759560 |
| Beetle PCE Fast | 38.77 [38.43–42.19] | 23.15 [22.71–23.67] | 21315 → 876 | 4197392 → 971760 |
| Nestopia | 45.15 [44.93–45.64] | 30.44 [30.10–30.93] | 19660 → 5913 | 5431656 → 2427064 |

Count the later work too. In fresh processes call retro_set_environment,
answer GET_LANGUAGE for each of 39 IDs, request v2 then v1, hash the
ordered strings and NULLs supplied to each registration callback. All
three matched both interfaces ABBA per ID. Median dlopen through v2
digest over 78 samples per arm fell from 17.212 to 2.645 ms, 15.567 to
2.569 and 20.530 to 7.915 respectively. The host comparison separately
checks the source fields without relying on hashes.

GB reset, continuous and all four state reader/writer combinations matched
within their groups. At six per arm 240 unpaced calls after restore took
588.638 [588.359–592.269] → 588.480 [588.032–589.209] ms. No speed claim.
The same compiled-pad A64 frontend, real udev, null video, ALSA null,
60 frames, autoload and autosave through exit, warm ABBA BAAB ×3 gave
655.474 [645.607–689.567] → 622.927 [608.773–676.925] ms. Peak RSS was
25958 [25736–26488] → 23488 [23348–23808] KiB, median minor faults
3392 → 1936 and CPU 628.187 → 592.444 ms. Both arms opened zero profiles.
The elapsed ranges overlap. Recheck matched read-only media, KMS, sound,
non-English options and return before judging the user interaction.

## Cartridge replay

Use only private local content. C/C on USB, blank 4, CPU0 at 480 MHz at
both endpoints, unprivileged child in a disposable RAM root, no firmware
files, real saves, user profile or UI. The [replay gate](../tools/a53/README.md#core-compatibility-and-unpaced-execution)
compares both resets, both continuous writers and all four fresh reader
and writer combinations within each cartridge. Six timed samples per arm,
three ABBA groups, 240 calls after restoring the same state, callbacks
without hashes. Times in ms median [range], peak process RSS in KiB.
The four comparisons use the original and generated option tables from
the same pinned cores. Unpaced intro sequences cannot establish sustained
speed, real-time sound, display response or whole-game compatibility.

| Provider | Original | Generated | Peak RSS medians |
| --- | --- | --- | --- |
| Gambatte GB | 588.606 [588.444–588.978] | 589.455 [589.062–592.094] | 9020 → 9020 |
| Gambatte GBC | 651.563 [650.811–654.994] | 651.802 [651.148–654.197] | 10104 → 9072 |
| Nestopia NES | 2286.744 [2284.921–2351.529] | 2286.124 [2282.833–2292.787] | 17528 → 14538 |
| Beetle PCE Fast | 1144.391 [1143.873–1145.207] | 1140.999 [1140.186–1144.595] | 9582 → 9056 |

All four passed within each group. Only NES matched continuous execution
after a fresh reload in both audio and video. GB differed in both, PCE
and GBC in audio. Both builds reproduced each difference. Keep snapshot
fidelity open. First GB times separated. Repeating BAAB ABBA three
times gave 588.794 [588.175–653.397] → 588.676 [588.540–589.273], 12
each. The high control needs scheduler and frequency traces. Both
retro_run symbols were 2100 bytes and started at offset 0x340 within a
4 KiB page. No consistent execution improvement established.

Nestopia initially reported 5069 bytes after 120 frames and 5078 at
reset. The probe rejected every cross-load before calling the core.
Querying capacity on load in both processes fixed the control. Retain
the exact-size check. Game-specific state edits are unnecessary.

#### Nestopia input and stereo

The [pinned reader](https://github.com/libretro/nestopia/blob/5deada54077fae87e2873f5ad9ef77e3ab7af5e1/libretro/libretro.cpp#L1726-L1788)
skipped the input footer at equal capacity. The independent recipe
adapts the upstream [stream length](https://github.com/libretro/nestopia/commit/60a325237ce3df3a42f8f58cec5ebf0d6be412eb)
and [disk button](https://github.com/libretro/nestopia/commit/ffd4dac2e79b06ff86c25260eb74f5c769ad24ea)
fixes. Check the machine envelope and commit input only after acceptance.
Store the [left delay](https://github.com/libretro/nestopia/blob/5deada54077fae87e2873f5ad9ef77e3ab7af5e1/source/core/NstSoundRenderer.inl#L117-L137)
in an optional APU chunk, 136 bytes including the header. Older readers
skip it. Older saves start with an empty delay.

The [authored NES cartridge](../tools/system/check-nestopia.py) counts
frames, controller reads of A and battery changes while driving the
palette and a square wave. With X held for Turbo A, save after 120, 121
and 122 calls. The old build lost the pulse in two phases. Even when
the counter matched, the first 64 left samples differed. The rebuilt
AArch64 core in a container matched every counter, picture and stereo
pair on all three fresh reads for 240 calls each. Compare with idle
and actual reset. On the same program, birdArch read the previous and
new capacities in both directions, raw and RZIP, battery 4 → 8 → 12.
Keep managed folders separate. FDS side changes still need a disk trial.

For Beetle NGP, make the first cartridge flash write after querying
capacity. The [pinned wrapper](https://github.com/libretro/beetle-ngp-libretro/blob/139fe34c8dfc5585d6ee1793a7902bca79d544de/libretro.c#L721-L776)
can report success while copying only the earlier capacity. Compare
the declared length, guest RAM and flash independently. Test a freshly
sized save too, then [unload and reopen](DATA_V1.md#managed-core-ownership).

### Other replay controls

One initial write, read and reset per case on C/C. These are software
callback observations, separate from the three changed cores above.
Restoration differed from reset. Compare 240 calls after a save with
240 after a fresh load. A matching digest does not establish playability.

| Content and provider | Fresh reload versus continuation |
| --- | --- |
| SNES Snes9x, Mega Drive PicoDrive, Master System Gearsystem | Both streams matched |
| Mega Drive Genesis Plus GX, Neo Geo Pocket Color Beetle NGP | Video matched, audio differed |
| GBA gpSP armhf, arcade FBNeo | Both streams matched |
| GBA mGBA | Video matched, audio differed. Capacity 528448 before execution, 397888 after backup type selection. |
| Arcade MAME 2003-Plus | Two restores after one frame. Both streams matched on one. Neither matched on the other, which reported missing external audio samples. |
| DS DeSmuME armhf | A 16 MiB title matched both streams with one initial frame. A homebrew title exposed the empty-backup fault below. |

MAME 2003-Plus logs during load. The small harness originally provided
no logger. With that fixed, the legacy option reader still needed its
sample rate. Supply the default from the core's registration. Keep the
original negative result for automatic load at frame zero. The core
explicitly declines it. Use the same one-frame prefix on a reset control.
Do not infer support for automatic resume or disable the guard.
DeSmuME also uses the logger. Its second title exceeded the original 35 s
test CPU limit. A longer bounded run completed in interpreter mode with
RAM-only backup. Neither observation measures normal device clocks.

**Empty DS backup.** The original armhf core positions the cursor on the
final byte for the next write. On the homebrew trial without a writable
save directory, loading its own 12 MiB state aborted with std::length_error.
Tracing the reader to chunk 61 showed a zero-length RAM backup. Subtracting
one from the unsigned length wrapped. Use offset zero only for this case.
Keep the footer and normal cursor behavior. The uninstrumented recipe
reproduced the test binary byte for byte.

One writer per build on C, CPU0 480 MHz, blank panel, separate unprivileged
processes without external BIOS. In JIT mode the old reader failed on both
states. The corrected reader ran 240 calls on each, 23592960 pixels and
176913 stereo frames, identical across writers. Audio matched continuation,
video differed. Unhandled backup commands remain. The 16 MiB interpreter
control with legacy defaults and a one-frame prefix on read matched both
streams across both directions and uninterrupted execution. These are
RAM-only tests. Check file-backed saves, actual SRAM writes and a second
session separately before migration.

### Genesis Plus GX

The C core also carries whole tables for each language. Generate the
differences with the exact equalizer, clock, chip and per-channel switches.
Keep a stable table per requested language with glibc pthread_once. Retain
C++ static initialization for C++ cores. Relative relocations fell from
165423 to 134101 and stripped bytes from 12373680 to 6455664. Two isolated
builds and the regular recipe produced the same binary.

On C/C CPU0 480 MHz, panel blank, RAM root, compare original 04b86a25
with 1613f6e5. Repeat ABBA for 39 IDs in fresh processes. All v2 and v1
registrations matched. Through the v2 digest 37.643 [37.115–41.472] →
13.420 [12.167–15.544] ms, 78 per arm. Cross-load both ways with one
Mega Drive, Game Gear and Master System cartridge each, legacy defaults
and one frame before reading. All four restores per system matched each
other and differed from reset. Video matched continuation. Audio differed
from continuation for both builds on all three cartridges.

Use wait4, 12 per arm. Metadata ABBA BAAB ×3, then Mega Drive BAAB ABBA ×3.
Include unprivileged process setup and exit in the first two rows. The
last row is a subset. Do not add the times.

| Interval | Original ms median [range] | Generated ms median [range] |
| --- | --- | --- |
| Metadata | 61.263 [60.787–68.014] | 31.604 [31.446–34.666] |
| Restore and 240 calls through exit | 2001.797 [1999.632–2067.814] | 1955.915 [1952.865–2021.243] |
| 240 unpaced calls | 1889.561 [1887.173–1955.808] | 1873.505 [1869.709–1939.087] |

Peak process RSS 16734 [16576–16908] → 10876 [10748–10992] KiB.
One long observation on each side warrants scheduling traces. No paced
frame, audio, battery or visible transition conclusion.

**Alternative instruction dispatch.** The two M68K cores each have
65536 function pointers. In an isolated build, retain the generated
opcode order but emit signed 32-bit offsets from the table base. The
linker can resolve those differences. Add the base when dispatching.
Relative relocations fell from 134101 to 3031 and stripped bytes from
6455664 to 2793840. Same state on C with the same order and conditions
as above. Twelve per arm, original 1613f6e5 versus experimental eb6a86cc.
Fresh reset and restore matched across binaries.

| Interval | Pointers ms median [range] | Offsets ms median [range] |
| --- | --- | --- |
| Metadata | 31.781 [31.591–36.306] | 19.020 [18.703–20.461] |
| Restore through exit | 1957.534 [1952.849–2023.239] | 1952.068 [1946.529–2011.627] |
| 240 unpaced calls | 1874.415 [1869.875–1939.935] | 1881.371 [1876.552–1887.212] |

Peak RSS 10836 → 9100 KiB. Keep the pointers. A possible recurring
execution cost outweighs the one-time gain. Layout and scheduling
confound the extra addition. Revisit with linked instruction placement,
longer paced controls and both emulated CPUs before reconsidering.

### Frontend negotiation

On C/C CPU0 480 MHz, the Libretro software probe now calls
retro_get_system_av_info after loading content, before sizing a state.
All earlier comparisons used the same abbreviated sequence on both
sides. Keep those controls distinct. Legacy defaults and one priming
frame apply to these reruns.

* DOSBox Pure, one COM in a ZIP. The abbreviated sequence produced a
  149990-byte initial capacity and a 154430-byte writer. The core
  reported a layout error. A diagnostic re-query wrote the state, but
  no audio was submitted for 61440000 pixels. Two 100-second timeouts.
  A traced run reached the missing-output assertion with the emulator
  still active. Unloading first returned a failure promptly. The AV
  query finishes the startup frame and sets 48000 Hz, 70.0866 fps.
  Capacity stayed at 154430. The rewind diagnostic required 41354363
  bytes. Keep normal defaults. Reload matched video and differed in
  sample count. Both streams matched silence at their respective lengths.
* A 32X cartridge on PicoDrive matched continuation including silent
  audio. The Game Gear control on Gearsystem matched only video.
* PCSX-ReARMed on one CHD without an external BIOS, one write per ABI.
  AArch64 and armhf each loaded both 4456448-byte states. All four
  matched continuation, 14361600 pixels and 176400 stereo frames.
  Reset was silent and visually distinct. This earlier comparison
  omitted the AV query. Do not generalize to memory cards or other discs.
* Mupen64Plus-Next rejected a Z64 without a GL context. Keep the negative
  test separate from hardware rendering. A sentinel for a rendered
  hardware frame cannot validate its pixels.

The updated probe repeated 58 process checks across 11 content and
provider pairs. The four changed cores agreed across builds within
each reset, write and load group. With the common legacy defaults and
one-frame prefix, mGBA now matched continuation and gpSP differed in
audio. The corrected DS interpreter trial matched both streams for the
homebrew sample. AV negotiation, defaults, priming and execution mode
can affect the comparison. Keep these conditions with the measurements.

**Silence control.** The first NES cartridge matched silence for reset,
write and reload. A second with nonzero audio matched video after reload
but differed in audio on both builds. All four fresh loads per cartridge
agreed with each other. Nestopia, 240 unpaced calls, ABBA ×3 on C/C
480 MHz, six per arm. First cartridge 2287.302 [2286.802–2287.880] →
2286.504 [2284.730–2288.382] ms, median peak RSS 17536 → 14544 KiB.
Second cartridge 2311.003 [2308.886–2374.231] → 2309.361
[2307.891–2318.071] ms, 17758 → 14782 KiB. A stream digest can agree
because neither run produced a signal. Check the sample count and
silence signature before choosing an audio fixture.

### Startup suspend provider

The early lid path originally rewrote the provider in RAM to let the
display blank while audio was still initializing. The earlier image
builder prepared both known cases (491a2d0). Keep selection of these
files and the runtime transform on older images. C/C closed, blank,
CPU0 480 MHz, RAM, ABBA BAAB ×3, 12 per arm.
Shell start through selection and exit, ms median [range]. No suspend
command was executed.

| Input | Runtime transform | Checked image derivative |
| --- | --- | --- |
| Stock | 54.466 [54.082–58.302] | 30.834 [30.522–31.595] |
| USB guard already applied | 54.765 [54.522–55.591] | 31.072 [30.836–31.772] |

Each host derivative matched its device output, 13099 and 13831 bytes.
Forked observer memory is unsuitable for an RSS comparison. Recheck
cold storage, input changes and immediate wake during audio setup.
Neither lid-to-blank latency nor energy was measured. The installed
provider's missing optional freeze-list diagnostic remains separate.

### Software standby

The stock timer could outlive wake. The optional process list was
absent even for direct content and global CONT could resume unrelated
jobs. Use [one owner](../tools/system/README.md#software-standby) and
the exact foreground lease. Remove three unused startup derivatives
from the source image. With the updated scope and worker, native
SYSTEM grew by 4096 bytes versus 9d7e4fc. STORAGE was identical.

C/C packs1, one boot, software lid dispatch with the physical lid closed,
menu, USB 500 mA, 70% cap. Private PID and mount namespaces, disposable
settings, shutdown disconnected. Live panel sysfs, headphones, volume
and gamepad grabs, Pulse mute, clocks and CPU mask. Two warmups then
ABBA BAAB twice with ≥24 s awake. Medians [ranges] from dispatch in
ms, polling at 2 ms plus observation costs. PSS sums cover the sleeping
workers only.

| Observation | Installed helper | Source worker |
| --- | ---: | ---: |
| Backlight blank | 328 [326–331] | 23 [21–24] |
| CPU0 and GPU powersave | 588 [570–608] | 214 [190–241] |
| Backlight on | 725 [712–736] | 262 [244–284] |
| Resume ready | 827 [814–837] | 287 [271–311] |
| Sleeping PSS, KiB | 1632 [1624–1636] | 163 [159–164] |

Both restored raw 250, both governors, four CPUs, unmuted audio,
ungrabbed inputs and the same launcher row. Five processes became
one. After 350 ms the old helper still had two processes, the new one
none. Only the old helper changed the settings copy. With *simulated*
devices at 480 MHz, 16 separate pairs gave 945 → 42 ms to blank and
982 → 40 ms to resume. Those timings omit input release and hotplug
waits. Neither trial measured physical luminance, audible output, a
real shutdown or energy.

**Input and wake.** The kernel waits for evdev readers on detach,
even for a client that didn't grab. Check the two wake names before
opening, and verify every descriptor again before a grab. Same C/C
boot, same 500 mA menu conditions, two priming cycles then ABBA BAAB,
four pairs each. Use the [standby trace checks](../tools/a53/README.md#short-menu-standby-transitions).

* Dispatch to parked fell from 215.88 [187.93–235.06] to 171.66
  [163.21–187.47] ms. Paired change −39.84 [−62.63 to −18.44].
  The planned threaded release never ran. The 64 KiB stack was below
  this runtime's 128 KiB minimum. Both arms released serially.
* The H700 analog poll kept running behind the exclusive grab.
  A second comparison kept the open shortcut in both arms. Pausing
  this poll reduced 5070000.adc interrupts/s from 300.20
  [299.82–300.85] to zero in every settled four-second window. It
  restored 10 ms polling, the same audio and all three releases. No
  leftover worker or settings write. Paired parked +4.31 [−9.72 to
  +37.52] ms, ready −1.50 [−31.40 to +15.62] ms, PSS +4.5 [0–8] KiB.
  No latency or battery saving established for this step.

The corrected parallel release ran twice during warmup. C restarted
during the next serial control after parking. The last sample had
healthy supplies, 70%, 4.10 V battery, 5.19 V USB and 42.3 °C SoC.
No retained crash record. No attribution to power, threads or CPU
hotplug. Reject the incomplete comparison. C reconnected. The prefix
and 22 file digests matched. The exFAT dirty-mount warning was followed
by a clean read-only check on the settled mounted volume (42 directories,
322 files, no writes counted). Leave offline acceptance separate.
See [reset evidence](SOURCE_SYSTEM_HANDOFF.md#reset-evidence).

Subsequent C tests held CPU0 at 480 MHz and the real panel blank.
Three temporary SYN-only virtual inputs with independent clients
showed exclusive grabs and released serially in 0.385 [0.382–0.760]
ms total (16 repeats). Release before unpark, with the game still frozen.
In a separate RAM root with these inputs and simulated power, clocks,
audio and panel, 16 ABBA/BAAB pairs after two warmups, direct native
open to ready took 28.34 [26.55–32.87] vs 37.42 [35.54–45.09] ms via
the wrapper, paired −9.65 [−12.42 to −4.49]. Moving release alone
changed that simulated path by −0.08 ms. No real CPU transition here.

For the final C worker, removing unused unwind tables reduced the
executable mapping from 24 to 20 KiB PSS in all 16 further pairs
with the same virtual inputs. The file stayed 26928 bytes. Wake to
ready 27.55 [26.75–33.53] → 27.79 [26.85–34.14] ms, paired +0.14
[−6.10 to +5.21]. Keep the page reduction. Both LTO and avoiding the
PLT enlarged text. Recheck on toolchain or worker changes. All the
mock recovery cases passed on C, including killing the sleeper.

### Foreground memory and return

In one 1 GiB A53 QEMU guest, three cycles used a disposable Gambatte
resume, PCM WAV, 320×240 Y4M and KOReader's 720×480 MuPDF page probe.
These are snapshots after resume acceptance, MPV output setup and a
checked page raster. Game and MPV outputs were null. The game executable
was injected on tmpfs, so its file and shmem split differs from SYSTEM.
No launcher, display or device latency inference.

| Process | PSS KiB | Anonymous PSS KiB |
| --- | ---: | ---: |
| RetroArch | 13747–14037 | 3736–3740 |
| MPV audio | 22159–22292 | 8472–8704 |
| MPV video | 23979–24178 | 9632–9736 |
| Reader probe | 7267–7481 | 2540–2568 |

Cached grew from 539388 to 580176 KiB on the first cycle and then
stayed there. Background process count changed during cycle two.
Each exit in cycle three returned to 11 processes and 47999 KiB PSS
(20840 anonymous). No reason here for cache eviction or a resident
player. Measure peaks, real output buffers, menu and ports separately
with [matched idle observations](../tools/a53/README.md#memory-across-applications).

### Resident core pages

The ELF lengths alone gave a misleading order. On C/C with the lid
closed, panel blank, CPU0 480 MHz, powered, isolated RAM root, run
six ordinary eager metadata probes and two series of three separate
[page observations](../tools/a53/README.md#core-page-residency)
per source core, alternating order. All 35 A64 and three armhf
implementations reached v0 registration. No major faults in the first
series or controls. The second series also broke down anonymous memory.
These are metadata medians and ranges from that series. Present includes
fault-ahead. Zero counts refer to whole pages past the file extent.

| Core | Process PSS KiB | Present core pages | Present zero / reserved zero |
| --- | --- | --- | --- |
| FBNeo | 35824 [35748–35872] | 8196 [8179–8208] | 32 / 22525 |
| MAME 2003 Plus | 23252 [23240–23260] | 5488 [5479–5493] | 0 / 2564 |
| Mupen64Plus Next | 18848 [18804–18880] | 206 [205–225] | 11 / 38411 |
| Flycast 2021 | 13188 [13172–13284] | 2510 [2509–2540] | 568 / 5596 |
| DeSmuME armhf | 4320 [4308–4340] | 347 [328–383] | 64 / 34737 |

In the Mupen64Plus process anonymous mappings accounted for 14440 KiB.
The linked GLideN64 constructors touched a 10 MiB ring and two 2 MiB
attribute buffers. A private demand-backed candidate kept emulated RAM
intact. C/C metadata took 98.219 [97.643–99.443] → 44.818 [44.529–45.445]
ms, 16 pairs. Process PSS was 18846 → 4444 KiB in four observations
per arm. No first-play result. Keep rendering mode and early polling
fixed through init, first useful frame and verified restore. Include
a render-ready control for YabaSanshiro. A successful early load can
leave the reset output. FBNeo and MAME had 808807 and 428441 relative
relocations. Test FBNeo lazy names with the multi-title fix, aliases,
localization, re-init and states on the locked driver set.

Repeat the eight diagnostics below as fresh writers, ordinary → observed
→ observed → ordinary. The four callback digests per input agreed for
both video and audio. State bytes can differ. Median process PSS at
metadata → initialization → load → after play was 3682 → 4654 → 12908
→ 34068 KiB for VICE, 8398 → 8402 → 12986 → 12994 for Stella. Include
the snapshot and its allocator effects when interpreting this final
point. These controls exclude real games, the frontend and physical I/O.

### Synthetic core controls

Seven more AArch64 cores ran eight [original diagnostics](../tools/a53/replay-fixtures.py)
on C. Closed, blank, CPU0 480 MHz, same RAM chroot and guarded
unprivileged children. No external BIOS or user data. Legacy first
options, 120 calls before write, one priming call on fresh read and
reset, then 240 calls in each process. Compare continuation with reload
and separately distinguish reload from reset. These are callback
observations. Some software may still be in its boot sequence.

| Probe | State bytes | Continuation compared with fresh load | Reset control |
| --- | ---: | --- | --- |
| Stella, 262-line TIA color and tone | 1228 | Same video, different audio, 125760 stereo frames each | Distinct |
| Fuse, 48K SNA border and speaker | 49391 | Same video, 211404 versus 211405 stereo frames | Distinct |
| ProSystem, MARIA blank lists and cycling background | 49221 | Both match, silent | Distinct |
| Fake-08, Lua counter | 1114644 | Different video, silent | Distinct |
| TIC-80, Lua counter | 1024 | Different video, silent | Identical to load |
| TIC-80, persistent counter | 1024 | Both match, silent | Distinct |
| fMSX, no BIOS | 5242880 | Failed-start control only | Identical to load |
| VICE x64, PRG | 230364 | Different video and audio, 229888 versus 229760 frames | Reset varied between runs |

The fMSX control never established cartridge execution. The pinned port
ignored the return from `StartMSX`. The independent [adapter](../tools/system/bird-msx.c)
checks the selected model's firmware sizes before use and propagates a
failed start. The [recipe test](../tools/system/check-fmsx.py) supplies
an original Z80 boot stub and a cartridge at 0x4010. Only the cartridge
writes the RAM marker, counts vblanks, reads the joystick, changes the
VDP color and plays a PSG tone. Both display heights counted 32 active
reads against zero with idle input in 240 calls in the AArch64 container.
Select the joypad explicitly. The default probe could count replies
the game never saw. This does not exercise the runner's BIOS copy.

At full refresh the port used to latch digital input at the end of
the call and send the previous picture at line zero. The adapter uses
the port's current poll, preserves the field and tape clock and sends
the completed picture. Tall modes still do their usual work at line
192 and run through the remaining visible lines. No second buffer.
The cartridge's first visible change moved from call three to call
one in the unpaced probe. Idle RAM and audio matched for 300 calls
at both heights, with both a tone and noise. The old picture one call
later matched for calls 3 through 299.

The 5 MiB snapshot now uses 28 spare bytes for the six AY mixer phases,
noise generator, field counter and tag. The recipe compares 240 calls
of RAM, video and stereo after a cold or one-call-primed reload. It
also checks reset, a second game load and a vblank interrupt handler
alternating heights. Switch after both possible vblank lines. Switching
between them triggered a second interrupt in both builds. Its accuracy
is unresolved. Old and new cores resumed each other's raw and compressed
birdArch saves with advancing counters, but old snapshots lack mixer
history and the timing of input and presentation differs. This does
not establish exact cross-version output, SCC or FM sound, interlaced
video or disk persistence.

The adapter builds against Marat Fayzullin's fMSX 6.0 without editing
its source files. Preserve the [pinned license](https://github.com/libretro/fmsx-libretro/blob/fbe4dfc4c3e3f7eb27089def3d663a905b181845/LICENSE),
including the author's contact request and commercial restrictions.
This is host qualification only.

For every core, establish a program-specific progress signal before
comparing continuation, fresh reload and reset. A nonempty callback or
successful API return alone cannot qualify a restore.

The first 7800 test enabled DMA before supplying a display list and timed
out. Initialize the list first. The two TIC-80 programs draw the same
sequence, using a Lua variable or persistent word zero. Its pinned
libretro implementation serializes the 256 persistent words only. The
second writer stored 120 in the first word. The revised probe supplies
the registered reference interval before every call. Without it, this
core rejected the cartridge. Both versions of the diagnostic now run.

Of the final 24 observations, 23 matched the corresponding previous
successful control. The VICE reset varied. Earlier runs used an
instrumented 7800 probe and the previous negotiation on several cores.
Do not infer a frontend regression, compatibility with commercial
software or timing from this comparison. Revisit VICE startup and audio
buffering with paced input and non-silent controls.

#### Stella and Fuse resume with their sound

In the table above Stella and Fuse restored the picture but not the sound.
Both pinned cores save the machine and drop the samples still on their way
to the speaker. Stella's TIA keeps a partly filled fragment and a queue of
finished ones, which its own state [leaves out](https://github.com/stella-emu/stella/blob/5d737b2e54717753be235c4fd2cd172e307da623/src/emucore/tia/Audio.cxx#L105-L136).
Fuse's SZX snapshot has no Blip_Buffer contents, phase or synth
amplitudes, and the AY noise and envelope generators sat in function
statics. A resumed game therefore played other samples than the one that
saved, and Fuse was one sample short in the first frame.

The recipe appends that sound as a tagged block at the end of the state:
[stella-state.patch](../tools/system/stella-state.patch) and
[fuse-state.patch](../tools/system/fuse-state.patch). The core checks the
footer and the block's framing before it touches the machine and refuses
a damaged one. A state without the tag is an older one and loads exactly
as before. A block written for another audio layout, such as a changed
Stella stereo option, is skipped. Stella states grow from 1228 to 8072
bytes for the probe cartridge, Fuse states by a few hundred bytes. The
pinned Fuse wrapper also copied a whole snapshot into a smaller buffer
under its default automatic size. It now refuses.

[check-continuity.py](../tools/system/check-continuity.py) runs in the
core recipe. A 2600 cartridge drives two tones, pitch, volume and the
background. A Spectrum 128K program plays AY tone, noise and envelope with
the beeper and steps the border. Saving after 120, 121 and 122 frames, all
240 following frames matched in every picture, sample count and sample
digest, with play-through and reset as controls. Older states kept the
picture and differed in sound, and three damaged footers or blocks were
refused. The pinned cores fail the same check, and so does Fuse with the AY
restore removed. Host evidence only, 2026-12-22: x86-64 builds from the
pinned sources and patches with the ROCKNIX Stella patch, not yet the
AArch64 recipe run.

PUAE is not covered. Its restore runs up to two frames inside
`retro_unserialize`, so on a blank AROS disk the first frame after a load
has no picture and later changes arrive about two frames early. That
needs a restore at the frame boundary, a separate change.

### Optional PSP and DS route review (task 75, source)

**Analysis** of `171d94f8`; no new guest trace or physical timing.
The existing native owner timings above are different evidence.

| Route | Already fixed before launch | Live work to retain | Reviewable candidate |
| --- | --- | --- | --- |
| PSP | H700 renderer/wrapper selection, immutable defaults/resources and language link; first-use profile is deliberately lazy | Preserve actual user INI, custom profile compatibility, provider and audio/display readiness, state/store and scope ownership | In legacy fallback the pinned wrapper does eight settings lookups and independently rewrites seven INI keys. One parse plus unchanged-byte detection may remove needless writes, without changing precedence, achievement setup, lazy first use or native warm route. |
| DS | Selected immutable provider and built-in controller data; user profile only seeded when missing | Check actual per-title save/state store, BIOS and custom mapper; compare three config values before writing; start mapper and provider in owned session | Native compatibility guard and DS starter each read mutable system.cfg. Consider one per-session snapshot preserving exact per-title/global and fallback precedence; keep all real storage/conflict checks. |

Sources: [install-providers](../tools/system/install-providers.sh),
[console recipe](../tools/system/console.sh),
[initial config](../tools/system/userconfig.sh),
[native owner](../tools/system/bird-run.h), and the pinned ROCKNIX
PSP wrapper plus the current DS starter. The native owner waits for
the full application contract for PSP/DS, starts the kiosk, checks
live audio state, creates an authorized child/scope, waits for
readiness and restores volume with a bounded asynchronous helper.
Those are live session duties, not fixed hardware discovery.
Split non-libretro routes remain with the existing authenticated
legacy owner. No bypass, change to production launcher, caching of
mutable user choices or profile pre-copy at boot. Confirm from
normal guest trace and matched first picture/audio/selection bytes
before owner changes; internal closed-provider file traces remain
unmeasured.

### Managed libretro route review (task 75, analysis)

Source at `083523d`; no new guest trace or physical measurement.
The native and compatibility routes have different work, so count them
separately rather than attributing all wrapper work to every launch.

| Stage | Ownership and work |
| --- | --- |
| Menu request | [supervisor.sh](../kernel/rocknix/stock-root/supervisor.sh) calls the native owner, then the compatibility runner only on a declined request. |
| Resolve provider | [bird-run.h](../tools/system/bird-run.h) resolves the compiled content tuple, checks current readiness, user settings and profile, and retains the existing pack verification route for split builds. |
| Start managed session | The native owner uses direct KMS, publishes OSD state, checks live audio, prepares the selected save/state directories, admits a gated child to its owned scope and executes the frontend with selected provider and save paths. Volume restoration is separate. |
| Frontend entry | [bird-session.h](../tools/system/bird-session.h) reads the current settings, checks the selected provider contract, sets the governor and supplies the actual core/config arguments. Compatibility is allowed before opening the core/display, not as a retry of an already launched game. |

One warm-launch measurement candidate is the existing directory-preparation
loop in `folders()`: for a normal one-level GB title the save and state
paths contain four components each beneath DATA. The current implementation
attempts one mkdir and then reads directory metadata per component, so
there are eight attempts and eight metadata checks if all directories
already exist. This is a source count, not a syscall trace. Measure actual
warm and first-use costs in the existing [check-run.py](../tools/system/check-run.py)
fixture before proposing any change. Retain directory identity checks,
first-use creation, error handling, and save ownership. Also count both
governor requests from the supervisor and frontend: duplicate requests
are not evidence of redundancy, since the first write may not succeed.
No implementation or defaults changed. Needs owner review and a matched
guest route trace before either candidate becomes an optimization.

### Film and port ownership review (task 75, source)

**Analysis** at `a89d571a`; prior recorded native port/media timings
above remain separate. No new execution or timing claim.

| Route | Fixed at construction or setup | Live duties and candidate |
| --- | --- | --- |
| Film/music | [card.py](../tools/system/card.py) installs native position handling in the retained compatibility hook at construction; native owner supplies kiosk/profile facts. | [Media wrapper](../kernel/rocknix/stock-root/bird-mpv-player.sh) checks actual content/controller helper; per-session IPC, one controls child, kiosk geometry, position and volume ownership are live. Native route already avoids legacy geometry helpers. Consider event notification instead of the controls' conditional 10 ms socket-ready retry only if measured; retain watch-before-recheck, timed recovery and first-input behavior. |
| Ordinary port/PortMaster | [prepare-ports.sh](../kernel/rocknix/stock-root/prepare-ports.sh) stages and verifies offline provider/checkpoint; first selection, not boot, establishes actual namespace and adapter readiness. | Arbitrary engine display readiness, verified current provider, custom controller mapping, retained runtime and offline fallback are live. [Matching PortMaster control](../tools/system/portmaster-control.txt) re-reads RAM and checks installed armhf loader per matching invocation; evaluate emitting a verified composed-profile ABI fact and setup-measured RAM only with correct invalidation. Keep fallback for unknown version, external controllers and live user mappings. |

The PortMaster UI's battery/network path is distinct from the ordinary
port route. Do not remove arbitrary shell profile functions merely
because a native route's environment already matches. Any adapter
reuse must verify exact destination identity, permissions and user
state. No launcher/runner changes, raw initiation bypass, position
format or trust-model change. Needs normal guest route trace and
matched first picture/controls before a proposal becomes implementation.

### Core startup measurement design (task 78, analysis)

Source review at `693de7a`. Reuse the existing core observer and
authored diagnostics rather than measuring a second frontend.
Proposed ordinary stages: metadata load, registered initialization,
successful content load, first nonempty software frame, and roughly
ten seconds of emulated progress (record negotiated FPS and actual
calls). An uninterrupted run with the same binary, authored input,
options, pad actions and callback digests is the matched control;
do not use a stopped/hash-heavy measurement as startup timing.

Extend the existing resident-page reader with those stage labels
and workload identity. Native isolated ARM64 or a system guest can
observe its own process pages using the verified page model; QEMU
user-mode host RSS includes translation/loader overhead and is
not target process residency. Present/mapped/reserved pages are not
proof of bytes initialized. Use reviewed symbol/link-map sizes and
source loop extents for tables, then measure only a named candidate
if needed. Separate actual successful file opens/reads from mappings
left near exit, and record incomplete attribution rather than
inferring every file read from surviving maps.

Begin with existing original software-rendered fixtures and compare
pixel/audio/progress digests. A blank frame, unsupported negotiated
renderer or missing legitimate firmware is an explicit coverage
gap, not evidence the core has reached first picture. No new
runtime measurement, hardware timing or production optimization
follows from this source design.

#### Verified initial ARM64 system-guest memory control (task 78)

Source base `2e60561` with opt-in observer; exact prior patched
guest Image `afd7349195ac43d718ce8e2f6028238edb4287672c83c9d064fa478faf67faf0`,
Linux 7.0.11 AArch64/4KiB pages, QEMU 10.0.13 system TCG.
Ordinary ProSystem authored fixture and same observer with
aggregate self-memory samples produced byte-identical 720-call
output SHA-256 `66b26fe0c36c2498b89867bd3ff52f3a00dc777fcc4e4e135cdca543612b8cc6`.
Guest context was independently checked by the runner.

| Stage | RSS KiB | PSS KiB | PSS anonymous KiB |
| --- | ---: | ---: | ---: |
| Metadata loaded | 1308 | 1306 | 104 |
| Initialized | 1448 | 1446 | 116 |
| Content loaded | 1908 | 1906 | 540 |
| First software frame (call 1) | 2044 | 2042 | 676 |
| Ten nominal emulated seconds (call 600) | 2044 | 2042 | 676 |

Guest initramfs-backed file accounting dominates the remaining
PSS; do not equate this with actual card-backed library pages or
the residency of the installed frontend. The original fixture
is silent, not an audio validation. This is an aggregate process
snapshot, not exact page touches, initialized table bytes, file
reads, elapsed runtime or physical RG34XX-SP memory. Those remain
separate measurements. No core or launcher production behavior
changed.

#### Additional authored fantasy controls (task 78, ARM64 system guest)

The same independently checked Linux 7.0.11 AArch64 4 KiB guest Image
and ordinary versus memory-observed callback comparison ran Fake-08,
TIC-80 volatile and TIC-80 persistent fixtures. Each completed all
720 calls with exact ordinary/observed normalized callback digest and
reached first software picture and 600 calls. Rootless Debian AArch64
GCC/G++14.2, QEMU system TCG 10.0.13; the installed frontend is absent.

| Fixture | Metadata PSS/RSS KiB | Init PSS/RSS | Loaded PSS/RSS | First picture PSS/RSS | 600 calls PSS/RSS |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fake-08 | 3946/3948 | 4594/4596 | 4594/4596 | 4630/4632 | 4630/4632 |
| TIC-80 volatile | 1634/1636 | 1830/1832 | 3546/3548 | 4430/4432 | 4430/4432 |
| TIC-80 persistent | 1614/1616 | 1810/1812 | 3526/3528 | 4410/4412 | 4410/4412 |

The anonymous PSS sequences were 376/704/704/740/740 KiB; 156/160/1748/2184/2184 KiB;
and 152/156/1744/2180/2180 KiB respectively. The observed TIC-80
persistent counter advanced while the volatile fixture's persistent
word remained zero. All three memory fixtures are silent; separate
active Fake-08 input/audio controls are in RETROARCH_LATENCY.md.
These are whole-process initramfs-backed accounting snapshots, not
initialized table bytes, actual files read, physical memory or
per-frame hardware performance. No production changes or save-state
allowlist decision follow. Needs Mac: repeat on the exact integrated
build, matched foreground route and meaningful non-silent workload.


#### Nestopia baked database lifetime (task 78, analysis and rootless ARM64 QEMU-user)

Exact prepared pin `5deada54077fae87e2873f5ad9ef77e3ab7af5e1`,
including selected core-options and state-continuity patches, and pinned
frontend `libretro.h` SHA-256 `d45613a8f10b57171aae70ff3a2016d2084802a8bbe8c659b84dac958faa3379`.
`libretro/nstdatabase.hpp` contains 995,104 bytes of baked XML (SHA-256
`6b953640ddf4472c1e0f998dd7e24b2c60153ae2a3dcfde4cea292fce8b6def4`).
This is compiled data, not by itself a measure of resident RAM.
`libretro/libretro.cpp:1524–1569` probes `NstDatabase.xml`; on the baked
path it copies the entire blob into a string, copies that into an
allocated `istringstream`, and synchronously calls `database.Load` but
never deletes the stream. `source/core/NstXml.cpp:80–110,301–380`
constructs another 995,108-byte input array and reserves 995,104
wide-character elements before parsing. `NstImageDatabase.cpp:973–997,
1184–1226,1557–1595` constructs decoded records, sorted pointers and a
string pool. The retained database serves the cartridge loader's mapper,
RAM, region, peripheral and battery decisions (`NstCartridge.cpp:58–89`),
so neither the database nor the user's external override should be
removed. A build-time compiled database is a separate architectural
proposal, not selected. The small deterministic 4,096-byte PPU lookup
(`NstPpu.cpp:91–100,1216–1217,1238–1239`) is a much smaller candidate.

**Experimental unselected patch:**
[`nestopia-db-lifetime.patch`](../tools/system/nestopia-db-lifetime.patch)
only gives the baked stream automatic lifetime. It preserves the input
bytes, parser, database enablement and external XML path. Strict scratch
patch dry run passed. Two independent rootless AArch64 GCC/G++14.2
builds with the same Cortex-A53 recipe flags and pinned explicit Git
version produced stripped ELFs of 2,436,216 and 2,436,224 B, control
SHA `4b68d4c98272f990633036e9a7ad52b975c16e581796caf2d131faed2a104709`,
candidate `dbcf6407c2298c90903169ff4107b086178bafb1b2dc7ca1b391e66eff1b3ad8`.
Not the canonical Buildroot SDK files.

On Debian AArch64 glibc 2.41 and QEMU-user 10.0.13, original
`Frame.nes` with a normal joypad pulse reached 720 callbacks, 664
distinct picture digests, 711 audible observations, 81 pressed
observations. Every row (including video/audio digests and input) of
the ordinary control/candidate and both allocator observers matched.
The new optional allocator observer in `core-observe.c` samples
`mallinfo2()` at the existing five ordinary-play stages; no host `/proc`
or process stop. Values are allocator-managed bytes, not RSS/PSS,
rendered-frame timing or the handheld's memory.

| Stage | Live default / candidate B | Mmap default / candidate B | Mmap count default / candidate |
| --- | ---: | ---: | ---: |
| Metadata | 128544 / 128544 | 1716224 / 1716224 | 1 / 1 |
| Initialized | 134224 / 134224 | 1716224 / 1716224 | 1 / 1 |
| Loaded, first picture and call 600 | 2454704 / 2454064 | 2711552 / 1716224 | 2 / 1 |

Approx. 995,328 fewer allocator mmap bytes plus 640 fewer in-use
arena bytes from load through nominal ten emulated seconds. Arena
capacity is unchanged (7,340,032 B). Independent fresh writer/reader
ordinary probes compared with separate scratch allocator observers:
all 240-frame picture/audio digests, counts and genuine 21,616-byte
states were equal in both baked and external branches. The external
branch used a byte-identical copy of the real baked XML as a valid
user override; both arms had exactly the same allocator values there.
All eight write/read pairs accepted; raw state SHA-256
`bf15f697209569d7c1cf74ec0ff55f80bd01dc77f5a83bc902b7def236c8bbe0`.
Ordinary unload/reload also produced 240/240 exact callback rows
(231 distinct pictures and 231 audible observations). The ordinary
session-memory guard rejects reload; no observed second-load heap
claim. No timing was taken with the memory observers.

**Needs-owner-review / no selected build change.** This single authored
cartridge is not broad cartridge-database compatibility. Verify a
representative legitimate matching cartridge and unknown title, a
user-modified valid XML override, region/mapper/controller choices,
input, battery saves, state and repeated normal reopening, and matched
startup/latency and PSS on the canonical build before wiring the patch.
The synchronous read-only stream lifecycle can be corrected without
removing useful database semantics or changing the save format. The
larger temporary-copy and build-time parsing opportunities remain
separate. No hardware claim or default change.


#### WonderSwan tile decoding table (task 78, host and ARM64 QEMU-user)

Selected Beetle WonderSwan pin `2aeb47d3a58bf0360c686f842d9bb5bd201306fe`.
`mednafen/wswan/tcache.c:26,71–96` allocates a 1,048,576-byte zero-backed
array and fills all 65,536 pairs of 2-bitplane bytes, each containing
8 forward and 8 reversed indices. `libretro.c:549–559` calls this before
reset on each game load. `tcache.c:177–192,276–291` use it on cache fills
for both banks; 4bpp decoding is separate. Four mutable 32 KiB tile
caches, flags, invalidation and mode changes are not this lookup table.

**Experimental host:** made one disposable variant with an immutable
build-time table and empty `wsMakeTiles` (no production patch or
recipe change). A host oracle executed the exact original loop and
compared every byte to the generated table: all 1,048,576 matched.
Generator takes bits 7→0 of the two bytes, combines each pair as
`x_bit | (y_bit << 1)` and adds the reverse row. No runtime decoding,
mutable cache, controller, save or renderer paths were otherwise edited.

Both exact prepared ARM64 source roots compiled under Debian GCC/G++14.2,
matching Cortex-A53 flags and explicit pinned revision; not the canonical
SDK. The build-time table moves storage from BSS to read-only file data.

| Output | Default | Static-table experiment | Delta |
| --- | ---: | ---: | ---: |
| Stripped core ELF | 1,173,872 B | 2,222,448 B | +1,048,576 B |
| `.rodata` | 38,760 B | 1,087,336 B | +1,048,576 B |
| `.bss` | 1,274,536 B | 225,960 B | −1,048,576 B |
| `.text` | 122,336 B | 126,192 B | +3,856 B |
| Individual ELF LZ4 (`-9 -T1`) | 161,256 B | 493,159 B | +331,903 B |

Stripped control SHA-256
`056ea9b6f6baae729a615b00a957f84a02994031a7bfd98ed323b4b7475a514c`,
candidate `8e5c847d025ab51eb1ab60272859078e8b83e3a65b1ca125a668eb90c5984030`.
Single-file compression is not a SYSTEM/image-size measurement.
The table avoids the ordinary eager 1 MiB initialization writes; actual
resident-page and cold-card read savings/costs remain unmeasured.

**Ordinary guest-user results:** same QEMU-user 10.0.13 and pinned
frontend header, exact 720 SWANFRAME callbacks (201 distinct pictures,
717 sound-active, 96 pressed observations) and 900 callbacks of
144p Test Suite (35 distinct pictures, silent, 104 pressed observations).
The test sequence waited for the menu, moved down seven times, selected
with A, then moved right. Separate scratch tracing logged only first
ordinary tile path per mode/bank/flip and produced exact callback rows
and trace parity with both uninstrumented arms. SWANFRAME reached
mode 4 (2bpp); 144p reached mode 0 (mono) then mode 6 (4bpp), with both
banks and all four flip combinations observed (bank 1 without flips).
No claim of every mode or all bank/flip permutations. Genuine state
read/write comparisons and remaining ordinary sound gap are in
[the replay notes](RETROARCH_LATENCY.md#ordinary-wonderswan-active-content-task-69).

**Decision: retain default, needs owner review.** Saving an eager RAM
write is not proof of lower launch latency, especially with +332 kB
single-ELF compressed payload and more potential cold-card reads. An
immutable table may demand-page and share, but no PSS or actual page
faults were measured. A compact two-plane expansion table is a distinct
idea that would trade storage/startup for instructions during cache
fills; do not introduce that cost without normal frame-path evidence.
The full immutable table experiment is disposable; preserve only the
source rationale and measurements, no generated initializer/ROM/binary
or selected recipe change. Before reconsidering, compare matched
cold/warm card launches, residency and late pictures on the native
system, including ordinary controls, music, save continuity and the
actual 2bpp/4bpp consumers. No hardware or installed-state claim.


#### Virtual Boy allocator baseline (task 78, ARM64 QEMU-user)

The real selected Beetle VB ran the creator's active Virtualcraft
workload ([ordinary scene and state evidence](RETROARCH_LATENCY.md#ordinary-virtual-boy-gameplay-task-69)).
The normal and separate glibc allocator observer outputs match all 720
rows; local frame capture confirms entry into gameplay. `mallinfo2()`:
metadata live 95,344 B/mmap 0, init 96,352 B/mmap 0; load, first
software frame and call 503 (nominal 10 seconds at 50.27 fps) all live
892,944 B and mmap 5,582,848 B (three mappings), arena capacity 1,048,576 B.
This is target allocator accounting, not PSS/RSS, mapped core static
data or physical timing. It does not locate a removable allocation;
retain behavior and measure actual resident pages on native SYSTEM
before proposing an optimization. No production change.


#### Neo Geo Pocket allocator baseline (task 78, ARM64 QEMU-user)

The actual selected NGP core ran the new geometrical/input/audio
[original diagnostic](RETROARCH_LATENCY.md#original-active-ngp-diagnostic-task-69)
for 720 ordinary active callbacks. Separate glibc allocator observation
matched every ordinary row. Metadata live 95,392 B; initialized 95,584 B;
loaded, first software picture and call 603 (nominal ten seconds at
60.25 fps) all 648,848 B, 1,048,576 B arena capacity, zero allocator
mmap bytes at all five stages. Not PSS/RSS or static mapped bytes, not
proof of savings. No production change or hardware result.

#### Lynx allocator baseline (task 78, ARM64 QEMU-user)

Actual selected Handy with the [original active diagnostic](RETROARCH_LATENCY.md#original-active-lynx-diagnostic-task-69).
The separate glibc allocator observer matches all 720 ordinary active
rows. Metadata live 82,768 B; initialized 83,840 B; loaded 1,170,816 B
and first picture/600 calls 1,170,944 B. From load, allocator mmap
266,240 B (one mapping) and arena capacity 2,097,152 B.
Not PSS/RSS, cold-card reads or device timing; no demonstrated removable
allocation. Needs Mac: matched resident memory on native SYSTEM.

#### PokeMini allocator baseline (task 78, ARM64 QEMU-user)

Actual selected PokeMini with [creator's active graphics workload](RETROARCH_LATENCY.md#ordinary-pokemini-gameplay-task-69-partial).
Separate allocator observer matches 720 ordinary active rows. Metadata
live 8,928 B, initialized 11,520 B, loaded/first software picture/600
calls all 799,632 B, arena 1,048,576 B, zero allocator mmap bytes.
Not PSS/RSS or hardware timing. Active sound still needs measurement.
