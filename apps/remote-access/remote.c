/* The screen behind Settings > Network > SSH, and the program that keeps SSH
 * running while it is switched on (docs/REMOTE_ACCESS.md).
 *
 *   remote         the screen: on, off, new password
 *   remote keep    the system's sshd on the Wi-Fi address. The app's "on wifi"
 *                  hook runs it for as long as Wi-Fi is on
 *
 * Off until a person turns it on. The server gives root a password that only
 * its own sshd and the sessions under it can see: a private copy of
 * /etc/shadow, mounted in a mount namespace of its own. The card's file and the
 * rest of the system never change, and the password is gone with the last of
 * those processes. It doesn't listen on Wi-Fi without a password, nor while the
 * handheld is locked. Nothing wakes it while nothing happens.
 */
#define _GNU_SOURCE
#include <crypt.h>
#include <dirent.h>
#include <errno.h>
#include <sched.h>
#include <signal.h>
#include <stdlib.h>
#include <linux/netlink.h>
#include <linux/rtnetlink.h>
#include <sys/inotify.h>
#include <sys/mount.h>
#include <sys/prctl.h>
#include <sys/random.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include "bird-kit.h"
#include "bird-wifi-link.h"

#ifndef REMOTE_SSHD
#define REMOTE_SSHD "/usr/sbin/sshd"
#endif
#ifndef REMOTE_KEYGEN
#define REMOTE_KEYGEN "/usr/bin/ssh-keygen"
#endif
#ifndef REMOTE_SHADOW
#define REMOTE_SHADOW "/etc/shadow"
#endif
#ifndef REMOTE_RUN
#define REMOTE_RUN "/run/bird/remote-access"
#endif
#ifndef REMOTE_SCOPE
#define REMOTE_SCOPE "/usr/bin/bird-scope"
#endif
/* The word "kids" or "kiosk" stands in it while the handheld is locked. */
#ifndef REMOTE_LOCK
#define REMOTE_LOCK "/storage/bird-data/Bird/state/lock"
#endif
#ifndef REMOTE_PORT
#define REMOTE_PORT 22
#endif

#define TITLE "SSH"
#define APP "remote-access"

static volatile sig_atomic_t stop;
static int woken[2] = {-1, -1};

static void on_signal(int sig)
{
    int saved = errno;
    if (sig != SIGCHLD)
        stop = 1;
    if (write(woken[1], "", 1) < 0) {
        /* Full: it is waking anyway. */
    }
    errno = saved;
}

static bool locked(void)
{
    return !access(REMOTE_LOCK, F_OK) || errno != ENOENT;
}

/* ---- What is kept: the switch and the password, in the app's own folder ---- */

static const char *home_file(char *path, size_t room, const char *name)
{
    const char *home = getenv("BIRD_HOME");
    snprintf(path, room, "%s/%s", home ? home : ".", name);
    return path;
}

static bool switched_on(void)
{
    char path[512];
    return !access(home_file(path, sizeof(path), "on"), F_OK);
}

