/* SPDX-License-Identifier: GPL-2.0-or-later
 * Starts the browser in a jail of its own, and Wi-Fi beside it.
 *
 * Every birdOS app runs as root (docs/APPS.md). A browser runs other people's programs, so this
 * one doesn't: before any page loads it is an ordinary user in a private tree that has the
 * system read-only, the GPU, the network, its own settings and Downloads. No games, no saves, no
 * Wi-Fi passwords, no other app's sign-ins, no buttons or screen device, and no way back to root.
 *
 *   starter [ADDRESS]          from the menu, under bird-kiosk
 *
 * What it opens for the browser before the door closes: the kiosk's socket and the buttons. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <limits.h>
#include <linux/audit.h>
#include <linux/filter.h>
#include <linux/input.h>
#include <linux/seccomp.h>
#include <poll.h>
#include <sched.h>
#include <signal.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/sysmacros.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <unistd.h>

#define USER 990            /* nobody else in birdOS uses it */
#define AGAIN 10            /* the browser asks for a fresh start: other settings */
#define ROOM "/run/bird/browser"

static const char *home, *app, *media;
static char downloads[PATH_MAX], opened[4096];

static _Noreturn void die(const char *what)
{
    fprintf(stderr, "browser: %s: %s\n", what, strerror(errno));
    exit(1);
}

static void at(char *out, const char *path)
{
    if (snprintf(out, PATH_MAX, ROOM "%s", path) >= PATH_MAX)
        die("path");
}

static void folder(const char *path)
{
    char full[PATH_MAX];
    at(full, path);
    for (char *slash = full + 1; (slash = strchr(slash, '/')); slash++) {
        *slash = 0;
        mkdir(full, 0755);
        *slash = '/';
    }
    if (mkdir(full, 0755) && errno != EEXIST)
        die(path);
}

/* The same place inside, closed for writing, programs with other rights and devices. */
static bool show(const char *from, const char *to, unsigned long more)
{
    struct stat st;
    char full[PATH_MAX];
    if (stat(from, &st))
        return false;
    if (S_ISDIR(st.st_mode))
        folder(to);
    else {
        char parent[PATH_MAX];
        snprintf(parent, sizeof parent, "%s", to);
        *strrchr(parent, '/') = 0;
        folder(parent);
        at(full, to);
        close(open(full, O_CREAT | O_WRONLY | O_CLOEXEC, 0644));
    }
    at(full, to);
    if (mount(from, full, NULL, MS_BIND | MS_REC, NULL) ||
        mount(NULL, full, NULL, MS_REMOUNT | MS_BIND | MS_NOSUID | MS_NODEV | more, NULL))
        die(from);
    return true;
}

/* A usr-merged system has links here, an older one folders. */
static void show_or_link(const char *path)
{
    char target[PATH_MAX], full[PATH_MAX];
    ssize_t n = readlink(path, target, sizeof target - 1);
    if (n > 0) {
        target[n] = 0;
        at(full, path);
        if (symlink(target, full) && errno != EEXIST)
            die(path);
    } else
        show(path, path, MS_RDONLY);
}

/* Downloads is on exFAT, where every file is root's. The kernel shows this one folder as if it
 * were the browser's (Linux 7.0 has that for exFAT), so nothing has to copy or watch. */
