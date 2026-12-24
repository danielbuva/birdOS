# SPDX-License-Identifier: GPL-2.0-or-later
"""Read linked symbols alongside the decoded operations. Keep editorial calls separate."""

from collections import Counter, defaultdict

from graph import A32, BL31, HEADER, UNKNOWN
from replay import sha

# Descriptions apply to the linked roles in the H700 SPL, including its
# assembly entries. Unknown symbols in another build stay explicitly unknown.
ROLES = {
    "entry": "Marks a stage boundary.",
    "header": "Branches past the card image header in 32-bit mode.",
    "switch32": "Saves ROM state, samples the counter and requests a 64-bit reset.",
    "_start": "Branches into 64-bit reset code.",
    "reset": "Branches to the boot parameter hook.",
    "lowlevel_init": "Copies the link register to x29 and back before returning.",
    "save_boot_params_ret": "Sets exception controls, counter frequency and stack selection before entering the runtime.",
    "save_boot_params": "Branches back to the reset continuation.",
    "apply_core_errata": "Selects the processor-specific branch by the processor identification register.",
    "_main": "Reserves global data, runs early board setup, relocates the stack and clears static storage.",
    "board_init_f": "Initializes clocks, console and the power bus before board-specific setup.",
    "board_init_r": "Selects the boot device, dispatches its image loader and hands off the result.",
    "sunxi_board_init": "Programs the power rails, detects RAM and publishes its size.",
    "get_spl_header": "Locates the boot header and checks its version.",
    "get_spl_dt_name": "Reads the board tree name from the header.",
    "sunxi_get_boot_source": "Reads the source recorded by the ROM.",
    "sunxi_get_boot_device": "Translates the boot source into a loader device.",
    "sunxi_get_spl_size": "Reads the first stage size from its header.",
    "spl_board_load_image": "Restores the saved ROM recovery handoff.",
    "spl_boot_device": "Selects the board boot device.",
    "board_boot_order": "Supplies the device order for image loading.",
    "return_to_fel": "Requests a 32-bit reset to return to the ROM recovery service.",
    "back_in_32": "Restores saved 32-bit registers and branches to the saved ROM address.",
    "board_init_f_alloc_reserve": "Computes the aligned early stack reservation.",
    "board_init_f_init_reserve": "Initializes the reserved global data area.",
    "spl_relocate_stack_gd": "Copies global data to RAM and returns the new stack base.",
    "spl_set_bd": "Installs the board data pointer if missing.",
    "spl_init": "Sets up common first-stage runtime state.",
    "jump_to_image": "Completes the stage marks and branches to the image entry address.",
    "sunxi_dram_strap_start": "Enables the pull-up for the RAM type input.",
    "sunxi_dram_strap_mvolt": "Samples the board strap to select the RAM supply voltage.",
    "sunxi_dram_init": "Probes memory geometry, configures the controller and returns capacity.",
    "mctl_auto_detect_rank_width": "Tests rank and bus width combinations.",
    "mctl_auto_detect_dram_size": "Probes row and column aliasing to size memory.",
    "mctl_core_init": "Programs the RAM controller and physical interface and calibrates reads.",
    "mctl_await_completion": "Polls a register until masked bits match or the deadline expires.",
    "mctl_calc_size": "Computes capacity from the selected geometry.",
    "mctl_set_timing_params": "Writes the selected memory timing parameters.",
    "h616_lpddr3_set_timing_params": "Programs timings for the LPDDR3 selection.",
    "mctl_write_pattern": "Writes a test pattern for a memory alias probe.",
    "mctl_check_pattern": "Checks the alias probe against the test pattern.",
    "clock_init": "Runs board clock setup.",
    "clock_init_safe": "Programs the initial clock sources and dividers.",
    "clock_init_uart": "Enables the serial port clock.",
    "clock_set_pll1": "Selects the processor clock rate.",
    "clock_h6_set_cpu_pll": "Programs the processor clock multiplier and waits for lock.",
    "clock_twi_onoff": "Controls the two-wire bus clock gate.",
    "clock_get_pll6": "Derives the peripheral clock frequency.",
    "pmic_bus_init": "Initializes communication with the power controller.",
    "pmic_bus_read": "Reads a power controller register.",
    "pmic_bus_write": "Writes a power controller register.",
    "pmic_bus_setbits": "Sets selected bits in a power controller register.",
    "pmic_bus_clrbits": "Clears selected bits in a power controller register.",
    "axp_init": "Initializes access to the AXP power chip.",
    "axp_set_dcdc": "Converts a voltage request to regulator settings.",
    "axp_set_dcdc2": "Selects the processor supply voltage.",
    "axp_set_dcdc3": "Selects the RAM supply voltage.",
    "BANK_TO_GPIO": "Resolves a pin bank to its register block.",
    "sunxi_gpio_set_cfgbank": "Changes the pin function in a bank register.",
    "sunxi_gpio_set_cfgpin": "Selects a pin function.",
    "sunxi_gpio_set_drv_bank": "Changes drive strength in a bank register.",
    "sunxi_gpio_set_drv": "Selects pin drive strength.",
    "sunxi_gpio_set_pull_bank": "Changes pull resistors in a bank register.",
    "sunxi_gpio_set_pull": "Selects the pull resistor for a pin.",
    "gpio_get_value": "Reads a digital pin level.",
    "i2c_get_adapter": "Looks up the two-wire adapter.",
    "i2c_init_board": "Configures the board pins for the two-wire bus.",
    "i2c_init_bus": "Initializes the selected two-wire adapter.",
    "i2c_init": "Starts the two-wire bus at the requested rate.",
    "i2c_read": "Dispatches a register read to the bus adapter.",
    "i2c_write": "Dispatches a register write to the bus adapter.",
    "i2c_begin": "Starts a transaction and addresses the target.",
    "twsi_get_base": "Finds the two-wire controller register base.",
    "twsi_stop": "Sends a stop condition on the two-wire bus.",
    "twsi_wait": "Checks completion and status of a two-wire transfer.",
    "__twsi_i2c_reinit": "Restores the two-wire controller after reset.",
    "__twsi_i2c_set_bus_speed": "Computes and programs a two-wire clock divider.",
    "twsi_i2c_init": "Resets and configures the two-wire controller.",
    "twsi_i2c_probe": "Checks for an acknowledgement at a bus address.",
    "twsi_i2c_set_bus_speed": "Changes the controller bus speed.",
    "twsi_i2c_write": "Sends register data over the two-wire controller.",
    "twsi_i2c_read": "Receives register data over the two-wire controller.",
    "get_tbclk": "Reads the architectural counter frequency.",
    "get_ticks": "Samples the physical counter and records its low word.",
    "get_timer": "Returns elapsed milliseconds relative to the supplied base.",
    "get_timer_us": "Returns elapsed microseconds relative to the supplied base.",
    "timer_get_us": "Reads the timer in microseconds.",
    "usec_to_tick": "Converts a requested delay to counter ticks.",
    "__udelay": "Spins on the physical counter until the requested interval passes.",
    "udelay": "Services scheduled work and splits a delay into bounded requests.",
    "schedule": "Checks the cyclic callback list and dispatches due work.",
    "cyclic_register": "Adds a periodic callback to the schedule.",
    "cyclic_unregister": "Removes a periodic callback from the schedule.",
    "preloader_console_init": "Initializes the serial console and marks it available.",
    "get_current": "Finds the active serial device.",
    "default_serial_console": "Returns the default serial device.",
    "serial_init": "Starts the selected serial device.",
    "serial_putc": "Dispatches one character to the serial driver.",
    "serial_puts": "Dispatches a string to the serial driver.",
    "_serial_putc": "Handles line endings and sends a character.",
    "_serial_puts": "Sends a string one character at a time.",
    "eserial1_puts": "Sends a string through the first serial port.",
    "eserial1_putc": "Sends a character through the first serial port.",
    "eserial1_tstc": "Checks the first serial port for input.",
    "eserial1_getc": "Receives a byte from the first serial port.",
    "eserial1_init": "Initializes the first serial port.",
    "eserial1_setbrg": "Sets the first serial port baud rate.",
    "_serial_setbrg": "Applies the requested serial bit rate.",
    "ns16550_calc_divisor": "Calculates the serial clock divisor.",
    "ns16550_setbrg": "Writes the serial divisor registers.",
    "ns16550_init": "Waits for the transmitter and configures the serial port.",
    "ns16550_reinit": "Reprograms the serial port.",
    "ns16550_putc": "Waits for transmit space and writes a byte.",
    "ns16550_getc": "Waits for received data and reads a byte.",
    "ns16550_tstc": "Checks the receive-ready flag.",
    "console_puts_select": "Selects an output for a console string.",
    "fputs": "Writes a string to a selected output.",
    "fflush": "Requests a flush on a selected output.",
    "flush": "Flushes console output.",
    "putc": "Routes a single console character.",
    "puts": "Routes a console string.",
    "putc_normal": "Emits a character for the formatter.",
    "printf": "Formats and prints a message.",
    "vprintf": "Prints a format string with an argument list.",
    "_vprintf": "Interprets format conversions and emits characters.",
    "panic": "Reports a fatal error.",
    "panic_finish": "Finishes error output and enters the fatal path.",
    "hang": "Stops normal boot after a fatal error.",
    "reset_cpu": "Requests a processor restart.",
    "do_reset": "Runs the reset sequence.",
    "memcpy": "Copies bytes from one memory region to another.",
    "memmove": "Moves bytes with overlap handling.",
    "memset": "Fills a memory range with a byte value.",
    "memcmp": "Compares two byte sequences.",
    "memchr": "Locates a byte in a bounded region.",
    "strlen": "Counts characters up to the terminating zero.",
    "strcpy": "Copies a terminated string.",
    "strchr": "Finds a character in a string.",
    "strcmp": "Compares two terminated strings.",
    "alloc_simple": "Reserves space from the early allocation area.",
    "malloc_simple": "Allocates a block from the early heap.",
    "memalign_simple": "Allocates aligned space from the early heap.",
    "calloc": "Allocates and clears a block of memory.",
}
ROLES.update(
    {
        "board_spl_mmc_get_uboot_raw_sector": "Calculates the firmware sector from the boot source and first-stage length.",
        "spl_mmc_boot_mode": "Selects the card image access mode.",
        "board_mmc_init": "Sets up the board card interface.",
        "board_fit_config_name_match": "Compares a candidate configuration with the board name.",
        "spl_get_image_pos": "Reads the packaged image position.",
        "spl_get_image_size": "Reads the packaged image length.",
        "spl_get_load_buffer": "Computes a destination in the load buffer.",
        "spl_set_header_raw_uboot": "Fills the metadata for a raw boot image.",
        "spl_parse_board_header": "Handles a board-specific image header.",
        "spl_parse_legacy_header": "Handles the legacy image header format.",
        "spl_parse_image_header": "Selects how to interpret the image header.",
        "spl_fit_get_image_node": "Locates an image node in the firmware tree.",
        "spl_fit_image_get_os": "Reads the image operating system tag.",
        "load_simple_fit": "Loads image data described by the selected firmware node.",
        "spl_fit_append_fdt": "Places the control tree after the payload.",
        "board_spl_fit_size_align": "Supplies board alignment for the firmware tree size.",
        "board_spl_fit_buffer_addr": "Selects the temporary firmware tree buffer.",
        "spl_load_simple_fit": "Resolves a firmware configuration and loads its images.",
        "h_spl_load_read": "Translates a byte-range request to block reads and marks completion.",
        "spl_mmc_get_uboot_raw_sector": "Provides the raw card sector for firmware.",
        "default_spl_mmc_emmc_boot_partition": "Selects a default embedded-card boot partition.",
        "spl_mmc_emmc_boot_partition": "Determines the embedded-card boot partition.",
        "spl_mmc_load": "Initializes a card and loads the next boot image.",
        "spl_mmc_load_image": "Brackets the card loader with instruction cache control.",
        "fit_image_get_address": "Reads an address property from the firmware tree.",
        "fit_image_get_load": "Reads the load address.",
        "fit_image_get_entry": "Reads the entry address.",
        "fit_image_get_emb_data": "Locates data embedded in a tree property.",
        "fit_image_get_data_offset": "Reads the offset of external image data.",
        "fit_image_get_data_position": "Reads the absolute image data position.",
        "fit_image_get_data_size": "Reads the external image size.",
        "fit_find_config_node": "Searches for a matching firmware configuration.",
        "fdt_offset_ptr": "Maps a structure offset to a checked pointer.",
        "fdt_next_tag": "Decodes a tree token and advances to the next one.",
        "fdt_check_node_offset_": "Checks that an offset points to a node.",
        "fdt_check_prop_offset_": "Checks that an offset points to a property.",
        "fdt_next_node": "Walks to the next node while tracking tree depth.",
        "fdt_first_subnode": "Finds the first child node.",
        "fdt_next_subnode": "Finds the next sibling node.",
        "fdt_get_property_by_offset_": "Retrieves a property at a structure offset.",
        "nextprop_": "Scans tokens for the next property.",
        "fdt_get_string": "Finds text in the tree string table.",
        "fdt_get_name": "Reads a node name.",
        "fdt_subnode_offset_namelen": "Looks up a child by a bounded name.",
        "fdt_subnode_offset": "Looks up a named child.",
        "fdt_first_property_offset": "Finds the first property of a node.",
        "fdt_next_property_offset": "Finds the property following an offset.",
        "fdt_get_property_namelen_": "Searches a node for a named property.",
        "fdt_getprop_namelen": "Returns the value of a property with a bounded name.",
        "fdt_getprop": "Returns a named property value.",
        "fdt_get_alias_namelen": "Resolves a bounded alias in the tree.",
        "fdt_path_offset_namelen": "Walks a bounded path through the tree.",
        "fdt_path_offset": "Looks up a node by its path.",
        "mmc_set_ios": "Dispatches clock and bus width settings to the host.",
        "mmc_set_capacity": "Selects capacity for the active partition.",
        "mmc_send_cmd": "Dispatches a card command to the controller.",
        "mmc_send_cmd_retry": "Applies the retry policy to a card command.",
        "mmc_go_idle": "Requests idle state with card command zero.",
        "mmc_send_op_cond_iter": "Queries card operating conditions.",
        "sd_get_capabilities": "Reads the SD card capabilities.",
        "mmc_send_status": "Queries the current card status.",
        "__mmc_switch": "Issues a card configuration switch and checks completion.",
        "mmc_set_blocklen": "Selects the transfer block length.",
        "mmc_send_stop_transmission": "Requests a stop for a multiblock transfer.",
        "mmc_bread": "Splits a block read into card operations.",
        "mmc_send_ext_csd": "Reads the extended card register set.",
        "mmc_read_and_compare_ext_csd": "Compares card registers after bus changes.",
        "mmc_set_card_speed": "Selects a card transfer speed.",
        "mmc_switch": "Requests a card configuration change.",
        "mmc_startup_v4": "Configures version four or later MMC features.",
        "mmc_switch_part": "Switches the active card partition.",
        "mmc_getcd": "Checks card presence.",
        "mmc_set_clock": "Applies a card clock within host limits.",
        "mmc_get_op_cond": "Negotiates card operating conditions.",
        "mmc_start_init": "Starts the card power and identification sequence.",
        "mmc_init": "Completes card identification and mode selection with retry handling.",
        "mmc_deinit": "Deactivates a card.",
        "mmc_cyclic_cd_poll": "Checks for removal of an initialized card.",
        "mmc_initialize": "Creates the card device list and initializes the board interface.",
        "find_mmc_device": "Searches the card list by device number.",
        "mmc_select_hwpartp": "Selects a hardware partition on the requested device.",
        "mmc_get_dev": "Finds the block device for a card.",
        "mmc_get_next_devnum": "Allocates the next card device number.",
        "mmc_get_blk_desc": "Returns a pointer to the card block descriptor.",
        "mmc_do_preinit": "Starts initialization of cards flagged for early setup.",
        "mmc_list_init": "Initializes the linked list of cards.",
        "mmc_list_add": "Links a card into the device list.",
        "mmc_create": "Allocates the card object and configures its block operations.",
        "sunxi_mmc_core_init": "Resets the card controller and programs transfer thresholds.",
        "mmc_set_mod_clk": "Computes and applies a card controller clock divider.",
        "mmc_update_clk": "Issues a clock update and checks completion.",
        "sunxi_mmc_set_ios_legacy": "Programs the card controller clock and bus width.",
        "sunxi_mmc_send_cmd_legacy": "Sends commands and transfers data through the Sunxi card controller.",
        "sunxi_mmc_init": "Registers and configures the Sunxi card host.",
        "bird_wait": "Chooses the short or full card delay.",
        "bird_reset_done": "Polls for the controller reset bits to clear.",
        "bird_timeout": "Checks a read deadline including the recovery budget.",
        "bird_read": "Transfers card blocks through a descriptor chain and checks completion.",
        "bird_reset_host": "Resets the card host after a transfer fault.",
        "bird_stop": "Aborts a multiblock card transaction.",
        "mmc_rint_wait": "Waits for a card interrupt status or an error.",
        "blk_driver_lookup_type": "Finds a registered block driver by type.",
        "blk_dselect_hwpart": "Dispatches hardware partition selection to the block driver.",
    }
)


