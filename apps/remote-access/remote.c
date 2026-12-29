/* The screen behind Settings > Network > Remote access, and the program that
 * guards the door while it is open (docs/REMOTE_ACCESS.md).
 *
 *   remote                 the screen, which runs the next one
 *   remote serve ADDRESS   the system's sshd, on that address only
 *
 * Nothing listens unless the screen is open. The server gives root a password
 * that only its own sshd and the sessions under it can see: a private copy of
 * /etc/shadow, mounted in a mount namespace of its own. The card's file and the
 * rest of the system never change, and the password is gone with the last of
 * those processes. It ends with the screen: when its input closes, on SIGTERM,
 * after five wrong passwords (exit 5) or after half an hour with nobody
 * connected (exit 6), and takes every session with it.
 *
 * What it says on its output, a line each, tabs between:
 *   ready PASSWORD FINGERPRINT | in | clients COUNT ADDRESS
 */
#define _GNU_SOURCE
#include <crypt.h>
#include <dirent.h>
#include <errno.h>
#include <glob.h>
#include <sched.h>
#include <signal.h>
#include <stdlib.h>
#include <time.h>
#include <sys/inotify.h>
#include <sys/mount.h>
#include <sys/prctl.h>
#include <sys/random.h>
#include <sys/stat.h>
#include "bird-online.h"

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
/* The word "kids" or "kiosk" stands in it while the handheld is locked. */
#ifndef REMOTE_LOCK
#define REMOTE_LOCK "/storage/bird-data/Bird/state/lock"
#endif
#ifndef REMOTE_UNSAVED
#define REMOTE_UNSAVED "/run/bird/unsaved-*"
#endif
#ifndef REMOTE_PORT
#define REMOTE_PORT 22
#endif
#ifndef REMOTE_IDLE
#define REMOTE_IDLE (30 * 60) /* seconds with nobody connected */
#endif

/* Where birdOS keeps what runs now, as the app kit sees it. */
#define RUN_FOLDER (getenv("KIT_RUN") ? getenv("KIT_RUN") : "/run/bird")

#ifndef REMOTE_SERVER
#define REMOTE_SERVER "/proc/self/exe"
#endif

#define TITLE "REMOTE ACCESS"
#define TRIES 5
#define CLIENTS 16
#define EXIT_WRONG 5
#define EXIT_IDLE 6

static volatile sig_atomic_t stop;

static void on_signal(int sig)
{
    (void)sig;
    stop = 1;
}

static bool locked(void)
{
    return !access(REMOTE_LOCK, F_OK) || errno != ENOENT;
}

/* A save on its way out of a game that just closed must land first. */
static bool saving(void)
{
    glob_t found;
    bool any = !glob(REMOTE_UNSAVED, 0, NULL, &found);
    if (any)
        globfree(&found);
    return any;
}

/* ---- The server ---- */

struct client {
    unsigned port;
    char address[46];
};

static struct client clients[CLIENTS];
static int client_count;

