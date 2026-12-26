# Vulkan trial 7 on handheld A: do the faults come from our patches?

From the Vulkan thread, 2026-12-26. Right after trial 6, while its folder is still there: it takes the names of the cases that faulted or failed from trial 6's out/result.jsonl and runs each twice with three drivers: ours, ours without the optimizer's four compiler patches, and Mesa 26.3.3 as it is upstream.

1. `tar xf trial-7.tar -C /run/vulkan-trial-7` (47 MB). Same limits and watchdog as before. Upstream's driver is known to stop this chip in tests of groups of threads, so more kernel lines are expected.
2. `./run-on-unit.sh /run/vulkan-trial-6`. At most 60 cases, a few minutes, at most 60 s a run. Stopped and started again, it goes on.

Please send the printed lines. compare.jsonl holds the kernel lines of each run, that is welcome too. If trial 6 names no case, this one has nothing to do.