def describe(fn, text, status):
    name = fn.split(":", 1)[1].split("@")[0].split(".")[0]
    purpose = ROLES.get(name, UNKNOWN)
    if status == "boundary":
        return purpose, "needed", "Defines the scope of the trace."
    pc = text.start[fn]
    op, args = text.ins.get(pc, ("", ""))
    if name in ("board_spl_fit_size_align", "spl_load_simple_fit_fix_load"):
        return (
            "Returns its input unchanged.",
            "question",
            "Keep identity semantics when removing the call.",
        )
    if op == "ret":
        return (
            "Returns immediately without changing state.",
            "cut",
            "Empty hook here. Check overrides before removal.",
        )
    if (
        op == "mov"
        and args.startswith(("w0, #", "x0, #"))
        and text.ins.get(pc + 4, ("",))[0] == "ret"
    ):
        return (
            f"Returns the constant {args.split('#')[1]}.",
            "question",
            "Preserve the result at each caller.",
        )
    if name.startswith(("mctl_", "sunxi_dram", "h616_lpddr")):
        return (
            purpose,
            "needed",
            "Live memory setup and verification. Any change to training: dani decides.",
        )
    if name == "twsi_i2c_init":
        return (
            purpose,
            "question",
            "Keep power bus setup. The minimum delay between controller reset and programming the divider is unknown.",
        )
    if name == "memmove":
        return (
            purpose,
            "question",
            "Review the control tree placement offset. Other copies still need overlap handling.",
        )
    if name in ("puts", "serial_puts", "_serial_puts", "eserial1_puts"):
        return (
            purpose,
            "question",
            (
                "Drop the banner call site only. Preserve diagnostics."
                if any(
                    text.owner[pc] == "spl:preloader_console_init"
                    and text.owner[dest] == "spl:puts"
                    for pc, (dest, _) in text.direct.items()
                )
                else "Keep the remaining serial error paths."
            ),
        )
    if name.startswith(("fit_", "spl_fit_", "fdt_", "nextprop_")):
        return (
            purpose,
            "question",
            "Review repeated metadata walks while preserving bounds and image selection.",
        )
    if name in (
        "schedule",
        "cyclic_register",
        "cyclic_unregister",
        "mmc_cyclic_cd_poll",
    ):
        return (
            purpose,
            "question",
            "Check callback registration and removal handling before specializing.",
        )
    if status != "ran":
        return (
            purpose,
            "question",
            "Keep until alternate inputs, faults and recovery are checked.",
        )
    if purpose == UNKNOWN:
        return purpose, "question", "Role not reviewed."
    return (
        purpose,
        "needed",
        "Retain for the observed "
        + {
            "arch": "board and processor setup",
            "common": "boot sequence",
            "drivers": "device path",
            "lib": "runtime support",
            "board": "board initialization",
        }.get(text.loc[fn].split("/")[0], "boot path")
        + ".",
    )


