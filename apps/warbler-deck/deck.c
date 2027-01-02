/* SPDX-License-Identifier: GPL-2.0-or-later
 * Warbler Deck: the music player in the classic three windows. Songs under
 * Listen open here (docs/APPS.md, "opens"). The title, the time and the spectrum
 * are the song's own. One mpv plays it. While somebody looks, a second one only
 * decodes the same file into a pipe (tap), which we read at the pace of the
 * first and measure here: the sound that is heard goes through nothing for it.
 * The equalizer is a filter of the first. Nothing runs after the app is left. */
#define _GNU_SOURCE
#include "bird-kit.h"
#include "../../launcher/bird-device-contract.h"
#include "bird-read.h"
#include "bird-write.h"
#include "../radio/player-start.h"
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;
#include "skin.h"

#define SONGS_MAX 999
#define SKINS_MAX 32
#define TICK_MS 50          /* the spectrum's and the title's step */
#define TAP_RATE 32000      /* samples a second the spectrum is measured from */
#define TAP_SIZE 1024       /* samples one measurement looks at */
#define SAY_MS 1400
#define ASK_TIME "{\"command\":[\"get_property\",\"time-pos\"],\"request_id\":11}\n"
#define PATH_SIZE 768

static struct wb_skin *skin;
static char home[512], app[512], media[512], run_folder[256], ipc[300], lease_path[300];
static char *song[SONGS_MAX];
static int songs, cursor, top, playing = -1;
static char skins[SKINS_MAX][PATH_SIZE];
static int skin_count, skin_cursor = -1;   /* -1: our own */
static char chosen_skin[PATH_SIZE];
static struct wb_now now = {.title = "WARBLER", .minutes = -1, .position = -1, .kbps = -1, .khz = -1};
static int gain[WB_BANDS + 1], eq_on, lit = 1, eq_view, volume = 80, repeat_all, shuffle;
static int helping;
static int spectrum_wanted = 1, watching, paused, idle = 1, leaving;
static double position, duration;
static char title[320], said[96], artist[120], song_name[320];
static int64_t said_until, scrolled_at;
static pid_t mpv;
static int sock = -1, lease = -1;
static char line[8192];
static size_t used;
static pid_t tap;
static int tap_pipe = -1;
static double tap_at, position_at;   /* seconds read from the tap; when position was told */
static int16_t samples[TAP_SIZE];

static int64_t clock_ms(void) { return kit_now(); }

/* ---- files ---- */

static int audio_name(const char *name)
{
    static const char *const kinds[] = { ".aac", ".flac", ".m4a", ".mp3", ".ogg", ".opus", ".wav" };
    const char *dot = strrchr(name, '.');
    for (size_t i = 0; dot && i < sizeof(kinds) / sizeof(*kinds); i++)
        if (!strcasecmp(dot, kinds[i]))
            return 1;
    return 0;
}

static int by_name(const void *a, const void *b)
{
    return strcasecmp(*(char *const *)a, *(char *const *)b);
}

static void add_song(const char *path)
{
    if (songs < SONGS_MAX && !strchr(path, '\n') && (song[songs] = strdup(path)))
        songs++;
}

static int song_file(const char *path)
{
    struct stat st;
    return !stat(path, &st) && S_ISREG(st.st_mode);
}

/* The folder of a song, in name order; the song itself is where we are. */
static int gather(const char *path)
{
    char folder[PATH_SIZE], full[PATH_SIZE + 256];
    const char *slash = strrchr(path, '/');
    DIR *dir;
    struct dirent *entry;
    int at = 0;
    if (!slash || (size_t)(slash - path) >= sizeof(folder))
        return 0;
    memcpy(folder, path, (size_t)(slash - path));
    folder[slash - path] = 0;
    if ((dir = opendir(folder))) {
        while ((entry = readdir(dir)))
            if (entry->d_name[0] != '.' && audio_name(entry->d_name)) {
                snprintf(full, sizeof(full), "%s/%s", folder, entry->d_name);
                if (entry->d_type == DT_REG || song_file(full))
                    add_song(full);
            }
        closedir(dir);
    }
    qsort(song, (size_t)songs, sizeof(*song), by_name);
    for (int i = 0; i < songs; i++)
        if (!strcmp(song[i], path))
            at = i;
    if (!songs)
        add_song(path);
    return at;
}

/* A song's name as a person reads it: no folders, no ending. */
static const char *short_name(const char *path, char *out, size_t size)
{
    const char *name = strrchr(path, '/');
    char *dot;
    snprintf(out, size, "%s", name ? name + 1 : path);
    if ((dot = strrchr(out, '.')) && dot != out)
        *dot = 0;
    return out;
}

static void write_whole(const char *name, const char *text)
{
    char path[600], temporary[608];
    FILE *file;
    snprintf(path, sizeof(path), "%s/%s", home, name);
    snprintf(temporary, sizeof(temporary), "%s.new", path);
    if (!(file = fopen(temporary, "w")))
        return;
    int good = fputs(text, file) >= 0 && !fflush(file) && !fsync(fileno(file));
    good = !fclose(file) && good;
    if (good)
        rename(temporary, path);
}

static int state_unread, state_damaged;     /* as read_state found the file */

static void save_state(void)
{
    char text[PATH_SIZE + 256], path[600];
    snprintf(path, sizeof(path), "%s/state", home);
    /* What the card could not read is still there. What was not understood stays beside it. */
    if (state_unread || (state_damaged && !bird_keep_damaged(path)))
        return;
    state_damaged = 0;
    int n = snprintf(text, sizeof(text), "volume %d\nrepeat %d\nshuffle %d\neq %d\ngain", volume,
                     repeat_all, shuffle, eq_on);
    for (int i = 0; i <= WB_BANDS; i++)
        n += snprintf(text + n, sizeof(text) - (size_t)n, " %d", gain[i]);
    snprintf(text + n, sizeof(text) - (size_t)n, "\nskin %s\n", chosen_skin);
    write_whole("state", text);
}

