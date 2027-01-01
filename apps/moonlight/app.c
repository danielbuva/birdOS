/* Moonlight's screens for birdOS: find the PC, pair it with a code, pick what to
 * play, and say what is wrong while it plays. The stream itself is Moonlight
 * Embedded, a program of its own (docs/MOONLIGHT.md).
 * SPDX-License-Identifier: GPL-2.0-or-later */
#define _GNU_SOURCE
#include "bird-kit-layout.h"
#include "../../tools/phone/bird-wifi-ask.h"
#include "pc.h"

#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/random.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>

#define FPS 60
#define NOTICE_H 34

enum { W_WIFI, W_FIND, W_JOB, WATCHED };
enum net { NET_JOINING, NET_UP, NET_NONE_SAVED, NET_FAILED, NET_NO_WIFI, NET_OFF };

static struct pollfd watched[WATCHED];
static enum net net = NET_JOINING;
static char home[400], keys[420], pcs[420], client[300];
static volatile sig_atomic_t leaving;

/* ---- Lines from a child ---- */

struct child {
    pid_t pid;
    int fd;
    char text[4096];
    size_t have;
};
static struct child finder = { 0, -1, "", 0 }, job = { 0, -1, "", 0 };
static struct { pid_t pid; int in, out; } wifi = { 0, -1, -1 };

/* The next whole line, or NULL. It stays valid until the next call. */
static char *next_line(struct child *c)
{
    static char line[sizeof(c->text)];
    char *end = memchr(c->text, '\n', c->have);
    if (!end) {
        if (c->have == sizeof(c->text))
            c->have = 0;
        return NULL;
    }
    size_t n = (size_t)(end - c->text);
    memcpy(line, c->text, n);
    line[n] = 0;
    c->have -= n + 1;
    memmove(c->text, end + 1, c->have);
    return line;
}

/* False: it ended. */
static bool more(struct child *c)
{
    ssize_t n = read(c->fd, c->text + c->have, sizeof(c->text) - c->have);
    if (n < 0 && (errno == EINTR || errno == EAGAIN))
        return true;
    if (n <= 0)
        return false;
    c->have += (size_t)n;
    return true;
}

static void end_child(struct child *c, int signal)
{
    if (c->pid > 0) {
        if (signal)
            kill(c->pid, signal);
        /* A client that hangs must not hang us */
        for (int i = 0; waitpid(c->pid, NULL, WNOHANG) == 0; i++) {
            if (i == 300)
                kill(c->pid, SIGKILL);
            usleep(10000);
        }
    }
    if (c->fd >= 0)
        close(c->fd);
    *c = (struct child){ .fd = -1 };
}

/* ---- Settings: one word a line, plain enough to edit ---- */

static struct { int picture, controls, details; } set;
static const struct { const char *name; int kbps; } pictures[] = {
    { "NORMAL", 6000 }, { "SHARP", 12000 }, { "LIGHT", 3000 } };
static const char *const control_names[CONTROLS] = { "BY LABEL", "BY POSITION", "RACING" };

static void settings(bool save)
{
    static bool unread;         /* there, but not to be read: it stays as it is */
    char path[512], tmp[520];
    snprintf(path, sizeof(path), "%s/settings", home);
    snprintf(tmp, sizeof(tmp), "%s.tmp", path);
    if (save && unread)
        return;
    FILE *f = fopen(save ? tmp : path, save ? "we" : "re");
    if (!f) {
        unread = !save && errno != ENOENT;
        return;
    }
    if (save) {
        fprintf(f, "%d %d %d\n", set.picture, set.controls, set.details);
        if (!fflush(f) && !fsync(fileno(f)))
            rename(tmp, path);
    } else if (fscanf(f, "%d %d %d", &set.picture, &set.controls, &set.details) != 3 ||
               set.picture < 0 || set.picture > 2 || set.controls < 0 || set.controls >= CONTROLS)
        memset(&set, 0, sizeof(set));
    unread = !save && ferror(f);
    fclose(f);
}

/* ---- PCs ---- */

static struct pc list[MAX_PCS];
static int count;
static bool none;               /* a whole look found nothing */

static struct pc *by_id(const char *id)
{
    for (int i = 0; i < count; i++)
        if (!strcmp(list[i].id, id))
            return &list[i];
    return NULL;
}

static void save(struct pc *pc)
{
    mkdir(pcs, 0700);
    if (!pc_save(pcs, pc))
        printf("couldn't save a PC: %s\n", strerror(errno));
}

static void found(struct pc *got)
{
    struct pc *pc = by_id(got->id);
    if (!pc) {
        if (count == MAX_PCS)
            return;
        pc = &list[count++];
        *pc = *got;
        return;
    }
    pc->answers = true;
    char mac[18] = "";
    pc_mac(got->address, mac);
    if (strcmp(pc->address, got->address) || pc->port != got->port || strcmp(pc->name, got->name) ||
        (*mac && strcmp(pc->mac, mac))) {
        memcpy(pc->address, got->address, sizeof(pc->address));
        memcpy(pc->name, got->name, sizeof(pc->name));
        if (*mac)
            memcpy(pc->mac, mac, sizeof(mac));
        pc->port = got->port;
        if (pc->known)
            save(pc);
    }
}