def delay_device(caller):
    if "mmc" in caller or "bird_" in caller:
        return "card controller or card"
    if "twsi" in caller or "i2c" in caller:
        return "two-wire power bus"
    if "mctl" in caller:
        return "RAM clock, controller or physical interface"
    if "clock" in caller:
        return "clock generator"
    if "strap" in caller:
        return "RAM type input"
    if "sunxi_board_init" in caller:
        return "RAM supply"
    return UNKNOWN


POLL = {
    0x03001000: "processor clock lock",
    0x03001010: "memory clock lock",
    0x03001020: "peripheral clock lock",
    0x047FB004: "RAM operating mode",
    0x047FB010: "RAM controller status",
    0x047FB1BC: "RAM interface initialization",
    0x047FB324: "RAM controller update acknowledgement",
    0x04800180: "RAM physical interface initialization",
    0x04800184: "RAM read calibration",
    0x0708140C: "two-wire transfer completion",
    0x07081410: "two-wire bus state",
    0x05000014: "serial line status",
    0x04020000: "card controller reset",
    0x04020018: "card clock command completion",
    0x04020038: "card command or data completion and error flags",
    0x0402003C: "card busy or receive queue level",
    0x04020080: "card transfer engine reset",
    0x04020088: "card transfer engine completion and errors",
}


