# CA5d — Mega Drive ordinary VBlank edge cadence

**Host, verified.** An original CC0 68k cartridge uses the documented
VDP control-port status VB bit (bit 3), with interrupts disabled.
It waits for low followed by high before each color change; the
one-time white marker removes ambiguity about sequence origin.
Then it cycles six original, nonwhite solid colors at either every
new VBlank or every second new VBlank. There is no game, BIOS,
external music/media, device, save or emulator implementation change.

The fixture reuses only the existing CA5a cartridge instruction
writer/header and normal initialization. It explicitly initializes
the ordinary video memories and selects H40 Mode V, 28-cell NTSC
(320×224) or 30-cell PAL (320×240). See Sega's public
[Genesis Software Manual](https://nemesis.hacking-cult.org/MegaDrive/Documentation/GenesisSoftwareManual.pdf),
control-port status table, Mode V display description (PAL 30-cell
mode), and Addendum 3 (polling V_BLK with V interrupts disabled).
These are the independent reasons for the expected cadence, not a
sequence fitted to the emulator recording.

## Actual host stand-in

Exactly the [CA5b Debian Mednafen 1.32.1 setup](../ca5-audio/README.md#actual-host-stand-in-2027-01-02)
was extracted again in disposable cloud scratch. All four package
hashes and the executable hash
`f34606fecce7a1548440f3a709a4b9143e6b07e510f218586852e0aa6696f814`
matched. No birdOS core or handheld was run.

The normal headless SDL and lossless PNG QuickTime recording path
was used. ffmpeg/ffprobe version 7.1.6-0+deb13u1 and hashes matched
the [CA5a native replay](../ca5-vdp/native-mednafen.md). The oracle
requires a bounded all-black startup followed by the first and only
white marker. From that marker it checks 122 consecutive whole
recorded frames, with no dropped, resampled, interpolated,
reordered, cropped or phase-shifted frames. Every repeated pixel
at every native coordinate matches the expected solid color. The
fixed 0→0, 255→238 calibration is the prior CA5a witness for this
exact stand-in; no per-run color fitting. Strict 255 RGB does not
pass and remains separately reported.

| Region/period | Native geometry | Marker prefix | Frames/trial | Color transitions/trial | Recorder nominal rate |
| --- | --- | ---: | ---: | ---: | --- |
| NTSC, every blank | 320×224 | 7 | 122 | 121 | 60000/1001 |
| NTSC, every second blank | 320×224 | 7 | 122 | 60 | 60000/1001 |
| PAL, every blank | 320×240 | 6 | 122 | 121 | 50/1 |
| PAL, every second blank | 320×240 | 6 | 122 | 60 | 50/1 |

Two independent fresh emulator processes per row: 976 checked
frames, 724 exact color transitions and 72,458,240 native pixel
positions matched the calibrated digital-color oracle, with zero
strict 255-RGB native positions. Palette
transition cadence derives from actual rendered frames, not the
nominal rate metadata. Those recorder rates are descriptive only;
no absolute master-clock, IRQ-latency, cycle-timing or physical
hardware frequency claim follows.

Observed color-sequence RGB digests (one RGB triplet per uniform
verified frame, including the marker) match across both regions
and repeats:

- Every blank: `ed6518dcbebd262ad35419793c3880874e2a8b8a6b1415972b9ec3fae41c2920`
- Every second blank: `f1ce09440d249f0da11955bc2bb5003c3994ed14b1af7d6cbf5db2a7cd7bccfe`

Original fixture hashes:

- NTSC 1: `7cd9c409b4c0892a58c1deaa21ddee42c365f5758a72ec2bdf1538077f9051f5`
- NTSC 2: `384431932a3acab02ab10ad42cc45a8bbc4d5e54650340f4917d5389371306fa`
- PAL 1: `e097f97b593758838e29b181ac514a1159c0eff7b5b7aca615eb6da96020cc9a`
- PAL 2: `b1be1504c0a8bda6a75ec0eac43de7ea6a0a3ac1f00e1922c63d9111b58c8b0f`

The initial PAL 28-cell experiment was rejected by the exact
geometry gate when the recorder emitted 1280×480. The fixture
was changed to the documented 30-cell PAL mode before replay,
rather than permitting a crop. A cloud executor transport loss
interrupted one preliminary combined replay; the final region
runs independently verified the cases.

Replay, using the verified CA5b extraction above:

```sh
LD_LIBRARY_PATH="$PWD/md-host/mednafen/usr/lib/x86_64-linux-gnu" python3 -B kernel/rocknix/tests/test-conformance-ca5-timing.py --mednafen "$PWD/md-host/mednafen/usr/games/mednafen"
```

The optional `--region U` or `--region E` runs one regional subset.
No cartridge binary or capture is stored in the repository. Default
without Mednafen reports facility skip 77.

**Remaining:** exact scanline/cycle timing, IRQ/DMA and real
birdOS-pinned core parity and device timing are not established.
