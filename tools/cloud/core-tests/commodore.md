# Commodore diagnostics

`python3 commodore.py DIR` emits original tokenized BASIC PRGs and prints the
required input/model core options as JSON. No ROM, disk image, font, sample, or
other data is imported. The BASIC code uses the firmware supplied by the core,
as any normal application would. It does not replace firmware.

| Core | PRG load address | Model | Tone hardware |
| --- | --- | --- | --- |
| vice_xvic | 0x1001 | VIC20 PAL, no expansion | VIC oscillator |
| vice_xplus4 | 0x1001 | PLUS4 PAL | TED voice 1 |
| vice_x128 | 0x1c01 | C128 PAL, VICII, GO64 disabled | SID voice 1 |
| vice_xpet | 0x0401 | 4032, 40-column | VIA CB2 speaker |

The READY screen says PRESS A, displays eight rows of reverse-character
checkerboard, and begins an isolated tone (low volume where programmable). Send only RetroPad A,
mapped as `vice_mapper_a=RETROK_SPACE`, after it settles. The second picture
says A RECEIVED, has the inverse checkerboard and a changed diagnostic tone;
it remains latched on release. No-input and A-only trials must be independent
and compared with actual pixels, not just a successful content load or
palette cardinality. A stable initial image plus nonzero PCM in both stages
and changed picture after A are the acceptance checks. Do not mistake disk
drive audio for the diagnostic; measure audio after the READY picture.

**Host structure:** generator verifies load addresses, all linked line
pointers, terminators and exact tokenized line payloads. See the separate host core execution evidence below; handheld validation
remains outstanding. Existing `core-try.py` defaults to
tapping A and Start together, does not override mapped A, and does not observe
individual audio sample callbacks; it can show load/picture, but cannot
establish A-only behavior. A companion option-aware run is required.

Reference: upstream VICE pin 91d0d4d884acd44b5240dfcdbd8bdc2f0f757dfd,
`libretro/libretro-core.c` lines 2405–2570 (models), 4422–4429 and
7342–7347 (A mapping); `vice/src/pet/petvia.c` 161–200 (VIA shift
clock); machine-specific Makefiles list their ordinary embedded system-file
loader, and `vice/src/sysfile.c` 237–241 tries it first. No external
firmware import was attempted; all host trials used an empty SYS directory.

## Host results

Source archive 91d0d4d884acd44b5240dfcdbd8bdc2f0f757dfd verified against
locked SHA256 bb2d86206c7890fe036be79ecbf75cb83051e01ecf6b5b140f4950c0e6304356.
Build: GCC 14.2.0, make -j7 platform=unix EMUTYPE=xvic/xplus4/x128/xpet,
clean object tree between builds, default embedded firmware path. All four
standard core-try runs loaded. Companion runs each used 1,000 frames,
A only at frame 600 for 12 frames versus an independent no-input control.
Every specified option was read and accepted, both audio callbacks monitored,
and both final pictures visually examined. All displayed the original title,
PRESS A or A RECEIVED, and the appropriate pattern.

| System | Control stable from | A first changed frame | A static from | PCM positive edges before → after (samples per window) | Strict result |
| --- | ---: | ---: | ---: | --- | --- |
| VIC-20 | 155 | 602 | 606 | 96 → 145 (48,000) | pass |
| Plus/4 | 107 | 602 | 610 | 875 → 1,481 (48,128) | pass |
| C128 | 269 | 603 | 613 | 243 → 363 (47,872) | see startup issue |
| PET | 154 | 604 | 606 | 514 → 1,010 (48,128) | pass |

No-input and A-only runs agree from each settled start through frame599,
though some boot pictures varied between independent processes. The
pictures remain static in their respective final states. Tone edge counts
were measured in stable windows 500–549 and 850–899, not wall-clock
or hardware timing. Nonzero samples and changed edge counts prove the
diagnostic tones, not just incidental startup/drive sound.

C128 native mode delivers the actual picture, A response, and tone, but
the strict probe safely refuses one frame-0 geometry (856x288 XRGB8888,
pitch 1536, smaller than 856x4). Subsequent video is valid. Do not relax
the dimension check or label this a clean strict pass. No upstream core
changes are included.

Repaired 2026-12-26: `tools/system/vice-crop.patch` keeps the first picture inside
its canvas, and the same run then passes on a PC with no rejected frame.

The same patch mends the squashed picture seen on a handheld: the core starts on
the 80 column canvas and, without cropping, never sent the new size when it went
to 40 columns, so a 384x272 picture kept the 856x288 aspect (2.78, now 1.32).