def waits(boot, trace):
    rec = boot.rec
    requests = defaultdict(list)
    for position, duration in rec.args.items():
        requests[rec.pcs[position - 2]].append(duration)
    for site, (target, _) in trace.text.direct.items():
        if target == boot.sym["udelay"]:
            requests.setdefault(site, [])
    for pc, delays in requests.items():
        caller = trace.text.owner[pc]
        constant = UNKNOWN
        if not delays:
            for back in (4, 8):
                op, args = trace.text.ins.get(pc - back, ("", ""))
                if op == "mov" and args.startswith("x0, #"):
                    constant = int(args.split("#")[1], 0)
                    break
                if "x0" in args or "w0" in args or op in ("b", "bl", "ret"):
                    break
        parts = [f"{n} x {v} us" for v, n in sorted(Counter(delays).items())]
        yield [
            "delay",
            delay_device(caller),
            caller,
            "spl:udelay",
            hex(pc),
            len(delays),
            sum(delays) if delays else constant,
            "recorded" if delays else "static",
            ", ".join(parts) or "per invocation if reached, zero observed",
        ]
    # The application-specific operating-condition command can repeat on a busy card.
    commands = [
        (rec.pcs[i - 1], value & 63)
        for i, op, addr, _, value in rec.memory
        if op == "W" and addr == 0x4020018 and not value & (1 << 21)
    ]
    ready = [pc for pc, n in commands if n == 41]
    assert len(ready) == boot.polls
    yield [
        "poll",
        "SD operating condition",
        "spl:mmc_get_op_cond",
        "hardware:0x4020018",
        hex(ready[0]),
        len(ready),
        "none",
        "recorded",
        "ACMD41 ready on first reply. Busy retries use spl:bird_wait.",
    ]
    yield [
        "poll",
        "64-bit reset",
        "spl:switch32",
        "hardware:reset",
        "0x20158",
        1,
        "none",
        "recorded",
        "wait for interrupt at modeled reset",
    ]
    reads = Counter()
    for pos, op, addr, _, _ in rec.memory:
        if (
            op == "R"
            and boot.sym["bird_des"] <= addr < boot.sym["bird_des"] + 192
            and (addr - boot.sym["bird_des"]) % 16 == 0
        ):
            pc = rec.pcs[pos - 1]
            reads[trace.text.owner[pc], pc, boot.sym["bird_des"]] += 1
        if op != "R" or addr not in POLL:
            continue
        pc = rec.pcs[pos - 1]
        name = trace.text.owner[pc]
        reads[name, pc, addr] += 1
    for (name, pc, addr), count in reads.items():
        if not poll_site(name, pc, addr, trace.text):
            continue
        yield [
            "poll",
            POLL.get(addr, "card transfer descriptor ownership"),
            name,
            f"hardware:{addr:#x}",
            hex(pc),
            count,
            "none",
            "recorded",
            "register reads, including the successful test. No fixed delay in the load.",
        ]
    for pc, (op, args) in trace.text.ins.items():
        owner = trace.text.owner[pc]
        if op == "wfi":
            yield [
                "poll",
                "32-bit recovery reset",
                owner,
                "hardware:reset",
                hex(pc),
                0,
                "none",
                "static",
                "wait for reset to the saved ROM context",
            ]
        if op == "b" and int(args.lstrip("#"), 0) == pc:
            yield [
                "stop",
                "terminal loop",
                owner,
                "hardware:reset",
                hex(pc),
                trace.hits[pc],
                "none",
                "static",
                "no return before reset",
            ]
        if not trace.hits[pc] and op in ("ldr", "ldrb"):
            if owner == "spl:ns16550_getc" and "#0x14]" in args:
                yield [
                    "poll",
                    "serial receive",
                    owner,
                    "hardware:0x5000014",
                    hex(pc),
                    0,
                    "none",
                    "static",
                    "wait for incoming byte",
                ]
            if owner == "spl:sunxi_mmc_send_cmd_legacy" and "#0x3c]" in args:
                yield [
                    "poll",
                    "card busy",
                    owner,
                    "hardware:0x402003c",
                    hex(pc),
                    0,
                    "none",
                    "static",
                    "busy response or abort",
                ]
        if (
            op == "bl"
            and int(args.lstrip("#"), 0) == boot.sym["gpio_get_value"]
            and "strap" in owner
        ):
            yield [
                "poll",
                "RAM type input",
                owner,
                "spl:gpio_get_value",
                hex(pc),
                trace.hits[pc],
                "none",
                "recorded",
                "retry delay separate",
            ]
        if op == "bl" and int(args.lstrip("#"), 0) == boot.sym["bird_wait"]:
            value = next(
                int(trace.text.ins[pc - n][1].split("#")[1], 0)
                for n in (4, 8)
                if trace.text.ins[pc - n][0] == "mov"
                and trace.text.ins[pc - n][1].startswith("w0, #")
            )
            yield [
                "policy",
                "card wait selection",
                owner,
                "spl:bird_wait",
                hex(pc),
                trace.hits[pc],
                "",
                "static",
                f"short attempt requests 50 us, full attempt {value} us",
            ]
        if (
            op == "bl"
            and int(args.lstrip("#"), 0) == boot.sym["get_ticks"]
            and trace.text.owner[pc] == "spl:__udelay"
        ):
            yield [
                "poll",
                "delay counter",
                "spl:__udelay",
                "spl:get_ticks",
                hex(pc),
                trace.hits[pc],
                "none",
                "recorded",
                "counter sample. Requested delay belongs to the outer udelay call.",
            ]


