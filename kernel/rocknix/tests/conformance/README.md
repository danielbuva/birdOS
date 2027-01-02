# External conformance fixtures

Fixtures in this directory are original fictional data. Keep their
expected meaning alongside the fixture, independently of any specific
reader. A test uses a small adapter for the current executable and
checks externally visible text, files or pixels. It does not import
private program functions, inspect implementation layout or set a
performance ceiling.

Physical devices, real user data, third-party firmware, BIOS and
commercial games are excluded. An unavailable executable, platform or
dependency is an explicit limitation, not a pass. Reference contracts
are in [docs/reference](../../../../docs/reference/README.md).

## January 2 CA–CF ordinary cloud pass

This round retains original video, sound, controller and timing witnesses
for all named CA system families, with exact numbers and source pins in
each fixture's README. Several are CPU/chip stand-ins rather than full
machines; no claim is made that every layer, raster mode, provider,
physical timing, save-memory or state round trip has been covered.
Where an older stand-in disagreed, the unchanged oracle and observed
results are kept separately. Examples include WonderSwan frame timing,
Neo Geo Pocket advertised FPS, historical Virtual Boy fast timer and
Intellivision audio callback cadence. PCE's earlier crop discrepancy was
resolved by independent source-derived placement.

CB keeps bounded, measured ordinary application improvements and rejected
alternatives; no scope changes to startup, appearance, network jobs or
persistence. The read-only host schedule admits 16 reviewed independent
fixtures; they passed after the owner main cleanup. This is not a full
host-suite pass. CD security/fault probes, save/restore and actual user
data remain outside this ordinary pass. CE's pure host catalog and preset
work preserves exact ordering and bytes; inconsistent latency experiments
were held. [CF package repeatability](app-reproducibility/README.md)
covers sixteen standalone recipes and explicitly held inputs, not a
reproducible full SYSTEM or independent toolchain provenance.

The owner main revision `c1e27952` is incorporated. Its removed files
remain removed, and the retained documentation links resolve. No
production release, device, actual account or user media was used.
