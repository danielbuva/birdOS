# Moonlight: PC games on the handheld

An optional [app](APPS.md) that shows and controls a game running on a PC in the same network. The PC runs
[Sunshine](https://github.com/LizardByte/Sunshine), which is free. Delay from button to picture is the measure of everything here.

## State, December 23, 2026

| Part | State |
| --- | --- |
| [The app](../apps/moonlight/app.tsv): Moonlight Embedded with four patches, and our screens | On main, in no build. Package of 3.9 MB. [Host test](../kernel/rocknix/tests/test-app-moonlight.py) |
| Find, pair, play, picture, sound, buttons, leave | Work in an emulated x86 machine against a real Sunshine in the cloud, with the processor decoding |
| Video decoder, no copy | The path works there with the kernel's stand-in decoder (`visl`). **No real picture decoded by hardware yet.** It needs the [decoder patches](VIDEO_DECODE.md) in the kernel, which are in no build. Until then the app decodes on the processor by itself |
| ARM program | Builds. In an emulator it lists a PC's games, and its picture conversion equals the plain C one, byte for byte |
| On a handheld | Nothing tried. **Every speed for the handheld below is an estimate** |

It also waits for the app format on the unit and for `bird-phone online` ([Wi-Fi](APPS.md#wi-fi)). Without `bird-phone` it uses a network that is already up.

## What a person does

1. **Play > Moonlight.** The PC is in the list by itself. With one known PC its games are up at once, from last time.
2. **Pair, once.** The handheld shows four digits. They are typed on Sunshine's page, on the PC or on a phone through the QR code.
3. **A on a game.** Pressed before Wi-Fi is up, it is kept and starts when the PC answers. A sleeping PC is woken if it allows that.
4. **START + SELECT + L1 + R1** goes back to the list. The game keeps running on the PC, and A continues it.

- **Finding.** One mDNS question, and the addresses of known PCs. If nothing answers in 1.5 s, each address of the network is
  asked once, because some routers swallow mDNS. An address can also be typed.
- **Settings.** PICTURE: NORMAL (6 Mbit/s), SHARP (12), LIGHT (3), all 720x480 at 60. BUTTONS and SHOW THE DELAY. The rest is fixed.
- **Buttons.** The handheld has two sticks, L3 and R3, so nothing of an Xbox pad is missing. Only L2 and R2 are plain switches.
  BY LETTER makes A an A. BY PLACE makes the bottom button A. RACING puts gas and brake on the right stick, with every step in between.
  Holding START turns the left stick into a mouse.
- **What is wrong is said on the picture**, after about three bad seconds and until five good ones: weak Wi-Fi, a crowded 2.4 GHz band, a slow network, a slow
  PC, or too much for the handheld. Only one of them, with what to do.
- **Wi-Fi power saving** is off during a stream and back on after it. It lets the radio sleep between
  pictures: [nuubOS](https://github.com/baf93/nuubOS) measured pings of about 65 to 95 ms with it and 3.7 ms without on this chip.
- **On the card.** Keys, PCs and settings are in the app's private folder. The log has numbers only: no name, address or code.

## Why Moonlight Embedded

| | Moonlight Embedded | moonlight-qt |
| --- | --- | --- |
| Needs | C libraries | Qt 6 with Quick, SDL, OpenGL |
| Own screens | None, so ours fit | Its own, made for a mouse or TV |
| Without a window system | Only on a few boards (Pi, i.MX, Amlogic, Rockchip). Patch 1 adds the common way | Yes, a good KMS path |
| V4L2 decoder | Copied to memory or not used. Patch 1 | Yes |

The Qt client is the better program out of the box and the reference for the KMS path. Here it would cost a toolkit of tens of
megabytes for screens that we replace anyway.

**What others ship** (source, read December 23, 2026):

| | Client | On the H700 |
| --- | --- | --- |
| [ROCKNIX](https://github.com/ROCKNIX/distribution/tree/26aa6ba/projects/ROCKNIX/packages/apps/moonlight) | Embedded, SDL output, H.264 at 15 Mbit/s | Processor decodes. Its hardware patch is for Rockchip and still copies each picture. It fixes the same upstream mistake we found: a decoder that opened is always replaced by the next one |
| [Knulli](https://github.com/knulli-cfw/distribution/tree/ab3a680/package/batocera/emulators/moonlight-embedded) | Embedded, a script that turns games into empty ROM files | Asks for 1280x720 by default, 2.7 times our panel, then shrinks it. No decoder patch for this chip |
| [Batocera](https://github.com/batocera-linux/batocera.linux/tree/f7ec661/package/batocera/utils) | Embedded or Qt, by board | Has no H700 build of its own |
| [muOS](https://muos.dev/release/archive/2410_2) | Moonlight, closed with `gptokeyb` | Its recipe isn't in the repositories we read, so version and decoder are unknown |

No measured delay on this chip was found for any of them. A request in another client
([nightjar 180](https://github.com/RamazanKara/nightjar/issues/180)) is titled "Linux handhelds without DRM/KMS (muOS on Allwinner
H700)... software-decode profile". We couldn't open the page and know its title only.

## The four patches

Pinned in [upstream.tsv](../apps/moonlight/upstream.tsv) and meant to be offered upstream. None is birdOS-only.

1. **[kms](../apps/moonlight/patches/0001-kms.patch)**: `-platform drm`. Hardware: the decoder's own buffer goes on a plane. Processor: four slices on four
   cores, converted straight into the next screen buffer. A newer picture replaces one that still waits. When decoding falls 60 ms
   behind it skips to a fresh picture. In an emulator that was too slow on purpose, the wait went from about 100 to 10 ms.
2. **[pulse](../apps/moonlight/patches/0002-pulse.patch)**: upstream leaves the sound buffer to the server, up to two seconds. Now 30 ms, and late sound
   is skipped. 12.5 ms were waiting in it in one look at the emulator.
3. **[control](../apps/moonlight/patches/0003-control.patch)**: tells our screens what happens, and leaves when a stream can't start. Upstream stays on a black screen.
4. **[build options](../apps/moonlight/patches/0004-build-options.patch)**: without udev, Avahi and libuuid. A pad connected during a stream is therefore seen only at the next start.

`app.py try moonlight moonlight VERSION` says whether the patches fit a newer version. The FFmpeg patch is the one that films use,
`tools/system/ffmpeg-v4l2-request.patch`. It fits FFmpeg 6.1.7 too.

## Delay, part by part

One press until the middle of the panel shows it. Estimates for a PC on a cable and good 5 GHz Wi-Fi, in ms.

| Part | Processor | Video decoder | From |
| --- | ---: | ---: | --- |
| Button to program | 0.3 | 0.3 | [Guest median](INPUT_LATENCY.md) |
| Sending it, Wi-Fi up | 2 | 2 | Estimate |
| The game and the PC's own frame | the game's | the game's | Often 10 to 40, not ours |
| Capture and encode | 5 | 5 | Estimate. Sunshine reports it for each picture |
| Wi-Fi down, about nine packets at 6 Mbit/s | 4 | 4 | Estimate |
| Decode | 6 | 2 | Estimate. [nuubOS](https://github.com/baf93/nuubOS) measured 1.6 for 640x480 H.264 on this decoder |
| Convert to RGB | 1 | 0 | Estimate. The display engine does it during scanout |
| Wait for the panel's next picture | 8 | 8 | Half of 16.7 |
| Scanout to the middle | 8 | 8 | Half of 16.7 |
| **Without the game** | **about 34** | **about 29** | |

So the decoder saves about 5 ms, and power. The wait for the panel is the larger part that is still ours. PC and handheld each
run their own 60 Hz, so it wanders between 0 and 16.7. Two proposals, neither started:

- **Follow the PC.** Change the panel's blanking by a line or two so that a picture arrives just before the panel takes it, with
  [the retiming](DISPLAY_REFRESH_PROPOSAL.md) made for games. Up to about 7 ms less.
- **120 Hz panel, 60 fps stream.** Halves both the wait and the scanout, about 8 ms less, if the panel holds 120 Hz (check B5b).

## Notice composition (host and ARM64 guest evidence)

The notice renderer borrows the existing canvas once per image rather than
once per mask pixel; its geometry, pixel conversion, memfd and control
message stay the same. In an original local pipe/memfd fixture (no PC or
stream), 150 notices across ten languages and three screen sizes produced
exactly the same advertised mask bytes and geometry before/after. Actual
canvas borrow calls fell from 2,244,136 to 150, with 30 unchanged removal
commands and the existing 90 UI frames verified. The matched ARM64 user
and isolated guest first-picture gates pass at their original limits.
A direct run inheriting the larger host environment exceeds the original
720×480 dispatch ceiling by 60 in both baseline and candidate, while the
actual matched runner yields exactly the same three first-picture counts
and rasters before/after. Retain the matched runner and the original limits.
This counts host calls, not elapsed time, network work or battery savings.

```sh
python3 -B kernel/rocknix/tests/test-moonlight-screen-size.py
```

## On a handheld

Needs a PC with Sunshine on a cable, and Wi-Fi. SHOW THE DELAY puts the numbers on the picture, and each stream leaves
its averages in `Bird/log/app-moonlight.log`.

- **M1 It works.** Find, pair, play ten minutes, leave, continue. X and Y are the right way round in BY LETTER. Volume, brightness and the exit chord work during a stream.
- **M2 Each part.** `decode_us`, `wait_us`, `display_us` and `rtt_ms` over five minutes, for the three PICTURE settings, on 5 and 2.4 GHz. Replaces the estimates. Reject a setting whose `decode_us` passes 12000.
- **M3 Button to picture.** The PC shows a page that turns white on a press. Film the handheld at 240 pictures a second, 20 presses, median and range. Then the same page on the PC alone with a pad: the difference is ours.
- **M4 Power saving.** M2 with the radio's saving left on. If it changes nothing, drop that code.
- **M5 Sound.** Gaps in ten minutes, and sound against picture in the same film as M3. If 30 ms crackles, raise it.
- **M6 The warnings.** Walk away from the router: weak Wi-Fi is said, and goes away on the way back. No warning in ten good minutes.
- **M7 Lid closed for a minute** during a stream. Expected: the connection ended, and A continues.
- **M8 The decoder** (needs a kernel with it): M2 and M3 again, H.264 and HEVC. No streaks, right colors. Then cool-down and battery over half an hour against the processor.
- **M9 Memory** of both programs in play, and that all of it is back at the menu.

## Limits

- The panel only. On a TV it isn't tested.
- A PC with a 16:9 screen gets black bars above and below. Setting the PC to 3:2 or 720x480 fills the panel.
- The PC and the handheld must be in the same network, or the address must be typed.
- A second game needs the first one closed, and the app asks before it does that.
