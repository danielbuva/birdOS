/* One Pulse connection for a read or an ordered gain change. The caller
 * owns the jack and key updates. Standby reads settings under the same lock.
 * No args inspects. A key supplies the percentage, boot adds "boot"
 * to preserve mute, a restore supplies the observed output and lease.
 * Standby remembers an audible output before muting that same index.
 * Resolve the default again after writing. Mutate only by server index.
 * release has the service let go of the sound chip, for a program that plays straight
 * to it (apps/player). The next stream opens it again.
 * silence LIST ends the sound of the programs in a list of process numbers, for a port
 * that closes behind the menu (bird-behind.h). The mute goes with their streams, so
 * nobody has to take it back and the menu keeps its own sounds.
 * restore TOKEN looks after the sound of the game that opens under that token, and hands
 * over to bird-volume.sh when something has to change (in_order). */
#include <pulse/pulseaudio.h>
#include <sound/asound.h>
#include <errno.h>
#include <fcntl.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/stat.h>

#ifndef ROOT /* tests only */
#define ROOT ""
#endif
#define STANDBY ROOT "/run/bird/standby.state"

struct sink {
    char name[256], id[544];
    uint32_t index;
    unsigned channels;
    int percent;
    bool muted;
};

static pa_mainloop *loop;
static pa_context *context;

static bool complete(pa_operation *op)
{
    if (!op)
        return false;
    while (pa_operation_get_state(op) == PA_OPERATION_RUNNING)
        if (pa_mainloop_iterate(loop, 1, NULL) < 0 ||
            pa_context_get_state(context) != PA_CONTEXT_READY) {
            pa_operation_cancel(op);
            break;
        }
    bool ok = pa_operation_get_state(op) == PA_OPERATION_DONE;
    pa_operation_unref(op);
    return ok;
}

static void snapshot(pa_context *c, const pa_sink_info *i, int end, void *data)
{
    struct sink *s = data;
    (void)c;
    if (end < 0) {
        s->channels = 0;
        return;
    }
    if (end || !i || !i->name || !*i->name || i->index == PA_INVALID_INDEX ||
        !strcmp(i->name, "auto_null") || *i->name == '@' || !pa_cvolume_valid(&i->volume))
        return;
    const char *port = i->active_port ? i->active_port->name : "";
    if (!port || strlen(i->name) >= sizeof(s->name) ||
        snprintf(s->id, sizeof(s->id), "%u:%s:%s", i->index, i->name, port) >= (int)sizeof(s->id) ||
        strpbrk(s->id, " \t\r\n"))
        return;
    strcpy(s->name, i->name);
    s->index = i->index;
    s->channels = i->volume.channels;
    s->muted = i->mute;
    s->percent = ((uint64_t)i->volume.values[0] * 100 + PA_VOLUME_NORM / 2) / PA_VOLUME_NORM;
    /* Match pactl's integer percentage conversion. Allow one Pulse unit
     * of float conversion error. A rounded display value alone could
     * hide a louder channel or a nonzero gain at 0%. */
    uint64_t level = (uint64_t)s->percent * PA_VOLUME_NORM / 100;
    for (unsigned j = 0; j < s->channels; j++) {
        uint64_t v = i->volume.values[j];
        if ((level == 0 && v) || v + 1 < level || v > level + 1) {
            s->percent = -1;
            break;
        }
    }
}

/* The output a wake restores when another one is in use by then. */
static uint32_t only = PA_INVALID_INDEX;

static bool current(struct sink *s)
{
    s->channels = 0;
    return complete(only == PA_INVALID_INDEX ?
                    pa_context_get_sink_info_by_name(context, "@DEFAULT_SINK@", snapshot, s) :
                    pa_context_get_sink_info_by_index(context, only, snapshot, s)) && s->channels;
}

static void done(pa_context *c, int success, void *data)
{
    (void)c;
    *(bool *)data = success != 0;
}

/* The rules of live_request in bird-volume.sh. A Pulse reply can arrive
 * after the owner disarmed, replaced or left its lease, and the crash
 * guard can still hold the file of a dead owner. */
