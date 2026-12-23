# SPDX-License-Identifier: GPL-2.0-or-later
"""TF-A roles, evidence and review notes for the H616 native power interface."""

from replay import sd, sha
from roles import role
from stage import cache

ROLES = {
    "entry": "Enters secure firmware and sets up the primary processor.",
    "bl31_warm_entrypoint": "Starts a returning or newly enabled processor in secure firmware.",
    "bl31_main": "Initializes runtime services and prepares the non-secure image.",
    "bl31_setup": "Runs early platform initialization and configures address translation.",
    "bl31_platform_setup": "Finds the control tree, then initializes interrupts, power and platform controls.",
    "bl31_plat_runtime_setup": "Prepares the control tree for the next image.",
    "bl31_prepare_next_image_entry": "Selects the context for the next exception return.",
    "bl31_early_platform_setup2": "Registers the early serial console.",
    "bl31_plat_arch_setup": "Sets up platform memory mappings.",
    "bl31_plat_enable_mmu": "Enables the secure memory map.",
    "bl31_plat_get_next_image_ep_info": "Returns the entry descriptor for the requested world.",
    "reset_handler": "Dispatches the platform and processor reset hooks.",
    "plat_reset_handler": "Provides the platform reset hook.",
    "platform_mem_init": "Provides an early platform memory hook.",
    "runtime_svc_init": "Initializes runtime services and indexes their dispatch entries.",
    "std_svc_setup": "Initializes standard runtime services including power management.",
    "std_svc_smc_handler": "Dispatches standard secure monitor requests.",
    "arm_arch_svc_smc_handler": "Handles architecture service requests.",
    "get_arm_std_svc_args": "Returns arguments for standard service initialization.",
    "el3_exit": "Restores non-secure registers and leaves secure firmware by exception return.",
    "prepare_el3_entry": "Saves caller state for secure monitor dispatch.",
    "sync_exception_handler": "Decodes the synchronous exception and dispatches its service.",
    "save_and_update_ptw_el1_sys_regs": "Saves and adjusts lower-level page table control registers on entry.",
    "restore_gp_pmcr_pauth_regs": "Restores the saved register context for return.",
    "sunxi_read_soc_id": "Reads the chip identifier from the version register.",
    "sunxi_security_setup": "Configures access to platform resources.",
    "sunxi_pmic_setup": "Locates the power controller in the tree and probes its identity.",
    "sunxi_prepare_dtb": "Applies platform fixups to the next image’s control tree.",
    "sunxi_soc_fdt_fixup": "Writes cache geometry into the control tree.",
    "sunxi_init_platform_r_twi": "Configures the power bus pins, gate and reset.",
    "sunxi_power_down": "Reopens the power bus and requests shutdown on the selected chip.",
    "sunxi_system_off": "Requests power removal, closes processor cores and waits.",
    "sunxi_system_reset": "Selects the short watchdog limit, reloads its counter and waits for reset.",
    "sunxi_cpu_power_off_others": "Issues shutdown requests to the other processor cores.",
    "sunxi_cpu_power_off_self": "Arms the current core for shutdown.",
    "sunxi_set_native_psci_ops": "Registers the native power management operations.",
    "sunxi_configure_mmu_el3": "Maps the secure image and platform memory at EL3.",
    "sunxi_validate_ns_entrypoint": "Checks a non-secure processor entry address.",
    "pmic_bus_init": "Selects and initializes the interface to the power chip.",
    "axp_clrsetbits": "Updates selected bits in a power chip register.",
    "axp_read": "Reads a register on the selected power chip.",
    "axp_write": "Writes a register on the selected power chip.",
    "axp_setup_regulators": "Configures supplies for the supported regulator path.",
    "i2c_init": "Resets and configures the two-wire controller.",
    "i2c_read": "Reads bytes on the two-wire bus.",
    "i2c_write": "Writes bytes on the two-wire bus.",
    "mdelay": "Converts the requested milliseconds to microseconds.",
    "udelay": "Polls a registered timer until the requested delay expires.",
    "generic_delay_get_timer_value": "Returns the inverted counter sample used for delay comparisons.",
    "generic_delay_timeout_elapsed": "Tests whether a timer deadline has passed.",
    "generic_delay_timeout_init_us": "Builds a deadline for a microsecond timeout.",
    "generic_delay_timer_init": "Determines the system counter conversion for delays.",
    "generic_delay_timer_init_args": "Registers the system timer and its tick conversion.",
    "timer_init": "Stores the active delay timer interface.",
    "plat_setup_psci_ops": "Sets the core reset vectors and selects the power service operations.",
    "psci_smc_handler": "Dispatches power service requests by function number.",
    "psci_system_reset": "Runs the platform restart callback.",
    "psci_system_off": "Runs the platform power-off callback.",
    "psci_power_down_wfi": "Waits for power-down after the platform request.",
    "psci_setup": "Builds the processor topology, locks and power service capabilities.",
    "plat_set_my_stack": "Installs the stack for the calling processor.",
    "plat_get_my_stack": "Returns the calling processor’s stack address.",
    "plat_my_core_pos": "Maps the current processor to its linear index.",
    "plat_core_pos_by_mpidr": "Maps a processor identifier to its linear index.",
    "plat_get_syscnt_freq2": "Returns the platform counter frequency.",
    "plat_get_power_domain_tree_desc": "Returns the platform power domain topology.",
    "plat_get_target_pwr_state": "Selects the coordinated power state for a domain.",
    "plat_get_soc_revision": "Returns the chip revision.",
    "plat_get_soc_version": "Returns the platform version.",
    "plat_is_smccc_feature_available": "Checks availability of an architecture service feature.",
    "plat_log_get_prefix": "Chooses a log severity prefix.",
    "plat_disable_acp": "Provides the platform coherency port disable hook.",
    "plat_handle_el3_ea": "Handles a platform external abort.",
    "plat_panic_handler": "Waits after an unrecoverable error.",
    "get_cpu_ops_ptr": "Selects processor operations by the processor identification register.",
    "get_interrupt_type_handler": "Looks up a registered handler by interrupt type.",
    "get_scr_el3_from_routing_model": "Builds routing bits for the secure configuration register.",
    "create_spsr": "Builds the saved processor state for exception return.",
    "_cpu_data_by_index": "Locates the per-processor data area.",
    "init_cpu_data_ptr": "Installs the per-processor data pointer.",
    "init_cpu_ops": "Stores processor-specific operations in the per-processor data.",
    "cpu_get_rev_var": "Extracts processor variant and revision.",
    "cpu_rev_var_hs": "Tests a lower bound on processor revision.",
    "cpu_rev_var_ls": "Tests an upper bound on processor revision.",
    "enable_mmu_direct_el3": "Programs secure translation registers and enables the memory map.",
    "enable_mmu_el3": "Builds the secure translation controls and enables translation.",
    "setup_mmu_cfg": "Builds the translation register values.",
    "tcr_physical_addr_size_bits": "Selects the physical address size encoding.",
    "clean_dcache_range": "Writes dirty data cache lines back over an address range.",
    "inv_dcache_range": "Invalidates data cache lines in an address range.",
    "flush_dcache_range": "Cleans and invalidates a range of data cache lines.",
    "zeromem": "Selects how to clear a memory range.",
    "zero_normalmem": "Clears a memory range using cache or store instructions.",
    "tf_log": "Formats a diagnostic at the selected log level.",
    "putchar": "Sends one character to the console.",
    "unsigned_num_print": "Formats an unsigned number for a diagnostic.",
    "is_valid_mpidr": "Validates a processor affinity identifier.",
    "is_tge_enabled": "Checks whether exceptions are trapped to EL2.",
    "handle_interrupt_exception": "Dispatches an interrupt taken at EL3.",
    "handle_sysreg_trap": "Handles a trapped system register access.",
    "inject_undef64": "Injects an undefined instruction exception into a lower level.",
    "report_unhandled_exception": "Reports an unhandled exception and stops.",
    "reflect_pending_async_ea_to_lower_el": "Returns a pending asynchronous external abort to a lower level.",
    "imp_def_el3_handler": "Handles an implementation-defined EL3 exception.",
    "prepare_cpu_pwr_dwn": "Selects processor operations for power-down.",
    "manage_extensions_nonsecure_per_world": "Configures extension access for the non-secure world.",
}

