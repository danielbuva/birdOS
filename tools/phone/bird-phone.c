/* Wi-Fi for a job, and a form on the phone (docs/TRANSFER.md#wi-fi-for-a-job).
 *
 *   bird-phone online     joins the saved network, says "ready ADDRESS open|locked"
 *                         and keeps Wi-Fi on until its input closes or its parent dies
 *   bird-phone ask FORM   a QR code here, a form there, the answers on our output
 *   bird-phone form FORM  the same form for a caller that draws the screen itself
 *   bird-phone off        after an app was ended by force: Wi-Fi off if nobody holds it
 *
 * Nothing of it runs unless something asks. Each job holds a shared lock. One
 * keeper, in a session of its own, turns Wi-Fi on, waits for the lock alone and
 * turns Wi-Fi off. The kernel lets go of the lock however a job ends, so the
 * radio can't stay on by mistake. */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <dirent.h>
#include <errno.h>
#include <ifaddrs.h>
#include <linux/netlink.h>
#include <linux/rtnetlink.h>
#include <net/if.h>
#include <stdlib.h>
#include <sys/file.h>
#include <sys/inotify.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include "bird-http.h"
#include "bird-online.h"
#include "ask.generated.h"

#ifndef PHONE_RUN
#define PHONE_RUN "/run/bird/wifi-jobs"
#endif
#ifndef PHONE_OFF
#define PHONE_OFF "/storage/bird-data/Bird/state/wifi-off"
#endif
#ifndef PHONE_NETWORK
#define PHONE_NETWORK "/flash/bird/bird-network.sh"
#endif
#ifndef PHONE_MANAGER
#define PHONE_MANAGER "/usr/sbin/NetworkManager"
#endif
#ifndef PHONE_NMCLI
#define PHONE_NMCLI "/usr/bin/nmcli"
#endif
#ifndef PHONE_PROFILES
#define PHONE_PROFILES "/storage/.config/NetworkManager/system-connections"
#endif
#ifndef PHONE_DEVICE
#define PHONE_DEVICE "wlan"
#endif
#ifndef PHONE_PORT
#define PHONE_PORT 80
#endif
#ifndef PHONE_SCOPE
#define PHONE_SCOPE "/usr/bin/bird-scope"
#endif
#define LINGER 5 /* seconds Wi-Fi stays after a form, for what the answer is for */

static int run_folder = -1;

