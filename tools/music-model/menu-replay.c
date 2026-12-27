/* The real bird-chime (tools/system/bird-chime.c), its own functions, with a sound process that only counts and
 * a player that only sleeps. Prints each run as a Blood test that asks menu.blood for the same. Built and run
 * by menu-replay.py. */
/* SPDX-License-Identifier: GPL-2.0-or-later */
#define main chime_main
#include "../system/bird-chime.c"
#undef main

/* ---- the sound process ---- */
static pa_context_state_t line = PA_CONTEXT_CONNECTING;
/* What it has of ours. It refuses to end a stream that it is still making. */
static struct a_stream { bool there, made, corked; pa_stream_notify_cb_t told; } streams[128];
static int asked_for;
static char a_context, an_event, an_operation;
static pa_sink_info_cb_t question; /* about the volume */
static bool idle_set, second_look;

pa_context *pa_context_new(pa_mainloop_api *a, const char *name) { (void)a, (void)name; return (pa_context *)&a_context; }
void pa_context_set_state_callback(pa_context *c, pa_context_notify_cb_t f, void *u) { (void)c, (void)f, (void)u; }
void pa_context_disconnect(pa_context *c) { (void)c; }
void pa_context_unref(pa_context *c) { (void)c; }
int pa_context_connect(pa_context *c, const char *s, pa_context_flags_t f, const pa_spawn_api *a) { (void)c, (void)s, (void)f, (void)a; return 0; }
pa_context_state_t pa_context_get_state(const pa_context *c) { (void)c; return line; }
pa_operation *pa_context_get_server_info(pa_context *c, pa_server_info_cb_t f, void *u) { (void)c, (void)f, (void)u; return NULL; }
void pa_operation_unref(pa_operation *o) { (void)o; }
void pa_context_set_subscribe_callback(pa_context *c, pa_context_subscribe_cb_t f, void *u) { (void)c, (void)f, (void)u; }
pa_operation *pa_context_subscribe(pa_context *c, pa_subscription_mask_t m, pa_context_success_cb_t f, void *u) { (void)c, (void)m, (void)f, (void)u; return NULL; }
pa_operation *pa_context_get_sink_info_by_name(pa_context *c, const char *n, pa_sink_info_cb_t f, void *u)
{ (void)c, (void)n, (void)u; question = f; return (pa_operation *)&an_operation; }
pa_volume_t pa_cvolume_max(const pa_cvolume *v) { return v->values[0]; }
pa_stream *pa_stream_new(pa_context *c, const char *n, const pa_sample_spec *s, const pa_channel_map *m)
{
    (void)c, (void)n, (void)s, (void)m;
    streams[asked_for].there = true;
    return (pa_stream *)&streams[asked_for++];
}
void pa_stream_set_write_callback(pa_stream *s, pa_stream_request_cb_t f, void *u) { (void)s, (void)f, (void)u; }
void pa_stream_set_state_callback(pa_stream *s, pa_stream_notify_cb_t f, void *u) { (void)u; ((struct a_stream *)s)->told = f; }
pa_stream_state_t pa_stream_get_state(const pa_stream *s)
{
    const struct a_stream *it = (const struct a_stream *)s;
    return !it->there ? PA_STREAM_TERMINATED : it->made ? PA_STREAM_READY : PA_STREAM_CREATING;
}
int pa_stream_disconnect(pa_stream *s)
{
    if (pa_stream_get_state(s) != PA_STREAM_READY)
        return -1;
    ((struct a_stream *)s)->there = false;
    return 0;
}
static int there_are(void)
{
    int n = 0;
    for (int i = 0; i < asked_for; i++)
        n += streams[i].there;
    return n;
}
static void make_streams(void)
{
    for (int i = 0; i < asked_for; i++)
        if (streams[i].there && !streams[i].made) {
            streams[i].made = true;
            if (streams[i].told)
                streams[i].told((pa_stream *)&streams[i], NULL);
        }
}
void pa_stream_unref(pa_stream *s) { (void)s; }
int pa_stream_connect_playback(pa_stream *s, const char *d, const pa_buffer_attr *b, pa_stream_flags_t f, const pa_cvolume *v, pa_stream *o)
{ (void)s, (void)d, (void)b, (void)f, (void)v, (void)o; return 0; }
int pa_stream_begin_write(pa_stream *s, void **data, size_t *n)
{
    static int16_t room[32768];
    (void)s;
    *data = room;
    *n = *n < sizeof(room) ? *n : sizeof(room);
    return 0;
}
/* Only a stream that is made takes samples. */
int pa_stream_write(pa_stream *s, const void *d, size_t n, pa_free_cb_t f, int64_t o, pa_seek_mode_t m)
{
    (void)d, (void)n, (void)f, (void)o, (void)m;
    if (pa_stream_get_state(s) != PA_STREAM_READY)
        exit(2);
    return 0;
}
pa_operation *pa_stream_cork(pa_stream *s, int b, pa_stream_success_cb_t f, void *u)
{
    (void)f, (void)u;
    ((struct a_stream *)s)->corked = b;
    return (pa_operation *)&an_operation;
}
struct timeval *pa_gettimeofday(struct timeval *t) { gettimeofday(t, NULL); return t; }
struct timeval *pa_timeval_add(struct timeval *t, pa_usec_t v) { (void)v; return t; }
pa_mainloop *pa_mainloop_new(void) { return NULL; }
pa_mainloop_api *pa_mainloop_get_api(pa_mainloop *m) { (void)m; return NULL; }
int pa_mainloop_run(pa_mainloop *m, int *r) { (void)m, (void)r; return 0; }
int pa_signal_init(pa_mainloop_api *a) { (void)a; return 0; }
pa_signal_event *pa_signal_new(int s, pa_signal_cb_t f, void *u) { (void)s, (void)f, (void)u; return NULL; }

