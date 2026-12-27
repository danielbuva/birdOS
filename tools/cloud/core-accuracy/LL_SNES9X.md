# LL batch 4: Snes9x source-only hold (analysis)

**Held, no new core build or diagnostic execution.** Owner [LL](https://github.com/danielbuva/birdOS/issues/5#issuecomment-8118600472).
Measured source review on main `c935b6b36bb622f6aa3865a3425a72f3c481c2da`.
The provider [libretro/snes9x](https://github.com/libretro/snes9x)
pin is `5a40cd5514e63e691e39141d64267798357a1424`,
tree `da40b84a5d1d8c6d0b3094ef185bb56e7ad5ba67`.
Actual provider HEAD was
[`af870e0e46e02c64818d02db221040cc06d4aafc`](https://github.com/libretro/snes9x/commit/af870e0e46e02c64818d02db221040cc06d4aafc),
tree `030101bf921df47af1f8a36fc07691e4d58e0e9e`.
The upstream commit subject describes DSP-1 byte handler and
projection speed changes. No accuracy or timing effect was
measured.

Both immutable trees were first fetched using a shallow,
blob-filtered metadata-only operation: pinned one commit/97
trees and upstream one commit/33 trees, zero blobs each.
The exact [main source license](https://github.com/libretro/snes9x/blob/af870e0e46e02c64818d02db221040cc06d4aafc/LICENSE#L168-L200)
is identical at both refs, SHA-256
`70efeee282d82a6e9d26aeed5466d08c632369858371dc6a4644c8dcedc2be78`.
It permits noncommercial use and copying with notices, and
states personal-use and commercial-use restrictions. It is
not an unrestricted open-source license or evidence of rights
to separately owned hardware firmware.

A subsequent sparse text-source selection intended to exclude
GUI media, test payloads and unneeded libraries fetched 171
pinned and 184 upstream source/build/license blobs. The
selected-path audit then identified a file named
`apu/bapu/smp/iplrom.cpp` at both refs, identical Git blob
`a2ade89d948e91ac13ad2bce9e9c1e57ea7b0fe5`. The ordinary
source-extension selector included that path. The license
identifies emulator code authors but does not independently
establish the provenance or permission for any embedded IPL
firmware. This path triggered a hold. No such possible
firmware content was opened, used to build, loaded or replayed.
Both named sparse source clones and path lists were deleted.
No full mixed repository archive was acquired.

Do not assert the file is necessarily protected hardware
firmware solely from its name. Nor assume emulator source
licensing clears it. A later exact-core comparison needs
primary independent provenance for the implementation and
a permitted input path. No substitution, patch or bypass was
attempted, and no old or new core correctness result follows
from this source review.

The three existing original author diagnostic rows remain
the coverage intended for a lawful later comparison:
65c816 full, basic and SPC700. Earlier
[wide results](WIDE.md) and the
[previous contained proposal](FAILURE_ANALYSIS.md) document
historical evidence. This review neither repeats those
runs nor changes their classifications, production pins,
recipe, or proposal status. No claim that upstream fixes
either prior CPU failure is supported. Keep this family
explicitly held instead of filling the gap with a synthetic
pass. No game, BIOS, firmware, music, binaries or production
release artifacts are included in this report.
