/* debug-checks test init: drive the drivers birdOS patches, then power off. */
#include <dirent.h>
#include <fcntl.h>
#include <linux/input.h>
#include <linux/loop.h>
#include <linux/netlink.h>
#include <sound/asound.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/klog.h>
#include <sys/mman.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

static void put(const char *path, const char *value)
{
    int fd = open(path, O_WRONLY);
    if (fd < 0) return;
    if (write(fd, value, strlen(value)) < 0) {}
    close(fd);
}

/* The backlight's driver asks for a clock's rate at every step (h700-pwm-lock.patch). */
static int light_test(void)
{
    DIR *d = opendir("/sys/class/backlight");
    struct dirent *e;
    int steps = 0;
    while (d && (e = readdir(d))) {
        char path[320], value[16];
        if (e->d_name[0] == '.') continue;
        snprintf(path, sizeof path, "/sys/class/backlight/%s/brightness", e->d_name);
        int fd = open(path, O_WRONLY);
        for (int i = 0; fd >= 0 && i < 40; i++) {
            int n = snprintf(value, sizeof value, "%d", 1 + i % 4);
            if (pwrite(fd, value, n, 0) == n) steps++;
        }
        if (fd >= 0) close(fd);
    }
    if (d) closedir(d);
    return steps;
}

/* read every small file under a tree: sysfs attributes run driver code */
static int files;
static void walk(const char *dir, int depth);
static void walk(const char *dir, int depth)
{
    struct dirent *e;
    DIR *d = opendir(dir);
    while (d && (e = readdir(d))) {
        char path[768], buf[4096];
        if (e->d_name[0] == '.') continue;
        snprintf(path, sizeof path, "%s/%s", dir, e->d_name);
        if (e->d_type == DT_DIR && depth) walk(path, depth - 1);
        else if (e->d_type == DT_REG) {
            int fd = open(path, O_RDONLY | O_NONBLOCK);
            if (fd >= 0) { if (read(fd, buf, sizeof buf) >= 0) files++; close(fd); }
        }
    }
    if (d) closedir(d);
}

static int press(int ms, int rumble)
{
    struct pollfd p[8];
    int n = 0, events = 0;
    for (int i = 0; i < 8; i++) {
        char path[64];
        snprintf(path, sizeof path, "/dev/input/event%d", i);
        int fd = open(path, O_RDWR | O_NONBLOCK);
        if (fd < 0) continue;
        p[n].fd = fd; p[n].events = POLLIN; n++;
        if (rumble) {
            struct ff_effect fx = { .type = FF_RUMBLE, .id = -1 };
            fx.u.rumble.strong_magnitude = 0x8000;
            fx.replay.length = 50;
            if (ioctl(fd, EVIOCSFF, &fx) >= 0) {
                struct input_event go = { .type = EV_FF, .code = fx.id, .value = 1 };
                if (write(fd, &go, sizeof go) < 0) {}
            }
        }
    }
    for (int left = ms / 10; left > 0; left--) {
        if (poll(p, n, 10) <= 0) continue;
        for (int i = 0; i < n; i++) {
            struct input_event ev[32];
            ssize_t got = read(p[i].fd, ev, sizeof ev);
            for (int k = 0; k < got / (ssize_t)sizeof ev[0]; k++) events += ev[k].type == EV_KEY;
        }
    }
    for (int i = 0; i < n; i++) close(p[i].fd);
    return events;
}

static void rebind(const char *driver)
{
    char dir[256], path[768], names[8][128];
    int n = 0;
    struct dirent *e;
    snprintf(dir, sizeof dir, "/sys/bus/platform/drivers/%s", driver);
    DIR *d = opendir(dir);
    if (!d) { printf("no driver %s\n", driver); return; }
    while (n < 8 && (e = readdir(d)))
        if (e->d_type == DT_LNK && strcmp(e->d_name, "module"))
            snprintf(names[n++], sizeof names[0], "%.127s", e->d_name);
    closedir(d);
    for (int i = 0; i < n; i++) {
        snprintf(path, sizeof path, "%s/unbind", dir); put(path, names[i]);
        usleep(50000);
        snprintf(path, sizeof path, "%s/bind", dir); put(path, names[i]);
        printf("rebound %s %s\n", driver, names[i]);
    }
}