static pa_time_event *time_new(pa_mainloop_api *a, const struct timeval *t, pa_time_event_cb_t f, void *u)
{
    (void)a, (void)t, (void)u;
    idle_set |= f == on_idle;
    second_look |= f == on_second_look;
    return (pa_time_event *)&an_event;
}
static void time_restart(pa_time_event *e, const struct timeval *t) { (void)e, (void)t; idle_set = true; }
static void time_free(pa_time_event *e) { (void)e; }
static pa_io_event *io_new(pa_mainloop_api *a, int fd, pa_io_event_flags_t f, pa_io_event_cb_t cb, void *u)
{ (void)a, (void)fd, (void)f, (void)cb, (void)u; return NULL; }
static pa_mainloop_api loop = { .time_new = time_new, .time_restart = time_restart, .time_free = time_free, .io_new = io_new };

/* ---- the runs ---- */
static int one_of(int n) { return rand() / 7 % n; }
static const char *yes(bool b) { return b ? "true" : "false"; }

static void put(const char *path, const char *text)
{
    FILE *f = text ? fopen(path, "w") : NULL;
    if (!text)
        unlink(path);
    else if (!f || fputs(text, f) < 0 || fclose(f))
        exit(2);
}
static void menu_there(bool there) { put(PROCESSES "/123/comm", there ? "bird-launcher\n" : "retroarch\n"); }
static void say(int from, char what)
{
    if (sendto(from, &what, 1, 0, (struct sockaddr *)&address, ADDRESS_BYTES) != 1)
        exit(2);
    on_datagram(&loop, NULL, menu_socket, PA_IO_EVENT_INPUT, NULL);
}
/* Something about the sound changed. It is asked now, or once the menu is back. */
static bool volume_zero, volume_mute;
static void answer(void)
{
    pa_sink_info info = { .mute = volume_mute, .volume = { .channels = 1, .values = { volume_zero ? 0 : PA_VOLUME_NORM / 100 } } };
    while (question) {
        pa_sink_info_cb_t f = question;
        question = NULL;
        printf("    c = step(c, .Level(%s))\n", yes(volume_zero || volume_mute));
        f(context, &info, 0, NULL);
        f(context, NULL, 1, NULL);
    }
}
static void see(void)
{
    answer();
    printf("    assert c.song == %s && c.presses == %s && streams(c) == %du8 && c.player == %s\n", yes(song), yes(presses), there_are(),
           yes(player && !kill(player, 0)));
    printf("    assert c.paused == %s && c.click == %s\n", yes(presses && ((struct a_stream *)presses)->corked), yes(click.at < click.length));
    /* The clicks' stream is open: the timer that rests it must be running. */
    if (presses && !pausing && !idle_set)
        exit(3);
    /* Volume 0 with music still on: the timer that ends it must be running. */
    if (music && quiet && !unheard && !idle_set)
        exit(2);
}

