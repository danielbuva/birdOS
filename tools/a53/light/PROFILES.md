# Where the six cores spend instructions

The [lab](README.md) ranks the ten most expensive functions in each of two
runs per core. Each column gives **rank and share of modeled cycles** for
the original recipe at `683446854`. A dash means the function fell outside
that run's top ten. A function that ranks in both runs gets one row.
See [the counts](RESULTS.md) for the means, largest frames and first pictures.

Use `measure.py` with 120 frames of warmup and 24 counted frames on each
`Frame` cartridge. The text above each table gives the two arguments for the
second run. Those short intervals include startup on some tests. For example,
the Thumb diagnostic spends most of its first 20 frames in ARM code. The
[accuracy checks](../../cloud/core-accuracy/) run separately to their
verdicts. Neither the diagnostics nor the training programs tell us how
often a path runs in someone's library.

The model starts each window with empty caches. It uses the cost of reading
consecutive lines from the same row of memory. It charges each instruction
to the preceding symbol in that binary, including any code the compiler
put inside it. The tables shorten names and omit compiler suffixes. A
library outside the core counts toward the total, but has no rank here.
Small shares can change with code layout. These estimates guide experiments.
Only a timed run can establish which version takes less processor time.

## What changed in the model

A negative percentage means fewer modeled cycles with all switches on.
The last two columns count first-level cache misses in the 24-frame
training window.
Each cache holds 32 KB. These are model predictions for the whole run.
A change in the total cannot identify which array or instruction caused it.

| System | Frame, model cycles | Diagnostic, model cycles | Data misses, old → new | Instruction misses, old → new |
| --- | ---: | ---: | ---: | ---: |
| Game Boy | -35.69% | -42.97% | 35,195 → 39,798 | 2,468 → 2,753 |
| Game Boy Advance | -14.42% | -10.11% | 104,500 → 102,333 | 199,869 → 387,461 |
| NES | 0.02% | 0.09% | 199,983 → 200,264 | 2,474 → 1,878 |
| SNES | -9.47% | -27.98% | 439,508 → 439,173 | 112,764 → 69,029 |
| Mega Drive | -8.94% | -6.06% | 179,430 → 153,363 | 4,618 → 21,729 |
| PC Engine | -16.24% | -28.19% | 83,397 → 80,332 | 841 → 839 |

## Game Boy

The second run uses `cgb-acid2.gbc` with `24 60`.

| Frame | Diagnostic | Function | Why it takes work |
| ---: | ---: | --- | --- |
| 1 · 36.75% | 1 · 42.35% | `blipper_push_samples_fixed` | Both channels scan every input sample again to find changes. |
| 2 · 28.21% | — | `blipper_push_delta_fixed` | Each change updates 32 neighboring filter taps at a phase set by the clock. |
| 3 · 10.78% | — | `M3Loop::doFullTilesUnrolledDmg` | Whole tiles still need bit expansion, palette reads and pixel stores. |
| 4 · 7.12% | 3 · 10.16% | `PSG::fillBuffer` | A running sum turns changes into samples, including long runs of silence. |
| 5 · 4.01% | — | `Channel4::update` | Each noise step depends on the last shift register value. |
| 6 · 2.08% | 4 · 2.66% | `M3Loop::plotPixel` | At an edge, the next color depends on sprite priority and transparency. |
| 7 · 1.49% | 5 · 2.57% | `M3Loop::Tile::f0` | The start of a tile tests the window, fetches the map entry and chooses the drawing path. |
| 8 · 1.08% | 9 · 0.97% | `M3Loop::Tile::f5` | The last dots check for a sprite or a window before each pixel. |
| 9 · 1.03% | 7 · 1.39% | `M3Start::f1` | Each row starts by fetching tile data until the scroll position lines up. |
| 10 · 0.94% | 8 · 1.35% | `blipper_read_fixed` | Reading the filter output carries a sum from one sample to the next. |
| — | 2 · 25.28% | `M3Loop::doFullTilesUnrolledCgb` | Color tiles add attribute, bank and palette reads to the tile loop. |
| — | 6 · 2.49% | `SpriteMapper::mapSprites` | Building the list for each row involves scattered sprite positions and heights. |
| — | 10 · 0.80% | `CPU::process` | Instruction dispatch follows the program counter and checks event deadlines. |