static void show_as_user(const char *from, const char *to)
{
    char full[PATH_MAX];
    int gate[2], done[2];
    if (pipe2(gate, O_CLOEXEC) || pipe2(done, O_CLOEXEC))
        die("pipe");
    pid_t child = fork();
    if (!child) {
        char c = unshare(CLONE_NEWUSER) ? 'n' : 'y';
        close(gate[1]);
        if (write(done[1], &c, 1) != 1 || read(gate[0], &c, 1) < 0)
            _exit(1);
        _exit(0);
    }
    char c = 'n', name[64];
    if (child < 0 || read(done[0], &c, 1) != 1 || c != 'y')
        die("user namespace");
    char map[64];
    int length = snprintf(map, sizeof map, "0 %d 1", USER);
    for (int i = 0; i < 2; i++) {
        snprintf(name, sizeof name, "/proc/%d/%s", child, i ? "gid_map" : "uid_map");
        int fd = open(name, O_WRONLY | O_CLOEXEC);
        if (fd < 0 || write(fd, map, (size_t)length) != length)
            die(name);
        close(fd);
    }
    snprintf(name, sizeof name, "/proc/%d/ns/user", child);
    int space = open(name, O_RDONLY | O_CLOEXEC);
    int tree = (int)syscall(SYS_open_tree, AT_FDCWD, from, 1 /* CLONE */ | O_CLOEXEC);
    struct { unsigned long long set, clear, propagation, userns; } attr = {
        .set = 0x100000 /* IDMAP */ | 0x2 | 0x4 | 0x8 /* no setuid, devices, programs */,
        .userns = (unsigned long long)space };
    folder(to);
    at(full, to);
    if (space < 0 || tree < 0 || syscall(SYS_mount_setattr, tree, "", AT_EMPTY_PATH, &attr, sizeof attr) ||
        syscall(SYS_move_mount, tree, "", AT_FDCWD, full, 4 /* from the descriptor */))
        die(from);
    close(tree);
    close(space);
    close(gate[1]);
    waitpid(child, NULL, 0);
    close(gate[0]), close(done[0]), close(done[1]);
}

static void device(const char *path, mode_t mode)
{
    struct stat st;
    char full[PATH_MAX];
    if (stat(path, &st))
        return;
    at(full, path);
    char *slash = strrchr(full, '/');
    *slash = 0;
    mkdir(full, 0755);
    *slash = '/';
    if (mknod(full, S_IFCHR | mode, st.st_rdev) || chmod(full, mode))
        die(path);
}

/* Written again once Wi-Fi is up: the name servers are only known then. */
static int resolver;
static void name_servers(void)
{
    char text[4096];
    int from = open("/etc/resolv.conf", O_RDONLY | O_CLOEXEC);
    ssize_t n = from < 0 ? 0 : read(from, text, sizeof text);
    if (from >= 0)
        close(from);
    if (n > 0 && (ftruncate(resolver, 0) || pwrite(resolver, text, (size_t)n, 0) != n))
        fprintf(stderr, "browser: could not pass on the name servers\n");
}

static void build_room(void)
{
    char full[PATH_MAX];
    mkdir("/run/bird", 0755);
    mkdir(ROOM, 0755);
    /* Our own view of the mounts: nothing here shows outside, and it goes with us. */
    if (unshare(CLONE_NEWNS) || mount(NULL, "/", NULL, MS_REC | MS_PRIVATE, NULL) ||
        mount("browser", ROOM, "tmpfs", MS_NOSUID, "mode=0755,size=64m"))
        die("private mounts");
    show("/usr", "/usr", MS_RDONLY);
    show_or_link("/lib"), show_or_link("/lib64"), show_or_link("/bin");
    static const char *const etc[] = { "/etc/ld.so.cache", "/etc/ssl", "/etc/pki", "/etc/ca-certificates",
        "/etc/localtime", "/etc/drirc" };
    for (size_t i = 0; i < sizeof etc / sizeof *etc; i++)
        show(etc[i], etc[i], MS_RDONLY);
    show("/sys", "/sys", MS_RDONLY);    /* Mesa asks it which GPU there is */
    show(app, "/app", MS_RDONLY);

    static const char *const files[][2] = {
        { "/etc/passwd", "browser:x:990:990::/home:/bin/false\n" }, { "/etc/group", "browser:x:990:\n" },
        { "/etc/hosts", "127.0.0.1 localhost\n::1 localhost\n" }, { "/etc/nsswitch.conf", "hosts: files dns\n" },
        { "/etc/machine-id", "00000000000000000000000000000001\n" }, { "/etc/resolv.conf", "" } };
    folder("/etc");
    for (size_t i = 0; i < sizeof files / sizeof *files; i++) {
        at(full, files[i][0]);
        int fd = open(full, O_CREAT | O_RDWR | O_CLOEXEC, 0644);
        size_t n = strlen(files[i][1]);
        if (fd < 0 || write(fd, files[i][1], n) != (ssize_t)n)
            die(files[i][0]);
        if (n)
            close(fd);
        else
            resolver = fd;
    }
    name_servers();

    folder("/dev/dri");
    device("/dev/null", 0666), device("/dev/zero", 0666), device("/dev/full", 0666);
    device("/dev/random", 0444), device("/dev/urandom", 0444);
    device("/dev/dri/renderD128", 0666);
    folder("/dev/shm"), folder("/tmp"), folder("/run"), folder("/proc");
    static const char *const open_to_all[] = { "/dev/shm", "/tmp", "/run" };
    for (int i = 0; i < 3; i++) {
        at(full, open_to_all[i]);
        chmod(full, 01777);
    }

    /* Its settings and, only if wanted, its sign-ins. */
    char mine[PATH_MAX];
    snprintf(mine, sizeof mine, "%s/web", home);
    mkdir(mine, 0700);
    if (chown(mine, USER, USER))
        die(mine);
    show(mine, "/home", MS_NOEXEC);
    mkdir(downloads, 0755);
    show_as_user(downloads, "/downloads");
}

