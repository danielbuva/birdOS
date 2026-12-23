# bl31:entry · Loader 2 secure boot · 3b970cbb

- bl31:entry · Unicorn on the verified final image. Cold start, [restart](../restart/SUMMARY.md) and [power-off](../power-off/SUMMARY.md) are separate scenarios. [Boot map](../bl31/SUMMARY.md).
- bl31:entry · Processor registers, timer, interrupt controller, power chip and hardware responses are models. No device or kernel executed.

## bl31:entry · totals and first visits in order

- bl31:entry · 5,393,808 instruction visits, 575,710 transfers including returns, 4,218 lossless order rows.
- bl31:entry · loads / stores for SRAM 0 / 0, DRAM 1,257,450 / 364,040, registers 56 / 132. Card 0 bytes. Fixed requests 220 us.
- bl31:entry · 191 ran, 166 possible but absent, 0 without a linked path. Boundaries excluded.
- bl31:entry · 51 register branch sites without a recorded target. Static pointers are possibilities only.
- spl:jump_to_image → bl31:entry at 0x23284 · first invocation 5,393,808 instructions including children.
  - bl31:entry → bl31:reset_handler at 0x4000002c · first invocation 145 instructions including children.
    - bl31:reset_handler → bl31:plat_reset_handler at 0x40000ca0 · first invocation 1 instructions including children.
    - bl31:reset_handler → bl31:get_cpu_ops_ptr at 0x40000ca4 · first invocation 17 instructions including children.
    - bl31:reset_handler → bl31:cortex_a53_reset_func at 0x40000cb4 · first invocation 120 instructions including children.
  - bl31:entry → bl31:init_cpu_data_ptr at 0x40000044 · first invocation 16 instructions including children.
    - bl31:init_cpu_data_ptr → bl31:plat_my_core_pos at 0x40000a44 · first invocation 5 instructions including children.
    - bl31:init_cpu_data_ptr → bl31:_cpu_data_by_index at 0x40000a48 · first invocation 6 instructions including children.
  - bl31:entry → bl31:platform_mem_init at 0x40000094 · first invocation 1 instructions including children.
  - bl31:entry → bl31:inv_dcache_range at 0x400000ac · first invocation 1,802 instructions including children.
  - bl31:entry → bl31:zeromem at 0x400000c4 · first invocation 712 instructions including children.
    - bl31:zeromem → bl31:zero_normalmem at 0x40000e7c · first invocation 710 instructions including children.
  - bl31:entry → bl31:plat_set_my_stack at 0x400000e4 · first invocation 16 instructions including children.
    - bl31:plat_set_my_stack → bl31:plat_get_my_stack at 0x40000b18 · first invocation 12 instructions including children.
  - bl31:entry → bl31:bl31_setup at 0x400000f8 · first invocation 30,085 instructions including children.
    - bl31:bl31_setup → bl31:bl31_early_platform_setup2 at 0x40001828 · first invocation 83 instructions including children.
    - bl31:bl31_setup → bl31:bl31_plat_arch_setup at 0x40001830 · first invocation 29,997 instructions including children.
  - bl31:entry → bl31:bl31_main at 0x400000fc · first invocation 5,360,606 instructions including children.
    - bl31:bl31_main → bl31:cm_manage_extensions_el3 at 0x4000152c · first invocation 17 instructions including children.
    - bl31:bl31_main → bl31:manage_extensions_nonsecure_per_world at 0x40001530 · first invocation 14 instructions including children.
    - bl31:bl31_main → bl31:bl31_platform_setup at 0x40001560 · first invocation 4,272,137 instructions including children.
    - bl31:bl31_main → bl31:cm_init at 0x40001564 · first invocation 1 instructions including children.
    - bl31:bl31_main → bl31:runtime_svc_init at 0x40001568 · first invocation 1,225 instructions including children.
    - bl31:bl31_main → bl31:bl31_prepare_next_image_entry at 0x40001580 · first invocation 748 instructions including children.
    - bl31:bl31_main → bl31:bl31_plat_runtime_setup at 0x40001584 · first invocation 1,086,404 instructions including children.
    - bl31:bl31_main → bl31:console_flush at 0x40001588 · first invocation 29 instructions including children.
    - bl31:bl31_main → bl31:console_switch_state at 0x40001598 · first invocation 3 instructions including children.
  - bl31:entry → bl31:clean_dcache_range at 0x40000114 · first invocation 18 instructions including children.
  - bl31:entry → bl31:el3_exit at 0x40000130 · first invocation 65 instructions including children.
    - bl31:el3_exit → bl31:restore_gp_pmcr_pauth_regs at 0x40000850 · first invocation 20 instructions including children.
    - bl31:el3_exit → proper:entry at 0x4000085c · first invocation 0 instructions including children.