The original filter first adds up deltas, then searches the resulting
samples for changes. Passing the packed stereo changes directly preserves
the carry from one channel into the other. The new filter still has to add
all 32 taps for every audible change. It accounts for 55.1% of the new
training estimate, even though total work fell. A shorter filter would
change the sound.

## Game Boy Advance

The second run uses `thumb.gba` with `0 20`.

| Frame | Diagnostic | Function | Why it takes work |
| ---: | ---: | --- | --- |
| 1 · 16.66% | 3 · 21.52% | `ARMRunLoop` | Each step fetches the next instruction, checks the deadline and calls a handler. |
| 2 · 9.80% | — | `_ThumbInstructionMUL` | The training loop multiplies repeatedly. The operand also determines the emulated cycle cost. |
| 3 · 9.73% | — | `GBAVideoSoftwareRendererDrawBackgroundMode0` | The renderer reads the tile map, then the tile, then a palette entry before it can mix a pixel. |
| 4 · 8.30% | — | `GBALoad32` | A word read selects memory, accounts for waits and rotates unaligned data. |
| 5 · 7.87% | — | `GBAStore32` | A store selects a bank, writes the word and accounts for bus time. |
| 6 · 7.19% | — | `_ThumbInstructionLDR1` | A Thumb load computes an address, calls the bus and writes back the result. |
| 7 · 6.98% | — | `_ThumbInstructionSTR1` | A Thumb store computes an address and passes the value and cycle count to the bus. |
| 8 · 6.73% | — | `GBAMemoryStall` | The overlap with a previous fetch limits how many cartridge reads fit in a wait. |
| 9 · 6.09% | — | `_ThumbInstructionB` | Each taken Thumb branch refills the pipeline at the new address. |
| 10 · 5.27% | 2 · 25.06% | `GBASetActiveRegion` | Even a jump in the same region must handle idle detection, alignment and prefetch. |
| — | 1 · 28.16% | `_ARMInstructionB` | The short test spends much of this early interval repeating an ARM branch. |
| — | 4 · 5.69% | `GBAVideoSoftwareRendererDrawScanline` | Each line sets up the layers and writes the result, even during the startup display. |
| — | 5 · 4.31% | `GBAAudioSample` | The mixer advances the sound channels, mixes the sample queues and applies bias. |
| — | 6 · 3.37% | `GBAProcessEvents` | The next timer, display or sound event determines how long the CPU can run. |
| — | 7 · 2.72% | `_sample` | Each sound event fills a small batch, advances the queues and schedules more audio. |
| — | 8 · 1.55% | `_startHdraw` | Each visible line starts another timed drawing interval. |
| — | 9 · 1.32% | `_startHblank` | The end of each line updates status, triggers transfers when needed and schedules the next event. |
| — | 10 · 0.77% | `retro_run` | The outer frame loop checks input and delivers the picture and sound. |

The new Thumb loop accounts for 47.6% after the handler code moves into
it. Mode 0 drawing comes next at 11.4%. The two word accesses still cost
14.3% together. The 4,096 ARM targets need 32 KB of pointers. A 16 KB
version with offsets cost extra instructions on ARM programs. The model
predicts more instruction cache misses with the combined changes, a reason
to measure the two loops separately.

## NES

The second run uses `mmc5_multiplier_check.nes` with `0 72`.

| Frame | Diagnostic | Function | Why it takes work |
| ---: | ---: | --- | --- |
| 1 · 58.52% | 1 · 54.92% | `Ppu::Run` | The picture unit advances by dots with dependent fetches, shifts, masks and sprite tests. |
| 2 · 4.87% | 3 · 4.78% | `Ppu::EvaluateSpritesPhase1` | Each row scans sprite entries in order with separate tests for overflow. |
| 3 · 4.66% | — | `Cpu::Run0` | CPU dispatch and synchronization repeat for each instruction. |
| 4 · 3.78% | 4 · 3.97% | `Video::Renderer::FilterNone::Blit` | Turning indexed pixels into the output format reads one buffer and writes another. |
| 5 · 3.36% | 9 · 1.97% | `Apu::GetSample` | The mixer advances several channels before it can return a sample. |
| 6 · 3.10% | — | `Ppu::ChrMem::Access_Pattern` | Each tile pattern fetch depends on the selected graphics bank. |
| 7 · 2.88% | — | `Cpu::Abs_R` | An absolute read fetches two address bytes before the mapped read. |
| 8 · 2.39% | — | `Boards::Board::Peek_Prg_8` | The training loop repeatedly fetches program bytes through this cartridge bank. |
| 9 · 2.39% | — | `Cpu::op0xE6` | The loop increments a zero-page byte with a read, writes and flag changes. |
| 10 · 2.31% | — | `Ppu::Peek_2002` | Polling display status has to advance the picture unit and clear the right flags. |
| — | 2 · 7.13% | `Cpu::Run1` | The CPU loop also calls the board hook on this cartridge. |
| — | 5 · 3.41% | `Boards::Mmc5::Access_CRom` | The mapper resolves the current graphics bank for pattern reads. |
| — | 6 · 2.85% | `Boards::Board::Peek_Prg_E` | The diagnostic repeatedly reads program bytes in the upper bank. |
| — | 7 · 2.42% | `Boards::Mmc5::Hook_Cpu` | The board checks its counters as the CPU advances. |
| — | 8 · 2.27% | `Cpu::FetchPc8` | Fetching the next byte depends on the previous program counter. |
| — | 10 · 1.93% | `Boards::Mmc5::Access_Nt_CiRam_0` | A name table read must select the mapped video memory page. |