static void enter_room(void)
{
    if (chdir(ROOM) || syscall(SYS_pivot_root, ".", ".") || umount2(".", MNT_DETACH) || chdir("/"))
        die("enter");
    if (mount("proc", "/proc", "proc", MS_NOSUID | MS_NODEV | MS_NOEXEC, "hidepid=2"))
        die("/proc");
}

/* Calls no web page needs and that kernel holes are often found behind. They answer "not
 * allowed". This is a second wall behind the user change, not a sandbox by itself. */
static void close_calls(void)
{
    static const int no[] = { SYS_ptrace, SYS_process_vm_readv, SYS_process_vm_writev, SYS_bpf, SYS_perf_event_open,
        SYS_keyctl, SYS_add_key, SYS_request_key, SYS_mount, SYS_umount2, SYS_pivot_root, SYS_move_mount,
        SYS_open_tree, SYS_fsopen, SYS_fsmount, SYS_mount_setattr, SYS_unshare, SYS_setns, SYS_userfaultfd,
        SYS_io_uring_setup, SYS_kexec_load, SYS_init_module, SYS_finit_module, SYS_swapon, SYS_reboot,
        SYS_open_by_handle_at, SYS_name_to_handle_at, SYS_acct, SYS_quotactl };
    enum { COUNT = sizeof no / sizeof *no };
#ifdef __aarch64__
    const unsigned arch = AUDIT_ARCH_AARCH64;
#else
    const unsigned arch = AUDIT_ARCH_X86_64;
#endif
    struct sock_filter code[COUNT + 6] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, arch)),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, arch, 1, 0),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)) };
    for (int i = 0; i < COUNT; i++)
        code[4 + i] = (struct sock_filter)BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, (unsigned)no[i], (unsigned char)(COUNT - i), 0);
    code[4 + COUNT] = (struct sock_filter)BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW);
    code[5 + COUNT] = (struct sock_filter)BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ERRNO | EPERM);
    struct sock_fprog program = { COUNT + 6, code };
    if (prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &program))
        die("seccomp");
}

static int kiosk(void)
{
    struct sockaddr_un to = { .sun_family = AF_UNIX };
    const char *folder_ = getenv("XDG_RUNTIME_DIR"), *name = getenv("WAYLAND_DISPLAY");
    if (!name)
        name = "wayland-1";
    if (*name == '/')
        snprintf(to.sun_path, sizeof to.sun_path, "%s", name);
    else
        snprintf(to.sun_path, sizeof to.sun_path, "%s/%s", folder_ ? folder_ : "/run", name);
    int fd = socket(AF_UNIX, SOCK_STREAM, 0);
    if (fd < 0 || connect(fd, (struct sockaddr *)&to, sizeof to))
        die("no screen");
    return fd;
}