static void run(int number)
{
    static const char *const choice[] = { "clicks", "music", "both" };
    int what = one_of(3), out = socket(AF_UNIX, SOCK_DGRAM, 0);
    bool there = one_of(4), sleeping = !one_of(5), sound = !one_of(5), songs = one_of(2), up = false;
    put(SETTING, choice[what]);
    put(STANDBY, sleeping ? "x" : NULL);
    put(KEPT, sound ? "x" : NULL);
    put(MUSIC "/song.ogg", songs ? "x" : NULL);
    menu_there(there);
    printf("test \"run %d\" {\n    let c = begin(%s, %s, %s, %s, %s, %s)\n", number, yes(what != 1), yes(what), yes(there),
           yes(sleeping), yes(sound), yes(songs));
    api = &loop;
    memcpy(address.sun_path + 1, ADDRESS, sizeof(ADDRESS) - 1);
    menu_socket = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    int watch = open("/dev/null", O_RDONLY);
    /* As main() does. */
    if (!chosen())
        exit(2);
    asleep = !access(STANDBY, F_OK);
    kept = !access(KEPT, F_OK);
    connect_sound();
    take_socket();
    see();
    struct tune before = tune;
    for (int i = 0; i < 30; i++) {
        switch (one_of(18)) {
        case 0: menu_there(true); say(out, 'h'); puts("    c = step(c, .Here)"); break;
        case 1: case 2: case 3: say(out, "msb"[one_of(3)]); puts("    c = step(c, .Press)"); break;
        case 4: say(out, 'g'); puts("    c = step(c, .Leaves)"); break;
        case 5:
            sleeping = !sleeping;
            put(STANDBY, sleeping ? "x" : NULL);
            on_run_changed(&loop, NULL, watch, PA_IO_EVENT_INPUT, NULL);
            printf("    c = step(c, .%s)\n", sleeping ? "Sleep" : "Wake");
            break;
        case 6: case 7:
            sound = !sound;
            put(KEPT, sound ? "x" : NULL);
            on_run_changed(&loop, NULL, watch, PA_IO_EVENT_INPUT, NULL);
            printf("    c = step(c, .%s)\n", sound ? "Kept" : "KeptEnds");
            break;
        case 8:
            if (!idle_set)
                continue;
            idle_set = false;
            on_idle(&loop, NULL, NULL, NULL);
            puts("    c = step(c, .Idle)");
            break;
        case 9:
            if (second_look) {
                second_look = false;
                there = one_of(2);
                menu_there(there);
                on_second_look(&loop, NULL, NULL, NULL);
                printf("    c = step(c, .SecondLook(%s))\n", yes(there));
            } else {
                if (player) {
                    siginfo_t gone;
                    kill(player, SIGKILL);
                    waitid(P_PID, (id_t)player, &gone, WEXITED | WNOWAIT);
                }
                on_child(&loop, NULL, SIGCHLD, NULL);
                puts("    c = step(c, .PlayerEnds)");
            }
            break;
        case 10: case 11:
            if (up && one_of(3))
                continue;
            up = !up;
            line = up ? PA_CONTEXT_READY : PA_CONTEXT_FAILED;
            if (!up)
                memset(streams, 0, sizeof(streams)); /* nothing of ours outlives it */
            on_context(context, NULL);
            printf("    c = step(c, .Sound%s)\n", up ? "Up" : "Gone");
            if (!up)
                question = NULL;
            break;
        case 12: case 13:
            volume_zero = one_of(2);
            volume_mute = !one_of(4);
            if (!up || !music)
                continue;
            on_sound_changed(context, PA_SUBSCRIPTION_EVENT_SINK | PA_SUBSCRIPTION_EVENT_CHANGE, 0, NULL);
            break;
        case 14: case 15: case 16:
            if (!up)
                continue;
            make_streams();
            puts("    c = step(c, .Made)");
            break;
        default:
            songs = !songs;
            put(MUSIC "/song.ogg", songs ? "x" : NULL);
            printf("    c = step(c, .Songs(%s))\n", yes(songs));
        }
        see();
        /* The tune goes on where it was, whatever happened to its stream. */
        if (memcmp(&before, &tune, sizeof(tune)))
            exit(4);
        if (song && pa_stream_get_state(song) == PA_STREAM_READY) {
            on_song_room(song, 4096, NULL);
            if (!memcmp(&before, &tune, sizeof(tune)))
                exit(4);
            before = tune;
        }
    }
    puts("}");
    fflush(stdout);
    stop_player();
}

int main(int argc, char **argv)
{
    if (argc != 3)
        return 2;
    puts("// SPDX-License-Identifier: GPL-2.0-or-later\nnamespace menumusic\n");
    for (int i = 0; i < atoi(argv[1]); i++) {
        int status;
        fflush(stdout);
        pid_t pid = fork();
        if (!pid) {
            srand((unsigned)(atoi(argv[2]) * 100003 + i));
            run(i);
            _exit(0);
        }
        if (waitpid(pid, &status, 0) != pid || status) {
            fprintf(stderr, "run %d: %s\n", i, !WIFEXITED(status) ? "killed" : WEXITSTATUS(status) == 3 ? "the clicks' stream would never rest" :
                    WEXITSTATUS(status) == 4 ? "the tune's place" : "stopped");
            return 1;
        }
    }
    return 0;
}