/* Whole or not there, also after a power cut. */
static bool keep_file(const char *name, const char *text)
{
    char path[512], made[520];
    home_file(path, sizeof(path), name);
    snprintf(made, sizeof(made), "%s.new", path);
    int fd = open(made, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
    bool good = fd >= 0 && write(fd, text, strlen(text)) == (ssize_t)strlen(text) && !fsync(fd);
    if (fd >= 0 && close(fd))
        good = false;
    good = good && !rename(made, path);
    if (good)
        sync();
    return good;
}

static bool read_password(char out[10])
{
    char path[512];
    int fd = open(home_file(path, sizeof(path), "password"), O_RDONLY | O_CLOEXEC);
    ssize_t n = fd < 0 ? -1 : read(fd, out, 9);
    if (fd >= 0)
        close(fd);
    out[n == 9 ? 9 : 0] = 0;
    return n == 9;
}

/* Eight letters and digits without look-alikes, shown as abcd-efgh: 40 bits.
 * There are 32 of them, so a random byte picks each one evenly. */
static bool new_password(char out[10])
{
    static const char letters[33] = "abcdefghijkmnpqrstuvwxyz23456789";
    unsigned char random[8];
    if (getrandom(random, sizeof(random), 0) != (ssize_t)sizeof(random))
        return false;
    for (int i = 0, at = 0; i < 8; i++) {
        if (i == 4)
            out[at++] = '-';
        out[at++] = letters[random[i] & 31];
    }
    out[9] = 0;
    return true;
}

static int run_quiet(const char *const argv[], char *out, size_t room)
{
    int ends[2], status = -1;
    if (pipe2(ends, O_CLOEXEC))
        return -1;
    pid_t pid = fork();
    if (!pid) {
        int null = open("/dev/null", O_RDWR);
        dup2(null, 0);
        dup2(out ? ends[1] : null, 1);
        dup2(null, 2);
        execv(argv[0], (char *const *)argv);
        _exit(127);
    }
    close(ends[1]);
    size_t size = 0;
    ssize_t n;
    while (out && size + 1 < room && ((n = read(ends[0], out + size, room - 1 - size)) > 0 || (n < 0 && errno == EINTR)))
        size += n > 0 ? (size_t)n : 0;
    if (out)
        out[size] = 0;
    close(ends[0]);
    while (pid > 0 && waitpid(pid, &status, 0) < 0 && errno == EINTR)
        ;
    return pid > 0 && WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

/* The card's own key, made at the first use and kept, so that a computer knows
 * this handheld again. A torn one is made anew. */
static bool host_key(const char *home, char *path, size_t room, char fingerprint[64])
{
    char made[520], made_pub[528], pub[520], said[256], kind[64];
    snprintf(path, room, "%s/host_ed25519", home);
    snprintf(pub, sizeof(pub), "%s.pub", path);
    snprintf(made, sizeof(made), "%s.new", path);
    snprintf(made_pub, sizeof(made_pub), "%s.pub", made);
    const char *const check[] = {REMOTE_KEYGEN, "-y", "-P", "", "-f", path, NULL};
    if (run_quiet(check, said, sizeof(said))) {
        const char *const make[] = {REMOTE_KEYGEN, "-q", "-t", "ed25519", "-N", "", "-C", "birdOS", "-f", made, NULL};
        unlink(made);
        unlink(made_pub);
        if (run_quiet(make, NULL, 0))
            return false;
        int fd = open(made, O_RDONLY | O_CLOEXEC);
        bool synced = fd >= 0 && !fsync(fd);
        if (fd >= 0)
            close(fd);
        /* The private half last: its name says that both are whole. */
        if (!synced || rename(made_pub, pub) || rename(made, path))
            return false;
        sync();
    }
    const char *const print[] = {REMOTE_KEYGEN, "-l", "-f", path, NULL};
    return !run_quiet(print, said, sizeof(said)) && sscanf(said, "%63s %63s", kind, fingerprint) == 2;
}

/* A mount namespace of our own, in which root has this password. */
static bool private_password(const char *password)
{
    unsigned char random[12];
    char salt[32] = "$6$", text[16384], copy[] = REMOTE_RUN "/shadow";
    static const char alphabet[] = "./0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz";
    if (getrandom(random, sizeof(random), 0) != (ssize_t)sizeof(random))
        return false;
    for (int i = 0; i < 12; i++)
        salt[3 + i] = alphabet[random[i] & 63];
    const char *hash = crypt(password, salt);
    if (!hash || strncmp(hash, "$6$", 3))
        return false;
    FILE *in = fopen(REMOTE_SHADOW, "re");
    if (!in)
        return false;
    if (mkdir(REMOTE_RUN, 0700) && errno != EEXIST) {
        fclose(in);
        return false;
    }
    unlink(copy);
    int out = open(copy, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    bool good = out >= 0 && dprintf(out, "root:%s:::::::\n", hash) > 0;
    while (good && fgets(text, sizeof(text), in))
        if (strncmp(text, "root:", 5))
            good = write(out, text, strlen(text)) == (ssize_t)strlen(text);
    fclose(in);
    if (out >= 0 && close(out))
        good = false;
    /* Slave, not private: a drive or an app mounted later still shows up. */
    good = good && !unshare(CLONE_NEWNS) && !mount(NULL, "/", NULL, MS_REC | MS_SLAVE, NULL) &&
           !mount(copy, REMOTE_SHADOW, NULL, MS_BIND, NULL);
    unlink(copy); /* the mount keeps the file, and nothing else can reach it */
    return good;
}

static pid_t start_sshd(const char *address, const char *key, int *log)
{
    int ends[2];
    char listen[80], host[560], port[16];
    if (pipe2(ends, O_CLOEXEC))
        return -1;
    snprintf(listen, sizeof(listen), "ListenAddress=%s", address);
    snprintf(host, sizeof(host), "HostKey=%s", key);
    snprintf(port, sizeof(port), "Port=%d", REMOTE_PORT);
    const char *const argv[] = {
        REMOTE_SSHD, "-D", "-e", "-f", "/dev/null",
        "-o", listen, "-o", port, "-o", host,
        /* The password on the screen, for root, and no other way in. */
        "-o", "AllowUsers=root", "-o", "PermitRootLogin=yes",
        "-o", "PasswordAuthentication=yes", "-o", "PubkeyAuthentication=no",
        "-o", "KbdInteractiveAuthentication=no", "-o", "PermitEmptyPasswords=no",
        "-o", "MaxAuthTries=3", "-o", "MaxStartups=3", "-o", "LoginGraceTime=30",
        /* A shell and files. Never a tunnel into the home network. */
        "-o", "DisableForwarding=yes",
        "-o", "ClientAliveInterval=30", "-o", "ClientAliveCountMax=4",
        "-o", "PidFile=none", "-o", "Subsystem=sftp internal-sftp", NULL};
    pid_t pid = fork();
    if (!pid) {
        prctl(PR_SET_PDEATHSIG, SIGKILL);
        int null = open("/dev/null", O_RDWR);
        dup2(null, 0);
        dup2(null, 1);
        dup2(ends[1], 2);
        execv(argv[0], (char *const *)argv);
        _exit(127);
    }
    close(ends[1]);
    if (pid < 0)
        close(ends[0]);
    else {
        *log = ends[0];
        fcntl(*log, F_SETFL, O_NONBLOCK);
    }
    return pid;
}

/* Signals every child. A session is its own process group and may have left
 * ours, but with its parent gone it becomes our child, so round by round all
 * of them are reached. */
static void signal_children(int sig)
{
    DIR *proc = opendir("/proc");
    if (!proc)
        return;
    for (struct dirent *entry; (entry = readdir(proc));) {
        char path[300], text[512], state;
        int pid = atoi(entry->d_name), parent;
        if (pid <= 1)
            continue;
        snprintf(path, sizeof(path), "/proc/%d/stat", pid);
        int fd = open(path, O_RDONLY | O_CLOEXEC);
        ssize_t n = fd < 0 ? -1 : read(fd, text, sizeof(text) - 1);
        if (fd >= 0)
            close(fd);
        if (n <= 0)
            continue;
        text[n] = 0;
        const char *after = strrchr(text, ')');
        if (after && sscanf(after + 1, " %c %d", &state, &parent) == 2 && parent == getpid())
            kill(pid, sig);
    }
    closedir(proc);
}

static void end_everything(void)
{
    signal_children(SIGTERM);
    for (int round = 0; round < 500; round++) {
        pid_t pid;
        while ((pid = waitpid(-1, NULL, WNOHANG)) > 0)
            ;
        if (pid < 0 && errno == ECHILD)
            return;
        if (round >= 25)
            signal_children(SIGKILL);
        usleep(20000);
    }
}

/* ---- The keeper ---- */

/* sshd's own log. Only a line's start is trusted: a name that a stranger typed
 * comes later in it. Who has been here may have added games, so the lists are
 * read again before a later menu. */
static void log_line(const char *line)
{
    const char *changed = getenv("BIRD_CHANGED");
    if (changed && (!strncmp(line, "Accepted password for root from ", 32) ||
                    !strncmp(line, "Disconnected from user root ", 28)))
        close(open(changed, O_WRONLY | O_CREAT | O_CLOEXEC, 0644));
}

static void drain(int fd)
{
    char ignored[4096];
    while (read(fd, ignored, sizeof(ignored)) > 0)
        ;
}

static int keep(void)
{
    char password[10], key[512], fingerprint[64], line[1024], address[INET_ADDRSTRLEN], listening[INET_ADDRSTRLEN] = "";
    char folder[sizeof(REMOTE_LOCK)];
    const char *home = getenv("BIRD_HOME");
    struct sigaction action = {.sa_handler = on_signal};
    struct sockaddr_nl link = {.nl_family = AF_NETLINK, .nl_groups = RTMGRP_IPV4_IFADDR};
    int log = -1, result = 0, unsure = 0;
    pid_t sshd = 0;
    size_t size = 0;
    bool look = true;
    umask(077);
    signal(SIGPIPE, SIG_IGN);
    if (!home || pipe2(woken, O_CLOEXEC | O_NONBLOCK))
        return 1;
    sigaction(SIGTERM, &action, NULL);
    sigaction(SIGHUP, &action, NULL);
    sigaction(SIGINT, &action, NULL);
    sigaction(SIGCHLD, &action, NULL);
    /* Watched before the first look, so that nothing slips between. */
    int events = socket(AF_NETLINK, SOCK_RAW | SOCK_CLOEXEC | SOCK_NONBLOCK, NETLINK_ROUTE);
    if (events < 0 || bind(events, (struct sockaddr *)&link, sizeof(link)))
        return 1;
    snprintf(folder, sizeof(folder), "%s", REMOTE_LOCK);
    *strrchr(folder, '/') = 0;
    int watch = inotify_init1(IN_NONBLOCK | IN_CLOEXEC);
    if (watch < 0 || inotify_add_watch(watch, folder, IN_CREATE | IN_CLOSE_WRITE | IN_DELETE | IN_MOVED_TO | IN_MOVED_FROM) < 0)
        return 1; /* without it a lock would go unseen */
    /* Whatever a session starts stays ours to end. */
    if (!switched_on() || !read_password(password) || prctl(PR_SET_CHILD_SUBREAPER, 1) ||
        !host_key(home, key, sizeof(key), fingerprint) || !private_password(password))
        return 1;
    explicit_bzero(password, sizeof(password));
    while (!stop) {
        if (look) {
            look = false;
            bool have = !locked() && wifi_address(address);
            bool secured = have && wifi_locked();
            if (sshd && (!secured || strcmp(address, listening))) {
                end_everything();
                close(log);
                log = -1;
                sshd = 0;
            }
            /* The address can be there a moment before NetworkManager says which network. */
            unsure = have && !secured ? unsure ? unsure - 1 : 10 : 0;
            if (!sshd && secured) {
                sshd = start_sshd(address, key, &log);
                if (sshd < 0) {
                    result = 1;
                    break;
                }
                snprintf(listening, sizeof(listening), "%s", address);
                size = 0;
            }
        }
        struct pollfd set[4] = {{woken[0], POLLIN, 0}, {events, POLLIN, 0}, {watch, POLLIN, 0}, {log, POLLIN, 0}};
        int ready = poll(set, 4, unsure > 1 ? 1000 : -1);
        if (ready < 0)
            continue;
        if (!ready)
            look = true;
        if (set[0].revents)
            drain(woken[0]);
        if (set[1].revents) {
            drain(events);
            look = true;
            unsure = 0;
        }
        if (set[2].revents) {
            drain(watch); /* the folder holds other switches: look, whatever it was */
            look = true;
        }
        while (set[3].revents) {
            char c;
            ssize_t n = read(log, &c, 1);
            if (n < 0 && errno == EINTR)
                continue;
            if (n <= 0) {
                if (!n) { /* sshd and every session are gone: again at the next change */
                    close(log);
                    log = -1;
                    sshd = 0;
                }
                break;
            }
            if (c != '\n') {
                if (c != '\r' && size < sizeof(line) - 1)
                    line[size++] = c;
                continue;
            }
            line[size] = 0;
            size = 0;
            log_line(line);
        }
        /* Sessions whose parent has gone are ours to reap. */
        while (waitpid(-1, NULL, WNOHANG) > 0)
            ;
    }
    end_everything();
    return result;
}

/* ---- The screen ---- */

static struct {
    struct pollfd set[1]; /* the network */
    char address[INET_ADDRSTRLEN], password[10], fingerprint[64];
    bool on, secured;
} show;

static void look_again(void)
{
    show.on = switched_on();
    if (!show.on)
        return;
    if (!wifi_address(show.address))
        show.address[0] = 0;
    show.secured = show.address[0] && wifi_locked();
}

static void network_changed(void *data)
{
    (void)data;
    if (!show.set[0].revents)
        return;
    drain(show.set[0].fd);
    look_again();
    kit_post();
}

/* Starts or ends the keeper, which lives on after this screen. */
static void hook(const char *word, const char *what, const char *app)
{
    const char *const argv[] = {REMOTE_SCOPE, "hook", word, what, app, NULL};
    run_quiet(argv, NULL, 0);
}

static void keeper_start(void)
{
    hook("wifi", APP, NULL);
}

static void keeper_end(void)
{
    hook("stop", "app-" APP, NULL);
}

static bool make_password(void)
{
    char password[10];
    bool good = new_password(password) && keep_file("password", password);
    explicit_bzero(password, sizeof(password));
    return good;
}

static void turn_on(void)
{
    char key[512];
    const char *home = getenv("BIRD_HOME");
    if (!home || (!read_password(show.password) && !make_password()) || !read_password(show.password) ||
        !host_key(home, key, sizeof(key), show.fingerprint) || !keep_file("on", "")) {
        kit_message(TITLE, "SSH couldn't be turned on.");
        return;
    }
    keeper_start();
}

static void turn_off(void)
{
    char path[512];
    unlink(home_file(path, sizeof(path), "on"));
    sync();
    keeper_end();
}

static void new_one(void)
{
    if (!kit_confirm("NEW PASSWORD?", "The old one stops working and anyone connected is disconnected.",
                     "NEW PASSWORD", "BACK"))
        return;
    keeper_end();
    if (!make_password() || !read_password(show.password))
        kit_message(TITLE, "The password couldn't be saved.");
    keeper_start();
}

static void draw(void)
{
    char text[96];
    kit_page(TITLE);
    if (!show.on) {
        kit_text(50, 88, 4, KIT_TEXT, "SSH is off");
        int margin = KIT_NARROW ? 12 : 50;
        kit_text_wrap(margin, 152, KIT_W - 2 * margin, 2, KIT_TEXT, "Turn it on to run commands and copy files from a computer on the same Wi-Fi. It stays on until you turn it off, also while you play.");
        kit_text_wrap(margin, 272, KIT_W - 2 * margin, 2, KIT_QUIET, "Anyone with the password can read, change and delete everything here, saves too.");
        kit_help("A TURN ON   B BACK");
        return;
    }
    kit_text(50, 88, 3, KIT_GOOD, "SSH is on");
    if (show.secured) {
        snprintf(text, sizeof(text), "ssh root@%s", show.address);
        kit_text_cut(50, 128, 620, 3, KIT_ACTIVE, text);
        snprintf(text, sizeof(text), "sftp://root@%s", show.address);
        kit_text_cut(50, 164, 620, 3, KIT_ACTIVE, text);
    } else
        kit_text_wrap(50, 128, 620, 2, KIT_BAD,
                      show.address[0] ? "This Wi-Fi has no password, so computers can't connect over it."
                                      : "Wi-Fi isn't connected. Turn it on in Settings > Network > Wi-Fi.");
    kit_text(50, 216, 2, KIT_QUIET, "Password");
    kit_text(50, 240, 4, KIT_TEXT, show.password);
    kit_text(50, 304, 2, KIT_QUIET, "The first time, your computer should show");
    kit_text_cut(50, 328, 620, 2, KIT_QUIET, show.fingerprint);
    kit_text_wrap(50, 368, 620, 2, KIT_TEXT, "It works whenever Wi-Fi is on, also while you play a game.");
    kit_help("A TURN OFF   X NEW PASSWORD   B BACK");
}

static int screen(void)
{
    struct sockaddr_nl link = {.nl_family = AF_NETLINK, .nl_groups = RTMGRP_IPV4_IFADDR};
    if (!kit_open(0)) {
        fputs("remote: no panel or no buttons\n", stderr);
        return 1;
    }
    signal(SIGPIPE, SIG_IGN);
    umask(077);
    if (locked()) {
        kit_page(TITLE);
        kit_message(TITLE, "Not available while the handheld is locked.");
        kit_close();
        return 0;
    }
    int events = socket(AF_NETLINK, SOCK_RAW | SOCK_CLOEXEC | SOCK_NONBLOCK, NETLINK_ROUTE);
    if (events >= 0 && bind(events, (struct sockaddr *)&link, sizeof(link)))
        close(events), events = -1;
    show.set[0] = (struct pollfd){events, POLLIN, 0};
    kit_watch(show.set, 1, network_changed, NULL);
    look_again();
    if (show.on) {
        char key[512];
        const char *home = getenv("BIRD_HOME");
        if (!read_password(show.password) || !home || !host_key(home, key, sizeof(key), show.fingerprint))
            turn_off(), look_again();
        else
            keeper_start(); /* already running: nothing happens */
    }
    for (;;) {
        draw();
        struct kit_event e = kit_wait(-1);
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            break;
        if (e.type != KIT_PRESS || (e.code != KIT_A && e.code != KIT_X))
            continue;
        if (e.code == KIT_A)
            show.on ? turn_off() : turn_on();
        else if (show.on)
            new_one();
        look_again();
    }
    kit_watch(NULL, 0, NULL, NULL);
    kit_close();
    return 0;
}

int main(int argc, char **argv)
{
    if (argc == 2 && !strcmp(argv[1], "keep"))
        return keep();
    if (argc == 1)
        return screen();
    fputs("Usage: remote | remote keep\n", stderr);
    return 2;
}