/* The pad: whatever has both an A button and a left stick. */
static int pad(void)
{
    const char *named = getenv("BIRD_BROWSER_PAD");
    if (named)
        return open(named, O_RDONLY | O_NONBLOCK);
    for (int i = 0; i < 16; i++) {
        char path[32];
        unsigned char keys[KEY_MAX / 8 + 1] = {0}, axes[ABS_MAX / 8 + 1] = {0};
        snprintf(path, sizeof path, "/dev/input/event%d", i);
        int fd = open(path, O_RDONLY | O_NONBLOCK);
        if (fd < 0)
            continue;
        if (ioctl(fd, EVIOCGBIT(EV_KEY, sizeof keys), keys) >= 0 && keys[BTN_EAST / 8] & 1 << BTN_EAST % 8 &&
            ioctl(fd, EVIOCGBIT(EV_ABS, sizeof axes), axes) >= 0 && axes[ABS_X / 8] & 1 << ABS_X % 8)
            return fd;
        close(fd);
    }
    return -1;
}

static void number(const char *name, int value)
{
    char text[16];
    snprintf(text, sizeof text, "%d", value);
    setenv(name, text, 1);
}

static pid_t browser(int state, int address, const sigset_t *signals)
{
    int screen = kiosk(), buttons = pad();
    int awake = open("/run/bird/stay-awake", O_CREAT | O_RDWR, 0644);   /* docs/APPS.md, for downloads */
    if (buttons < 0)
        die("no buttons");
    /* A process number space of its own: when the browser goes, the kernel ends every process it
     * started, and until then it sees no others. */
    int flags = CLONE_NEWNS | CLONE_NEWPID | CLONE_NEWIPC | CLONE_NEWUTS | SIGCHLD;
    pid_t child = (pid_t)syscall(SYS_clone, flags, NULL, NULL, NULL, NULL);
    if (child < 0)
        die("clone");
    if (child) {
        close(screen), close(buttons), close(awake);
        return child;
    }
    prctl(PR_SET_PDEATHSIG, SIGKILL);
    signal(SIGTERM, SIG_DFL), signal(SIGINT, SIG_DFL);
    sigprocmask(SIG_SETMASK, signals, NULL);
    enter_room();
    int low = open("/proc/self/oom_score_adj", O_WRONLY | O_CLOEXEC);
    if (low >= 0) {     /* if memory runs out, it is the browser that goes */
        if (write(low, "600", 3) != 3)
            errno = 0;
        close(low);
    }
    setrlimit(RLIMIT_CORE, &(struct rlimit){0, 0});
    for (int cap = 0; cap < 64; cap++)
        prctl(PR_CAPBSET_DROP, cap, 0, 0, 0);
    if (setgroups(0, NULL) || setresgid(USER, USER, USER) || setresuid(USER, USER, USER) ||
        prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0))
        die("change user");
    close_calls();
    static const char *const keep[] = { "LIBGL_ALWAYS_SOFTWARE", "BROWSER_TEST", "SSL_CERT_FILE", "LANG", "TZ" };
    char *kept[sizeof keep / sizeof *keep];
    for (size_t i = 0; i < sizeof keep / sizeof *keep; i++)
        kept[i] = getenv(keep[i]) ? strdup(getenv(keep[i])) : NULL;
    clearenv();
    for (size_t i = 0; i < sizeof keep / sizeof *keep; i++)
        if (kept[i])
            setenv(keep[i], kept[i], 1);
    setenv("HOME", "/home", 1);
    setenv("XDG_RUNTIME_DIR", "/run", 1);
    setenv("LD_LIBRARY_PATH", "/app/lib", 1);
    setenv("FONTCONFIG_FILE", "/app/share/fonts.conf", 1);
    setenv("GIO_MODULE_DIR", "/app/lib/gio", 1);
    setenv("GIO_USE_VFS", "local", 1);
    setenv("GSETTINGS_BACKEND", "memory", 1);
    number("WAYLAND_SOCKET", screen);
    number("BROWSER_PAD", buttons);
    number("BROWSER_NET", state);
    number("BROWSER_NEXT", address);
    number("BROWSER_AWAKE", awake);
    execl("/app/bin/bird-browse", "bird-browse", *opened ? opened : NULL, NULL);
    die("bird-browse");
}

