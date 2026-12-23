# bird-boot:_start · bird-boot experiment · 15dfed5c

- bird-boot:_start · [main at d367b012](https://github.com/danielbuva/birdOS/tree/d367b012625fc47ea0ae6bee3beaeb2ee6a55f91/kernel/bird-boot) · 78,600 bytes. SHA-256 `15dfed5c4a9226c5559d30e65b466dca1a4a045e4cb6a227b693654a6cfdb418`.
- bl31:el3_exit → bird-boot:_start · Standalone replacement in simulated RAM. [Loader 2](../3b970cbb/SUMMARY.md) still goes to [U-Boot proper](../3b970cbb/proper/SUMMARY.md). No card, hardware or Linux code ran.
- spl:jump_to_image → bl31:entry · Both EL2 runs start from verified 3b970cbb with a 2 GiB memory model. SPL visits 110,833 instructions, 12 fewer than the published 4 GiB fixture. The six SPL samples are order tokens.
- bl31:entry → bl31:el3_exit · Only in the experiment, substitute bird-boot and its own 336-byte tree after SPL. BL31 takes 177,254 instructions versus 5,393,808 with the packaged tree. The published BL31 call map uses the packaged tree.
- bl31:sunxi_pmic_setup → bl31:el3_exit · The small tree still selects AXP717 at 0x34. BL31 adds /reserved-memory/tf-a@40000000 and packs 482 bytes at 0x4a013308. Physical power-off with this tree is unknown.

## bird-boot:_start · counts and first visits in order

- bird-boot:_start · 236,835,945 instruction visits, 606,613 transfers including returns, 4,759 lossless order rows.
- bird-boot:_start · loads / stores for SRAM 13 / 0, DRAM 55,770,025 / 31,722,937, registers 16,980 / 16,633. Card 6,854,656 bytes. Fixed requests 939.48 us.
- bird-boot:_start · 133 ran, 20 possible but absent, 0 without a linked path. Boundaries excluded.
- bird-boot:_start · 2 register branch sites without a recorded target. Static pointers are possibilities only.
- bl31:el3_exit → bird-boot:_start at 0x4000085c · first invocation 236,835,945 instructions including children.
  - bird-boot:_start → bird-boot:boot at 0x4a0000a8 · first invocation 236,830,398 instructions including children.
    - bird-boot:boot → bird-boot:cpu_voltage at 0x4a001720 · first invocation 463 instructions including children.
    - bird-boot:boot → bird-boot:load at 0x4a0017d8 · first invocation 229,796,202 instructions including children.
    - bird-boot:boot → bird-boot:unpack_end at 0x4a0017f8 · first invocation 55 instructions including children.
    - bird-boot:boot → bird-boot:fdt_path_offset at 0x4a001888 · first invocation 533,035 instructions including children.
    - bird-boot:boot → bird-boot:fdt_num_mem_rsv at 0x4a001894 · first invocation 18 instructions including children.
    - bird-boot:boot → bird-boot:fdt_add_subnode at 0x4a0018b0 · first invocation 565,304 instructions including children.
    - bird-boot:boot → bird-boot:strlen at 0x4a0018cc · first invocation 36 instructions including children.
    - bird-boot:boot → bird-boot:fdt_setprop at 0x4a0018e8 · first invocation 33,859 instructions including children.
    - bird-boot:boot → bird-boot:fdt_add_mem_rsv at 0x4a00193c · first invocation 31,172 instructions including children.
    - bird-boot:boot → bird-boot:bird_panel_fdt at 0x4a001948 · first invocation 4,299,590 instructions including children.
    - bird-boot:boot → bird-boot:cpu_to_fdt64 at 0x4a001a80 · first invocation 2 instructions including children.
    - bird-boot:boot → bird-boot:cpu_report at 0x4a001b40 · first invocation 114,696 instructions including children.
    - bird-boot:boot → bird-boot:fdt_pack at 0x4a001a4c · first invocation 19,226 instructions including children.
    - bird-boot:boot → bird-boot:go at 0x4a001a78 · first invocation 63,073 instructions including children.

- bird-boot:go → bird-boot:leave → linux:entry · A 256-byte copy runs at 0x4bff0000. The last instruction is br x20 at 0x4bff00f4. Stop before 0x40200000.
- bird-boot:_start → bird-boot:leave · Both caches and translation off at entry, on at 0x4a000074 and off at 0x4bff0024. Maintenance includes 8,704 clean/invalidate operations by set and way in the copy. Cache timing unknown.

## bird-boot:load · likely time drivers and overlap

- bird-boot:card_read · 14 reads, 116 descriptors. Its 227,812,097 inclusive instructions include decoding. The card model closes one descriptor per four interrupt polls. The 464 interrupt, 566 ownership and 14 reset tests do not predict device latency.
- bird-boot:unpack → bird-boot:ZSTD_decompressContinue · 463 calls, 226,437,154 inclusive instructions. bird-boot:ZSTD_decompressBlock_internal.part.0 owns 189,703,061. The branch includes bird-boot:xxh64_update.
- bird-boot:arriving → bird-boot:unpack · During kernel reads, 397 decoder calls, 214,891,878 instructions. The last callback skips decoding when no bytes remain on the card command.
- bird-boot:behind → bird-boot:unpack_behind · During archive reads, 66 decoder calls, 11,545,276 instructions. bird-boot:unpack_end calls bird-boot:unpack once after the reads with 0 further decoder calls. The split depends on modeled progress.
- bird-boot:card_read and bird-boot:unpack → bird-boot:bird_panel_poll · 450 and 463 calls plus one from bird-boot:bird_panel_start. 185 steps. The original panel input returns modeled power mode 0x9c.
- bird-boot:wait_ns · 5,678 requests of 160 ns and 16 of 500 ns, totaling 916.48 us. bird-boot:cpu_voltage asks for 2 us and bird-boot:cpu_clock for 1 and 20 us. No retry delay fired.
- bird-boot:left · Panel guards of 1,000, 10,000 and 5,000 us overlap other work. bird-boot:cpu_clock checks a 700 us ramp. Neither these guards nor card limits of 1,500,000 and 8,000,000 us are fixed sleeps.
- bird-boot:boot → bird-boot:bird_panel_fdt · After loading, 4,299,590 inclusive instructions. bird-boot:bird_panel_mark accounts for 3,763,559. Four compatible-node walks include two initial panel checks. Three bird-boot:fdt_path_offset calls include two searches for /chosen.
- bird-boot:memmove · 31 calls. 412,461 bytes requested between different addresses and 99,933 at equal addresses. bird-boot:cpu_voltage programs the two-wire bus again. bird-boot:card_read reuses the inherited card setup.

## bird-boot:boot · handoff and gaps

- bl31:el3_exit → bird-boot:_start · Entry 0x4a000000, EL2h, x0 through x3 zero, card bus four bits wide, processor supply code 40. The tree signature is sampled before overlapping storage is cleared. A missing signature selects a short watchdog restart.
- bird-boot:boot · No read of SPL's 0x20024 size. Two writes and two reads test distinct locations 0x4f000000 and 0x8f000000. The 13 SRAM loads read the completion word and six marks at 0x20068. The marks reach /chosen/bird,spl-ticks.
- bird-boot:leave → linux:entry · Same Image, boot arguments, x0 = 0x4fa00000 and x1 through x3 = 0 as proper:boot_jump_linux. The identical 826,572-byte archive is at 0x4f900000 instead of 0x4ff00000. Both range properties and reservations match their placements.
- bird-boot:boot → linux:entry · Each run preserves its own 256 KiB BL31 region. The two regions already differ on entry. Both keep the crash-log reservation, report 2 GiB, clear the unfinished count and hand over the armed watchdog. Processor supply readback 60. Neither makes a secure call.
- bird-boot:_start and proper:_start · DAIF is 0x3c0 here versus 0x2c0 in U-Boot. U-Boot clears the asynchronous error mask at 0x4a000188. It also programs HCR_EL2 and CPTR_EL2. The experiment inherits those registers with initial values unknown.
- bird-boot:bird_panel_mark → linux:entry · Adds regulator-boot-on and bird,awake-ms. bird-boot:bird_panel_fdt supplies bird,boot-panel. U-Boot alone provides its version, stream, detailed phases and final jump slots. See `q handoff --limit 100` for every changed property. Real panel readiness and later consumption unknown.
- bird-boot:uboot and bird-boot:card_read_slowly · Recovery paths are static only. No fallback bytes placed on this model card. bird-boot:vectors and bird-boot:fault need an exception. bird-boot:place needs a marked kernel, while build 15 supplies ordinary Zstandard.
- bird-boot:bird_panel_finish and bird-boot:ZSTD_customFree · Unexecuted indirect targets unknown. Alternate selector, panel, dictionary and block forms are only possibilities. See functions.tsv for each trigger.

## bird-boot:load · ranked review, judgment only

1. bird-boot:load → bird-boot:card_read at 0x4a0012a4. Reuse the first piece after the format check. One serial command, 512 duplicate bytes, three bird-boot:bird_panel_poll calls and 395 inclusive instructions are in this subtree. No exclusive symbol. High risk to pre-panel rejection, fragmented reads and recovery. Keep bird-boot:unpack_kind. Absent from BOOT_AUDIT.
2. bird-boot:bird_panel_mark → bird-boot:fdt_node_offset_by_compatible at 0x4a004408. Carry a validated supply reference from bird-boot:bird_panel_which. One post-read lookup spans 29,470 entries, 15 shared symbols, 1,006,268 instructions. Keep the regulator check and the second lookup after edits. High risk to supply ownership. BOOT_AUDIT 9 covers repeated tree work in general.
3. bird-boot:boot → bird-boot:fdt_path_offset at 0x4a001958. Share the final /chosen lookup with bird-boot:bird_panel_fdt. One walk spans 12,479 entries, 12 shared symbols, 427,236 instructions. Keep a lookup when no panel report runs. Stale offsets could lose the arguments or archive bounds. Related to BOOT_AUDIT 9.
4. bird-boot:fdt_move → bird-boot:memmove at 0x4a00f958. Elide only an equal-address copy after validation. One shared leaf call, 49,524 bytes and 18,605 instructions. Keep size checks and all moves between different addresses. Lower risk, absent from BOOT_AUDIT.
- bird-boot:card_read · Use `q without card_read --site 0x4a0012a4` or the corresponding callee and site above. Subtrees include every observed child. No replacement cost or time saving is known.

## bird-boot:_start · comparison with BOOT_AUDIT

- bird-boot:_start · [BOOT_AUDIT](../../BOOT_AUDIT.md#the-whole-start) used source 9e1af582 and a different card model with the same build 15 kernel. It rounded to 310 million, including 73 million waiting. Here all of bird-boot:card_read's own work, including polling, is only 882,434 visits.
- bird-boot:unpack · 226,647,662 inclusive versus about 231 million unpacking, leaving 9,305,849 outside that branch and the card routine’s own work versus about 6 million other. Different bucket boundaries, linked code, marks and panel progress prevent exact attribution. The old raw run is unavailable.
- proper:_start versus bird-boot:_start · 37,777,998 fewer EL2 instructions and 4,608 more sector bytes in this experiment. Of the instruction difference, 5,398,489 are inside the two ZSTD_decompressContinue totals. No estimate of elapsed time.
- bird-boot:_start · The model simulates card delivery, clock lock, power and panel responses, counter increments, cache controls and geometry. Card stalls, exceptions, the optional image format, recovery and physical effects remain untested.

## bird-boot:_start · verification

- bird-boot:_start · Rebuild with `python3 tools/loader-web/build.py PACKAGE --stage bird-boot --boot-folder BOOT --uboot-archive UBOOT_TGZ`. See [the map guide](/docs/LOADER_WEB.md) for inputs, units and assumptions.
- bird-boot:_start · Two identical replays. Count-only pass without call or memory recording. Every fold expanded against the trace. A removed link must fail validation.
- bird-boot:_start · SHA-256 of uncompressed raw JSON outside Git · `a0da1f23fab0c91f08da2e7935aa837e7c2ce2687f13df979bd8f88ac808ef43`.
- bird-boot:_start · BL31 SHA-256 · `1b540370fce84d45cf0606d3cef8dc777dfd5851b1beed0cd9f6affcf8a2a79f`.
- bird-boot:_start · Image SHA-256 · `c090232489633a8620c4f1ac5d91621ea46fe17600c3c1be86d54f189d1ec754`.
- bird-boot:_start · KERNEL SHA-256 · `1531e4dc1b731490a397270e971e665ba81c6107f6c61ea93bf417e076719cb0`.
- bird-boot:_start · bird-initramfs.cpio.gz SHA-256 · `6797bab6502f249d0f46a2634e0ee7fbcd787cf2a629c14f76d4a1a1c54edd46`.
- bird-boot:_start · bl31-debug.elf SHA-256 · `da7c97f11a423f35cc98ac95d9de3a958e9fe7f88e0f2f60cf5b9fe5912f5cbb`.
- bird-boot:_start · bl31-lines.tsv SHA-256 · `01a5b047420d26e23816906b6a15c28cef503e2cf914bfdf048c54133a6c0381`.
- bird-boot:_start · bl31-reference.elf SHA-256 · `50012f7cda71d97b8a2c3c1955a778e679528de8fd3f74132e36c1af33d6fe7a`.
- bird-boot:_start · debug/bird-boot.bin SHA-256 · `15dfed5c4a9226c5559d30e65b466dca1a4a045e4cb6a227b693654a6cfdb418`.
- bird-boot:_start · debug/bird-boot.dtb SHA-256 · `2ca4d633bff028f52b5165ff1058779741fa6bf128ffe2b49521878350947f4b`.
- bird-boot:_start · debug/bird-boot.elf SHA-256 · `cca8747e6ed124f5ffc1ff7955f45caaca598c4d8c8d853d2be6f5d9782463cb`.
- bird-boot:_start · debug/uboot.bin SHA-256 · `2ba50dfd063623caaedd7f344522b2110c105f40ff6c0544ae11c0947342ce52`.
- bird-boot:_start · dtb.img SHA-256 · `b75d0b5f058262b8b57e6419911581962db1837997cafa38fe8f9a69e7c2585d`.
- bird-boot:_start · extlinux/extlinux.conf SHA-256 · `41954e969273bceb302fc5a057ee7fec681afc99f200ca00f666531f031ac5b6`.
- bird-boot:_start · inputs/bird-boot-tools.sha256 SHA-256 · `2b333ab9a548b57e031c8c3b877324a62a776be684c6bd9a3d19f63857d96e81`.
- bird-boot:_start · inputs/bird-boot.sha256 SHA-256 · `58c17ff448ee909153bbc842f36de83b4289ab60e2f76fa7a126dc6b4e43dc7a`.
- bird-boot:_start · loader.bin SHA-256 · `3b970cbb6ebb0bb0aaa7d7e510abffc2ac42d065f474602574c4916d460da448`.
- bird-boot:_start · proper SHA-256 · `1714ba40f69edd12f9c643e1b153fa31cca503899b5d57a2b09e43176a0f0acb`.
- bird-boot:_start · quiet SHA-256 · `68d1d8d46f4d7bf62250fb3925ec7537156d2010a72c9b5d0e66d217d263050a`.
- bird-boot:_start · reference SHA-256 · `431009313966f9a6579ae5741976c15082071b387a3da82a8dee985383e97673`.
- bird-boot:_start · release/bird-boot.bin SHA-256 · `15dfed5c4a9226c5559d30e65b466dca1a4a045e4cb6a227b693654a6cfdb418`.
- bird-boot:_start · release/bird-boot.dtb SHA-256 · `2ca4d633bff028f52b5165ff1058779741fa6bf128ffe2b49521878350947f4b`.
- bird-boot:_start · release/bird-boot.elf SHA-256 · `8dac4e54b4fa6855f78aa0b43865ddfd6da42dcdb7db5f8dcd89797868aa2001`.
- bird-boot:_start · release/uboot.bin SHA-256 · `2ba50dfd063623caaedd7f344522b2110c105f40ff6c0544ae11c0947342ce52`.
- bird-boot:_start · sector fixture SHA-256 · `cde7c4fbcbb8bc7d899796e9e775821659f0a40188d0a57736ae1f66f3909bf4`.
- bird-boot:_start · spl.elf SHA-256 · `150444ac23d80d92f06b68915965b2a08d00d838939e74b8719cb75eb829dd67`.
- bird-boot:_start · tree SHA-256 · `f3ea8cf1e04c0b6bacf7151fcb8226e3c3101c4334543fd41881a6ed60b1c649`.
- bird-boot:_start · u-boot-2026.01.tar.gz SHA-256 · `03bb43c58d2343ee48dd191e0f181f0108425b179d84519add3a977071c3f654`.
- bird-boot:_start · u-boot.elf SHA-256 · `b1ded96b313c8c0b4efccacefb7eb8f39a84a973a1d6b0b20a0bf611898cc530`.