## bl31:entry · largest observed branches by work

- bl31:entry → bl31:bl31_main at 0x400000fc · 1 calls, 5,360,606 instructions, 1,612,427 DRAM accesses, 220 us requested. Inclusive.
- bl31:bl31_main → bl31:bl31_platform_setup at 0x40001560 · 1 calls, 4,272,137 instructions, 1,211,458 DRAM accesses, 220 us requested. Inclusive.
- bl31:bl31_platform_setup → bl31:sunxi_pmic_setup at 0x400017a8 · 1 calls, 4,266,038 instructions, 1,209,824 DRAM accesses, 220 us requested. Inclusive.
- bl31:fdt_next_node → bl31:fdt_next_tag at 0x40003050 · 5,604 calls, 1,865,624 instructions, 528,521 DRAM accesses, 0 us requested. Inclusive.
- bl31:fdt_getprop → bl31:fdt_getprop_namelen at 0x40002ea8 · 430 calls, 1,848,902 instructions, 540,408 DRAM accesses, 0 us requested. Inclusive.
- bl31:fdt_getprop_namelen → bl31:fdt_get_property_namelen_ at 0x40002ec0 · 430 calls, 1,840,442 instructions, 536,948 DRAM accesses, 0 us requested. Inclusive.
- bl31:fdt_node_offset_by_compatible → bl31:fdt_node_check_compatible at 0x40003334 · 412 calls, 1,812,396 instructions, 525,807 DRAM accesses, 0 us requested. Inclusive.
- bl31:fdt_node_check_compatible → bl31:fdt_getprop at 0x40003298 · 413 calls, 1,736,657 instructions, 510,102 DRAM accesses, 0 us requested. Inclusive.

## bl31:entry · handoff and waits

- spl:jump_to_image → bl31:entry · carry the register file, SRAM, modeled peripherals, secure image and proper with its tree from SPL. Entry 0x40000000.
- bl31:entry → bl31:enable_mmu_direct_el3 · both caches and the MMU start off. Instruction cache on at 0x4000003c. Data cache and translation on at 0x400008e8.
- bl31:bl31_main → bl31:bl31_platform_setup → bl31:sunxi_pmic_setup · three compatible searches, a parent lookup and a register read select AXP717 on bus address 0x34.
- bl31:i2c_init · reset write then 200 us before divider setup, another 10 us after enabling. bl31:i2c_read, bl31:i2c_write and helpers request ten more 1 us gaps.
- bl31:mentor_i2c_wait_interrupt and bl31:mentor_i2c_stop_bit_set poll the power bus. bl31:console_16550_core_flush polls serial readiness. See state.tsv for individual sites.
- bl31:runtime_svc_init → bl31:psci_setup · installs services and warm vectors. bl31:sunxi_power_down later reads the chip and bus selected here.
- bl31:sunxi_prepare_dtb → bl31:fdt_pack · 35,848 to 31,746 bytes. Only cache size and set count differ as decoded properties with this processor model. Secure reservation already present.
- bl31:fdt_pack · no subsequent tree operation here uses the old trailing space. bl31:bl31_early_platform_setup2 replaces forwarded x0 through x3 before use. No globally unread field established. The control tree and Linux tree are distinct.
- bl31:el3_exit → proper:entry · exception return to non-secure EL2h at 0x4a000000. x0 through x4 zero. EL2 caches and MMU off in the model. Secure firmware remains resident.

## bl31:entry · likely latency cuts in review order, opinions