static void look(bool everywhere)
{
    int out[2];
    end_child(&finder, SIGKILL);
    watched[W_FIND].fd = -1;
    none = false;
    if (net != NET_UP || pipe2(out, O_CLOEXEC))
        return;
    finder.pid = fork();
    if (!finder.pid) {
        prctl(PR_SET_PDEATHSIG, SIGKILL);
        signal(SIGTERM, SIG_DFL);
        pc_find(out[1], list, count, everywhere);
        _exit(0);
    }
    close(out[1]);
    finder.fd = out[0];
    watched[W_FIND].fd = finder.fd;
}

static void look_ends(void)
{
    end_child(&finder, SIGKILL);
    watched[W_FIND].fd = -1;
}

/* ---- Wi-Fi: bird-phone holds it on while its input stays open ---- */

static void wifi_begin(void)
{
    int in[2], out[2];
    if (pipe2(in, O_CLOEXEC))
        return;
    if (pipe2(out, O_CLOEXEC)) {
        close(in[0]);
        close(in[1]);
        return;
    }
    wifi.pid = fork();
    if (!wifi.pid) {
        dup2(in[0], 0);
        dup2(out[1], 1);
        execlp("bird-phone", "bird-phone", "online", (char *)NULL);
        _exit(127);
    }
    close(in[0]);
    close(out[1]);
    wifi.in = in[1];
    wifi.out = out[0];
    watched[W_WIFI].fd = wifi.out;
}

static void wifi_ready(void)
{
    char reply[128];
    ssize_t n = read(wifi.out, reply, sizeof(reply) - 1);
    if (n > 0) {
        if (!strncmp(reply, "ready", 5))
            net = NET_UP;
    } else {
        /* It left. A birdOS without bird-phone may still be on a network. */
        int code = 0, st;
        if (waitpid(wifi.pid, &st, 0) == wifi.pid && WIFEXITED(st))
            code = WEXITSTATUS(st);
        wifi.pid = 0;
        close(wifi.out);
        wifi.out = watched[W_WIFI].fd = -1;
        net = code == 69 ? NET_NO_WIFI : code == 77 ? NET_OFF : code == 75 ? NET_FAILED : code == 78 ? NET_NONE_SAVED : NET_UP;
    }
    if (net == NET_UP && finder.pid <= 0)
        look(false);
    kit_post();
}

static void ready(void *data)
{
    (void)data;
    if (watched[W_WIFI].revents)
        wifi_ready();
    if (watched[W_FIND].revents) {
        char *line;
        if (!more(&finder))
            look_ends();
        while ((line = next_line(&finder))) {
            struct pc pc;
            if (!strcmp(line, "none"))
                none = true;
            else if (pc_parse_line(line, &pc))
                found(&pc);
        }
        kit_post();
    }
    if (watched[W_JOB].revents) {
        /* Its lines are read by whoever started it */
        if (!more(&job))
            watched[W_JOB].fd = -1;
        kit_post();
    }
}

/* ---- Moonlight Embedded ---- */

static int gamepads(char paths[][32], int most)
{
    int n = 0;
    for (int i = 0; i < 32 && n < most; i++) {
        unsigned long bits[(KEY_MAX + 1) / (8 * sizeof(long)) + 1] = { 0 };
        snprintf(paths[n], 32, "/dev/input/event%d", i);
        int fd = open(paths[n], O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd < 0)
            continue;
        /* Only pads. Moonlight would keep the volume and power buttons to itself. */
        if (ioctl(fd, EVIOCGBIT(EV_KEY, sizeof(bits)), bits) >= 0 &&
            bits[BTN_SOUTH / (8 * sizeof(long))] >> BTN_SOUTH % (8 * sizeof(long)) & 1)
            n++;
        close(fd);
    }
    return n;
}