def state(boot, trace):
    yield from waits(boot, trace)
    assert boot.cache.initial & 0x1005 == 0 and boot.cache.control == boot.cache.initial
    yield [
        "cache",
        "entry",
        HEADER,
        "hardware:processor",
        "0x20000",
        1,
        "",
        "inferred",
        "Modeled reset with MMU, data and instruction caches off.",
    ]
    for line in boot.cache.events:
        if "MSR I=" in line:
            pc, _, flag = line.split()
            yield [
                "cache",
                "SCTLR_EL3",
                trace.text.owner[int(pc, 16)],
                "hardware:processor",
                pc,
                1,
                "",
                "recorded",
                "MMU off, data cache off, instruction cache "
                + ("on" if flag == "I=1" else "off")
                + ".",
            ]
    reset = [
        (i, addr)
        for i, op, addr, _, value in boot.rec.memory
        if op == "W" and addr == 0x7081418 and value == 0
    ]
    for i, addr in reset:
        pc = boot.rec.pcs[i - 1]
        j, following = next(
            (p, a)
            for p, op, a, *_ in boot.rec.memory
            if p > i and op == "W" and 0x7081400 <= a < 0x7081420
        )
        yield [
            "hardware",
            "power bus soft reset",
            trace.text.owner[pc],
            trace.text.owner[boot.rec.pcs[j - 1]],
            hex(pc),
            1,
            "",
            "recorded",
            f"Write zero at {addr:#x}, then {sum(n for k, n in boot.rec.args.items() if i < k < j)} us requested before next controller write at {following:#x}.",
        ]
    costs = [
        ev
        for ev in trace.events
        if ev[0][3] == "spl:fdt_getprop" and ev[0][2] == "call"
    ]
    seen = Counter()
    for (ret, tree, node, prop, ptr), event in zip(
        boot.rec.properties, costs, strict=True
    ):
        caller, site, _, _, _ = event[0]
        assert int(site, 16) + 4 == ret
        item = f"{prop} at node {node}"
        seen[tree, node, prop] += 1
        yield [
            "lookup",
            item,
            caller,
            "spl:fdt_getprop",
            site,
            1,
            "",
            "recorded",
            f"tree {tree:#x}, lookup {seen[tree, node, prop]}, returned {ptr:#x}, {event[3]} inclusive instructions",
        ]
    for (tree, node, prop), count in seen.items():
        if count > 1:
            yield [
                "repeat",
                f"{prop} at node {node}",
                "spl:fdt_getprop",
                f"memory:{tree:#x}",
                hex(boot.sym["fdt_getprop"]),
                count,
                "",
                "recorded",
                "same tree, node and property name",
            ]

    commands = [
        (boot.rec.pcs[i - 1], value & 63)
        for i, op, addr, _, value in boot.rec.memory
        if op == "W" and addr == 0x4020018 and not value & (1 << 21)
    ]
    for pc in sorted({pc for pc, n in commands}):
        indexes = [
            f"{i}={n}" for i, (address, n) in enumerate(commands, 1) if pc == address
        ]
        yield [
            "hardware",
            "card commands",
            trace.text.owner[pc],
            "hardware:0x4020018",
            hex(pc),
            len(indexes),
            "",
            "recorded",
            "ordinal=command number, " + ", ".join(indexes),
        ]
    yield [
        "data",
        "last read mark",
        "spl:h_spl_load_read",
        "spl:jump_to_image",
        "0x20088",
        1,
        "",
        "recorded",
        "read before completion word is set",
    ]
    yield [
        "data",
        "global RAM size",
        "spl:sunxi_board_init",
        "spl:sunxi_board_init",
        "x18+0x20",
        1,
        "",
        "static",
        "stored then read for header conversion to MiB",
    ]
    yield [
        "hardware",
        "serial clock",
        "spl:clock_init_uart",
        "spl:ns16550_init",
        "0x300190c",
        trace.called["spl:clock_init_uart"],
        "",
        "inferred",
        "serial device requires a clock",
    ]
    yield [
        "hardware",
        "CPU clock",
        "spl:clock_set_pll1",
        BL31,
        "0x3001000",
        trace.called["spl:clock_set_pll1"],
        "",
        "inferred",
        "final processor clock configuration, later use unobserved",
    ]
    yield [
        "hardware",
        "DMA shutdown",
        "spl:sunxi_mmc_send_cmd_legacy",
        BL31,
        "0x4020080",
        len(boot.dma.tables),
        "",
        "recorded",
        "engine disabled at handoff, later use unknown",
    ]
    costs = [
        ev[3]
        for ev in trace.events
        if ev[0][3] == "spl:memmove" and ev[0][2] != "return"
    ]
    for (i, dst, src, n), cost in zip(boot.moves, costs, strict=True):
        site = hex(boot.rec.pcs[i - 2])
        yield [
            "data",
            "placement copy",
            "spl:memmove",
            "spl:memcpy",
            site,
            1,
            "",
            "recorded",
            f"{src:#x} to {dst:#x}, {n} bytes, {cost} inclusive instructions",
        ]
    yield [
        "data",
        "registered card callback",
        "spl:mmc_init",
        "spl:mmc_cyclic_cd_poll",
        hex(boot.sym["cyclic_register"]),
        trace.called["spl:cyclic_register"],
        "",
        "static",
        "function address passed to cyclic_register, no recorded dispatch",
    ]
    for pc, (op, args) in trace.text.ins.items():
        if op == "blr" and trace.text.owner[pc] == "spl:schedule":
            yield [
                "data",
                "cyclic callback dispatch",
                "spl:schedule",
                "unknown",
                hex(pc),
                trace.hits[pc],
                "",
                "static",
                "only when a callback is due",
            ]
    yield [
        "hardware",
        "serial output",
        "spl:ns16550_putc",
        "hardware:0x5000000",
        "0x5000000",
        sum(
            1
            for i, op, addr, _, _ in boot.rec.memory
            if op == "W"
            and addr == 0x5000000
            and trace.text.owner.get(boot.rec.pcs[i - 1]) == "spl:ns16550_putc"
        ),
        "",
        "recorded",
        "transmitter data writes",
    ]
    yield [
        "hardware",
        "power bus",
        "spl:twsi_i2c_init",
        "spl:twsi_wait.constprop.0",
        "0x7081400",
        trace.called["spl:twsi_i2c_init"],
        "",
        "inferred",
        "two-wire power controller bus",
    ]
    yield [
        "hardware",
        "processor supply",
        "spl:axp_set_dcdc2",
        "spl:clock_set_pll1",
        "0x84",
        1,
        "",
        "inferred",
        f"power chip register value {boot.pmic.get(0x84, UNKNOWN)}",
    ]
    for pc, fn in trace.text.references.items():
        yield [
            "reference",
            "function address",
            trace.text.owner[pc],
            fn,
            hex(pc),
            trace.hits[pc],
            "",
            "static",
            "address formation, not a call",
        ]
    for fn, addresses in trace.text.pointers.items():
        for addr in addresses:
            yield [
                "reference",
                "linked function pointer",
                HEADER,
                fn,
                hex(addr),
                0,
                "",
                "static",
                "in image data, not an observed dispatch",
            ]
    for position, dest, sector, count in boot.requests:
        yield [
            "data",
            f"card sectors {sector}+{count}",
            "spl:h_spl_load_read",
            "spl:mmc_bread",
            hex(dest),
            1,
            "",
            "recorded",
            f"request at instruction {position}, destination before any placement copy",
        ]
    for i, op, addr, size, value in boot.rec.memory:
        if op == "W" and addr in (0x20017, 0x20020, 0x2002C):
            pc = boot.rec.pcs[i - 1]
            title = {
                0x20017: "header revision",
                0x20020: "tree name offset",
                0x2002C: "tree name",
            }[addr]
            yield [
                "data",
                title,
                trace.text.owner[pc],
                "proper:header",
                hex(pc),
                1,
                "",
                "inferred",
                f"header store at {addr:#x}, later reader outside trace",
            ]
    rec = boot.rec
    # Each slot is a separate state link. The 32-bit store uses two words.
    slots = (
        "entry",
        "rails",
        "RAM ready",
        "card ready",
        "last read",
        "before jump",
        "completion",
    )
    marks = defaultdict(list)
    for i, op, addr, size, value in rec.memory:
        if op == "W" and 0x20068 <= addr < 0x200A0:
            marks[(addr - 0x20068) // 8].append(rec.pcs[i - 1])
        if op == "W" and addr == 0x20024:
            pc = rec.pcs[i - 1]
            yield [
                "data",
                "RAM size",
                trace.text.owner[pc],
                "proper:dram_init",
                hex(pc),
                1,
                "",
                "inferred",
                f"{value} MiB stored in the ROM header at 0x20024. Later reader outside trace.",
            ]
    for slot, sites in sorted(marks.items()):
        writer = A32 if not slot else trace.text.owner[sites[0]]
        item = f"{slots[slot]} at {0x20068 + slot * 8:#x}"
        yield [
            "data",
            item,
            writer,
            "proper:ft_board_setup",
            hex(sites[0]),
            len(set(sites)) if not slot else len(sites),
            "",
            "inferred",
            "store recorded. Later reader from the stage mark contract.",
        ]
        if slot == 4:
            yield [
                "unread",
                "superseded last-read marks",
                writer,
                "none before overwrite",
                hex(sites[0]),
                len(sites) - 1,
                "",
                "recorded",
                "only the last value survives in the slot",
            ]
    stash = boot.sym["fel_stash"]
    assert not any(
        op == "R" and stash <= addr < stash + 24 for i, op, addr, _, _ in rec.memory
    )
    assert [op for _, op, addr, _, _ in rec.memory if addr == 0x20088] == ["W"] * len(
        boot.transfers
    ) + ["R"]
    for i, op, addr, size, value in rec.memory:
        if addr == stash and op == "W":
            yield [
                "unread",
                "ROM recovery save",
                A32,
                "spl:back_in_32",
                hex(rec.pcs[i - 1]),
                1,
                "",
                "inferred",
                f"{stash:#x} saved for recovery. No recovery return on this path.",
            ]
            break
    yield [
        "register",
        "reset vector",
        A32,
        "spl:_start",
        "0x2013c",
        1,
        "",
        "recorded",
        "32-bit write selects 0x20060 on reset",
    ]
    for n, val in enumerate(boot.handoff):
        yield [
            "register",
            f"x{n}",
            "spl:jump_to_image",
            BL31,
            hex(rec.pcs[-1]),
            1,
            "",
            "recorded",
            f"{val:#x} at boundary. Consumption unknown.",
        ]
    for image, addr, reader in [
        ("atf", 0x40000000, BL31),
        ("uboot", 0x4A000000, "proper:entry"),
        ("fdt-1", boot.dtb, "bl31:control-tree"),
    ]:
        payload, offset = boot.images[image]
        yield [
            "data",
            image,
            "spl:h_spl_load_read",
            reader,
            hex(addr),
            1,
            "",
            "inferred",
            f"{len(payload)} bytes verified at destination. Card sector {96 + offset}. Reader outside trace. SHA-256 {sha(payload)}.",
        ]
    yield [
        "hardware",
        "selected card",
        "spl:mmc_init",
        "spl:mmc_bread",
        "0x4020000",
        boot.inits,
        "",
        "recorded",
        f"{boot.settings[0]} data lines, divider {boot.settings[1]:#x}. State after handoff unknown.",
    ]
    yield [
        "hardware",
        "instruction cache",
        "spl:spl_mmc_load_image",
        BL31,
        "SCTLR_EL3",
        1,
        "",
        "recorded",
        "model checks enable during loading and restoration before handoff",
    ]
    yield [
        "hardware",
        "RAM",
        "spl:mctl_core_init",
        "spl:spl_relocate_stack_gd",
        "0x40000000",
        trace.called["spl:mctl_core_init"],
        "",
        "inferred",
        "stack and image placement require working RAM",
    ]
    yield [
        "hardware",
        "RAM supply",
        "spl:axp_set_dcdc3",
        "spl:sunxi_dram_init",
        "0x85",
        1,
        "",
        "recorded",
        f"power chip register value {boot.pmic[0x85]:#x}",
    ]
    yield from repeats(boot, trace)


def repeats(boot, trace):
    writes = Counter()
    for i, op, addr, size, value in boot.rec.memory:
        if op == "W" and addr in (
            0x03001000,
            0x03001010,
            0x04020018,
            0x07081418,
            0x0402000C,
        ):
            pc = boot.rec.pcs[i - 1]
            writes[trace.text.owner[pc], pc, addr, value] += 1
    labels = {
        0x03001000: "processor clock",
        0x03001010: "RAM clock",
        0x04020018: "card command register",
        0x07081418: "two-wire reset",
        0x0402000C: "card width",
    }
    for (fn, pc, addr, value), count in writes.items():
        if count > 1 and (addr != 0x04020018 or value & (1 << 21)):
            yield [
                "repeat",
                labels[addr],
                fn,
                f"hardware:{addr:#x}",
                hex(pc),
                count,
                "",
                "recorded",
                f"same value {value:#x} written again at this site. Necessity unknown.",
            ]
    for name, role in [
        ("mctl_core_init", "RAM setup for distinct probes and final configuration"),
        ("clock_h6_set_cpu_pll", "processor clock setup"),
        ("mmc_update_clk", "card clock update"),
    ]:
        fn = "spl:" + name
        if trace.called[fn] > 1:
            yield [
                "repeat",
                role,
                fn,
                fn,
                hex(trace.text.start[fn]),
                trace.called[fn],
                "",
                "recorded",
                "multiple entries, not evidence of redundancy",
            ]
    if boot.transfers[0][0] == boot.transfers[1][0]:
        yield [
            "repeat",
            "first firmware sector",
            "spl:h_spl_load_read",
            "spl:h_spl_load_read",
            hex(trace.text.start["spl:h_spl_load_read"]),
            2,
            "",
            "recorded",
            f"sector {boot.transfers[0][0]} starts requests of {boot.transfers[0][1]} and {boot.transfers[1][1]} sectors",
        ]


def summary(boot, trace, hashes, log, rows, calls):
    states = Counter(row[3] for row in rows if row[1] == "spl")
    never = [row[0] for row in rows if row[3] == "not reachable"]
    ram_r, ram_w, dram_r, dram_w, reg_r, reg_w, card, _ = trace.traffic.below[HEADER]
    lines = [
        f"# spl:header → bl31:entry · {hashes['loader.bin'][:8]}",
        "",
        f"- spl:header · loader.bin SHA-256 `{hashes['loader.bin']}`",
        f"- spl:_start · spl.elf SHA-256 `{hashes['spl.elf']}`",
        f"- spl:header · raw JSON SHA-256 `{log}`. Recreate with `python3 -B tools/loader-web/build.py PACKAGE`.",
        "- rom:entry · closed ROM. Host simulation only. No device timings or installation claim. See [method and legend](../../LOADER_WEB.md).",
        "",
        *(
            [
                "- bl31:entry · Continue to [secure boot](bl31/SUMMARY.md), [restart](restart/SUMMARY.md) or [power-off](power-off/SUMMARY.md).",
                "",
            ]
            if hashes["loader.bin"].startswith("3b970cbb")
            else []
        ),
        "## spl:header · successful path in order",
        "",
        "1. rom:entry → spl:header → spl:switch32 → spl:_start → spl:reset → spl:_main. The CPU restarts in 64-bit mode.",
        "2. spl:board_init_f → spl:clock_init → spl:preloader_console_init → spl:i2c_init → spl:sunxi_board_init (chronological milestones).",
        "3. spl:sunxi_dram_init probes rank, width, columns and rows, then publishes capacity through spl:sunxi_board_init.",
        "4. spl:spl_relocate_stack_gd → spl:board_init_r → spl:spl_mmc_load_image → spl:spl_mmc_load. The stack moves into RAM before the card reads.",
        f"5. spl:h_spl_load_read · sector + count in order {', '.join(f'{x}+{n}' for x, n in boot.transfers)}.",
        "6. spl:jump_to_image → bl31:entry at 0x40000000. No instruction there is counted.",
        "",
        "## spl:_main · costs and coverage",
        "",
        f"- spl:header · {boot.split:,} instruction visits, including {boot.before:,} through the return of spl:board_init_f and {boot.split - boot.before:,} after it.",
        f"- spl:header · {states['ran']} ran, {states['can run']} possible only, {states['not reachable']} with no path found. Includes assembly entries. Boundaries excluded.",
        f"- spl:header · {len(trace.text.unresolved)} unexecuted register branches have unknown targets. Function pointers are possible entries only.",
        f"- spl:header · {len(trace.events):,} transfer events. The order file repeats identical blocks at most 256 events long. No recorded exception or secure monitor call.",
        f"- spl:header · CPU loads / stores by target, SRAM {ram_r:,} / {ram_w:,}, DRAM {dram_r:,} / {dram_w:,}, registers {reg_r:,} / {reg_w:,}. Card requests {card:,} bytes.",
        "- spl:spl_mmc_load_image · MMU and data cache off throughout. Instruction cache on inside the card wrapper only.",
        f"- spl:preloader_console_init · {trace.called['spl:ns16550_putc']} calls to spl:ns16550_putc. Serial initialization remains.",
        f"- spl:udelay · {len(boot.rec.args)} requests totaling {sum(trace.wait.values()):,} microseconds. Polls and model counter steps are separate.",
        "",
        "| Branch below spl:_main | Entries | Own instructions | Inclusive instructions | Direct delay requests (µs) |",
        "|---|---:|---:|---:|---:|",
    ]
    for name in (
        "board_init_f",
        "sunxi_board_init",
        "sunxi_dram_init",
        "mctl_core_init",
        "preloader_console_init",
        "board_init_r",
        "spl_mmc_load",
        "mmc_init",
        "spl_load_simple_fit",
        "h_spl_load_read",
        "sunxi_mmc_send_cmd_legacy",
        "memcpy",
        "fdt_next_tag",
        "udelay",
        "schedule",
    ):
        fn = "spl:" + name
        if fn in trace.text.start:
            lines.append(
                f"| {fn} | {trace.called[fn]} | {trace.own[fn]:,} | {trace.inclusive[fn]:,} | {trace.wait[fn]:,} |"
            )
    baseline, delta = boot.reference
    lines += [
        "",
        "### spl:board_init_f · counter reconciliation",
        "",
        "- spl:header · BOOT_AUDIT rounds a different loader to 0.81 million. This build uses descriptor transfers for the large reads. No exact cross-build residual can be derived from that rounded figure.",
        f"- spl:board_init_f · {baseline:,} visits in the existing post-return reader. Add {boot.before:,} earlier and {sum(delta.values()):,} for changed hook coverage after return.",
    ]
    for fn, count in sorted(delta.items()):
        lines.append(f"- {fn} · {count:+,} instruction visits relative to that reader.")
    lines += [
        "",
        "### spl:header · likely time drivers in review order (opinion)",
        "",
        "- spl:h_spl_load_read · card transfer. spl:mctl_core_init · live training. spl:sunxi_mmc_send_cmd_legacy · card commands and polling.",
        "- spl:twsi_i2c_init · longest fixed request outside training. spl:memcpy · uncached copies. Use `q slow` for all signals side by side.",
        "- spl:header · poll lengths and traffic costs on hardware are unknown. No predicted duration.",
    ]
    lines += ["", "### spl:udelay · direct request totals by caller", ""]
    for fn, n in trace.wait.most_common():
        if n:
            lines.append(f"- {fn} · {n:,} µs requested.")
    lines += [
        "",
        "### spl:board_init_r · reuse and handoff",
        "",
        f"- spl:memmove · {sum(n for _, dst, src, n in boot.moves if dst != src):,} bytes change address across {len(boot.moves)} calls. See placement copy in state.tsv.",
        f"- spl:h_spl_load_read · {boot.dma.bytes:,} bytes by direct memory access through {sum(n for _, n, _, _ in boot.dma.tables)} descriptors. The first sector is read twice.",
        "- spl:h_spl_load_read · the last read mark replaces earlier readings. spl:jump_to_image checks the surviving value.",
        "- spl:switch32 · recovery registers stay unread on this path. spl:back_in_32 needs them on a recovery return.",
        "- spl:mctl_core_init · repeated setup serves separate geometry probes and the final configuration. For training, dani decides.",
        f"- spl:jump_to_image · {sum(1 for row in trace.events if row[0][2] == 'return'):,} returns. spl:board_init_r and its live callers hand off instead.",
        "- spl:clock_h6_set_cpu_pll · two clock setups. spl:mmc_update_clk · six updates. Different settings can be necessary.",
        "- spl:jump_to_image · later use of registers, RAM, the control tree and card state is outside this run. See state.tsv for evidence.",
        "",
        "### spl:header · never entered",
        "",
    ]
    for row in rows:
        if row[3] == "can run":
            lines.append(f"- {row[0]} · {row[12]}")
    if never:
        lines.append(
            "- No path found for "
            + ", ".join(never)
            + ". Unresolved indirect sites limit this result."
        )
    lines += ["", "### spl:board_init_f · ranked review, opinions only", ""]
    cuts = []
    if any(
        k[0] == "spl:preloader_console_init" and k[3] == "spl:puts" and k[5]
        for k in calls
    ):
        cuts.append(
            "spl:preloader_console_init → spl:puts · remove only the banner. Preserve serial errors. BOOT_AUDIT 8."
        )
    if trace.wait["spl:twsi_i2c_init"]:
        cuts.append(
            f"spl:twsi_i2c_init → spl:udelay · {trace.wait['spl:twsi_i2c_init']:,} µs after soft reset before divider setup and power-chip access. The comparison with 20,000 µs tests ordering only. Minimum safe delay unknown. Keep recovery separate. Absent from BOOT_AUDIT."
        )
    if any(dst != src for _, dst, src, _ in boot.moves):
        cuts.append(
            "spl:load_simple_fit → spl:memmove · align the control tree destination with its transfer. Preserve the exact location expected by the next stage."
        )
    cuts.append(
        "spl:spl_mmc_load → spl:h_spl_load_read · avoid rereading the first sector if the header and continuation can share a buffer."
    )
    positions = [x[-1] for x in boot.rec.properties if x[3] == "data-position"]
    if positions and not any(positions):
        cuts.append(
            f"spl:load_simple_fit → spl:fit_image_get_data_position · {len(positions)} misses, {trace.inclusive['spl:fit_image_get_data_position']:,} inclusive instructions. Only omit the search if the package guarantees offsets."
        )
    cuts.extend(
        [
            "spl:udelay → spl:schedule · investigate calls before spl:cyclic_register. Preserve later callback service.",
            "spl:board_init_f → spl:sunxi_sram_init · remove empty hooks only where the linked result is unused.",
        ]
    )
    lines.extend(f"{i}. {cut}" for i, cut in enumerate(cuts, 1))
    lines += [
        "",
        "- spl:header · unknown real poll lengths, alternate card responses and electrical margins. See [cut dependencies](../../LOADER_WEB.md).",
    ]
    return "\n".join(lines) + "\n"


def poll_site(name, pc, addr, text):
    # Keep reads in the status loops and reject unrelated register setup.
    if addr in (0x03001000, 0x03001010, 0x03001020):
        return name == "spl:mctl_await_completion" or any(
            text.ins.get(pc + n, ("", ""))[0] in ("tbz", "tbnz")
            and "#0x1c" in text.ins[pc + n][1]
            for n in (4, 8, 12)
        )
    if addr in (0x4020000, 0x4020080):
        return "reset" in name or "core_init" in name
    if addr == 0x7081410:
        return "stop" in name
    if addr == 0x708140C:
        return "wait" in name
    if addr == 0x4020038:
        return "rint_wait" in name or "#0x88" in text.ins.get(pc + 8, ("", ""))[1]
    if addr == 0x4020088:
        return "#0x38" in text.ins.get(pc - 8, ("", ""))[1]
    if addr == 0x4020018:
        return "update_clk" in name
    if 0x47FB000 <= addr <= 0x4800184:
        return name == "spl:mctl_await_completion" or addr == 0x04800184
    return True