# These are operations visible in the linked symbols and their data flow.
ROLES.update(
    {
        "asm_print_hex": "Prints a hexadecimal value from assembly.",
        "asm_print_hex_bits": "Prints a bounded number of hexadecimal bits.",
        "asm_print_newline": "Prints a line break from assembly.",
        "asm_print_str": "Prints a string from assembly.",
        "check_smccc_arch_wa3_applies": "Checks whether architectural workaround 3 applies.",
        "check_wa_cve_2017_5715": "Checks the processor workaround for CVE-2017-5715.",
        "cortex_a53_cluster_pwr_dwn": "Prepares the processor cluster for power-down.",
        "cortex_a53_core_pwr_dwn": "Prepares a Cortex-A53 core for power-down.",
        "cortex_a53_disable_dcache": "Disables the processor data cache.",
        "cortex_a53_disable_smp": "Disables processor coherency participation.",
        "cortex_a53_reset_func": "Runs the Cortex-A53 reset sequence.",
        "dcsw_op_level1": "Applies set and way cache maintenance to the first level.",
        "dcsw_op_level2": "Applies set and way cache maintenance to the second level.",
        "do_dcsw_op": "Walks sets and ways for cache maintenance.",
        "el3_panic": "Enters the fatal error path at EL3.",
        "elx_panic": "Enters the fatal error path from a lower exception level.",
        "spin_lock": "Acquires a spin lock.",
        "spin_unlock": "Releases a spin lock.",
        "bakery_lock_get": "Takes a numbered ticket lock.",
        "bakery_lock_release": "Releases a numbered ticket lock.",
        "cm_el1_sysregs_context_restore": "Restores the saved EL1 system registers.",
        "cm_get_context": "Looks up the active processor context.",
        "cm_get_context_by_index": "Looks up the context by processor index.",
        "cm_handle_asymmetric_features": "Handles features that can differ across processors.",
        "cm_init": "Provides the context initialization hook.",
        "cm_init_context_by_index": "Builds the context for the selected processor.",
        "cm_init_my_context": "Builds the context for the current processor.",
        "cm_manage_extensions_el3": "Initializes architecture extensions at EL3.",
        "cm_prepare_el3_exit": "Prepares processor state for the selected world.",
        "cm_prepare_el3_exit_ns": "Prepares the return to the non-secure world.",
        "cm_set_context_by_index": "Installs a processor context by index.",
        "cm_set_next_eret_context": "Selects the context for the next exception return.",
        "cm_setup_context": "Fills the saved processor state from an entry descriptor.",
        "console_is_registered": "Checks whether a console is already in the list.",
        "console_switch_state": "Selects which class of consoles is active.",
        "fdt_ro_probe_": "Checks the tree before a read operation.",
        "gicv2_cpuif_disable": "Disables the processor interrupt interface.",
        "gicv2_cpuif_enable": "Enables the processor interrupt interface.",
        "gicv2_distif_init": "Initializes the interrupt distributor.",
        "gicv2_driver_init": "Initializes the version 2 interrupt controller driver.",
        "gicv2_get_pending_interrupt_type": "Identifies the type of a pending interrupt.",
        "gicv2_pcpu_distif_init": "Sets up processor-local distributor state.",
        "gicv2_secure_ppi_sgi_setup_props": "Applies secure private and software interrupt properties.",
        "gicv2_secure_spis_configure_props": "Applies secure shared interrupt properties.",
        "gicv2_spis_configure_defaults": "Sets defaults for shared peripheral interrupts.",
        "init_xlat_tables": "Initializes translation tables for the default address space.",
        "init_xlat_tables_ctx": "Builds translation tables for an address space.",
        "mentor_i2c_address_set": "Sends a device address and direction on the power bus.",
        "mentor_i2c_data_transmit": "Sends a data byte on the power bus.",
        "mentor_i2c_interrupt_clear": "Acknowledges the two-wire interrupt.",
        "mentor_i2c_lost_arbitration": "Checks the status of two-wire arbitration.",
        "mentor_i2c_start_bit_set": "Requests a two-wire start condition.",
        "mentor_i2c_stop_bit_set": "Requests and checks a two-wire stop condition.",
        "mentor_i2c_wait_interrupt": "Polls the two-wire completion flag.",
        "mmap_add": "Adds mappings to the default address space.",
        "mmap_add_ctx": "Adds a list of mappings to an address space.",
        "mmap_add_region": "Adds a region to the default address space.",
        "mmap_add_region_ctx": "Inserts a region into the ordered mapping list.",
        "mpam_enable_per_world": "Enables memory partitioning controls for a world.",
        "plat_ic_get_pending_interrupt_type": "Returns the type of a pending platform interrupt.",
        "plat_ic_has_interrupt_type": "Tests platform support for an interrupt type.",
        "pmuv3_enable": "Enables processor performance monitoring.",
        "pmuv3_init_el3": "Initializes performance monitor controls at EL3.",
        "print_entry_point_info": "Reports an image entry descriptor.",
        "print_errata_status": "Reports the state of processor workarounds.",
        "psci_acquire_pwr_domain_locks": "Locks the affected power domains.",
        "psci_affinity_info": "Reports the power state of an affinity level.",
        "psci_arch_setup": "Sets up architecture-specific power service state.",
        "psci_cpu_off": "Processes a processor power-off request.",
        "psci_cpu_on": "Processes a processor start request.",
        "psci_cpu_on_finish": "Completes startup on the new processor.",
        "psci_cpu_on_start": "Begins the power-up of another processor.",
        "psci_cpu_suspend": "Processes a suspend request for one processor.",
        "psci_cpu_suspend_finish": "Completes processor resume.",
        "psci_cpu_suspend_start": "Begins processor suspension.",
        "psci_do_cpu_off": "Coordinates the shutdown of one processor.",
        "psci_do_pwrdown_cache_maintenance": "Performs cache maintenance before power-down.",
        "psci_do_state_coordination": "Coordinates power transitions across processors.",
        "psci_features": "Reports support for power service functions.",
        "psci_find_max_off_lvl": "Finds the highest powered-down level.",
        "psci_find_target_suspend_lvl": "Finds the requested suspend level.",
        "psci_get_parent_pwr_domain_nodes": "Locates enclosing power domains.",
        "psci_get_target_local_pwr_states": "Collects target power states for the current processor.",
        "psci_init_req_local_pwr_states": "Initializes local power state requests.",
        "psci_is_last_on_cpu": "Tests whether this is the last powered processor.",
        "psci_mem_chk_range": "Handles a memory range check request.",
        "psci_mem_protect": "Handles a memory protection request.",
        "psci_migrate": "Processes a secure payload migration request.",
        "psci_migrate_info_type": "Reports the type of secure payload migration.",
        "psci_migrate_info_up_cpu": "Identifies the processor hosting a uniprocessor secure payload.",
        "psci_node_hw_state": "Queries the hardware state of a power node.",
        "psci_print_power_domain_map": "Provides the power domain reporting hook.",
        "psci_pwrdown_cpu": "Initiates processor power-down.",
        "psci_query_sys_suspend_pwrstate": "Queries the system suspend target state.",
        "psci_release_pwr_domain_locks": "Releases locks on the affected power domains.",
        "psci_set_pwr_domains_to_run": "Marks power domains as running.",
        "psci_set_req_local_pwr_state": "Records a processor power state request.",
        "psci_set_target_local_pwr_states": "Sets the target local power states.",
        "psci_spd_migrate_info": "Queries secure payload migration information.",
        "psci_system_reset2": "Processes the extended reset request.",
        "psci_system_suspend": "Processes a system suspend request.",
        "psci_validate_entry_point": "Validates an entry point for resume or processor start.",
        "psci_validate_power_state": "Validates the requested power state.",
        "psci_warmboot_entrypoint": "Dispatches the processor wake or resume path.",
        "rsb_assign_runtime_address": "Assigns a runtime address on the reduced serial bus.",
        "rsb_init_controller": "Initializes the reduced serial bus controller.",
        "rsb_read": "Reads from a reduced serial bus device.",
        "rsb_set_bus_speed": "Programs the reduced serial bus divider.",
        "rsb_set_device_mode": "Selects the reduced serial bus device mode.",
        "rsb_wait_bit": "Polls a reduced serial bus control bit.",
        "rsb_wait_stat": "Polls reduced serial bus transaction status.",
        "rsb_write": "Writes to a reduced serial bus device.",
        "strncmp": "Compares two strings up to a length limit.",
        "sunxi_cpu_enable_power": "Releases the power clamp for a processor.",
        "sunxi_cpu_on": "Releases a processor from reset.",
        "sunxi_pwr_domain_off": "Powers down the platform domain.",
        "sunxi_pwr_domain_on": "Requests a platform domain start.",
        "sunxi_pwr_domain_on_finish": "Completes the platform domain start.",
        "xlat_arch_current_el": "Returns the current exception level.",
        "xlat_arch_get_pas": "Returns the physical address space for a mapping.",
        "xlat_arch_regime_get_xn_desc": "Chooses execute-never descriptor bits.",
        "xlat_desc": "Creates a translation table descriptor.",
        "xlat_mmap_print": "Provides the memory map diagnostic hook.",
        "xlat_tables_map_region": "Populates translation table entries for a region.",
        "xlat_tables_print": "Provides the translation table diagnostic hook.",
    }
)
BOUNDARY = {
    "spl:jump_to_image": "Enters BL31 with the images loaded by the first stage.",
    "proper:entry": "First instruction address of the packaged U-Boot proper.",
    "request:smc64": "Issues one synthetic secure monitor call from non-secure AArch64.",
    "hardware:wait": "Marks the wait-for-interrupt instruction after the power request.",
    "hardware:reset": "Marks expiry of the modeled watchdog.",
}