static void tell(const char *line)
{
    if (write(STDOUT_FILENO, line, strlen(line)) != (ssize_t)strlen(line))
        stop = 1;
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

static void say_clients(void)
{
    char line[96];
    snprintf(line, sizeof(line), "clients\t%d\t%s\n", client_count,
             client_count ? clients[client_count - 1].address : "-");
    tell(line);
}

/* Drops the clients whose connection is no longer in the kernel's list. That
 * list holds every program's connections, in no useful order, and can be long:
 * so line by line, no further than the last client, and one counts as gone only
 * when the whole list has been read without it. */
static void forget_gone(void)
{
    char line[256];
    bool here[CLIENTS] = {false};
    int missing = client_count, kept = 0;
    FILE *table = fopen("/proc/net/tcp", "re");
    if (!table)
        return;
    while (missing && fgets(line, sizeof(line), table)) {
        unsigned local, remote, state;
        if (sscanf(line, " %*u: %*x:%x %*x:%x %x", &local, &remote, &state) != 3 || local != REMOTE_PORT || state != 1)
            continue;
        for (int i = 0; i < client_count; i++)
            if (!here[i] && clients[i].port == remote)
                here[i] = true, missing--;
    }
    bool whole = !ferror(table);
    fclose(table);
    if (!missing || !whole)
        return;
    for (int i = 0; i < client_count; i++)
        if (here[i])
            clients[kept++] = clients[i];
    client_count = kept;
    say_clients();
}

/* One line of sshd's own log. Only its start is trusted: a name that a
 * stranger typed comes later in the line. */
static void log_line(const char *line, int *wrong)
{
    static const char accepted[] = "Accepted password for root from ";
    struct client one;
    if (!strncmp(line, "Failed password for ", 20))
        ++*wrong;
    else if (!strncmp(line, accepted, sizeof(accepted) - 1) &&
             sscanf(line + sizeof(accepted) - 1, "%45s port %u", one.address, &one.port) == 2) {
        if (client_count == CLIENTS)
            memmove(clients, clients + 1, (CLIENTS - 1) * sizeof(*clients)), client_count--;
        clients[client_count++] = one;
        tell("in\n");
        say_clients();
    }
}

static int64_t now_ms(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

static int serve(const char *address)
{
    char password[10], key[512], fingerprint[64], line[1024], ready[160];
    const char *home = getenv("BIRD_HOME");
    struct sigaction action = {.sa_handler = on_signal};
    int log = -1, wrong = 0, result = 0;
    size_t size = 0;
    umask(077);
    signal(SIGPIPE, SIG_IGN);
    sigaction(SIGTERM, &action, NULL);
    sigaction(SIGHUP, &action, NULL);
    sigaction(SIGINT, &action, NULL);
    prctl(PR_SET_PDEATHSIG, SIGTERM);
    /* Whatever a session starts stays ours to end. */
    if (locked() || prctl(PR_SET_CHILD_SUBREAPER, 1) || !home || !new_password(password) ||
        !host_key(home, key, sizeof(key), fingerprint) || !private_password(password))
        return 1;
    pid_t sshd = start_sshd(address, key, &log);
    if (sshd < 0)
        return 1;
    snprintf(ready, sizeof(ready), "ready\t%s\t%s\n", password, fingerprint);
    explicit_bzero(password, sizeof(password));
    int64_t quiet = now_ms();
    /* Told only once sshd listens, so that nobody tries too early. */
    bool listening = false;
    while (!stop) {
        int64_t left = quiet + REMOTE_IDLE * 1000LL - now_ms();
        if (!client_count && left <= 0) {
            result = EXIT_IDLE;
            break;
        }
        struct pollfd set[2] = {{STDIN_FILENO, POLLIN, 0}, {log, POLLIN, 0}};
        if (poll(set, 2, client_count ? 2000 : (int)(left > 60000 ? 60000 : left)) < 0 && errno != EINTR)
            break;
        char ignored[256];
        if (set[0].revents && read(STDIN_FILENO, ignored, sizeof(ignored)) <= 0)
            break;
        while (set[1].revents) {
            char c;
            ssize_t n = read(log, &c, 1);
            if (n < 0 && errno == EINTR)
                continue;
            if (n < 0)
                break;
            if (!n) {
                result = 1; /* sshd and every session are gone */
                stop = 1;
                break;
            }
            if (c != '\n') {
                if (c != '\r' && size < sizeof(line) - 1)
                    line[size++] = c;
                continue;
            }
            line[size] = 0;
            size = 0;
            if (!listening && !strncmp(line, "Server listening on ", 20)) {
                listening = true;
                tell(ready);
            }
            log_line(line, &wrong);
        }
        while (waitpid(-1, NULL, WNOHANG) == sshd)
            result = 1, stop = 1;
        if (wrong >= TRIES) {
            result = EXIT_WRONG;
            break;
        }
        if (client_count)
            forget_gone();
        if (client_count)
            quiet = now_ms();
    }
    end_everything();
    return result;
}

/* ---- The screen ---- */

enum why { LEFT_APP, NOT_CONNECTED, ASLEEP, LOCKED, NETWORK, WRONG, IDLE, FAILED };

static struct {
    struct online wifi;
    struct pollfd set[4]; /* Wi-Fi, server, standby, the lock */
    pid_t server;
    int hold, out, ended;
    enum why why;
    bool off, fresh, used;
    char line[160], address[48], password[16], fingerprint[64], client[46];
    size_t size;
    int clients;
} show;

static void server_end(void)
{
    int status = 0;
    if (show.server <= 0)
        return;
    close(show.hold);
    close(show.out);
    while (waitpid(show.server, &status, 0) < 0 && errno == EINTR)
        ;
    show.ended = WIFEXITED(status) ? WEXITSTATUS(status) : 1;
    show.server = 0;
    show.out = show.set[1].fd = -1;
    show.clients = 0;
}

/* The door shuts at once, also while a question is on the screen. */
static void turn_off(enum why why)
{
    if (show.off)
        return;
    show.off = true;
    show.why = why;
    server_end();
    kit_post();
}

static void server_line(char *line)
{
    char *field[3] = {line, NULL, NULL};
    for (int i = 1; i < 3 && (field[i] = strchr(field[i - 1], '\t')); i++)
        *field[i]++ = 0;
    if (!strcmp(line, "ready") && field[2]) {
        snprintf(show.password, sizeof(show.password), "%s", field[1]);
        snprintf(show.fingerprint, sizeof(show.fingerprint), "%s", field[2]);
    } else if (!strcmp(line, "clients") && field[2]) {
        show.clients = atoi(field[1]);
        snprintf(show.client, sizeof(show.client), "%s", field[2]);
    } else if (!strcmp(line, "in")) {
        /* Files may have come: birdOS reads its lists again only if this is there. */
        if (!show.used && getenv("BIRD_CHANGED"))
            close(open(getenv("BIRD_CHANGED"), O_WRONLY | O_CREAT | O_CLOEXEC, 0644));
        show.used = true;
    } else
        return;
    show.fresh = true;
    kit_post();
}

/* Did a file of this name appear? */
static bool appeared(int watch, const char *name)
{
    char data[4096] __attribute__((aligned(__alignof__(struct inotify_event))));
    bool found = false;
    for (ssize_t n; (n = read(watch, data, sizeof(data))) > 0;)
        for (ssize_t at = 0; at < n;) {
            const struct inotify_event *event = (const void *)(data + at);
            found |= event->len && !strcmp(event->name, name);
            at += (ssize_t)(sizeof(*event) + event->len);
        }
    return found;
}

static void show_ready(void *data)
{
    (void)data;
    if (show.set[2].revents && appeared(show.set[2].fd, "standby.state"))
        turn_off(ASLEEP);
    if (show.set[3].revents && appeared(show.set[3].fd, "lock") && locked())
        turn_off(LOCKED);
    if (show.set[0].revents && online_read(&show.wifi)) {
        /* Another network, or none: what was agreed to no longer holds. */
        if (show.server > 0 && (!show.wifi.ready || strcmp(show.address, show.wifi.address)))
            turn_off(NETWORK);
        kit_post();
    }
    show.set[0].fd = show.wifi.pid ? show.wifi.out : -1;
    while (show.set[1].revents && show.server > 0) {
        char c;
        ssize_t n = read(show.out, &c, 1);
        if (n < 0 && errno == EINTR)
            continue;
        if (n < 0)
            break;
        if (!n) {
            server_end();
            turn_off(show.ended == EXIT_WRONG ? WRONG : show.ended == EXIT_IDLE ? IDLE : FAILED);
            break;
        }
        if (c != '\n') {
            if (show.size < sizeof(show.line) - 1)
                show.line[show.size++] = c;
            continue;
        }
        show.line[show.size] = 0;
        show.size = 0;
        server_line(show.line);
    }
}

static int new_watch(const char *folder)
{
    int watch = inotify_init1(IN_NONBLOCK | IN_CLOEXEC);
    if (watch >= 0 && inotify_add_watch(watch, folder, IN_CREATE | IN_MOVED_TO) < 0) {
        close(watch);
        watch = -1;
    }
    return watch;
}

static void draw_open(void)
{
    char text[96];
    kit_page(TITLE);
    kit_text(50, 88, 2, KIT_QUIET, "On your computer, run this in a terminal");
    snprintf(text, sizeof(text), "ssh root@%s", show.address);
    kit_text_cut(50, 112, 620, 3, KIT_ACTIVE, text);
    kit_text(50, 160, 2, KIT_QUIET, "or for files, in an SFTP program");
    snprintf(text, sizeof(text), "sftp://root@%s", show.address);
    kit_text_cut(50, 184, 620, 3, KIT_ACTIVE, text);
    kit_text(50, 232, 2, KIT_QUIET, "Password, new each time");
    kit_text(50, 256, 4, KIT_TEXT, show.password);
    kit_text(50, 312, 2, KIT_QUIET, "The first time, your computer should show");
    kit_text_cut(50, 336, 620, 2, KIT_QUIET, show.fingerprint);
    if (show.clients) {
        snprintf(text, sizeof(text), "%s connected: %s", show.clients == 1 ? "Someone is" : "Several are", show.client);
        kit_text_cut(50, 380, 620, 2, KIT_GOOD, text);
    } else
        kit_text(50, 380, 2, KIT_TEXT, "Waiting for a connection. Turns off when you exit.");
    kit_help("B TURN OFF");
}

/* From Wi-Fi off to the door open, until something shuts it. */
static enum why open_door(void)
{
    bool agreed = false, drawn = false;
    show.off = false;
    show.ended = -1;
    show.address[0] = show.password[0] = 0;
    show.size = 0;
    show.clients = 0;
    wifi_ask_on(TITLE);
    kit_page(TITLE);
    kit_text(50, 200, 3, KIT_TEXT, "Connecting to Wi-Fi...");
    kit_help("B BACK");
    if (online_start(&show.wifi))
        show.set[0].fd = show.wifi.out;
    while (!show.off) {
        if (!show.wifi.pid) {
            server_end();
            online_trouble(TITLE, show.wifi.status);
            return NOT_CONNECTED;
        }
        if (show.wifi.ready && show.server <= 0) {
            if (show.wifi.open && !agreed) {
                if (!kit_confirm("THIS WI-FI HAS NO PASSWORD",
                                 "Anyone nearby can join this network and try to connect. Turn on remote access anyway?",
                                 "TURN ON", "BACK"))
                    return LEFT_APP;
                agreed = true;
                continue;
            }
            const char *const argv[] = {REMOTE_SERVER, "serve", show.address, NULL};
            snprintf(show.address, sizeof(show.address), "%s", show.wifi.address);
            show.server = online_spawn(argv, &show.hold, &show.out);
            if (show.server < 0)
                return FAILED;
            show.set[1].fd = show.out;
        }
        if (show.password[0] && (show.fresh || !drawn)) {
            draw_open();
            show.fresh = false;
            drawn = true;
        }
        struct kit_event e = kit_wait(-1);
        if (e.type == KIT_QUIT)
            return LEFT_APP;
        if (!show.off && e.type == KIT_PRESS && e.code == KIT_B &&
            (!show.clients || kit_confirm("SOMEONE IS CONNECTED", "Turning it off ends the connection.", "TURN OFF", "CANCEL")) &&
            !show.off)
            return LEFT_APP;
    }
    return show.why;
}

static void close_door(void)
{
    server_end();
    if (show.wifi.pid) {
        kit_page(TITLE);
        kit_text(50, 200, 3, KIT_TEXT, "Turning Wi-Fi off...");
        kit_show();
        online_end(&show.wifi);
    }
    show.set[0].fd = -1;
}

static int screen(void)
{
    static const char *const reasons[] = {
        [ASLEEP] = "Remote access turned off because the handheld went to sleep.",
        [LOCKED] = "Remote access turned off because the handheld is locked.",
        [NETWORK] = "Remote access turned off because the Wi-Fi network changed or was lost.",
        [WRONG] = "Turned off after five wrong passwords.",
        [IDLE] = "Remote access turned off after 30 minutes with no connection.",
        [FAILED] = "Remote access couldn't start or stopped.",
    };
    char state[sizeof(REMOTE_LOCK)];
    if (!kit_open(0)) {
        fputs("remote: no panel or no buttons\n", stderr);
        return 1;
    }
    signal(SIGPIPE, SIG_IGN);
    snprintf(state, sizeof(state), "%s", REMOTE_LOCK);
    *strrchr(state, '/') = 0;
    for (int i = 0; i < 4; i++)
        show.set[i] = (struct pollfd){-1, POLLIN, 0};
    show.set[2].fd = new_watch(RUN_FOLDER);
    show.set[3].fd = new_watch(state);
    kit_watch(show.set, 4, show_ready, NULL);
    kit_page(TITLE);
    if (locked())
        kit_message(TITLE, "Not available while the handheld is locked.");
    else if (kit_confirm("TURN ON REMOTE ACCESS?",
                         "Anyone with its password can read, change and delete everything here, saves too.",
                         "TURN ON", "BACK"))
        for (;;) {
            if (saving()) {
                kit_message(TITLE, "A game is still saving. Try again in a moment.");
                break;
            }
            enum why why = open_door();
            close_door();
            if (why == LEFT_APP || why == NOT_CONNECTED || why == LOCKED || locked()) {
                if (why == LOCKED)
                    kit_message(TITLE, reasons[why]);
                break;
            }
            kit_page(TITLE);
            if (!kit_confirm("REMOTE ACCESS IS OFF", reasons[why], "TURN ON", "LEAVE"))
                break;
        }
    kit_watch(NULL, 0, NULL, NULL);
    close_door();
    kit_close();
    return 0;
}

int main(int argc, char **argv)
{
    if (argc == 3 && !strcmp(argv[1], "serve"))
        return serve(argv[2]);
    if (argc == 1)
        return screen();
    fputs("Usage: remote | remote serve ADDRESS\n", stderr);
    return 2;
}