The same picture loop still accounts for 58.6% with the sprite change.
Finding the first opaque sprite helps when many overlap. It buys little
when the row is empty. The model is essentially flat on both programs.
The blit converts palette indices to pixels. Dropping that copy would
require a different consumer of the indexed picture.

## SNES

The second run uses `spctest.sfc` with `0 72`.

| Frame | Diagnostic | Function | Why it takes work |
| ---: | ---: | --- | --- |
| 1 · 26.40% | — | `DrawBackground` | Tile map reads lead to pattern and palette reads. Drawing also checks depth. |
| 2 · 15.91% | 3 · 11.18% | `SPC_DSP::run` | The sound processor clocks the voices and echo in a fixed sequence. |
| 3 · 13.22% | 2 · 13.59% | `SMP::enter` | The sound CPU dispatches instructions and keeps time with the main CPU. |
| 4 · 11.44% | — | `OpE6M1` | The loop increments an eight-bit memory value with a read, write and flag changes. |
| 5 · 9.52% | 5 · 6.45% | `SPC_DSP::voice_V9_V6_V3` | Several voice stages share this function, including interpolation and envelope work. |
| 6 · 8.01% | 4 · 6.92% | `retro_run` | The compiler places parts of the main CPU loop and the frame callbacks here. |
| 7 · 5.55% | — | `Op80E0` | The short branch in the training loop repeatedly changes the program counter. |
| 8 · 3.50% | — | `S9xDoHEventProcessing` | Horizontal events advance the line, check interrupts and coordinate transfers. |
| 9 · 2.70% | — | `DrawBackdrop16, no math` | Even a flat backdrop has to test the depth of pixels already on the line. |
| 10 · 1.24% | — | `SetupOBJ` | Sprite setup reads positions and sizes to decide which rows each object reaches. |
| — | 1 · 25.53% | `DrawBackdrop16, add` | The original path calculates the blend separately at each uncovered pixel. |
| — | 6 · 4.91% | `SMP::tick` | Sound CPU ticks update clocks and timers between instructions. |
| — | 7 · 3.81% | `S9xGetByte` | Each byte read needs an address map lookup and cycle accounting. |
| — | 8 · 3.75% | `S9xAPUExecute` | Keeping the sound CPU in step requires repeated clock comparisons. |
| — | 9 · 3.32% | `OpD0E0` | A conditional branch reads the displacement, tests flags and may change the program counter. |
| — | 10 · 2.60% | `Immediate16` | Fetching a two-byte operand advances the program counter and the emulated clock. |

When noise replaces the interpolated sample or a zero envelope discards
it, decoding and the voice clock still have to run. The fixed half-color
operations can avoid the 128 KB subtraction table. The backdrop can reuse
one result where the second screen contributes nothing. Rows that really
mix in the second screen still have to read it.

## Mega Drive

The second run uses `m68k_opcode_sizes.bin` with `0 72`.