def describe(fn, text, status):
    if status == "boundary":
        return BOUNDARY[fn], "needed", "Trace boundary."
    name = fn.split(":")[1].split("@")[0].split(".")[0]
    purpose = role(name, ROLES)
    if name.startswith("check_erratum_cortex_a53_"):
        purpose = f"Checks applicability of Cortex-A53 erratum {name.split('_')[-1]}."
    if name.startswith("erratum_cortex_a53_"):
        purpose = (
            f"Applies the workaround for Cortex-A53 erratum {name.split('_')[-2]}."
        )
    if name.startswith(("console_", "plat_crash_console_")) and purpose == "unknown":
        verb = {
            "flush": "Drains",
            "putc": "Sends a character through",
            "init": "Initializes",
            "register": "Registers",
        }[name.split("_")[-1]]
        purpose = verb + (
            " the crash console." if name.startswith("plat") else " the serial console."
        )
    if name.startswith("gicd_"):
        _, action, field = name.split("_")
        what = {
            "igroupr": "group",
            "isenabler": "enable",
            "icenabler": "disable",
            "icfgr": "configuration",
            "ipriorityr": "priority",
        }[field]
        purpose = {"read": "Reads", "set": "Sets", "clr": "Clears", "write": "Writes"}[
            action
        ] + f" interrupt {what} bits in the distributor."
    for kind, desc in (
        ("sync_exception", "synchronous exception"),
        ("irq", "interrupt"),
        ("fiq", "fast interrupt"),
        ("serror", "system error"),
    ):
        if name.startswith(kind + "_") and name.endswith(
            ("aarch32", "aarch64", "sp_el0", "sp_elx")
        ):
            purpose = (
                f"Enters the {desc} vector for "
                + {
                    "aarch32": "lower 32-bit state",
                    "aarch64": "lower 64-bit state",
                    "sp_el0": "the current level using the EL0 stack",
                    "sp_elx": "the current level using its own stack",
                }[name[len(kind) + 1 :]]
                + "."
            )
    if name == "memmove":
        return (
            purpose,
            "question",
            "Only equal-address moves look redundant. Mapping insertion still moves data.",
        )
    if name in ("sunxi_prepare_dtb", "sunxi_soc_fdt_fixup"):
        return (
            purpose,
            "question",
            "Preserve the two cache corrections and packed layout before removing edits.",
        )
    if name in ("sunxi_pmic_setup", "pmic_bus_init", "i2c_init"):
        return (
            purpose,
            "question",
            "Power-off consumes chip selection. Reuse would require a proven handoff.",
        )
    if status != "ran":
        return (
            purpose,
            "question",
            "Outside this trace. Other requests, interrupts and failure paths remain in scope for safety.",
        )
    if name.startswith(
        (
            "psci",
            "sunxi_cpu",
            "sunxi_system",
            "sunxi_power",
            "plat_setup_psci",
            "sunxi_set_native",
        )
    ):
        why = "Keep the installed power service for restart, shutdown and processor requests."
    elif name.startswith(("fdt", "cpu_to_fdt")):
        why = "Control tree traversal or edits supply the platform selection and packed handoff."
    elif name.startswith(
        ("cm_", "el3_", "bl31_", "runtime_", "std_svc", "sync_exception", "prepare_el3")
    ):
        why = "Preserve secure context, service dispatch and the non-secure entry."
    elif name.startswith(
        ("xlat", "mmap", "init_xlat", "enable_mmu", "setup_mmu", "sunxi_configure")
    ):
        why = "Preserve the processor memory map and translation setup."
    elif name.startswith(("gic", "plat_ic")):
        why = "Interrupt delivery and power control rely on controller state."
    elif name.startswith(("axp", "mentor_i2c", "i2c_", "sunxi_init_platform_r_twi")):
        why = "The power chip must respond during selection and shutdown."
    elif name.startswith(("console", "plat_crash")):
        why = "Keep error reporting available even when normal output is silent."
    elif name in ("mdelay", "udelay", "generic_delay_get_timer_value"):
        why = "Preserve the requested bus guard or reset fallback until hardware timing is established."
    else:
        why = "Preserve the observed secure runtime path while its caller still depends on it."
    return (
        purpose,
        "needed",
        why,
    )


