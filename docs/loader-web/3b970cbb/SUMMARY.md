# spl:header → bl31:entry · 3b970cbb

- spl:header · loader.bin SHA-256 `3b970cbb6ebb0bb0aaa7d7e510abffc2ac42d065f474602574c4916d460da448`
- spl:_start · spl.elf SHA-256 `150444ac23d80d92f06b68915965b2a08d00d838939e74b8719cb75eb829dd67`
- spl:header · raw JSON SHA-256 `b7c08b2e728362df8f5e9f2ebcde980848188e9e8e9c7f150e8e21edaaf02e97`. Recreate with `python3 -B tools/loader-web/build.py PACKAGE`.
- rom:entry · closed ROM. Host simulation only. No device timings or installation claim. See [method and legend](../../LOADER_WEB.md).

- bl31:entry · Continue to [secure boot](bl31/SUMMARY.md), [restart](restart/SUMMARY.md) or [power-off](power-off/SUMMARY.md).

## spl:header · successful path in order

1. rom:entry → spl:header → spl:switch32 → spl:_start → spl:reset → spl:_main. The CPU restarts in 64-bit mode.
2. spl:board_init_f → spl:clock_init → spl:preloader_console_init → spl:i2c_init → spl:sunxi_board_init (chronological milestones).
3. spl:sunxi_dram_init probes rank, width, columns and rows, then publishes capacity through spl:sunxi_board_init.
4. spl:spl_relocate_stack_gd → spl:board_init_r → spl:spl_mmc_load_image → spl:spl_mmc_load. The stack moves into RAM before the card reads.
5. spl:h_spl_load_read · sector + count in order 96+1, 96+3, 792+81, 99+693, 873+71.
6. spl:jump_to_image → bl31:entry at 0x40000000. No instruction there is counted.

## spl:_main · costs and coverage

- spl:header · 110,845 instruction visits, including 23,931 through the return of spl:board_init_f and 86,914 after it.
- spl:header · 195 ran, 63 possible only, 2 with no path found. Includes assembly entries. Boundaries excluded.
- spl:header · 14 unexecuted register branches have unknown targets. Function pointers are possible entries only.
- spl:header · 7,694 transfer events. The order file repeats identical blocks at most 256 events long. No recorded exception or secure monitor call.
- spl:header · CPU loads / stores by target, SRAM 4,724 / 3,926, DRAM 15,232 / 11,489, registers 1,215 / 2,079. Card requests 434,688 bytes.
- spl:spl_mmc_load_image · MMU and data cache off throughout. Instruction cache on inside the card wrapper only.
- spl:preloader_console_init · 0 calls to spl:ns16550_putc. Serial initialization remains.
- spl:udelay · 109 requests totaling 7,754 microseconds. Polls and model counter steps are separate.

| Branch below spl:_main | Entries | Own instructions | Inclusive instructions | Direct delay requests (µs) |
|---|---:|---:|---:|---:|
| spl:board_init_f | 1 | 35 | 23,589 | 0 |
| spl:sunxi_board_init | 1 | 51 | 21,095 | 0 |
| spl:sunxi_dram_init | 1 | 112 | 16,453 | 0 |
| spl:mctl_core_init | 4 | 6,807 | 15,363 | 5,212 |
| spl:preloader_console_init | 1 | 11 | 80 | 0 |
| spl:board_init_r | 1 | 82 | 86,407 | 0 |
| spl:spl_mmc_load | 1 | 91 | 86,018 | 0 |
| spl:mmc_init | 1 | 320 | 5,453 | 0 |
| spl:spl_load_simple_fit | 1 | 141 | 77,274 | 0 |
| spl:h_spl_load_read | 5 | 120 | 8,159 | 0 |
| spl:sunxi_mmc_send_cmd_legacy | 28 | 7,106 | 10,191 | 0 |
| spl:memcpy | 10 | 27,555 | 27,555 | 0 |
| spl:fdt_next_tag | 316 | 12,723 | 23,319 | 0 |
| spl:udelay | 109 | 1,962 | 8,781 | 0 |
| spl:schedule | 109 | 2,180 | 2,180 | 0 |

