# CA10g — Atari Lynx ordinary controller samples

**Host fixture and independent CPU stand-in only.** An original 65C02
RAM-loaded BLL/BS93 homebrew object (entry at 0200h) samples Suzy JOYSTICK
(FCB0h) and the pause bit of SWITCHES (FCB1h). It writes four successive
records into disposable RAM at 0400h..040Fh, each containing the raw
joystick mask, pause level, newly pressed joystick bits and newly released
joystick bits. The CPU calculates edge masks from the previously recorded
sample using AND and EOR. No hardware register is written, orientation
isn't changed, and no commercial cartridge, BIOS, signature, save/state
file or third-party asset is provided. The original encoder, object and
analytical expectations are CC0.

The 23 ordinary states include neutral, all four cardinal and four diagonal
directions, both individual fire and option buttons, simultaneous fire
buttons, simultaneous options, pause alone and normal mixed inputs.
Dangerous or contradictory combinations are unnecessary and not used;
Pause+Option combinations, which have game-level orientation/restart
conventions, are explicitly excluded. The sequence for each case is neutral
→ press → hold → release, with an independent explicit expected raw mask
in both normal and reversed directional mappings. The CPU also masks
away the two unrelated cartridge-line status bits; the stand-in tests them
at two reported levels without accessing cartridge hardware. Actual
physical orientation changes, device-specific key repeat, debounce, pause
handling and system/game workflows are outside this narrow fixture.

The public original Handy hardware address list specifies orientation
dependent D7–D4 direction mapping, D3/D2 option buttons, D1/D0 inside/
outside fire buttons, and separate pause D0 at FCB1h. The adapter
constructs independent line levels based on named controls in connector
order. The expected recorded raw and edge masks are declared independently
in the oracle. The CPU's exact register-read sequence and its actual
ordered RAM write bytes must match.

## Reproduce

From repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-atari-lynx-input.py --fixture-only
```

The small opcode encoder needs no assembler. The optional independent
65C02 CPU is the same pinned BSD-licensed py65 1.2.0 wheel as CA10c.
[Official release metadata](https://pypi.org/pypi/py65/1.2.0/json)
and [upstream source](https://github.com/mnaberez/py65).
In disposable scratch only:

```sh
curl --fail --location --output py65-1.2.0-py2.py3-none-any.whl 'https://files.pythonhosted.org/packages/f6/3d/7171f8401bb3cf058d233af314d3e314a348488bd22b2143b3591566a172/py65-1.2.0-py2.py3-none-any.whl'
printf '%s  %s\n' 8e51f149647f2c2b44e5eb54350057771ccaef97f5f3d593fa3737e44c1ce4b7 py65-1.2.0-py2.py3-none-any.whl | sha256sum -c
```

From repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-atari-lynx-input.py --py65-wheel /path/to/py65-1.2.0-py2.py3-none-any.whl
```

The test checks the wheel digest before direct import; no installation is
needed. Optional `--out DIR` writes a new directory with the generated
BLL object and expected CSV. Default without CPU witness returns 77.

January 2, 2027: two independent process runs each passed 92 cases (23
states × two preselected orientations × two unrelated signal levels),
368 control samples, 736 exact register selections and 1,472 actual
ordered CPU RAM field comparisons. Both generated BLL/CSV files were
byte-identical. Object SHA256
`e48af81d5776bb7b884863a670c00e3904e95de1ff27f93a48b05eadbcb38251`.
Fixture-only passed and default returned 77.

Full console replay remains held, consistent with CA10c. No legally
provided proprietary Lynx boot ROM or approved exact birdOS full core
was available. No actual Lynx/Suzy behavior or device timing is claimed.

## Technical references

- [Handy hardware addresses, Suzy JOYSTICK and SWITCHES](https://www.monlynx.de/lynx/hardware.html):
  original documentation transcription, orientation and raw input lines.
- [Atari Lynx Owner's Manual](https://oldcrap.org/wp-content/uploads/2024/06/atari-lynx-i-user-manual.pdf):
  ordinary controls and game-level Pause+Option conventions.
- [cc65 Lynx documentation](https://cc65.github.io/doc/lynx.html) and
  [BLL header](https://github.com/cc65/cc65/blob/master/libsrc/lynx/bllhdr.s):
  ordinary direct RAM object format, no cartridge authentication.
- [Mednafen](https://mednafen.github.io/documentation/lynx.html) and
  [Beetle Lynx](https://docs.libretro.com/library/beetle_lynx/):
  separate full emulator BIOS requirements.