static int read_state(char *chosen, size_t size)
{
    char path[600], text[PATH_SIZE + 16];
    FILE *file;
    chosen[0] = 0;
    snprintf(path, sizeof(path), "%s/state", home);
    file = bird_read(path);
    state_unread = !file && errno != ENOENT;
    if (!file)
        return !state_unread;
    struct bird_lines in = { file, 1 << 16, false };
    while (bird_line(&in, text, sizeof(text))) {
        if (sscanf(text, "volume %d", &volume) == 1) continue;
        if (sscanf(text, "repeat %d", &repeat_all) == 1) continue;
        if (sscanf(text, "shuffle %d", &shuffle) == 1) continue;
        if (sscanf(text, "eq %d", &eq_on) == 1) continue;
        if (!strncmp(text, "gain", 4)) {
            char *at = text + 4;
            for (int i = 0; i <= WB_BANDS; i++) {
                long value = strtol(at, &at, 10);
                gain[i] = value < -12 ? -12 : value > 12 ? 12 : (int)value;
            }
        }
        if (!strncmp(text, "skin ", 5))
            snprintf(chosen, size, "%.*s", (int)size - 1, text + 5);
    }
    state_unread = ferror(file) != 0;
    state_damaged = in.damaged;
    int ok = !state_unread;
    fclose(file);
    volume = volume < 0 ? 0 : volume > 100 ? 100 : volume;
    return ok;
}

/* ---- skins ---- */

static int read_skin(const char *path)
{
    off_t bytes;
    FILE *file = bird_read_size(path, &bytes);
    if (!file)
        return 0;
    if (bytes != (off_t)sizeof(*skin)) {
        fclose(file);
        return 0;
    }
    /* Only a change needs room for two skins. Keep the old one until the
     * replacement is whole, then hand that block straight to the drawing. */
    struct wb_skin *next = malloc(sizeof(*next));
    size_t got = next ? fread(next, 1, sizeof(*next), file) : 0;
    if (got && (fgetc(file) != EOF || ferror(file)))
        got = 0;                /* longer than a skin */
    fclose(file);
    if (!next || !wb_whole(next, got)) {
        free(next);
        return 0;
    }
    free(skin);
    skin = next;
    return 1;
}

static void find_skins(void)
{
    char folder[600];
    DIR *dir;
    struct dirent *entry;
    static char *names[SKINS_MAX];
    int n = 0;
    snprintf(folder, sizeof(folder), "%s/LISTEN/Warbler", media);
    if (!(dir = opendir(folder)))
        return;
    while (n < SKINS_MAX && (entry = readdir(dir))) {
        const char *dot = strrchr(entry->d_name, '.');
        if (entry->d_name[0] != '.' && dot && !strcasecmp(dot, ".wsz") &&
            !strchr(entry->d_name, '\n') && (names[n] = strdup(entry->d_name)))
            n++;
    }
    closedir(dir);
    qsort(names, (size_t)n, sizeof(*names), by_name);
    for (skin_count = 0; skin_count < n; skin_count++) {
        snprintf(skins[skin_count], PATH_SIZE, "%s/%s", folder, names[skin_count]);
        free(names[skin_count]);
    }
}

/* Turns a .wsz into HOME/skin.bin with skin.py. The menu draws from that file too. */
static int convert_skin(const char *source)
{
    char script[600], out[600];
    struct stat st;
    if (stat(source, &st) || !S_ISREG(st.st_mode))
        return 0;
    snprintf(script, sizeof(script), "%s/skin.py", app);
    snprintf(out, sizeof(out), "%s/skin.bin", home);
    pid_t pid = fork();
    if (!pid) {
        const char *python = getenv("BIRD_PYTHON") ? getenv("BIRD_PYTHON") : "/usr/bin/python3";
        execl(python, python, "-I", "-B", script, out, source, (char *)NULL);
        _exit(127);
    }
    return !player_finish(pid, 30000) && read_skin(out);
}

static int own_skin(void)
{
    char path[600];
    snprintf(path, sizeof(path), "%s/own.skin", app);
    return read_skin(path);
}

static void drop_skin_file(void)
{
    char path[600];
    snprintf(path, sizeof(path), "%s/skin.bin", home);
    unlink(path);
}

/* ---- mpv ---- */

static void send_text(const char *text)
{
    if (sock >= 0 && !player_send(sock, text)) {
        close(sock);
        sock = -1;
    }
}

static void json_string(char *out, size_t size, const char *text)
{
    size_t n = 0;
    for (; *text && n + 7 < size; text++) {
        if (*text == '"' || *text == '\\')
            out[n++] = '\\';
        if ((unsigned char)*text < 0x20)
            n += (size_t)snprintf(out + n, size - n, "\\u%04x", *text);
        else
            out[n++] = *text;
    }
    out[n] = 0;
}

/* The equalizer's filters. */
static void set_filters(void)
{
    char chain[1024], command[1200];
    static const int hz[WB_BANDS] = { 60, 170, 310, 600, 1000, 3000, 6000, 12000, 14000, 16000 };
    size_t n = 0;
    chain[0] = 0;
    if (eq_on) {
        n += (size_t)snprintf(chain, sizeof(chain), "lavfi=[volume=%ddB", gain[0]);
        for (int i = 0; i < WB_BANDS; i++)
            n += (size_t)snprintf(chain + n, sizeof(chain) - n, ",equalizer=f=%d:t=o:w=1:g=%d", hz[i],
                                  gain[i + 1]);
        snprintf(chain + n, sizeof(chain) - n, "]");
    }
    snprintf(command, sizeof(command), "{\"command\":[\"set_property\",\"af\",\"%s\"]}\n", chain);
    send_text(command);
}