static bool run(const struct pc *pc, const char *action, const char *app, const char *pin)
{
    int pair[2];
    char port[8], control[16], rate[16];
    static char pads[4][32];
    const char *args[48];
    int n = 0;

    if (socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, pair))
        return false;
    snprintf(port, sizeof(port), "%d", pc->port);
    snprintf(control, sizeof(control), "%d", 3);
    snprintf(rate, sizeof(rate), "%d", pictures[set.picture].kbps);
    args[n++] = client;
    args[n++] = action;
    args[n++] = pc->address;
    args[n++] = "-port", args[n++] = port;
    args[n++] = "-keydir", args[n++] = keys;
    args[n++] = "-control", args[n++] = control;
    if (pin)
        args[n++] = "-pin", args[n++] = pin;
    if (app) {
        args[n++] = "-app", args[n++] = app;
        args[n++] = "-platform", args[n++] = "drm";
        args[n++] = "-width", args[n++] = KIT_W == 640 ? "640" : "720";
        args[n++] = "-height", args[n++] = "480";
        args[n++] = "-fps", args[n++] = "60";
        args[n++] = "-bitrate", args[n++] = rate;
        args[n++] = "-nosops";
        for (int i = 0, all = gamepads(pads, 4); i < all; i++)
            args[n++] = "-input", args[n++] = pads[i];
    }
    args[n] = NULL;
    end_child(&job, SIGTERM);
    job.pid = fork();
    if (!job.pid) {
        /* Its own messages name the PC, and an app's log must not */
        int null = open("/dev/null", O_RDWR);
        prctl(PR_SET_PDEATHSIG, SIGTERM);
        signal(SIGTERM, SIG_DFL);
        signal(SIGPIPE, SIG_DFL);
        dup2(null, 0);
        if (!getenv("BIRD_MOONLIGHT_DEBUG")) {
            dup2(null, 1);
            dup2(null, 2);
        }
        if (pair[1] == 3)
            fcntl(3, F_SETFD, 0);
        else
            dup2(pair[1], 3);
        /* A 4096 bit key takes this processor many seconds, and hosts take either */
        setenv("CLIENT_KEY_ALGORITHM", "RSA", 1);
        setenv("CLIENT_KEY_PARAMETER", "2048", 1);
        setenv("SDL_GAMECONTROLLERCONFIG", controls_mapping((enum controls)set.controls), 1);
        execv(client, (char **)args);
        _exit(127);
    }
    close(pair[1]);
    job.fd = pair[0];
    watched[W_JOB].fd = job.fd;
    return job.pid > 0;
}

static void run_ends(int signal)
{
    watched[W_JOB].fd = -1;
    end_child(&job, signal);
}

/* Each handheld needs its own id: hosts refuse a second pairing with one that
 * they are still waiting for, and Moonlight's default is the same everywhere. */
static void identity(void)
{
    char path[512], tmp[520];
    unsigned char random[8];
    mkdir(keys, 0700);
    snprintf(path, sizeof(path), "%s/uniqueid.dat", keys);
    if (!access(path, F_OK) || errno != ENOENT || getrandom(random, 8, 0) != 8)
        return;
    snprintf(tmp, sizeof(tmp), "%s.new", path);
    FILE *f = fopen(tmp, "we");
    for (int i = 0; f && i < 8; i++)
        fprintf(f, "%02X", random[i]);
    /* Whole or not at all: it is made once and then kept for good. */
    bool ok = f && !fflush(f) && !fsync(fileno(f));
    if (f && !fclose(f) && ok)
        rename(tmp, path);
}

/* ---- Small screens ---- */

static bool gone(struct kit_event e) { return e.type == KIT_QUIT; }
static bool pressed(struct kit_event e, int button) { return e.type == KIT_PRESS && e.code == button; }

static const char *net_text(void)
{
    return net == NET_JOINING ? "Joining Wi-Fi..." :
           net == NET_NONE_SAVED ? "Set up Wi-Fi in Settings > Network > Wi-Fi" :
           net == NET_FAILED ? "Couldn't join Wi-Fi. X tries again" :
           net == NET_NO_WIFI ? "This system has no Wi-Fi" :
           net == NET_OFF ? "Wi-Fi is off" : NULL;
}

/* The existing failure result is enough to offer the Settings route. */
static bool net_guide(void)
{
    return net == NET_FAILED || net == NET_OFF;
}

static void net_list_status(const char *text)
{
    if (net_guide()) {
        kit_text(50, 366, 2, KIT_QUIET, text);
        kit_text_wrap(50, 388, KIT_W - 100, 2, KIT_QUIET, "Set up Wi-Fi in Settings > Network > Wi-Fi");
    } else {
#if KIT_NARROW
        kit_status_margin(text, 12);
#else
        kit_status(text);
#endif
    }
}

/* False: the person left with the exit chord. */
static bool say(const char *title, const char *text)
{
    kit_message(title, text);
    return !leaving;
}

static const char *trouble(const char *what)
{
    int stage = 0, error = 0;
    if (!strncmp(what, "failed connect", 14))
        return "The PC isn't responding. Make sure it's on and Sunshine is running.";
    if (!strncmp(what, "failed app", 10))
        return "That game isn't on the PC anymore. Reloading the list.";
    if (!strncmp(what, "failed start", 12))
        return "The PC couldn't start the game. Check the PC's screen for a message.";
    if (sscanf(what, "failed stream %d %d", &stage, &error) == 2)
        return "Connected to the PC, but no stream arrived. Allow Sunshine in the PC's firewall.";
    if (sscanf(what, "ended %d", &error) == 1 && error)
        return error == -100 ? "No video received. Allow Sunshine in the PC's firewall." :
               error == -103 ? "The PC can't stream protected content." :
               "The connection was lost. Press A on the game to resume.";
    return NULL;
}

/* ---- Pairing ---- */

