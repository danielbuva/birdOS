# Save states skipped by Backup

**Confirmed on the host, source d0d3d3538.** In [sync_spare.py](../apps/sync/sync_spare.py#L175)
lines 175–178 and 187–203, `stale` excludes a changed file if its size matches and its timestamp
differs by at most two seconds. The old bytes then stay on the backup card. [Backup.after](../../apps/backup/backup_app.py#L96)
lines 96–110 receives zero states left out. A missing first card later leaves only the older state.
This does not delete the live state and does not affect the in-game save comparison.

Run `python3 -B limit.py python3 -B probe.py` here. It exits 1 on this revision. For offsets of
0, 1 and 2 seconds the actual `back_up_states` returned `(0, 0)` and the copy still read `old`
instead of `new`. No physical card was involved.

Compare bytes or a trusted content digest before skipping ambiguous matches. Count unstable sources
as deferred and tell the person which states still need a backup. Keep the existing readback.
