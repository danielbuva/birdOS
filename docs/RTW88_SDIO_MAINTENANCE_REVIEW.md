# SDIO driver reliability (verified host compilation; proposed review)

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

Source: exact locked Linux 7.0.11 normal source preparation on main
b2ebed3 (23 vendor patches, all existing birdOS transforms, panel hashes).
Current main 96e3a2e has unchanged relevant source recipe inputs.
Three dependent review-only adaptations attributed to Alastair D'Silva;
affected files GPL-2.0 OR BSD-3-Clause. Apply only in this order:

1. [2fc87b00da](https://github.com/torvalds/linux/commit/2fc87b00daf2850032ec1fed7687e1cba4e19995),
   upstream patch SHA 87dbf8073e79a04d76d9f1218ba05ad540e82e4d895840723f5bc51a076e5bfb.
   Propagate ordinary existing allocation/transport read errors and stop
   that service iteration. Old parser is void, lacks newer validation
   infrastructure; no parser rewrite or assertion of complete newer
   parser coverage.
2. [07eb79021c](https://github.com/torvalds/linux/commit/07eb79021ca55a388fe1bde5b29d33b1772bd1da),
   SHA 3f68fdc5f03cb2892eeb169232919ee56eb8828fb83ce60d8e5eca9bf16c1e24.
   Track running state, preserve lock ordering, release host before
   synchronously canceling the existing ordinary work_struct. Use the
   pin's mac80211 purge helper. No newer 8723BS-specific or queue-stopped
   bookkeeping on this pin; don't introduce unrelated chip support.
3. [a468dc9416](https://github.com/torvalds/linux/commit/a468dc94161afa06d53373dd81e13dbe95565fd4),
   SHA fe0d471eaa52dc1684303ec619b9a099814693034133a6a1cfa1073dcc7c08c8.
   Separate chip-family interrupt service, retaining old 8051 behavior
   and running-state guard for the newer supported family. No changes
   to clocks, power policy or networking security settings.

`tools/cloud/check-rtw88-sdio-maintenance.py PREPARED_TREE` checks exact
base and intermediate hashes, each adapted patch applies zero fuzz.
Actual extracted start/stop and ordinary RX service function runs 32
authored lifecycle cycles, 256 queue purges, 32 synchronous work
cancellations, four ordinary success/transport-result observations
across existing chip families. Mock hardware, no packet injection
or device fault reproduction, no concurrency/real radio claim.
Correct ordinary call order and ownership are checked, not a hardware
interrupt or timing proof. Two runs.

Actual AArch64 GCC14.2 sdio.o compiled separately at each stage, same
tier1 olddefconfig SHA
7433134d4582ff4830943201450336be665b1487fdd6b65182e62f0955a14e0a:

| source arm | text bytes | data bytes |
| --- | ---: | ---: |
| prepared control | 10627 | 32 |
| ordinary read-result | 10659 | 32 |
| + running lifecycle | 11063 | 32 |
| + family handling | 11319 | 32 |

**Needs owner review:** no patch selected. Real RTL8821CS and any other
supported chip, start/stop/reconnect/suspend/restore, idle and under
ordinary traffic, power-management handoff, work and IRQ ordering,
clean removal and normal error recovery should be measured on canonical
kernel/device; no changes to network protection or actual performance
claim. The unmodeled newer descriptor API remains a separate maintenance
item. Preserve established device and networking behavior.