static inline void pair_picture(const char *pin, const char *link, const char *local)
{
    kit_page("PAIR");
    int left = KIT_W < 720 ? 24 : 50;
    int wide = KIT_W < 720 ? KIT_W - 284 : 410;
    int qr = KIT_W - 240;
    int y = kit_text_wrap(left, 72 + (KIT_H-480)/2, wide, 2, KIT_TEXT, "On the PC, open Sunshine from the tray icon, or this page in a browser:");
    y = kit_text_wrap(left, y + 6, wide, 2, KIT_ACTIVE, local);
    y = kit_text_wrap(left, y + 6, wide, 2, KIT_TEXT, "Your browser will show a warning once. This is normal. Then select this handheld and enter:");
    kit_text(left, y + 20, 8, KIT_ACTIVE, pin);
    kit_qr(qr, 80 + (KIT_H-480)/2, 200, link);
    kit_text_wrap(qr, 290 + (KIT_H-480)/2, 220, 2, KIT_QUIET, "Or do it on your phone");
    kit_status("Waiting for the code...");
    kit_help("B STOP");
}

static bool pair(struct pc *pc)
{
    char pin[5], link[64], result[256] = "";
    unsigned random = 0;
    (void)!getrandom(&random, sizeof(random), 0);
    snprintf(pin, sizeof(pin), "%04u", random % 10000);
    snprintf(link, sizeof(link), "https://%s:%d/pin", pc->address, pc->port + 1);
    if (!run(pc, "pair", NULL, pin))
        return false;

    char local[64];
    snprintf(local, sizeof(local), "https://localhost:%d/pin", pc->port + 1);
    pair_picture(pin, link, local);

    bool ok = false, stop = false;
    while (!ok && !stop && !*result) {
        struct kit_event e = kit_wait_press(-1);
        char *line;
        if (gone(e) || pressed(e, KIT_B))
            stop = true;
        while ((line = next_line(&job))) {
            if (!strcmp(line, "paired"))
                ok = true;
            else if (!strncmp(line, "failed", 6))
                snprintf(result, sizeof(result), "%s", line);
        }
        if (watched[W_JOB].fd < 0 && !ok && !*result)
            snprintf(result, sizeof(result), "failed");
    }
    run_ends(ok ? 0 : SIGTERM);
    if (ok) {
        pc->known = true;
        pc_mac(pc->address, pc->mac);
        save(pc);
        return true;
    }
    /* The PC would otherwise still wait for this one and refuse the next */
    if (run(pc, "unpair", NULL, NULL)) {
        for (int i = 0; i < 20 && watched[W_JOB].fd >= 0; i++)
            if (gone(kit_wait(100)))
                break;
        run_ends(SIGTERM);
    }
    if (!stop)
        say("NOT PAIRED", strstr(result, "connect") ? trouble("failed connect") :
            "The code was wrong or came too late. Try again for a new one.");
    return false;
}

/* ---- The stream ---- */

static void on_leave(int signal)
{
    (void)signal;
    leaving = 1;
}

static void catch_leave(void)
{
    struct sigaction action = { .sa_handler = on_leave };
    sigaction(SIGTERM, &action, NULL);
    sigaction(SIGINT, &action, NULL);
    sigaction(SIGHUP, &action, NULL);
}

/* White letters over the picture. NULL takes them away. */
static void notice(const char *text)
{
    static int file = -1;
    /* The live network readings can take two lines on the SP. The KMS
     * notice plane holds up to 64 rows. */
    enum { MAX_NOTICE_H = KIT_W == 640 ? NOTICE_H + 22 : NOTICE_H };
    static uint8_t mask[KIT_W * MAX_NOTICE_H];
    if (text) {
        int h = NOTICE_H;
        int w = (kit_text_width(text, 2) + 32) & ~1;
        if (w > KIT_W) {
            w = KIT_W;
            h = MAX_NOTICE_H;
        }
        kit_fill(0, 0, KIT_W, h, 0);
        if (h > NOTICE_H)
            kit_text_wrap(16, 8, w - 32, 2, 0xffffff, text);
        else
            kit_text_cut(16, 8, w - 16, 2, 0xffffff, text);
        const uint32_t *pixels = kit_canvas();
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++)
                mask[y * w + x] = (uint8_t)pixels[y * KIT_W + x];
        if (file < 0)
            file = memfd_create("notice", MFD_CLOEXEC);
        if (pwrite(file, mask, (size_t)w * h, 0) == w * h)
            dprintf(job.fd, "notice %d %d /proc/%d/fd/%d\n", w, h, getpid(), file);
    } else
        dprintf(job.fd, "notice\n");
}

struct sums { unsigned seconds, shown, dropped, lost, repaired; uint64_t host, receive, wait, decode, display, rtt; unsigned worst; };

