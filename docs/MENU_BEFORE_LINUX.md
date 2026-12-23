# Can birdOS have a working menu before Linux?

**State, 2026-12-23: analysis only, nothing here is built.** Our review first, then [Codex's study](#codexs-study).

## Review

**The verdict holds: no menu in `bird-boot`. Its headline comparison doesn't.** It makes Linux with the
[finer split](KERNEL_SPLIT.md#the-finer-split) look faster (325 ms) than a menu in the loader (347 / 398 ms).
The two are counted by different rules: the Linux numbers have light the moment the panel switches its picture on, the loader's wait
120 ms more before the backlight. By one rule for both (all E, usable menu with light, ms after a restart of A):

| | Light as soon as the picture is on | Light 120 ms after that |
| --- | ---: | ---: |
| Linux, current plan with the early panel wake | 520 | 640 |
| **Linux with the finer split** | **325** | **445** |
| Menu in `bird-boot`, original / revised panel | about 227 / 278 | 347 / 398 |
| The loader's menu is sooner than the split by | 98 / 47 | 98 / 47 |

The left column is what our Linux does by its source: `bird-early.sh` switches the backlight on by itself, before the picture comes. Whether that flashes, nobody has filmed.

**Why it is still a no:**

- **Nobody pressed that early.** The quickest first press in 103 starts came 108 ms after the menu was usable. By then Linux's own menu is there with the split.
  Those menus came later than this one would, so a button held from the start is not covered.
- **A game starts no sooner.** With the split in both, about 1251 to 1302 ms against 1229 to 1244, because applications decide it.
- **With the split the loader jumps at about 170 ms, before either panel can show a picture** (223 / 274). So the menu could never be the loader's alone:
  a processor core of its own would have to draw and read buttons while Linux starts around it. That is the hardest part of the whole study, for 50 to 100 ms.

### Do 520 and 325 rest on the same assumptions?

Yes, and on those of [KERNEL_SPLIT](KERNEL_SPLIT.md). 520 is the [loader study's](LOADER_STUDY.md#how-low-it-can-go) 521. 325 is that minus 40 (both size cuts), 35 (late archive)
and 120 (split), the fast end of our 320 to 360. Both have the same 27 + 129 ms from the jump to the menu and light at picture-on. 325 needs all three steps, of which
none has started a handheld from its card. The panel doesn't hold it back: its wake is sent by about 154 ms at the latest, before the jump, and its 120 ms are over by 274.
**Below about 0.27 s on the revised panel and 0.22 on the original the panel itself becomes the limit,** whatever Linux does.

### Why is the revised panel slower?

"Revised" is the other screen Anbernic builds in, not a second version of the design. Its panel file asks for longer waits: 10 ms instead of 1 in reset, 50 instead of 10
after it, and 2 ms more of commands. Together 51 ms (M, read from [the files](../kernel/uboot-fast/panel/panel-files.h)). The two 120 ms waits are the same. It only shows in the loader rows, because
Linux comes later than both panels. A, B and C have the original one.

### The background alone

**Not now.** It is the simpler half, because the display repeats a finished picture without a processor. But it shows a menu nobody can use yet, and:

| Against | Background sooner, original / revised | Usable menu |
| --- | ---: | ---: |
| The current plan, 520 | about 300 / 245 ms | 15 ms later |
| The finer split, 325 | about 100 / 50 ms | 15 ms later |

- The 15 ms are the picture's 349 KB, read before the kernel. By our order a later usable menu is not a fair price for an earlier picture.
- With the split the jump comes before picture-on, so Linux would have to send that command itself, before its drivers run. That is new work the study's background row doesn't count.
- It needs the display taken over without a reset, which is the same hard Linux part as for the full menu.

**When to look again:** if the split fails in the emulator and the film shows that first light still matters. Then the gain is the larger row.

### What was checked

| | Result |
| --- | --- |
| Arithmetic of the timeline and the game table | Right. One start point differs: it begins the panel at 90 ms, our loader table adds up to about 80. That would make its loader rows 10 ms faster and changes no verdict |
| Dependency list | The five groups repeat exactly on the same 66,366 pieces. Three of the packed sizes packed again: within 0.1 to 1 percent. The groups are sorted by name, so they show a scale, not what can go |
| Reset audit | Complete against build 15's device tree: every enabled block with a reset line is in it. The resets it saw run are in the trace, buttons and panel pins match the tree |
| Deadlines, storage and application times | The same as in [APPS_READY_PATH](APPS_READY_PATH.md#deadlines-when-could-a-person-first-need-it) |
| Not checked | Its takeover contract beyond reading, and every light time. Those need a camera |

## Codex's study

The text below is Codex's. Its 347 / 398 against 325 is corrected above.

**No-go for putting the menu in bird-boot. Go with early panel wake and one
Linux launcher.** The screen leaves room for a real gain. The difficulty is
keeping the menu working *while Linux starts*. A loader that stops at the jump
would show controls just as it stops listening. On the revised panel the
conservative backlight deadline is already **after** that jump.

**Earliest picture and input together** on A after restart, assuming a complete
frame and working keys waiting for light, are about **343 / 394 ms** (E,
original / revised, before extra loader bytes). That keeps both panel waits.
Against **520 ms** (E, Panel 2) that leaves **177 / 126 ms** (E), above the
50 ms study threshold on both. Allowing another scan costs about 17 ms (E).
If independent backlight control proves clean at display-on, the opportunity
rises to **297 / 246 ms** (E, rounded conservatively). **First light is
unmeasured.** Neither a kernel marker nor a panel status bit sees a flash.

With the proposed code and art, budget **347 / 398 ms to use the menu**
and **~384 ms to Linux entry** (E, reference kernel). Only the original
might visibly beat the jump with every wait kept. The newer Linux split
targets **~325 ms to the menu** (E, optimistic light). Prove that path first.
A background alone can come earlier, but accepts no input.

## From reset to a clean frame

M = measured, including host file sizes and values read from source. G =
emulated, including the panel bus model. E = estimated, including all derived
times, proposed budgets and attributions. Times below are ms on A's loader
counter from reset unless marked relative. Identifiers, addresses, filenames,
versions and register values denote source facts or proposed contracts, not
timings. This is a study of development inputs through `40c52c5`. No loader,
kernel, card or installed build changed. No new device or guest run.

| Milestone | Original | Revised |
|---|---:|---:|
| Boot ROM done, rails ready | 27.8, ~36 M | same |
| Live RAM training and card, BL31, bird-boot entry | ~85 E | same |
| Selected tree known, begin panel sequence | 90 E | 90 E |
| Release reset after 1 / 10 M | 91 E | 100 E |
| End following 10 / 50 M | 101 E | 150 E |
| Program panel, send sleep-out after ~1.5 / 3.5 G of commands | 102.5 E | 153.5 E |
| Earliest display-on, sleep-out + 120 M | 222.5 E | 273.5 E |
| Backlight through normal panel sequence, on + 120 M | 342.5 E | 393.5 E |
| Allow a complete further scan | ~359 E | ~410 E |
| Reference Linux jump, Linux clock starts | ~365, ~392 E | same |
| Reference menu and display-on with loader wake | ~520 E | ~520 E |

The jump and clock are independent rounded [loader estimates](LOADER_STUDY.md),
including about 27 ms before the clock (M on C, E here). Do not fit the stage
estimates to sub-ms precision. With no extra code the original has only ~22 ms (E) of lit
interaction before the reference jump, the revised misses by ~29 ms (E).
With the archive crossing the jump, Linux could start at ~330 ms (E), before
either conservative light time. Waiting to jump until the screen is ready
would delay every game. A full power-on added 18 ms **to stage two** (M,
one start). Beyond that is unknown. Time holding the power key is separate.

The [two files](../kernel/uboot-fast/panel/panel-files.h) both give 720 by
480 active, totals 813 by 533 at 26 MHz (M), or 16.67 ms per refresh (E).
The panel timings are floors with continuous servicing, no retry, stable clocks and RGB
already running. The [state machine](../kernel/uboot-fast/panel/bird-panel.c)
can ask for power mode after 5 ms (M protocol delay). Awake does not certify a
clean image. [Linux](../tools/system/h700-panel-early.patch) credits time
since wake. Its panel backlight path waits again after display-on.
[bird-early.sh](../kernel/rocknix/stock-root/bird-early.sh) separately writes
250 of 2499 and unblanks once init runs (M source). The actual order and light
need filming. Keep the full waits in the loader budget and hold the comparison
at the requested optimistic 520 even if Linux light also turns out later.

Moving reset to the rails at ~36 (E start) would put display-on at ~169 / 220
and full waits at ~289 / 340 (E). That needs valid panel selection, power
settling, pins and command service **before** today's tree selection, even
during live training. No guessing a panel, probing every boot or caching RAM
timing. Exclude this from the decision. Today, for context only, Linux's
clock begins near 490, menu marker near 628, display-on near 750 (E).
Relative menu 127–129 and on 260–263 (M, A, five starts) are different marks.
[Panel 2](BOOT_STAGES.md#panel-1-and-2-the-panel-wakes-early) is written,
emulated and off. It hands over an awake panel, with no scanout to preserve.

## Existing approaches and what they leave open

* [U-Boot Expo](https://docs.u-boot.org/en/v2026.01/develop/expo.html)
  separates presentation and input events. That works for choosing what to
  boot. Here navigation must continue after the choice of kernel is final.
* [Rockchip's Linux logo takeover](https://github.com/rockchip-linux/kernel/blob/develop-6.1/drivers/gpu/drm/rockchip/rockchip_drm_logo.c)
  reconstructs display state and manages the loader's memory. This is the
  useful precedent for H700. [Linux aperture ownership](https://docs.kernel.org/driver-api/aperture.html)
  settles who may drive the framebuffer. It gives no promise that the
  incoming driver keeps the clock or avoids a modeset.
* [PaperPlane on this device](PAPERPLANE_BOOT.md) and [our wake experiment](../kernel/uboot-fast/panel/README.md)
  show why to separate panel work from menu work. Neither proves continuous
  interaction across kernel entry. The [arm64 boot protocol](https://docs.kernel.org/arch/arm64/booting.html)
  expects masked exceptions, quiescent DMA and secondary CPUs under the
  specified boot protocol. An autonomous display, a live reader of GPIO and
  an outstanding card transfer each need an explicit agreement with Linux.

## Same clock, same game

Count the first recognisable picture, first visible selection with continuing
input, then the game's first picture. An inert background gets credit only
in the first column. All entries are **E**, ms, rounded. The table keeps
the archive fallback intact. It includes the program and art reads below. It assumes no extra contention or handover stall.

| Design | Picture | Usable | Game picture, fast four presses | Risk and work |
|---|---:|---:|---:|---|
| Today's plan, Panel 2 | 520 | 520 | 1424 | Lowest. Verify wake, takeover and actual light |
| Linux, earlier whole-module scenario | 415 | 415 | 1319 | Medium to high. Shrink serial read, defer registrations safely, move archive, preserve rescue and driver order |
| Linux built around the menu, finer split | 325 | 325 | 1229–1244 | High. Fault handling, patching, clock and card barriers, no live firmware UI |
| Panel 3, background only | 343 / 394 | 535 | 1439 | High. Add scanout and native DRM adoption, no input crossing |
| Working menu in bird-boot | 347 / 398 | 347 / 398 | 1311–1391 | Highest. Panel 3 plus shared UI, concurrent execution, key transfer and recovery |

The current [finer split](KERNEL_SPLIT.md#the-finer-split) supersedes the
[~415 scenario](LOADER_STUDY.md#how-low-it-can-go). Keep that earlier
sensitivity row because the finer split is unproved. It used both size cuts,
archive overlap and the first module set. For the new target use
`520 − 40 − 35 − 120 = 325` (E), within the study's 320–360 range (E).
This requires an ~88 ms early kernel read, a contiguous ~164 ms archive
and late-code transfer, verified late patching and a change to when the
card driver and unused clocks can proceed (E). Do not add the paused
module or filesystem savings again. The Linux rows follow the requested
Panel 2 light assumption, with a matching lamp sensitivity below.
Keep the interrupt handlers, error paths, watchdog, panic, crash log, module fixups and all 23 fixed
device numbers (M contract). No early dummy framebuffer or input device
that shifts the numbering.

The common [deadlines](APPS_READY_PATH.md#deadlines-when-could-a-person-first-need-it) matter more than the
difference between loader and Linux. Of 256 older starts,
103 had a press and 31 a game choice within 10 s (M, mostly tests). Fastest
motion was 108 ms, fastest game 404 ms, tenth percentile 889 ms, median
2047 ms after usable (M). With the proposed full menu even the fastest
observed movement would fall **inside Linux startup**. These logs do not
bound someone already holding a key.

* Model first game picture as `max(usable + choice time, valid list, storage,
  apps, supervisor adoption, required audio/seat readiness) + launch to picture`.
  Use the same cached, valid game, 404 ms choice and illustrative 500 ms
  launch (E from the deadlines study) in each row. No charge for a cold
  prefetch miss or a later sound socket in this example. Sound itself is
  a separate mark. No game was timed here.
* Reference storage ~290, apps ~400–480 after Linux's clock (E), hence
  ~682 and ~792–872 from reset (E). Apply shifts of 0, −105, −128, +15 and +19 ms
  (E, table order) to these gates. The finer split gives back
  ~67 ms (E) waiting for TF1, hence −128 for storage/apps even though
  the menu moves by −195. Reference choice 924, smaller Linux 819 or 729,
  full menu 751 / 802 (E). Both firmware choices wait for apps at 811–891
  (E). Thus even this quick player might gain only 33–113 ms (E) over
  Panel 2 and could lose to the smaller Linux. Immediate valid queued intent
  gives game pictures at 1292–1372, 1187–1267, 1164–1244, 1307–1387 and 1311–1391 (E)
  respectively. A on Home normally navigates.
* Give bird-boot the **same** ~415 ms Linux (E) and the full menu still arrives
  at ~347 / 398, but apps at ~706–786 and the game at ~1251–1286 / 1302
  (E). Advantage over Linux alone shrinks to ~68 / 17 ms of menu and at
  most ~68 / 17 ms of game (E). Even the original then lights after entry.
  Moving the archive already hides its read, so taking art out of that late
  read cannot refund an earlier art read.
* With the ~325 ms Linux (E) the jump is already near 170 ms (E), while
  the revised panel is still waking. Panel 2 can still turn it on by 325.
  Adding the full firmware menu with the same split gives apps ~683–763
  and game ~1251–1263 / 1302 (E), even assuming no dispute over the
  unpacking core. If **both** need the post-on wait, Linux light could
  instead be ~445 (E, on at 325), giving firmware ~98 / 47 ms (E).
  If both can light at on, firmware might reach ~227 / 278 (E) and gain
  the same ~98 / 47. Film both paths before counting this difference.
* A fast Recent choice (~250 ms E) needs a real list first. Later adoption,
  a missing file, a busy card, codec power-up (~270 ms E) or device replay
  can dominate. The older A sample had apps at 715 ms after Linux's clock
  (M, eight starts), with no guarantee the supervisor had adopted the menu.
  Recheck current service dependencies and time the first game frame.

## Where the work goes

Sort by first consumer. A physical operation in the first group can require
thousands of lines of generic Linux machinery in the third. A later product
feature may still have to register early. This distinction rules out sizing a
bootloader by summing the Linux functions that touched the screen.

| Group | Needed for | Before the first working selection | What can wait |
|---|---|---|---|
| 1. Hardware | Power, DRAM, counters, card, display, human input and safety | Live training on both RAM types, BL31, TF1 read, clocks, reset and supplies, panel program, DE and timing, PWM, GPIO, power and lid, watchdog and error return | Linux representation of those resources |
| 2. Interactive menu | A person's first move | Verified matching theme, pixels, glyphs, menu tree, embedded list, focus and trail, input state, pending choice and cancellation | Disk persistence and content launch |
| 3. Linux assumptions | Running this launcher as a process | Today arm64 entry, MMU, per-CPU areas, alternatives, exception and jump tables, interrupt and fault paths, scheduler, page allocator, RCU, initcalls and callbacks, driver model, VFS, ELF, syscalls, initramfs and evdev | The loader needs none of those Linux interfaces. Linux still needs its full safe closure on entry |
| 4. birdOS choices | This build and its recovery contract | Today the archive packaging, fixed probes and names, built-in GPU, sound, network, USB, FAT, crash and card-mode support, PID 1 and handoff conventions | Their use by a bare renderer. Keep rescue sampling, failure handling and registration order independent of menu success |
| 5. Later | Mounts, persistent views and applications | No direct consumer in a pure menu | ext4 and journal before data image, SquashFS before SYSTEM, overlayfs before writable views, then real catalogue, audio, apps and replay. Failure means storage or apps unavailable, with recovery still reachable |

### Ranked cost of groups 3 and 4

I joined every [split inventory](../tools/kernel-split/README.md)
interval to one primary group. The **semantic** split above is the design.
The **binary** split below estimates the scale of the corresponding Linux
implementations. In descending serial read cost, Linux infrastructure and
unresolved space dominate (~167 ms), then birdOS feature choices in the
kernel (~47 ms), then birdOS's archive (~35 ms, of which the art alone
costs ~15 ms in zstd). All are E. Within the kernel, names and exports
alone account for ~24 ms in the split proxy, and Dot's feature set ~21 ms
after that and branch conversion (E). Those are overlapping views.

| Primary group (E attribution) | Text / data / zero-fill intervals (M) | Touched (G) | Packed B displaced (M proxy) | Read ms (E) |
|---|---:|---:|---:|---:|
| 3. Linux and unassigned | 26,408 / 23,004 / 1,762 | 13,712 | 3,967,845 | 166.72 |
| 4. Built-in feature policy | 7,754 / 920 / 107 | 1,090 | 1,123,280 | 47.20 |
| 5. Later filesystem text | 1,238 / 0 / 0 | 0 | 261,261 | 10.98 |
| 1. Board support | 2,364 / 855 / 35 | 1,298 | 234,992 | 9.87 |
| 2. Display and input interfaces | 1,734 / 170 / 15 | 539 | 194,866 | 8.19 |

The ignored Mac table `kernel/work/menu-before-linux/inventory.tsv` retains
all 66,366 intervals (M), names, hits, predecessor and mask, adding `group`.
Reproduce the classification on `kernel-rng` Image SHA-256
`c011443be440194bd101b752277eed0d0284ddbf5bfed2bcbbc7e5517ff40e97`.
Use the split study's TSV. Test masks first, then anchored prefixes of any
alias, ignoring leading underscores, first match wins. Exact rules below.

<details>
<summary>Reproduce the five bins from each inventory row r (Python, import re)</summary>

```python
rules=[
 (5,'(ext4|squash|overlay)'),
 (4,'(panfrost|mali|sun.*(hdmi|codec|i2s|audio|spdif|cec|ths)|hdmi|dw_hdmi|snd|regmap_irq|axp.*(battery|charger)|rfkill|bluetooth|bt_|cfg80211|wlan|usb|musb|gadget|udc|hid|net|ip[46]?_|ipv[46]|inet|tcp|udp|sock|qrtr|eth|loop_|fat|vfat|exfat|nls|pstore|ramoops|bird)'),
 (2,'(drm|fb|evdev|input|gpio_keys|joydev|gamepad|backlight|pwm_backlight|panel_mipi|axp.*pek|keycode)'),
 (1,'(gic|arch_timer|arm_arch_timer|psci|sun[0-9xi]|ccu|spi_gpio|pwm|pinctrl|pinmux|gpio|gpiod|clk|regulator|axp|i2c|mv64|mmc|sdio|dw8250|watchdog|wdt|dmaengine)')]
def group(r):
 if re.search(rules[0][1],r['mask']):return 5
 if 'dot' in r['mask']:return 4
 for n,s in rules[1:]:
  if re.search(r'(^|\|)_*'+s,r['names']):return n
 return 3
```

</details>

For each group independently, zero its non-BSS half-open hex offset ranges
in **a temporary copy** clipped to Image length. Repack the file with
`zstd -19 -T1 --check` and subtract from 5,946,283 B (M baseline, named,
unfiltered). Divide by 23,800 B/ms (M card speed). This measures compression
sensitivity. No relink, no executable cut and no summing deltas. Unknown
pools, aliases, generic helpers, other boards and padding inflate or blur
groups, especially 3. A DRM helper may concern HDMI, a shared table may
belong to multiple drivers, and the filesystem masks cover text only.
No matching vmlinux survives to establish exact object ownership.

Six starts with both panels and blank TF1 touched 16,639 intervals (G),
including reads and writes up to the launcher's first-frame marker. Even
the later filesystem code has registration dependencies. No absence proves
safe deferral. Keep all unresolved edges early for Linux. CPU time is a
different budget. From jump to marker ~155 ms (E) includes the pre-clock
27 and a further 127–129 (M on different units). Probes, unpack, panel waits
and rendering overlap. There is no measured exclusive CPU split between
groups 3 and 4. Moving the menu can hide this interval from the eye only.

## The smallest version worth comparing

### Panel 3, background alone

Start with [the existing proposal](BOOT_STAGES.md#panel-3-the-loader-shows-the-menus-background).
After validating the release selection, tree, panel and expected asset ID,
service the wake steps during the asset read as well as the kernel read.
Today's [boot.c](../kernel/bird-boot/boot.c) pumps the panel from kernel
transfer work. Starting it only after reading art would shift every deadline
by the art read. Schedule the asset before the long kernel transfer on the
same TF1. Validate length, identity and digest before use. The signed selector
would have to bind this asset to the chosen archive and handoff version,
or the exact native digest must already be pinned by trusted code. Neither
a filename nor an unverified tree property can establish that binding. Keep decoding
and ~8 ms setup (E) inside existing waits without starving the card.

Generate the same fixed regions into a complete XRGB buffer, including
clears. Use DE33, a single opaque RGB plane, the correct mixer route,
TCON-TOP and LCD0, then display-on and PWM. Keep the image free of controls.
Linux adopts it and draws the overlay only when keys work. The
[existing reuse contract](../ACTIVE_PATH.md) needs verified layout and
asset identity. It does not import a live selection. Leave a native fallback
in the archive until both mixed-version directions and a bad asset work.
No trusted asset means normal Linux presentation with the lamp off until
ready. Never run a theme's program in firmware.

### Working version

* **Share one source.** Factor the pure part of
  [bird-launcher.c](../launcher/bird-launcher.c) into the same freestanding
  renderer and state transitions for both callers. Use the same
  [tree](../launcher/bird-menu-tree.h), generated menu and catalogue,
  fonts, fixed regions, clipping, colours, startup overlay, row redraw,
  wrapping, paging, A, B, Menu and repeat rules. Keep file descriptors,
  event waits, persistence, scripts and dispatch in Linux. Only input, time,
  frame publication and intent sinks differ. Require identical frame hashes
  and state for the same events. Never present a sample list or another UI.
* **Begin where the real early process begins.** `prepare_startup_resume`
  starts fresh on a new /run. Use the selected Home tiles, roots and paths
  available to that build, its embedded catalogue and any matching
  authenticated snapshot already provided at boot. No extra mount or ROM
  scan. No invented Recent, favorites, battery value or writable settings.
  Keep unavailable actions under the same pre-storage rules. If the
  [selected frontend](FRONTENDS.md), required Home state, or list cannot
  be represented exactly, leave it to Linux from the start.
* **Save in RAM.** Store selected release, frontend and catalogue identity,
  whole page trail, scroll and focus, stable item key, button/debounce and
  repeat state, frame generation, one pending intent and its sequence.
  No raw pointers, stale row indexes as identities, shell text or card
  writes. Linux validates and imports once before its fresh-start redraw,
  then owns its existing `save_ui_resume` path across processes. A change of
  list requires finding the same item or cancelling visibly. No replay of
  a launch after restart.
* **Buttons.** Use the tree's active-low PA6/PE0/PA8/PA9 directions, PA0
  A (BTN_EAST), PA1 B (BTN_SOUTH), PA3/PA2, PA5/PA4, PE3 Menu, PE8/PE9,
  PA10/PA12 shoulders, PA11/PA7 triggers, PE1/PE2 volume and PE7 lid
  (M wiring). Preserve chords and system keys. Digital navigation needs
  no analog scan. Leave PI1/PI2 mux, GPADC sticks and PWM rumble to the
  normal driver. No claim of stick or accessory readiness in firmware.

### Size and memory

Host measurements on the [split study's build 16 archive](KERNEL_SPLIT.md#which-kernel-and-which-evidence)
are anchors, not sizes of an implemented loader. Both gzip members were
decoded and their newc records read. The native base matched BIRD byte for
byte. Independent zstd level 19 with known lengths gives the following.

| Item | Bytes | Card ms (E) |
|---|---:|---:|
| Existing archive incl. fallback, gzip (M) | 832,603 | 34.98 |
| Fixed art 852,848 B raw (M) | 348,715 packed M | 14.65 |
| Existing early launcher 79,136 B raw (M), comparison only | 39,106 packed M | 1.64 |
| Panel 3 extra code and art (E) | 8,192 raw + 348,715 | 15.00 |
| Full extra program and art (E) | 81,920 shared code and tables + 8,192 display + 8,192 keys and handoff + 348,715 | 18.78 |

Budget raw code in the second stage so no extra unpacker is needed. It moves
panel start by ~0.34 / 4.13 ms (E). The full launcher file is a scale check,
not a firmware executable. Actual linked size, first-stage load limits,
theme data, fragmented reads and CPU headroom are unknown. If the exact art
can eventually leave the archive, repack that union. Its raw duplicate
cannot be subtracted from a gzip file. A missing inherited frame still needs
a verified source for a complete redraw.

One framebuffer page is 1,382,400 B (M, stride 2,880). Panel 3 needs one page and
scratch until adoption. Budget two for interaction, the immutable 852,848 B
base, 98,304 B program, 64 KiB state and event ring, 64 KiB stacks, plus
348,715 B staging, about 4.20 MB (E) before alignment and decoder workspace.
Reuse the existing decoder serially or budget another workspace explicitly.
Test an 8 MiB reservation (E), for example `[0x54000000,0x54800000)`, only
after validating it on both memory types against the live tree, DMA limits,
CMA, BL31, [boot.h](../kernel/bird-boot/boot.h), recovery relocation and
ramoops at `0x58000000`. Reserve before Linux allocates, exclude ordinary
aliases, map only the checked ranges with consistent attributes, keep pixels
and state non-executable. No surviving pointer into loader scratch. Clean
to the point of coherency, order writes and invalidate on ownership change.
Reclaim only after all scanout, CPU and fallback users have released it.

## Ownership through the jump

The full design would need a deliberately supported exception to the current
boot protocol. Do **not** silently leave a core running on an ordinary Linux
boot. The following is a proposed contract, not a property of PSCI or of the
existing binaries.

| Phase | Display and buttons | Card | CPUs, interrupts and RAM |
|---|---|---|---|
| Reset through BL31 | Lamp off. Keep reset and pin defaults until selection | First stage trains RAM every time, selects card and reads next stage | Existing firmware, secondaries parked, preserve crash area |
| Qualified bird-boot | Select by tree, check kernel type, release and explicit handoff version before touching panel. Start wake. Full version gives a reserved worker sole control of scanout, backlight and polled keys | Boot CPU alone reads art, kernel and archive in order | Mask exceptions as today. No firmware GIC client. Publish reserved ranges and checked state before entry |
| Jump and early Linux | Worker keeps drawing and sampling. For Panel 3 only, hardware repeats the complete frame, no worker and no interactive overlay | Finish before jump by default. Optional continuing transfer has exactly one completion owner in Linux | Boot CPU enters at EL2 with DAIF masked. Linux owns GIC, timers and other CPUs. Keep worker, its code, stack, clock, pins and live buffers out of Linux reuse |
| Native adoption | Driver acquires existing state without a modeset. Launcher attaches as shadow reader, imports state then acknowledges the boundary | MMC takes control only after the barrier below | Transfer producers by sequence. Worker stops touching registers and parks via agreed firmware path. Linux can then acquire its CPU. Release old buffers after scanout fence |
| Normal operation | Native DRM/fbdev, PWM, evdev and power services own hardware. Same early launcher survives root switch | Linux alone, rescue decision before data use | Normal Linux IRQ and memory rules, no permanent worker, retained mode or extra periodic wakeup |

**The hard interval.** A second A53 would have to run a bounded, allocation-free
copy of the shared core in the reservation while the boot CPU loads Linux.
BL31, PSCI and Linux SMP must explicitly exclude it from ordinary bring-up,
global cache changes and stop operations, then agree on shutdown and release.
Use the physical counter for deadlines. Prove coherency across MMU transitions,
exception handling, watchdog coverage, CPU availability for page setup and
late unpack, including on the fixed CPU mask. No CPU hotplug experiment is
assumed. A pause until `/init`, or a key bitmap sampled on either side, loses
a whole tap. This alone blocks shipping. For Panel 3 if the jump precedes
lamp time, Linux must inherit the remaining timed steps or leave it dark.
A sleeping display engine cannot issue a later SPI command by itself.

**Picture boundary.** Pass a versioned, length-checked record bound to this
boot and release. Include panel file identity, reset, wake, on and lamp
timestamps in counter ticks, status, mode and polarities, parent PLLs and
divisors, routing, pin and regulator state, PWM period/duty, stride, format,
buffer bounds, visible generation and digest of immutable assets. PI8/9/10
are three-wire GPIO panel control, PI14 reset and PI15 supply (M). Pixels
take parallel RGB, despite the DSI connector name. Preserve PWM0 at 40,000 ns
(M DT period) and the separate PWM2 rumble channel. Keep clocks and rails
referenced through deferred probe and unused-clock cleanup.

Import actual primary plane, CRTC and connector state into native DRM,
including the active address or equivalent identity mapping before enabling
IOMMU translation. No fbcon clear, blank, second reset, duplicate on, pin
glitch or automatic PWM zero on bind. Keep the old page live. Validate
readback and render the exact current state into the other page. At vertical
blank switch only the base address, wait for latch and a completed scan
before reuse. Suppress stale startup clears and brightness writes, including
the shell's unblank if the lid is shut. A changed selection invalidates the
prepared page. Repeat with the new generation. A mismatch before activation
uses normal Linux setup. A mismatch after activation is a failed handover,
requiring a controlled recovery, never a successful seamless result.

**Button boundary.** Poll digital inputs from the worker with a proposed
maximum 1 ms gap (E), including during rendering. Apply the same first-edge
and 5 ms settle/rearm semantics (M source) as
[h700-gamepad.c](../tools/system/h700-gamepad.c). Record ordered, timestamped
edges, held state, debounce deadlines, repeats, last applied event and last
visible generation with release/acquire ordering. Linux attaches its reader
before any cutover. While the worker still owns GPIO, the native driver
prepares masked handlers and starts consuming the ring. Transfer events to
the launcher at an agreed sequence N. Finish and publish through N, queue
later edges, import focus and held state, acknowledge, then deliver only
events after N. Keep physical sampling going throughout. Give the native
driver the sampling role separately with a final line sample, latched
pending edges, IRQ enable and immediate resample under a single writer.
Seed evdev held state without replaying presses. Sequence receipts must
survive reconnect, cancellation and adoption.

[H616 GPIO reads can change the mux](INPUT_LATENCY.md#buttons). Overlap
readers of the queue, never competing pin configurations. Prove a capture
mechanism through the mux switch or keep the design blocked. Samples alone
cannot recover down-up between reads. Test an edge at every transition,
bounce, repeats and simultaneous directions. Overflow or lost sequence
invalidates pending dispatch and requires visible resynchronisation. It
fails the no-lost-input requirement even if nothing launches by accident.

**Card boundary.** Neither UI touches TF1. Background and selector reads
finish before the kernel stream. In the optional
[late archive contract](../tools/system/late-archive.patch), leave one
accepted contiguous DMA operation into reserved RAM, with descriptors and
bounded lengths. Protect the pins, supply, DMA mapping and controller clock
until completion. Gate every reset, suspend and host reinitialization, as
well as the first consumer, on command, card, DMA, descriptor and last-word
checks, cache invalidation and content verification. A last-word sentinel
alone cannot detect corruption. A single completion owner publishes success or failure
to all others. Keep the ~97 ms window (~2 MB with margin including ~0.83 MB
archive, E) unless explicitly changing the probe and clock barriers for the
finer split. A verified archive prefix must be independently usable if more
code follows. Never make archive unpack wait for the entire longer stream.
Bad or missing bytes trigger bounded restart into U-Boot before mounting.

## Which Linux drivers can disturb the handoff today?

Scope is the retained H700 kernel, through the usable marker, plus enabled
reset consumers and later probes sharing those resources. I checked the
decompiled `dtb.img`, both raw panel trees, config, the split graph's direct
calls and observed transitions, Linux 7.0.11 sources and H700 vendor patches.
The raw trees enable HDMI, the selected image disables it. **G means a call
was seen**, not that a particular pin changed on hardware. **M source**
means the path exists. Deassert, assert, reset pulse, software state reset
and destructive register writes are different operations.

| Owner or driver | Reset or destructive operation | Required action |
|---|---|---|
| `sun4i_tcon_bind` | G reset pulse through CCU. M source resets LCD timing controller before initialization, also TV path when selected | Adopt running LCD0. No pulse, timing clear or divider change |
| `mv64xxx_i2c_runtime_resume` | G pulse and `mv64xxx_i2c_hw_init` software reset on R-I²C | Finish PMIC traffic first. This resets the bus controller, not the AXP717 |
| `sunxi_mmc_enable`, `sunxi_mmc_reset_host`, `sunxi_mmc_disable` | G pulse, internal host reset on enable/init and suspend/disable, assertion on disable. M source controller, FIFO, DMA and card-reset paths for MMC0/1/2 | Barrier before **any** TF1 access. Separate SDIO reset and Wi-Fi `mmc-pwrseq-simple` PG18 from TF1 |
| `panel-mipi-dpi-spi`, `spi-gpio`, fixed supply | M source normal prepare pulses PI14. [Early patch](../tools/system/h700-panel-early.patch) can acquire reset deasserted and skip first wake | Extend awake-only mark to on, lit and ownership states. Preserve pins across probe, failed bind and retry |
| `sunxi_de2_clk`, `sun8i_mixer` (both DE33 mixers), `sun8i_tcon_top`, `sun50i_planes` | G deasserts for clock block, mixer and top. M vendor patches 0002/0003 rewrite plane muxes, black blend defaults, port selection 0x20 and gate/source zero | Preserve route and layers across all component binds. Skip destructive defaults and error unwind on live resources |
| `sun4i_drv`, CRTC, DRM clients and fbdev | G DRM state reset. M initial modeset, new buffer or console clear can lose the image without a reset pin | Reconstruct state before client setup, atomic plane-only transition |
| H616 main and R CCU, pinctrl, regulators, `sun50i_iommu` | M source PLL output divider writes, gating, mux and translation changes. IOMMU attach/deassert or identity/assert can change DMA reachability | Keep live resources pinned, prove address continuity before switching |
| `sun20i_pwm`, `pwm-backlight`, gamepad rumble | G PWM deassert. M probe, blanking or shared channel reprogramming can extinguish light | Read and retain running settings. Protect the common clock |
| `sun8i_dw_hdmi`, `sun8i_hdmi_phy`, DW-HDMI, TV TCON | G HDMI deasserts on raw trees. M PHY reset and shared display changes on enable | Keep external path separate. Test cable present and hotplug at bind |
| Panfrost | G GPU soft reset, device deassert and runtime suspend assertion | No Mali dependency for menu. Verify shared clocks and mappings |
| `sun6i_dma`, `dw8250` UART0/1, `sun20i_gpadc`, `sun8i_ths`, `sun8i_ce`, `sun4i_codec` | G deassert calls including managed acquisition. M error, remove or PM paths may assert again. DT also declares AHUB DAM, no matching early reset witness | Normal starts outside ownership. MMC uses its own DMA. No stick or codec register sharing |
| `sunxi_musb`, `sun4i_usb_phy`, platform EHCI/OHCI | G MUSB and PHY deassert. M controller/PHY initialization, release and host resets. EHCI/OHCI are modules | Retain USB access independently of launcher and data mount |

The three observed direct pulse callers are TCON, I²C and MMC (G).
The two observed direct assertion callers outside the pulse helper are
Panfrost and MMC (G). Recheck with the split tool's `in` query for
`^reset_control_(reset|assert|deassert)$`, plus `__devm_reset_control_get`,
`ccu_reset_*`, host and GPU soft resets. GIC, PMU, timers, debug registers,
GPIO IRQ setup, AXP interrupt masks and watchdog takeover also replace
firmware state. Treat them as Linux-owned. This census cannot certify every
inlined MMIO write, module, error unwind or asynchronous reset on a real
board. A bus trace through the first native flip remains necessary.

## Try to break it

* **A immediately, or during the last flip.** Sample from arming, including
  a held A at the first usable frame. Apply once, suppress repeat until
  release, and give rescue and blanking priority. Accept no earlier blind
  launch. Navigate immediately. For a valid game show one cancellable
  pending choice. Drain input, including B or replacement, before each
  dispatch check. Require verified release, same item, storage, supervisor
  adoption, app readiness and required services. Only Linux dispatches,
  once. A lost acknowledgement cannot authorize another launch.
* **L2+R2 held from power-on.** Suppress normal UI and discard pending
  launch. The loader's observation only reserves this path. Linux must
  still see the held keys through [bird-card-keys](../launcher/bird-card-keys.c)
  and honor the on-card request through the
  [card-mode check](../kernel/rocknix/stock-root/bird-card-mode.sh).
  Preserve the FAT gate and live recheck before export, ahead of grow,
  release hook and data mount. Never mount an exported partition. Show
  the normal card-mode indication. If released too early, use Linux's
  actual decision. USB recovery stays independent of menu or storage
  success. Firmware alone cannot serve Linux's USB gadget.
* **Held power.** Keep a start hold disarmed until release. Never defeat
  the [PMIC forced cut-off](POWER_KEY.md). A fresh press blanks immediately,
  blocks launches and transfers its timestamp and release to
  [fixed controls](../kernel/rocknix/stock-root/bird-fixed-controls.c).
  Preserve the 1 s software hold (M source) for orderly power-off as soon as
  safe, with no second timer on takeover. This requires exclusive AXP717
  access before R-I²C changes hands and a reliable way to read and hand
  over latched edges to `axp20x-pek`. No competing status clears or firmware
  writes during Linux ownership. If unproved, even a perfect D-pad is
  insufficient. Do not power down mid-write or add a firmware sleep path.
* **Closed lid, including before the first frame.** Keep or turn PWM off,
  inhibit dispatch, preserve focus, cancel pending launch, and transfer
  the current switch state even without an edge. Continue safe boot in
  darkness. Reopen only on a valid frame if no other blank reason is set.
  Linux controls own subsequent standby, resume and shutdown. Check a
  close/open spanning the handoff and a simultaneous power hold.
* **Linux never arrives.** The UI is advisory while the kernel reads.
  On failure stop accepting input, cancel intent, use a fixed failure
  indication if the display is trusted, otherwise use the existing LED.
  Quiesce scanout, worker and card before any direct U-Boot fallback.
  Unknown format or failed kernel verification goes to U-Boot. A stuck
  transfer, failed late verification or post-jump timeout needs reset with
  the unfinished count intact. Keep a complete U-Boot-readable kernel
  and archive, never depend on the split or UI to recover.
  [bird-boot](../kernel/bird-boot/README.md#when-u-boot-starts-instead)
  has a 16 s watchdog (M configuration), and the late read has a 3 s
  limit (M source). Require `bird.unfinished=1` support. Never feed or
  clear it just because the menu runs. Today a hang after Linux takes
  the watchdog can escape automatic restart. Close that gap to verified
  adoption or explicit recovery. A dead Linux cannot promise rescue USB.
  Preserve the [crash record](CRASH_LOG.md), including the previous boot's
  RAM window. Ramoops loads later and cannot promise a log of early failure.
* **Linux arrives, user space fails.** On invalid state stop the worker
  safely, drop intent, rebuild from the verified early asset and recover
  through the normal launcher or failure screen. On a missing card, damaged
  release or failed storage gate, show the existing error and rescue path.
  Never leave a responsive-looking list accepting games forever. USB,
  watchdog and diagnostics cannot wait on a menu acknowledgement.

## What would change the decision

1. Measure Panel 2 first. Film both panels on restart and cold power-on,
   aligned to counter, reset, sleep-out, display-on, PWM and the first
   input-driven changed pixel. Look for white, black, a partly updated
   frame, brightness changes and a second reset. Keep both RAM types and
   a U-Boot start in the matrix.
2. Establish the Linux-only floor with actual packed files, late-read
   completion, storage, adoption, first picture of the same game and sound.
   Stress the earliest valid choice. A live firmware worker can contend
   for the same CPU and memory as the late unpacker.
3. Only revisit **background alone** if earlier light still matters and
   repeated native takeover preserves every scan and adds no menu or
   first-game time. With the duplicate retained it adds ~15 ms (E).
   It does nothing for input.
4. Reconsider a full menu only with a demonstrated gap worth the work,
   a supported CPU and IRQ handoff, bounded key capture and visual parity
   under continuous input. Include slow or corrupt reads, interrupted
   startup at every owner change, both mixed-version directions, themes,
   cable and lid changes, power, held rescue, numbering, menu failure and
   restart into U-Boot. None of that is established by a trace to the first
   frame. No loader work without dani's typed OK.