/* ---- the tap: the same song, decoded for our eyes ---- */

static void tap_stop(void)
{
    if (tap_pipe < 0 && !tap)
        return;
    if (tap_pipe >= 0)
        close(tap_pipe);
    tap_pipe = -1;
    if (tap > 0) {
        kill(tap, SIGKILL);     /* it writes nothing but the pipe */
        waitpid(tap, NULL, 0);
    }
    tap = 0;
    memset(samples, 0, sizeof(samples));
}

static void tap_start(double at)
{
    int ends[2];
    char start[48];
    const char *program = getenv("BIRD_WARBLER_MPV") ? getenv("BIRD_WARBLER_MPV") : "/usr/bin/mpv";
    tap_stop();
    if (playing < 0 || pipe2(ends, O_CLOEXEC))
        return;
    snprintf(start, sizeof(start), "--start=%.3f", at > 0 ? at : 0);
    tap = fork();
    if (!tap) {
        dup2(ends[1], 1);
        setpriority(PRIO_PROCESS, 0, 5);        /* the player before the picture of it */
        execl(program, program, "--no-config", "--no-video", "--no-terminal", "--load-scripts=no",
              "--ytdl=no", "--audio-display=no", "--ao=pcm", "--ao-pcm-waveheader=no",
              "--ao-pcm-file=/dev/stdout", "--audio-channels=mono", "--audio-format=s16",
              "--audio-samplerate=32000", "--hr-seek=yes", "--demuxer-max-bytes=1MiB", start, "--",
              song[playing], (char *)NULL);
        _exit(127);
    }
    close(ends[1]);
    if (tap < 0) {
        close(ends[0]);
        tap = 0;
        return;
    }
    fcntl(ends[0], F_SETFL, O_NONBLOCK);
    tap_pipe = ends[0];
    tap_at = at > 0 ? at : 0;
}

/* Reads the tap up to the moment that is heard now. */
static void tap_follow(double heard)
{
    int16_t got[2048];
    if (tap_pipe < 0 || heard < tap_at - 0.5 || heard > tap_at + 3)
        tap_start(heard);       /* the first time, or after a jump */
    while (tap_pipe >= 0 && tap_at < heard) {
        double behind = (heard - tap_at) * TAP_RATE;
        size_t want = behind >= 2048 ? 2048 : (size_t)behind + 1;
        ssize_t bytes = read(tap_pipe, got, want * 2);
        if (bytes < 2)
            break;              /* it has not decoded that far yet */
        size_t n = (size_t)bytes / 2;
        if (n >= TAP_SIZE) {
            memcpy(samples, got + n - TAP_SIZE, sizeof(samples));
        } else {
            memmove(samples, samples + n, (TAP_SIZE - n) * 2);
            memcpy(samples + TAP_SIZE - n, got, n * 2);
        }
        tap_at += (double)n / TAP_RATE;
    }
}

/* 19 bands from 60 Hz to 14 kHz of the last samples, 0 to WB_BAR_MAX. */
static void measure(u8 level[WB_BARS])
{
    static float window[TAP_SIZE], turn_re[TAP_SIZE / 2], turn_im[TAP_SIZE / 2];
    static int edge[WB_BARS + 1];
    float re[TAP_SIZE], im[TAP_SIZE];
    if (!window[TAP_SIZE / 2]) {
        for (int i = 0; i < TAP_SIZE; i++)
            window[i] = 0.5f - 0.5f * cosf(6.2831853f * (float)i / TAP_SIZE);
        for (int i = 0; i < TAP_SIZE / 2; i++) {
            turn_re[i] = cosf(6.2831853f * (float)i / TAP_SIZE);
            turn_im[i] = -sinf(6.2831853f * (float)i / TAP_SIZE);
        }
        for (int i = 0; i <= WB_BARS; i++) {
            double hz = 60.0 * pow(14000.0 / 60.0, (double)i / WB_BARS);
            edge[i] = (int)(hz * TAP_SIZE / TAP_RATE + 0.5);
            if (edge[i] < 1)
                edge[i] = 1;
            if (i && edge[i] <= edge[i - 1])
                edge[i] = edge[i - 1] + 1;
        }
    }
    for (int i = 0, j = 0; i < TAP_SIZE; i++) {
        re[j] = (float)samples[i] / 32768.0f * window[i];
        im[j] = 0;
        int bit = TAP_SIZE / 2;
        for (; j & bit; bit >>= 1)
            j ^= bit;
        j |= bit;
    }
    for (int size = 2; size <= TAP_SIZE; size *= 2)
        for (int start = 0; start < TAP_SIZE; start += size)
            for (int k = 0; k < size / 2; k++) {
                int a = start + k, b = a + size / 2, t = k * (TAP_SIZE / size);
                float x = re[b] * turn_re[t] - im[b] * turn_im[t];
                float y = re[b] * turn_im[t] + im[b] * turn_re[t];
                re[b] = re[a] - x, im[b] = im[a] - y;
                re[a] += x, im[a] += y;
            }
    for (int i = 0; i < WB_BARS; i++) {
        float most = 0;
        for (int k = edge[i]; k < edge[i + 1] && k < TAP_SIZE / 2; k++) {
            float power = re[k] * re[k] + im[k] * im[k];
            most = power > most ? power : most;
        }
        /* A full sine is 0 dB. Music has less up high: each band gets a little more. */
        float db = 10.0f * log10f(most * 16.0f / (TAP_SIZE * (float)TAP_SIZE) + 1e-12f) + 0.8f * (float)i;
        int bar = (int)((db + 54.0f) * WB_BAR_MAX / 48.0f);
        level[i] = (u8)(bar < 0 ? 0 : bar > WB_BAR_MAX ? WB_BAR_MAX : bar);
    }
}

