/* SPDX-License-Identifier: GPL-2.0-or-later
 * Fixed early mount table. Shared by the native PID1 trial and the shell's
 * standalone FIFO helper; the builder still checks the exact fstab.
 */
#ifndef BIRD_EARLY_MOUNTS_H
#define BIRD_EARLY_MOUNTS_H
#define AT_FDCWD (-100)
#define SYS_mknodat 33
#define SYS_mkdirat 34
#define SYS_umount2 39
#define SYS_mount 40
#define MS_NOSUID 2
#define MS_NODEV 4
#define MS_STRICTATIME (1UL << 24)
#define MNT_DETACH 2
#define S_IFIFO 0010000

static const struct {
    const char *type, *path;
    long flags;
    const char *options;
} early_mounts[] = {
    { "devtmpfs", "/dev", 0, 0 },
    { "proc", "/proc", 0, 0 },
    { "sysfs", "/sys", 0, 0 },
    { "tmpfs", "/run", MS_NOSUID | MS_NODEV | MS_STRICTATIME,
      "mode=755,size=20%,nr_inodes=800k" },
};

/* 0: ready; 1: failed, rolled back; 2: rollback also failed. Never silently
 * start a second mount pass on a partly established table in the native path.
 */
static int early_mount_and_fifo(void) {
    unsigned n = 0;
    int result = 1;
    for (; n < sizeof(early_mounts) / sizeof(early_mounts[0]); ++n) {
        long type = (long)early_mounts[n].type;
        if (call(SYS_mount, type, (long)early_mounts[n].path, type,
                 early_mounts[n].flags, (long)early_mounts[n].options))
            goto fallback;
    }
    if (!call(SYS_mkdirat, AT_FDCWD, (long)"/run/bird", 0777, 0, 0) &&
        !call(SYS_mknodat, AT_FDCWD, (long)"/run/bird/bird-storage-ready",
              S_IFIFO | 0600, 0, 0))
        return 0;
fallback:
    while (n)
        if (call(SYS_umount2, (long)early_mounts[--n].path, MNT_DETACH, 0, 0, 0))
            result = 2;
    return result;
}
#endif