static volatile sig_atomic_t ending;
static void end(int sig) { (void)sig; ending = 1; }

int main(int argc, char **argv)
{
    int wifi_out[2], wifi_in[2], state[2], next[2];
    if (argc > 1)
        snprintf(opened, sizeof opened, "%s", argv[1]);
    home = getenv("BIRD_HOME"), app = getenv("BIRD_APP"), media = getenv("BIRD_MEDIA");
    if (!home || !app || !media)
        errno = EINVAL, die("not started as an app");
    /* The top of the games drive, where a computer and the file browser see it too. */
    snprintf(downloads, sizeof downloads, "%s/../Downloads", media);

    /* Wi-Fi joins while the browser loads. Its input stays open as long as we live. */
    if (pipe2(wifi_out, O_CLOEXEC) || pipe2(wifi_in, O_CLOEXEC) || pipe2(next, O_CLOEXEC) ||
        socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, state))
        die("pipe");
    pid_t wifi = fork();
    if (!wifi) {
        dup2(wifi_in[0], 0), dup2(wifi_out[1], 1);
        execlp("bird-phone", "bird-phone", "online", NULL);
        _exit(69);
    }
    close(wifi_in[0]), close(wifi_out[1]);

    /* The two signals only get in while we wait, so none is missed between looking and waiting. */
    struct sigaction action = { .sa_handler = end };
    sigset_t closed, before;
    sigemptyset(&closed), sigaddset(&closed, SIGTERM), sigaddset(&closed, SIGINT);
    sigprocmask(SIG_BLOCK, &closed, &before);
    sigaction(SIGTERM, &action, NULL), sigaction(SIGINT, &action, NULL);
    signal(SIGPIPE, SIG_IGN);
    build_room();

    char said[256] = "";        /* the last word about Wi-Fi, for a browser that starts again */
    int listen = wifi_out[0];
    for (;;) {
        fcntl(state[1], F_SETFD, 0), fcntl(next[1], F_SETFD, 0);
        pid_t child = browser(state[1], next[1], &before);
        int status = 0;
        struct pollfd wait[2] = { { (int)syscall(SYS_pidfd_open, child, 0), POLLIN, 0 }, { listen, POLLIN, 0 } };
        if (wait[0].fd < 0)
            die("pidfd");
        if (*said && send(state[0], said, strlen(said), MSG_NOSIGNAL) < 0)
            errno = 0;
        while (!ending) {
            if (ppoll(wait, 2, NULL, &before) < 0)
                continue;
            if (wait[0].revents)
                break;
            if (wait[1].revents) {
                ssize_t n = read(listen, said, sizeof said - 1);
                if (n > 0) {
                    said[n] = 0;
                    name_servers();
                } else {        /* it ended: say why, in its own number */
                    int code = 0;
                    waitpid(wifi, &code, 0);
                    snprintf(said, sizeof said, "failed %d\n", WIFEXITED(code) ? WEXITSTATUS(code) : 1);
                    wait[1].fd = listen = -1;
                }
                if (send(state[0], said, strlen(said), MSG_NOSIGNAL | MSG_DONTWAIT) < 0)
                    errno = 0;
            }
        }
        if (ending) {       /* the exit chord: ask, then make sure. birdOS gives us 4 s */
            kill(child, SIGTERM);
            poll(wait, 1, 2000);
            kill(child, SIGKILL);
            return 0;
        }
        close(wait[0].fd);
        waitpid(child, &status, 0);
        if (!WIFEXITED(status) || WEXITSTATUS(status) != AGAIN)
            return WIFEXITED(status) ? WEXITSTATUS(status) : 1;
        fcntl(next[0], F_SETFL, O_NONBLOCK);
        ssize_t n = read(next[0], opened, sizeof opened - 1);
        opened[n > 0 ? n : 0] = 0;
    }
}
