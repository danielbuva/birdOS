# CA12d — Intellivision PSG audio (host, experimental)

Twelve original CP1610 cartridges isolate silence, each of A/B/C tone and
noise routes, three nonzero tone periods, the zero-period wrap, one lower
fixed-volume level and two noise periods. No music, commercial ROM,
commercial EXEC/GROM, user data, saves, runtime faults or physical device.
The builder reuses the existing CA12b word emitter. The independent
fixture decoder checks setup writes against its own explicit register
table and checks the interrupt routine. The audio adapter observes only
normal public libretro PCM callbacks.

Reference inputs (accessed 2027-01-02):
* [Intellivision PSG register map and tone formula](https://wiki.intellivision.us/index.php/PSG):
  effective NTSC period = 32 times divider / 3,579,545 seconds; zero wraps
  to 4096. This is the timing hypothesis independent of the test core.
* [Mattel Model 2609 service manual](https://saskapriest.com/wp-content/uploads/Intellivision_Service_Manual_Model_2609.pdf):
  PSG circuit and three mixed outputs, see schematic/service description.
* [GI AY-3-8910/8912 data manual](https://pub.intvprime.com/ba4ef/ie/Programming/AY-3-8910-8912-Programmable-Sound-Generator-Data-Manual.pdf):
  chip-family reference for nominal volume steps and noise divider.
  Noise clock is a chip-family hypothesis; not a verified AY-3-8914
  hardware trace or exact LFSR oracle.
* [ivemu sound documentation](https://emuforge.org/emulators/ivemu/docs/hw/sound/)
  documents the stand-in; not the independent oracle.

From the checkout root:

    python3 kernel/rocknix/tests/test-conformance-ca12-intv-audio.py --fixture-only
    python3 kernel/rocknix/tests/test-conformance-ca12-intv-audio.py --core /path/to/ivemu_libretro.so

The second command uses only the official freely licensed ivemu 0.1.2
x86_64 Linux libretro artifact with original built-in EXEC/GROM replacement.
The [official release ZIP](https://github.com/emuforge/ivemu/releases/download/0.1.2/ivemu-x86_64-linux-libretro.zip)
hash is 8beb6e41b999b879dd7a81bc85ebf9d41adf6c9e45712bbcde92b0e9c87e960e;
verify before extraction. The test requires the extracted binary hash
af2a2c8396986e0d0acf8ec2bb377d08587d486daaab6a87802226f49bdf926e.
No automatic fetch, no external firmware; no artifact is committed.
Without an explicit core the native gate exits 77, not PASS.

**Host results (2027-01-02):** 24 independent generated BIN/CFG pairs
repeat exactly; 416 ordinary setup writes decoded. Twenty-four fresh
stand-in processes, 60 warmup +120 scored emulated frames each, 96,150
stereo PCM samples per scored capture (48 kHz; reported 59.9227434 fps),
2,307,600 stereo frames total, exact paired bytes/metadata. Both stereo
lanes equal. Tone autocorrelation at nearest independently predicted
sample lag:

| Case | Predicted samples | Lag | Correlation |
|---|---:|---:|---:|
| A173 | 74.235133 | 74 | .984033 |
| A/B/C257 | 110.279938 | 110 | .989754 |
| C383 | 164.347145 | 164 | .991540 |
| A257 quiet | 110.279938 | 110 | .989754 |
| A zero wrap | 1757.613328 | 1758 | .999110 |

Half-period correlations range -.989949 to -.999559. Same-divider
A/B/C PCM is byte-identical for tone and noise. Silence is constant
-4095 (zero AC, not zero PCM); two fixed volume steps reduce peak-to-peak
AC amplitude to .501099 of full (nominal -6 dB = .501187).

Noise divider 31: 3550 transition gaps, 7227 inferred ticks, aggregate
elapsed residual +.644249 sample; 29 individual gaps differ by more than
one sample. Divider 9: 12343 gaps, 24896 ticks, residual +.058419 sample;
five gaps differ by more than one sample. Both satisfy the explicitly
aggregate cadence check and decorrelate at the eight-tick lag. Individual
edge timing, exact sequence/taps, analog amplitude, polyphonic mixing,
envelope, ECS expansion, PAL and physical sound remain unverified.
This is **not** the birdOS pinned build, integrated birdOS audio, or
RG34XX-SP hardware result. No core implementation changes or performance
claims follow.