static void add(struct sums *t, const struct second *s)
{
    t->seconds++;
    t->shown += s->shown;
    t->dropped += s->dropped;
    t->lost += s->lost;
    t->repaired += s->repaired;
    t->rtt += s->rtt_ms;
    t->host += (uint64_t)s->host_us * s->shown;
    t->receive += (uint64_t)s->receive_us * s->shown;
    t->wait += (uint64_t)s->wait_us * s->shown;
    t->decode += (uint64_t)s->decode_us * s->shown;
    t->display += (uint64_t)s->display_us * s->shown;
    if (s->worst_us > t->worst)
        t->worst = s->worst_us;
}

/* For measuring: numbers only, no names. */
static void report(const struct sums *t)
{
    unsigned n = t->shown ? t->shown : 1;
    if (t->seconds)
        printf("stream seconds=%u pictures=%u dropped=%u lost=%u repaired=%u rtt_ms=%u host_us=%u receive_us=%u wait_us=%u "
               "decode_us=%u display_us=%u worst_us=%u\n", t->seconds, t->shown, t->dropped, t->lost, t->repaired,
               (unsigned)(t->rtt / t->seconds), (unsigned)(t->host / n), (unsigned)(t->receive / n), (unsigned)(t->wait / n),
               (unsigned)(t->decode / n), (unsigned)(t->display / n), t->worst);
    fflush(stdout);
}

/* From "started" to its end. The panel and the buttons are the client's. */
static void watch_stream(char *result, size_t size)
{
    struct judge j = { 0 };
    struct second s = { 0 };
    struct sums total = { 0 };
    enum verdict shown = ALL_WELL;
    int dbm = 0, mhz = 0;
    bool poor = false;

    kit_close();
    catch_leave();
    wifi_power_save(false);
    notice("PRESS START + SELECT + L1 + R1 TO EXIT");
    for (;;) {
        struct pollfd file = { job.fd, POLLIN, 0 };
        char *line;
        if (leaving)
            kill(job.pid, SIGTERM);
        if (poll(&file, 1, 2000) < 0 && errno != EINTR)
            break;
        if (file.revents && !more(&job))
            break;
        while ((line = next_line(&job))) {
            if (!strncmp(line, "ended", 5) || !strncmp(line, "failed", 6))
                snprintf(result, size, "%s", line);
            else if (!strncmp(line, "connection ", 11))
                poor = !strcmp(line + 11, "poor");
            else if (second_parse(&s, line)) {
                char text[96];
                add(&total, &s);
                if (total.seconds % 5 == 1)
                    wifi_signal(&dbm, &mhz);
                /* Moonlight's own measure sees gaps that a second's sum hides */
                if (poor && !s.lost)
                    s.lost = 1;
                enum verdict v = judge(&j, &s, dbm, mhz, FPS);
                if (set.details && v == ALL_WELL) {
                    unsigned delay = s.host_us + s.rtt_ms * 500 + s.total_us;
                    snprintf(text, sizeof(text), kit_word("%u MS   %u FPS   NET %u   DECODE %u.%u   LOST %u   %d DBM"), delay / 1000,
                             s.shown, s.rtt_ms, s.decode_us / 1000, s.decode_us / 100 % 10, s.lost, dbm);
                    notice(text);
                } else if (v != shown || total.seconds == 5)
                    notice(v == ALL_WELL ? NULL : verdict_text[v]);
                shown = v;
            }
        }
    }
    end_child(&job, SIGTERM);
    watched[W_JOB].fd = -1;
    wifi_power_save(true);
    report(&total);
    if (!leaving && !kit_open(0))
        leaving = 1;
}

/* Waits for what isn't there yet, wakes the PC, and starts. A press is never lost
 * because Wi-Fi was still joining. False: leave the app. */
static bool play(struct pc *pc, const char *app)
{
    char name[sizeof(pc->last)], result[256] = "", id[sizeof(pc->id)];
    int64_t began = kit_now(), woke = 0;
    const char *said = NULL;
    bool started = false, guide = false;

    snprintf(name, sizeof(name), "%s", app);
    snprintf(id, sizeof(id), "%s", pc->id);
    snprintf(pc->last, sizeof(pc->last), "%s", name);
    save(pc);
    kit_page(name);
    kit_help("B STOP");
    for (;;) {
        const char *text = net_text();
        if (!text && !pc->answers) {
            if (kit_now() - began > 3000 && kit_now() - woke > 5000 && *pc->mac) {
                pc_wake(pc->mac);
                woke = kit_now();
            }
            text = woke ? "Waking the PC..." : "Looking for the PC...";
            if (kit_now() - began > 90000 || (none && !*pc->mac && kit_now() - began > 15000))
                return say("NO ANSWER", trouble("failed connect"));
        } else if (!text) {
            if (job.pid <= 0) {
                look_ends();
                if (!run(pc, "stream", name, NULL))
                    return say("NOT STARTED", "Moonlight couldn't be started.");
            }
            text = "Starting the stream...";
        }
        if (text != said)
            kit_text_center(220, 2, KIT_BACK, said ? said : ""), kit_text_center(220, 2, KIT_TEXT, text);
        said = text;
        if (guide != net_guide()) {
            guide = net_guide();
            kit_text_center(246, 2, guide ? KIT_TEXT : KIT_BACK, "Set up Wi-Fi in Settings > Network > Wi-Fi");
        }

        struct kit_event e = kit_wait_press(net == NET_UP && !pc->answers ? 1000 : -1);
        char *line;
        if (gone(e) || pressed(e, KIT_B)) {
            run_ends(SIGTERM);
            look(false);
            return !gone(e);
        }
        if (pressed(e, KIT_X) && net == NET_FAILED) {
            net = NET_JOINING;
            wifi_begin();
        }
        while (!started && (line = next_line(&job))) {
            if (!strcmp(line, "started"))
                started = true;
            else if (!strncmp(line, "failed", 6) || !strcmp(line, "unpaired") || !strncmp(line, "ended", 5))
                snprintf(result, sizeof(result), "%s", line);
        }
        if (started || *result || (job.pid > 0 && watched[W_JOB].fd < 0))
            break;
    }
    if (started)
        watch_stream(result, sizeof(result));
    else
        run_ends(SIGTERM);
    if (leaving)
        return false;
    look(false);
    if (!strcmp(result, "unpaired")) {
        pc->known = false;
        if (!pair(pc))
            return !leaving;
        return play(pc, name);
    }
    const char *text = trouble(result);
    if (!text && !started)
        text = "The stream didn't start.";
    return text ? say(started ? "STREAM ENDED" : "NOT STARTED", text) : true;
}

