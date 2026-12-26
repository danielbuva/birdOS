# PipeWire ALSA quantum-growth wake correction (verified guest; proposed)

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

Current selected PipeWire is 1.6.12 (not previous 1.2.8), locked
archive SHA-256 21f8e48f8cd0eaf9ade514c5088c267317d2e99c947277841a8480e721147e23.
Applied all three selected Buildroot Bird patches (alloca/midi/tables)
with zero fuzz. [Upstream f0db3dd](https://github.com/PipeWire/pipewire/commit/f0db3ddb7ce17b15df2aca860a10472f2aa6da5c)
by Gabriel Balaich, MIT; exact upstream patch SHA-256
d1819e21bd496c0f4cde88624f0d61e010432c69811d78c18d9c466587206515.
Applies to old source with zero fuzz (150-line offset). An unrelated
RetroArch PipeWire patch is not a PipeWire source input.

The quantum-growth deadline adjustment previously converts a negative
double to uint64_t (undefined C behavior); upstream converts its
positive magnitude and subtracts. No change to graph, scheduling policy,
rate, quantum, buffering, audio ownership, or source trust.

`python3 tools/cloud/check-pipewire-wake-adjust.py ARCHIVE
--cc aarch64-linux-gnu-gcc` with optional BIRD_PIPEWIRE_RUNNER tests
the actual pinned extracted expression and same type conversion.
GCC14.2 ARM64 static, QEMU-user 10.0.13, five ordinary quantum values
64/128/256/512/1024, rates 44100/48000, correction .999/1/1.001.
150 cases each, 60 growth cases, 90 equal/decrease unchanged.
The exact emitted control AArch64 conversion returns no adjustment
(60 reference deviations); candidate matches all 150.
Both emitted code use fcvtzu, but the patch supplies positive magnitude.
This is compiler/architecture behavior, not proof of arbitrary
undefined C results on other architectures. Two runs.

Actual narrow x86-64 host ALSA plugin linked using GCC14.2,
Meson1.7.0/Ninja1.12.1, signed Debian ALSA development inputs.
No audio device or sound server opened. Candidate and control actual
`alsa-pcm.c` objects recompiled and linked independently; both
1,184,040 bytes linked and 1,117,352 bytes stripped.
Initial rootless optional D-Bus setup failure resolved by explicitly
disabling it for this narrow host-only plugin build; does not alter
production PipeWire recipe or capabilities.

**Needs owner review:** actual source-system AArch64/armhf and matched
normal game/menu quantum transitions (including 44.1/48 kHz, speaker,
USB/Bluetooth), wake deadlines, XRUN counts, elapsed time and audible
playback. No claim of solving title-specific dropouts or any physical
audio result. Keep unselected until integrated and accepted.
