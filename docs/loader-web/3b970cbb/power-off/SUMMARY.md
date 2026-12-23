# bl31:sync_exception_aarch64 · Loader 2 power-off request · 3b970cbb

- bl31:sync_exception_aarch64 · Unicorn on the verified final image. Cold start, [restart](../restart/SUMMARY.md) and [power-off](../power-off/SUMMARY.md) are separate scenarios. [Boot map](../bl31/SUMMARY.md).
- bl31:sync_exception_aarch64 · Processor registers, timer, interrupt controller, power chip and hardware responses are models. No device or kernel executed.

## bl31:sync_exception_aarch64 · totals and first visits in order

- bl31:sync_exception_aarch64 · 3,713 instruction visits, 245 transfers including returns, 128 lossless order rows.
- bl31:sync_exception_aarch64 · loads / stores for SRAM 0 / 0, DRAM 440 / 274, registers 81 / 52. Card 0 bytes. Fixed requests 226 us.
- bl31:sync_exception_aarch64 · 33 ran, 324 possible but absent, 0 without a linked path. Boundaries excluded.
- bl31:sync_exception_aarch64 · 52 register branch sites without a recorded target. Static pointers are possibilities only.
- request:smc64 → bl31:sync_exception_aarch64 at 0x41000000 · first invocation 3,713 instructions including children.
  - bl31:sync_exception_aarch64 → bl31:save_and_update_ptw_el1_sys_regs at 0x40008c08 · first invocation 13 instructions including children.
  - bl31:sync_exception_aarch64 → bl31:sync_exception_handler at 0x40008c38 · first invocation 3,686 instructions including children.
    - bl31:sync_exception_handler → bl31:prepare_el3_entry at 0x40000d6c · first invocation 33 instructions including children.
    - bl31:sync_exception_handler → bl31:std_svc_smc_handler at 0x40000df0 · first invocation 3,619 instructions including children.

## bl31:sync_exception_aarch64 · largest observed branches by work

- bl31:sync_exception_aarch64 → bl31:sync_exception_handler at 0x40008c38 · 1 calls, 3,686 instructions, 709 DRAM accesses, 226 us requested. Inclusive.
- bl31:sync_exception_handler → bl31:std_svc_smc_handler at 0x40000df0 · 1 calls, 3,619 instructions, 672 DRAM accesses, 226 us requested. Inclusive.
- bl31:std_svc_smc_handler → bl31:psci_smc_handler at 0x4000715c · 1 calls, 3,608 instructions, 669 DRAM accesses, 226 us requested. Inclusive.
- bl31:psci_smc_handler → bl31:psci_system_off at 0x40006934 · 1 calls, 3,583 instructions, 665 DRAM accesses, 226 us requested. Inclusive.
- bl31:psci_system_off → bl31:sunxi_system_off at 0x400069f8 · 1 calls, 3,554 instructions, 650 DRAM accesses, 226 us requested. Inclusive.
- bl31:sunxi_system_off → bl31:sunxi_power_down at 0x40007c94 · 1 calls, 3,381 instructions, 632 DRAM accesses, 226 us requested. Inclusive.
- bl31:sunxi_power_down → bl31:pmic_bus_init at 0x400079a8 · 1 calls, 1,922 instructions, 58 DRAM accesses, 210 us requested. Inclusive.
- bl31:pmic_bus_init → bl31:i2c_init at 0x40005608 · 1 calls, 1,844 instructions, 46 DRAM accesses, 210 us requested. Inclusive.

## bl31:sync_exception_aarch64 · request path and limits