static void churn(const char *root)
{
    char a[512], b[512], data[8192];
    memset(data, 'b', sizeof data);
    snprintf(a, sizeof a, "%s/t", root); mkdir(a, 0755);
    for (int i = 0; i < 150; i++) {
        snprintf(a, sizeof a, "%s/t/a-rather-long-file-name-number-%03d-that-gets-shorter.sav", root, i);
        int fd = open(a, O_CREAT | O_WRONLY, 0644);
        if (fd < 0) { perror(a); return; }
        for (int k = 0; k <= i % 5; k++) if (write(fd, data, sizeof data) < 0) {}
        if (i % 7 == 0) fsync(fd);
        close(fd);
        snprintf(b, sizeof b, "%s/t/%03d", root, i);
        if (rename(a, b)) perror("rename");
        if (i % 3 == 0) unlink(b);
    }
    sync();
}

static void read_all(const char *dir)
{
    for (int c = 0; c < 4; c++)
        if (!fork()) { walk(dir, 3); _exit(0); }
    while (wait(0) > 0) {}
}

/* Saves, replaced the way bird-save.h does it. A save is one byte value
 * throughout, so a reader can tell a whole old or new one from anything else. */
#define SAVES "/exfat/saves"
static int bad_saves;

static int save_size(int n) { return 700 + (n % 9) * 4096; }

static int replace(const char *name, int n, int value)
{
    char stage[600], target[600], data[40000];
    int size = save_size(n);
    snprintf(target, sizeof target, SAVES "/%s", name);
    snprintf(stage, sizeof stage, SAVES "/.%s.%d.new", name, getpid());
    memset(data, value, size);
    int fd = open(stage, O_CREAT | O_EXCL | O_WRONLY, 0644);
    if (fd < 0) return -1;
    if (write(fd, data, size) != size || fsync(fd)) { close(fd); unlink(stage); return -1; }
    close(fd);
    if (rename(stage, target)) { unlink(stage); return -1; }
    int dir = open(SAVES, O_RDONLY | O_DIRECTORY);
    if (fsync(dir)) printf("folder sync failed\n");
    close(dir);
    return 0;
}

/* The value of a whole save, or -1. */
static int read_save(const char *name, int n)
{
    char path[600], data[40001];
    snprintf(path, sizeof path, SAVES "/%s", name);
    int fd = open(path, O_RDONLY), size = save_size(n);
    if (fd < 0) return -1;
    ssize_t got = read(fd, data, sizeof data);
    close(fd);
    if (got != size) return -1;
    for (int i = 1; i < size; i++)
        if (data[i] != data[0]) return -1;
    return (unsigned char)data[0];
}

static void save_name(char *out, size_t room, const char *kind, int n)
{
    snprintf(out, room, "%s game number %03d with a long name (World).srm", kind, n);
}

static void check(const char *name, int n, int want, const char *when)
{
    int got = read_save(name, n);
    if (got < 0 || (want >= 0 && got != want)) {
        if (bad_saves++ < 10) printf("BAD SAVE %s: %s read %d, want %d\n", when, name, got, want);
    }
}