static int wait_on_help(struct pollfd *files, nfds_t n, int ms);
static int try_skin;

static int start_mpv(int autoplay)
{
    char server[340];
    struct sockaddr_un address = { .sun_family = AF_UNIX };
    const char *program = getenv("BIRD_WARBLER_MPV") ? getenv("BIRD_WARBLER_MPV") : "/usr/bin/mpv";
    const char *output = getenv("BIRD_WARBLER_AO") ? getenv("BIRD_WARBLER_AO") : "--ao=pipewire,";
    if (strlen(ipc) >= sizeof(address.sun_path))
        return 0;
    strcpy(address.sun_path, ipc);
    snprintf(server, sizeof(server), "--input-ipc-server=%s", ipc);
    unlink(ipc);
    mpv = fork();
    if (!mpv) {
        execl(program, program, "--idle=yes", "--no-config", "--no-video", "--no-terminal",
              "--load-scripts=no", "--ytdl=no", "--input-default-bindings=no", "--audio-display=no",
              "--gapless-audio=weak", output, server, (char *)NULL);
        _exit(127);
    }
    sock = helping && !autoplay ? player_socket_wait(&mpv, &address, wait_on_help)
                               : player_socket(&mpv, &address);
    send_text("{\"command\":[\"observe_property\",2,\"duration\"]}\n"
              "{\"command\":[\"observe_property\",3,\"pause\"]}\n"
              "{\"command\":[\"observe_property\",4,\"media-title\"]}\n"
              "{\"command\":[\"observe_property\",5,\"audio-bitrate\"]}\n"
              "{\"command\":[\"observe_property\",6,\"audio-params/samplerate\"]}\n"
              "{\"command\":[\"observe_property\",7,\"audio-params/channel-count\"]}\n"
              "{\"command\":[\"observe_property\",9,\"metadata/by-key/artist\"]}\n");
    if (sock >= 0)
        return 1;
    player_finish(mpv, 0);
    mpv = 0;
    unlink(ipc);
    return 0;
}

/* The stay-awake lock of docs/APPS.md: a closed lid only darkens the screen. */
static void stay_awake(int hold)
{
    if (hold == (lease >= 0))
        return;
    if (!hold) {
        close(lease);
        lease = -1;
        return;
    }
    int fd = open(lease_path, O_WRONLY | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600), locked = -1;
    for (int i = 0; fd >= 0 && i < 20 && (locked = flock(fd, LOCK_EX | LOCK_NB)); i++)
        usleep(1000);
    if (fd >= 0 && locked) {
        close(fd);
        fd = -1;
    }
    lease = fd;
}

static void set_volume(void)
{
    char command[96];
    snprintf(command, sizeof(command), "{\"command\":[\"set_property\",\"volume\",%d]}\n", volume);
    send_text(command);
}

/* "3. Artist - Title", as far as the file says. */
static void name_title(void)
{
    snprintf(title, sizeof(title), "%d. %.100s%s%.180s", playing + 1, artist, artist[0] ? " - " : "",
             song_name);
}

static void play(int which)
{
    char quoted[2 * PATH_SIZE], command[2 * PATH_SIZE + 64], name[256];
    if (which < 0 || which >= songs)
        return;
    playing = which;
    json_string(quoted, sizeof(quoted), song[which]);
    snprintf(command, sizeof(command), "{\"command\":[\"loadfile\",\"%s\",\"replace\"]}\n", quoted);
    send_text(command);
    send_text("{\"command\":[\"set_property\",\"pause\",false]}\n");
    position = duration = 0;
    position_at = (double)clock_ms();
    tap_stop();
    paused = idle = 0;
    snprintf(song_name, sizeof(song_name), "%s", short_name(song[which], name, sizeof(name)));
    artist[0] = 0;
    name_title();
    now.scroll = 0;
    scrolled_at = clock_ms();
    stay_awake(1);
    write_whole("last", song[which]);
}

static void stop(void)
{
    send_text("{\"command\":[\"stop\"]}\n");
    idle = 1;
    position = 0;
    tap_stop();
    stay_awake(0);
}

/* What comes after a song, or before it. ended: the song ran out by itself. */
static void step(int direction, int ended)
{
    int next;
    if (!songs)
        return;
    if (shuffle && songs > 1) {
        do
            next = rand() % songs;
        while (next == playing);
    } else {
        next = playing + direction;
        if (next >= songs || next < 0) {
            if (ended && !repeat_all) {
                stop();
                return;
            }
            next = (next + songs) % songs;
        }
    }
    play(next);
}

/* The value behind "name": a string's text without its escapes, or the number. */
static int json_value(const char *text, const char *key, char *out, size_t size)
{
    char wanted[64];
    size_t n = 0;
    snprintf(wanted, sizeof(wanted), "\"%s\":", key);
    const char *at = strstr(text, wanted);
    if (!at)
        return 0;
    at += strlen(wanted);
    if (*at != '"') {
        while (*at && !strchr(",}]", *at) && n + 1 < size)
            out[n++] = *at++;
        out[n] = 0;
        return n > 0;
    }
    for (at++; *at && *at != '"' && n + 4 < size; at++) {
        if (*at == '\\' && at[1]) {
            at++;
            if (*at == 'u') {
                unsigned code = 0;
                if (sscanf(at + 1, "%4x", &code) == 1 && strlen(at) >= 5)
                    at += 4;
                out[n++] = code >= 32 && code < 127 ? (char)code : ' ';
                continue;
            }
        }
        out[n++] = *at == '\n' || *at == '\t' ? ' ' : *at;
    }
    out[n] = 0;
    return 1;
}

