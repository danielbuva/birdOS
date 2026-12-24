# proper:_start · packaged U-Boot comparison · 3b970cbb

- bl31:el3_exit → proper:_start · Unmodified payload at 0x4a000000. Cold 2 GiB model, build 15 files, zero unfinished count. This is the packaged alternative to [bird-boot](../../15dfed5c/SUMMARY.md).
- proper:_start → linux:entry · 274,613,943 visits up to the branch at 0xbffa0400 to 0x40200000. No Linux instructions. 202 top-level site totals in [totals.tsv](totals.tsv).
- proper:_start · SRAM loads / stores 126,332 / 174,028, DRAM 60,512,257 / 29,775,880, registers 9,819 / 486, 6,850,048 sector bytes across 22 reads and 484 us requested through proper:udelay.
- proper:_main · Both caches and address translation start off. Enabled, disabled before relocation, enabled again and disabled at Linux entry. All transitions in [state.tsv](state.tsv).
- proper:relocate_code · Copies its own program to 0xbff9e000. The addresses in totals.tsv are observed addresses. Subtract 0x75f9e000 for relocated sites in the ELF.
- proper:board_init_f → proper:board_init_r · The rows cover calls directly from the named dispatchers. Each includes its descendants. A parent can contain many other rows. Never sum across levels.

## proper:main_loop · main work in execution order

- proper:_start → proper:_main at 0x4a0001d4 · 1 call, 274,613,901 instructions, 6,850,048 card bytes, 484 us requested. Linux entry.
- proper:_main → proper:board_init_f at 0x4a0027c8 · 1 call, 4,585,872 instructions, 0 card bytes, 23 us requested. Returned.
- proper:board_init_f → proper:dm_init_and_scan at 0x4a00e8c4 · 1 call, 2,551,359 instructions, 0 card bytes, 0 us requested. Returned.
- proper:board_init_f → proper:serial_init at 0x4a00e940 · 1 call, 1,767,551 instructions, 0 card bytes, 0 us requested. Returned.
- proper:_main → proper:relocate_code at 0x4a0027f0 · 1 call, 93,843 instructions, 0 card bytes, 0 us requested. Returned.
- proper:_main → proper:board_init_r at 0xbffa081c · 1 call, 269,929,619 instructions, 6,850,048 card bytes, 461 us requested. Linux entry.
- proper:board_init_r → proper:dm_init_and_scan at 0xbfface28 · 1 call, 10,356,304 instructions, 0 card bytes, 0 us requested. Returned.
- proper:board_init_r → proper:serial_initialize at 0xbffaced0 · 1 call, 5,521,013 instructions, 0 card bytes, 0 us requested. Returned.
- proper:board_init_r → proper:mmc_initialize at 0xbffacfa4 · 1 call, 2,384,755 instructions, 0 card bytes, 311 us requested. Returned.
- proper:board_init_r → proper:main_loop at 0xbffad0c4 · 1 call, 250,138,663 instructions, 6,850,048 card bytes, 150 us requested. Linux entry.
- proper:main_loop → proper:bootdelay_process at 0xbffaba1c · 1 call, 985,734 instructions, 0 card bytes, 0 us requested. Returned.
- proper:main_loop → proper:cli_process_fdt at 0xbffaba28 · 1 call, 656,804 instructions, 0 card bytes, 0 us requested. Returned.
- proper:main_loop → proper:autoboot_command at 0xbffaba3c · 1 call, 248,495,942 instructions, 6,850,048 card bytes, 150 us requested. Linux entry.
- proper:do_sysboot → proper:pxe_process at 0xbffab918 · 1 call, 248,299,433 instructions, 6,843,392 card bytes, 0 us requested. Linux entry.
- proper:label_boot → proper:get_relfile_envaddr at 0xbffa31c4 · 1 call, 221,117,829 instructions, 5,963,776 card bytes, 0 us requested. Returned.
- proper:run → proper:ZSTD_decompressContinue at 0xbffa17e8 · 463 calls, 231,835,643 instructions, 0 card bytes, 0 us requested. Returned.
- proper:label_boot → proper:get_relfile_envaddr at 0xbffa3394 · 1 call, 12,143,355 instructions, 829,952 card bytes, 0 us requested. Returned.
- proper:label_boot → proper:do_booti at 0xbffa34f4 · 1 call, 14,968,724 instructions, 0 card bytes, 0 us requested. Linux entry.
- proper:do_booti → proper:bootm_find_images at 0xbffa89fc · 1 call, 925,231 instructions, 0 card bytes, 0 us requested. Returned.
- proper:do_booti → proper:bootm_run_states at 0xbffa8a24 · 1 call, 14,040,794 instructions, 0 card bytes, 0 us requested. Linux entry.
- proper:boot_jump_linux → proper:bird_tick_jump at 0xbffa0600 · 1 call, 410,730 instructions, 0 card bytes, 0 us requested. Returned.
- proper:boot_jump_linux → proper:fdt_path_offset at 0xbffa0610 · 1 call, 405,639 instructions, 0 card bytes, 0 us requested. Returned.
- proper:boot_jump_linux → proper:bird_tick_jump at 0xbffa0668 · 1 call, 411,421 instructions, 0 card bytes, 0 us requested. Returned.
- proper:boot_jump_linux → proper:armv8_switch_to_el2 at 0xbffa071c · 1 call, 10 instructions, 0 card bytes, 0 us requested. Linux entry.