static void saves_test(void)
{
    char name[200];
    enum { MANY = 200, SHARED = 12, OWN = 40 };
    mkdir(SAVES, 0755);
    /* many files, each replaced five times */
    for (int round = 1; round <= 5; round++)
        for (int n = 0; n < MANY; n++) {
            save_name(name, sizeof name, "many", n);
            if (replace(name, n, round)) bad_saves++;
        }
    for (int n = 0; n < MANY; n++) { save_name(name, sizeof name, "many", n); check(name, n, 5, "after many"); }
    printf("STEP saves many bad=%d\n", bad_saves);

    /* two programs in one folder, on their own saves and on the same ones,
     * while a third reads and lists */
    for (int n = 0; n < SHARED; n++) { save_name(name, sizeof name, "shared", n); replace(name, n, 1); }
    pid_t writer[2];
    for (int w = 0; w < 2; w++)
        if (!(writer[w] = fork())) {
            bad_saves = 0;
            for (int round = 0; round < 25; round++) {
                for (int n = 0; n < SHARED; n++) {
                    save_name(name, sizeof name, "shared", n);
                    if (replace(name, n, 10 + w)) bad_saves++;
                }
                for (int n = 0; n < OWN; n += 4) {
                    save_name(name, sizeof name, w ? "second" : "first", n);
                    if (replace(name, n, round)) bad_saves++; else check(name, n, round, "own");
                }
            }
            _exit(bad_saves > 0);
        }
    int status, running = 2, reads = 0, listed = 0;
    while (running) {
        for (int n = 0; n < SHARED; n++, reads++) { save_name(name, sizeof name, "shared", n); check(name, n, -1, "read while replaced"); }
        DIR *d = opendir(SAVES);
        while (d && readdir(d)) listed++;
        if (d) closedir(d);
        for (int w = 0; w < 2; w++)
            if (writer[w] && waitpid(writer[w], &status, WNOHANG) == writer[w]) {
                if (!WIFEXITED(status) || WEXITSTATUS(status)) bad_saves++;
                writer[w] = 0; running--;
            }
    }
    printf("STEP saves two-writers reads=%d listed=%d bad=%d\n", reads, listed > 0, bad_saves);

    /* a full card: a replacement may fail, and then the old save stays */
    int fd = open("/exfat/filler", O_CREAT | O_WRONLY, 0644), chunk = 1 << 20;
    char *fill = calloc(1, chunk);
    while (chunk >= 512) if (write(fd, fill, chunk) != chunk) chunk /= 2;
    close(fd);
    free(fill);
    static int value[MANY];
    int done = 0, refused = 0;
    for (int n = 0; n < MANY; n++) value[n] = 5;
    for (int round = 6; round <= 8; round++) {
        for (int n = 0; n < MANY; n++) {
            save_name(name, sizeof name, "many", n);
            if (replace(name, n, round)) refused++; else value[n] = round, done++;
            check(name, n, value[n], "full card");
        }
        /* room for a few, so some succeed on a card that is all but full */
        struct stat st;
        if (!stat("/exfat/filler", &st) && truncate("/exfat/filler", st.st_size - round * 65536)) {}
    }
    printf("STEP saves full replaced=%d refused=%d bad=%d\n", done, refused, bad_saves);

    /* case only, and onto a longer and a shorter file */
    replace("Case.srm", 3, 1); replace("case.SRM", 3, 2); check("Case.srm", 3, 2, "case");
    unlink("/exfat/filler");

    /* from the card again, not from the cache */
    sync();
    if (umount("/exfat") || mount("/dev/mmcblk0p2", "/exfat", "exfat", 0, 0)) bad_saves++;
    for (int n = 0; n < MANY; n++) { save_name(name, sizeof name, "many", n); check(name, n, value[n], "remounted"); }
    for (int n = 0; n < SHARED; n++) { save_name(name, sizeof name, "shared", n); check(name, n, -1, "remounted"); }
    printf("STEP saves remounted bad=%d\n", bad_saves);
}

/* Take most of the free memory, fill it, read it back and give it up, so the
 * page records made at start are all used and freed again. */