/* ---- One PC's games ---- */

static struct pc *open_pc;

static const char *app_label(void *data, int row) { (void)data; return open_pc->app[row].name; }
static const char *app_value(void *data, int row)
{
    (void)data;
    return open_pc->app[row].running ? "RUNNING" : NULL;
}

static struct pc_app *running(struct pc *pc)
{
    for (int i = 0; i < pc->apps; i++)
        if (pc->app[i].running)
            return &pc->app[i];
    return NULL;
}

/* Ends what runs on the PC. */
static bool close_game(struct pc *pc)
{
    bool ok = false;
    if (!run(pc, "quit", NULL, NULL))
        return false;
    kit_status("Closing it on the PC...");
    while (watched[W_JOB].fd >= 0) {
        struct kit_event e = kit_wait_press(-1);
        if (gone(e) || pressed(e, KIT_B))
            break;
    }
    int status = 1;
    if (watched[W_JOB].fd < 0 && waitpid(job.pid, &status, 0) == job.pid)
        job.pid = 0;
    ok = WIFEXITED(status) && !WEXITSTATUS(status);
    run_ends(SIGTERM);
    if (ok)
        for (int i = 0; i < pc->apps; i++)
            pc->app[i].running = false;
    return ok;
}

static bool pc_screen(struct pc *pc)
{
    struct kit_list rows = { .label = app_label, .value = app_value };
    static struct pc fresh;
    bool redraw = true, asked = false, moved = false;
    open_pc = pc;

    for (;;) {
        /* The list from last time is up at once. The PC's own replaces it. */
        if (!asked && pc->answers && job.pid <= 0) {
            asked = run(pc, "list", NULL, NULL);
            fresh.apps = 0;
        }
        if (redraw) {
            kit_page(pc->name);
            for (int i = 0; !moved && i < pc->apps; i++)
                if (!strcmp(pc->app[i].name, pc->last))
                    rows.selected = i;
            for (int i = 0; !moved && i < pc->apps; i++)
                if (pc->app[i].running)
                    rows.selected = i;
            rows.count = pc->apps;
            if (rows.selected >= rows.count)
                rows.selected = rows.count ? rows.count - 1 : 0;
            rows.rows = net_guide() ? 6 : 7;
            if (rows.count)
                kit_list_draw(&rows);
            const char *text = net == NET_FAILED ? "Couldn't join Wi-Fi" : net_text();
            net_list_status(text ? text : !pc->answers ? (*pc->mac ? "PC asleep? Press A to wake it" : "Looking for the PC...") :
                            !pc->apps ? "Loading games..." : "");
            kit_help(running(pc) ? "A PLAY   X CLOSE THE GAME   B BACK" : "A PLAY   B BACK");
            redraw = false;
        }
        struct kit_event e = kit_wait_press(-1);
        char *line;
        if (gone(e))
            return false;
        while ((line = next_line(&job))) {
            int id, runs, at = 0;
            if (sscanf(line, "app %d %d %n", &id, &runs, &at) == 2 && at && fresh.apps < MAX_APPS) {
                struct pc_app *app = &fresh.app[fresh.apps++];
                app->id = id;
                app->running = runs;
                snprintf(app->name, sizeof(app->name), "%s", line + at);
            } else if (!strcmp(line, "unpaired")) {
                run_ends(0);
                pc->known = false;
                if (!pair(pc))
                    return !leaving;
                asked = false;
                redraw = true;
            }
        }
        if (job.pid > 0 && watched[W_JOB].fd < 0) {
            run_ends(0);
            if (fresh.apps) {
                char on[80] = "";
                bool changed = fresh.apps != pc->apps;
                if (rows.selected < pc->apps)
                    snprintf(on, sizeof(on), "%s", pc->app[rows.selected].name);
                for (int i = 0; !changed && i < pc->apps; i++)
                    changed = pc->app[i].id != fresh.app[i].id || strcmp(pc->app[i].name, fresh.app[i].name);
                pc->apps = fresh.apps;
                memcpy(pc->app, fresh.app, sizeof(pc->app));
                for (int i = 0; i < pc->apps; i++)
                    if (!strcmp(pc->app[i].name, on))
                        rows.selected = i;
                if (changed)
                    save(pc);
            }
            redraw = true;
        }
        if (e.type == KIT_POSTED) {
            redraw = true;
            continue;
        }
        if (pressed(e, KIT_B)) {
            run_ends(SIGTERM);
            return true;
        }
        if (kit_list_event(&rows, e)) {
            moved = true;
            continue;
        }
        if (e.type != KIT_PRESS || !pc->apps)
            continue;
        struct pc_app *busy = running(pc);
        if (e.code == KIT_A || (e.code == KIT_X && busy)) {
            struct pc_app app = pc->app[rows.selected];
            run_ends(SIGTERM);
            /* A PC runs one game at a time, and asking for another would show the first */
            if (e.code == KIT_X || (busy && busy->id != app.id)) {
                char text[200];
                snprintf(text, sizeof(text), "%s is running on the PC. What isn't saved there is lost.", busy->name);
                if (kit_confirm("CLOSE THE GAME?", text, "CLOSE IT", "KEEP IT")) {
                    if (!close_game(pc))
                        say("STILL RUNNING", "The PC couldn't close the game.");
                    else if (e.code == KIT_A && !play(pc, app.name))
                        return false;
                }
            } else if (!play(pc, app.name))
                return false;
            if (leaving)
                return false;
            asked = false;
            moved = false;
            redraw = true;
        }
    }
}

