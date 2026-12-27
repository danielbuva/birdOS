# MMC host and SD cache maintenance (verified host; proposed)

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

Exact normal Linux7.0.11 prepared source (main b2ebed3, 23 vendor
patches, existing Bird patches including sunxi deferred-WiFi transform,
both panel hashes). Three independent upstream source
maintenance files, separately unselected (sunxi GPL-2.0-or-later, SD core GPL-2.0-only):

* [14dbf08fd8](https://github.com/torvalds/linux/commit/14dbf08fd8492086f375573dd1340992884ae03c),
  upstream SHA e8b176883c1536fe3849c72a115f3d0c36dc84115e08522c1f2424c5224500f3.
  Keep ordinary stop result in correct fields.
* [d7279bd2c3](https://github.com/torvalds/linux/commit/d7279bd2c3e00d1779aee8d85a064f0a27131859),
  SHA 92348a015dd2425c98d4bd050df26c2a2ffc62c982224f05a7e7526f75fdeb4f.
  Use mapped SG list and normal descriptor-size chunks, preserve request
  and unmap lifetimes. Existing advertised original max-segment size
  and descriptor budget remain unchanged.
* [c6e5942759](https://github.com/torvalds/linux/commit/c6e5942759482e446b67f3ee4fd20e9e271d0d31),
  SHA ea780baefe67f813abed68f8026666d073c6aa14f3929025548dd78570eea085.
  Two SD cache-related allocations use GFP_NOIO as upstream.
  No change to cache policy or verification.

All apply zero fuzz, transformed host context offsets +1, SD exact.
`tools/cloud/check-mmc-host-maintenance.py PREPARED_TREE` copies exact
two source files, verifies base and intermediate hashes, runs actual
descriptor-builder and stop-result source with authored valid addresses
and lengths (no DMA or live device). Four common unmerged cases pass
both versions (13/16-bit descriptors, shifts 0/2), four additional
ordinary merged mapped segments on candidate pass, exact encoded
chunks/addresses/termination, next descriptor untouched and one barrier
call per fixture. Three ordinary stop-result observations on each,
successful response/error fields, completion/no-stop and modeled
timeout; no real controller I/O or fault reproduction. Two relevant
GFP_NOIO source substitutions verified. Two host runs.

Actual source object recompilation, same GCC14.2 AArch64 tier1
olddefconfig SHA 7433134d4582ff4830943201450336be665b1487fdd6b65182e62f0955a14e0a:

| object | text | data | BSS |
|---|---:|---:|---:|
| sunxi baseline | 11864 | 224 | 0 |
| stop only | 11896 | 224 | 0 |
| stop + mapped SG | 12096 | 224 | 0 |
| SD baseline | 13926 | 968 | 0 |
| SD NOIO | 13926 | 968 | 0 |

**Needs owner review:** canonical full driver build/real H700 card
normal transfers, readback hashes after recoverable errors, variable
normal I/O lengths and merged mapped segments, flush under memory
pressure, suspend/resume and recovery. Never test on irreplaceable
user save media. Guest general SDHCI/filesystem verification does
not exercise the physical sunxi DMA controller; no actual speed,
hardware recovery or altered trust claim. Keep these independent
and unselected pending owner acceptance.
