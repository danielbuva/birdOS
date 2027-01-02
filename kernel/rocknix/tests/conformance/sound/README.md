# Finite ALSA PCM conformance (BD2)

Run from the repository root on a Linux host with Python 3 and libasound.so.2:

```sh
python3 -B kernel/rocknix/tests/test-conformance-sound.py
```

The original diagnostic emits short signed 16-bit, little-endian sequences.
At sample i, each square wave changes sign according to the integer
expression 2 * i * frequency // rate. Distinct sample tags make each
sample unique within its channel, and distinct amplitude ranges identify
left and right. Two different frequency pairs distinguish playback from
capture. The independent oracle knows the requested sample count, rate,
format, channel count, and complete interleaved PCM bytes before opening
the program.

The test creates an isolated ALSA configuration with only a file PCM and
null slave. It runs a separate adapter process for playback and virtual
capture. Playback uses snd_pcm_writei; ALSA itself writes a WAV file whose
header and samples the oracle reads with Python's standard WAV parser.
Virtual capture uses ALSA's raw input-file plugin and snd_pcm_readi; the
returned PCM must match a separately generated input exactly. The adapter
queries negotiated parameters, disables resampling, varies requested
transfer sizes and accounts for returned frame counts. Both input files
remain byte-identical. No real sound card or live microphone is opened.
Missing libasound is an explicit exit 77; available but failing PCM
operations or mismatching observations fail the test.

Host observation (Linux x86-64 with libasound.so.2):

| Rate (Hz) | Channels | Frames per direction | Write/read calls |
| ---: | ---: | ---: | ---: |
| 32000 | 1 | 4093 | 16/16 |
| 44100 | 2 | 10009 | 36/36 |
| 48000 | 2 | 12011 | 46/46 |

All 96,266 signed samples across playback and virtual capture matched.
The WAV sample count and negotiated parameters matched in all cases.

This exercises actual ALSA library calls, not a hardware loopback.
It does not establish codec, DMA, mixer, clock accuracy, analog channel
wiring, real-time underrun behavior, physical latency or handheld audio.
Those require a matching device/loopback and independently observed
capture. A rewrite can replace the adapter while retaining the fixtures
and observations; no test depends on private source symbols.

Public specifications:

- [ALSA PCM Interface](https://www.alsa-project.org/alsa-doc/alsa-lib/group___p_c_m.html):
  stream and access enums, interleaved frame transfer, close/drain and parameters.
- [ALSA Hardware Parameters](https://www.alsa-project.org/alsa-doc/alsa-lib/group___p_c_m___h_w___params.html):
  parameter configuration and query.
- [ALSA PCM Plugins](https://www.alsa-project.org/alsa-doc/alsa-lib/pcm_plugins.html):
  null sink, file output (raw/WAV) and raw input-file virtual microphone.

## Ordinary route and volume conversions (BD2 follow-up)

```sh
python3 -B kernel/rocknix/tests/test-conformance-sound-routing.py
```

This extends the transfer identity test with four actual ALSA route
plugin playback paths at 48 kHz, S16_LE. The adapter is unchanged. Its
input is an original pair of tagged square waves with even integer
samples; each frame's expected output is a separately specified
equation, with half gain exact and no clipping or resampling:

| App input | File PCM output | Expected output |
| --- | --- | --- |
| Mono M | Stereo | (M, M) |
| Stereo L, R | Mono | (L + R) / 2 |
| Stereo L, R | Stereo | (R, L) |
| Stereo L, R | Stereo | (L / 2, 0) |

Each route writes 4,093 frames in 16 calls. All 28,651 resulting signed
samples and the four independently parsed WAV headers matched in the
Linux host replay; the direct PCM regression still matched all 96,266
samples. The generated source remains unchanged in each case. The route
matrix format is documented in the ALSA PCM Plugins reference above,
under Route & Volume.

An exploratory *capture* composition through a route plugin and file
virtual microphone did not preserve the input stream: the mono-duplicate
case yielded the correct first mixed frame (-24,184), then +3,416 in
place of -24,180. The underlying file plugin's own output had already
diverged from its input at that frame. This compound virtual fixture is
not a demonstrated capture oracle; it is held rather than redefining
the expected result. The independent direct virtual capture test remains
unchanged and green. No conclusion about hardware capture is drawn.

This is host library channel routing and gain only, not a claim about
birdOS's mixer, codec routing, hardware volume, capture, latency or
energy. It is not a hardware ALSA loopback.