/* ---- The first page ---- */

enum row { R_ADDRESS, R_PICTURE, R_CONTROLS, R_DETAILS, R_HELP, FIXED };

static const char *row_label(void *data, int row)
{
    static const char *const names[] = { "ADD A PC BY ADDRESS", "PICTURE", "BUTTONS", "SHOW THE DELAY", "HELP" };
    (void)data;
    return row < count ? list[row].name : names[row - count];
}

static const char *row_value(void *data, int row)
{
    (void)data;
    if (row < count)
        return list[row].answers ? (list[row].known ? "READY" : "NEW") : net == NET_UP ? "NO ANSWER" : NULL;
    row -= count;
    return row == R_PICTURE ? pictures[set.picture].name : row == R_CONTROLS ? control_names[set.controls] :
           row == R_DETAILS ? (set.details ? "ON" : "OFF") : NULL;
}

static const char *const help_text[] = {
    "Install Sunshine on your PC (free). PCs on the same network are found automatically.",
    "START + SELECT + L1 + R1 leaves the stream. The game keeps running on the PC until you close it here.",
    "Hold START for a second to use the left stick as a mouse and A to click. Hold it again to switch back.",
    "BUTTONS: BY LABEL matches the letters. BY POSITION makes the bottom button A, like an Xbox controller. RACING uses the right stick for gas and brake.",
    "For the least delay, connect the PC to the router with a cable and use 5 GHz Wi-Fi on the handheld.",
};

static bool help(void)
{
    kit_page("HELP");
    int y = 70 + (KIT_H-480)/2, margin = KIT_W < 720 ? 12 : 50;
    int gap = KIT_W < 720 ? 4 : 10;
    for (size_t i = 0; i < sizeof(help_text) / sizeof(*help_text); i++)
        y = kit_text_wrap(margin, y, KIT_W - 2 * margin, 2, KIT_TEXT, help_text[i]) + gap;
    kit_help("B BACK");
    for (;;) {
        struct kit_event e = kit_wait_press(-1);
        if (gone(e))
            return false;
        if (pressed(e, KIT_B) || pressed(e, KIT_A))
            return true;
    }
}

static bool open_or_pair(struct pc *pc)
{
    if (!pc->known) {
        if (!pc->answers)
            return say(pc->name, trouble("failed connect"));
        if (!pair(pc))
            return !leaving;
    }
    return pc_screen(pc);
}

