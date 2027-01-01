# Counting a game start

The test presses A on a game in Recent. The launcher writes the ordinary
request and exits. The guest starts `bird-scope` with that request. The
installed frontend in the test filesystem opens the core. An independent
reader checks the buffer being scanned out at each refresh.

Game Boy and SNES use [our moving patterns](../frame_roms.py).
The PlayStation disc and N64 cartridge draw red, green and blue bands.
The N64 cartridge uses the HLE display list builder from the source
revision in [cores.lock](../../system/cores.lock). The guest selects the
HLE signal processor explicitly for that test. The CPU setting stays at
its default. No game, console firmware, save or account is needed.

## What it counts

The reader samples RGB inside the frame. It ignores the menu buffer,
black frames, padding, alpha, a uniform flash and notices confined to the
edges. It waits for a pattern in the center on Game Boy and SNES. On
PlayStation and N64 all three colors have to be in place at every
sample. The reader skips a buffer with an unfinished write, brackets
each read with the [Linux DMA buffer synchronization calls](https://docs.kernel.org/driver-api/dma-buf.html)
and checks that the display still names the same buffer afterward. These are tests
of specific programs. A dark title or a logo outside the sampled area in
another game can take longer to register.

QEMU runs with a single translation thread. Three harmless instructions in
[the reader](probe.c) mark the press, each return from the wait for a
refresh and the recognition of the picture. [The plugin](count.c) counts
each guest instruction that runs from the press through the wait for the
matching refresh. This includes Linux, the other tasks and checks of
earlier frames. The last sample is outside the count.

The other clock is virtual time from the press to the display event.
It includes idle time. The report also gives the launcher's proportional
share of memory before the press and the frontend's share just after
the picture, in KiB. Software rendering in this guest costs a great many
CPU instructions. Neither clock measures the wait on a handheld or
the time for light to reach a particular row.

The first start of **each** system drops the guest's page cache after
the menu is ready. The second leaves the cache alone. Both use new
processes. A tiny service responder supplies readiness in the guest,
audio goes to the null driver, and automatic saves are off. This test
cannot establish sound, input timing, resume, power or save safety.

## Running a pair

Use a Linux build environment with the birdOS cross compiler, a static
AArch64 BusyBox, [H700 QEMU 8.2.2](../../cloud/README.md#boot-order-guest)
configured with `--enable-plugins`, device tree tools, cpio,
SquashFS tools and a native C compiler. Use the same board files, test
programs, Linux build, launcher and cores for both runs. Run in a
temporary directory. Set `LAB` to this directory in the checkout and
`REPO` to the checkout's root.

1. Set `ROOT` to the staged system tree with `usr/bin/bird-scope`, the
   shared libraries, packaged defaults, RetroArch assets and the four
   libretro cores with their info files and identities. Set `SDK` to the
   apps SDK. Set `SOFTPIPE` to a staged build of Mesa for AArch64 with
   EGL, GBM, GLES, Gallium swrast and shared glapi, without LLVM. It
   supplies the display driver in the guest only. Use the target's own
   Mesa version.
2. Set `N64_TOOLS` to `tools/ci` of the pinned ParaLLEl N64 source.
   Make the four programs, the catalog and the reader once.

```sh
python3 -B "$LAB/pictures.py" roms "$N64_TOOLS"
python3 -B "$REPO/generate-launcher-catalog.py" roms --output catalog.h --binary-output library.catalog
aarch64-birdos-linux-gnu-gcc -std=gnu11 -O2 -mcpu=cortex-a53 -static -s \
    -I"$SDK/usr/include/libdrm" -Wall -Wextra -Werror "$LAB/probe.c" -o probe
```

3. Set `QEMU_H700` to the emulator and `QEMU_INCLUDE` to the folder
   containing the upstream [8.2.2 plugin header](https://github.com/qemu/qemu/blob/v8.2.2/include/qemu/qemu-plugin.h).
   Supply the uncompressed kernel `Image`, board description, static
   BusyBox, launcher and two builds of RetroArch. Use a regular file for
   each test filesystem. The emulator keeps writes in a temporary layer.
   The initramfs and the writable home disappear on exit.

```sh
export QEMU_H700 QEMU_INCLUDE
for name in before after; do
    bash "$LAB/card.sh" "$ROOT" "$SDK" "$SOFTPIPE" "$name/retroarch" . "$name.card"
    bash "$LAB/run.sh" Image board.dtb "$name.card" busybox bird-launcher probe >"$name.log"
done
python3 -B "$LAB/compare.py" before.log after.log
```

The comparison requires a complete pair in the same order with the same
first sampled pixels for each case. The individual logs include the
refresh sequence, sample colors and the display buffer number. For one
case, append e.g. `GB-cold GB-again` to the arguments of `run.sh`. The
comparison needs all four systems.

## Measuring a real page flip

With a GPU and three buffers, the CRTC can name a new submission before
the reader finishes looking at the one the display just accepted.
Reading that ID at each refresh can miss the very first picture. Use
the kernel's completion event and the corresponding framebuffer ID
instead. This is a separate measurement from the guest count.

In each disposable RetroArch source tree after applying the system
patches, run `python3 -B "$LAB/observe-flip.py"` once before compiling.
Build a second copy of the reader with `-DBIRD_FLIP_READER`. Use the
same instrumentation on both sides of a comparison. Keep the ordinary
guest reader and guest binaries for counting.

Run in an isolated test home with a private writable `/run/bird` and
a private input FIFO for the launcher. Protect the test data with
[the gaming trial covers](../gaming-trial/). With the game highlighted
in Recent, run `probe INPUT CARD bands` for the disc or the N64 cartridge
and `probe INPUT CARD pattern` for the other two tests. Supply the FIFO
and the display's DRM device as `INPUT` and `CARD`. The session runner
must start the game normally when the launcher exits with its request.

The reader creates a FIFO before pressing A. The first callback opens
it and reports the buffer ID with the kernel's sequence and time. This
happens after the flip. The reader rejects a buffer that is still being
drawn or a second event arriving before the sample is complete. A
late callback can report an earlier flip. Use the first field of
`picture` for elapsed microseconds to that flip. The `sampled` field
measures time to receipt. The two can differ by more than a refresh.
A blocking modeset has no flip event. Use the independent reader and
the application log to test that fallback.

## Testing the ordinary launch after failure

Enable the experiment in the [frontend recipe](../../system/apps.sh)
in a disposable source tree. After patching RetroArch and before
compilation, run `python3 -B "$LAB/fail-launch.py"` in its source
directory. Do this on a fresh copy without the flip hook. The script
rejects an unexpected source layout.

The test refuses the early GBM device and private sound client. It
also refuses the first page flip over the menu. The driver has to use
the usual blocking commit. Run the ordinary guest reader again.
Compare this log with the control using
`python3 -B "$LAB/compare.py" --recovery before.log failure.log`.
Each of the eight launches must show the same game picture as the
control. In each case the driver must report a failed graphics
allocation, then a refused flip, then a successful commit. An ordinary
comparison rejects injected failures.

The guest has no sound server. Test the sound failure separately
with PipeWire selected, an active server and a new game session.
Check that the ordinary client opens, the
first picture appears and the game can save and resume. Neither
instrument belongs in a system build.

## Timing a restore

Use a second pair of disposable source trees. Run `observe-flip.py` as
above and then `python3 -B "$LAB/observe-resume.py"` before compiling.
Use glcore on KMS. Save one position per game in the test home. Restore
the very same position, its companion files and battery save before
each comparison. Require the log to say that the restore succeeded.

These copies only report flips from the first new video callback with
pixels after the restore. The frame number follows the picture through
the video thread. The driver records whether it qualifies when it
queues the flip, since it might already be drawing the following frame
when the event arrives. A repeat of the last warmup frame cannot start
the measurement. The regular reader still requires the test pattern.
A refused restore, a game without a new picture or a different display
path cannot give a valid timing with this method.

## Replaying the first inputs

Use a separate pair of disposable RetroArch source copies and the same
private test home and covers as for a real page flip. Keep these copies
out of the system and timing tests. The extra work runs inside the game.

1. After the normal patches, run `python3 -B "$LAB/observe-play.py" instrument 104`
   in both RetroArch directories before compiling. Use 104 calls of
   `retro_run` for the test programs or 296 for a longer sample.
2. Start from identical settings, game and core options. For a restore,
   compare the bytes of the starting state, its companions and the
   battery save before each run. For a fresh launch use clean test homes.
3. In the game's private writable `/run/bird`, create an empty file named
   `test-play-once` just before the launch. Leave `test-session` absent.
   The process consumes the request once and must create a new log before
   adding any input. No system button events are sent. Wait until the log
   has all the steps, quit normally and move it to the test computer.
4. Compare the logs with
   `python3 -B "$LAB/observe-play.py" compare 104 resume before.log after.log`.
   Match the length to step 1 and use `fresh` for a launch without a
   state. Add `--n64-pattern` only for the silent test cartridge which
   never asks for input.

The test calls the real controller reader first, then adds Start, Right,
A and B during fixed intervals. The reader checks the step numbers and
the success of a restore after the two warmup frames. Each step needs
one video callback. It compares the buttons the core read, dimensions,
new or repeated pictures, digests of active software pixels without
stride padding, and audio frame counts and digests. Only synchronous
callbacks on the thread running the core count. No sound or image is
stored. Hardware pictures carry a marker. On every sixteenth step with
new hardware output the test also samples the first 4 MiB of emulated
system RAM. Use the display reader for the actual picture and listen
to the output separately.

## Locating a difference on the screen

If the first picture has a different digest, repeat that single launch
in each arm with a separate reader compiled with `-DBIRD_FLIP_READER`
and `-DBIRD_FLIP_ROWS`. Use a 480-line display. The extra sampling makes
these runs unsuitable for timings. The reader adds 64 digests for the
same RGB samples grouped by row. No picture is saved.

Use `python3 -B "$LAB/rows.py" before.log after.log` on the two reader
logs. It prints the y coordinates that differ and exits 1 on differences.
An incomplete log gives an error. When only the rows near a notice
differ, repeat with the notice disabled on both sides to isolate it.
Check the visible text with normal settings too. Equal row digests do
not establish that the pixels outside the sampling grid agree.