static bool live(const char *lease)
{
    static const char dir[] = "/run/bird/content-runner-";
    char text[256], head[128], stat[1024], *tail, state;
    unsigned long long start, now;
    int pid, end = 0, fd;
    if (strncmp(lease, dir, sizeof(dir) - 1) ||
        sscanf(lease + sizeof(dir) - 1, "%*8[0-9a-f]-%d-%llu.state%n", &pid, &start, &end) != 2 ||
        !end || lease[sizeof(dir) - 1 + end])
        return false;
    if ((fd = open(lease, O_RDONLY | O_CLOEXEC | O_NOFOLLOW)) < 0)
        return false;
    ssize_t n = read(fd, text, sizeof(text) - 1);
    close(fd);
    if (n <= 0)
        return false;
    text[n] = 0;
    const char *owner = !strncmp(text, "version=3\n", 10) ? text + 10 :
                        !strncmp(text, "version=2\narmed=1\n", 18) ? text + 18 : "";
    int size = snprintf(head, sizeof(head), "session_token=%.*s\n",
                        (int)(strlen(lease) - sizeof(dir) + 1 - strlen(".state")), lease + sizeof(dir) - 1);
    if (size >= (int)sizeof(head) || strncmp(owner, head, size))
        return false;
    snprintf(head, sizeof(head), "/proc/%d/stat", pid);
    if ((fd = open(head, O_RDONLY | O_CLOEXEC)) < 0)
        return false;
    n = read(fd, stat, sizeof(stat) - 1);
    close(fd);
    if (n <= 0)
        return false;
    stat[n] = 0;
    return (tail = strrchr(stat, ')')) &&
           sscanf(tail, ") %c %*d %*d %*d %*d %*d %*u %*u %*u %*u %*u %*u %*u %*d %*d "
                        "%*d %*d %*d %*d %llu", &state, &now) == 2 &&
           state != 'Z' && now == start;
}

static bool allowed(const char *lease)
{
    if (lease && !strcmp(lease, STANDBY)) {
        /* The wake owner held this exact snapshot before waiting for
         * a key or a Pulse reply. A second close invalidates it. */
        struct stat a, b;
        return !fstat(STDIN_FILENO, &a) && !stat(STANDBY, &b) &&
               S_ISREG(a.st_mode) && a.st_dev == b.st_dev && a.st_ino == b.st_ino;
    }
    return (!lease || !*lease || live(lease)) &&
           access(STANDBY, F_OK) < 0 && errno == ENOENT;
}

/* Empty keys defer to a lower priority. Malformed values do not. */
static int percentage(const char *v)
{
    if (!*v)
        return -1;
    int n = 0;
    for (; *v; v++) {
        if (*v < '0' || *v > '9')
            return -2;
        n = n * 10 + (*v - '0');
        if (n > 100)
            return -2;
    }
    return n;
}

/* Retain the writer lock until this bounded helper exits. */
static bool join_volume(void)
{
    int lock = open(ROOT "/run/bird/volume.lock", O_WRONLY | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600);
    return lock >= 0 && !flock(lock, LOCK_EX) && allowed(STANDBY);
}

/* Mirror saved_volume's last value per key and system/local/global
 * precedence. No first-use defaults: below 0 without a proper level. */
static int saved_level(bool waking)
{
    FILE *f = fopen(ROOT "/storage/.config/system/configs/system.cfg", "re");
    if (!f)
        return -1;
    static const char *const keys[] = { "system.audio.volume", "audio.volume", "global.audio.volume" };
    int level[] = { -1, -1, -1 };
    size_t size = 0;
    char *line = NULL;
    ssize_t n;
    while ((n = getline(&line, &size, f)) > 0) {
        if (memchr(line, 0, n)) {
            if (waking)
                continue;
            break;
        }
        if (line[n - 1] == '\n')
            line[--n] = 0;
        char *v = strchr(line, '=');
        if (!v)
            continue;
        *v++ = 0;
        for (unsigned i = 0; i < sizeof(keys) / sizeof(*keys); i++) {
            if (strcmp(line, keys[i]))
                continue;
            level[i] = percentage(v);
            break;
        }
    }
    free(line);
    bool ok = n < 0 && feof(f) && !ferror(f);
    fclose(f);
    if (ok)
        for (unsigned i = 0; i < sizeof(level) / sizeof(*level); i++)
            if (level[i] != -1)
                return level[i];
    return -1;
}

