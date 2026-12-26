# The last usable data header can be lost

**Confirmed in a host file at d0d3d3538.** [launcher/bird-grow.c](../../launcher/bird-grow.c#L265)
lines 265–270 accept the spare when the primary fails validation. Lines 289–300 expand the
bitmap and write the spare before the primary, even when the spare is the only valid copy.

1. Start with a small volume that needs expansion and a bad primary checksum.
2. Keep the original spare valid. Update the bitmap and its directory entry.
3. Stop halfway through the first 12-sector boot-region write. The new size now has the old checksum.
4. Try again. Both checks fail and `grow` returns 1. The shell leaves the helper for another
   try, but the helper can no longer use either header.

Run `python3 -B ../backup-model/limit.py python3 -B probe.py` here. The real host build
returned 0 with either fault alone. Together they left both checksums invalid and the retry
returned 1, so the probe exits 1. This shows a failure to recover BIRD-DATA. No claim about
the rest of the boot or any physical medium follows from the test.

When the primary is invalid, write and flush the primary from the good spare first.
Keep the existing order when the primary is valid. Leave partition publication last.
