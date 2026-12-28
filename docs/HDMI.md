# HDMI out

State: **experiment, off** (`tv_out=0` in [kernel.sh](../tools/system/kernel.sh)). It has
run in an emulated handheld with a pretend TV, never on a handheld and never on a real TV.
It stays off until the [checks below](#on-a-handheld) pass. Tasks that belong to turning it
on are in [their own list](#turning-it-on).

Plugging in a cable moves the picture and the sound of whatever runs to the TV. Unplugging
brings both back. The menu, a game or a film goes on through both and isn't told.

## The TV takes over the panel's pipeline

The chip has one drawing engine for the panel (mixer 0) and two timing controllers, one for
the panel and one for a TV. Everything on birdOS draws into that one engine: the menu, the
kiosk, RetroArch. A second screen beside it would have to be taught to each of them, which is
where the earlier design stopped: its TV showed the menu's last page while a game ran.

So nothing that draws changes. The module [bird-tv](../tools/system/h700-tv.patch) wires the
same engine to the TV's controller instead:

| Step on plugging in | Why |
| --- | --- |
| Wait 150 ms for the plug to settle, read what the TV says about itself | Contacts bounce |
| Start the TV's controller and encoder at 720x480, 60 Hz, 27 MHz (CEA mode 2, or 3 with `wide=1`) | It is the panel's own size, a standard mode on every 60 Hz TV, and the slowest clock HDMI has. The TV scales it |
| Point engine 0 at that controller, and take the blanks from it | The program that draws now runs at the TV's pace |
| Panel light off | The panel's controller goes on running, so coming back needs no panel start |
| Sound card, if the TV has speakers | See [Sound](#sound) |

Unplugging does the same steps backward. While a TV is attached, and only then, it is looked
at every two seconds: some TVs drop only one of the two plug signals, a TV in standby may
answer only after it wakes, and a mode set by a program must not take the picture away.

The module brings its own small device tree addition, so there is **one display tree**, the
ordinary panel tree, and it doesn't change by a byte. It needs that tree's `__symbols__`
([small_tree.py](../tools/system/small_tree.py) with `SMALL_TREE=1` would remove them).

## Without a cable

| | Cost |
| --- | --- |
| Builds with `tv_out=0` | None. The patch isn't applied and no module is built |
| Before the menu | None. Nothing loads the module before the replay of device events, after applications are ready |
| A press or a picture | None: the display driver's own code gives the display the same words in the same order as without the patch (checked in the emulated board). The blank's handler reads one more pointer |
| Memory | Four modules, 74 KB of code and data. The five for sound, another 55 KB, wait for the first TV with speakers |
| Idle | The plug is an interrupt. No timer runs without a TV |

The nine modules are 281 KB of files before compression.

## The drivers leave the image

Today's kernel has the HDMI, CEC and HDMI sound drivers built in, though the panel tree
switches all of them off. `hdmi_modules=1` makes them modules. It is its own switch, because
it makes every start read less whether or not anyone wants a TV, and it has its own trial.
`tv_out=1` needs it.

Measured 2026-12-24 on Linux 7.0.11 with that day's `main`, on the host: the Image goes from
15,106,056 to 15,038,472 bytes, and from 5,927,311 to 5,884,992 packed with `zstd -19`. `tv_out`
adds nothing to that. In the emulated board every device in
[dev-table.txt](../tools/system/dev-table.txt) keeps its number at all three bus speeds, and the
panel comes up. One number outside the table changes: `/dev/watchdog0` moves from major 248 to 249,
because CEC no longer takes one. Nothing of ours names it by number. The start of a handheld hasn't been timed.

## Sound

Today's kernel can't play sound over HDMI at all: the tree names a vendor driver that isn't
built. `tv_out` adds nuubOS's small driver for the chip's audio hub
([nuubOS](https://github.com/baf93/nuubOS/blob/7be237d/patches/linux/h700/), their patches
0004 and 0021, GPL-2.0-or-later). The sound parts load when the first TV with speakers is plugged in.

**The audio clock.** Linux believes the audio PLL runs at half of what it really does, and the
speaker at 48 kHz is right only because of that. The hub here asks for the same believed rate
as the speaker, which gives both the same register words. Don't take nuubOS's fix 0005 alone:
without their 0025 it halves the pitch of the speaker. Nothing we ship plays through the
speaker at another rate. `tools/a53/codec-rate.c` does, so don't run it with a TV attached.

The [audio session](AUDIO_SESSION.md) inside PipeWire moves the sound
([bird-audio.c](../tools/system/bird-audio.c), rules in [bird-audio.h](../tools/system/bird-audio.h),
decided 2026-12-22):

- An output whose node or card name contains `hdmi` ranks above the speaker and the
  headphone jack (1005 against 1000), below a USB headset (1009) and a Bluetooth headset (1010).
- It counts only while `/sys/module/bird_tv/parameters/sound` reads `connected`. The session
  reads that when the first HDMI output appears and on each kernel `drm` event.
- A TV takes the current volume before any stream moves to it. A volume set on the TV is not
  carried back: the speaker keeps its own last level.
- An output the user chose stays chosen while it is available.
- A TV that refuses the sound keeps it, silent, until it is unplugged. The speaker does not step in meanwhile.

[audio_guest.py](../tools/cloud/audio_guest.py) checks this with a stand-in card. The [sound model](../tools/sound-model/README.md) covers every order of
cable, a TV in standby, lost events, and the sound service dying.

## Lid and standby

With the picture on a TV, closing the lid or a press of the power button does nothing, so the
handheld can lie closed beside the TV. Holding the button still switches off ([bird-standby.c](../tools/system/bird-standby.c) reads
`/sys/module/bird_tv/parameters/picture`). Unplugging the TV behind a shut lid puts it to
sleep: [bird-dev](../tools/system/bird-dev.c) says that the lid is still shut. The
[sleep model](../tools/power-model/README.md) covers every order of lid, plug and button.

## Checked in the emulated handheld

[check-tv.py](../tools/cloud/check-tv.py) starts the real kernel on the emulated board with
[a pretend TV](../tools/cloud/h700-tv.patch), and a program that draws on the panel throughout:
plugged, unplugged, a mode set on the TV, a short drop, a TV that drops one of its two plug
signals, a TV in standby that wakes, plugging with the screen off, 25 plugs in a row, and a
start with the TV already in. It checks the pace, every lost picture, the wiring, the panel's
light and clock, the sound clock, and what the module reports.

Passed on 2026-12-24: no picture lost in any case, the panel's clock untouched, the speaker and
the TV on the same audio clock words, and the panel's light off exactly while a TV has the
picture. The kernels with and without the patch told the display the same 134 words, in the same
order, over a start and a mode set.

Passed again on 2026-12-27, on the kernels of builds 26 and 27 built in the cloud with `tv_out=1`. 27's needed
the module's patch fitted once more: the plane's wait for its address had moved the lines around one of its
changes. That wait takes its blank from whatever paces the picture, so it follows the TV.

The first runs found a fault. The HDMI encoder can only divide a video PLL, never set
one, so it ran at 26 MHz beside a 27 MHz picture. The module now gives it the video PLL that
nobody uses.

It can't show that a TV accepts the signal, how the picture looks, or that sound is heard.

A real TV showed two faults the emulated board couldn't. No tree of ours gave the HDMI PHY its supply, the power
chip's ALDO1, and the CEA table's mode has no `crtc_` timings, so the TV's clock was set to 0.

The supply follows the cable. A TV is noticed and its modes are read without it (A, 2026-12-28, one unit and one
TV), so `bird-tv` switches ALDO1 on only for the picture, before the clocks and the mode, and off when the picture
is back on the panel. It holds the supply under a name of its own, since the HDMI driver would switch `hvcc` on at
load and keep it. Our tree sets no limits for ALDO1, so `bird-tv` reads the voltage first and leaves anything but
1.8 V off. The emulated check reads the regulator's state at every step. A handheld with this is still owed.

## On a handheld

One unit with a build that has `hdmi_modules=1 tv_out=1`, a TV with speakers, a mini-HDMI
cable. About 15 minutes, somebody beside it. Never read the display's register dumps in
debugfs meanwhile: reading them can hang the chip.

| # | Do | Expect |
| --- | --- | --- |
| TV1 | Without a cable: `bird-bench.py boot` and `mem`, five starts, against the same build without the part | No difference beyond the spread |
| TV2 | At the menu, plug in | Menu on the TV within about a second, panel dark, sound of a key press from the TV. No edge cut off that matters. Note 4:3 or stretched, then the other with `echo Y > /sys/module/bird_tv/parameters/wide` and a new plug |
| TV3 | Move through the menu, volume keys | As quick as on the panel, the TV's level changes |
| TV4 | Unplug | Menu on the panel at once, sound from the speaker at its old level. The panel is not black, not shifted and at 60 Hz. Time it from the menu. ALDO1 is off (`/sys/class/regulator/*/state` where `name` is `aldo1`). Plug in again |
| TV5 | In a Game Boy, a PlayStation and a Dreamcast game: plug, play a minute, unplug | The game goes on both times, sound in step, right pitch on both. If the TV stays silent, note it and unplug: the speaker must play again |
| TV6 | A film: plug and unplug during it | The same |
| TV7 | Start a game and leave it with the TV in | The picture stays on the TV. Pitch and speed right |
| TV8 | Switch the TV to standby and back, and to another input and back | The picture returns by itself within a few seconds |
| TV9 | Start the handheld with the TV in, once switched on and once in standby | The menu on the panel first, on the TV soon after applications are ready |
| TV10 | Close the lid with the TV in, then unplug | Goes on while on the TV, then sleeps. Opening wakes it |
| TV11 | Press the power button with the TV in, then hold it | The press does nothing, holding it switches off |
| TV12 | Another TV or monitor, one without speakers if there is one | Picture, and sound stays on the speaker without them. A TV with speakers that stays silent is a known gap: note which one |
| TV13 | `cat /sys/kernel/debug/clk/clk_summary` with and without the TV | The panel's clock is the same in both |

If TV4 finds the panel black or shifted, look at nuubOS's
[0027](https://github.com/baf93/nuubOS/blob/7be237d/patches/linux/h700/0027-drm-sun4i-tcon-lock-dclk-rate-at-mode-set.patch)
first. Here the panel's clock is held by the module while the TV's is set.

## Turning it on

After the checks, in this order:

1. `hdmi_modules=1` has had its own start-up trial.
2. The modules become an optional part, mounted after the menu, followed by a replay of the
   display engine's device event ([OPTIONAL_HARDWARE](OPTIONAL_HARDWARE.md#hdmi-owner-hdmi-work-and-the-update-work)):
   `bird-tv`, `sun8i-drm-hdmi`, `dw-hdmi`, `drm_display_helper`, and for sound `dw-hdmi-i2s-audio`,
   `sun50i-h616-ahub` and the simple card with the HDMI codec.
3. The configurator's `hdmi` option names that part. The older `dtb-hdmi-on` choice, a second
   display tree, goes from `options.json`, `build-packs.py`, `card.py` and the page, and
   `video=HDMI-A-1:720x480@60` from the selector.

## Left out on purpose

- **1080p.** Games would have to be drawn or scaled larger. The TV scales 720x480 itself.
- **Picture on both screens.** One engine feeds one controller. It would cost a copy per picture.
- **50 Hz and other console rates.** The TV always gets 60 Hz.
- **CEC**, the TV's remote.