/* A number mpv says, which a damaged file can make anything. */
static double told(const char *value, double most)
{
    double number = strtod(value, NULL);
    return number >= 0 && number <= most ? number : 0;
}

static void take_line(const char *text)
{
    char event[32], name[64], value[320], reason[16];
    if (!json_value(text, "event", event, sizeof(event))) {
        /* The answer about the time (tick). */
        if (strstr(text, "\"request_id\":11") && json_value(text, "data", value, sizeof(value)) &&
            !idle) {
            position = told(value, 1e8);
            position_at = (double)clock_ms();
        }
        return;
    }
    if (!strcmp(event, "end-file")) {
        if (json_value(text, "reason", reason, sizeof(reason)) && !idle &&
            (!strcmp(reason, "eof") || !strcmp(reason, "error"))) {
            static int failed;
            failed = !strcmp(reason, "error") ? failed + 1 : 0;
            if (failed > 3 || failed >= songs)
                stop();         /* nothing here plays: don't run round */
            else
                step(1, 1);
        }
        return;
    }
    if (strcmp(event, "property-change") || !json_value(text, "name", name, sizeof(name)))
        return;
    if (!json_value(text, "data", value, sizeof(value)) || !strcmp(value, "null"))
        return;
    if (!strcmp(name, "duration"))
        duration = told(value, 1e8);
    else if (!strcmp(name, "pause")) {
        paused = !strcmp(value, "true");
        position_at = 0;        /* no guessing on from before: ask */
        send_text(ASK_TIME);
    }
    else if (!strcmp(name, "audio-bitrate"))
        now.kbps = (int)(told(value, 1e12) / 1000.0 + 0.5);
    else if (!strcmp(name, "audio-params/samplerate"))
        now.khz = ((int)told(value, 1e6) + 500) / 1000;
    else if (!strcmp(name, "audio-params/channel-count"))
        now.channels = atoi(value) >= 2 ? 2 : 1;
    else if (!strcmp(name, "metadata/by-key/artist") && playing >= 0) {
        snprintf(artist, sizeof(artist), "%.100s", value);
        name_title();
    } else if (!strcmp(name, "media-title") && playing >= 0 && value[0]) {
        /* A file without a title of its own gives its file name: keep ours. */
        const char *base = strrchr(song[playing], '/');
        if (strcmp(value, base ? base + 1 : song[playing]))
            snprintf(song_name, sizeof(song_name), "%s", value), name_title();
    }
}

static void read_mpv(void)
{
    for (; sock >= 0;) {
        if (used >= sizeof(line) - 1)
            used = 0;           /* a line this long is not one of ours */
        ssize_t n = recv(sock, line + used, sizeof(line) - 1 - used, MSG_DONTWAIT);
        if (n <= 0) {
            if (!n || (errno != EAGAIN && errno != EINTR)) {
                close(sock);
                sock = -1;
            }
            return;
        }
        used += (size_t)n;
        line[used] = 0;
        char *start = line, *end;
        while ((end = strchr(start, '\n'))) {
            *end = 0;
            take_line(start);
            start = end + 1;
        }
        used -= (size_t)(start - line);
        memmove(line, start, used);
    }
}

/* mpv said something: a new song or a new state ends the wait. */
static void mpv_ready(void *data)
{
    static int song_was = -1, state_was = 2;
    struct pollfd *watched = data;
    read_mpv();
    watched->fd = sock;
    if (playing != song_was || idle * 2 + paused != state_was || sock < 0)
        kit_post();
    song_was = playing;
    state_was = idle * 2 + paused;
}

/* ---- drawing ---- */

static void say(const char *text)
{
    snprintf(said, sizeof(said), "%s", text);
    said_until = clock_ms() + SAY_MS;
}

static void draw_rows(void)
{
    u32 *fb = kit_canvas();
    wb_list(fb, skin);
    if (cursor < top)
        top = cursor;
    if (cursor >= top + WB_ROWS - 1)
        top = cursor - WB_ROWS + 2;
    /* The last row says where the buttons are written. */
    kit_text(WB_ROW_X, WB_ROW_Y + (WB_ROWS - 1) * WB_ROW_H, 2, skin->current, "PRESS START TO SEE THE BUTTONS");
    for (int row = 0; row < WB_ROWS - 1 && top + row < songs; row++) {
        int i = top + row, y = WB_ROW_Y + row * WB_ROW_H;
        char name[256], text[300];
        u32 color = i == playing && !idle ? skin->current : skin->text;
        if (i == cursor)
            wb_fill(fb, WB_ROW_X - 2, y - 2, WB_ROW_W + 4, WB_ROW_H, skin->selected);
        snprintf(text, sizeof(text), "%d. %s", i + 1, short_name(song[i], name, sizeof(name)));
        kit_text_cut(WB_ROW_X, y, WB_ROW_W, 2, color, text);
    }
    if (!songs)
        kit_text(WB_ROW_X, WB_ROW_Y, 2, skin->text, "NO SONGS. COPY MUSIC TO LISTEN.");
    wb_list_bar(fb, skin, (u32)cursor, (u32)(songs ? songs : 1));
}

