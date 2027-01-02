# birdOS conformance references

These pages describe durable external contracts: what the user's files
mean, what the user sees, and the facts a replacement implementation
must preserve. They are source observations at the stated revision
unless explicitly marked as an observed host/guest run or a proposed
contract. Nothing here is a new migration, compatibility epoch,
installation or recovery policy.

## Card data

- [Game progress](card-game-progress.md): battery saves, numbered states,
  resume points and provider-specific files.
- [Library and player state](card-library-state.md): Recent, Favorites,
  Collections, profiles and playtime.
- [Settings](card-settings.md): device and game preferences, shortcuts,
  input and display selections.
- [Application state](card-app-state.md): alarms, timers, notes, and
  application-owned preferences and progress.
- [Preservation boundaries](card-preservation-boundaries.md): user
  content, selection intent, derived indexes and opaque data.

Start with [DATA_V1](../DATA_V1.md) for the overarching ownership
policy. A path in these pages is relative to BIRD-DATA unless stated
otherwise. On the running system, BIRD-DATA is visible under
`/storage/bird-data`; a path relative to STORAGE is explicitly identified.
The physical card may store STORAGE in an embedded writable file.
That detail must not change user ownership.

The conformance fixtures under
[tests/conformance](../../kernel/rocknix/tests/conformance/) must be
original, fictional data. A fixture's expected meaning is independent
of the adapter that invokes today's program. A new implementation
replaces only its adapter; no private source symbols or instruction
counts are part of the user contract.

## Ordinary application and system evidence

- [Application conformance](app-conformance.md) and [menu terminology](menu-terminology.md).
- [Screen fit audit](bf-screen-audit.md): original ordinary cases and bounded host findings.
- [Fresh-checkout host evidence](fresh-host-checkout.md): scoped reproducible checks and compiler limits.
- [Application license declarations](app-license-declarations.md): source and notice inventory, with unresolved release gaps.
- [Public H700 hardware reference](bd-be-public-h700.md) and [earlier public facts](h700-public-facts.md).
- [System reference index](systems/README.md).
- [Diagnostic input catalog](emulator-diagnostics.md) and [native raster witness](emulator-diagnostics-native.md).

These retained references describe scoped evidence, not a new measurement
tool or a guarantee of handheld behavior. Historical links marked as such
are not current checkout inputs.
