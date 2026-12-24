# Starting Linux with part of its text missing

**NO-GO for a missing-page boot on the current evidence. Keep the complete
kernel.** A CPU can fault with interrupts masked while the publisher needs
that CPU to take an IPI. A flag cannot make the IPI run. Even without this
cycle, an early writer can silently patch a writable alias of absent text.
A later copy destroys the patch. The loader's broad EL2 RAM mapping
also fails a lifetime W^X check before Linux starts. Neither failure needs a late instruction
in Dot's two normal boots.

**The missing writer class is arm64 runtime constants.** Put all their
destinations in front, including `dismiss_delayed_filename`. Keep all jump
sites and alternatives in front for the first safety pass too. The
[front supplement](../tools/kernel-split/front.txt) and
[indirect sites](../tools/kernel-split/front-indirect.tsv) are for the
retained Mac image. Regenerate against the actual link before treating any
section as removable.

**No defensible positive saving yet.** The deliberately broad Mac screen
leaves only 83,836 raw bytes, about 1.03 ms of packed difference (H/E), too
little for even one aligned 2 MiB block. This is a sensitivity check, **not**
a deduction from Dot's 74.6 ms. The precise cost on Dot's link is unknown.
Stop before enabling the fault experiment. The most useful next measurement
is the exact list below on the existing disposable link.

Evidence labels throughout this review

* **S** — source, named file and function, macro or configuration. Paths
  beginning `arch/`, `drivers/`, `fs/`, `include/`, `init/`, `kernel/`,
  `lib/` and `mm/` without repository links denote Linux 7.0.11.
* **H** — host measurement. **G** — existing emulation. **E** — estimate.
  **I** — inference or proposed rule, including every checklist item.
  **T** — still to test. Line numbers, addresses and configuration values
  identify source or inputs. No build, new guest, loader or kernel edit,
  device use or change to the installed system.

## Checklist for Dot

- [ ] **Freeze the pair.** Keep the profile, config, original objects,
  `vmlinux.o`, final unstripped ELF, link map, Image, tree, packed streams,
  offsets and expected digests together. Reject a missing, unknown or mixed
  descriptor before jumping. Verify arriving bytes before use. U-Boot must be able to load the whole matching
  kernel and ordinary archive without using this feature.
- [ ] **Add the front roots, close relocations, then check the final link.**
  Include assembly, data and address-taken callbacks. Resolve every linker
  symbol and indirect target set, or retain every possible destination and
  close again. Reject a split with any unbounded dispatch from a critical
  path. Repeat after every changed input, including the waiter itself.
- [ ] **No writable site in late text.** Check ranges, not only function
  names. Keep patch targets, callbacks, replacement bodies and tables in
  front. Explain every one of the 17 accesses per panel (G) by instruction,
  target and alias. Require zero unexpected accesses in the new layout.
- [ ] **Start with the hole already absent.** No executable identity map,
  kernel map or writable direct-map alias of the missing bytes. Use whole
  translation units of the existing size. Reserve destination, scratch,
  stacks, descriptors, completion state, watchdog and card registers first.
- [ ] **Require an independent finisher before admitting a waiter.** One
  producer, no sleeping or migration, no allocation, callbacks into ordinary
  services, logging, locks shared with waiters or dependency on another CPU
  accepting an interrupt. Waiters only acquire-load state, read a reliable
  counter and fail on one common deadline. No sleeping completion.
- [ ] **Separate archive readiness, DMA completion and text publication.**
  Keep the controller, pins and clock owned across the last byte. Verify
  encoded input, exact reconstructed text and all fixups before execution.
  Keep every mount, export, userspace entry and unfinished-count clear behind
  success in the first correctness test.
- [ ] **Seal and synchronize before release.** No writable and executable
  aliases of the same physical page at any instant. Prove remote context
  synchronization even with a masked waiter. No long-term smaller mappings.