### spl:board_init_f · counter reconciliation

- spl:header · BOOT_AUDIT rounds a different loader to 0.81 million. This build uses descriptor transfers for the large reads. No exact cross-build residual can be derived from that rounded figure.
- spl:board_init_f · 84,663 visits in the existing post-return reader. Add 23,931 earlier and 2,251 for changed hook coverage after return.
- spl:__udelay · +105 instruction visits relative to that reader.
- spl:get_tbclk · +190 instruction visits relative to that reader.
- spl:get_ticks · +416 instruction visits relative to that reader.
- spl:get_timer · +1,246 instruction visits relative to that reader.
- spl:schedule · +120 instruction visits relative to that reader.
- spl:udelay · +102 instruction visits relative to that reader.
- spl:usec_to_tick · +72 instruction visits relative to that reader.

### spl:header · likely time drivers in review order (opinion)

- spl:h_spl_load_read · card transfer. spl:mctl_core_init · live training. spl:sunxi_mmc_send_cmd_legacy · card commands and polling.
- spl:twsi_i2c_init · longest fixed request outside training. spl:memcpy · uncached copies. Use `q slow` for all signals side by side.
- spl:header · poll lengths and traffic costs on hardware are unknown. No predicted duration.

### spl:udelay · direct request totals by caller

- spl:mctl_core_init · 5,212 µs requested.
- spl:twsi_i2c_init · 2,000 µs requested.
- spl:sunxi_mmc_core_init · 311 µs requested.
- spl:bird_wait · 150 µs requested.
- spl:clock_h6_set_cpu_pll · 40 µs requested.
- spl:twsi_wait.constprop.0 · 28 µs requested.
- spl:__twsi_i2c_set_bus_speed · 10 µs requested.
- spl:clock_init_safe · 3 µs requested.

### spl:board_init_r · reuse and handoff

- spl:memmove · 35,848 bytes change address across 3 calls. See placement copy in state.tsv.
- spl:h_spl_load_read · 432,640 bytes by direct memory access through 15 descriptors. The first sector is read twice.
- spl:h_spl_load_read · the last read mark replaces earlier readings. spl:jump_to_image checks the surviving value.
- spl:switch32 · recovery registers stay unread on this path. spl:back_in_32 needs them on a recovery return.
- spl:mctl_core_init · repeated setup serves separate geometry probes and the final configuration. For training, the owner decides.
- spl:jump_to_image · 3,716 returns. spl:board_init_r and its live callers hand off instead.
- spl:clock_h6_set_cpu_pll · two clock setups. spl:mmc_update_clk · six updates. Different settings can be necessary.
- spl:jump_to_image · later use of registers, RAM, the control tree and card state is outside this run. See state.tsv for evidence.

### spl:header · never entered

