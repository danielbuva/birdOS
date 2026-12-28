# LL batch 7: arqGBA same-pin source-only hold (analysis)

**Held, no native build or diagnostic execution.** Owner [LL](https://github.com/danielbuva/birdOS/issues/5#issuecomment-8118600472).
Latest verified birdOS main `c935b6b36bb622f6aa3865a3425a72f3c481c2da`.

The alternate GBA provider [Arqulation/arqGBA](https://github.com/Arqulation/arqGBA)
root pin and actual observed provider HEAD are both
`06ce1ec11cfb9dccd05b7ca287f622b181f3310a`, exact tree
`3d42ece3e4241860fa6f58c0d785e472c1684494`.
An unchanged upstream root is not a newer-version comparison.
The meaningful proposed comparison is the exact current
birdOS patched recipe against the raw identical provider
revision and the same nested pinned dependency.

That dependency, [Arqulation/arqulators](https://github.com/Arqulation/arqulators),
is locked in birdOS at `ff0bf482daabb1fe4439c324e0b5d67ee6b1a89b`,
exact tree `10b9d2afe8ad53a7fc594ec868afc2c26e13fc08`.
Actual observed nested provider HEAD is different:
`2c65613d63065817e6be87bdd39f60dc87d0ccea`.
Using that independently moving nested HEAD would not be a
same-input control. It was not materialized.

Shallow Git metadata-only fetch gave one root commit and
30 trees, and one nested commit and 137 trees, zero blobs
in both cases. Root metadata includes a BIOS implementation
directory with sound, startup and splash source paths, and
a generated-looking `src/bios-image.c`. The presence of such
paths is not proof of protected firmware, nor evidence of
independent redistributable replacement provenance. Exact
primary license, authorship and asset provenance must be
established before acquiring those blobs.

The command to inspect only LICENSE, README and CMakeLists
text was interrupted during cloud reconnection before starting.
One exact reattach preserved both metadata-only repositories;
a local check showed no license/readme files or content blobs.
No repeated acquisition or alternative access followed.
Both named metadata repositories and manifests were removed.
No BIOS, boot payload, splash, music, other bundled asset,
binary or test program was accessed for this batch.

The existing four MIT original jsmolka GBA diagnostics
(ARM, Thumb, memory, SRAM) remain the intended author oracles
for a later authorized arqGBA comparison. Use the existing
observer, with only documented provider-specific options;
do not treat a failed or unsupported BIOS setup as a CPU
failure. The active recipe includes ARM-oriented CRC32 and
other changes, so a native comparison may be unsupported.
No port, workaround, code change or patch activation was
attempted. No accuracy, compatibility or performance result
can be inferred from this held source review.