def state(s, t, calls):
    entry = t.events[0][0][3]
    for pc in t.text.changes:
        fn = t.text.owner[pc]
        op, args = t.text.ins[pc]
        yield [
            "binary",
            "post-link word",
            fn,
            fn,
            hex(pc),
            t.hits[pc],
            "",
            "static",
            f"{op} {args}".strip()
            + ". Reference line names the containing function, see quiet-bl31.py and restart-bl31.py.",
        ]
    # Constant w0 at each direct delay site apart from the unit conversion.
    for fn, site, kind, to, _, n, *rest in calls:
        if kind == "return" or to not in ("bl31:mdelay", "bl31:udelay"):
            continue
        if fn == "bl31:mdelay" or (n and to == "bl31:udelay"):
            continue
        pc = int(site, 16)
        op, arg = t.text.ins[pc - 4]
        assert op == "mov" and arg.startswith("w0, #")
        val = int(arg.split("#")[-1], 0)
        if to == "bl31:mdelay":
            yield [
                "policy",
                "watchdog fallback delay",
                fn,
                to,
                site,
                n,
                val * 1000,
                "recorded" if n else "static",
                f"{val} ms. The request is charged once at the nested microsecond transfer. The watchdog can expire earlier.",
            ]
        else:
            yield [
                "delay",
                s.wait_for(fn, site),
                fn,
                to,
                site,
                0,
                val,
                "static",
                f"{val} us per visit. This site did not run.",
            ]
    for pc, item, detail in (
        (
            0x40005064,
            "power bus",
            "Wait for interrupt flag bit 3. Counter bound 0x501 iterations.",
        ),
        (
            0x40004FB8,
            "power bus",
            "Wait for STOP bit 4 to clear. Counter bound 0x501 iterations.",
        ),
        (
            0x40006E80,
            "reduced serial bus",
            "Wait for the specified control bits to clear. Bound 100000 iterations.",
        ),
        (0x4000046C, "serial", "Wait for transmitter empty, mask 0x60."),
        (0x400004F8, "serial", "Wait for transmitter empty before carriage return."),
        (0x40000510, "serial", "Wait for transmitter empty before a character."),
        (
            0x40004014,
            "counter",
            "Read the system counter for the requested delays. Scripted increments of 2400 ticks.",
        ),
        (0x40000C10, "processor", "Wait for interrupt following power-down."),
        (0x40000B08, "processor", "Fatal stop, wait for interrupt."),
        (0x40005CA4, "processor", "Suspend path, wait for interrupt."),
        (0x40000D48, "shared memory", "Wait for an event while the spin lock is held."),
        (0x40001444, "shared memory", "Wait for a ticket number to be published."),
        (
            0x40001468,
            "shared memory",
            "Wait for an earlier ticket holder to release its lock.",
        ),
    ):
        n = t.hits[pc]
        yield [
            "poll",
            item,
            t.text.owner[pc],
            "hardware:" + item,
            hex(pc),
            n,
            "",
            "recorded" if n else "static",
            detail + " No separate fixed delay.",
        ]
    if s.mode == "boot":
        values = s.model["platform_args"]
        for i, pc in enumerate((0x400014E8, 0x400014D4, 0x400014D0, 0x400014E4)):
            op, args = t.text.ins[pc]
            assert op in ("adrp", "mov") and args[1] == str(i) and t.hits[pc] == 1
            yield [
                "register",
                f"x{i}",
                "spl:jump_to_image",
                "bl31:entry",
                "0x23284",
                1,
                "",
                "recorded",
                f"{values[i]:#x} saved in x{i + 20}, restored before bl31:bl31_setup and observed on entry to bl31:bl31_early_platform_setup2.",
            ]
            yield [
                "unread",
                f"forwarded argument x{i}",
                "bl31:entry",
                "bl31:bl31_early_platform_setup2",
                hex(pc),
                1,
                "",
                "static",
                f"Restored x{i} is replaced by console setup before the platform function uses its value.",
            ]
        yield [
            "repeat",
            "serial controller",
            "bl31:console_16550_core_init",
            "spl:serial_init",
            "0x40000480",
            t.called["bl31:console_16550_core_init"],
            "",
            "recorded",
            "Console setup runs again after SPL serial initialization even on the quiet path.",
        ]
        assert len(s.search) == 3 and s.search[-1][1] == "x-powers,axp717"
        for site, key, result in s.search:
            detail = (
                "No matching node."
                if result == 0xFFFFFFFF
                else f"Matched node at structure offset {result}."
            )
            yield [
                "data",
                "compatible " + key,
                "bl31:sunxi_pmic_setup",
                "bl31:fdt_node_offset_by_compatible",
                hex(site),
                1,
                "",
                "recorded",
                detail,
            ]
        yield [
            "repeat",
            "power bus",
            "bl31:i2c_init",
            "spl:twsi_i2c_init",
            "0x4000459c",
            1,
            "",
            "recorded",
            "SPL configured the same controller. BL31 writes reset and divider again. Power-off initializes it once more.",
        ]
        yield [
            "repeat",
            "power chip lookup",
            "bl31:sunxi_pmic_setup",
            "bl31:fdt_node_offset_by_compatible",
            "0x400077b0",
            3,
            "",
            "recorded",
            "Independent searches start from the same tree, two miss before the AXP717 match.",
        ]
        yield [
            "data",
            "power chip selection",
            "bl31:sunxi_pmic_setup",
            "bl31:sunxi_power_down",
            "0x400077ec",
            1,
            "",
            "recorded",
            "Chip 3, bus address 0x34. Register 3 returned modeled 0xff. Shutdown reads selection and address at 0x40007994 and 0x400079a0 in power-off.",
        ]
        yield [
            "data",
            "control tree location",
            "bl31:bl31_platform_setup",
            "bl31:sunxi_prepare_dtb",
            hex(s.tree),
            1,
            "",
            "recorded",
            "Control tree at the end of the packaged proper image. Separate from Linux input.",
        ]
        yield [
            "data",
            "packed control tree",
            "bl31:fdt_pack",
            "proper:entry",
            hex(s.tree),
            1,
            "",
            "recorded",
            f"{len(s.initial_tree)} to {len(s.packed)} bytes. SHA-256 {sha(s.packed)}. Contains /reserved-memory/secmon@40000000 no-map for 0x40000 bytes.",
        ]
        yield [
            "data",
            "processor context",
            "bl31:bl31_prepare_next_image_entry",
            "bl31:el3_exit",
            "0x40001580",
            1,
            "",
            "recorded",
            "Non-secure entry restored by exception return.",
        ]
        yield [
            "register",
            "non-secure handoff",
            "bl31:el3_exit",
            "proper:entry",
            "0x4000085c",
            1,
            "",
            "recorded",
            f"ELR_EL3 = {s.sys['elr_el3']:#x}, SPSR_EL3 = {s.sys['spsr_el3']:#x}, SCR_EL3 = {s.sys['scr_el3']:#x}, x0 through x4 zero. EL2h with interrupt masks set.",
        ]
        yield [
            "cache",
            "EL2 on handoff",
            "bl31:el3_exit",
            "proper:entry",
            "0x4000085c",
            1,
            "",
            "inferred",
            cache("SCTLR_EL2", s.sys["sctlr_el2"]) + " Model initial value retained.",
        ]
        yield [
            "register",
            "secure exception vectors",
            "bl31:entry",
            "bl31:sync_exception_aarch64",
            "0x40000024",
            1,
            "",
            "recorded",
            f"VBAR_EL3 = {s.sys['vbar_el3']:#x}. Runtime requests enter at offset 0x400.",
        ]
        yield [
            "register",
            "warm core entry",
            "bl31:plat_setup_psci_ops",
            "bl31:bl31_warm_entrypoint",
            "0x40005518",
            4,
            "",
            "recorded",
            "Four reset vectors point to 0x40000134. No secondary core started in this run.",
        ]
        yield [
            "data",
            "service dispatch",
            "bl31:runtime_svc_init",
            "bl31:sync_exception_handler",
            "0x40001568",
            1,
            "",
            "recorded",
            "Boot creates the service index used by both subsequent synthetic requests.",
        ]
        yield [
            "data",
            "native power operations",
            "bl31:sunxi_set_native_psci_ops",
            "bl31:psci_system_reset",
            "unknown",
            1,
            "",
            "recorded",
            "Same operation table supplies bl31:psci_system_off. Calls observed in separate request maps.",
        ]
        yield [
            "data",
            "native power operations",
            "bl31:sunxi_set_native_psci_ops",
            "bl31:psci_system_off",
            "unknown",
            1,
            "",
            "recorded",
            "Power-off uses the installed platform operation in the request replay.",
        ]
        for key in ("cache-size", "cache-sets", "cache-line-size"):
            a, b = (
                int.from_bytes(sd.NODES(tree)[0]["/cpus/l2-cache"][key], "big")
                for tree in (s.initial_tree, s.packed)
            )
            yield [
                "data",
                "/cpus/l2-cache/" + key,
                "bl31:sunxi_soc_fdt_fixup",
                "proper:entry",
                "0x40007a78",
                1,
                "",
                "recorded",
                f"{a} to {b}. From modeled cache geometry. Downstream property use unknown.",
            ]
        equal = [(dst, n) for _, dst, src, n in s.moves if dst == src]
        assert len(equal) == 7 and sum(n for _, n in equal) == 158340
        for i, (dst, n) in enumerate(equal, 1):
            yield [
                "repeat",
                "equal-address move " + str(i),
                "bl31:memmove",
                "bl31:sunxi_prepare_dtb",
                hex(dst),
                1,
                "",
                "recorded",
                f"{n} bytes at identical source and destination.",
            ]
        yield [
            "unread",
            "control tree trailing space",
            "bl31:fdt_pack",
            "unknown",
            hex(s.tree + len(s.packed)),
            1,
            "",
            "inferred",
            f"{len(s.initial_tree) - len(s.packed)} input bytes beyond the new total. No later tree operation in this trace. Physical range may still be used.",
        ]
        return

    yield [
        "cache",
        "EL3 on request",
        entry,
        "hardware:processor",
        hex(s.smc),
        1,
        "",
        "recorded",
        cache("SCTLR_EL3", s.model["registers"]["sctlr_el3"])
        + " Inherited from the boot replay.",
    ]
    yield [
        "exception",
        "secure monitor call",
        "request:smc64",
        entry,
        hex(s.sender),
        1,
        "",
        "recorded",
        f"Unicorn interrupt {s.interrupt}. Modeled ESR_EL3 0x5e000000 and vector {s.smc:#x}. Function w0 = {s.function:#x}. Sender excluded from totals.",
    ]
    yield [
        "data",
        "resident secure memory",
        "bl31:entry",
        entry,
        hex(t.text.base),
        1,
        "",
        "recorded",
        "Inherited 0x40000 bytes after boot. SHA-256 "
        + s.model["inherited_bl31"]
        + ".",
    ]
    if s.mode == "restart":
        yield [
            "register",
            "watchdog reload",
            "bl31:sunxi_system_reset",
            "hardware:reset",
            "0x40007cc8",
            1,
            "",
            "recorded",
            "Writes 1 to configuration, 1 to mode and 0x14af to control. Modeled short counter expires before mdelay returns.",
        ]
        yield [
            "policy",
            "watchdog limit",
            "bl31:sunxi_system_reset",
            "hardware:reset",
            "0x40007cc0",
            1,
            500000,
            "inferred",
            "Mode 1. Model stops at the first counter sample after 12000000 ticks. No physical reset observed.",
        ]
    else:
        yield [
            "repeat",
            "power bus",
            "bl31:i2c_init",
            "bl31:sunxi_power_down",
            "0x4000459c",
            1,
            "",
            "recorded",
            "Reinitialized by the shutdown request after SPL and secure boot.",
        ]
        yield [
            "data",
            "resident chip selection",
            "bl31:sunxi_pmic_setup",
            "bl31:sunxi_power_down",
            "0x40007994",
            1,
            "",
            "recorded",
            "Chip 3 at 0x34 selected on boot. Power-off reads it here.",
        ]
        yield [
            "register",
            "shutdown request",
            "bl31:axp_clrsetbits",
            "hardware:AXP717",
            "0x27",
            1,
            "",
            "recorded",
            "Power chip register 0x27 read as 0 and written with bit 0 set. Modeled acknowledgement.",
        ]
        yield [
            "register",
            "current core power",
            "bl31:sunxi_cpu_power_off_self",
            "hardware:wait",
            "0x7000504",
            1,
            "",
            "recorded",
            "Write 1 before waiting for interrupt. Power removal unknown.",
        ]