- spl:__mmc_switch.constprop.0 · spl:mmc_set_card_speed.constprop.0 at 0x26878: 0x26850 b.hi #0x268cc falls through on straight-line approach
- spl:__twsi_i2c_reinit.constprop.0 · two-wire controller reports bus error (spl:twsi_i2c_read at 0x25f34: 0x25f30 cbnz w1, #0x25f38 falls through on straight-line approach)
- spl:_serial_putc · spl:eserial1_putc at 0x28cd0: unknown
- spl:_serial_puts · spl:eserial1_puts at 0x28cc8: unknown
- spl:_serial_setbrg · serial bit rate changed (spl:eserial1_setbrg at 0x28d40)
- spl:_vprintf.isra.0 · formatter invoked for a message (spl:printf at 0x256fc)
- spl:back_in_32 · spl:return_to_fel at 0x22d64: 32-bit restart for ROM recovery
- spl:cpu_mmc_init · board card initialization returns a negative value (spl:mmc_initialize at 0x27994: 0x2798c tbz w0, #0x1f, #0x27998 falls through on straight-line approach)
- spl:default_spl_mmc_emmc_boot_partition · default embedded card partition requested (spl:spl_mmc_emmc_boot_partition at 0x23c28)
- spl:disable_interrupts · reset requested (spl:do_reset at 0x22e44)
- spl:do_reset · fatal path requests reset (spl:panic_finish at 0x25110)
- spl:eserial1_getc · serial input callback requested (linked pointer at 0x299f8, dispatch unknown)
- spl:eserial1_putc · single character serial callback requested (linked pointer at 0x29a08, dispatch unknown)
- spl:eserial1_puts · linked pointer at 0x29a10, dispatch unknown
- spl:eserial1_setbrg · serial baud rate callback requested (linked pointer at 0x299f0, dispatch unknown)
- spl:eserial1_tstc · serial input availability callback requested (linked pointer at 0x29a00, dispatch unknown)
- spl:fdt_get_alias_namelen · tree path starts with an alias (spl:fdt_path_offset_namelen at 0x24c7c: 0x24c58 b.eq #0x24d0c falls through on straight-line approach)
- spl:fdt_next_subnode · continue the configuration search (spl:fit_find_config_node at 0x24240: 0x24234 cbz w0, #0x2424c falls through on straight-line approach)
- spl:fflush.part.0 · spl:flush at 0x24300: 0x242f8 b.ne #0x24304 falls through on straight-line approach
- spl:fit_image_get_emb_data · data embedded in the tree (spl:load_simple_fit at 0x236f4)
- spl:flush · flush after panic output (spl:panic_finish at 0x250fc)
- spl:fputs.part.0 · console device output selected (spl:puts at 0x242d8: 0x242d0 tbz w2, #1, #0x242dc falls through on straight-line approach)
- spl:h616_lpddr3_set_timing_params · spl:mctl_core_init at 0x20d5c: LPDDR3 timing selection
- spl:hang · spl:sunxi_mmc_send_cmd_legacy at 0x286dc: 0x286d8 tbnz w0, #0x10, #0x286e0 falls through on straight-line approach
- spl:mmc_berase · block erase callback requested, stub returns zero (spl:mmc_create forms address at 0x27be0, dispatch unknown)
- spl:mmc_bwrite · block write callback requested, stub returns zero (spl:mmc_create forms address at 0x27bd4, dispatch unknown)
- spl:mmc_cyclic_cd_poll · registered card-detect callback becomes due (spl:mmc_init forms address at 0x278b8, dispatch unknown)
- spl:mmc_deinit · card absent when the registered callback checks presence (spl:mmc_cyclic_cd_poll at 0x27940: 0x27938 cbnz w0, #0x27948 falls through on straight-line approach)
- spl:mmc_get_dev · block driver device lookup requested (linked pointer at 0x29a50, dispatch unknown)
- spl:mmc_read_and_compare_ext_csd · spl:mmc_init at 0x277bc: 0x2778c b.hi #0x27884 falls through on straight-line approach
- spl:mmc_send_ext_csd · read extended MMC card registers (spl:mmc_read_and_compare_ext_csd at 0x267c0)
- spl:mmc_send_op_cond_iter · MMC identification rather than successful SD identification (spl:mmc_init at 0x27008: 0x26fe8 tbnz w0, #0x1f, #0x27034 falls through on straight-line approach)
- spl:mmc_send_status · spl:__mmc_switch.constprop.0 at 0x264d4: 0x264c4 b.ne #0x2650c falls through on straight-line approach
- spl:mmc_set_card_speed.constprop.0 · MMC speed switch requested (spl:mmc_init at 0x27740)
- spl:mmc_switch · MMC configuration change (spl:mmc_init at 0x27658: 0x27640 b.eq #0x27700 falls through on straight-line approach)
- spl:mmc_switch_part · different hardware partition selected (spl:mmc_select_hwpartp at 0x27a54: 0x27a4c b.eq #0x27a6c falls through on straight-line approach)
- spl:ns16550_getc · read requested from serial input (spl:eserial1_getc at 0x28ce8)
- spl:ns16550_putc · spl:_serial_putc at 0x28c74: 0x28c68 b.ne #0x28c7c falls through on straight-line approach
- spl:ns16550_reinit · serial bit rate changed (spl:_serial_setbrg at 0x28d38)
- spl:ns16550_tstc · test for pending input (spl:eserial1_tstc at 0x28cd8)
- spl:panic · spl:sunxi_board_init at 0x22fe0: fatal error path
- spl:panic_finish · fatal path after diagnostic (spl:panic at 0x25164)
- spl:pmic_bus_clrbits · regulator disable path (spl:axp_set_dcdc at 0x28acc: 0x28aac cbnz w1, #0x28ad0 falls through on straight-line approach)
- spl:printf · formatted diagnostic requested (spl:mmc_bread at 0x26634: 0x26628 b.ls #0x2665c falls through on straight-line approach)
- spl:putc · output a formatted character (spl:putc_normal at 0x2516c)
- spl:putc_normal · formatter emits a character through its callback (spl:vprintf forms address at 0x25670, dispatch unknown)
- spl:puts · spl:hang at 0x24d60: unknown
- spl:reset_cpu · reset requested (spl:do_reset at 0x22e4c)
- spl:reset_misc · reset requested (spl:do_reset at 0x22e48)
- spl:return_to_fel · spl:spl_board_load_image at 0x202a4: ROM recovery loader selected
- spl:serial_putc · character routed to serial console (spl:putc at 0x242b8)
- spl:serial_puts · spl:puts at 0x242dc: unknown
- spl:spl_board_load_image · board loader selected for ROM recovery (linked pointer at 0x29ab8, dispatch unknown)
- spl:spl_get_image_pos · raw image header needs a position (spl:spl_set_header_raw_uboot at 0x231a8)
- spl:spl_get_image_size · raw image header needs a size (spl:spl_set_header_raw_uboot at 0x231c8: 0x231c4 b.hi #0x231d0 falls through on straight-line approach)
- spl:spl_mmc_emmc_boot_partition · embedded card boot partition path (spl:spl_mmc_load at 0x23d78)
- spl:spl_parse_board_header · check for a board-specific header (spl:spl_parse_image_header at 0x2322c)
- spl:spl_parse_image_header · alternative to the simple FIT load (spl:spl_mmc_load at 0x23e74)
- spl:spl_parse_legacy_header · spl:spl_parse_image_header at 0x23214: 0x2320c b.ne #0x23218 falls through on straight-line approach
- spl:spl_set_header_raw_uboot · raw image header fallback (spl:spl_parse_image_header at 0x23238: 0x23230 cbz w0, #0x2323c falls through on straight-line approach)
- spl:twsi_i2c_probe · adapter probe operation selected (linked pointer at 0x29a68, dispatch unknown)
- spl:twsi_i2c_set_bus_speed · adapter speed change requested (linked pointer at 0x29a80, dispatch unknown)
- spl:vprintf · formatted diagnostic with argument list (spl:panic at 0x25160)
- No path found for spl:c_runtime_cpu_setup, spl:smp_kick_all_cpus. Unresolved indirect sites limit this result.

### spl:board_init_f · ranked review, opinions only

1. spl:twsi_i2c_init → spl:udelay · 2,000 µs after soft reset before divider setup and power-chip access. The comparison with 20,000 µs tests ordering only. Minimum safe delay unknown. Keep recovery separate. Absent from BOOT_AUDIT.
2. spl:load_simple_fit → spl:memmove · align the control tree destination with its transfer. Preserve the exact location expected by the next stage.
3. spl:spl_mmc_load → spl:h_spl_load_read · avoid rereading the first sector if the header and continuation can share a buffer.
4. spl:load_simple_fit → spl:fit_image_get_data_position · 3 misses, 6,792 inclusive instructions. Only omit the search if the package guarantees offsets.
5. spl:udelay → spl:schedule · investigate calls before spl:cyclic_register. Preserve later callback service.
6. spl:board_init_f → spl:sunxi_sram_init · remove empty hooks only where the linked result is unused.

- spl:header · unknown real poll lengths, alternate card responses and electrical margins. See [cut dependencies](../../LOADER_WEB.md).