static void memory_test(void)
{
    char line[200];
    long kb = 0, wrong = 0;
    FILE *f = fopen("/proc/meminfo", "r");
    while (f && fgets(line, sizeof line, f))
        if (sscanf(line, "MemAvailable: %ld", &kb) == 1) break;
    if (f) fclose(f);
    size_t size = (size_t)kb / 10 * 7 * 1024;
    for (int round = 0; round < 2; round++) {
        uint64_t *m = mmap(0, size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (m == MAP_FAILED) { wrong++; break; }
        for (size_t i = 0; i < size / 8; i += 512) m[i] = i ^ round;
        for (size_t i = 0; i < size / 8; i += 512) wrong += m[i] != (i ^ round);
        munmap(m, size);
    }
    printf("STEP memory MiB=%zu wrong=%ld\n", size >> 20, wrong);
}

/* Events must still reach a listener, and still be harmless with none. */
static void events_test(void)
{
    const char *uevent = "/sys/class/input/event0/uevent";
    put(uevent, "change");
    int s = socket(AF_NETLINK, SOCK_DGRAM | SOCK_NONBLOCK, NETLINK_KOBJECT_UEVENT);
    struct sockaddr_nl at = { .nl_family = AF_NETLINK, .nl_groups = 1 };
    int bound = bind(s, (struct sockaddr *)&at, sizeof at);
    put(uevent, "change");
    struct pollfd p = { s, POLLIN, 0 };
    char msg[4096];
    int got = poll(&p, 1, 2000) > 0 && recv(s, msg, sizeof msg, 0) > 0;
    close(s);
    put(uevent, "change");
    printf("STEP events bound=%d heard=%d\n", !bound, got);
}

static void files_test(void)
{
    const char *dirs[] = { "/fat", "/exfat", "/ext", "/sq", "/merged" };
    for (int i = 0; i < 5; i++) mkdir(dirs[i], 0755);
    int a = mount("/dev/mmcblk0p1", "/fat", "vfat", 0, 0);
    int b = mount("/dev/mmcblk0p2", "/exfat", "exfat", 0, 0);
    int c = mount("/dev/mmcblk0p3", "/ext", "ext4", 0, 0);
    printf("STEP mounts %d %d %d\n", a, b, c);
    churn("/fat"); churn("/exfat"); churn("/ext");
    int img = open("/fat/sys.img", O_RDONLY), ctl = open("/dev/loop-control", O_RDWR);
    char loop[32]; snprintf(loop, sizeof loop, "/dev/loop%d", ioctl(ctl, LOOP_CTL_GET_FREE));
    int l = open(loop, O_RDWR), d = ioctl(l, LOOP_SET_FD, img);
    int e = mount(loop, "/sq", "squashfs", MS_RDONLY, 0);
    mkdir("/ext/up", 0755); mkdir("/ext/work", 0755);
    int f = mount("overlay", "/merged", "overlay", 0, "lowerdir=/sq,upperdir=/ext/up,workdir=/ext/work");
    printf("STEP images %d %d %d\n", d, e, f);
    read_all("/merged");
    churn("/merged");
    printf("STEP files %d\n", umount("/merged") + umount("/sq"));
    ioctl(l, LOOP_CLR_FD, 0); close(l); close(img); close(ctl);
    saves_test();
    printf("STEP unmounts %d %d %d\n", umount("/fat"), umount("/exfat"), umount("/ext"));
}

static void any(struct snd_pcm_hw_params *p)
{
    memset(p, 0, sizeof *p);
    for (int i = 0; i <= SNDRV_PCM_HW_PARAM_LAST_MASK - SNDRV_PCM_HW_PARAM_FIRST_MASK; i++)
        memset(p->masks[i].bits, 0xff, sizeof p->masks[i].bits);
    for (int i = 0; i <= SNDRV_PCM_HW_PARAM_LAST_INTERVAL - SNDRV_PCM_HW_PARAM_FIRST_INTERVAL; i++)
        p->intervals[i].max = ~0U;
    p->rmask = ~0U;
}

static void set(struct snd_pcm_hw_params *p, int which, unsigned v)
{
    struct snd_interval *i = &p->intervals[which - SNDRV_PCM_HW_PARAM_FIRST_INTERVAL];
    i->min = i->max = v; i->integer = 1;
}

static void sound_test(void)
{
    static const unsigned rates[] = { 48000, 44100, 32768, 48000 };
    int ok = 0;
    for (int k = 0; k < 4; k++) {
        int fd = open("/dev/snd/pcmC0D0p", O_RDWR | O_NONBLOCK);
        struct snd_pcm_hw_params p;
        any(&p);
        set(&p, SNDRV_PCM_HW_PARAM_RATE, rates[k]);
        set(&p, SNDRV_PCM_HW_PARAM_CHANNELS, 2);
        if (fd >= 0 && !ioctl(fd, SNDRV_PCM_IOCTL_HW_PARAMS, &p) && !ioctl(fd, SNDRV_PCM_IOCTL_PREPARE)) ok++;
        if (fd >= 0) close(fd);
    }
    printf("STEP sound %d of 4\n", ok);
}

int main(void)
{
    static char log[4 << 20];
    mkdir("/sys", 0755); mkdir("/dev", 0755); mkdir("/proc", 0755);
    mount("sysfs", "/sys", "sysfs", 0, 0);
    mount("proc", "/proc", "proc", 0, 0);
    mount("devtmpfs", "/dev", "devtmpfs", 0, 0);
    int tty = open("/dev/ttyS0", O_RDWR);
    dup2(tty, 1); dup2(tty, 2);
    setvbuf(stdout, 0, _IONBF, 0);
    for (int i = 0; i < 3000 && access("/dev/mmcblk0", F_OK); i++) usleep(10000);
    /* This writes to the card's partitions. Only the emulator's card. */
    char name[16] = "";
    int id = open("/sys/block/mmcblk0/device/name", O_RDONLY);
    if (read(id, name, sizeof name - 1) < 0 || strncmp(name, "QEMU!", 5)) {
        printf("not the emulated card, stopping\n");
        pause();
    }
    close(id);

    { char cmd[2048] = ""; int c = open("/proc/cmdline", O_RDONLY); if (read(c, cmd, sizeof cmd - 1) < 0) {} close(c);
      if (strstr(cmd, "bird_plant=1")) { put("/proc/bird_plant", strstr(cmd, "bird_plant=1 lock") ? "lock" : "go"); printf("STEP planted\n"); } }

    memory_test();
    events_test();
    files_test();
    sound_test();
    char *buf = malloc(1 << 20);
    int fd = open("/dev/mmcblk0", O_RDWR);
    long long total = 0;
    for (int i = 0; fd >= 0 && i < 16; i++) { ssize_t r = read(fd, buf, 1 << 20); if (r > 0) total += r; }
    if (fd >= 0) { fsync(fd); close(fd); }
    printf("STEP card %lld\n", total);

    fd = open("/dev/fb0", O_WRONLY);
    if (fd >= 0) { memset(buf, 0x55, 1 << 20); for (int i = 0; i < 2; i++) if (write(fd, buf, 1 << 20) < 0) break; close(fd); }
    put("/sys/class/graphics/fb0/blank", "4"); usleep(400000);
    put("/sys/class/graphics/fb0/blank", "0"); usleep(400000);
    printf("STEP screen %d\n", fd >= 0);
    printf("STEP light steps=%d\n", light_test());

    printf("STEP input keys=%d\n", press(1500, 0));
    for (int i = 0; i < 20; i++) press(30, 0);   /* open and close under presses */
    put("/sys/devices/platform/rocknix-singleadc-joypad/rumble_enable", "1");
    printf("STEP rumble keys=%d\n", press(600, 1));
    put("/sys/devices/platform/rocknix-singleadc-joypad/rumble_enable", "0");

    walk("/sys/firmware/devicetree/base", 6);
    walk("/sys/devices", 6);
    walk("/sys/class/power_supply", 2);
    walk("/sys/class/thermal", 2);
    walk("/sys/class/backlight", 2);
    walk("/sys/devices/system/cpu/cpufreq", 2);
    walk("/sys/class/rtc", 2);
    walk("/sys/class/regulator", 2);
    put("/sys/devices/system/cpu/cpufreq/policy0/scaling_governor", "powersave");
    put("/sys/devices/system/cpu/cpufreq/policy0/scaling_governor", "performance");
    printf("STEP sysfs files=%d\n", files);

    pid_t child = fork();
    if (!child) { press(1500, 0); _exit(0); }
    usleep(100000);
    rebind("rocknix-singleadc-joypad");      /* unbind while a program holds the pad */
    waitpid(child, 0, 0);
    printf("STEP rebind keys=%d\n", press(600, 0));

    int n = klogctl(3, log, sizeof log);
    printf("STEP done\nLOG-BEGIN\n");
    if (write(1, log, n > 0 ? n : 0) < 0) {}
    printf("\nEND\n");
    sleep(1);
    sync();
    reboot(RB_POWER_OFF);
    pause();
}