def summary(s, t, hashes, raw, rows, calls, order):
    from stage import provenance, totals

    entry = t.events[0][0][3]
    label = {
        "boot": "secure boot",
        "restart": "restart request",
        "off": "power-off request",
    }[s.mode]
    out = [
        f"# {entry} · Loader 2 {label} · {hashes['loader.bin'][:8]}",
        "",
        f"- {entry} · Unicorn on the verified final image. Cold start, [restart](../restart/SUMMARY.md) and [power-off](../power-off/SUMMARY.md) are separate scenarios. [Boot map](../bl31/SUMMARY.md).",
        f"- {entry} · Processor registers, timer, interrupt controller, power chip and hardware responses are models. No device or kernel executed.",
        "",
        f"## {entry} · totals and first visits in order",
        "",
        *totals(s, t, rows, calls, order),
        "",
    ]
    if s.mode == "boot":
        out.extend(
            [
                "## bl31:entry · handoff and waits",
                "",
                "- spl:jump_to_image → bl31:entry · carry the register file, SRAM, modeled peripherals, secure image and proper with its tree from SPL. Entry 0x40000000.",
                "- bl31:entry → bl31:enable_mmu_direct_el3 · both caches and the MMU start off. Instruction cache on at 0x4000003c. Data cache and translation on at 0x400008e8.",
                "- bl31:bl31_main → bl31:bl31_platform_setup → bl31:sunxi_pmic_setup · three compatible searches, a parent lookup and a register read select AXP717 on bus address 0x34.",
                "- bl31:i2c_init · reset write then 200 us before divider setup, another 10 us after enabling. bl31:i2c_read, bl31:i2c_write and helpers request ten more 1 us gaps.",
                "- bl31:mentor_i2c_wait_interrupt and bl31:mentor_i2c_stop_bit_set poll the power bus. bl31:console_16550_core_flush polls serial readiness. See state.tsv for individual sites.",
                "- bl31:runtime_svc_init → bl31:psci_setup · installs services and warm vectors. bl31:sunxi_power_down later reads the chip and bus selected here.",
                f"- bl31:sunxi_prepare_dtb → bl31:fdt_pack · {len(s.initial_tree):,} to {len(s.packed):,} bytes. Only cache size and set count differ as decoded properties with this processor model. Secure reservation already present.",
                "- bl31:fdt_pack · no subsequent tree operation here uses the old trailing space. bl31:bl31_early_platform_setup2 replaces forwarded x0 through x3 before use. No globally unread field established. The control tree and Linux tree are distinct.",
                "- bl31:el3_exit → proper:entry · exception return to non-secure EL2h at 0x4a000000. x0 through x4 zero. EL2 caches and MMU off in the model. Secure firmware remains resident.",
                "",
                "## bl31:entry · likely latency cuts in review order, opinions",
                "",
                "1. bl31:sunxi_pmic_setup → bl31:fdt_node_offset_by_compatible at 0x400077b0 and 0x40007828. Skip two misses only with a fixed board contract. Both complete walks disappear, all tree helpers stay shared. Preserve the third match, bus, ID check and shutdown selection. High risk to bl31:sunxi_power_down. BOOT_AUDIT #9 covers tree walks generally.",
                "2. bl31:fdt_move, bl31:fdt_splice_ and bl31:fdt_packblocks_ → bl31:memmove. Seven equal-address copies move 158,340 bytes without relocating them. Only these leaf bodies could go. bl31:mmap_add_region_ctx still needs real moves. Check overlap semantics and exact packed bytes. Lower risk, FIRST_STAGE_RESULTS identifies it, BOOT_AUDIT has no specific cut.",
                "3. bl31:pmic_bus_init → bl31:i2c_init. Reusing the SPL bus would remove the divider search and 210 us of requests here. bl31:axp_read still requires the exact mode. High risk if reset or speed differs, no evidence of safe reuse at shutdown. BOOT_AUDIT has no specific cut.",
                "- bl31:tf_log · BOOT_AUDIT #8 already addressed on the successful path. Four post-link notice calls gone. Retain fault reporting.",
                "",
                "## bl31:entry · audit and limits",
                "",
                "- bl31:entry · BOOT_AUDIT rounds another loader to 5.5 million. This image has four fewer notice calls, a different control tree and modeled peripherals. FIRST_STAGE_RESULTS counted 14,748 fewer visits on a narrower early path. No exact same-model audit log to apportion a residual.",
                "- bl31:sunxi_system_reset and bl31:sunxi_system_off · absent at cold start, reached by separate monitor requests. bl31:bl31_warm_entrypoint, failure paths and other calls are untested. No ranking is a measured time.",
            ]
        )
    else:
        out.extend(
            [
                f"## {entry} · request path and limits",
                "",
                f"- request:smc64 → {entry} · single synthetic SMC #0 with w0 = {s.function:#x} after cold boot. Unicorn raised exception {s.interrupt}. Scripted delivery to VBAR_EL3 + 0x400. EL3 caches and MMU stay on.",
                "- bl31:sync_exception_handler → bl31:std_svc_smc_handler → bl31:psci_smc_handler · service and platform targets observed from initialized tables.",
            ]
        )
        if s.mode == "restart":
            out.extend(
                [
                    "- bl31:psci_system_reset → bl31:sunxi_system_reset · disable local interrupt interface, set watchdog configuration and mode to 1, reload control with 0x14af at 0x40007cc8.",
                    "- bl31:mdelay → bl31:udelay · 1,000 ms becomes a single 1,000,000 us request. bl31:generic_delay_get_timer_value → hardware:reset ends the trace before return.",
                    "- bl31:sunxi_system_reset · scenario starts with 15 s remaining on a modeled long timer. The reload replaces that count. Stop at 12,000,000 ticks on the 24 MHz model. Physical reset and actual elapsed time unknown.",
                    "- bl31:sunxi_system_reset · opinion, no cut. FIRST_STAGE_RESULTS documents a missed restart on A without reload. A request to wait longer than the watchdog limit is a failure guard. BOOT_AUDIT does not cover this path.",
                ]
            )
        else:
            out.extend(
                [
                    "- bl31:psci_system_off → bl31:sunxi_system_off → bl31:sunxi_power_down · reopen the power bus using resident chip type 3 and address 0x34.",
                    "- bl31:i2c_init · repeated reset and enable requests of 200 and 10 us. Two-wire helpers request sixteen additional 1 us gaps. bl31:mentor_i2c_wait_interrupt polls for each transfer.",
                    "- bl31:axp_clrsetbits · register 0x27 changes from 0 to 1 on the modeled AXP717. The model continues to allow observation of subsequent core control.",
                    "- bl31:sunxi_cpu_power_off_others → returns to bl31:sunxi_system_off, then bl31:sunxi_cpu_power_off_self. bl31:psci_power_down_wfi → hardware:wait at 0x40000c10. Physical power removal unknown.",
                    "- bl31:i2c_init · opinion, no safe cut established. The bus may have changed while the operating system ran. Skipping setup could prevent shutdown. BOOT_AUDIT does not cover this path.",
                ]
            )
        out.append(
            f"- {entry} · boot initialization already executed and excluded from these counts. Other request numbers, interrupt paths and failures did not run. No dead state proven."
        )
    out.extend(
        provenance(
            entry, hashes, raw, "python3 tools/loader-web/build.py PACKAGE --stage bl31"
        )
    )
    return "\n".join(out) + "\n"
