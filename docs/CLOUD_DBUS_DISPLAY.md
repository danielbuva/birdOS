# Cloud Bluetooth display prerequisite (C21)

**Verified / host only.** The missing development headers can be supplied
without installing a service or linking a DBus client. On amd64 Debian, the
official trixie package `libdbus-1-dev_1.16.2-2_amd64.deb` was obtained from
[Debian's package pool](https://deb.debian.org/debian/pool/main/d/dbus/).
The Debian archive keyring verified the saved InRelease signatures; its
SHA-256 entry for the package index matched the downloaded index, and the
index's package SHA-256 matched:

```
83767cf52f88de6d6f370cee30e717828c6fd22cb55d1fb84b38a3e911742887
```

Extract a verified package into a disposable directory with `dpkg-deb -x`,
then run:

```sh
BIRD_DBUS_DEV_ROOT=/path/to/extracted/package \
  python3 kernel/rocknix/tests/test-bluetooth-display.py
```

An installed development package is also supported through pkg-config.
The test exits 77 if the headers or compiler are absent. It compiles the
actual standalone renderer with dead-code elimination **without** a DBus
linker library. Two switch rows, two original controller rows and four
centered hints passed on the current 720 contract and independently on
the port's 640 contract. No bus, network, pairing, service, adapter,
framebuffer device or real settings were accessed. The native renderer
test is separate from the service-level Bluetooth tests.