static void set_now(void)
{
    static char shown[320];
    int64_t time = clock_ms();
    if (time >= said_until)
        said_until = 0;
    snprintf(shown, sizeof(shown), "%s",
             time < said_until ? said : title[0] ? title : "WARBLER DECK");
    now.title = shown;
    now.state = idle ? 0 : paused ? 2 : 1;
    now.minutes = idle ? -1 : (int)position / 60;
    now.seconds = (int)position % 60;
    now.position = idle || duration <= 0 ? -1 : position < duration ? (int)(position * 1000 / duration) : 1000;
    now.volume = volume;
    now.shuffle = shuffle;
    now.repeat = repeat_all;
    now.eq_on = eq_on;
}

/* What it is for and what every button does: at the first start, then on Start. */
static void draw_help(void)
{
    static const char *const lines[] = {
        "DPAD Up and down pick a song. Left, right skip",
        "A Play or pause",
        "X Stop",
        "L1 R1 Previous or next song",
        "L2 R2 Music volume",
        "Y Equalizer, to change how it sounds",
        "SELECT In order, repeat all or shuffle",
        "B Leave. The music stops",
    };
    kit_fill(0, 0, WB_W, WB_H, KIT_BACK);
    kit_text(40, 22, 3, KIT_TEXT, "WARBLER DECK");
    kit_text(40, 60, 2, KIT_QUIET, "Plays the music in your LISTEN folder.");
    for (size_t i = 0; i < sizeof(lines) / sizeof(*lines); i++)
        kit_hint(48, 100 + (int)i * 34, KIT_TEXT, KIT_BACK, lines[i]);
    kit_text(40, 386, 2, KIT_QUIET, "New looks: copy a .wsz skin to LISTEN/Warbler.");
    kit_hint_center(0, KIT_W, 420, KIT_TEXT, KIT_BACK, "X Try the next skin  A Close this");
    kit_changed(0, 0, WB_W, WB_H);
}

/* The EQ skin leaves only 16 pixels below its two windows. Preserve
 * the two-pixel Latin face; wide glyphs need their own 12-pixel face
 * rather than clipping their lower rows. The whole bottom bar is free. */
static const char *eq_help(void)
{
    return lit < 0 ? "LEFT RIGHT SELECT  A ON/OFF  X RESET  B BACK"
                   : "LEFT RIGHT SELECT  UP DOWN GAIN  X RESET  B BACK";
}

static int eq_help_scale(const char *help)
{
    int characters = 0;
    for (const unsigned char *p = (const unsigned char *)kit_word(help); *p; p++)
        characters += (*p & 0xc0U) != 0x80U;
    /* Our localized hints use ordinary, non-combining glyphs. The kit
     * counts wide ones as two cells at six pixels per cell. */
    return kit_text_width(help, 1) > characters * 6 ||
           kit_text_width(help, 2) > WB_W - 16 ? 1 : 2;
}

/* Everything, after a press or a change. */
static void draw(void)
{
    if (helping) {
        draw_help();
        return;
    }
    u32 *fb = kit_canvas();
    set_now();
    wb_fill(fb, 0, 0, WB_X, WB_H, 0);
    wb_fill(fb, WB_W - WB_X, 0, WB_X, WB_H, 0);
    wb_fill(fb, WB_X, WB_UNDER_Y + 232, WB_W - 2 * WB_X, WB_H - WB_UNDER_Y - 232, 0);
    wb_main(fb, skin, &now);
    if (eq_view) {
        wb_eq(fb, skin, eq_on, gain, lit);
        const char *help = eq_help();
        kit_text_center(WB_UNDER_Y + 234, eq_help_scale(help), KIT_QUIET, help);
    } else {
        wb_eq_shut(fb, skin);
        draw_rows();
    }
    kit_changed(0, 0, WB_W, WB_H);
}

/* A step of the clock: only the player window moved. */
static void draw_player(void)
{
    set_now();
    wb_main(kit_canvas(), skin, &now);
    kit_changed(WB_X, WB_MAIN_Y, 550, 232);
}

/* A button or the player wakes us even without a deadline. The help card
 * hides the running title and the bars, including while music plays. */
static int next_frame(int lit_panel)
{
    if (helping)
        return -1;
    /* A song can end while the panel is off. Show its changed state again
     * when the light comes back, even if there is no song after it. */
    if (!lit_panel && playing >= 0)
        return 1000;
    if (!idle && !paused)
        return lit_panel ? TICK_MS : 1000;
    for (int i = 0; i < WB_BARS; i++)
        if (now.bar[i] || now.peak[i])
            return lit_panel ? TICK_MS : 1000;
    int64_t at = said_until;
    if (wb_length(now.title) > WB_TITLE_CHARS && (!at || scrolled_at + 250 < at))
        at = scrolled_at + 250;
    if (!at)
        return -1;
    if (!lit_panel)
        return 1000;
    int64_t left = at - clock_ms();
    return left > 0 ? (int)left : 0;
}

static void tick(void)
{
    static int64_t next;
    static int beat;
    int64_t time = clock_ms();
    if (time < next && (!said_until || time < said_until) && time - scrolled_at < 250)
        return;
    next = time + TICK_MS;
    if (!idle && beat++ % 4 == 0)
        send_text(ASK_TIME);
    u8 level[WB_BARS] = { 0 };
    if (watching && !idle && !paused && position_at) {
        double since = ((double)time - position_at) / 1000.0;
        double heard = position + (since < 0.5 ? since : 0.5);
        tap_follow(heard);
        measure(level);
    }
    for (int i = 0; i < WB_BARS; i++) {
        static int fall;
        int bar = now.bar[i] > 2 ? now.bar[i] - 2 : 0;
        now.bar[i] = (u8)(level[i] > bar ? level[i] : bar);
        if (i == 0)
            fall = (fall + 1) % 3;
        if (now.bar[i] >= now.peak[i])
            now.peak[i] = now.bar[i];
        else if (!fall && now.peak[i])
            now.peak[i]--;
    }
    if (time - scrolled_at >= 250) {
        scrolled_at = time;
        now.scroll++;
    }
    draw_player();
}

