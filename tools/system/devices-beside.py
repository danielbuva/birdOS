#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the initcalls that run while the worker adds platform devices."""
from pathlib import Path
import re
import sys

# The last call at arch, the start of subsys through the memory calls,
# then the join. A new, earlier driver must never race device creation.
ORDER = """
platform.of_platform_begin3s
fork.init_fork_sysctl4 user.uid_cache_init4 pid.pid_namespace_sysctl_init4
params.param_sysfs_init4 ucount.user_namespace_sysctl_init4 rtmutex_api.init_rtmutex_sysctl4
poweroff.pm_sysrq_init4 tree.init_rcu_stall_sysctl4 main.init_module_sysctl4
profile.create_proc_profile4 cgroup.cgroup_sysfs_init4 user_namespace.user_namespaces_init4
oom_kill.oom_init4 util.init_user_buckets4 util.init_vm_util_sysctls4 backing_dev.default_bdi_init4
mm_init.page_alloc_init_finish4 percpu.percpu_enable_async4 compaction.kcompactd_init4
memory.init_mm_sysctl4 mmap.init_user_reserve4 mmap.init_admin_reserve4 mmap.init_reserve_notifier4
swap_state.swap_init4 swapfile.swapfile_init4 huge_memory.hugepage_init4
huge_memory.of_platform_wait4
""".split()


def check(lines):
    calls, starts = {}, []
    for line in lines:
        if "__initcall" not in line:
            continue
        address, kind, name = line.split()
        if name == "__initcall4_start":
            starts.append(int(address, 16))
        match = re.fullmatch(r"__initcall__kmod_(\w+)__\d+_\d+_(\w+)", name)
        if match:
            calls.setdefault(int(address, 16), []).append(f"{match[1]}.{match[2]}")
    if len(starts) != 1:
        raise ValueError("expected one start of the subsys initcalls")
    # ARM64 stores one PREL32 per initcall. Look by address so an unrecognized
    # entry among the known ones cannot just drop out of the comparison.
    for i, expected in enumerate(ORDER, -1):
        found = calls.get(starts[0] + 4 * i, [])
        if found != [expected]:
            raise ValueError(f"expected {expected} at subsys {i:+d}, found {found}")


if __name__ == "__main__":
    if not sys.argv[1:]:
        sys.exit("devices-beside.py System.map ...")
    for path in sys.argv[1:]:
        try:
            with Path(path).open() as rows:
                check(rows)
        except ValueError as error:
            sys.exit(f"{path}: {error}")
