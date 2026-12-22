/* bird-hdmi: send sound to the TV at boot on the HDMI display tree.
 *
 * bird-volume.sh runs it once, from the BIRD_HDMI_ROUTE line that only
 * HDMI cards carry, before the saved volume is applied. It replaces
 * ROCKNIX's hdmi_sense, which started bash, sourced /etc/profile again and
 * ran up to five pactl processes. This is one process and one Pulse
 * connection: read the default and the sinks, then set the default once if
 * it must change. The bird-audio module keeps a client's chosen default
 * while that device exists (docs/AUDIO_SESSION.md), and so did WirePlumber.
 *
 * Dropped on purpose from hdmi_sense: the /run/hdmi-status.last file (only
 * a systemd path unit read it, and bird-init has none), pointing the
 * default source at a speaker monitor (nothing on birdOS records) and the
 * card profile switch (the codec has one fixed profile, see audio.sh).
 *
 * Exit 0 when the route is right or cannot be decided, 1 when Pulse fails,
 * which bird-volume.sh treats like any other boot audio failure.
 * See docs/HDMI.md. */
#include <pulse/pulseaudio.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#include "bird-hdmi.h"

#define MAX_SINKS 16

struct sinks {
    char names[MAX_SINKS][256];
    const char *list[MAX_SINKS];
    size_t count;
    char current[256];
    bool have_current;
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

static void server(pa_context *c, const pa_server_info *i, void *data)
{
    struct sinks *s = data;
    (void)c;
    if (i && i->default_sink_name && *i->default_sink_name &&
        strlen(i->default_sink_name) < sizeof(s->current)) {
        strcpy(s->current, i->default_sink_name);
        s->have_current = true;
    }
}

static void sink(pa_context *c, const pa_sink_info *i, int end, void *data)
{
    struct sinks *s = data;
    (void)c;
    if (end || !i || !i->name || s->count == MAX_SINKS ||
        strlen(i->name) >= sizeof(s->names[0]))
        return;
    strcpy(s->names[s->count], i->name);
    s->list[s->count] = s->names[s->count];
    s->count++;
}

static void done(pa_context *c, int success, void *data)
{
    (void)c;
    *(int *)data = success;
}

static enum bird_hdmi_state connector(void)
{
    char text[32];
    int fd = open(BIRD_HDMI_STATUS, O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return BIRD_HDMI_UNKNOWN;
    ssize_t n = read(fd, text, sizeof(text));
    close(fd);
    return n > 0 ? bird_hdmi_state(text, (size_t)n) : BIRD_HDMI_UNKNOWN;
}

int main(void)
{
    enum bird_hdmi_state state = connector();
    if (state == BIRD_HDMI_UNKNOWN)
        return 0;
    if (!(loop = pa_mainloop_new()) ||
        !(context = pa_context_new(pa_mainloop_get_api(loop), "bird-hdmi")) ||
        pa_context_connect(context, NULL, PA_CONTEXT_NOAUTOSPAWN, NULL) < 0)
        goto fail;
    for (;;) {
        pa_context_state_t now = pa_context_get_state(context);
        if (now == PA_CONTEXT_READY)
            break;
        if (!PA_CONTEXT_IS_GOOD(now) || pa_mainloop_iterate(loop, 1, NULL) < 0)
            goto fail;
    }
    struct sinks s = { .count = 0 };
    if (!complete(pa_context_get_server_info(context, server, &s)) ||
        !complete(pa_context_get_sink_info_list(context, sink, &s)))
        goto fail;
    int pick = bird_hdmi_pick(state, s.list, s.count, s.have_current ? s.current : NULL);
    if (pick >= 0) {
        int success = 0;
        if (!complete(pa_context_set_default_sink(context, s.list[pick], done, &success)) ||
            !success)
            goto fail;
        printf("bird-hdmi: default sink %s\n", s.list[pick]);
    } else if (state == BIRD_HDMI_CONNECTED &&
               !(s.have_current && bird_hdmi_sink(s.current))) {
        /* Don't wait for a late card on the boot path. Say so instead. */
        fprintf(stderr, "bird-hdmi: TV connected but no HDMI sink yet\n");
    }
    pa_context_disconnect(context);
    return 0;
fail:
    fprintf(stderr, "bird-hdmi: Pulse unavailable\n");
    return 1;
}