- request:smc64 → bl31:sync_exception_aarch64 · single synthetic SMC #0 with w0 = 0x84000008 after cold boot. Unicorn raised exception 13. Scripted delivery to VBAR_EL3 + 0x400. EL3 caches and MMU stay on.
- bl31:sync_exception_handler → bl31:std_svc_smc_handler → bl31:psci_smc_handler · service and platform targets observed from initialized tables.
- bl31:psci_system_off → bl31:sunxi_system_off → bl31:sunxi_power_down · reopen the power bus using resident chip type 3 and address 0x34.
- bl31:i2c_init · repeated reset and enable requests of 200 and 10 us. Two-wire helpers request sixteen additional 1 us gaps. bl31:mentor_i2c_wait_interrupt polls for each transfer.
- bl31:axp_clrsetbits · register 0x27 changes from 0 to 1 on the modeled AXP717. The model continues to allow observation of subsequent core control.
- bl31:sunxi_cpu_power_off_others → returns to bl31:sunxi_system_off, then bl31:sunxi_cpu_power_off_self. bl31:psci_power_down_wfi → hardware:wait at 0x40000c10. Physical power removal unknown.
- bl31:i2c_init · opinion, no safe cut established. The bus may have changed while the operating system ran. Skipping setup could prevent shutdown. BOOT_AUDIT does not cover this path.
- bl31:sync_exception_aarch64 · boot initialization already executed and excluded from these counts. Other request numbers, interrupt paths and failures did not run. No dead state proven.

## bl31:sync_exception_aarch64 · verification

- bl31:sync_exception_aarch64 · Rebuild with `python3 tools/loader-web/build.py PACKAGE --stage bl31`. See [the map guide](/docs/LOADER_WEB.md) for inputs, units and assumptions.
- bl31:sync_exception_aarch64 · Two identical replays. Count-only pass without call or memory recording. Every fold expanded against the trace. A removed link must fail validation.
- bl31:sync_exception_aarch64 · SHA-256 of uncompressed raw JSON outside Git · `b1d5e9e44f5a0422efe7cd639017242c7fcb2787fd21c2471a6077f2074bd9dd`.
- bl31:sync_exception_aarch64 · BL31 SHA-256 · `1b540370fce84d45cf0606d3cef8dc777dfd5851b1beed0cd9f6affcf8a2a79f`.
- bl31:sync_exception_aarch64 · bl31-debug.elf SHA-256 · `da7c97f11a423f35cc98ac95d9de3a958e9fe7f88e0f2f60cf5b9fe5912f5cbb`.
- bl31:sync_exception_aarch64 · bl31-lines.tsv SHA-256 · `01a5b047420d26e23816906b6a15c28cef503e2cf914bfdf048c54133a6c0381`.
- bl31:sync_exception_aarch64 · bl31-reference.elf SHA-256 · `50012f7cda71d97b8a2c3c1955a778e679528de8fd3f74132e36c1af33d6fe7a`.
- bl31:sync_exception_aarch64 · loader.bin SHA-256 · `3b970cbb6ebb0bb0aaa7d7e510abffc2ac42d065f474602574c4916d460da448`.
- bl31:sync_exception_aarch64 · proper SHA-256 · `1714ba40f69edd12f9c643e1b153fa31cca503899b5d57a2b09e43176a0f0acb`.
- bl31:sync_exception_aarch64 · quiet SHA-256 · `68d1d8d46f4d7bf62250fb3925ec7537156d2010a72c9b5d0e66d217d263050a`.
- bl31:sync_exception_aarch64 · reference SHA-256 · `431009313966f9a6579ae5741976c15082071b387a3da82a8dee985383e97673`.
- bl31:sync_exception_aarch64 · spl.elf SHA-256 · `150444ac23d80d92f06b68915965b2a08d00d838939e74b8719cb75eb829dd67`.
- bl31:sync_exception_aarch64 · tree SHA-256 · `f3ea8cf1e04c0b6bacf7151fcb8226e3c3101c4334543fd41881a6ed60b1c649`.
- bl31:sync_exception_aarch64 · u-boot.elf SHA-256 · `b1ded96b313c8c0b4efccacefb7eb8f39a84a973a1d6b0b20a0bf611898cc530`.