int main(void)
{
    const char *h = getenv("BIRD_HOME"), *app = getenv("BIRD_APP"), *other = getenv("BIRD_MOONLIGHT_CLIENT");
    snprintf(home, sizeof(home), "%s", h ? h : ".");
    snprintf(keys, sizeof(keys), "%s/keys", home);
    snprintf(pcs, sizeof(pcs), "%s/pcs", home);
    if (other)
        snprintf(client, sizeof(client), "%s", other);
    else
        snprintf(client, sizeof(client), "%s/bin/moonlight", app ? app : ".");
    settings(false);
    identity();
    count = pc_load_all(pcs, list, MAX_PCS);

    if (!kit_open(0))
        return 1;
    for (int i = 0; i < WATCHED; i++)
        watched[i] = (struct pollfd){ .fd = -1, .events = POLLIN };
    kit_watch(watched, WATCHED, ready, NULL);
    wifi_ask_on("PC GAMES");
    wifi_begin();

    struct kit_list rows = { .label = row_label, .value = row_value };
    /* With one PC there is nothing to choose, so its games come first. */
    bool stay = count != 1 || pc_screen(&list[0]), redraw = true;
    int seen = count;
    while (stay) {
        if (redraw) {
            /* A PC that turned up moves the rows. The highlight stays on its own. */
            if (count > seen && rows.selected >= seen && seen)
                rows.selected += count - seen;
            else if (count > seen && !seen)
                rows.selected = 0;
            seen = count;
            rows.count = count + FIXED;
            kit_page("MOONLIGHT");
            rows.rows = net_guide() ? 6 : 7;
            kit_list_draw(&rows);
            const char *text = net_text();
            net_list_status(text ? text : count ? "" : none ? "No PC found. Is Sunshine running on it?" : "Looking for your PC...");
            kit_help(rows.selected < count && list[rows.selected].known ? "A OPEN   X REFRESH   Y FORGET   B EXIT" :
                     "A OPEN   X REFRESH   B EXIT");
            redraw = false;
        }
        struct kit_event e = kit_wait_press(-1);
        if (gone(e) || pressed(e, KIT_B))
            break;
        if (e.type == KIT_POSTED) {
            redraw = true;
            continue;
        }
        if (kit_list_event(&rows, e)) {
            kit_help(rows.selected < count && list[rows.selected].known ? "A OPEN   X REFRESH   Y FORGET   B EXIT" :
                     "A OPEN   X REFRESH   B EXIT");
            continue;
        }
        if (e.type != KIT_PRESS)
            continue;
        struct pc *pc = rows.selected < count ? &list[rows.selected] : NULL;
        redraw = true;
        if (e.code == KIT_X) {
            if (net == NET_FAILED) {
                net = NET_JOINING;
                wifi_begin();
            } else
                look(true);
        } else if (e.code == KIT_Y && pc && pc->known) {
            if (kit_confirm("FORGET THIS PC?", "A new code is needed to connect again.", "FORGET", "KEEP")) {
                if (pc->answers && run(pc, "unpair", NULL, NULL)) {
                    for (int i = 0; i < 20 && watched[W_JOB].fd >= 0; i++)
                        kit_wait(100);
                    run_ends(SIGTERM);
                }
                pc_forget(pcs, pc);
                memmove(pc, pc + 1, (size_t)(&list[count] - (pc + 1)) * sizeof(*pc));
                seen = --count;
                look(false);
            }
        } else if (e.code != KIT_A)
            redraw = false;
        else if (pc)
            stay = open_or_pair(pc);
        else switch (rows.selected - count) {
        case R_ADDRESS: {
            char address[40] = "";
            struct pc typed = { .port = PC_PORT };
            if (kit_ask("THE PC'S ADDRESS", "Four numbers, such as 192.168.1.20", address, sizeof(address), 0) && *address) {
                char *port = strchr(address, ':');
                if (port) {
                    *port++ = 0;
                    typed.port = atoi(port);
                }
                snprintf(typed.address, sizeof(typed.address), "%.15s", address);
                /* It joins the list only when it answers, so a typing mistake leaves nothing behind */
                int before = count;
                bool there = false;
                if (count < MAX_PCS) {
                    list[count++] = typed;
                    look(false);
                    count = before;
                    kit_page("MOONLIGHT");
                    kit_text_center(220, 2, KIT_TEXT, "Asking the PC...");
                    for (int64_t end = kit_now() + 3000; kit_now() < end && !there && stay;) {
                        stay = !gone(kit_wait(200));
                        for (int i = 0; i < count; i++)
                            if (!strcmp(list[i].address, typed.address) && list[i].answers) {
                                there = true;
                                rows.selected = i;
                            }
                    }
                }
                seen = count;
                if (stay && !there)
                    stay = say("NO ANSWER", trouble("failed connect"));
                else if (stay)
                    stay = open_or_pair(&list[rows.selected]);
            }
            break;
        }
        case R_PICTURE:
            set.picture = (set.picture + 1) % 3;
            settings(true);
            break;
        case R_CONTROLS:
            set.controls = (set.controls + 1) % CONTROLS;
            settings(true);
            break;
        case R_DETAILS:
            set.details = !set.details;
            settings(true);
            break;
        case R_HELP:
            stay = help();
            break;
        }
    }
    run_ends(SIGTERM);
    look_ends();
    /* Closing its input is how bird-phone is told to turn Wi-Fi off. */
    if (wifi.in >= 0)
        close(wifi.in);
    if (wifi.pid > 0)
        waitpid(wifi.pid, NULL, 0);
    if (!leaving)
        kit_close();
    return 0;
}
