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
