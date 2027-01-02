# CA10e — original Atari 2600 joystick input witness

A source-local original 4 KiB 6502 cartridge samples RIOT SWCHA ($0280,
SWACNT configured as input) and TIA INPT4 ($0C, neither trigger-latch nor
paddle-discharge VBLANK bits set). Direction bits 4/5/6/7 correspond to
Up/Down/Left/Right; fire is INPT4 bit 7. All are active-low. During VBlank
it records the two sampled bytes and selects a color for each of five
full-width 32-line bands; the last 32-line band is a fixed green reference.
That makes the resulting 160×192 logical picture entirely determined by
ordinary player 0 control states, independent of an emulator. The source
uses the existing CA10a `Code` emitter and image comparison only; the new
oracle directly maps names to screen rows, without reading the ROM. No
external game, artwork, BIOS, save, or other user data.

Facts from Atari Steve Wright's [Stella Programmer's Guide (1979)](https://atarihq.com/danb/files/stella.pdf),
printed pp. 1 and 3–6 (frame timing), pp. 18–21 (input ports) and p. 42
(TIA address summary). The emulator interface uses the documented
[Stella 7.0 debugger](https://stella-emu.github.io/docs/debugger.html)
`joy0Up/Down/Left/Right/Fire`, `frame`, and `saveSnap` commands. Commands
set electrical line values 0 for asserted and 1 for released; a control
trial of the opposite polarity rendered the complementary pin state, as
expected for active-low pins. No emulator-internal access or modifications.

```
python3 -B kernel/rocknix/tests/test-conformance-atari2600-input.py --fixture-only
```

Two independently generated ROM files match exactly; reset vectors, ROM
length and the two known sample instruction sequences are checked. Expected
rasters have the exact count of pixels for each digital class across all
16 states. A fixture-only pass does not execute the CPU.

## Native host stand-in — 2027-01-02

Use the exact Debian GPL Stella 7.0 executable documented in
[CA10a](../atari2600-video/README.md), not a pinned birdOS core. Download
and verify the same package in disposable scratch, then:

```
python3 -B kernel/rocknix/tests/test-conformance-atari2600-input.py --stella /path/to/stella/usr/bin/stella
```

The original verified Debian package SHA256 is
`f5ced781bcd3ce0b5cd40a5808effe8c05cd05816b6d1ca64289d8685cfefac9`;
executable SHA256 is
`251afb191f453a1b4272a0c6d37c5ca74e0c28c11cb687e31c18a906032a4131`.
No package or generated ROM is stored in Git. Default without the
explicitly selected executable exits 77 after host fixture checks.

Both fresh emulator processes passed a sequence of 16 controller states
(all five independent buttons, a held repeat, direction/action combinations,
non-opposing diagonal changes and release to neutral). Initial warmup of
eight frames and four frames per requested state provide settled complete
pictures; this does not claim exact transition time or one-frame latency.
The script sets every ordinary pin at every checkpoint. It uses two
isolated temporary home/config and snapshot directories, SDL dummy
video/audio, and only the documented debugger's generated TIA screenshots;
not a screenshot of a debugger window. The captured filename and mtime
provide order; exactly 16 independently readable snapshots are required.

- ROM SHA-256: `351dbe9d19e72b1554568d2ae8dbda332423461957ff0994bf8234a1afd83331`
- 32 held/changed/released observations, **983,040 logical pixel positions**;
  horizontal doubling and all blank border pixels also checked.
- Common palette bijection 0/1/2/3 to `(0,0,0)`, `(194,61,60)`, `(55,61,193)`,
  `(61,151,60)`; exact repeated native RGB, no physical analog claim.
- Both complete combined RGB captures SHA256
  `fa075c829844596195c3c934d1da477cc2adff64db8c40e79be51539a3684f97`.

Actual independently packaged emulator software host evidence only; no
birdOS-pinned runtime, device latency, opposing directions, second port,
paddles, trigger latch, switches or exact TIA cycle-timing coverage.
