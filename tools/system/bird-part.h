/* Optional parts of a card (docs/CHOICES.md). A build split into parts links
 * their SYSTEM paths into PART_MOUNTS/<name>. The first launch that needs a
 * part mounts its pack, which stays mounted until power-off. Nothing here
 * runs at boot or in the menu, and a whole build pays one lstat.
 *
 * As with SYSTEM, a pack's bytes are checked when it is installed, repaired or
 * kept, not at launch: it must be a regular file of the signed size whose
 * header names this part and this build. */
#include <dirent.h>
#include <linux/loop.h>
#include <sys/ioctl.h>
#include <sys/mount.h>

#ifndef PART_MOUNTS
#define PART_MOUNTS BIRD_RUN "/packs"
#endif
#ifndef PART_SYSTEM
#define PART_SYSTEM ""
#endif
#ifndef PART_CMDLINE
#define PART_CMDLINE "/proc/cmdline"
#endif
/* The card's files by the mount that owns the partition. A part stays open
 * until power off, and opened through /storage/bird-data it kept /storage from
 * closing, and the card with it. */
#ifndef PART_DATA
#define PART_DATA "/run/bird-data"
#endif
#ifndef PART_SCREEN
#define PART_SCREEN "/flash/bird/bird-input-tester"
#endif

enum { PART_DAMAGED = -1, PART_READY, PART_ABSENT };
#define PORT_SHORT 15 /* seconds: a port that ran longer did not miss its libraries */

/* One path of each part in tools/system/alpha-parts.py, and what to call it.
 * The emulators that are a core alone have no row: core_part() names them. */
static const struct part { const char *name, *path, *title; } parts[] = {
    { "koreader", "/usr/lib/koreader", "BOOKS" },
    { "compat32", "/usr/bin/box86", "32-BIT PORTS" },
    { "portmaster-runtime", "/usr/config/PortMaster", "PORTS" },
    { "ppsspp", "/usr/bin/ppsspp", "PSP" },
    { "retroarch", "/usr/bin/retroarch", "RETROARCH" },
    { "mpv", "/usr/bin/mpv", "THE PLAYER" },
    { "openbor", "/usr/bin/OpenBOR", "OPENBOR" },
    { "arcade", "/usr/lib/libretro/fbneo_libretro.so", "ARCADE" },
    { "scummvm", "/usr/lib/libretro/scummvm_libretro.so", "SCUMMVM" },
    { "scummvm-cjk", "/usr/share/scummvm-cjk", "SCUMMVM FONTS" },
    { "scummvm-ultima", "/usr/share/scummvm-ultima", "ULTIMA DATA" },
    { "ds", "/usr/config/drastic", "DS" },
    { "dsperate", "/usr/bin/dsperate", "DSPERATE" },
    { "save-import", "/usr/lib/bird-import", "SAVE IMPORT" },
};

/* As bird-init does for SYSTEM's loop: squashfs reads whole blocks itself, so
 * read-ahead only queues blocks nobody asked for (docs/SUPERVISOR.md). Left
 * on, a start from a part would be slower than the same start from SYSTEM. */
static void no_read_ahead(int number)
{
    char path[64];
    snprintf(path, sizeof(path), "/sys/block/loop%d/queue/read_ahead_kb", number);
    int fd = open(path, O_WRONLY | O_CLOEXEC);
    if (fd < 0 || write(fd, "0", 1) != 1)
        printf("Bird part read-ahead stays on loop=%d\n", number);
    if (fd >= 0)
        close(fd);
}

static bool mount_archive(int fd, const char *dir)
{
    int control = open("/dev/loop-control", O_RDWR | O_CLOEXEC);
    if (control < 0)
        return false;
    struct loop_config setup = { .fd = fd, .info.lo_flags = LO_FLAGS_READ_ONLY | LO_FLAGS_AUTOCLEAR };
    char path[40];
    int loop = -1, number = 0;
    /* Finding a free device and taking it are two steps, and another mount may
     * take it in between. Ask again then, or a sound part reads as damaged. */
    for (int attempt = 0; attempt < 8 && loop < 0; attempt++) {
        number = ioctl(control, LOOP_CTL_GET_FREE);
        if (number < 0)
            break;
        snprintf(path, sizeof(path), "/dev/loop%d", number);
        loop = open(path, O_RDONLY | O_CLOEXEC);
        if (loop >= 0 && ioctl(loop, LOOP_CONFIGURE, &setup)) {
            bool taken = errno == EBUSY;
            close(loop);
            loop = -1;
            if (!taken)
                break;
        }
    }
    close(control);
    if (loop < 0)
        return false;
    bool ok = !mount(path, dir, "squashfs", MS_RDONLY | MS_NODEV | MS_NOSUID, NULL);
    close(loop);
    if (ok)
        no_read_ahead(number);
    return ok;
}

#ifndef PART_MOUNT
#define PART_MOUNT mount_archive
#define PART_UNMOUNT umount
#endif

