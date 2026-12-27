# LL batch 8: PicoDrive source-only hold (analysis)

**Held, no new native build or diagnostic execution.** Owner
[LL](https://github.com/danielbuva/birdOS/issues/5#issuecomment-8118600472).
Latest verified birdOS main `9eb5342b48a8f9d1dba4fd56a680f61b6d305b57`.
The actual [libretro/picodrive](https://github.com/libretro/picodrive)
pin is `c4332d608c1005a46ce51236ade9894e0d32e52b`; the
successful live provider HEAD lookup returned
`dbdec263599e9aed2a845899ee7e2c32ee74ef0c`.
The root ref differs; the source trees and their licenses
were not independently materialized in this attempt.

The exact birdOS lock also names these nested inputs:

| Destination | Repository | Pinned revision |
| --- | --- | --- |
| pico/sound/emu2413 | digital-sound-antiques/emu2413 | a2dfc20ff507e4fd075cd325620bcea655e2c1f7 |
| pico/cd/libchdr | irixxxx/libchdr | e62ac5995b1c7ef65ece35293914843b8ee57d49 |
| platform/common/dr_libs | mackron/dr_libs | dd762b861ecadf5ddd5fb03e9ca1db6707b54fbb |
| platform/libpicofe | irixxxx/libpicofe | c3031dbfda557f7058756583b329b59ea92a72dc |

No nested input was fetched for this review. A valid future
comparison needs immutable dependency identity as well as the
root pin, explicit source and asset provenance, and ordinary
supported native build flags.

The root metadata-only fetch was interrupted during cloud
reconnection. The execution tool reported disconnected
transport and a recovery timeout. One exact cloud reattach
preserved the named workspace; a local check found no
FETCH_HEAD or objects for the pin and no initialized upstream
repository. No repeat network request or alternate route
was attempted. Both named partial directories were removed.
No provider blob, firmware, BIOS, asset, test program or
binary was accessed for this batch.

The two existing licensed Mega Drive author probes documented
in [LL_GENESIS.md](LL_GENESIS.md) are feasible candidate
oracles for a future PicoDrive comparison: 68k opcode sizes
and TH/pad behavior. The present review has no such result
and does not attribute any difference to the upstream provider.
No recipe, production pin, test criterion, core implementation
or release changed. Keep this held rather than treating the
absence of a measured failure as a pass.