static bool open_run(void)
{
    if (mkdir(PHONE_RUN, 0700) && errno != EEXIST)
        return false;
    run_folder = open(PHONE_RUN, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    return run_folder >= 0;
}

static int open_lock(const char *name)
{
    return openat(run_folder, name, O_RDWR | O_CREAT | O_CLOEXEC, 0600);
}

static void say_state(const char *text)
{
    int fd = openat(run_folder, ".state", O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
    if (fd < 0)
        return;
    bool ok = write(fd, text, strlen(text)) == (ssize_t)strlen(text);
    if (!close(fd) && ok)
        renameat(run_folder, ".state", run_folder, "state");
}

/* Is there a saved Wi-Fi network at all? With uuid: does that one need a password? */
static bool saved_network(const char *uuid, bool *locked)
{
    int folder = open(PHONE_PROFILES, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    DIR *dir = folder < 0 ? NULL : fdopendir(folder);
    bool found = false;
    if (!dir) {
        if (folder >= 0)
            close(folder);
        return false;
    }
    for (struct dirent *entry; !found && (entry = readdir(dir));) {
        char text[4096];
        int fd = entry->d_name[0] == '.' ? -1 : openat(folder, entry->d_name, O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
        ssize_t n = fd < 0 ? -1 : read(fd, text, sizeof(text) - 1);
        if (fd >= 0)
            close(fd);
        if (n <= 0)
            continue;
        text[n] = 0;
        found = (strstr(text, "type=wifi") || strstr(text, "type=802-11-wireless")) && (!uuid || strstr(text, uuid));
        if (found && locked)
            *locked = strstr(text, "[wifi-security]") || strstr(text, "[802-11-wireless-security]");
        explicit_bzero(text, sizeof(text));
    }
    closedir(dir);
    return found;
}

static bool wifi_address(char out[INET_ADDRSTRLEN])
{
    struct ifaddrs *all, *one;
    bool found = false;
    if (getifaddrs(&all))
        return false;
    for (one = all; one && !found; one = one->ifa_next)
        if (one->ifa_addr && one->ifa_addr->sa_family == AF_INET && !strncmp(one->ifa_name, PHONE_DEVICE, strlen(PHONE_DEVICE)))
            found = inet_ntop(AF_INET, &((struct sockaddr_in *)(void *)one->ifa_addr)->sin_addr, out, INET_ADDRSTRLEN);
    freeifaddrs(all);
    return found;
}

/* Unknown counts as open: a warning too many is better than one too few. */
static bool wifi_locked(void)
{
    FILE *in = popen(PHONE_NMCLI " -t -f TYPE,UUID connection show --active 2>/dev/null", "re");
    char line[160];
    bool locked = false;
    while (in && fgets(line, sizeof(line), in)) {
        char *uuid = strrchr(line, ':');
        if (!uuid || !strstr(line, "wireless"))
            continue;
        uuid[strcspn(uuid, "\n")] = 0;
        saved_network(uuid + 1, &locked);
    }
    if (in)
        pclose(in);
    return locked;
}

static void say_ready(void)
{
    char address[INET_ADDRSTRLEN], line[96];
    if (!wifi_address(address)) {
        say_state("lost\n");
        return;
    }
    snprintf(line, sizeof(line), "ready %s %s\n", address, wifi_locked() ? "locked" : "open");
    say_state(line);
}

/* A child in its own group whose end shows on done. */
static pid_t network(const char *word, const char *more, int *done)
{
    int ends[2];
    if (pipe2(ends, O_CLOEXEC))
        return -1;
    pid_t pid = fork();
    if (!pid) {
        setpgid(0, 0);
        /* Survives exec: the pipe closes with the last of its programs. On fd 3
         * and nowhere else, so that a script can leave it out of one that goes
         * on by itself (3>&-). Our fd 3, the folder, is not needed here. */
        if (ends[1] == 3)
            fcntl(3, F_SETFD, 0);
        else
            dup2(ends[1], 3);
        execl(PHONE_NETWORK, PHONE_NETWORK, word, more, (char *)NULL);
        _exit(127);
    }
    close(ends[1]);
    if (pid < 0)
        close(ends[0]);
    else
        *done = ends[0];
    return pid;
}

/* Programs of installed apps that waited for a connection, such as achievements
 * to hand in (docs/APPS.md#hooks). They hold Wi-Fi like any other job: the lock
 * is a file of theirs, so it goes when the last of them ends. */
static int hooks_hold(void)
{
    int lock = access(PHONE_SCOPE, X_OK) ? -1 : openat(run_folder, "users", O_RDWR | O_CLOEXEC);
    if (lock >= 0 && flock(lock, LOCK_SH | LOCK_NB)) {
        close(lock);
        lock = -1;
    }
    return lock;
}

static void hooks(int lock)
{
    if (lock < 0)
        return;
    if (!fork()) {
        fcntl(lock, F_SETFD, 0); /* theirs from here on */
        execl(PHONE_SCOPE, PHONE_SCOPE, "hook", "online", (char *)NULL);
        _exit(127);
    }
    close(lock);
}

static int reap(pid_t pid)
{
    int status;
    while (waitpid(pid, &status, 0) < 0)
        if (errno != EINTR)
            return 127;
    return WIFEXITED(status) ? WEXITSTATUS(status) : 128;
}

/* Programs that live as long as the connection, such as a private network.
 * They hold no lock, so they never keep Wi-Fi on. Starting returns at once,
 * stopping when none is left, after two seconds at most. */
static void wifi_hooks(bool start)
{
    if (access(PHONE_SCOPE, X_OK))
        return;
    pid_t pid = fork();
    if (!pid) {
        execl(PHONE_SCOPE, PHONE_SCOPE, "hook", start ? "wifi" : "stop", start ? NULL : "wifi", (char *)NULL);
        _exit(127);
    }
    if (pid > 0)
        reap(pid);
}

/* Every way down goes through here. */
static pid_t network_stop(int *done)
{
    wifi_hooks(false);
    /* "job", whoever used it: it never says that the person wants Wi-Fi on,
     * and leaves the radio to a screen that has asked for it since, which may
     * well be up before our linger is over (docs/WIFI.md). */
    return network("stop", "job", done);
}

/* Turns Wi-Fi on, and off again once nobody holds users. Holds keeper, and
 * holds watch until it ends: bird-network.sh sleeps on that one to see a killed
 * keeper. It may not sleep on keeper, which would look taken to the app that
 * starts the next keeper just then. */
static void __attribute__((noreturn)) keep(int users, int keeper)
{
    int started = -1, alone[2], events;
    struct sockaddr_nl link = {.nl_family = AF_NETLINK, .nl_groups = RTMGRP_IPV4_IFADDR | RTMGRP_LINK};
    setsid();
    int watch = open_lock("watch"); /* before anything can look for it */
    while (watch >= 0 && flock(watch, LOCK_EX) && errno == EINTR)
        ;
    for (int fd = 0; fd < 3; fd++) {
        int null = open("/dev/null", O_RDWR);
        dup2(null, fd);
        if (null > 2)
            close(null);
    }
    signal(SIGPIPE, SIG_IGN);
    say_state("starting\n");
    setenv("BIRD_NETWORK_FOR", "keeper", 1); /* our own starts claim nothing */
    pid_t start = network("start", NULL, &started);
    /* A lock can't be polled. A small child waits for it and then ends. The
     * lock belongs to the file it shares with us, so it stays ours. */
    if (pipe2(alone, O_CLOEXEC))
        _exit(1);
    pid_t waiter = fork();
    if (!waiter) {
        prctl(PR_SET_PDEATHSIG, SIGKILL);
        close(alone[0]);
        close(keeper);
        close(watch);
        for (;;) {
            while (flock(users, LOCK_EX) && errno == EINTR)
                ;
            if (unlinkat(run_folder, "linger", 0))
                _exit(0);
            flock(users, LOCK_UN);
            sleep(LINGER);
        }
    }
    close(alone[1]);
    events = socket(AF_NETLINK, SOCK_RAW | SOCK_CLOEXEC | SOCK_NONBLOCK, NETLINK_ROUTE);
    bind(events, (struct sockaddr *)&link, sizeof(link));
    bool on = false;
    for (;;) {
        struct pollfd set[3] = {{alone[0], POLLIN, 0}, {started, POLLIN, 0}, {on ? events : -1, POLLIN, 0}};
        if (poll(set, 3, -1) < 0)
            continue;
        if (set[0].revents)
            break;
        if (set[1].revents) {
            int status = reap(start);
            close(started);
            started = -1;
            start = 0;
            on = !status;
            if (on) {
                /* Held before anyone hears "ready": a short job may end at once. */
                int lock = hooks_hold();
                say_ready();
                wifi_hooks(true);
                hooks(lock);
            } else
                say_state("failed\n");
        }
        if (set[2].revents) {
            char ignored[4096], address[INET_ADDRSTRLEN], before[96] = "", *known;
            while (recv(events, ignored, sizeof(ignored), 0) > 0)
                ;
            int fd = openat(run_folder, "state", O_RDONLY | O_CLOEXEC);
            if (fd >= 0) {
                if (read(fd, before, sizeof(before) - 1) < 0)
                    before[0] = 0;
                close(fd);
            }
            bool have = wifi_address(address);
            known = strncmp(before, "ready ", 6) ? NULL : before + 6;
            if (known)
                known[strcspn(known, " ")] = 0;
            if (have ? !known || strcmp(known, address) : known != NULL)
                say_ready();
        }
    }
    reap(waiter);
    if (start > 0) {
        kill(-start, SIGTERM);
        reap(start);
    }
    int done = -1;
    pid_t stop = network_stop(&done);
    if (stop > 0)
        reap(stop);
    unlinkat(run_folder, "state", 0);
    close(keeper); /* before users, so that whoever gets that finds no keeper */
    close(users);
    _exit(0);
}

/* A background job's keeper must outlive the job, which is killed as one group
 * when a game starts: the keeper is the one that turns Wi-Fi off then. Before
 * anything of the radio is started, so all of that is outside too. */
static void leave_group(void)
{
    const char *group = getenv("BIRD_PHONE_CGROUP");
    char path[160];
    if (!group)
        return;
    mkdir(group, 0755);
    snprintf(path, sizeof(path), "%s/cgroup.procs", group);
    int fd = open(path, O_WRONLY | O_CLOEXEC);
    if (fd >= 0) {
        (void)!write(fd, "0", 1);
        close(fd);
    }
    unsetenv("BIRD_PHONE_CGROUP");
}

static bool start_keeper(int users)
{
    int keeper = open_lock("keeper");
    if (keeper < 0)
        return false;
    if (flock(keeper, LOCK_EX | LOCK_NB)) {
        bool taken = errno == EWOULDBLOCK; /* there is one */
        close(keeper);
        return taken;
    }
    unlinkat(run_folder, "state", 0);
    pid_t pid = fork();
    if (!pid) {
        if (fork())
            _exit(0);
        leave_group();
        /* A lock file of its own: ours belongs to the job. */
        close(users);
        users = open_lock("users");
        keep(users, keeper);
    }
    close(keeper);
    return pid > 0 && !reap(pid);
}

static int online(void)
{
    char said[96] = "";
    signal(SIGPIPE, SIG_IGN);
    prctl(PR_SET_PDEATHSIG, SIGTERM);
    if (getppid() == 1)
        return 0;
    if (access(PHONE_MANAGER, X_OK))
        return ONLINE_NO_WIFI;
    if (!access(PHONE_OFF, F_OK))
        return ONLINE_OFF;
    if (!saved_network(NULL, NULL))
        return ONLINE_NO_NETWORK;
    if (!open_run())
        return ONLINE_NOT_CONNECTED;
    int users = open_lock("users"), news = inotify_init1(IN_CLOEXEC | IN_NONBLOCK);
    if (users < 0 || news < 0 || inotify_add_watch(news, PHONE_RUN, IN_MOVED_TO) < 0)
        return ONLINE_NOT_CONNECTED;
    /* Waits here while a keeper is switching off, which takes under a second. */
    while (flock(users, LOCK_SH))
        if (errno != EINTR)
            return ONLINE_NOT_CONNECTED;
    if (!start_keeper(users))
        return ONLINE_NOT_CONNECTED;
    /* A shell gives what it runs with "&" /dev/null to read. Then only the
     * parent's end counts. */
    struct stat input, null;
    int in = !fstat(STDIN_FILENO, &input) && !stat("/dev/null", &null) && input.st_rdev == null.st_rdev && S_ISCHR(input.st_mode)
                 ? -1 : STDIN_FILENO;
    for (;;) {
        char now[96] = "", ignored[4096];
        int fd = openat(run_folder, "state", O_RDONLY | O_CLOEXEC);
        ssize_t n = fd < 0 ? 0 : read(fd, now, sizeof(now) - 1);
        if (fd >= 0)
            close(fd);
        now[n > 0 ? n : 0] = 0;
        if (!strcmp(now, "failed\n"))
            return ONLINE_NOT_CONNECTED;
        if ((!strncmp(now, "ready ", 6) || (!strcmp(now, "lost\n") && *said)) && strcmp(now, said)) {
            strcpy(said, now);
            if (write(STDOUT_FILENO, now, strlen(now)) < 0)
                return 0;
        }
        struct pollfd set[2] = {{in, POLLIN, 0}, {news, POLLIN, 0}};
        if (poll(set, 2, -1) < 0)
            continue;
        if (set[0].revents && read(STDIN_FILENO, ignored, sizeof(ignored)) <= 0)
            return 0;
        if (set[1].revents)
            while (read(news, ignored, sizeof(ignored)) > 0)
                ;
    }
}

/* An app's whole group was killed, and perhaps the keeper with it. */
static int off(void)
{
    if (!open_run())
        return 1;
    int users = open_lock("users"), keeper = open_lock("keeper");
    if (users < 0 || keeper < 0)
        return 1;
    if (flock(keeper, LOCK_EX | LOCK_NB) || flock(users, LOCK_EX | LOCK_NB))
        return 0; /* it's being looked after */
    int done = -1;
    pid_t stop = network_stop(&done);
    unlinkat(run_folder, "state", 0);
    unlinkat(run_folder, "linger", 0);
    return stop > 0 ? reap(stop) : 1;
}

/* ---- A form on the phone ---- */

struct form {
    char *text; /* as it goes to the page */
    size_t size;
    char title[40];
    char fields[16][33];
    int count;
    char *answers;
    bool again; /* "form" takes one answer after another */
};

static struct form form;
static struct http http;
static struct seal seal;
static struct online wifi;
static struct pollfd set[HTTP_CONNS + 2];
static char code[SEAL_CODE + 1];
static bool redraw, serving;

static bool read_form(const char *path)
{
    FILE *in = strcmp(path, "-") ? fopen(path, "re") : stdin, *out = open_memstream(&form.text, &form.size);
    char *line = NULL;
    size_t room = 0;
    bool good = in && out;
    for (ssize_t n; good && (n = getline(&line, &room, in)) > 0;) {
        char *name = strchr(line, '\t');
        size_t kind = strcspn(line, "\t\n");
        if (line[n - 1] != '\n' || n < 2 || line[0] == '#')
            continue;
        if (!name) {
            good = false;
            break;
        }
        name++;
        size_t length = strcspn(name, "\t\n");
#define IS(word) (kind == strlen(word) && !strncmp(line, word, kind))
        if (IS("title"))
            snprintf(form.title, sizeof(form.title), "%.*s", (int)(length < 39 ? length : 39), name);
        else if (IS("text") || IS("secret") || IS("choice")) {
            good = length && length < 33 && form.count < 16;
            if (good)
                snprintf(form.fields[form.count++], 33, "%.*s", (int)length, name);
        } else if (IS("again"))
            good = form.again = true;
        else
            good = IS("link") || IS("error") || IS("note");
#undef IS
        fputs(line, out);
    }
    free(line);
    if (in && in != stdin)
        fclose(in);
    if (out && fclose(out))
        good = false;
    return good && form.count && form.size < 32768;
}

static bool ask_head(struct http *h, struct http_conn *conn)
{
    (void)h;
    (void)conn;
    return false;
}

static int nibble(char c)
{
    return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : -1;
}

/* NONCE.HEX, inside it a line for each field: name, tab, value. */
static bool take_answer(const char *text)
{
    size_t n = strlen(text);
    int found = 0;
    if (n < 17 || text[16] != '.' || (n - 17) % 2 || n > 32768)
        return false;
    uint8_t *data = calloc(1, (n - 17) / 2 + 1);
    size_t size = 0;
    for (const char *at = text + 17; data && *at; at += 2) {
        int a = nibble(at[0]), b = nibble(at[1]);
        if (a < 0 || b < 0)
            break;
        data[size++] = (uint8_t)(a << 4 | b);
    }
    if (!data || size != (n - 17) / 2) {
        free(data);
        return false;
    }
    seal_stream(&seal, text, data, size);
    char *copy = strdup((char *)data);
    for (char *line = copy, *next; line && *line; line = next) {
        if ((next = strchr(line, '\n')))
            *next++ = 0;
        char *value = strchr(line, '\t');
        if (!value || strchr(value + 1, '\t') || found == form.count) {
            found = -1;
            break;
        }
        *value = 0;
        if (strcmp(line, form.fields[found++])) {
            found = -1;
            break;
        }
    }
    if (copy)
        explicit_bzero(copy, size);
    free(copy);
    if (found != form.count || strlen((char *)data) != size) {
        explicit_bzero(data, size);
        free(data);
        return false;
    }
    form.answers = (char *)data;
    return true;
}

static void ask_request(struct http *h, struct http_conn *conn)
{
    struct sha256 hash;
    uint8_t raw[32];
    char hex[65];
    if (!strcmp(conn->method, "GET") && !strcmp(conn->path, "/")) {
        http_answer(conn, "200 OK", "text/html; charset=utf-8", sizeof(page),
                    "Content-Encoding: gzip\r\nX-Frame-Options: DENY\r\n"
                    "Content-Security-Policy: default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                    "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'\r\n");
        http_add(conn, page, sizeof(page));
        return;
    }
    if (!strcmp(conn->method, "GET") && !strcmp(conn->path, "/api/hello")) {
        http_say(conn, "200 OK", h->seal->salt);
        return;
    }
    sha256_start(&hash);
    sha256_add(&hash, conn->text, conn->text_size);
    sha256_end(&hash, raw);
    seal_hex(raw, 32, hex);
    if (strcmp(conn->method, "POST") || !http_proven(h, conn))
        http_refuse(conn, "403 Forbidden", "code");
    else if (strcmp(hex, conn->body_hash))
        http_refuse(conn, "400 Bad Request", "body");
    else if (!strcmp(conn->path, "/api/open")) {
        http_answer(conn, "200 OK", "text/plain; charset=utf-8", form.size, "");
        http_add(conn, form.text, form.size);
        redraw = true;
        kit_post();
    } else if (!strcmp(conn->path, "/api/answer") && !form.answers && take_answer(conn->text)) {
        http_say(conn, "200 OK", "ok");
        kit_post();
    } else
        http_refuse(conn, "400 Bad Request", "answer");
}

static bool new_code(void)
{
    if (serving)
        http_stop(&http);
    serving = false;
    http = (struct http){.on_head = ask_head, .on_request = ask_request, .seal = &seal, .listener = -1};
    if (!seal_new_code(code) || !seal_start(&seal, code))
        return false;
    serving = http_start(&http, wifi.address, PHONE_PORT);
    if (!serving && http.listener >= 0)
        close(http.listener);
    return serving;
}

static void ask_ready(void *data)
{
    (void)data;
    if (serving)
        http_run(&http, set);
    if (set[HTTP_CONNS + 1].revents && online_read(&wifi)) {
        redraw = true;
        kit_post();
    }
    if (seal.wrong >= 5)
        kit_post();
    if (serving)
        http_wait(&http, set);
    set[HTTP_CONNS + 1] = (struct pollfd){wifi.out, POLLIN, 0};
}

static bool answer_sent(void)
{
    for (int i = 0; i < HTTP_CONNS; i++)
        if (http.conns[i].fd >= 0 && http.conns[i].out_size)
            return false;
    return true;
}

static int ask(const char *path)
{
    if (!read_form(path)) {
        fputs("bird-phone: not a form\n", stderr);
        return 2;
    }
    if (!form.title[0])
        strcpy(form.title, "ON YOUR PHONE");
    if (!kit_open(0))
        return 1;
    int result = 1;
    bool was_ready = false, opened = false;
    for (int i = 0; i < HTTP_CONNS + 2; i++)
        set[i].fd = -1;
    wifi_ask_on(form.title);
    if (!online_start(&wifi)) {
        online_trouble(form.title, wifi.status);
        kit_close();
        return wifi.status;
    }
    set[HTTP_CONNS + 1] = (struct pollfd){wifi.out, POLLIN, 0};
    kit_watch(set, HTTP_CONNS + 2, ask_ready, NULL);
    redraw = true;
    while (!form.answers) {
        if (!wifi.pid) {
            kit_watch(NULL, 0, NULL, NULL);
            online_trouble(form.title, result = wifi.status ? wifi.status : ONLINE_NOT_CONNECTED);
            break;
        }
        if (wifi.ready && (!was_ready || seal.wrong >= 5)) {
            bool again = seal.wrong >= 5;
            seal.wrong = 0;
            if (!new_code()) {
                kit_message(form.title, "The web page couldn't start.");
                break;
            }
            for (int i = 0; i < HTTP_CONNS + 1; i++)
                set[i].fd = -1;
            http_wait(&http, set);
            redraw = true;
            opened = false;
            if (again)
                fputs("bird-phone: five wrong codes, new one\n", stderr);
        }
        was_ready = wifi.ready;
        if (redraw) {
            opened |= seal.clients[0].name[0] != 0;
            if (!wifi.ready) {
                kit_page(form.title);
                kit_text(50, 200, 3, KIT_TEXT, "Connecting to Wi-Fi...");
            } else {
                online_draw(form.title, http.host, code, false, "Scan this with your phone.");
                kit_status(opened ? "Your phone is there. Fill in the form on it." : "What you type is encrypted with this code.");
            }
            kit_help("B BACK");
            redraw = false;
        }
        struct kit_event e = kit_wait(-1);
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            break;
    }
    if (form.answers) {
        /* The phone still has to hear that it worked. */
        for (int64_t end = kit_now() + 1000; !answer_sent() && kit_now() < end;)
            kit_wait(50);
        result = fputs(form.answers, stdout) < 0 || fflush(stdout) ? 1 : 0;
        explicit_bzero(form.answers, strlen(form.answers));
        int linger = open_run() ? openat(run_folder, "linger", O_WRONLY | O_CREAT | O_CLOEXEC, 0600) : -1;
        if (linger >= 0)
            close(linger);
    }
    if (serving)
        http_stop(&http);
    online_end(&wifi);
    kit_close();
    return result;
}

/* The form for a program that already owns the screen, such as one that draws
 * over a paused game: we serve, it shows the code. It hears "page HOST CODE
 * open|locked" for each new code, "phone" once a phone has opened the form, and
 * "answers" with a line for each field after it. Closing its input ends us.
 * A form with an "again" line stays and says "answers" for each time it is sent. */
static int serve_form(const char *path)
{
    struct pollfd all[HTTP_CONNS + 3];
    bool was_ready = false, told_phone = false, any = false;
    int result = 1;
    if (!read_form(path)) {
        fputs("bird-phone: not a form\n", stderr);
        return 2;
    }
    signal(SIGPIPE, SIG_IGN);
    prctl(PR_SET_PDEATHSIG, SIGTERM);
    for (int i = 0; i < HTTP_CONNS + 2; i++)
        set[i].fd = -1;
    if (!online_start(&wifi))
        return wifi.status;
    set[HTTP_CONNS + 1] = (struct pollfd){wifi.out, POLLIN, 0};
    while (!form.answers) {
        if (!wifi.pid)
            return wifi.status ? wifi.status : ONLINE_NOT_CONNECTED;
        if (wifi.ready && (!was_ready || seal.wrong >= 5)) {
            seal.wrong = 0;
            if (!new_code())
                break;
            for (int i = 0; i < HTTP_CONNS + 1; i++)
                set[i].fd = -1;
            http_wait(&http, set);
            told_phone = false;
            printf("page %s %s %s\n", http.host, code, wifi.open ? "open" : "locked");
            fflush(stdout);
        }
        was_ready = wifi.ready;
        if (serving && !told_phone && seal.clients[0].name[0]) {
            told_phone = true;
            puts("phone");
            fflush(stdout);
        }
        memcpy(all, set, sizeof(set));
        all[HTTP_CONNS + 2] = (struct pollfd){STDIN_FILENO, POLLIN, 0};
        if (poll(all, HTTP_CONNS + 3, -1) < 0) {
            if (errno == EINTR)
                continue;
            break;
        }
        char ignored[64];
        if (all[HTTP_CONNS + 2].revents && read(STDIN_FILENO, ignored, sizeof(ignored)) <= 0)
            break;
        memcpy(set, all, sizeof(set));
        ask_ready(NULL);
        /* The reply to the phone goes out as the loop goes on. */
        if (form.answers && form.again) {
            if (fputs("answers\n", stdout) < 0 || fputs(form.answers, stdout) < 0 || fflush(stdout))
                break;
            explicit_bzero(form.answers, strlen(form.answers));
            free(form.answers);
            form.answers = NULL;
            any = true;
        }
    }
    if (any)
        result = 0;
    if (form.answers) {
        /* The phone still has to hear that it worked. */
        struct timespec start, now;
        clock_gettime(CLOCK_MONOTONIC, &start);
        do {
            if (answer_sent())
                break;
            poll(set, HTTP_CONNS + 1, 50);
            ask_ready(NULL);
            clock_gettime(CLOCK_MONOTONIC, &now);
        } while (now.tv_sec - start.tv_sec < 2);
        result = fputs("answers\n", stdout) < 0 || fputs(form.answers, stdout) < 0 || fflush(stdout) ? 1 : 0;
        explicit_bzero(form.answers, strlen(form.answers));
        int linger = open_run() ? openat(run_folder, "linger", O_WRONLY | O_CREAT | O_CLOEXEC, 0600) : -1;
        if (linger >= 0)
            close(linger);
    }
    if (serving)
        http_stop(&http);
    online_end(&wifi);
    return result;
}

int main(int argc, char **argv)
{
    if (argc == 2 && !strcmp(argv[1], "online"))
        return online();
    if (argc == 2 && !strcmp(argv[1], "off"))
        return off();
    if (argc == 3 && !strcmp(argv[1], "ask"))
        return ask(argv[2]);
    if (argc == 3 && !strcmp(argv[1], "form"))
        return serve_form(argv[2]);
    fputs("Usage: bird-phone online | ask FORM | form FORM | off\n", stderr);
    return 2;
}