/* The wake worker already has a bounded lifetime. Join any pending key
 * before reading its result, and hold the lock until process exit.
 * With no usable setting, restore 50 as bird-volume.sh does. No writes on wake. */
static int wake_level(void)
{
    if (!join_volume())
        return -1;
    int level = saved_level(true);
    return level < 0 ? 50 : level;
}

static bool apply(struct sink *s, int percent, const char *lease, bool boot)
{
    struct sink after;
    if (!allowed(lease))
        return false;
    if (s->percent != percent) {
        pa_cvolume gain;
        pa_cvolume_set(&gain, s->channels, (unsigned)percent * PA_VOLUME_NORM / 100);
        bool ok = false;
        if (!complete(pa_context_set_sink_volume_by_index(context, s->index, &gain, done, &ok)) ||
            !ok || !current(&after) || strcmp(s->id, after.id) || after.percent != percent)
            return false;
        s = &after;
    }
    if (boot || !s->muted)
        return true;
    bool ok = false;
    return allowed(lease) &&
           complete(pa_context_set_sink_mute_by_index(context, s->index, false, done, &ok)) && ok;
}

enum { PROGRAMS = 256, STREAMS = 32 };
static struct { int pids[PROGRAMS], count; uint32_t clients[PROGRAMS], streams[STREAMS]; int known, found; } port;

static bool ports_own(const pa_proplist *properties)
{
    const char *pid = pa_proplist_gets(properties, PA_PROP_APPLICATION_PROCESS_ID);
    for (int i = 0; pid && i < port.count; i++)
        if (atoi(pid) == port.pids[i])
            return true;
    return false;
}

static void client(pa_context *c, const pa_client_info *i, int end, void *data)
{
    (void)c;
    (void)data;
    if (!end && i && port.known < PROGRAMS && ports_own(i->proplist))
        port.clients[port.known++] = i->index;
}

static void stream(pa_context *c, const pa_sink_input_info *i, int end, void *data)
{
    (void)c;
    (void)data;
    if (end || !i || port.found == STREAMS)
        return;
    bool own = ports_own(i->proplist);
    for (int k = 0; k < port.known; k++)
        own |= port.clients[k] == i->client;
    if (own)
        port.streams[port.found++] = i->index;
}

static bool silence(const char *list)
{
    FILE *f = fopen(list, "re");
    while (f && port.count < PROGRAMS && fscanf(f, "%d", &port.pids[port.count]) == 1)
        port.count++;
    if (f)
        fclose(f);
    bool ok = port.count && complete(pa_context_get_client_info_list(context, client, NULL)) &&
              complete(pa_context_get_sink_input_info_list(context, stream, NULL));
    for (int i = 0; i < port.found; i++) {
        bool muted = false;
        ok &= complete(pa_context_set_sink_input_mute(context, port.streams[i], true, done, &muted)) && muted;
    }
    return ok;
}

static bool joined(void)
{
    loop = pa_mainloop_new();
    if (!loop || !(context = pa_context_new(pa_mainloop_get_api(loop), "bird-volume")) ||
        pa_context_connect(context, NULL, PA_CONTEXT_NOAUTOSPAWN, NULL) < 0)
        return false;
    while (pa_context_get_state(context) != PA_CONTEXT_READY)
        if (!PA_CONTEXT_IS_GOOD(pa_context_get_state(context)) ||
            pa_mainloop_iterate(loop, 1, NULL) < 0)
            return false;
    return true;
}

/* A switch of the codec: 1 on, 0 off, -1 when nothing says. */
static int codec_switch(int card, int interface, const char *name)
{
    struct snd_ctl_elem_value v = { .id.iface = interface };
    snprintf((char *)v.id.name, sizeof(v.id.name), "%s", name);
    return ioctl(card, SNDRV_CTL_IOCTL_ELEM_READ, &v) < 0 ? -1 : !!v.value.integer.value[0];
}