1. bl31:sunxi_pmic_setup → bl31:fdt_node_offset_by_compatible at 0x400077b0 and 0x40007828. Skip two misses only with a fixed board contract. Both complete walks disappear, all tree helpers stay shared. Preserve the third match, bus, ID check and shutdown selection. High risk to bl31:sunxi_power_down. BOOT_AUDIT #9 covers tree walks generally.
2. bl31:fdt_move, bl31:fdt_splice_ and bl31:fdt_packblocks_ → bl31:memmove. Seven equal-address copies move 158,340 bytes without relocating them. Only these leaf bodies could go. bl31:mmap_add_region_ctx still needs real moves. Check overlap semantics and exact packed bytes. Lower risk, FIRST_STAGE_RESULTS identifies it, BOOT_AUDIT has no specific cut.
3. bl31:pmic_bus_init → bl31:i2c_init. Reusing the SPL bus would remove the divider search and 210 us of requests here. bl31:axp_read still requires the exact mode. High risk if reset or speed differs, no evidence of safe reuse at shutdown. BOOT_AUDIT has no specific cut.
- bl31:tf_log · BOOT_AUDIT #8 already addressed on the successful path. Four post-link notice calls gone. Retain fault reporting.

## bl31:entry · audit and limits

- bl31:entry · BOOT_AUDIT rounds another loader to 5.5 million. This image has four fewer notice calls, a different control tree and modeled peripherals. FIRST_STAGE_RESULTS counted 14,748 fewer visits on a narrower early path. No exact same-model audit log to apportion a residual.
- bl31:sunxi_system_reset and bl31:sunxi_system_off · absent at cold start, reached by separate monitor requests. bl31:bl31_warm_entrypoint, failure paths and other calls are untested. No ranking is a measured time.

## bl31:entry · verification

- bl31:entry · Rebuild with `python3 tools/loader-web/build.py PACKAGE --stage bl31`. See [the map guide](/docs/LOADER_WEB.md) for inputs, units and assumptions.
- bl31:entry · Two identical replays. Count-only pass without call or memory recording. Every fold expanded against the trace. A removed link must fail validation.
- bl31:entry · SHA-256 of uncompressed raw JSON outside Git · `1ae3dfefb8f46fd62f829fd09a4c99f109eef4203064521067f69364974fdf5c`.
- bl31:entry · BL31 SHA-256 · `1b540370fce84d45cf0606d3cef8dc777dfd5851b1beed0cd9f6affcf8a2a79f`.
- bl31:entry · bl31-debug.elf SHA-256 · `da7c97f11a423f35cc98ac95d9de3a958e9fe7f88e0f2f60cf5b9fe5912f5cbb`.
- bl31:entry · bl31-lines.tsv SHA-256 · `01a5b047420d26e23816906b6a15c28cef503e2cf914bfdf048c54133a6c0381`.
- bl31:entry · bl31-reference.elf SHA-256 · `50012f7cda71d97b8a2c3c1955a778e679528de8fd3f74132e36c1af33d6fe7a`.
- bl31:entry · loader.bin SHA-256 · `3b970cbb6ebb0bb0aaa7d7e510abffc2ac42d065f474602574c4916d460da448`.
- bl31:entry · proper SHA-256 · `1714ba40f69edd12f9c643e1b153fa31cca503899b5d57a2b09e43176a0f0acb`.
- bl31:entry · quiet SHA-256 · `68d1d8d46f4d7bf62250fb3925ec7537156d2010a72c9b5d0e66d217d263050a`.
- bl31:entry · reference SHA-256 · `431009313966f9a6579ae5741976c15082071b387a3da82a8dee985383e97673`.
- bl31:entry · spl.elf SHA-256 · `150444ac23d80d92f06b68915965b2a08d00d838939e74b8719cb75eb829dd67`.
- bl31:entry · tree SHA-256 · `f3ea8cf1e04c0b6bacf7151fcb8226e3c3101c4334543fd41881a6ed60b1c649`.
- bl31:entry · u-boot.elf SHA-256 · `b1ded96b313c8c0b4efccacefb7eb8f39a84a973a1d6b0b20a0bf611898cc530`.
