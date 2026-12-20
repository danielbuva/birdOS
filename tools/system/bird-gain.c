/* One Pulse connection for a read or an ordered gain change. The caller
 * owns settings, the jack and serialization with other key actions.
 * No args inspects. A key supplies the percentage, boot adds "boot"
 * to preserve mute, a restore supplies the observed output and lease.
 * Standby remembers an audible output before muting that same index.
 * Resolve the default again after writing. Mutate only by server index. */
#include <pulse/pulseaudio.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/stat.h>

#define STANDBY "/run/bird/standby.state"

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

static bool current(struct sink *s)
{
    s->channels = 0;
    return complete(pa_context_get_sink_info_by_name(context, "@DEFAULT_SINK@", snapshot, s)) &&
           s->channels;
}

static void done(pa_context *c, int success, void *data)
{
    (void)c;
    *(bool *)data = success != 0;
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
    return (!lease || !*lease || access(lease, F_OK) == 0) &&
           access(STANDBY, F_OK) < 0 && errno == ENOENT;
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

int main(int argc, char **argv)
{
    bool inspect = argc == 2 && !strcmp(argv[1], "audible");
    bool mute = argc == 3 && !strcmp(argv[1], "mute");
    if (argc != 1 && argc != 2 && argc != 4 && !mute && !(argc == 3 && !strcmp(argv[2], "boot")))
        return 2;
    if (argc > 1 && !inspect && !mute &&
        (!argv[1][0] || strlen(argv[1]) > 3 ||
         strspn(argv[1], "0123456789") != strlen(argv[1]) || atoi(argv[1]) > 100))
        return 2;
    alarm(2);
    loop = pa_mainloop_new();
    if (!loop || !(context = pa_context_new(pa_mainloop_get_api(loop), "bird-volume")) ||
        pa_context_connect(context, NULL, PA_CONTEXT_NOAUTOSPAWN, NULL) < 0)
        return 1;
    while (pa_context_get_state(context) != PA_CONTEXT_READY)
        if (!PA_CONTEXT_IS_GOOD(pa_context_get_state(context)) ||
            pa_mainloop_iterate(loop, 1, NULL) < 0)
            return 1;
    struct sink s;
    if (!current(&s))
        return 1;
    if (inspect) {
        if (s.muted)
            return 1;
        return fputs(s.id, stdout) < 0;
    }
    if (mute) {
        bool ok = false;
        return s.muted || strcmp(s.id, argv[2]) || !allowed(STANDBY) ||
               !complete(pa_context_set_sink_mute_by_index(context, s.index, true, done, &ok)) || !ok;
    }
    if (argc == 4 && !strcmp(argv[3], STANDBY) && !s.muted)
        return 1; /* No standby mute left to release. */
    if (argc == 1)
        printf("%s %s %d %s\n", s.name, s.id, s.percent, s.muted ? "yes" : "no");
    else if ((argc == 4 && strcmp(s.id, argv[2])) ||
             !apply(&s, atoi(argv[1]), argc == 4 ? argv[3] : NULL, argc == 3))
        return 1;
    return 0;
}
