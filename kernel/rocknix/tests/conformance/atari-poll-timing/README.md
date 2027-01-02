# CA10h — Atari 7800/Lynx ordinary controller polling cycle gaps

**Host independent CPU instruction-cycle witness, not machine timing.**
Four original passive input payloads (two A78 v3 linear cartridges and
two Lynx BLL/BS93 direct RAM objects), with identical ordinary polling
logic but two delay-loop layouts, run in the pinned standalone py65
NMOS 6502 and 65C02 implementations. The original encoder, payload
and analytical oracle are CC0. No commercial ROM, BIOS, signature,
save/state file or hardware. No I/O register is ever written.

The program reads SWCHA (7800) or Suzy JOYSTICK (Lynx), stores each
ordinary sample to disposable RAM, then delays its next poll using
a counted DEX/BNE loop. The input model supplies named neutral and
direction states, translated independently from the oracle's explicit
expected register bytes. Nine exact samples are kept in RAM per payload.
The two layouts isolate a real CPU timing difference affecting polling:
the loop is placed wholly within a page in one variant, and its taken
back branch crosses a 256-byte page in the other. The instruction count
and logical input samples remain identical.

The independent cycle oracle is based on MOS and WDC timing tables:
LDA absolute=4, STA absolute=4, LDX immediate=2, JMP absolute=3,
DEX=2, BNE=2 final / 3 taken same-page / 4 taken page-cross.
The two JMPs plus the previous read/store give a read-start-to-read-start
interval of 15+5N cycles (same page) or 14+6N (cross page).
Loop counts are 1,2,17,64,128,255,17,1. Independent literal vectors:

| Layout | Expected eight gaps |
|---|---|
| Same page | 20,25,100,335,655,1290,100,20 |
| Cross page | 20,26,116,398,782,1544,116,20 |

The CPU's own processorCycles count records the start of each polling
instruction, not the exact physical bus strobe. The fixture verifies
exact observed cycle timestamps, values, RAM addresses and total
cycles through the terminal JMP. It doesn't implement a CPU itself.

This is intentionally not a device-time proxy. Atari's 7800 manual
specifies 1.79 MHz normal CPU operation, reduced to 1.19 MHz during
RIOT/TIA accesses, and separately describes MARIA DMA halts. The
stand-in neither introduces this slowdown nor asserts it is negligible.
Lynx Mikey/Suzy arbitration, CPU memory access timing and video DMA
are similarly outside scope. No real polling cadence or console cycle
alignment is inferred from cloud elapsed time.

## Reproduce

From repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-atari-poll-timing.py --fixture-only
```

No assembler needed. The optional independently implemented CPU is
the same pinned BSD py65 1.2.0 wheel as CA10f/g:
[official release metadata](https://pypi.org/pypi/py65/1.2.0/json),
[upstream source](https://github.com/mnaberez/py65). In disposable scratch:

```sh
curl --fail --location --output py65-1.2.0-py2.py3-none-any.whl 'https://files.pythonhosted.org/packages/f6/3d/7171f8401bb3cf058d233af314d3e314a348488bd22b2143b3591566a172/py65-1.2.0-py2.py3-none-any.whl'
printf '%s  %s\n' 8e51f149647f2c2b44e5eb54350057771ccaef97f5f3d593fa3737e44c1ce4b7 py65-1.2.0-py2.py3-none-any.whl | sha256sum -c
```

From repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-atari-poll-timing.py --py65-wheel /path/to/py65-1.2.0-py2.py3-none-any.whl
```

The test checks the digest before direct wheel import. Optional
`--out DIR` writes a new directory with four original payloads and
their expected cycle/value CSVs; no-witness default returns 77.

January 2, 2027: two independent processes each executed four payloads.
Both CPU implementations executed 1,015 instructions per variant,
2,560 cycles same-page and 3,037 cycles cross-page, exactly 477 extra
cycles as expected. All 32 read intervals, 36 timed register reads and
36 stored RAM bytes per process matched. All eight output files were
byte-identical across processes. Fixture-only passed and default
without CPU correctly returned 77. Payload SHA256:

- 7800 same: `74ad6e8258f0e7b9122a0db65c86f5f667803994c0f88cdf9869a791cc712dcb`
- 7800 cross: `630190f1e4c7a4866c61e7d0fdc66aa7b5c7dd83bd8ed67d25a959e2bd82691a`
- Lynx same: `3da6259357b40b0cc823fb3c4cdd85d3af8c12c6cfb5664f19a7c78e28c13201`
- Lynx cross: `fb2d3f7a8f92f2fd85eda9f805408d687f8a3cd28d1a11b6cb70d80634aee2d6`

Exact birdOS full emulator, real machine/BIOS and physical timing
validation remain held; no hardware access was attempted.

## Primary technical references

- [MOS MCS6500 Programming Manual, January 1976](https://www.bitsavers.org/components/mosTechnology/6500-50A_MCS6500pgmManJan76.pdf)
  (relative branch timing PDF p.80 and instruction cycle tables).
- [WDC W65C02S datasheet](https://www.wdc65xx.com/wdc/documentation/w65c02s.pdf)
  (instruction timing/addressing tables).
- [Atari 7800 Software Guide](https://7800.8bitdev.org/index.php/7800_Software_Guide)
  (RIOT/TIA clock change and MARIA DMA timing).
- [Original Handy hardware address documentation](https://www.monlynx.de/lynx/hardware.html)
  (Suzy polling input register values).