/* The panel is off: nothing to measure and nothing to draw. */
static int dark(void)
{
    const char *path = getenv("BIRD_WARBLER_LIGHT") ? getenv("BIRD_WARBLER_LIGHT")
                                                    : BIRD_DEVICE_BACKLIGHT_DIRECTORY "/brightness";
    char value = 0;
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return 0;
    ssize_t n = read(fd, &value, 1);
    close(fd);
    return n == 1 && value == '0';
}

/* ---- buttons ---- */

static void seek(int seconds)
{
    char command[96];
    if (idle)
        return;
    snprintf(command, sizeof(command), "{\"command\":[\"seek\",%d,\"relative\"]}\n", seconds);
    send_text(command);
    position_at = 0;
    send_text(ASK_TIME);
}

static void next_skin(void)
{
    char text[96], name[256];
    if (!skin_count) {
        say("NO SKINS IN LISTEN/WARBLER");
        return;
    }
    /* X can pass a broken skin. Keep the old choice for the next start. */
    skin_cursor = skin_cursor + 1 >= skin_count ? -1 : skin_cursor + 1;
    if (!(skin_cursor < 0 ? own_skin() : convert_skin(skins[skin_cursor]))) {
        say("THAT SKIN CAN'T BE READ");
        return;
    }
    if (skin_cursor < 0) {
        drop_skin_file();
        strcpy(chosen_skin, "warbler");
        say("SKIN: WARBLER");
    } else {
        strcpy(chosen_skin, skins[skin_cursor]);
        snprintf(text, sizeof(text), "SKIN: %s", short_name(chosen_skin, name, sizeof(name)));
        say(text);
    }
    save_state();
}

static void eq_press(int button)
{
    if (button == KIT_LEFT || button == KIT_RIGHT) {
        lit += button == KIT_LEFT ? -1 : 1;
        lit = lit < -1 ? -1 : lit > WB_BANDS ? WB_BANDS : lit;
        return;
    }
    if (button == KIT_A && lit < 0)
        eq_on = !eq_on;
    else if (button == KIT_A)
        eq_on = 1;
    else if (button == KIT_X)
        memset(gain, 0, sizeof(gain));
    else if ((button == KIT_UP || button == KIT_DOWN) && lit >= 0) {
        gain[lit] += button == KIT_UP ? 2 : -2;
        gain[lit] = gain[lit] < -12 ? -12 : gain[lit] > 12 ? 12 : gain[lit];
        eq_on = 1;
    } else {
        return;
    }
    set_filters();
    save_state();
}

static void press(int button)
{
    char text[64];
    if (helping) {
        helping = 0;
        write_whole("help-seen", "1\n");
        if (button == KIT_X)
            next_skin();
        return;
    }
    switch (button) {
    case KIT_L1:
    case KIT_R1:
        step(button == KIT_L1 ? -1 : 1, 0);
        cursor = playing < 0 ? 0 : playing;
        return;
    case KIT_L2:
    case KIT_R2:
        volume += button == KIT_L2 ? -5 : 5;
        volume = volume < 0 ? 0 : volume > 100 ? 100 : volume;
        set_volume();
        snprintf(text, sizeof(text), "VOLUME: %d%%", volume);
        say(text);
        save_state();
        return;
    case KIT_START:
        helping = 1;
        return;
    case KIT_Y:
        eq_view = !eq_view;
        return;
    case KIT_B:
        if (eq_view)
            eq_view = 0;
        else
            leaving = 1;
        return;
    default:
        break;
    }
    if (eq_view) {
        eq_press(button);
        return;
    }
    switch (button) {
    case KIT_UP:
        cursor = cursor ? cursor - 1 : songs ? songs - 1 : 0;
        break;
    case KIT_DOWN:
        cursor = cursor + 1 < songs ? cursor + 1 : 0;
        break;
    case KIT_LEFT:
    case KIT_RIGHT:
        seek(button == KIT_LEFT ? -5 : 5);
        break;
    case KIT_A:
        if (cursor != playing || idle) {
            play(cursor);
        } else {
            send_text("{\"command\":[\"cycle\",\"pause\"]}\n");
            paused = !paused;
            stay_awake(!paused);
        }
        break;
    case KIT_X:
        stop();
        break;
    case KIT_SELECT:
        /* Off, repeat all, shuffle. */
        if (shuffle)
            shuffle = 0;
        else if (repeat_all)
            repeat_all = 0, shuffle = 1;
        else
            repeat_all = 1;
        say(shuffle ? "SHUFFLE" : repeat_all ? "REPEAT ALL" : "IN ORDER");
        save_state();
        break;
    default:
        break;
    }
}

static const char *env(const char *name, const char *otherwise)
{
    const char *value = getenv(name);
    return value ? value : otherwise;
}

static void player_ready(void *unused)
{
    (void)unused;
    kit_post();
}

/* The list is ready to show while the player starts. Leave commands that
 * need a player, including the next skin, in their usual order. */