- [ ] **Prove failure with front bytes alone.** Keep the loader watchdog
  alive through publication. Any stalled owner, recursive miss, bad
  descriptor or bad digest must reach U-Boot with no mount, late fetch or
  notifier dependency. Run the [negative tests](#emulator-gates) before any
  latency claim.

## Inputs and what the lists mean

S/H — [The finer split](KERNEL_SPLIT.md#the-finer-split),
[040b936 link review](https://github.com/danielbuva/birdOS/blob/040b9367139db6d62fe55121417b21ba0102781c/docs/KERNEL_SPLIT_LINK_REVIEW.md)
and [801d0bcc delay review](https://github.com/danielbuva/birdOS/blob/801d0bcc4b01c9be3f8a2bcf8e65b59e1dca3a35/docs/KERNEL_SPLIT_DELAY_REVIEW.md)
are different experiments. Both Dot experiments use GCC 14.2, function sections
and config SHA-256 `a233f328d9f8a579431c06c245057016e5ebfb627a35d094a5384097c5a22739`.
The corrected preflight Image is `6019ccf4b490a9b2b6b687dc703617ccf6bad2bde4f1db5065749b41d49fd343`.
The first link's offsets are **not** its offsets. The reports contain counts,
not the latter ELF, its 107 undefined names or a per-access trace. I found no
matching partial or final ELF in the Mac build trees. The 58 observed
functions are already folded into [ran.txt](../tools/kernel-split/ran.txt)
on main `405aaa2`. Keep them.

H — I checked the local Linux archive
`e56c8356dda01136a6041c6ef832bd0ec99bd2d35dff97832aa5ec10ed014304`
from [boot.sources](../tools/system/boot.sources) and vendor archive
`2f91938caf7e431e0668d7d6f27d5a883e6cd42cb74cb9335cd09786014ca5e8`
from [sources](../tools/system/sources). Source references below use these files and
[the recipe](../tools/system/kernel.sh) patch and config steps, including
[small tables](../tools/system/small-tables.patch),
[rodata blocks](../tools/system/rodata-blocks.patch) and
[boot order](../tools/system/boot-order.patch). The
[late archive](../tools/system/late-archive.patch) is a separate, off
experiment. Do not assume its code is present in the measured link.

H — For a reproducible cross-check I used the [kernel-rng Image, map and
config](KERNEL_SPLIT.md#which-kernel-and-which-evidence) accepted by
[study.py](../tools/kernel-split/study.py) `inputs`, Image
`c011443be440194bd101b752277eed0d0284ddbf5bfed2bcbbc7e5517ff40e97`.
It has names and a different compiler. The checked flags include SMP,
PREEMPT, NR_CPUS=4, ARM64_4K_PAGES, VA_BITS=48, STRICT_KERNEL_RWX,
STRICT_MODULE_RWX, JUMP_LABEL and ZSTD_DECOMPRESS. RELOCATABLE, KASLR
(RANDOMIZE_BASE), FTRACE, KPROBES, SHADOW_CALL_STACK and RD_ZSTD are
off. Check the actual resolved Dot config again. `kernel.sh`'s nameless
block changes symbols, BUG information and exports.

### Feed the classifier

I — Use the [original classifier](https://github.com/danielbuva/birdOS/blob/040b9367139db6d62fe55121417b21ba0102781c/tools/kernel-split/link-review/classify.py)
on **unchanged** inputs. Its `base` normalization and `keepdirs` remain
mandatory. The following commands are read-only with respect to the
kernel. K is the matching object tree, C points at that classifier, and
D is a fresh temporary directory. Python needs pyelftools for exact mode.

```sh
S=tools/kernel-split
python3 -B "$C" "$K" "$S/ran.txt" "$D/profile"
python3 -B "$S/front.py" exact "$K" "$D/profile/late.txt" "$D/report"
cat "$S/ran.txt" "$D/report/front.txt" > "$D/combined.txt"
python3 -B "$C" "$K" "$D/combined.txt" "$D/checked"
grep -Fxf "$D/report/promote.txt" "$D/checked/late.txt"
```

I — The last command must find **no** remaining promoted section. Check
its status for errors. The section list wins over aliases or normalization.
Inspect `unresolved.tsv` even if the intersection is empty. Exact mode
means *the supplied partial link*, not a proof of final addresses.
[front.py](../tools/kernel-split/front.py) `exact` extends
[Dot's section walk](https://github.com/danielbuva/birdOS/blob/801d0bcc4b01c9be3f8a2bcf8e65b59e1dca3a35/tools/kernel-split/delay-review/check-critical-closure.py)
as follows.

1. Seed executable input sections from every object under `ROOTS`, including
   scheduler, timers, per-CPU, arch, IRQ, recovery, lib, SHA, zstd, firmware
   and MMC. Match merged section names conservatively. Add future split
   objects explicitly if outside those roots.
2. Follow **all** allocated relocation edges including calls, tail jumps,
   data, function pointers and linker tables to a fixed point. Additionally
   seed executable targets of non-call references anywhere, even from
   outside the component. This deliberately treats address exposure as
   possible dispatch. It conflates metadata, dead records and real handlers.
   `paths.tsv` gives one predecessor per section. `promote.txt` is the
   intersection with the supplied late set. `front.txt` gives its names.
3. `indirect.tsv` in exact mode names each BR/BLR candidate, including
   authenticated forms, by section index, section+offset, containing symbol,
   opcode and reachability. Treat unknown symbols and computed branches
   as open. `unresolved.tsv` lists referring section and unresolved name.
   Resolve against linker-defined ranges and the final ELF, including
   section-symbol addends, absolute symbols, veneers, inlined assembly,
   PC-relative references, fall-through and callbacks computed at runtime.
   A relocation walk cannot see all of these. The reference and exact
   site addresses are in different coordinate systems. Repeat on the actual linked
   instructions and check every range against the final boundaries.
4. Require a closed target set for each source slot, including timer,
   workqueue, notifier, driver, operation-table and exception callbacks.
   A traced target does not close the set. A new opaque target or a missing
   object invalidates the report. Keep all possible callees or reject.
   The tool is a report generator, never an enable switch.

### Reproduce the Mac sensitivity check

H — From the main checkout, with W set to its ignored `kernel/work` and
D a fresh temporary directory, run the following.

```sh
S=tools/kernel-split
python3 -B "$S/front.py" reference "$W/release-main/kernel-rng/kernel" \
    "$W/kernel-split" "$D/reference" --cost
cmp "$S/front.txt" "$D/reference/front.txt"
cmp "$S/front-indirect.tsv" "$D/reference/indirect.tsv"
python3 -B "$S/test_front.py"
```

H/G — `front.py:reference` and `study.py:decode,tables,closure` use the
prior interval graph. Names approximate object ownership here. Include
inferred page references, possible pointers, export/table exposure, trace
dispatches and all recognized text mutation sites. Ignore return-like
trace transitions. Keep init and special text under the original classifier's protections. This reached **38,829
text intervals** and added **27,590 normalized names** beyond the profile.
For this reference alone concatenate the committed supplement to `ran.txt`.
Never silently substitute it for Dot's exact report.

H/G — [Every unresolved reference site](../tools/kernel-split/front-indirect.tsv)
has five tab-separated fields, Image offset in hex, caller+offset, BR or BLR,
front/other, and observed destinations or `-`. There are 8,710 candidates,
8,657 in the front approximation. Only 790 of those front sites have a
recorded witness in this graph. Even witnessed sites stay on the list.
This includes switch dispatch and possible inline data. Examples are
`vpanic+0x238`, `__handle_irq_event_percpu+0x50`,
`arch_timer_handler_phys+0x30` and `__apply_alternatives+0x1cc`.
A single witness per graph edge can merge sites. These are not Dot PCs.

| Scope | Extra front raw B (H) | Packed consequence |
|---|---:|---|
| Dot, direct relocations only, 965 candidates | 262,672 | Incomplete bound |
| Dot, all references from original roots, 2,151 candidates | 704,548 | ~10 ms cost, ~64 ms remaining (E, prior rough budget only) |
| Mac, much wider exposure rule versus profile mask | 7,291,616 | 2,801,569 B more packed (H), only 24,473 B left to save (H proxy) |

H/E — Dot's [link review](https://github.com/danielbuva/birdOS/blob/040b9367139db6d62fe55121417b21ba0102781c/docs/KERNEL_SPLIT_LINK_REVIEW.md)
gives 1,775,700 B / 23,800 B per ms = 74.61 ms. The [corrected link](https://github.com/danielbuva/birdOS/blob/801d0bcc4b01c9be3f8a2bcf8e65b59e1dca3a35/docs/KERNEL_SPLIT_DELAY_REVIEW.md)
gives 1,766,639 B = 74.23 ms. The 704,548 B are **uncompressed**.
[front.py](../tools/kernel-split/front.py) `cost` uses
[fine.py](../tools/kernel-split/fine.py) `without_names`, whole-Image
branch conversion, masked copies and zstd-19. Full / profile / conservative
front were 4,953,831 / 2,127,789 / 4,929,358 B (H). Raw masked text fell
from 7,375,452 to 83,836 B across 665 remaining intervals (H). The proxy
still includes references from records that disappear on a real trimmed
link, and lacks Dot's input ownership. It is neither a lower bound nor a
forecast. Reorder and repack the union, counting alignment, tables, code
and validation overhead, before quoting a new saving.

## Front roots and dispatch boundaries

S — Keep the whole chains below, including error and return edges. The
table names inspection points. The machine list expands beyond them.
No special wait handler exists in the reviewed sources.

| Consumer | Source and mandatory path |
|---|---|
| Before virtual vectors | `arch/arm64/kernel/head.S` primary_entry, record_mmu_state, preserve_boot_args, __pi_create_init_idmap, cache helpers, init_kernel_el, __cpu_setup, __primary_switch and __primary_switched. Include `arch/arm64/mm/proc.S` __cpu_setup, `arch/arm64/kernel/pi/map_range.c` create_init_idmap/map_range and `pi/map_kernel.c` early_map_kernel/map_kernel, feature overrides, FDT and TTBR changes. Keep the same for secondary_startup and __secondary_switched, `arch/arm64/kernel/smp.c` secondary_start_kernel and its CPU ops |
| Before a wait could be armed | `init/main.c` start_kernel through setup_arch, per-CPU setup, smp_prepare_boot_cpu, early VFS, traps, scheduler, IRQs, timers, rest_init, kernel_init_freeable, pre-SMP initcalls and smp_init. `arch/arm64/kernel/setup.c` setup_arch already calls jump_label_init. `head.S` installs VBAR well before trap_init. Neither implies a valid progress owner |
| Synchronous abort and return | `arch/arm64/kernel/entry.S` vectors, kernel_ventry, kernel_entry, ret_to_kernel, kernel_exit. `arch/arm64/kernel/entry-common.c` el1h_64_sync_handler → el1_abort → enter_from_kernel_mode, local_daif_inherit, do_mem_abort, masking and exit_to_kernel_mode. `arch/arm64/mm/fault.c` do_mem_abort → fault_info.fn → do_translation_fault → do_bad_area → __do_kernel_fault for kernel addresses. Keep exception table fixups, bad stacks and nested fatal paths |
| IRQ, softirq, IPI | `entry-common.c` el1h_64_irq_handler → el1_interrupt → __el1_irq → do_interrupt_handler → handle_arch_irq. `drivers/irqchip/irq-gic.c` gic_handle_irq → `kernel/irq/irqdesc.c` generic_handle_domain_irq → flow and chip callbacks. `kernel/irq/handle.c` handle_irq_event, __handle_irq_event_percpu → action->handler. Also `kernel/irq/chip.c` handle_percpu_devid_irq, `arch/arm64/kernel/smp.c` ipi_handler and `kernel/softirq.c` irq_exit_rcu and softirq action table |
| Timer and scheduling | `drivers/clocksource/arm_arch_timer.c` arch_timer_handler_phys/virt → timer_handler → evt->event_handler. `kernel/time/hrtimer.c` hrtimer_interrupt → __hrtimer_run_queues → __run_hrtimer → timer function. `kernel/time/tick-common.c` tick_handle_periodic → tick_periodic → `kernel/time/timer.c` update_process_times → `kernel/sched/core.c` sched_tick and class methods. Keep wake_up_process, try_to_wake_up, ttwu_queue, schedule, __schedule, __pick_next_task, remote queues, idle and switch paths |
| Before publication, including asynchronous registration | `init/main.c` do_pre_smp_initcalls, do_basic_setup, do_initcalls, do_initcall_level, do_one_initcall and PREL32 slots. `drivers/base/dd.c` really_probe and [boot-order.patch](../tools/system/boot-order.patch) deferred_probe_settle/pmic_ready_initcall. Include IRQ registrations, work, notifier, CPU-start and board callbacks, including the paths for both panels and RAM types |
| Decode and verify | `lib/zstd/zstd_decompress_module.c` zstd_init_dstream → ZSTD_initStaticDStream, zstd_decompress_stream → `lib/zstd/decompress/zstd_decompress.c` ZSTD_decompressStream. Keep all static decoder, block, entropy, copy, error and XXH64 paths (`lib/xxhash.c` xxh64_update/digest). For independent digest keep `lib/crypto/sha256.c` sha256_init, __sha256_update, sha256_final, scalar compression and helpers. `lib/crypto/arm64/sha256.h` sha256_blocks also selects SIMD via static keys. Require proven scalar-only, no borrowed SIMD state on this path |
| Mappings and maintenance | `arch/arm64/mm/mmu.c` map_mem, mark_linear_text_alias_ro, mark_rodata_ro. `arch/arm64/mm/cache.S` dcache_inval_poc/clean_poc, `arch/arm64/kernel/alternative.c` clean_dcache_range_nopatch, `arch/arm64/include/asm/cacheflush.h` icache_inval_all_pou and `arch/arm64/include/asm/tlbflush.h` flush_tlb_all. Keep page-table storage, fixmaps, barriers and errata helpers |
| Fatal exit | `kernel/panic.c` panic, vpanic, panic_other_cpus_shutdown, crash_smp_send_stop, notifier and console paths. `kernel/reboot.c` emergency_restart, do_kernel_restart, `include/asm-generic/emergency-restart.h` machine_emergency_restart, `arch/arm64/kernel/process.c` machine_restart, `drivers/firmware/psci/psci.c` psci_sys_reset and conduit, `drivers/watchdog/sunxi_wdt.c` sunxi_wdt_probe/stop/ping/restart. Keep them resident but bypass this general chain for split failures |

I — Extend the front to literals, tables, alternatives, per-CPU data, active
stacks, early page tables, BSS, init/exit groups, compiler-generated helpers
and all future publisher and failure code. Keep init-owned storage alive
until the last possible reference. `init/main.c:kernel_init` frees init
memory and calls mark_readonly before starting user init (S). A late
initializer or DMA descriptor in reclaimed memory is a use-after-free.

## Early readers and writers

G — [Dot's observer](https://github.com/danielbuva/birdOS/blob/801d0bcc4b01c9be3f8a2bcf8e65b59e1dca3a35/tools/kernel-split/delay-review/preinit-trace.c)
`memory` compares physical overlap and records direction and source PC,
not the target offset, VA or width. `observe` stops at the first synthetic
init instruction. [The decoder](https://github.com/danielbuva/birdOS/blob/801d0bcc4b01c9be3f8a2bcf8e65b59e1dca3a35/tools/kernel-split/delay-review/check-preinit-trace.py)
`main` prints sets of callers. Both panels had 2 reads on one page and
15 writes on four pages after the 58 promotions. Caller counts cannot be
partitioned further from that report.

**H/G — positive cross-check on a different link.** In the retained
`System.map` and `front.py:reference` output, PREL32 record `0xda3c90` in
`runtime_ptr___names_cache` points to `0x29573c` inside
`dismiss_delayed_filename`. Its four instructions occupy
`[0x29573c,0x29574c)`. The prior `edges.tsv` records `filename_init` at
`0xd2d83c` reading `0x295744` and at `0xd2d85c` writing `0x29574b` (G,
Image offsets). The interval has RW hits and **no execution**. That symbol
is absent from the profile. This is a specific explanation to check on
Dot's link, not evidence of the exact breakdown of its 17 events.

| Kind | S — writer, reader and phase | I — disposition |
|---|---|---|
| Runtime constants | `init/main.c:start_kernel` calls vfs_caches_init_early before trap_init and vfs_caches_init later. `fs/dcache.c:dcache_init_early,dcache_init,vfs_caches_init` and `fs/namei.c:filename_init` initialize hash and slab constants. `include/asm-generic/vmlinux.lds.h` RUNTIME_CONST tables. `arch/arm64/include/asm/runtime-const.h` runtime_const_init → runtime_const_fixup → __runtime_fixup_ptr/shift → immediate read-modify-write via lm_alias and cache maintenance | Front all `runtime_ptr_*` and `runtime_shift_*` destinations including inlined copies. Pointers are allocated at runtime. Do not precompute them. Keep each full four-word pointer or one-word shift and table, even if the function never ran |
| Ordinary alternatives | `arch/arm64/kernel/smp.c:smp_prepare_boot_cpu,smp_cpus_done` and `cpufeature.c:setup_boot_cpu_capabilities,setup_system_capabilities` → `alternative.c:apply_boot_alternatives,apply_alternatives_all,__apply_alternatives_multi_stop,__apply_alternatives`. Capability masks select patch_alternative. get_alt_insn adjusts branches and ADRP relative to original PC | Front all sites first. A later design may put records for late-only ranges in a separate linker table and replay finalized applicable phases privately with final PCs. Never replay the whole live pass. Build-time only for proved invariant encodings, including all permitted overrides. Same chip alone is insufficient |
| Callback alternatives | `arch/arm64/include/asm/alternative-macros.h:ARM64_CB_BIT` and `alternative.c:__apply_alternatives` treat replacement as a function. alt_cb_patch_nops fills words. `arch/arm64/kernel/proton-pack.c:smccc_patch_fw_mitigation_conduit,spectre_v4_patch_fw_mitigation_enable` also generate instructions | Front callbacks, targets and inputs. Unknown callback blocks the split. No blind byte copy or assumption that every callback emits NOPs |
| Jump labels | `arch/arm64/kernel/setup.c:setup_arch` then `init/main.c:start_kernel` → `kernel/jump_label.c:jump_label_init` guarded sort and initialization. Later jump_label_update and __jump_label_update follow key changes. `arch/arm64/kernel/jump_label.c:arch_jump_label_transform_queue` → `patching.c:aarch64_insn_patch_text_nosync,__aarch64_insn_write` → fixmap and copy_to_kernel_nofault under patch_lock | Front **every site** including keys that only change later. A separate table would need a lossless, generation-checked handoff from live updates and an alias-safe post-publication writer. A sampled key state races the next transition. Do not block a key writer or publish a writable executable alias |
| Other text pokes | `arch/arm64/kernel/patching.c:patch_map,__text_poke` also use fixmaps. `mm/maccess.c:copy_to_kernel_nofault` is a copy primitive | Determine the actual caller and physical destination with a call stack. A jump-label update is plausible, unproved. Pin every unexplained target and reject any missed alias |
| Static calls and tracing | `arch/arm64/Kconfig` selects HAVE_STATIC_CALL conditional on CFI. `include/linux/static_call.h` fallback static_call_init is a stub and __static_call_update changes a pointer. H reference lacks HAVE_STATIC_CALL and FTRACE. `kernel/static_call_inline.c:static_call_init` and `kernel/trace/ftrace.c:ftrace_init` are configuration-dependent | Verify config and actual tables on each link. Keep pointer targets. If text transforms, ftrace, probes, relocation or dynamic SCS appear, reject until each site and later update is modeled. `arch/arm64/kernel/pi/map_kernel.c:map_kernel` has a two-pass path |
| Reads of text or constants | `arch/arm64/include/asm/runtime-const.h:__runtime_fixup_16` reads the old instruction. `alternative.c:get_alt_insn` reads replacements. `arch/arm64/mm/fault.c:do_mem_abort` also serves data aborts | Front all rodata, literal pools, source bytes and tables. A direct-map or fixmap access can bypass an instruction hole. Do not handle a data abort as a late instruction fetch |

H — In `front.py:reference` the four runtime-constant tables have five
entries each. Of 12,423 alternatives, 8,125 reference alt_cb_patch_nops,
nine each the two firmware callbacks above. There are 966 jump records.
`fixups.tsv` gives field offset, target offset, kind and containing interval.
Check original lengths and whole ranges at final link.

S — Modules get a separate lifecycle. `kernel/module/main.c:load_module`
calls apply_relocations, post_relocation, flush_module_icache,
ftrace_module_init and complete_formation. `arch/arm64/kernel/module.c`
apply_relocate_add and module_finalize handle relocations and
apply_alternatives_module. `kernel/module/strict_rwx.c:module_enable_text_rox`
and complete_formation set permissions. `kernel/jump_label.c:jump_label_module_notify`
handles MODULE_STATE_COMING under locks. The arm64 runtime-constant header
explicitly rejects MODULE. I — Copy the idea of private metadata, never
call the module loader from a fault. Built-in callers already hold addresses.
A delayed UHID load cannot test this contract.

## Where waiting breaks

**I — a counterexample requiring no slow card.** CPU 1 faults while
holding a raw lock with IRQs masked. It spins on READY. CPU 0 has every
byte and tries to finish the late jump-label batch. S —
`arch/arm64/kernel/jump_label.c:arch_jump_label_transform_apply` calls
`kernel/smp.c:kick_all_cpus_sync`, which uses
`smp_call_function(do_nothing, NULL, 1)`. CPU 0 waits for CPU 1 to run
the callback. CPU 1 cannot service it until CPU 0 signals READY.
`kernel/stop_machine.c:stop_machine_cpuslocked,multi_cpu_stop` would
also need participation from that CPU. No clock speed fixes this.
A timeout can save recovery, but an ordinary IRQ must not cause a reboot.

| I — case | Broken dependency | Rule to enforce |
|---|---|---|
| IRQ masked or inside IRQ, timer or IPI | Timer tick, IRQ completion, synchronous IPI or a second interrupt on the owner | Pin handler and callback closure. Keep DAIF and saved exception state intact. No interrupt-dependent progress. An unexpected interrupt-path miss fails the classification test |
| Preemption off, idle or runqueue locked | Publisher is a task on this CPU or has been preempted by its own waiter | Never advertise a scheduled worker as running. Claim only inside an already nonpreemptible, IRQ-masked front routine, through publication or reset |
| Card, clock, key, text, MM or allocator lock held | Driver resume, polling via the driver, text poke, allocation, page-table split or notifier tries the same lock | Preown DMA, registers, tables, buffers and scratch. No writer waiting on arrival under its lock. No lock in the producer that any waiter can hold |
| Before VBAR, without reliable exception stack, or boot CPU alone | No exception service or no other runnable CPU | Front everything through the admission point. Never enter a flag wait here. Finish synchronously at a known safe boundary or use the whole image. Missing coverage before VBAR must be prevented at link time |
| Producer faults, is stopped by panic or recursively enters | The only writer waits for itself or disappears | No recursive assistance or stealing shared decoder state. Unrecoverable exception goes straight to reset. Independent watchdog covers a frozen owner |
| Waiter and owner each need a different chunk | Partial publication creates cross-chunk calls, stale instructions or locks | Verify and seal the entire interval as one unit. No early execution of completed pieces |

I — If later attempting demand waiting, distinguish ABSENT, PRODUCING,
SEALED and FAILED in a front cache line for this boot. One immutable owner.
Wait only in PRODUCING, never while a job is merely queued. Its proof
obligation is finite local computation plus autonomous device progress
with bounded failure. Poll an acquire load and a monotonic architectural
counter against one absolute deadline. No WFI, unbounded WFE, jiffies,
scheduler, printk, allocation or lock. Account for counter wrap and stalled
counter. The existing counter precedent is
[boot.h](../kernel/bird-boot/boot.h) `counter` (S). Validate the EL1
counter choice and frequency on every participating core (T).

I — A candidate interception point is the current-EL synchronous handler
before `el1_abort` restores inherited masks (S, `entry-common.c` above).
Only retry a valid kernel instruction translation fault on the exact
reserved executable VA, matching saved PC, expected absent descriptor
or a concurrent completed install, with no nested entry. A stale miss
after SEALED gets local synchronization and one retry at the same PC.
A repeated miss fails. No PC advance, data-abort retry, execution through
a linear alias or handling permission, alignment, user or external faults
as arrivals. Preserve normal unrelated faults. Keep the emergency path
independent of ordinary exception fixups and stack growth.

**The unresolved case is a first direct fetch on a different CPU that
never waited.** It cannot perform the waiter's acquire and ISB just because
a published descriptor is now valid. Do not assume the publisher's ISB
runs on its peers. The [Arm cross-core synchronization guidance](https://developer.arm.com/community/arm-community-blogs/b/architectures-and-processors-blog/posts/caches-self-modifying-code-working-with-threads)
explains the executing core's context synchronization requirement.
An IPI-only solution has the cycle above. I have no proof of a concurrent,
flag-only publication protocol for this link. An explicit rendezvous
entered **before** any CPU can be a waiter avoids this particular cycle
at the cost of stopping useful work. Do not count its time as hidden.

## One bounded publication contract for an emulator control

I — This is a correctness control, **not approval for demand execution**.
Keep every possible consumer in front until the rendezvous. Permit
autonomous DMA and private decoding in parallel with known front work.
Admit no page wait before rendezvous. A pre-gate miss is a failed proof
and must take the front-only failure path. If this cannot be enforced, stop.
No lazily installed block, smaller final page or post-gate rewrite.

1. **Before the first translation.** Link the late interval on whole
   2 MiB virtual **and physical** boundaries for this 4 KiB configuration.
   Reorder eligible functions into full blocks and keep boundary fragments
   early. Compare both maps with the unsplit same-link control, including
   contiguous hints. Do not cut through a descriptor or a contiguous group.
   S — `arch/arm64/kernel/pi/map_range.c:create_init_idmap` normally covers
   `_stext..__initdata_begin` as ROX. Its map_range can use level-2 blocks.
   `pi/map_kernel.c:map_kernel` normally maps `_stext.._etext` including
   the hole. Exclude the interval from **both** and from temporary tables,
   secondaries and TTBR replacements. Reject rodata=off. Dot's first
   `[0x609000,0xa7a000)` (H) is only page-aligned. Its sole complete
   interior PMD is `[0x800000,0xa00000)` (I). Recompute for each relink.
2. **Constrain every alias.** S — `arch/arm64/mm/mmu.c:map_mem` creates
   a writable NX linear alias for ordinary kernel text until
   `arch/arm64/kernel/smp.c:smp_cpus_done` calls mark_linear_text_alias_ro.
   `rodata-blocks.patch` changes rodata_full, not this ordering. Keep
   the hole out of that bulk mapping and permission walk. Reserve physical
   memory, preallocate tables and a private normal-memory RW/NX mapping
   for filling. Make every other alias invalid, including fixmap, idmap
   and any writable page-table access to the payload. S —
   [start.S](../kernel/bird-boot/start.S) `begin,map,leave` also needs
   an EL2 change for a lifetime W^X guarantee. S — its RAM block flags
   `0x745` leave AP[2] and XN clear, and SCTLR_EL2 `0x30c51835` leaves
   WXN clear. See the [Arm descriptor definitions](https://support.arm.com/documentation/ddi0487/latest/-Part-D-The-AArch64-System-Level-Architecture/-Chapter-D8-The-AArch64-Virtual-Memory-System-Architecture/-D8-3-Translation-table-descriptor-formats/-D8-3-1-VMSAv8-64-descriptor-formats)
   and [A53 SCTLR_EL2 bit 19](https://documentation-service.arm.com/static/5e9075f9c8052b1608761519#page=123).
   I — require NX or no loader mapping of the destination. An EL1-only
   permission test misses this earlier window.
3. **Finish input safely.** Use a separate non-executable DMA buffer.
   No CPU writes into device-owned cache lines. Clean/invalidate before
   handoff. After observing completion and ordering device reads, invalidate
   descriptor and data lines to PoC before consuming, including speculative
   lines. Check geometry, address, count, chain, ownership, end markers,
   status and exact lengths against trusted bounds. Align the archive
   prefix to a separately completed descriptor/cache line or wait for
   the entire read. S — [card.c](../kernel/bird-boot/card.c) card_leave
   and card_going, [late-archive.patch](../tools/system/late-archive.patch)
   wait_for_it, `arch/arm64/mm/cache.S:dcache_inval_poc`.
4. **Verify before use.** Require a front-bound identity for this release,
   layout, frame lengths, transform, input and reconstructed interval.
   Verify compressed bytes before decoding, or individually bound chunks
   before streaming. Require bounded zstd window, static workspace, exact
   consumption and output size, frame checksum and no trailing bytes.
   S — `lib/zstd/zstd_decompress_module.c:zstd_init_dstream` ignores the
   max_window_size parameter. Validate it separately. Reverse branch
   encoding at the **original Image offset**, retaining encoded history
   until the decoder no longer needs it. S —
   [unpack.c](../kernel/bird-boot/unpack.c) place/unpack and
   [branch.h](../kernel/bird-boot/branch.h) branch_undo.
   Verify the resulting unpatched interval against its independent digest.
   A sentinel, a digest stored only beside the payload or a frame checksum
   alone cannot bind it to this front. Do not change the release trust model.
5. **Finalize offline.** Require empty late mutation tables for this
   control. If later admitting invariant fixups, apply only reviewed
   private records now, after verifying originals, with final PCs and
   frozen CPU capabilities, checking every destination and expected word.
   Verify the finalized result against the approved transformation.
   Forbid any further writer, including DMA.
6. **Rendezvous first.** After normal SMP capability patching and before
   any permitted use, have all four online CPUs enter an agreed front-only
   callback with interrupts masked, no CPU hotplug and a fixed participant
   mask. Confirm all arrivals before touching descriptors. Use a bounded
   barrier with independent reset coverage. No CPU can already be spinning
   on a fault when arranging this rendezvous. The model is
   `alternative.c:__apply_alternatives_multi_stop` and
   `kernel/stop_machine.c:multi_cpu_stop` (S). A missing participant is
   failure. Never invoke stop_machine from the waiter or publisher.
7. **Clean, break, synchronize.** One owner cleans and invalidates every
   finalized line through the still valid fill VA with DC CIVAC to PoC,
   then DSB ISH. S — `alternative.c:clean_dcache_range_nopatch` accounts
   for A53 errata. Clear all writable translations, issue DSB ISHST,
   broadcast TLBI VMALLE1IS, complete the configured TLBI synchronization
   including errata, DSB ISH and ISB. S — `asm/tlbflush.h:flush_tlb_all`.
   Never install executable translations while a stale writable translation
   could survive. Issue IC IALLUIS, DSB ISH and ISB while peers remain
   parked. S — `asm/cacheflush.h:icache_inval_all_pou` and
   `alternative.c:__apply_alternatives`. Avoid a VA cache operation on an
   invalid mapping.
8. **Make, then release.** Install the normal RO/NX direct alias and
   matching privileged ROX kernel blocks with the control's memory type,
   shareability, UXN, access flags and applicable guard attributes.
   S — `arch/arm64/include/asm/pgtable-prot.h` defines PAGE_KERNEL_ROX
   and the writable PAGE_KERNEL_EXEC. I — never use the latter. DSB ISHST, full broadcast TLBI sequence
   again, DSB ISH, ISB. Publish an internal synchronization phase by release
   store. Each participant acquire-loads it, executes its own ISB and
   acknowledges. Only after all acknowledgements release-store SEALED.
   Peers acquire before leaving. Restore masks and normal scheduling.
   Verify that later `mark_rodata_ro`, init freeing and any subsequent
   secondary startup preserve the result. Do not roll back live mappings
   on failure. Reset.

I — The control removes sleeping, IPI and shared-lock dependencies *inside*
publication because the participants are already present and the card and
decoder are finished. It proves no deadline for reaching the rendezvous.
If the whole tail must finish before the first user, some or all of the
read saving may vanish. That is a separate latency gate.

## Failure must not call the failing machinery

S — [bird-boot/boot.c](../kernel/bird-boot/boot.c) boot, watchdog, load,
uboot and go arm the 16 s watchdog, test and increment the retained count,
and clear it on a normal handoff without `bird.unfinished=1`.
[The recovery contract](../kernel/bird-boot/README.md#when-u-boot-starts-instead)
requires the matching selector and Linux clear. `sunxi_wdt.c:sunxi_wdt_probe`
stops the inherited timer before registration. A dead owner after that
point cannot rely on the loader watchdog. `kernel/reboot.c:emergency_restart`
calls kmsg_dump and then machine_emergency_restart. arm64 machine_restart
calls smp_send_stop and do_kernel_restart uses the notifier chain. Those
services need more than a resident reset instruction.

I — Require the count readback, a complete verified U-Boot path and
working reset hardware **before** choosing a split. Until SEALED prohibit
clearing the count, stopping, extending or periodically feeding the inherited
watchdog. Defer watchdog takeover or prove uninterrupted equivalent coverage.
Keep its bus and mapping available from every failure context. Use a fixed,
mapped and independently reviewed front reset primitive. The local reference
is [start.S](../kernel/bird-boot/start.S) vectors and
[boot.c](../kernel/bird-boot/boot.c) watchdog, matching the full-system
selection, short timeout and reload sequence of
`drivers/watchdog/sunxi_wdt.c:sunxi_wdt_restart`. No allocation, lock,
timer service, dump, panic, storage, IPI or notifier. Mask interrupts,
latch failure, prevent further release, order device writes and park.
Allow one reset issuer. Contenders must never reload in a loop. If it
stalls, the still-running independent watchdog is the backstop. Preserve
ramoops and the previous boot record. A PSCI route needs its own proof of
conduit and matching [BL31 reload](../kernel/uboot-fast/jump/patches/restart-bl31.py)
`restart`. No ordinary Linux restart chain as the only escape.

S — [late-archive.patch](../tools/system/late-archive.patch)
`bird_archive_finish` uses ioremap, logging and complete_all.
`wait_for_it` uses ktime_get and usleep_range. `bird_archive_wait` uses
wait_for_completion. `init/initramfs.c:do_populate_rootfs` and
`drivers/mmc/host/sunxi-mmc.c:sunxi_mmc_probe` are the two consumers.
`sunxi_mmc_enable` and sunxi_mmc_init_host reset the controller.
[boot-order.patch](../tools/system/boot-order.patch) deferred_probe_settle
waits for async and deferred work. These are process-context dependencies.

I — Never reuse those waits in a fault. Use a common deadline at most
3 s from launch of the DMA, including decode, verification and publication.
Late within the bound means hold consumption until verified. Timeout,
truncation, stuck DMA, untrusted length, digest mismatch, wrong branch
coordinates, stale release, unexpected fixup, absent CPU or failed mapping
means terminal failure and hardware restart. The timeout must run even
if nobody faults. No retries with a fresh deadline. Race timeout against
success via one atomic terminal decision while the range is inaccessible
to ordinary callers. On failure leave the count intact for U-Boot.
Never jump directly back into a loader while DMA can still write RAM.

I — For the corrected Dot payload even 1,894,672 B plus the study's
~0.83 MB archive takes ~115 ms (E at 23,800 B/ms), beyond the ~97 ms
reset point ([finer split timing](KERNEL_SPLIT.md#how-much-fits-behind-the-jump)).
Protect MMC0 until **whole transfer** completion, including probe, reset,
runtime PM, pinctrl, DMA descriptors and clocks. An archive-prefix signal
must never release the card. The earlier [archive experiment](../kernel/bird-boot/README.md#leaving-while-the-archive-still-arrives)
does not prove this longer window. Without independent verifiable prefix
completion keep both consumers behind whole-read completion and measure
the resulting delay.

## Emulator gates

T — Tests to require in order. A first failure stops the experiment.
No result below is claimed from this review.

| Gate | Adversarial input | Pass condition |
|---|---|---|
| Fully loaded control | Both panels, both memory descriptions, all prior bus speeds, reversed run order, exact production init and menu. Record CPU, PC, call chain, target VA, PA, width, alias, effective permissions, masks and phase through usable and first app | Account for Dot's reads and writes by table and byte. Catch deliberately seeded runtime-constant, callback and jump sites. No unexplained read, patch, fetch or DMA crossing a boundary |
| Link and initial maps | Inspect every TTBR and mapping change from loader through secondary entry. Include temporary aliases, fixmap and post-init permission passes | No executable hole, no W+X by physical page, front vectors and stacks available. Final address, permissions, granularity and contiguous groups equal complete control |
| Progress | Sweep 0 to 300 ms including archive need, controller reset, secondary start, final patch, publication and the 164 ms proposal point. Vary CPU ordering and interrupt delivery. Hold IRQ, scheduler, patch, MMC and allocation locks independently. Interrupt and deschedule the apparent owner before claim. Force a recursive miss | Normal starts have no pre-gate miss or synchronous cross-call to a waiter. Injected forbidden misses reset. No lockup, stale flag or indefinite poll. A demand design would additionally need successful retry under each legal context and zero menu wait at the proposal point |
| Visibility | Race all cores on first allowed fetch including a CPU that never faulted. Delay each acknowledgement. Read constants through aliases. Flip static keys during fill and immediately after publication | Every core executes only verified final words. One publication, no stale keys, partial block visibility, unexpected writable alias or instruction-cache discrepancy |
| Failure without late text | Missing, wrong, truncated or reordered chunks, descriptor error, stale cache model, timeout just before and after success, stopped counter, failed owner and watchdog takeover. Stop reads at archive boundary and final word. Damage separate late payload with complete U-Boot copy intact | Observe front-only reset, retained count, U-Boot selection, full boot or existing repair state. No speculative mount, write, count clear, second split attempt or crash-record overwrite. Check reset while controller still busy |
| User contract | Real boot journey through first usable input and game, L2+R2 rescue, normal card mode, missing storage, missing launcher, USB recovery, power and lid, queued A then cancellation, ordinary U-Boot | Match all 23 fixed device numbers and complete maps, visuals and input, storage and app gates, single dispatch, recovery and crash logging. Compare boot and first game with the complete kernel |

## Open proof gaps

* H/G — Exact ELF, full config, undefined symbols, call-site sets, all
  access targets and final mappings for Dot's production candidate remain
  unverified. The host ELF reader was tested on a synthetic relocation
  fixture, not Dot's objects. No runtime producer or waiter exists to close.
* I/T — No demonstrated concurrent publication and recovery path satisfying
  masked waiters and non-waiting peers. The rendezvous control changes the
  timing question. It must never become a hidden barrier charged to input.
* T — Emulation can reject bad ordering. Real A53 cache and TLB effects,
  DMA ordering, PLL/clock continuity, watchdog takeover and a restart with
  a busy card still require hardware evidence. The existing
  [bird-boot limitations](../kernel/bird-boot/README.md#leaving-while-the-archive-still-arrives)
  explicitly leave cache and reset behaviour open. No loader write is
  authorized by this document.
