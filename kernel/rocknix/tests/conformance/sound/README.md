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
