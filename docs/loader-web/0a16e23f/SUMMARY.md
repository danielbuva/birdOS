# spl:header → bl31:entry · 0a16e23f

- spl:header · loader.bin SHA-256 `0a16e23f51cd4efda67ddf63b04b5ab25ffe56ea47eb0aef2328a00e931ef1d4`
- spl:_start · spl.elf SHA-256 `cca62faa6ebbdc7e6630d473eeb3b41eee7a0625454fc927114eba8b63c5b48f`
- spl:header · raw JSON SHA-256 `7475e676fa590c1d84033c2524d7f26ffb1845a970d6662465d51d42dc17b268`. Recreate with `python3 -B tools/loader-web/build.py PACKAGE`.
- rom:entry · closed ROM. Host simulation only. No device timings or installation claim. See [method and legend](../../LOADER_WEB.md).

## spl:header · successful path in order

1. rom:entry → spl:header → spl:switch32 → spl:_start → spl:reset → spl:_main. The CPU restarts in 64-bit mode.
2. spl:board_init_f → spl:clock_init → spl:preloader_console_init → spl:i2c_init → spl:sunxi_board_init (chronological milestones).
3. spl:sunxi_dram_init probes rank, width, columns and rows, then publishes capacity through spl:sunxi_board_init.
4. spl:spl_relocate_stack_gd → spl:board_init_r → spl:spl_mmc_load_image → spl:spl_mmc_load. The stack moves into RAM before the card reads.
5. spl:h_spl_load_read · sector + count in order 96+1, 96+3, 792+81, 99+693, 873+71.
6. spl:jump_to_image → bl31:entry at 0x40000000. No instruction there is counted.

## spl:_main · costs and coverage

- spl:header · 112,432 instruction visits, including 25,518 through the return of spl:board_init_f and 86,914 after it.
- spl:header · 201 ran, 57 possible only, 2 with no path found. Includes assembly entries. Boundaries excluded.
- spl:header · 13 unexecuted register branches have unknown targets. Function pointers are possible entries only.
- spl:header · 7,861 transfer events. The order file repeats identical blocks at most 256 events long. No recorded exception or secure monitor call.
- spl:header · CPU loads / stores by target, SRAM 5,016 / 4,110, DRAM 15,232 / 11,489, registers 1,268 / 2,132. Card requests 434,688 bytes.
- spl:spl_mmc_load_image · MMU and data cache off throughout. Instruction cache on inside the card wrapper only.
- spl:preloader_console_init · 53 calls to spl:ns16550_putc. Serial initialization remains.
- spl:udelay · 109 requests totaling 7,754 microseconds. Polls and model counter steps are separate.

| Branch below spl:_main | Entries | Own instructions | Inclusive instructions | Direct delay requests (µs) |
|---|---:|---:|---:|---:|
| spl:board_init_f | 1 | 35 | 25,176 | 0 |
| spl:sunxi_board_init | 1 | 51 | 21,095 | 0 |
| spl:sunxi_dram_init | 1 | 112 | 16,453 | 0 |
| spl:mctl_core_init | 4 | 6,807 | 15,363 | 5,212 |
| spl:preloader_console_init | 1 | 13 | 1,667 | 0 |
| spl:board_init_r | 1 | 82 | 86,407 | 0 |
| spl:spl_mmc_load | 1 | 91 | 86,018 | 0 |
| spl:mmc_init | 1 | 320 | 5,453 | 0 |
| spl:spl_load_simple_fit | 1 | 141 | 77,274 | 0 |
| spl:h_spl_load_read | 5 | 120 | 8,159 | 0 |
| spl:sunxi_mmc_send_cmd_legacy | 28 | 7,106 | 10,191 | 0 |
| spl:memcpy | 10 | 27,555 | 27,555 | 0 |
| spl:fdt_next_tag | 316 | 12,723 | 23,319 | 0 |
| spl:udelay | 109 | 1,962 | 8,781 | 0 |
| spl:schedule | 111 | 2,220 | 2,220 | 0 |

### spl:board_init_f · counter reconciliation

- spl:header · BOOT_AUDIT rounds a different loader to 0.81 million. This build uses descriptor transfers for the large reads. No exact cross-build residual can be derived from that rounded figure.
- spl:board_init_f · 84,663 visits in the existing post-return reader. Add 25,518 earlier and 2,251 for changed hook coverage after return.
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
- spl:jump_to_image · 3,771 returns. spl:board_init_r and its live callers hand off instead.
- spl:clock_h6_set_cpu_pll · two clock setups. spl:mmc_update_clk · six updates. Different settings can be necessary.
- spl:jump_to_image · later use of registers, RAM, the control tree and card state is outside this run. See state.tsv for evidence.