## proper:_start · what survives

- proper:_start → bl31:entry · Resident 256 KiB unchanged, no secure call. The AXP717 on bus address 0x34 remains in the Linux tree. Processor rail code ends at 60.
- proper:boot_jump_linux → linux:entry · x0 = 0x4fa00000, x1 through x3 zero, DAIF = 0x2c0. Unfinished count cleared. Watchdog armed, register 0x030090b8 = 0xb1.
- proper:label_boot → linux:entry · Decoded Image verified at 0x40200000, initramfs at 0x4ff00000. Its reservation and chosen range match. The original crash-log and secure memory reservations remain.
- proper:boot_jump_linux → linux:entry · proper:_start clears the asynchronous error mask at 0x4a000188. The six synthetic SPL marks at 0x20068 remain ordered before the first EL2 sample and reach /chosen/bird,spl-ticks.
- proper:do_booti → linux:entry · See state.tsv for every changed device tree property, card registers, panel pins and final controls. Counters are synthetic. Physical cache behavior, real delays and Linux consumption are unknown.

## proper:_start · audit and verification

- proper:run → proper:ZSTD_decompressContinue · 463 requests, 231,835,643 instructions versus about 231 million for unpacking in [BOOT_AUDIT](../../../BOOT_AUDIT.md). The decoder boundary here excludes its caller. The audit used broader, rounded buckets.
- proper:_start · 42,778,300 remaining visits include all card handling versus about 54 million waiting and 42 million other in the 328 million audit. The earlier audit used a different model and QEMU. This model releases one descriptor per four status reads and answers identification immediately. A loop count is model-dependent. The old trace cannot establish an exact split here.
- proper:_start · SHA-256 of uncompressed raw JSON outside Git · `f7085aec9506b6473c2d9bce093a3a064a3ee66a851c3f32c7f977f500e4754d`. Two identical runs and an independent count-only pass. Rebuild with `python3 tools/loader-web/build.py PACKAGE --stage proper --boot-folder BOOT`.
- proper:_start · BL31 SHA-256 · `1b540370fce84d45cf0606d3cef8dc777dfd5851b1beed0cd9f6affcf8a2a79f`.
- proper:_start · Image SHA-256 · `c090232489633a8620c4f1ac5d91621ea46fe17600c3c1be86d54f189d1ec754`.
- proper:_start · KERNEL SHA-256 · `1531e4dc1b731490a397270e971e665ba81c6107f6c61ea93bf417e076719cb0`.
- proper:_start · bird-initramfs.cpio.gz SHA-256 · `6797bab6502f249d0f46a2634e0ee7fbcd787cf2a629c14f76d4a1a1c54edd46`.
- proper:_start · bl31-debug.elf SHA-256 · `da7c97f11a423f35cc98ac95d9de3a958e9fe7f88e0f2f60cf5b9fe5912f5cbb`.
- proper:_start · bl31-lines.tsv SHA-256 · `01a5b047420d26e23816906b6a15c28cef503e2cf914bfdf048c54133a6c0381`.
- proper:_start · bl31-reference.elf SHA-256 · `50012f7cda71d97b8a2c3c1955a778e679528de8fd3f74132e36c1af33d6fe7a`.
- proper:_start · dtb.img SHA-256 · `b75d0b5f058262b8b57e6419911581962db1837997cafa38fe8f9a69e7c2585d`.
- proper:_start · extlinux/extlinux.conf SHA-256 · `41954e969273bceb302fc5a057ee7fec681afc99f200ca00f666531f031ac5b6`.
- proper:_start · loader.bin SHA-256 · `3b970cbb6ebb0bb0aaa7d7e510abffc2ac42d065f474602574c4916d460da448`.
- proper:_start · proper SHA-256 · `1714ba40f69edd12f9c643e1b153fa31cca503899b5d57a2b09e43176a0f0acb`.
- proper:_start · quiet SHA-256 · `68d1d8d46f4d7bf62250fb3925ec7537156d2010a72c9b5d0e66d217d263050a`.
- proper:_start · reference SHA-256 · `431009313966f9a6579ae5741976c15082071b387a3da82a8dee985383e97673`.
- proper:_start · sector fixture SHA-256 · `cde7c4fbcbb8bc7d899796e9e775821659f0a40188d0a57736ae1f66f3909bf4`.
- proper:_start · spl.elf SHA-256 · `150444ac23d80d92f06b68915965b2a08d00d838939e74b8719cb75eb829dd67`.
- proper:_start · tree SHA-256 · `f3ea8cf1e04c0b6bacf7151fcb8226e3c3101c4334543fd41881a6ed60b1c649`.
- proper:_start · u-boot.elf SHA-256 · `b1ded96b313c8c0b4efccacefb7eb8f39a84a973a1d6b0b20a0bf611898cc530`.