| Frame | Diagnostic | Function | Why it takes work |
| ---: | ---: | --- | --- |
| 1 · 21.43% | 2 · 15.82% | `YM2612Update` | Every sample advances the FM operators. The old path also checked 24 special envelopes. |
| 2 · 17.24% | 4 · 11.23% | `render_bg_m5` | Drawing two planes requires tile fetches and a priority lookup for each pixel. |
| 3 · 15.82% | — | `m68k_op_addq_32_al` | The training loop adds to a long word in memory and updates the flags. |
| 4 · 12.86% | — | `z80_run` | The sound CPU repeatedly fetches instructions and accounts for cycles. |
| 5 · 11.76% | 3 · 14.03% | `m68k_run` | The main CPU fetches each opcode and dispatches through a table. |
| 6 · 8.81% | 5 · 6.54% | `remap_line` | Converting each line to screen colors reads indices and writes the output buffer. |
| 7 · 3.94% | 6 · 3.96% | `psg_update` | Tone and noise counters determine where the next output change falls. |
| 8 · 1.61% | — | `m68k_op_bra_8` | The loop branches back frequently and redirects the next instruction fetch. |
| 9 · 1.49% | 1 · 20.75% | `blip_add_delta` | A level change adds a filter response to several adjacent samples. |
| 10 · 0.67% | — | `sound_update` | Finishing a sound batch reads and combines the channel buffers. |
| — | 7 · 3.31% | `m68k_op_movem_32_er_aw` | Moving several registers to memory in one instruction still takes a sequence of bus writes. |
| — | 8 · 2.53% | `m68ki_read_16` | Each word read depends on the memory map and the address. |
| — | 9 · 2.38% | `m68k_op_cmp_16_pi` | The comparison reads a word, advances the address register and sets flags. |
| — | 10 · 1.93% | `m68ki_write_16` | Each word write has to find the mapped destination. |

Each of the two background priority tables covers 65,536 byte pairs.
The new path makes 16 choices at once and keeps the tables for the
remaining cases. Data misses fall while instruction misses rise.
The sound change avoids per-sample envelope tests only in batches where
all 24 special envelopes are off. FM synthesis still costs 20.2% of the
new training estimate.

## PC Engine

The second run uses `pce-pad.pce` with `0 72`.

| Frame | Diagnostic | Function | Why it takes work |
| ---: | ---: | --- | --- |
| 1 · 56.95% | 1 · 55.27% | `HuC6280_Run` | Each CPU instruction depends on the previous result, bank map and cycle budget. |
| 2 · 16.28% | 3 · 1.84% | `VDC_RunFrame` | Each line coordinates the CPU, interrupts and merging the layers. |
| 3 · 6.09% | — | `DrawBG` | Tile and palette data follow the map entry and scroll position. |
| 4 · 5.56% | — | `DrawSprites` | The original loop searches the entire sprite list on every row. |
| 5 · 5.22% | — | `BaseRAMRead` | A bank lookup and an indirect call precede a single byte read from work RAM. |
| 6 · 5.21% | — | `BaseRAMWrite` | The same indirection precedes a single byte write. |
| 7 · 1.92% | — | `PCEFast_PSG::UpdateOutput_Norm` | Each waveform change looks up two volumes and updates both channels. |
| 8 · 1.08% | 6 · 0.034% | `PCEFast_PSG::RunChannel<false>` | The counter may cross many wave or noise steps before the next event. |
| 9 · 0.70% | — | `PCEFast_PSG::UpdateOutput_Noise` | The old path checked the output even when a noise step left its low bit unchanged. |
| 10 · 0.48% | 4 · 0.40% | `Blip_Buffer_read_samples` | Producing stereo samples consumes the accumulated changes and advances the buffer. |
| — | 2 · 42.22% | `IORead` | The polling loop copied 32 handler addresses to the stack per read, 256 bytes on AArch64. |
| — | 5 · 0.077% | `retro_run` | Even the pad test has to report the frame, read input and send audio. |
| — | 7 · 0.011% | `PCEFast_PSG::UpdateOutput_Off` | Turning a channel off must account for its previous output. |
| — | 8 · 0.009% | `Blip_Synth_offset_resampled` | Placing a sound change at the correct time writes several filter taps. |
| — | 9 · 0.008% | `MDFN_GetSettingUI` | The frontend looks up a setting used during the frame. |
| — | 10 · 0.007% | `IOWrite` | The pad program periodically writes the device registers. |

On the pad test, keeping the table in one place cuts the share of
`IORead` from 42.2% to 17.3% with the switches on. The training program
spends more time in RAM instead. The two handlers for work RAM disappear
from its top ten. The CPU loop now includes those accesses. The mixer
can skip steps that leave the output unchanged, but still has to advance
the wave and noise generators.
