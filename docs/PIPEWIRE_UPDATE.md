# PipeWire 1.6.12: waiting, not in any build

SYSTEM uses 1.2.8 and WirePlumber 0.5.5. The update is written and passed the
[audio guest](../tools/cloud/README.md#audio-guest) (74 checks, 2026-12-22).
It has not been built with the pinned toolchain or run on a unit. It is
[not urgent](UPSTREAM_SECURITY_REVIEW.md): neither fault crosses a boundary on birdOS. Take
it as the only sound change of its build, so a fault can be traced to it.

**Paused on 22 December 2026, to pick up here:**

- **State.** Everything is on `main` and no build uses it. The patches apply to `main` of that day. Sound,
  Bluetooth and the switch to 1.6.12 and back pass in the guest. No unit has run 1.6.12. The
  trial's first Mac build stopped at WirePlumber's link (`cannot find /usr/lib64/libc_nonshared.a`).
  The script now links against a real copy of the SDK. That fixes the same error in a small
  copy of the fault, but the Mac build has not been repeated. `pipewire-locks.sh` has not reported a result.
- **Next step.** Build the trial on the Mac and run it on B, with A as the headset for Bluetooth
  ([below](#trial-on-b-without-a-full-build-or-a-person)). It needs nobody there.
- **What decides.** If every row of the trial passes and Bluetooth is no worse than today's version, do
  steps 1 to 3 and land it. If a row fails, find the cause and retry. Keep it unused only if it can't be
  made to pass. Real headphones are a later check by a person, not a condition.
- The [48 ms sound buffer](AUDIO_SESSION.md#review-of-the-smaller-buffers) is a separate trial with its own
  patch. Never put both in one build.
- Branch `claude/project-thread-cjmaol` adds a Mesa patch beside our lines in `compose.sh` and carries its own
  fitted copy of `pipewire-1.6.12.patch`. Take that copy if the branch lands first.
- The next build has to contain 0a39e6b4, or [Bluetooth headphones stay silent](AUDIO_SESSION.md#bluetooth-headsets).

The files:

- On `main`: `tools/system/pipewire-{alloca,midi,tables}.patch` (the three PipeWire
  patches), `pipewire-locks.sh`, and `pipewire-1.6.12.patch`, which wires them in:
  `git apply tools/system/pipewire-1.6.12.patch`. No build reads any of them. The
  patch was made against the commit that added it and will need care as files move.

Delete these files and this one when the update lands. Its findings then belong in
[AUDIO_SESSION](AUDIO_SESSION.md).

The update first has to pass the trial on B below. If it doesn't, keep these files unused and
write down why.

## Trial on B, without a full build or a person

[pipewire-trial.sh](../tools/system/pipewire-trial.sh) mounts PipeWire 1.6.12, WirePlumber
0.5.14 and bird-audio.c over the installed ones, in memory. A restart undoes it. Switching on,
sound, Bluetooth and switching back work in the guest. The Mac build and the device run are owed.

```sh
tools/system/pipewire-trial.sh build bird-source-rc4 OUT    # Mac, the SDK volume of B's build
sh /storage/pw/pipewire-trial.sh on                         # B, at the menu, OUT copied to /storage/pw
sh /storage/pw/pipewire-trial.sh off
```

Compare installed (I) and trial (T) in the order I T T I, menu idle, stable power. After each
switch wait ten seconds and check `pipewire --version`.

| Measure, each time | Pass |
| --- | --- |
| `pactl info` finds the speaker at the saved volume | Within three seconds of the switch, every time |
| Launch to first sound of one Game Boy game, 5 starts | T's median within I's range |
| PSS of `pipewire` at the menu, 30 s after the switch | At most 250 KiB more |
| CPU time of `pipewire` over a minute of that game | At most 10% more |
| A heavy game for ten minutes with four busy loops for the last two: errors and xruns in the log, gaps in a recording of the speaker's monitor | None that I does not have |
| MPV, a port, PPSSPP and DraStic each open a stream | All do |
| `off`, then sound again | Works |

**Bluetooth over the real radio.** [headset-trial.sh](../tools/system/headset-trial.sh) makes a
second unit (A, never C) the headset. Copy OUT there too. Both ends switch Bluetooth back and remove
the bond by themselves:

```sh
sh /storage/pw/headset-trial.sh ear              # A: prints its address and waits
sh /storage/pw/headset-trial.sh play ADDRESS     # B, once installed and once in the trial
```

A prints `peak= gaps= jumps= hz=` for a minute whose second half has every core of B busy. Builds up
to 13 can't play at all ([why](AUDIO_SESSION.md#bluetooth-headsets)), so the installed run needs a
build with that fix. Pass: B's default output becomes the headset at the speaker's volume and
returns to the speaker afterwards, hz is 439 to 441, and gaps and jumps are no more than the installed
run has, or 0 without one. The two units have not run this script yet.

**Left for a person**, once, with real headphones: pairing from Tools > Bluetooth, sound on AAC (the
trial has SBC only; a full build has the rest), their volume and play buttons, and the delay in a game.

## 1. Compute the two archive locks

`compose.sh` checks one sum over the list of all source archives. The update
still holds the 1.2.8 sums, so **the build stops until this is done**. The cloud
can't reach every source host. The script only reads the two present volumes,
refuses any that don't match today's locks, and prints the new ones:

```sh
tools/system/pipewire-locks.sh bird-source-rc4    # also reads bird-source-rc4-armhf
```

Put the first result in `lock=` near the top of `tools/system/compose.sh`, the
second in the `armhf` branch below it. Delete the script, commit both.

## 2. Build in new volumes

```sh
export BIRD_SOURCE_VOLUME=bird-source-pw1612     # 32-bit uses ...-armhf
```

Run the full stage list in the [source handoff](SOURCE_SYSTEM_HANDOFF.md) ("For a
full replay"). Keep the present volumes until C passes. Then remove the losing pair.

- `fetch` checks both archive hashes and the locks.
- `base` must apply all three PipeWire patches without fuzz.
- `apps` checks the Bluetooth codecs. AAC has new sums (`b846e525`, `fab174e0`),
  made with Ubuntu's fdk-aac. If only AAC differs, run the probe twice, check
  that it repeats, and put the new sums in `apps.sh`. aptX or LDAC differing is a fault.
- `armhf` builds the 32-bit PipeWire client library. That was not tried in the cloud.

## 3. Check on C, against the build before it

1. Six boots each: applications ready, Pulse socket, usable menu, memory (PSS)
   of the `pipewire` process.
2. Launch to first sound with a Game Boy game, six each (0.24 to 0.28 s on
   build 11), and CPU use of the `pipewire` process during that game.
3. Speaker, volume keys, headphones in and out, lid closed and open.
4. RetroArch, MPV, a port, PPSSPP, DraStic and a 32-bit Pulse client.
5. A Bluetooth headset on AAC and on SBC. Then Bluetooth off and on again:
   one `wireplumber`, no crash in the log.
6. Kill `pipewire` in a RetroArch game: sound returns in about three seconds.

Reject it if start-up, first sound or CPU is slower beyond the spread of the
build before it. The guest showed about 170 KiB more memory and a
first sound as fast as before.

## What it changes, measured

For [two security faults](UPSTREAM_SECURITY_REVIEW.md) PipeWire goes from 1.2.8
to 1.6.12 with three patches, and WirePlumber, which only serves Bluetooth
headsets, from 0.5.5 to 0.5.14: 0.5.5 does not compile against it with GCC 14.
bird-audio.c is the same for both. What
else has to move:

- `pulse.min.req`, `.frag` and `.quantum` went from 128 to 256 frames upstream.
  A Pulse client that asks for the least delay then waited behind up to 671
  frames instead of 214. `bird.conf` keeps 128.
- `client-rt.conf` no longer exists; every client reads `client.conf`.
- The codec plugin interface is version 16. AAC now encodes at a variable rate,
  so its reference sums in `apps.sh` changed. aptX and LDAC are bit-identical.

Emulated guest, both built from source with GCC 14 and the birdOS session,
December 22, 2026, instruction-counted clock so host load does not count. Not
device latency:

| Median and range, n=3 boots | 1.2.8 | 1.6.12 with our patches |
| --- | ---: | ---: |
| Pulse socket | 329 ms (328–331) | 328 ms (328–329) |
| Speaker is the default output | 367 ms (366–370) | 368 ms (368–368) |
| Process CPU to two seconds after ready | 337 ms (333–337) | 339 ms (338–339) |
| CPU per second of 48 kHz sound | 6.8 ms (6.1–7.0) | 6.9 ms (6.4–7.2) |
| CPU per second of 44.1 kHz sound | 27.0 ms (26.1–28.3) | 28.4 ms (27.8–29.5) |
| Frames waiting at the codec, least delay | 180 (179–181) | 176 (169–199) |
| First sound, Pulse client, n=15 | 101 ms (83–104) | 83 ms (82–103) |
| First sound, ALSA client, n=15 | 78 ms (77–93) | 77 ms (76–92) |
| PSS | 10719 KiB | 10893 KiB |
| Context switches in five idle seconds | 0 | 0 |

**First sound.** Plain 1.6.12 was 4 to 16 ms later. For each new stream the
server cleared four tables of 674 KB, 183 KB in 1.2.8: about 400 page faults
instead of 150, and 27 ms of server CPU instead of 20.
[pipewire-tables.patch](../tools/system/pipewire-tables.patch) sizes them for 16
blocks per buffer instead of 256 and puts the channel limit back to 1.2.8's 64.
A second measurement of 12 starts each gave 75, 89 and 73 ms for an ALSA client
on 1.2.8, plain and patched 1.6.12, and 79, 84 and 79 ms for a Pulse client.

**Memory.** Plain 1.6.12 held 276 KiB more, patched about 170. Half of that is
program code, which the kernel can drop, and half is written memory: larger
nodes and tables. No unused module is behind it. The process also keeps
600 to 800 KiB freed after start-up, on both versions. `malloc_trim` returns it,
but the next first sound then takes about 150 more page faults, so it stays:
latency comes before memory.

A 997 Hz tone recorded from the speaker's monitor is the same on 1.2.8 and
patched 1.6.12: level -6.02 dBFS, noise and distortion -89 dB when resampled
from 44.1 kHz and -92 dB at 48 kHz (the 16-bit limit), no gaps in 1.8 s.

The smaller tables alone would save 1.2.8 about 1 ms per first sound in the same
guest (paplay 83 to 82 ms, aplay 78 to 77, n=32 and 47) and about 120 page
faults. That is not worth a separate change to the build before the update.