static int wait_on_help(struct pollfd *files, nfds_t n, int ms)
{
    if (!helping || try_skin)
        return poll(files, n, ms);
    for (nfds_t i = 0; i < n; i++)
        files[i].revents = 0;
    kit_watch(files, (int)n, player_ready, NULL);
    struct kit_event event = kit_wait(ms);
    kit_watch(NULL, 0, NULL, NULL);
    if (event.type == KIT_QUIT) {
        leaving = 1;
        errno = ECANCELED;
        return -1;
    }
    if (event.type == KIT_PRESS) {
        if (event.code == KIT_X)
            try_skin = 1;
        else {
            press(event.code);
            draw();
            kit_show();
        }
    }
    return 0;
}

int main(int argc, char **argv)
{
    char last[PATH_SIZE] = "", path[600];
    snprintf(home, sizeof(home), "%s", env("BIRD_HOME", "."));
    snprintf(app, sizeof(app), "%s", env("BIRD_APP", "."));
    snprintf(media, sizeof(media), "%s", env("BIRD_MEDIA", "/storage/media"));
    snprintf(run_folder, sizeof(run_folder), "%s", env("BIRD_WARBLER_RUN", "/run/bird"));
    snprintf(ipc, sizeof(ipc), "%s/warbler.ipc", run_folder);
    snprintf(lease_path, sizeof(lease_path), "%s/stay-awake", run_folder);
    snprintf(path, sizeof(path), "%s/help-seen", home);
    helping = access(path, F_OK) != 0;
    if (!kit_open(0))
        return 1;
    if (helping) {
        /* The buttons page uses neither a skin nor a list of songs. */
        draw();
        kit_show();
    }
    if (!read_state(chosen_skin, sizeof(chosen_skin))) {
        /* Never save defaults over a choice we couldn't read. */
        kit_message("WARBLER DECK", "Couldn't open it.");
        kit_close();
        return 1;
    }
    find_skins();
    for (int i = 0; i < skin_count; i++)
        if (!strcmp(chosen_skin, skins[i]))
            skin_cursor = i;
    /* One skin and no choice made: it was put there to be used. */
    if (!chosen_skin[0] && skin_count == 1) {
        skin_cursor = 0;
        if (convert_skin(skins[0]))
            strcpy(chosen_skin, skins[0]);
    } else if (skin_cursor >= 0) {
        snprintf(path, sizeof(path), "%s/skin.bin", home);
        if (!read_skin(path))
            convert_skin(skins[skin_cursor]);
    } else {
        if (!chosen_skin[0] && skin_count)
            strcpy(chosen_skin, "warbler");
        drop_skin_file();
    }
    if (!skin) {
        int loaded = own_skin();
        if (!loaded || skin_cursor >= 0)
            kit_message("WARBLER DECK", "THAT SKIN CAN'T BE READ");
        if (!loaded) {
            kit_close();
            return 1;
        }
    }

    int autoplay = argc > 1 && argv[1][0] == '/';
    if (autoplay) {
        snprintf(last, sizeof(last), "%s", argv[1]);
    } else {
        snprintf(path, sizeof(path), "%s/last", home);
        FILE *file = bird_read(path);
        if (file) {
            if (!fgets(last, sizeof(last), file))
                last[0] = 0;
            fclose(file);
            last[strcspn(last, "\n")] = 0;
        }
    }
    if (last[0] && song_file(last) && access(last, R_OK) == 0)
        cursor = gather(last);
    else if (autoplay)
        kit_message("WARBLER DECK", "Couldn't open it.");
    if (!helping) {
        draw();
        kit_show();
    }
    /* This list cannot grow while the player is open. With no songs the
     * buttons still change settings, but nothing can start playback. */
    if (songs) {
        snprintf(path, sizeof(path), "%s/no-spectrum", home);
        spectrum_wanted = access(path, F_OK) != 0;
        srand((unsigned)time(NULL));
        if (!start_mpv(autoplay)) {
            if (!leaving)
                kit_message("WARBLER DECK", "THE PLAYER DID NOT START.");
            free(skin);
            kit_close();
            return !leaving;
        }
        set_volume();
        if (eq_on)
            set_filters();
        if (autoplay)
            play(cursor);
        if (try_skin) {
            press(KIT_X);
            draw();
        }
        static struct pollfd watched = { .events = POLLIN };
        watched.fd = sock;
        kit_watch(&watched, 1, mpv_ready, &watched);
    }
    while (!leaving) {
        int lit_panel = !dark();
        watching = lit_panel && spectrum_wanted;
        if (!watching || idle)
            tap_stop();         /* nobody looks: it costs nothing */
        struct kit_event event = {0};
        if (!songs || sock >= 0)
            event = kit_wait(next_frame(lit_panel));
        if (event.type == KIT_QUIT)
            break;
        if (songs && sock < 0) {
            kit_watch(NULL, 0, NULL, NULL);
            kit_message("WARBLER DECK", "THE PLAYER STOPPED.");
            break;
        }
        if (event.type == KIT_PRESS ||
            (event.type == KIT_REPEAT && (event.code <= KIT_RIGHT || event.code == KIT_L2 ||
                                          event.code == KIT_R2))) {
            press(event.code);
            if (!leaving)
                draw();
        } else if (lit_panel) {
            static int last_playing = -1, last_state;
            if (playing != last_playing || (idle ? 0 : 1) != last_state) {
                if (playing != last_playing && playing >= 0)
                    cursor = playing;
                last_playing = playing;
                last_state = idle ? 0 : 1;
                if (!helping)
                    draw();
            }
            if (!helping)
                tick();
        }
    }
    save_state();
    stay_awake(0);
    tap_stop();
    if (sock >= 0)
        send_text("{\"command\":[\"quit\"]}\n");
    if (sock >= 0)
        close(sock);
    player_finish(mpv, sock >= 0 ? 1000 : 0);
    if (songs)
        unlink(ipc);
    free(skin);
    kit_close();
    return 0;
}