### spl:header · never entered

- spl:__mmc_switch.constprop.0 · spl:mmc_set_card_speed.constprop.0 at 0x26880: 0x26858 b.hi #0x268d4 falls through on straight-line approach
- spl:__twsi_i2c_reinit.constprop.0 · two-wire controller reports bus error (spl:twsi_i2c_read at 0x25f3c: 0x25f38 cbnz w1, #0x25f40 falls through on straight-line approach)
- spl:_serial_setbrg · serial bit rate changed (spl:eserial1_setbrg at 0x28d48)
- spl:_vprintf.isra.0 · formatter invoked for a message (spl:printf at 0x25704)
- spl:back_in_32 · spl:return_to_fel at 0x22d64: 32-bit restart for ROM recovery
- spl:cpu_mmc_init · board card initialization returns a negative value (spl:mmc_initialize at 0x2799c: 0x27994 tbz w0, #0x1f, #0x279a0 falls through on straight-line approach)
- spl:default_spl_mmc_emmc_boot_partition · default embedded card partition requested (spl:spl_mmc_emmc_boot_partition at 0x23c30)
- spl:disable_interrupts · reset requested (spl:do_reset at 0x22e44)
- spl:do_reset · fatal path requests reset (spl:panic_finish at 0x25118)
- spl:eserial1_getc · serial input callback requested (linked pointer at 0x29a30, dispatch unknown)
- spl:eserial1_putc · single character serial callback requested (linked pointer at 0x29a40, dispatch unknown)
- spl:eserial1_setbrg · serial baud rate callback requested (linked pointer at 0x29a28, dispatch unknown)
- spl:eserial1_tstc · serial input availability callback requested (linked pointer at 0x29a38, dispatch unknown)
- spl:fdt_get_alias_namelen · tree path starts with an alias (spl:fdt_path_offset_namelen at 0x24c84: 0x24c60 b.eq #0x24d14 falls through on straight-line approach)
- spl:fdt_next_subnode · continue the configuration search (spl:fit_find_config_node at 0x24248: 0x2423c cbz w0, #0x24254 falls through on straight-line approach)
- spl:fflush.part.0 · spl:flush at 0x24308: 0x24300 b.ne #0x2430c falls through on straight-line approach
- spl:fit_image_get_emb_data · data embedded in the tree (spl:load_simple_fit at 0x236fc)
- spl:flush · flush after panic output (spl:panic_finish at 0x25104)
- spl:fputs.part.0 · console device output selected (spl:puts at 0x242e0: 0x242d8 tbz w2, #1, #0x242e4 falls through on straight-line approach)
- spl:h616_lpddr3_set_timing_params · spl:mctl_core_init at 0x20d5c: LPDDR3 timing selection
- spl:hang · spl:sunxi_mmc_send_cmd_legacy at 0x286e4: 0x286e0 tbnz w0, #0x10, #0x286e8 falls through on straight-line approach
- spl:mmc_berase · block erase callback requested, stub returns zero (spl:mmc_create forms address at 0x27be8, dispatch unknown)
- spl:mmc_bwrite · block write callback requested, stub returns zero (spl:mmc_create forms address at 0x27bdc, dispatch unknown)
- spl:mmc_cyclic_cd_poll · registered card-detect callback becomes due (spl:mmc_init forms address at 0x278c0, dispatch unknown)
- spl:mmc_deinit · card absent when the registered callback checks presence (spl:mmc_cyclic_cd_poll at 0x27948: 0x27940 cbnz w0, #0x27950 falls through on straight-line approach)
- spl:mmc_get_dev · block driver device lookup requested (linked pointer at 0x29a88, dispatch unknown)
- spl:mmc_read_and_compare_ext_csd · spl:mmc_init at 0x277c4: 0x27794 b.hi #0x2788c falls through on straight-line approach
- spl:mmc_send_ext_csd · read extended MMC card registers (spl:mmc_read_and_compare_ext_csd at 0x267c8)
- spl:mmc_send_op_cond_iter · MMC identification rather than successful SD identification (spl:mmc_init at 0x27010: 0x26ff0 tbnz w0, #0x1f, #0x2703c falls through on straight-line approach)
- spl:mmc_send_status · spl:__mmc_switch.constprop.0 at 0x264dc: 0x264cc b.ne #0x26514 falls through on straight-line approach
- spl:mmc_set_card_speed.constprop.0 · MMC speed switch requested (spl:mmc_init at 0x27748)
- spl:mmc_switch · MMC configuration change (spl:mmc_init at 0x27660: 0x27648 b.eq #0x27708 falls through on straight-line approach)
- spl:mmc_switch_part · different hardware partition selected (spl:mmc_select_hwpartp at 0x27a5c: 0x27a54 b.eq #0x27a74 falls through on straight-line approach)
- spl:ns16550_getc · read requested from serial input (spl:eserial1_getc at 0x28cf0)
- spl:ns16550_reinit · serial bit rate changed (spl:_serial_setbrg at 0x28d40)
- spl:ns16550_tstc · test for pending input (spl:eserial1_tstc at 0x28ce0)
- spl:panic · spl:sunxi_board_init at 0x22fe0: fatal error path
- spl:panic_finish · fatal path after diagnostic (spl:panic at 0x2516c)
- spl:pmic_bus_clrbits · regulator disable path (spl:axp_set_dcdc at 0x28ad4: 0x28ab4 cbnz w1, #0x28ad8 falls through on straight-line approach)
- spl:printf · formatted diagnostic requested (spl:mmc_bread at 0x2663c: 0x26630 b.ls #0x26664 falls through on straight-line approach)
- spl:putc · output a formatted character (spl:putc_normal at 0x25174)
- spl:putc_normal · formatter emits a character through its callback (spl:vprintf forms address at 0x25678, dispatch unknown)
- spl:reset_cpu · reset requested (spl:do_reset at 0x22e4c)
- spl:reset_misc · reset requested (spl:do_reset at 0x22e48)
- spl:return_to_fel · spl:spl_board_load_image at 0x202a4: ROM recovery loader selected
- spl:serial_putc · character routed to serial console (spl:putc at 0x242c0)
- spl:spl_board_load_image · board loader selected for ROM recovery (linked pointer at 0x29af0, dispatch unknown)
- spl:spl_get_image_pos · raw image header needs a position (spl:spl_set_header_raw_uboot at 0x231a8)
- spl:spl_get_image_size · raw image header needs a size (spl:spl_set_header_raw_uboot at 0x231c8: 0x231c4 b.hi #0x231d0 falls through on straight-line approach)
- spl:spl_mmc_emmc_boot_partition · embedded card boot partition path (spl:spl_mmc_load at 0x23d80)
- spl:spl_parse_board_header · check for a board-specific header (spl:spl_parse_image_header at 0x2322c)
- spl:spl_parse_image_header · alternative to the simple FIT load (spl:spl_mmc_load at 0x23e7c)
- spl:spl_parse_legacy_header · spl:spl_parse_image_header at 0x23214: 0x2320c b.ne #0x23218 falls through on straight-line approach
- spl:spl_set_header_raw_uboot · raw image header fallback (spl:spl_parse_image_header at 0x23238: 0x23230 cbz w0, #0x2323c falls through on straight-line approach)
- spl:twsi_i2c_probe · adapter probe operation selected (linked pointer at 0x29aa0, dispatch unknown)
- spl:twsi_i2c_set_bus_speed · adapter speed change requested (linked pointer at 0x29ab8, dispatch unknown)
- spl:vprintf · formatted diagnostic with argument list (spl:panic at 0x25168)
- No path found for spl:c_runtime_cpu_setup, spl:smp_kick_all_cpus. Unresolved indirect sites limit this result.

### spl:board_init_f · ranked review, opinions only

1. spl:preloader_console_init → spl:puts · remove only the banner. Preserve serial errors. BOOT_AUDIT 8.
2. spl:twsi_i2c_init → spl:udelay · 2,000 µs after soft reset before divider setup and power-chip access. The comparison with 20,000 µs tests ordering only. Minimum safe delay unknown. Keep recovery separate. Absent from BOOT_AUDIT.
3. spl:load_simple_fit → spl:memmove · align the control tree destination with its transfer. Preserve the exact location expected by the next stage.
4. spl:spl_mmc_load → spl:h_spl_load_read · avoid rereading the first sector if the header and continuation can share a buffer.
5. spl:load_simple_fit → spl:fit_image_get_data_position · 3 misses, 6,792 inclusive instructions. Only omit the search if the package guarantees offsets.
6. spl:udelay → spl:schedule · investigate calls before spl:cyclic_register. Preserve later callback service.
7. spl:board_init_f → spl:sunxi_sram_init · remove empty hooks only where the linked result is unused.

- spl:header · unknown real poll lengths, alternate card responses and electrical margins. See [cut dependencies](../../LOADER_WEB.md).