/* bird-volume.sh checks the sound beside every game that opens, with a shell and five
 * programs in the moment when the game needs the processor most. Nearly always nothing
 * has to change. So look here first, by its rules, and write its line in the log. This
 * changes nothing, so it needs neither the lock nor the game's lease. */
static bool in_order(void)
{
    int percent = saved_level(false), card = open(ROOT "/dev/snd/controlC0", O_RDONLY | O_CLOEXEC);
    if (percent < 0 || card < 0)
        return false;
    int jack = codec_switch(card, SNDRV_CTL_ELEM_IFACE_CARD, "Headphone Jack");
    int speaker = codec_switch(card, SNDRV_CTL_ELEM_IFACE_MIXER, "Speaker Switch");
    struct sink s;
    if (jack < 0 || speaker != !jack || !joined() || !current(&s) || s.muted || s.percent != percent)
        return false;
    printf("Bird audio restore jack=%s speaker=%s route=unchanged desired_volume=%d current_volume=%d "
           "volume=unchanged mute=no mute_action=unchanged\n",
           jack ? "on" : "off", speaker ? "on" : "off", percent, s.percent);
    return true;
}

int main(int argc, char **argv)
{
    if (argc == 3 && !strcmp(argv[1], "restore")) {
        alarm(2);
        if (in_order())
            return 0;
        alarm(0);
        /* timeout ends all that the script started when the game's owner ends this. */
        execl(ROOT "/usr/bin/timeout", "timeout", "--signal=TERM", "--kill-after=1s", "3s",
              ROOT "/flash/bird/bird-volume.sh", "restore", argv[2], NULL);
        return 127;
    }
    bool inspect = argc == 2 && !strcmp(argv[1], "audible");
    bool mute = argc == 3 && !strcmp(argv[1], "mute");
    bool wake = argc == 3 && !strcmp(argv[1], "wake");
    bool release = argc == 2 && !strcmp(argv[1], "release");
    bool quiet = argc == 3 && !strcmp(argv[1], "silence");
    int percent = 0;
    if (argc > 1 && !inspect && !mute && !wake && !release && !quiet) {
        if (argc > 4 || (argc == 3 && strcmp(argv[2], "boot")) ||
            (argc == 4 && !strcmp(argv[3], STANDBY)) ||
            strlen(argv[1]) > 3 || (percent = percentage(argv[1])) < 0)
            return 2;
    }
    alarm(2);
    if (wake && (percent = wake_level()) < 0)
        return 1;
    if (!joined())
        return 1;
    if (quiet)
        return !silence(argv[2]);
    struct sink s;
    if (!current(&s))
        return 1;
    if (release) {
        bool ok = false;
        return !complete(pa_context_suspend_sink_by_index(context, s.index, 1, done, &ok)) || !ok;
    }
    if (inspect) {
        /* An admitted restore may still be releasing mute. Only this
         * ambiguous observation needs to join it. Never delay a mute of
         * an already audible route behind an unrelated volume writer. */
        if (s.muted) {
            struct sink after;
            if (!allowed(STANDBY) || !join_volume() || !current(&after) ||
                after.muted || strcmp(s.id, after.id) || !allowed(STANDBY))
                return 1;
        }
        return fputs(s.id, stdout) < 0;
    }
    if (mute) {
        bool ok = false;
        return s.muted || strcmp(s.id, argv[2]) || !allowed(STANDBY) ||
               !complete(pa_context_set_sink_mute_by_index(context, s.index, true, done, &ok)) || !ok;
    }
    if (wake) {
        /* A headset came meanwhile: what standby muted is still its to
         * release, or the speaker is silent once the headset goes. */
        if (strcmp(s.id, argv[2])) {
            only = (uint32_t)strtoul(argv[2], NULL, 10);
            if (only == PA_INVALID_INDEX || !current(&s))
                return 1;
        }
        return !s.muted || strcmp(s.id, argv[2]) || !apply(&s, percent, STANDBY, false);
    }
    if (argc == 1)
        printf("%s %s %d %s\n", s.name, s.id, s.percent, s.muted ? "yes" : "no");
    else if ((argc == 4 && strcmp(s.id, argv[2])) ||
             !apply(&s, percent, argc == 4 ? argv[3] : NULL, argc == 3))
        return 1;
    return 0;
}
