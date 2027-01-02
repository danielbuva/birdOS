# CA10a – Atari 2600 original playfield witness

Host fixture and independently packaged emulator evidence. A Python-only
emitter constructs four original 4 KiB NTSC 6502 cartridges. They use TIA
playfield writes on each scanline; there is no copyrighted game, BIOS, ROM,
asset, external assembler, or copied program. The artwork is elementary
geometry drawn in digital color classes: columns, a repeated diagonal stripe,
horizontal row boundaries, and markers. The right half can either repeat or
reflect the left half; both can use the ordinary playfield color or distinct
score colors. A separate mathematical oracle draws all 160×192 expected raw
color classes independently from the cartridge; a host decoder reads actual
three-byte row tables using documented serial bit order. It does not execute
6502 instructions. Reset/IRQ vectors and complete generated ROM and PGM
bytes are checked in two separate build directories. The source-local
instruction emitter resolves relative and absolute labels using only Python's
freely available standard library.

## Run

```sh
python3 -B kernel/rocknix/tests/test-conformance-atari2600-video.py --fixture-only
python3 -B kernel/rocknix/tests/test-conformance-atari2600-video.py --fixture-only --out /tmp/bird-original-atari2600
```

The `--out` directory must be absent; contains generated original `.a26` ROMs
and logical 160×192 `.pgm` images, never stored in Git. Without `--fixture-only`
or `--stella`, run the fixture checks and then exit 77 to distinguish absence
of runtime replay. `--stella` explicitly selects the open-source host
stand-in executable SHA-256 below; an optional Pillow installation reads
its PNGs. The command uses generated files only and a new isolated HOME and
SDL dummy video/audio per process, calls the documented debugger's `frame`
and `saveSnap` commands, and terminates its own paused disposable process
when a complete PNG is written. It does not modify an emulator or its build.

## Observed 2027-01-02: separate Debian Stella 7.0 host emulator

This is **not** a pinned birdOS core, not an ARM or TIA hardware execution,
and not a performance/analog color measurement. The upstream open-source
Stella implementation is distributed by Debian with GPL-2+ and other
component license notices. Obtain its exact Debian amd64 package from the
[official package](https://packages.debian.org/trixie/amd64/stella) or
[source page](https://packages.debian.org/source/trixie/stella), outside Git:

```sh
curl --fail --location -o stella.deb 'https://deb.debian.org/debian/pool/main/s/stella/stella_7.0+dfsg-2_amd64.deb'
echo 'f5ced781bcd3ce0b5cd40a5808effe8c05cd05816b6d1ca64289d8685cfefac9  stella.deb' | sha256sum -c
dpkg-deb -x stella.deb stella
python3 -B kernel/rocknix/tests/test-conformance-atari2600-video.py --stella "$PWD/stella/usr/bin/stella"
```

Package checksum was obtained from the existing official trixie amd64 signed
index (`Packages.xz` SHA-256 `be3d7d96a040eda0505c1808cccc67f183bbc05dff0842c50f88e6c396557412`,
matched to Debian `InRelease`, signature verified with Debian archive keyring
using `sqv`). The executable SHA256 is
`251afb191f453a1b4272a0c6d37c5ca74e0c28c11cb687e31c18a906032a4131`.
The headless GUI can emit display-size bounds warnings while its debugger
layout is clipped; the adapter uses the separately saved TIA image, not a
screen/window grab.

| ROM | SHA-256 | Logical pixel SHA-256 |
|---|---|---|
| repeat | `1e0f040b14b7b6d1228b613f6f6acd35a9329e543e550d3249edfcf43052a4f2` | `613be46815d96f6b18951c5d20792b1fe4ab169817ec43bbc7cca1c56e4d3439` |
| reflect | `a39aab986307e7b8a47910a0f25971569d3d3f6e6cda1d3965fc55bdf66849a3` | `1d3d83c5bc4517a0e211fa1ea450bfc7c615993c306a5b471ad3a83ee0e09384` |
| score | `facf04d48b3073366f4bc57f3a5fd48a10eb10e317ad16f277e34426858bf53d` | `c5dba98a3e2a2b49975fd84ca9068ae089ce7d07981a0ad8a0bac063d0c47a97` |
| reflect-score | `a255b1c86f2ab9dc0608c0c061b7439061652be5637d04d3fe4c942993ab001c` | `a858ef49225f29813e1423d123c5982e70892b2c94368f3d9cc5cc3ad4949f2e` |

Host: four original reproducible ROMs, 122,880 expected/decoded pixels.
Stella: eight fresh independent processes, 245,760 visible color positions
agree with the independent raster; each horizontally doubled pixel pair is
also verified, and the 14 upper / 22 lower rows of the 320×228 debugger capture
are entirely blank. The shared bijection from logical color classes 0–3 to
native RGB is fixed throughout each test; a different color placement or
collapsed classes fail. Both processes for each scene return identical RGB
bytes. A global RGB permutation is not detected by this test. The actual
observed palette is `(0,0,0)`, `(194,61,60)`, `(55,61,193)`, `(61,151,60)` in
logical class order; no physical DAC or display claim.

The program schedules the nominal NTSC frame from 3 sync, 37 blank, 192
visible and 30 overscan lines using WSYNC. The test checks the finished
picture, not the independent elapsed hardware time; exact raster transition
cycles, alternate video standards, players/missiles/ball and their size,
priority/flip/collision modes, audio, controls, save memory (where supported),
state-round-trip and timing require later work. No actual handheld, pinned
birdOS runtime, commercial game or live user data was used.

## Sources

- Atari, Steve Wright, [Stella Programmer's Guide (1979)](https://atarihq.com/danb/files/stella.pdf), especially printed pp. 1, 3–6, 39–40: nominal frame protocol, WSYNC, 4 color clocks per playfield bit and PF0/1/2 ordering, CTRLPF reflect/score modes; pp. 4–10 color and object registers. Described facts used to write an entirely new program, not copied source.
- [Stella project](https://stella-emu.github.io/) and [official debugger manual](https://stella-emu.github.io/docs/debugger.html), startup script and `frame`, `saveSnap` commands.
