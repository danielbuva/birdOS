/* Private split roots only. The release hook has already authenticated
 * every listed bird/ file and bound that directory read-only. Never take
 * provider names, permissions or hashes from the writable runtime. */
#include <linux/loop.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/statvfs.h>
#include <sys/sysmacros.h>

#define ROUTES "/flash/bird/core-routes.tsv"
#define PACKS BIRD_RUN "/packs"

struct route {
    char release[64], name[64], archive[65];
};

static bool digest_field(const char *value)
{
    return value && strlen(value) == 64 && strspn(value, "0123456789abcdef") == 64;
}

/* A historical release can have no table. An unlisted file beside its
 * authenticated runner must never grant an additional permission. */
static int route_file(struct route *r, char *text, size_t size)
{
    char line[4096], path[256], *next = line, *arg;
    struct stat real, bound;
    if (load("/proc/cmdline", line, sizeof(line)) < 0)
        return 1;
    while ((arg = strsep(&next, " \n"))) {
        if (strncmp(arg, "bird_release=", 13))
            continue;
        arg += 13;
        /* v0.1.0-alpha.1-iabd7fa4, or v6.23-iabd7fa4 for a build from before 0.1.0. */
        if (*r->release || arg[0] != 'v' || arg[1] < '0' || arg[1] > '9' ||
            strlen(arg) >= sizeof(r->release) || strstr(arg, "..") ||
            strspn(arg, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-") != strlen(arg))
            return 1;
        strcpy(r->release, arg);
    }
    if (!*r->release)
        return 1;
    snprintf(path, sizeof(path), "/flash/bird-releases/%s/deploy-manifest.tsv", r->release);
    FILE *manifest = fopen(path, "re");
    if (!manifest)
        return 1;
    bool listed = false;
    while (fgets(line, sizeof(line), manifest)) {
        static const char entry[] = "file\tbird/core-routes.tsv\t";
        if (!strncmp(line, entry, sizeof(entry) - 1))
            listed = true;
    }
    bool ok = feof(manifest) && !ferror(manifest);
    fclose(manifest);
    if (!ok)
        return 1;
    if (lstat(ROUTES, &bound))
        return !listed && errno == ENOENT ? DECLINED : 1;
    snprintf(path, sizeof(path), "/flash/bird-releases/%s/bird/core-routes.tsv", r->release);
    if (!listed || !S_ISREG(bound.st_mode) || lstat(path, &real) ||
        real.st_dev != bound.st_dev || real.st_ino != bound.st_ino)
        return 1;
    return load(ROUTES, text, size) > 0 ? 0 : 1;
}

/* Validate the complete table, including rows after the requested one.
 * Use only names from our compiled tuples to build a path. */
static bool select_pack(struct game *g, struct route *r, char *text)
{
    char header[96], *folder = NULL, *core = NULL;
    const char *identities[sizeof(tuples) / sizeof(*tuples)] = {0};
    snprintf(header, sizeof(header), "bird-core-routes\t1\t%s", r->release);
    if (strcmp(strsep(&text, "\n"), header) || !text)
        return false;
    while (*text) {
        char *row = strsep(&text, "\n"), *f = strsep(&row, "\t"), *c = strsep(&row, "\t");
        char *pack = strsep(&row, "\t"), *archive = strsep(&row, "\t");
        char *binary = strsep(&row, "\t"), *info = strsep(&row, "\t");
        if (!text || row || !digest_field(archive) || !digest_field(binary) || !digest_field(info) ||
            (folder && (strcmp(folder, f) > 0 || (!strcmp(folder, f) && strcmp(core, c) >= 0))))
            return false;
        folder = f;
        core = c;
        const struct tuple *tuple = NULL;
        for (size_t i = 0; i < sizeof(tuples) / sizeof(*tuples); i++)
            if (!strcmp(f, tuples[i].folder) && !strcmp(c, tuples[i].core))
                tuple = &tuples[i];
        char name[64];
        if (!tuple || strcmp(tuple->program, "retroarch") ||
            (size_t)snprintf(name, sizeof(name), "core-%s", tuple->core) >= sizeof(name))
            return false;
        for (char *p = name; *p; p++)
            if (*p == '_')
                *p = '-';
        if (strcmp(pack, name))
            return false;
        /* GB and GBC can share the same archive. The three validated
         * 64-byte fields and their separators must then match exactly. */
        for (size_t i = 0; i < sizeof(tuples) / sizeof(*tuples); i++) {
            if (strcmp(tuples[i].core, c))
                continue;
            if (identities[i] && memcmp(identities[i], archive, 3 * 65))
                return false;
            identities[i] = archive;
            break;
        }
        if (tuple == g->tuple) {
            strcpy(r->name, name);
            strcpy(r->archive, archive);
            snprintf(g->provider, sizeof(g->provider), "%s_%s", binary, info);
        }
    }
    return *r->name;
}

/* Feed the pinned coreutils verifier the very descriptor attached to the
 * loop. A rename between these operations cannot choose a second file. */
static bool archive_ok(const struct game *g, int fd, const char *digest)
{
    int fds[2], status;
    if (pipe2(fds, O_CLOEXEC))
        return false;
    pid_t pid = fork();
    if (!pid) {
        if (prctl(PR_SET_PDEATHSIG, SIGKILL) || getppid() == 1 ||
            dup2(fd, STDIN_FILENO) < 0 || dup2(fds[1], STDOUT_FILENO) < 0)
            _exit(125);
        execve("/usr/bin/sha256sum", (char *const[]){ "sha256sum", NULL }, (char *const[]){ NULL });
        _exit(127);
    }
    close(fds[1]);
    struct pollfd p[] = { { .fd = fds[0], .events = POLLIN }, { .fd = g->signals, .events = POLLIN } };
    char out[69];
    bool ok = pid > 0 && poll(p, 2, -1) > 0 && !p[1].revents &&
              read(fds[0], out, sizeof(out)) == 68 && !memcmp(out, digest, 64) &&
              !memcmp(out + 64, "  -\n", 4);
    close(fds[0]);
    if (pid > 0 && !ok)
        kill(pid, SIGKILL);
    return pid > 0 && waitpid(pid, &status, 0) == pid && !status && ok;
}

static bool mount_archive(int fd, const char *dir)
{
    int control = open("/dev/loop-control", O_RDWR | O_CLOEXEC);
    if (control < 0)
        return false;
    int number = ioctl(control, LOOP_CTL_GET_FREE);
    close(control);
    if (number < 0)
        return false;
    char path[40];
    snprintf(path, sizeof(path), "/dev/loop%d", number);
    int loop = open(path, O_RDONLY | O_CLOEXEC);
    if (loop < 0)
        return false;
    struct loop_config setup = { .fd = fd, .info.lo_flags = LO_FLAGS_READ_ONLY | LO_FLAGS_AUTOCLEAR };
    bool ok = !ioctl(loop, LOOP_CONFIGURE, &setup) &&
              !mount(path, dir, "squashfs", MS_RDONLY | MS_NODEV | MS_NOSUID, NULL);
    close(loop);
    return ok;
}

static bool same_archive(dev_t device, const struct stat *file)
{
    char path[40];
    snprintf(path, sizeof(path), "/dev/loop%u", minor(device));
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return false;
    struct loop_info64 info;
    struct stat loop;
    bool ok = !fstat(fd, &loop) && S_ISBLK(loop.st_mode) && loop.st_rdev == device &&
              !ioctl(fd, LOOP_GET_STATUS64, &info) && (info.lo_flags & LO_FLAGS_READ_ONLY) &&
              !info.lo_offset && !info.lo_sizelimit && info.lo_device == file->st_dev &&
              info.lo_inode == file->st_ino;
    close(fd);
    return ok;
}

/* A mount ID is unique until shutdown. Cross-check the leaf mounts as
 * well as the expected SYSTEM links, even when no hash work remains. */
static uint64_t mount_id(const char *path)
{
    struct statx s;
    return !statx(AT_FDCWD, path, AT_SYMLINK_NOFOLLOW, STATX_MNT_ID_UNIQUE, &s) &&
           (s.stx_mask & STATX_MNT_ID_UNIQUE) ? s.stx_mnt_id : 0;
}

static bool pack_leaves(struct game *g, const struct route *r, const char *dir, uint64_t id)
{
    struct statfs fs;
    int flags = ST_RDONLY | ST_NODEV | ST_NOSUID;
    char path[256], text[1024], expected[1024];
    if (statfs(dir, &fs) || fs.f_type != SQUASHFS_MAGIC || (fs.f_flags & flags) != flags)
        return false;
    snprintf(path, sizeof(path), "%s/pack.tsv", dir);
    if (mount_id(path) != id || !filled(path) || load(path, text, sizeof(text)) < 0)
        return false;
    long long sizes[2];
    for (int i = 0; i < 2; i++) {
        struct stat leaf, system;
        char link[128];
        snprintf(link, sizeof(link), PROVIDERS "%s_libretro.%s", g->tuple->core, i ? "info" : "so");
        snprintf(path, sizeof(path), "%s%s", dir, link);
        if (mount_id(path) != id || lstat(path, &leaf) || !S_ISREG(leaf.st_mode) || !leaf.st_size ||
            stat(link, &system) || system.st_dev != leaf.st_dev || system.st_ino != leaf.st_ino)
            return false;
        sizes[i] = leaf.st_size;
    }
    snprintf(expected, sizeof(expected), "birdpack\t1\nid\t%s\nrelease\t%s\n"
             "usr/lib/libretro/%s_libretro.info\t%lld\t%s\n"
             "usr/lib/libretro/%s_libretro.so\t%lld\t%.64s\n",
             r->name, r->release, g->tuple->core, sizes[1], g->provider + 65,
             g->tuple->core, sizes[0], g->provider);
    return !strcmp(text, expected);
}

static bool pack_directory(const char *dir)
{
    struct stat s;
    return !mkdir(dir, 0755) || (errno == EEXIST && !lstat(dir, &s) && S_ISDIR(s.st_mode));
}

static bool unchanged(int fd, const struct stat *before)
{
    struct stat after;
    return !fstat(fd, &after) && after.st_size == before->st_size &&
           after.st_ctim.tv_sec == before->st_ctim.tv_sec && after.st_ctim.tv_nsec == before->st_ctim.tv_nsec;
}

static bool checked_pack(struct game *g, const struct route *r, int fd, const char *dir)
{
    struct stat before, mounted;
    char stamp[128], previous[256], value[256];
    if (fstat(fd, &before) || !S_ISREG(before.st_mode) || !before.st_size ||
        !pack_directory(PACKS) || !pack_directory(dir))
        return false;
    uint64_t parent = mount_id(PACKS), id = mount_id(dir);
    if (!parent || !id)
        return false;
    bool cold = id == parent;
    if (cold) {
        stage("pack-verify");
        if (!archive_ok(g, fd, r->archive) || !unchanged(fd, &before) || !mount_archive(fd, dir))
            return false;
        id = mount_id(dir);
    }
    /* A shell-first mount needs one proof against the selected archive.
     * The receipt is private to this boot and this kernel mount. */
    snprintf(stamp, sizeof(stamp), PACKS "/%s.verified", r->name);
    snprintf(value, sizeof(value), "%llu %llu %llu %lld %lld.%ld %s %s\n",
             (unsigned long long)id, (unsigned long long)before.st_dev,
             (unsigned long long)before.st_ino, (long long)before.st_size,
             (long long)before.st_ctim.tv_sec, before.st_ctim.tv_nsec, r->release, r->archive);
    bool cached = !cold && load(stamp, previous, sizeof(previous)) > 0 && !strcmp(previous, value);
    if (!id || id == parent || !pack_leaves(g, r, dir, id) ||
        (!cached && (stat(dir, &mounted) || !same_archive(mounted.st_dev, &before) ||
                     (!cold && !archive_ok(g, fd, r->archive)))) ||
        !unchanged(fd, &before) || mount_id(dir) != id || (!cached && !store(stamp, value))) {
        if (cold && id && id != parent && mount_id(dir) == id)
            umount(dir);
        return false;
    }
    snprintf(g->directory, sizeof(g->directory), "%s/usr/lib/libretro", dir);
    stage(cached ? "pack-reused" : "pack-verified");
    return true;
}

static int prepare_pack(struct game *g)
{
    struct route r = {0};
    char text[16384], path[256], dir[96];
    int result = route_file(&r, text, sizeof(text));
    if (result)
        return result;
    if (!select_pack(g, &r, text))
        return 1;
    snprintf(dir, sizeof(dir), PACKS "/%s", r.name);
    snprintf(path, sizeof(path), DATA "/Bird/runtime/%s/packs/%s.birdpack", r.release, r.name);
    int fd = open(path, O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return 1;
    bool ok = checked_pack(g, &r, fd, dir);
    close(fd);
    return ok ? 0 : 1;
}