/* The first lines of pack.tsv. The rest lists every file and can be large. */
static bool part_header(const char *dir, const char *name, const char *release)
{
    char path[256], want[192], got[192];
    int n = snprintf(want, sizeof(want), "birdpack\t1\nid\t%s\nrelease\t%s\n", name, release);
    snprintf(path, sizeof(path), "%s/pack.tsv", dir);
    int fd = open(path, O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return false;
    bool ok = n > 0 && n < (int)sizeof(want) && read(fd, got, n) == n && !memcmp(got, want, n);
    close(fd);
    return ok;
}

static bool part_release(char *release, size_t size)
{
    char line[4096], *next = line, *arg;
    if (load(PART_CMDLINE, line, sizeof(line)) < 0)
        return false;
    while ((arg = strsep(&next, " \n"))) {
        if (strncmp(arg, "bird_release=", 13))
            continue;
        arg += 13;
        if (arg[0] != 'v' || strlen(arg) >= size || strstr(arg, "..") ||
            strspn(arg, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-") != strlen(arg))
            return false;
        strcpy(release, arg);
        return true;
    }
    return false;
}

/* The size the build's signed description gives this pack. Its signature was
 * checked when the build was installed; it is compact JSON with sorted keys. */
static long long part_size(const char *release, const char *name)
{
    static char text[1 << 18];
    char path[256], key[128];
    snprintf(path, sizeof(path), DATA "/Bird/runtime/%s.build.json", release);
    snprintf(key, sizeof(key), "\"packs/%s.birdpack\":[", name);
    if (load(path, text, sizeof(text)) < 0)
        return -1;
    const char *at = strstr(text, key);
    return at ? strtoll(at + strlen(key), NULL, 10) : -1;
}

static int part_mount(const char *name)
{
    char release[64], dir[128], path[256];
    struct stat file;
    if (!part_release(release, sizeof(release)))
        return PART_DAMAGED;
    snprintf(dir, sizeof(dir), PART_MOUNTS "/%s", name);
    if (part_header(dir, name, release))
        return PART_READY;
    snprintf(path, sizeof(path), PART_DATA "/Bird/runtime/%s/packs/%s.birdpack", release, name);
    int fd = open(path, O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return errno == ENOENT ? PART_ABSENT : PART_DAMAGED;
    int result = PART_DAMAGED;
    if (!fstat(fd, &file) && S_ISREG(file.st_mode) && file.st_size > 0 &&
        file.st_size == part_size(release, name) &&
        (!mkdir(dir, 0755) || errno == EEXIST) && PART_MOUNT(fd, dir)) {
        if (part_header(dir, name, release))
            result = PART_READY;
        else
            PART_UNMOUNT(dir);
    }
    close(fd);
    return result;
}

/* The part that holds a libretro core. */
static const char *core_part(const char *core, char *name, size_t size)
{
    if (!strcmp(core, "fbneo") || !strcmp(core, "mame2003_plus"))
        return "arcade";
    if (!strcmp(core, "scummvm"))
        return "scummvm";
    snprintf(name, size, "core-%s", core);
    for (char *c = name; *c; c++)
        if (*c == '_')
            *c = '-';
    return name;
}

/* Mount one part if this build keeps it outside SYSTEM. */
static int part_ready(const char *name)
{
    const char *probe = NULL;
    for (size_t i = 0; i < sizeof(parts) / sizeof(*parts); i++)
        if (!strcmp(parts[i].name, name))
            probe = parts[i].path;
    char path[256], target[256], prefix[192], library[96];
    /* A core's own part: "core-genesis-plus-gx" holds genesis_plus_gx. */
    if (!probe && !strncmp(name, "core-", 5) && strlen(name) < 48 && !strchr(name, '/')) {
        snprintf(library, sizeof(library), "/usr/lib/libretro/%s_libretro.so", name + 5);
        for (char *c = library; *c; c++)
            if (*c == '-')
                *c = '_';
        probe = library;
    }
    if (!probe)
        return PART_DAMAGED;
    snprintf(path, sizeof(path), PART_SYSTEM "%s", probe);
    snprintf(prefix, sizeof(prefix), PART_MOUNTS "/%s/", name);
    ssize_t n = readlink(path, target, sizeof(target) - 1);
    if (n < 0 || (size_t)n < strlen(prefix) || strncmp(target, prefix, strlen(prefix)))
        return PART_READY;
    if (mkdir(PART_MOUNTS, 0755) && errno != EEXIST)
        return PART_DAMAGED;
    /* Two callers of one part must not mount it twice. One lock a part, so
     * that a launch never waits for the attach of another. */
    snprintf(path, sizeof(path), PART_MOUNTS "/.%s.lock", name);
    int lock = open(path, O_RDWR | O_CREAT | O_CLOEXEC, 0600);
    if (lock < 0 || flock(lock, LOCK_EX)) {
        if (lock >= 0)
            close(lock);
        return PART_DAMAGED;
    }
    int result = part_mount(name);
    close(lock);
    return result;
}

/* Say on the screen why nothing starts, until A or B. */
static void part_screen(const char *name, int why)
{
    const char *title = strncmp(name, "core-", 5) ? "THIS PART" : "THIS EMULATOR";
    for (size_t i = 0; i < sizeof(parts) / sizeof(*parts); i++)
        if (!strcmp(parts[i].name, name))
            title = parts[i].title;
    printf("Bird part unavailable name=%s reason=%s\n", name, why == PART_ABSENT ? "absent" : "damaged");
    fflush(stdout);
    pid_t pid = fork();
    if (!pid) {
        execl(PART_SCREEN, PART_SCREEN, why == PART_ABSENT ? "--part-missing" : "--part-damaged",
              title, (char *)NULL);
        _exit(127);
    }
    if (pid > 0)
        waitpid(pid, NULL, 0);
}

/* Mount a part a launch can't do without, or say why not. */
static bool part_needed(const char *name)
{
    int result = part_ready(name);
    if (result != PART_READY)
        part_screen(name, result);
    return result == PART_READY;
}

/* What a few ScummVM games need beside the engine. A card without it still
 * starts the others; a damaged one is said, and the game starts. */
static void scummvm_extras(void)
{
    static const char *const extras[] = { "scummvm-cjk", "scummvm-ultima" };
    for (size_t i = 0; i < sizeof(extras) / sizeof(*extras); i++)
        if (part_ready(extras[i]) == PART_DAMAGED)
            part_screen(extras[i], PART_DAMAGED);
}

/* The next string of a JSON array, or NULL at its end. Names with escapes in
 * them match nothing. */
static const char *port_string(const char **at, size_t *length)
{
    const char *start = strpbrk(*at, "\"]");
    if (!start || *start == ']')
        return NULL;
    const char *end = ++start;
    while (*end && *end != '"')
        end += *end == '\\' && end[1] ? 2 : 1;
    if (!*end)
        return NULL;
    *at = end + 1;
    *length = (size_t)(end - start);
    return start;
}

static const char *port_array(const char *json, const char *key)
{
    const char *at = strstr(json, key);
    if (!at)
        return NULL;
    at += strlen(key);
    at += strspn(at, " \t\r\n:");
    return *at == '[' ? at + 1 : NULL;
}

/* 1 when this PortMaster description is of the script and offers no 64-bit
 * build, 0 when it is of the script and does or doesn't say, -1 otherwise. */
static int port_says(const char *json, const char *script)
{
    const char *at = port_array(json, "\"items\""), *text;
    size_t length, want = strlen(script);
    bool mine = false, listed = false, wide = false;
    while (at && (text = port_string(&at, &length)))
        mine |= length == want && !memcmp(text, script, want);
    if (!mine)
        return -1;
    at = port_array(json, "\"arch\"");
    while (at && (text = port_string(&at, &length))) {
        listed = true;
        wide |= length == 7 && !memcmp(text, "aarch64", 7);
    }
    return listed && !wide;
}

/* Is this port a 32-bit or x86 one? PortMaster's description beside its
 * files says it. Read only on a card without the part, never on one with it. */
static bool port_needs_32bit(const char *script)
{
    const char *slash = strrchr(script, '/');
    char folder[1024], path[1600];
    static char json[1 << 15];
    if (!slash || (size_t)(slash - script) >= sizeof(folder))
        return false;
    snprintf(folder, sizeof(folder), "%.*s", (int)(slash - script), script);
    DIR *ports = opendir(folder);
    if (!ports)
        return false;
    int says = -1;
    struct dirent *port, *file;
    while (says < 0 && (port = readdir(ports))) {
        if (port->d_name[0] == '.')
            continue;
        snprintf(path, sizeof(path), "%s/%s", folder, port->d_name);
        DIR *game = opendir(path);
        if (!game)
            continue;
        while (says < 0 && (file = readdir(game))) {
            size_t n = strlen(file->d_name);
            if (strcmp(file->d_name, "port.json") &&
                (n < 10 || strcmp(file->d_name + n - 10, ".port.json")))
                continue;
            snprintf(path, sizeof(path), "%s/%s/%s", folder, port->d_name, file->d_name);
            if (load(path, json, sizeof(json)) > 0)
                says = port_says(json, slash + 1);
        }
        closedir(game);
    }
    closedir(ports);
    return says == 1;
}

/* A 32-bit port on a card without its part ends at once, without a word. Asked
 * only then, so that no port waits for the card to be read before it starts. */
static void port_ended(const char *script, long seconds)
{
    if (seconds < PORT_SHORT && part_ready("compat32") == PART_ABSENT && port_needs_32bit(script))
        part_screen("compat32", PART_ABSENT);
}

/* PortMaster's own files, and the 32-bit libraries if the card has them. */
static bool ports_ready(void)
{
    int result = part_ready("portmaster-runtime");
    if (result != PART_READY) {
        part_screen("portmaster-runtime", result);
        return false;
    }
    if (part_ready("compat32") == PART_DAMAGED) {
        part_screen("compat32", PART_DAMAGED);
        return false;
    }
    return true;
}
