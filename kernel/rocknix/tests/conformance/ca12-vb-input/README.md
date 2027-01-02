# CA12e: original Virtual Boy controller witness

**Host evidence, January 2, 2027 (native Debian stand-in, not the selected
birdOS build).** Reuses the original CA12a stereo raster, cartridge emitter,
and public Libretro adapter. An optional cartridge program enables ordinary
hardware pad reads with the pad interrupt inhibited, polls the completion
bit, and reads the low and high controller latches. Each of the 14 button bits
gets a 4 × 4 marker in a previously blank region, updated in both framebuffers
per eye; low battery and the controller-presence indication are intentionally
not drawn. The normal static video and audio adapter behavior remains unchanged.

A separate oracle maps the RetroPad IDs to hardware marker positions;
it does not decode the ROM, inspect core internals or infer expected button
positions from successful replay. It compares the entire logical stereo
raster for each checkpoint, including unpressed button cells and the original
background. There are 13 checkpoints: neutral, A pressed and held, adding
up, releasing A, changing to left+B and holding, releasing both, L+R,
Select+Start, down, right, and neutral again. Each checkpoint is after eight
ordinary frame calls, not an asserted input latency bound. Duplicate held
and neutral checkpoints must have identical native frame bytes.

## Run

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca12-vb-input.py --fixture-only
python3 -B kernel/rocknix/tests/test-conformance-ca12-vb-input.py --core /path/to/mednafen_vb_libretro.so --core-sha256 7d2ef63880fafad975be29dc06253e7cce30490ffa125160af19a69318c39d41
```

Without either option, the fixture checks complete and the native gate exits
77 explicitly. The second command uses the authorized Debian stand-in described
in [CA12a](../ca12-vb-video/README.md); follow its exact package/hash procedure.
No downloaded package, binaries, ROM or asset belongs in the repository.

## Matched host results

- Two separate 131,072-byte ROM constructions matched exactly (SHA256
  `7281dddd7c154a4ce41f57d673da82678bcd883a6de3f5ac33cfc748953202b4`).
- All 4,472,832 independently expected per-eye logical shade placements
  matched: 13 checkpoints × 2 initializations × 2 eyes × 384 × 224 pixels.
- Full native checkpoint image bytes matched across two initializations.
  Concatenated native image sequence SHA256
  `ec09476b54753f04302f1e5c85417fe6fc9b2e78ca301e85404e535f3fa4c176`.
- Original CA12a static video test also reproduced its previously recorded
  native image and 344,064 exact shade placements.

- Original CA12c audio replay also still passed all 28 cases across 56 fresh
  runs, totaling 5,894,840 stereo PCM frames.

Public technical references: [hardware controller register
map](https://github.com/tompko/virtualboy/wiki/hardware_game_pad) (source
developer documentation, edited May 2, 2020); [Beetle VB public
controller mapping](https://docs.libretro.com/library/beetle_vb/#controller-tables);
[Libretro API](https://github.com/libretro/RetroArch/blob/master/libretro-common/include/libretro.h);
[V810 instruction encoding](https://files.virtual-boy.com/download/978644/u10082ej1v0um00.pdf).
The program uses original machine instructions and raster only.

Limits: this is not controller electrical timing, instantaneous first-frame
response, right-pad analog/digital mapping, simultaneous transition ordering,
actual input hardware or birdOS-specific provider behavior. No commercial
content, firmware, BIOS, real saves, user data or device was involved.
