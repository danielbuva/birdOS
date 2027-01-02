/* TV: live channels over Wi-Fi from the owner's own lists (apps/tv/README.md).
 * SPDX-License-Identifier: GPL-2.0-or-later */
#define _GNU_SOURCE
#include <errno.h>
#include "bird-kit-layout.h"
#include "bird-online.h"
#include "bird-read.h"
#include "bird-write.h"
#include "radio.h"
#include "player-start.h"
#include "tv.h"

#include <dirent.h>
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <sys/timerfd.h>
#include <time.h>
#include <unistd.h>

#define AGENT "birdOS-tv/1"
#define SOURCES 32
#define VARIANTS 16
#define FRESH_LIST (12 * 3600)
#define BANNER_MS 4000
#define SETTLE_MS 10000      /* playing this long: downloads may go on */
#define HELD_MS 220          /* while a button repeats, only the last channel is opened */

enum { W_PLAYER, W_TIMER, W_LIST, W_GUIDE, W_PROBE, W_WIFI, WATCHED };
enum net { NET_JOINING, NET_UP, NET_NONE_SAVED, NET_FAILED, NET_NO_WIFI, NET_OFF };

static struct radio_player player;
static bool player_failed;
static struct pollfd watched[WATCHED];
static enum net net = NET_JOINING;
static struct online wifi;
static bool watching;
static const char *note;

static char home[512], files[512], folder[600], run[256], curl[256];
static char favorites_dir[600];
static int minutes;          /* the sleep timer, 0 is off */
static bool best;            /* quality */

/* ---- The sources: lists on the card, links on the card, links typed here ---- */

struct source { char key[TV_URL]; char name[64]; bool typed; };
static struct source sources[SOURCES];
static int source_count, current = -1;
static bool possible_favorite;

/* The list in use. */
static struct tv_list list;
static bool have_list, list_newer;
static struct tv_guide *guide;

static uint64_t name_hash(const char *s)
{
    uint64_t h = 1469598103934665603ull;
    while (*s)
        h = (h ^ (unsigned char)*s++) * 1099511628211ull;
    return h;
}

/* Where a link's list, or a guide, is kept. */
static void cache_path(char *out, size_t size, const char *kind, const char *url)
{
    snprintf(out, size, "%s/%s-%016llx", files, kind, (unsigned long long)name_hash(url));
}

static void list_path(char *out, size_t size)
{
    if (tv_web(sources[current].key))
        cache_path(out, size, "list", sources[current].key);
    else
        snprintf(out, size, "%s", sources[current].key);
}

static void add_source(const char *key, const char *name, bool typed)
{
    for (int i = 0; i < source_count; i++)
        if (!strcmp(sources[i].key, key))
            return;
    if (source_count == SOURCES)
        return;
    struct source *s = &sources[source_count++];
    snprintf(s->key, sizeof(s->key), "%s", key);
    snprintf(s->name, sizeof(s->name), "%s", name);
    s->typed = typed;
}

static int by_key(const void *a, const void *b)
{
    return strcasecmp(((const struct source *)a)->key, ((const struct source *)b)->key);
}

static void read_sources(void)
{
    char path[900], url[TV_URL], name[64];
    source_count = 0;
    possible_favorite = false;
    DIR *d = opendir(folder);
    struct dirent *e;
    while (d && source_count < SOURCES && (e = readdir(d))) {
        const char *dot = strrchr(e->d_name, '.');
        if (e->d_name[0] == '.' || !dot)
            continue;
        bool link = !strcasecmp(dot, ".txt") || !strcasecmp(dot, ".url");
        if (!link && strcasecmp(dot, ".m3u") && strcasecmp(dot, ".m3u8"))
            continue;
        snprintf(path, sizeof(path), "%s/%s", folder, e->d_name);
        snprintf(name, sizeof(name), "%.*s", (int)(dot - e->d_name), e->d_name);
        if (link) {
            if (tv_link_read(path, url, sizeof(url)))
                add_source(url, name, false);
        } else if (tv_is_list(path))
            add_source(path, name, false);
        else if (!strcasecmp(dot, ".m3u"))
            possible_favorite = true;
    }
    if (d)
        closedir(d);
    qsort(sources, (size_t)source_count, sizeof(*sources), by_key);
    if (source_count == SOURCES)
        return;
    snprintf(path, sizeof(path), "%s/links", home);
    FILE *f = bird_read(path);
    for (int n = 1; f && source_count < SOURCES && fgets(url, sizeof(url), f); n++) {
        url[strcspn(url, "\r\n")] = 0;
        if (tv_web(url)) {
            snprintf(name, sizeof(name), "Link %d", n);
            add_source(url, name, true);
        }
    }
    if (f)
        fclose(f);
}

static void write_line(const char *file, const char *text)
{
    char path[600], tmp[610];
    snprintf(path, sizeof(path), "%s/%s", home, file);
    snprintf(tmp, sizeof(tmp), "%s.new", path);
    FILE *f = fopen(tmp, "we");
    if (!f)
        return;
    bool ok = fprintf(f, "%s\n", text) > 0;
    ok = !fclose(f) && ok;
    if (ok)
        rename(tmp, path);
}

static void read_line(const char *file, char *out, size_t size)
{
    char path[600];
    snprintf(path, sizeof(path), "%s/%s", home, file);
    FILE *f = bird_read(path);
    *out = 0;
    if (f) {
        if (fgets(out, (int)size, f))
            out[strcspn(out, "\r\n")] = 0;
        fclose(f);
    }
}

/* ---- Downloads. Addresses often hold a login: curl reads them from a pipe,
 * so they are in no command line, and nothing here prints one. ---- */

struct job { pid_t pid; int fd, out; char path[700]; bool failed, stopped, group; };
static struct job listing = { .fd = -1, .out = -1 }, guiding = { .fd = -1, .out = -1 }, probe = { .fd = -1, .out = -1 };

static void quoted(FILE *f, const char *key, const char *value)
{
    fprintf(f, "%s = \"", key);
    for (; *value; value++) {
        if (*value == '"' || *value == '\\')
            fputc('\\', f);
        if ((unsigned char)*value >= 0x20)
            fputc(*value, f);
    }
    fputs("\"\n", f);
}

/* body: a file, or NULL for out. With body, out receives the address the
 * answer finally came from. */
static pid_t curl_start(const char *url, const char *body, int out, const char *agent,
                        const char *referrer, const char *seconds, const char *most)
{
    int in[2];
    if (pipe2(in, O_CLOEXEC))
        return -1;
    FILE *config = fdopen(in[1], "w");
    pid_t pid = config ? fork() : -1;
    if (!pid) {
        int null = open("/dev/null", O_WRONLY);
        dup2(in[0], 0);
        dup2(out >= 0 ? out : null, 1);
        dup2(null, 2);
        execl(curl, curl, "--silent", "--fail", "--location", "--compressed", "--proto", "=http,https",
              "--proto-redir", "=http,https", "--connect-timeout", "8", "--max-time", seconds,
              "--max-filesize", most, "--output", body ? body : "-", "--write-out",
              body ? "%{url_effective}" : "", "--config", "-", (char *)NULL);
        _exit(127);
    }
    close(in[0]);
    if (config) {
        quoted(config, "url", url);
        quoted(config, "user-agent", agent && *agent ? agent : AGENT);
        if (referrer && *referrer)
            quoted(config, "referer", referrer);
        fclose(config);
    } else
        close(in[1]);
    return pid;
}

static void job_end(struct job *j, int watch, bool force)
{
    if (j->pid > 0) {
        if (force) {
            if (kill(j->group ? -j->pid : j->pid, SIGKILL) && j->group)
                kill(j->pid, SIGKILL);
            kill(j->group ? -j->pid : j->pid, SIGCONT);
        }
        int status;
        pid_t done;
        do
            done = waitpid(j->pid, &status, 0);
        while (done < 0 && errno == EINTR);
        j->failed = force || done != j->pid || !WIFEXITED(status) || WEXITSTATUS(status);
        j->pid = 0;
    }
    if (j->fd >= 0)
        close(j->fd);
    if (j->out >= 0)
        close(j->out);
    j->fd = j->out = -1;
    watched[watch].fd = -1;
    j->stopped = false;
}

static void job_watch(struct job *j, int watch)
{
    j->fd = j->pid > 0 ? player_pidfd(j->pid) : -1;
    watched[watch].fd = j->fd;
    if (j->fd < 0) {
        /* No reply can wake the page. Stop the child and finish here. */
        job_end(j, watch, true);
        j->failed = true;
        if (watch == W_LIST)
            kit_post();
    }
}

/* Downloads wait while a channel opens: its first picture comes first. */
static void jobs_pause(bool pause)
{
    struct job *const all[] = { &listing, &guiding };
    for (int i = 0; i < 2; i++)
        if (all[i]->pid > 0 && all[i]->stopped != pause) {
            /* The first list is what the person waits for. */
            if (pause && all[i] == &listing && !have_list)
                continue;
            kill(all[i]->group ? -all[i]->pid : all[i]->pid, pause ? SIGSTOP : SIGCONT);
            all[i]->stopped = pause;
        }
}

static void list_fetch(void)
{
    char tmp[720];
    if (current < 0 || !tv_web(sources[current].key) || net != NET_UP || listing.pid > 0)
        return;
    list_path(listing.path, sizeof(listing.path));
    snprintf(tmp, sizeof(tmp), "%s.new", listing.path);
    listing.failed = false;
    listing.pid = curl_start(sources[current].key, tmp, -1, NULL, NULL, "90", "67108864");
    job_watch(&listing, W_LIST);
}

static void guide_path(char *out, size_t size)
{
    cache_path(out, size, "guide", list.guide);
}

/* A guide can be 100 MB of XML: a process of its own reads it as it arrives. */
static void guide_child(const char *path, const struct tv_ids *ids, bool gzip)
{
    char tmp[720];
    snprintf(tmp, sizeof(tmp), "%s.new", path);
    int raw[2], plain[2];
    if (pipe2(raw, O_CLOEXEC))
        _exit(1);
    pid_t down = curl_start(list.guide, NULL, raw[1], NULL, NULL, "600", "268435456"), unzip = 0;
    close(raw[1]);
    int from = raw[0];
    if (gzip) {
        if (pipe2(plain, O_CLOEXEC))
            _exit(1);
        if (!(unzip = fork())) {
            dup2(raw[0], 0);
            dup2(plain[1], 1);
            execlp("gzip", "gzip", "-dc", (char *)NULL);
            _exit(127);
        }
        close(raw[0]);
        close(plain[1]);
        from = plain[0];
    }
    FILE *out = fopen(tmp, "we");
    long kept = out ? tv_guide_filter(from, ids, time(NULL), out) : 0;
    close(from);
    int status = 1;
    waitpid(down, &status, 0);
    if (unzip > 0)
        waitpid(unzip, NULL, 0);
    if (kept < 0)
        _exit(2);
    bool ok = out && !fclose(out) && WIFEXITED(status) && !WEXITSTATUS(status) && !rename(tmp, path);
    if (!ok)
        unlink(tmp);
    _exit(ok ? 0 : 1);
}

static bool guide_gzip;

static void guide_fetch(void)
{
    struct stat st;
    if (!have_list || !*list.guide || net != NET_UP || guiding.pid > 0)
        return;
    guide_path(guiding.path, sizeof(guiding.path));
    if (!stat(guiding.path, &st) && time(NULL) - st.st_mtime < FRESH_LIST)
        return;
    struct tv_ids *ids = tv_ids(&list);
    if (!ids)
        return;
    guiding.failed = false;
    guiding.pid = fork();
    if (!guiding.pid) {
        setpgid(0, 0);
        (void)!nice(19);
        guide_child(guiding.path, ids, guide_gzip || strcasestr(list.guide, ".gz"));
    }
    tv_ids_free(ids);
    if (guiding.pid > 0)
        setpgid(guiding.pid, guiding.pid);
    guiding.group = true;
    job_watch(&guiding, W_GUIDE);
}

static void guide_load(void)
{
    char path[700];
    tv_guide_close(guide);
    guide = NULL;
    if (have_list && *list.guide) {
        guide_path(path, sizeof(path));
        guide = tv_guide_open(path);
    }
}

/* ---- The list in use ---- */

static void list_close(void)
{
    if (have_list)
        tv_list_close(&list);
    have_list = false;
    tv_guide_close(guide);
    guide = NULL;
}

static void list_load(void)
{
    char path[700];
    list_close();
    list_newer = false;
    if (current < 0)
        return;
    list_path(path, sizeof(path));
    have_list = tv_list_open(&list, path);
    if (have_list && list.stream) {
        /* The link is one stream's own playlist: it is the only channel. */
        static char one[TV_URL + 80];
        int n = snprintf(one, sizeof(one), "#EXTM3U\n#EXTINF:-1,%s\n%s\n", sources[current].name, sources[current].key);
        tv_list_close(&list);
        have_list = tv_web(sources[current].key) && tv_list_parse(&list, one, (size_t)n);
    }
    guide_load();
}

/* Opens what there is at once, and asks for a newer copy behind it. */
static void use_source(int i)
{
    struct stat st;
    char path[700];
    job_end(&listing, W_LIST, true);
    job_end(&guiding, W_GUIDE, true);
    current = i;
    guide_gzip = false;
    write_line("source", sources[i].key);
    list_load();
    list_path(path, sizeof(path));
    listing.failed = !have_list && !tv_web(sources[i].key);
    if (tv_web(sources[i].key) && (stat(path, &st) || !have_list || time(NULL) - st.st_mtime > FRESH_LIST))
        list_fetch();
    guide_fetch();
}

/* ---- Playing ---- */

struct variant { char from[TV_URL], to[TV_URL]; };
static struct variant variants[VARIANTS];
static int variant_next;

/* The channels being walked through, and where we are. */
static struct tv_list *playing;
static const uint32_t *order;
static int order_count, position, before = -1;
static struct tv_list single;    /* the last one, or a file opened from the menu */
static char name[160], id[128], address[TV_URL], opened[TV_URL];
static bool unsaved, shown_picture;
static long banner_until, settled_at, open_at;

/* Only a group or search needs an index. All other lists already have
 * their channels in the order shown on screen. */
static const struct tv_channel *row_channel(const struct tv_list *from, const uint32_t *index, int row)
{
    return &from->channel[index ? index[row] : (uint32_t)row];
}

static const struct tv_channel *channel(void)
{
    return row_channel(playing, order, position);
}

static const char *variant_of(const char *url)
{
    for (int i = 0; i < VARIANTS; i++)
        if (!strcmp(variants[i].from, url))
            return variants[i].to;
    return NULL;
}

static void variant_keep(const char *from, const char *to)
{
    struct variant *v = &variants[variant_next++ % VARIANTS];
    snprintf(v->from, sizeof(v->from), "%s", from);
    snprintf(v->to, sizeof(v->to), "%s", to);
}

static void variant_drop(const char *from)
{
    for (int i = 0; i < VARIANTS; i++)
        if (!strcmp(variants[i].from, from))
            variants[i].from[0] = 0;
}

/* ---- Measuring a trial: only while BIRD_FILES/measure is there ---- */

static struct {
    FILE *out;
    int tour_ms;            /* each channel this long, by itself; 0: the person presses */
    long tour_at, start, from, picture;
    int steps, channel;
    unsigned long long player_ticks, app_ticks;
    long dropped, late, width, height;
    long stalls, stalled_at, stalled_ms, underruns;
    long sample_at, samples;
    long long current_ua;
    char codec[24], hwdec[24];
} meter;

/* Processor time of one process, its threads included, in milliseconds. */
static unsigned long long cpu_ms(pid_t pid)
{
    char path[40], line[600];
    snprintf(path, sizeof(path), "/proc/%d/stat", (int)pid);
    FILE *f = pid > 0 ? fopen(path, "re") : NULL;
    size_t n = f ? fread(line, 1, sizeof(line) - 1, f) : 0;
    if (f)
        fclose(f);
    line[n] = 0;
    const char *after = strrchr(line, ')');
    unsigned long long user = 0, system = 0;
    if (!after || sscanf(after + 1, " %*c %*d %*d %*d %*d %*d %*u %*u %*u %*u %*u %llu %llu", &user, &system) != 2)
        return 0;
    return (user + system) * 1000 / (unsigned long long)sysconf(_SC_CLK_TCK);
}

/* The number after a word in a small file of the kernel's, or -1. An empty word: the first number. */
static long long number_in(const char *path, const char *word)
{
    char text[4096];
    FILE *f = fopen(path, "re");
    size_t n = f ? fread(text, 1, sizeof(text) - 1, f) : 0;
    if (f)
        fclose(f);
    text[n] = 0;
    const char *at = strstr(text, word);
    long long number = -1;
    if (!at || sscanf(at + strlen(word), "%lld", &number) != 1)
        return -1;
    return number;
}

#define BATTERY "/sys/class/power_supply/battery/"
#define SAMPLE_MS 5000

/* The battery's current, read now and then: one reading says little. Its sign is the driver's. */
static void meter_sample(void)
{
    meter.sample_at = kit_now() + SAMPLE_MS;
    long long ua = number_in(BATTERY "current_now", "");
    if (ua == -1)
        return;
    meter.current_ua += ua;
    meter.samples++;
}

/* Wi-Fi's signal in dBm, or 0. */
static int meter_signal(void)
{
    char text[1024];
    FILE *f = fopen("/proc/net/wireless", "re");
    size_t n = f ? fread(text, 1, sizeof(text) - 1, f) : 0;
    if (f)
        fclose(f);
    text[n] = 0;
    const char *at = strstr(text, "wlan0:");
    int level = 0;
    if (!at || sscanf(at + 6, " %*s %*d. %d", &level) != 1)
        return 0;
    return level;
}

/* A stop in the middle of a channel: the buffer ran dry or the stream broke off. */
static void meter_stall(bool stalled)
{
    if (!meter.from)
        return;
    if (stalled && !meter.stalled_at) {
        meter.stalls++;
        meter.stalled_at = kit_now();
    } else if (!stalled && meter.stalled_at) {
        meter.stalled_ms += kit_now() - meter.stalled_at;
        meter.stalled_at = 0;
    }
}

/* One line for the channel that is being left. No name and no address. */
static void meter_line(void)
{
    if (!meter.out || !meter.from)
        return;
    long held = kit_now() - meter.from;
    meter_stall(false);
    meter_sample();
    char battery[24] = "-";
    FILE *charge = fopen(BATTERY "status", "re");
    if (charge) {
        if (fscanf(charge, "%23s", battery) != 1)
            strcpy(battery, "-");
        fclose(charge);
    }
    char status[40];
    snprintf(status, sizeof(status), "/proc/%d/status", (int)player.pid);
    fprintf(meter.out, "channel=%d picture_ms=%ld held_ms=%ld size=%ldx%ld codec=%s hwdec=%s dropped=%ld late=%ld "
            "player_cpu_ms=%llu app_cpu_ms=%llu player_kb=%lld free_kb=%lld temp_mc=%lld cpu_khz=%lld "
            "stalls=%ld stalled_ms=%ld underruns=%ld signal_dbm=%d battery=%s current_ua=%lld voltage_uv=%lld\n", meter.channel, meter.picture, held, meter.width, meter.height,
            *meter.codec ? meter.codec : "-", *meter.hwdec ? meter.hwdec : "-", meter.dropped, meter.late,
            cpu_ms(player.pid) - meter.player_ticks, cpu_ms(getpid()) - meter.app_ticks,
            number_in(status, "VmRSS:"), number_in("/proc/meminfo", "MemAvailable:"),
            number_in("/sys/class/thermal/thermal_zone0/temp", ""),
            number_in("/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq", ""),
            meter.stalls, meter.stalled_ms, meter.underruns, meter_signal(), battery,
            meter.samples ? meter.current_ua / meter.samples : -1, number_in(BATTERY "voltage_now", ""));
    fflush(meter.out);
    meter.from = 0;
}

static void meter_channel(void)
{
    if (!meter.out)
        return;
    meter_line();
    meter.from = meter.start ? meter.start : kit_now(); /* the first one: from the press */
    meter.start = 0;
    meter.picture = -1;
    meter.channel = position + 1;
    meter.dropped = meter.late = meter.width = meter.height = 0;
    meter.stalls = meter.stalled_at = meter.stalled_ms = meter.underruns = meter.samples = 0;
    meter.current_ua = 0;
    meter.sample_at = kit_now() + SAMPLE_MS;
    meter.codec[0] = meter.hwdec[0] = 0;
    meter.player_ticks = cpu_ms(player.pid);
    meter.app_ticks = cpu_ms(getpid());
}

static void meter_heard(const char *line)
{
    /* The player's own warning when the sound ran out of data. */
    if (strstr(line, "\"event\":\"log-message\"")) {
        if (strstr(line, "underrun"))
            meter.underruns++;
        return;
    }
    static const struct { const char *name; long *number; char *text; } wanted[] = {
        { "\"name\":\"decoder-frame-drop-count\"", &meter.dropped, NULL },
        { "\"name\":\"frame-drop-count\"", &meter.late, NULL },
        { "\"name\":\"width\"", &meter.width, NULL },
        { "\"name\":\"height\"", &meter.height, NULL },
        { "\"name\":\"video-format\"", NULL, meter.codec },
        { "\"name\":\"hwdec-current\"", NULL, meter.hwdec },
    };
    const char *data = strstr(line, "\"data\":");
    if (!data)
        return;
    data += 7;
    for (size_t i = 0; i < sizeof(wanted) / sizeof(*wanted); i++) {
        if (!strstr(line, wanted[i].name))
            continue;
        if (wanted[i].number)
            *wanted[i].number = atol(data);
        else if (*data == '"')
            snprintf(wanted[i].text, sizeof(meter.codec), "%.*s", (int)strcspn(data + 1, "\""), data + 1);
    }
}

static void meter_watch(void)
{
    radio_send(&player, "{\"command\":[\"request_log_messages\",\"warn\"]}\n");
    static const char *const properties[] = { "decoder-frame-drop-count", "frame-drop-count", "width", "height",
                                              "video-format", "hwdec-current" };
    for (size_t i = 0; i < sizeof(properties) / sizeof(*properties); i++) {
        char command[120];
        snprintf(command, sizeof(command), "{\"command\":[\"observe_property\",%zu,\"%s\"]}\n", i + 10, properties[i]);
        radio_send(&player, command);
    }
}

static void json(FILE *f, const char *s)
{
    for (; *s; s++) {
        if (*s == '"' || *s == '\\')
            fputc('\\', f);
        fputc((unsigned char)*s < 0x20 ? ' ' : *s, f);
    }
}

/* mpv's own settings stay from channel to channel, so every load says them all. */
static void settings(const struct tv_channel *c)
{
    static char lines[2 * TV_URL + 900];
    char agent[300], referrer[TV_URL];
    tv_copy(playing, c->agent, agent, sizeof(agent));
    tv_copy(playing, c->referrer, referrer, sizeof(referrer));
    FILE *f = fmemopen(lines, sizeof(lines), "w");
    if (!f)
        return;
    /* A failed warm start could not receive the request for a window.
     * Give it to the replacement player with the rest of this channel. */
    if (player_failed)
        fputs("{\"command\":[\"set_property\",\"force-window\",true]}\n", f);
    fputs("{\"command\":[\"set_property\",\"user-agent\",\"", f);
    json(f, *agent ? agent : AGENT);
    fputs("\"]}\n{\"command\":[\"set_property\",\"referrer\",\"", f);
    json(f, referrer);
    fprintf(f, "\"]}\n{\"command\":[\"set_property\",\"hls-bitrate\",\"%s\"]}\n", best ? "max" : "4000000");
    fclose(f);
    player.before = lines;
}

/* The playlist is read beside the player. A master playlist makes mpv look into
 * every size before it shows one; told the right one, it opens only that. */
static void probe_start(void)
{
    char path[700], agent[300], referrer[TV_URL];
    job_end(&probe, W_PROBE, true);
    if (!strcasestr(address, ".m3u8"))
        return;
    int out[2];
    if (pipe2(out, O_CLOEXEC))
        return;
    snprintf(path, sizeof(path), "%s/probe", run);
    snprintf(probe.path, sizeof(probe.path), "%s", path);
    tv_copy(playing, channel()->agent, agent, sizeof(agent));
    tv_copy(playing, channel()->referrer, referrer, sizeof(referrer));
    probe.pid = curl_start(address, probe.path, out[1], agent, referrer, "10", "262144");
    close(out[1]);
    probe.out = out[0];
    job_watch(&probe, W_PROBE);
}

static void probed(void)
{
    static char master[262144], base[TV_URL], chosen[TV_URL];
    ssize_t n = read(probe.out, base, sizeof(base) - 1);
    base[n > 0 ? n : 0] = 0;
    job_end(&probe, W_PROBE, false);
    FILE *f = probe.failed ? NULL : bird_read(probe.path);
    size_t size = f ? fread(master, 1, sizeof(master) - 1, f) : 0;
    if (f)
        fclose(f);
    unlink(probe.path);
    master[size] = 0;
    if (!size || strncmp(master, "#EXTM3U", 7))
        return;
    if (tv_variant(master, *base ? base : address, best, chosen, sizeof(chosen)) != 1) {
        variant_keep(address, address);
        return;
    }
    variant_keep(address, chosen);
    /* Already on screen: it is used from the next visit on. */
    if (watching && !shown_picture && player.state != RADIO_STOPPED) {
        snprintf(opened, sizeof(opened), "%s", chosen);
        radio_play(&player, chosen);
    }
}

static void banner(void);

static void open_channel(void)
{
    const struct tv_channel *c = channel();
    open_at = 0;
    shown_picture = false;
    meter_channel();
    jobs_pause(true);
    if (!tv_url(playing, c, address, sizeof(address))) {
        note = "This channel's address doesn't work";
        return;
    }
    const char *known = variant_of(address);
    snprintf(opened, sizeof(opened), "%s", known ? known : address);
    settings(c);
    player.ends = tv_is_file(address);
    if (!radio_play(&player, opened))
        note = "This channel's address doesn't work";
    else {
        unsaved = true;
        if (!known && net == NET_UP)
            probe_start();
    }
}

static void show_channel(void)
{
    tv_copy(playing, channel()->name, name, sizeof(name));
    tv_copy(playing, channel()->id, id, sizeof(id));
    banner_until = kit_now() + BANNER_MS;
    note = NULL;
}

/* ---- Over the picture ---- */

#define BANNER_Y 372
#define BANNER_H 108

static bool banner_up;

static void banner_hide(void)
{
    if (banner_up)
        radio_send(&player, "{\"command\":[\"overlay-remove\",1]}\n");
    banner_up = false;
}

/* Drawn with the kit's letters and handed to the player as a picture. */
static void banner(void)
{
    char line[320], path[300], command[600];
    const char *on = "", *next = "";
    tv_guide_at(guide, id, time(NULL), &on, &next);
    kit_fill(0, BANNER_Y, KIT_W, BANNER_H, KIT_BAR);
    snprintf(line, sizeof(line), "%d/%d", position + 1, order_count);
    kit_text_right(KIT_W - 16, BANNER_Y + 10, 2, KIT_BAR_TEXT, line);
    kit_text_cut(16, BANNER_Y + 8, KIT_W - 40 - kit_text_width(line, 2), 3, KIT_BAR_TEXT, name);
    if (note)
        snprintf(line, sizeof(line), "%s", note);
    else if (player.state != RADIO_PLAYING && player.untrusted)
        snprintf(line, sizeof(line), "%s", player.untrusted == 2 ? "Certificate out of date. Check the date."
                                                              : "This server's certificate isn't valid");
    else if (player.state == RADIO_CONNECTING)
        snprintf(line, sizeof(line), "%s", net == NET_JOINING ? "Joining Wi-Fi..." : "Connecting...");
    else if (player.state == RADIO_RECONNECTING)
        snprintf(line, sizeof(line), "%s", "Reconnecting...");
    else if (*on)
        snprintf(line, sizeof(line), "%s", on);
    else
        line[0] = 0;
    kit_text_cut(16, BANNER_Y + 46, KIT_W - 32, 2, KIT_BAR_TEXT, line);
    if (!note && player.state == RADIO_PLAYING && *next) {
        snprintf(line, sizeof(line), kit_word("NEXT: %s"), next);
        kit_text_cut(16, BANNER_Y + 70, KIT_W - 32, 2, KIT_BAR_TEXT, line);
    }
    snprintf(path, sizeof(path), "%s/tv-banner", run);
    FILE *f = fopen(path, "we");
    if (!f)
        return;
    static uint32_t row[KIT_W];
    const uint32_t *canvas = kit_canvas();
    for (int y = BANNER_Y; y < BANNER_Y + BANNER_H; y++) {
        for (int x = 0; x < KIT_W; x++)
            row[x] = canvas[y * KIT_W + x] | 0xff000000u;
        fwrite(row, 4, KIT_W, f);
    }
    if (fclose(f))
        return;
    snprintf(command, sizeof(command), "{\"command\":[\"overlay-add\",1,0,%d,\"%s\",0,\"bgra\",%d,%d,%d]}\n",
             BANNER_Y, path, KIT_W, BANNER_H, KIT_W * 4);
    radio_send(&player, command);
    banner_up = true;
}

/* ---- The one wait serves all of these ---- */

static void heard(struct radio_player *p, const char *line)
{
    (void)p;
    if (strstr(line, "\"event\":\"playback-restart\"")) {
        if (meter.from && meter.picture < 0)
            meter.picture = kit_now() - meter.from;
        shown_picture = true;
    } else if (meter.out)
        meter_heard(line);
}

static void rearm(void)
{
    long left = radio_player_timeout(&player), now = kit_now();
    /* A connecting banner stays up until the player answers. An expired
     * deadline for it would otherwise wake us every millisecond. */
    bool hide = watching && banner_up && player.state == RADIO_PLAYING;
    long const at[] = { settled_at, open_at, hide ? banner_until : 0 };
    for (int i = 0; i < 3; i++)
        if (at[i] && (left < 0 || at[i] - now < left))
            left = at[i] > now ? at[i] - now : 0;
    struct itimerspec t = { 0 };
    if (left >= 0) {
        if (!left)
            left = 1;
        t.it_value.tv_sec = left / 1000;
        t.it_value.tv_nsec = (left % 1000) * 1000000;
    }
    timerfd_settime(watched[W_TIMER].fd, 0, &t, NULL);
    watched[W_PLAYER].fd = radio_player_fd(&player);
}

/* With no list, last channel or favorite, leave the player out until a
 * list is added. A favorite can also arrive while the app is open. */
static void prepare_player(void)
{
    static bool started;
    if (!started) {
        started = true;
        radio_warm(&player);
        player_failed = radio_player_fd(&player) < 0;
        rearm();
    }
}

static void network_is(enum net now)
{
    net = now;
    if (net == NET_UP) {
        /* A channel chosen before Wi-Fi was up starts over, the quick way. */
        if (watching && !shown_picture && player.state != RADIO_STOPPED)
            open_channel();
        else
            radio_retry_now(&player);
        if (current >= 0) {
            char path[700];
            struct stat st;
            list_path(path, sizeof(path));
            if (tv_web(sources[current].key) && (stat(path, &st) || !have_list || time(NULL) - st.st_mtime > FRESH_LIST))
                list_fetch();
            guide_fetch();
        }
        if (watching)
            jobs_pause(true);
        settled_at = watching ? kit_now() + SETTLE_MS : 0;
    }
    kit_post();
}

static void wifi_ready(void)
{
    char reply[128];
    ssize_t n = read(wifi.out, reply, sizeof(reply) - 1);
    if (n < 0 && errno == EAGAIN)
        return;
    if (n > 0) {
        if (!strncmp(reply, "ready", 5))
            network_is(NET_UP);
        return;
    }
    int code = 0, status;
    if (waitpid(wifi.pid, &status, 0) == wifi.pid && WIFEXITED(status))
        code = WEXITSTATUS(status);
    wifi.pid = 0;
    watched[W_WIFI].fd = -1;
    close(wifi.out);
    network_is(code == ONLINE_OFF ? NET_OFF : code == ONLINE_NO_WIFI ? NET_NO_WIFI : code == ONLINE_NOT_CONNECTED ? NET_FAILED :
               code == ONLINE_NO_NETWORK ? NET_NONE_SAVED : NET_UP);
}

/* The new copy of a list goes in by name, so the one in use stays whole. */
static void list_fetched(void)
{
    char tmp[720];
    job_end(&listing, W_LIST, false);
    snprintf(tmp, sizeof(tmp), "%s.new", listing.path);
    struct tv_list trial;
    if (!listing.failed && tv_list_open(&trial, tmp) && (trial.stream || trial.channels)) {
        tv_list_close(&trial);
        if (!rename(tmp, listing.path))
            list_newer = true;
        else
            listing.failed = true;
    } else
        listing.failed = true;
    if (listing.failed)
        unlink(tmp);
    kit_post();
}

static void ready(void *data)
{
    (void)data;
    enum radio_state was = player.state;
    if (watched[W_TIMER].revents) {
        uint64_t ticks;
        (void)!read(watched[W_TIMER].fd, &ticks, sizeof(ticks));
    }
    if (watched[W_WIFI].revents)
        wifi_ready();
    if (watched[W_LIST].revents)
        list_fetched();
    if (watched[W_GUIDE].revents) {
        int status = 0;
        pid_t pid = guiding.pid;
        if (pid > 0 && waitpid(pid, &status, 0) == pid) {
            guiding.pid = 0;
            job_end(&guiding, W_GUIDE, false);
            if (WIFEXITED(status) && WEXITSTATUS(status) == 2 && !guide_gzip) {
                guide_gzip = true; /* packed, though its name didn't say so */
                guide_fetch();
            } else if (WIFEXITED(status) && !WEXITSTATUS(status)) {
                guide_load();
                kit_post();
            }
        }
    }
    bool picture = shown_picture;
    radio_player_step(&player);
    if (radio_player_fd(&player) >= 0)
        player_failed = false;
    if (watched[W_PROBE].revents)
        probed();
    long now = kit_now();
    if (open_at && now >= open_at)
        open_channel();
    if (watching && shown_picture && player.state == RADIO_PLAYING) {
        if (!picture)
            settled_at = now + SETTLE_MS;
        if (unsaved) {
            /* After the picture: a write and a sync take no time from it. */
            char path[600];
            snprintf(path, sizeof(path), "%s/last.m3u", home);
            tv_channel_write(path, playing, channel());
            unsaved = false;
        }
    }
    if (settled_at && now >= settled_at) {
        settled_at = 0;
        jobs_pause(false);
    }
    /* A size that stopped working: back to the channel's own address. */
    if (watching && player.state == RADIO_RECONNECTING && player.attempt && strcmp(opened, address)) {
        variant_drop(address);
        snprintf(opened, sizeof(opened), "%s", address);
        radio_play(&player, opened);
    }
    if (meter.out && watching && was != player.state && (was == RADIO_PLAYING || player.state == RADIO_PLAYING))
        meter_stall(was == RADIO_PLAYING && player.state == RADIO_RECONNECTING);
    if (watching && (was != player.state || picture != shown_picture)) {
        if (player.state == RADIO_PLAYING && was != RADIO_PLAYING)
            banner_until = now + BANNER_MS;
        if (banner_up || player.state != RADIO_PLAYING)
            banner();
        kit_post();
    }
    if (watching && banner_up && player.state == RADIO_PLAYING && now >= banner_until)
        banner_hide();
    rearm();
}

static void player_command(const char *command)
{
    radio_send(&player, command);
}

/* ---- Watching ---- */

static void step_channel(int by, bool held)
{
    if (order_count < 2)
        return;
    int to = (int)(((long)position + by % order_count + order_count) % order_count);
    before = position;
    position = to;
    show_channel();
    if (held) {
        open_at = kit_now() + HELD_MS;
        banner();
    } else {
        banner();
        open_channel();
    }
}

static void toggle_favorite(void)
{
    bool keep = !tv_is_favorite(favorites_dir, playing, channel());
    if (!tv_favorite(favorites_dir, playing, channel(), keep))
        note = "Couldn't save the favorite";
    else
        note = keep ? "Kept in Favorites" : "Removed from Favorites";
}

static void watch_picture(const char *title)
{
    kit_page("TV");
#if KIT_NARROW || KIT_TALL
    if (kit_text_width(title, 3) > KIT_W - 48) {
        int width = KIT_W - 48;
        int height = kit_text_height(width, 3, title);
        kit_text_wrap(24, KIT_H / 2 - height / 2, width, 3, KIT_TEXT, title);
        return;
    }
#endif
    kit_text_center(220 + (KIT_H-480)/2, 3, KIT_TEXT, title);
}

/* The panel is the player's until B. False: the handheld wants the app gone. */
static bool watch(struct tv_list *from, const uint32_t *channels, int count, int at)
{
    bool stay = true;
    prepare_player();
    playing = from;
    order = channels;
    order_count = count;
    position = at;
    before = -1;
    watching = true;
    banner_up = false;
    meter.start = kit_now();
    /* The one screen change: it goes on beside the network's work. */
    player_command("{\"command\":[\"set_property\",\"force-window\",true]}\n");
    show_channel();
    watch_picture(name);
    if (player_failed)
        kit_status("Couldn't open it.");
    kit_show();
    if (meter.out) {
        radio_warm(&player);
        meter_watch();
        meter.tour_at = kit_now() + meter.tour_ms;
    }
    open_channel();
    radio_sleep_after(&player, minutes); /* from when you sat down, not from each channel */
    banner();
    rearm();
    long asleep = -1;
    for (;;) {
        long left = meter.tour_ms ? meter.tour_at - kit_now() : 30000;
        if (meter.out && left > meter.sample_at - kit_now())
            left = meter.sample_at - kit_now();
        struct kit_event e = kit_wait(left > 0 ? (int)left : 0);
        if (meter.out && kit_now() >= meter.sample_at)
            meter_sample();
        /* The tour: every channel once, then every one again, then back to the home page. */
        if (meter.tour_ms && kit_now() >= meter.tour_at) {
            if (++meter.steps >= 2 * order_count)
                break;
            meter.tour_at = kit_now() + meter.tour_ms;
            step_channel(1, false);
            rearm();
        }
        /* A picture is being watched: the panel stays lit. */
        kit_light();
        struct timespec boot, awake;
        clock_gettime(CLOCK_BOOTTIME, &boot);
        clock_gettime(CLOCK_MONOTONIC, &awake);
        long slept = (long)(boot.tv_sec - awake.tv_sec);
        if (asleep >= 0 && slept > asleep + 1 && !player.ends)
            open_channel(); /* back from standby: the old connection is dead */
        asleep = slept;
        if (e.type == KIT_QUIT) {
            stay = false;
            break;
        }
        if (player.state == RADIO_STOPPED && !open_at)
            break; /* the film ended, or the sleep timer */
        if (e.type != KIT_PRESS && e.type != KIT_REPEAT)
            continue;
        bool held = e.type == KIT_REPEAT;
        if (e.code == KIT_UP || (e.code == KIT_R1 && !held))
            step_channel(1, held);
        else if (e.code == KIT_DOWN || (e.code == KIT_L1 && !held))
            step_channel(-1, held);
        else if ((e.code == KIT_LEFT || e.code == KIT_RIGHT) && player.ends)
            player_command(e.code == KIT_LEFT ? "{\"command\":[\"seek\",-10]}\n" : "{\"command\":[\"seek\",30]}\n");
        else if (held)
            continue;
        else if (e.code == KIT_B)
            break;
        else if (e.code == KIT_LEFT && before >= 0 && before != position) {
            /* The channel before this one. */
            int to = before;
            before = position;
            position = to;
            show_channel();
            banner();
            open_channel();
        } else if (e.code == KIT_A) {
            if (player.ends)
                player_command("{\"command\":[\"cycle\",\"pause\"]}\n");
            if (banner_up && !player.ends)
                banner_hide();
            else {
                note = NULL;
                banner_until = kit_now() + BANNER_MS;
                banner();
            }
        } else if (e.code == KIT_X || e.code == KIT_SELECT || e.code == KIT_Y) {
            if (e.code == KIT_Y)
                toggle_favorite();
            else {
                player_command(e.code == KIT_X ? "{\"command\":[\"cycle\",\"audio\"]}\n"
                                               : "{\"command\":[\"cycle\",\"sub\"]}\n");
                note = e.code == KIT_X ? "Next sound track" : "Next subtitles";
            }
            banner_until = kit_now() + BANNER_MS;
            banner();
        }
        rearm();
    }
    meter_line();
    meter.tour_ms = 0;
    open_at = settled_at = 0;
    watching = false;
    banner_hide();
    job_end(&probe, W_PROBE, true);
    radio_pause(&player, true);
    player_command("{\"command\":[\"set_property\",\"force-window\",false]}\n");
    jobs_pause(false);
    note = NULL;
    rearm();
    return stay;
}

/* ---- Screens ---- */

static const char *empty_text(void)
{
    if (net == NET_NONE_SAVED)
        return "Set up Wi-Fi in Settings > Network > Wi-Fi";
    if (net == NET_NO_WIFI)
        return "This system has no Wi-Fi";
    if (net == NET_OFF)
        return "Wi-Fi is off";
    if (listing.failed || net == NET_FAILED)
        return "Couldn't load your list";
    return "Getting your list...";
}

static const char *channel_label(void *data, int row)
{
    static char text[160];
    return tv_copy(&list, row_channel(&list, data, row)->name, text, sizeof(text));
}

static const char *channel_value(void *data, int row)
{
    return tv_is_favorite(favorites_dir, &list, row_channel(&list, data, row)) ? "*" : NULL;
}

static void now_on(const struct tv_channel *c)
{
    char key[128];
    const char *on = "", *next;
    tv_copy(&list, c->id, key, sizeof(key));
    tv_guide_at(guide, key, time(NULL), &on, &next);
    kit_status(on);
}

static bool select_rows(struct kit_list *rows, int group, const char *word)
{
    if (group < 0 && !word) {
        rows->count = list.channels;
        return true;
    }
    int room = group > 0 ? list.group[group].channels : list.channels;
    uint32_t *index = malloc((size_t)room * sizeof(*index));
    if (!index && room)
        return false;
    rows->data = index;
    /* The parser counts every appended channel in its nonzero group.
     * Once the last member has been found, the remainder of the list
     * cannot contribute to this unfiltered group view. */
    if (group > 0 && !word) {
        int found = rows->count;
        for (int i = 0; i < list.channels; i++)
            if (list.channel[i].group == group) {
                index[found++] = (uint32_t)i;
                if (found == room)
                    break;
            }
        rows->count = found;
        return true;
    }
    for (int i = 0; i < list.channels; i++)
        if ((group < 0 || list.channel[i].group == group) && (!word || tv_match(&list, &list.channel[i], word)))
            index[rows->count++] = (uint32_t)i;
    return true;
}

static bool channel_list(const char *title, int group, const char *word)
{
    struct kit_list rows = { .label = channel_label, .value = channel_value };
    if (!select_rows(&rows, group, word)) {
        kit_message(title, "Couldn't load your list");
        return true;
    }
    bool redraw = true, stay = true;
    while (stay) {
        if (redraw) {
            kit_page(title);
            if (rows.count)
                kit_list_draw(&rows);
            else
                kit_text_center(220, 2, KIT_QUIET, "No channels here");
            kit_help("A WATCH   Y FAVORITE   B BACK");
            redraw = false;
        }
        if (rows.count)
            now_on(row_channel(&list, rows.data, rows.selected));
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT) {
            stay = false;
            break;
        }
        if (e.type == KIT_PRESS && e.code == KIT_B)
            break;
        if (e.type != KIT_PRESS && e.type != KIT_REPEAT)
            continue;
        if (kit_list_event(&rows, e) || !rows.count || e.type != KIT_PRESS)
            continue;
        if (e.code == KIT_A) {
            stay = watch(&list, rows.data, rows.count, rows.selected);
            rows.selected = position;
            redraw = true;
        } else if (e.code == KIT_Y) {
            const struct tv_channel *c = row_channel(&list, rows.data, rows.selected);
            bool keep = !tv_is_favorite(favorites_dir, &list, c);
            tv_favorite(favorites_dir, &list, c, keep);
            kit_list_row(&rows, rows.selected);
        }
    }
    free(rows.data);
    return stay;
}

/* Every one-channel list in the folder, as one list. */
static struct tv_list favorites;
static int by_favorite_name(const void *a, const void *b)
{
    return strcasecmp(*(const char *const *)a, *(const char *const *)b);
}

static bool read_favorites(void)
{
    static char *names[1000];
    tv_list_close(&favorites);
    int n = 0;
    DIR *d = opendir(favorites_dir);
    bool ok = d || errno == ENOENT;
    struct dirent *e;
    while (d && n < 1000 && (e = readdir(d))) {
        size_t len = strlen(e->d_name);
        if (e->d_name[0] != '.' && len > 4 && !strcasecmp(e->d_name + len - 4, ".m3u")) {
            if (!(names[n] = strdup(e->d_name))) {
                ok = false;
                break;
            }
            n++;
        }
    }
    if (d)
        closedir(d);
    qsort(names, (size_t)n, sizeof(*names), by_favorite_name);
    char *text = NULL;
    size_t size = 0;
    if (!n)
        return ok;
    FILE *all = open_memstream(&text, &size);
    for (int i = 0; i < n; i++) {
        char path[900], block[8192];
        snprintf(path, sizeof(path), "%s/%s", favorites_dir, names[i]);
        if (all && !tv_is_list(path)) {
            FILE *f = bird_read(path);
            if (f) {
                size_t got = fread(block, 1, sizeof(block), f);
                if (ferror(f) || fwrite(block, 1, got, all) != got || fputc('\n', all) == EOF)
                    ok = false;
                fclose(f);
            } else
                ok = false;
        }
        free(names[i]);
    }
    if (!all || fclose(all))
        ok = false;
    if (text && tv_list_parse(&favorites, text, size))
        favorites.owned = true;
    else {
        tv_list_close(&favorites);
        free(text);
    }
    return ok;
}

static const char *favorite_label(void *data, int row)
{
    static char text[160];
    (void)data;
    return tv_copy(&favorites, favorites.channel[row].name, text, sizeof(text));
}

static bool favorite_list(void)
{
    struct kit_list rows = { .label = favorite_label };
    bool redraw = true;
    bool loaded = read_favorites();
    for (;;) {
        if (redraw) {
            kit_page("TV / FAVORITES");
            rows.count = favorites.channels;
            if (rows.selected >= rows.count)
                rows.selected = rows.count ? rows.count - 1 : 0;
            if (rows.count)
                kit_list_draw(&rows);
            else
                kit_text_center(220, 2, KIT_QUIET, "Press Y on a channel to keep it here");
            if (!loaded)
                kit_status("Couldn't load your list");
            kit_help("A WATCH   Y REMOVE   B BACK");
            redraw = false;
        }
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT)
            return false;
        if (e.type == KIT_PRESS && e.code == KIT_B)
            return true;
        if (kit_list_event(&rows, e) || e.type != KIT_PRESS || !rows.count)
            continue;
        if (e.code == KIT_A) {
            if (!watch(&favorites, NULL, favorites.channels, rows.selected))
                return false;
            rows.selected = position;
            loaded = read_favorites();
            redraw = true;
        } else if (e.code == KIT_Y) {
            tv_favorite(favorites_dir, &favorites, &favorites.channel[rows.selected], false);
            loaded = read_favorites();
            redraw = true;
        }
    }
}

static const char *group_label(void *data, int row)
{
    static char text[96];
    (void)data;
    return tv_copy(&list, list.group[row + 1].name, text, sizeof(text));
}

static const char *group_value(void *data, int row)
{
    static char text[16];
    (void)data;
    snprintf(text, sizeof(text), "%d", list.group[row + 1].channels);
    return text;
}

static bool group_list(void)
{
    struct kit_list rows = { .label = group_label, .value = group_value };
    bool redraw = true;
    for (;;) {
        if (redraw) {
            kit_page("TV / GROUPS");
            rows.count = list.groups;
            kit_list_draw(&rows);
            kit_help("A OPEN   B BACK");
            redraw = false;
        }
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT)
            return false;
        if (e.type == KIT_PRESS && e.code == KIT_B)
            return true;
        if (kit_list_event(&rows, e) || e.type != KIT_PRESS || e.code != KIT_A)
            continue;
        char title[120];
        snprintf(title, sizeof(title), "TV / %s", group_label(NULL, rows.selected));
        if (!channel_list(title, rows.selected + 1, NULL))
            return false;
        redraw = true;
    }
}

/* ---- Adding a link ---- */

static void save_link(const char *url)
{
    char path[600];
    if (!tv_web(url) || strlen(url) >= TV_URL || strpbrk(url, " \r\n\t")) {
        kit_message("ADD PLAYLIST", "That isn't a web address. It starts with http.");
        return;
    }
    snprintf(path, sizeof(path), "%s/links", home);
    FILE *f = fopen(path, "ae");
    if (!f || fprintf(f, "%s\n", url) < 0 || fclose(f)) {
        kit_message("ADD PLAYLIST", "Couldn't save the link");
        return;
    }
    read_sources();
    for (int i = 0; i < source_count; i++)
        if (!strcmp(sources[i].key, url)) {
            use_source(i);
            prepare_player();
        }
}

/* The phone's form draws its own screen. A login in a link is sent encrypted. */
static bool ask_phone(char *url, size_t size)
{
    static const char form[] = "title\tADD A CHANNEL LIST\nsecret\tlink\tLink to your list\n";
    const char *const argv[] = { BIRD_PHONE, "ask", "-", NULL };
    char answers[TV_URL + 16] = "";
    size_t used = 0;
    int in, out, status = 1;
    kit_close();
    pid_t pid = online_spawn(argv, &in, &out);
    if (pid > 0) {
        bool sent = write(in, form, sizeof(form) - 1) == sizeof(form) - 1;
        close(in);
        fcntl(out, F_SETFL, 0);
        for (ssize_t n; sent && used < sizeof(answers) - 1 && (n = read(out, answers + used, sizeof(answers) - 1 - used)) != 0;)
            if (n > 0)
                used += (size_t)n;
            else if (errno != EINTR)
                break;
        close(out);
        while (waitpid(pid, &status, 0) < 0 && errno == EINTR)
            ;
    }
    answers[used] = 0;
    if (!kit_open(0))
        exit(1);
    kit_watch(watched, WATCHED, ready, NULL);
    if (pid <= 0 || !WIFEXITED(status) || WEXITSTATUS(status) || strncmp(answers, "link\t", 5))
        return false;
    answers[strcspn(answers, "\n")] = 0;
    if (strlen(answers + 5) >= size)
        return false;
    strcpy(url, answers + 5);
    return true;
}

static void add_link(void)
{
    static const char *const ways[] = { "On my phone", "Type it on this handheld" };
    static char url[TV_URL];
    int way = kit_choose("ADD PLAYLIST", ways, 2);
    if (way < 0)
        return;
    url[0] = 0;
    if (way == 0 ? ask_phone(url, sizeof(url))
                 : (strcpy(url, "http://"), kit_ask("ADD PLAYLIST", "The address of your channel list", url, sizeof(url), 0)))
        save_link(url);
}

/* The other links stay, or the file does. */
static bool remove_link(const char *url)
{
    char path[600], tmp[610], line[TV_URL];
    snprintf(path, sizeof(path), "%s/links", home);
    snprintf(tmp, sizeof(tmp), "%s.new", path);
    FILE *in = bird_read(path), *out = in ? bird_create(tmp) : NULL;
    struct bird_lines links = { in, 1 << 20, false };
    while (out && bird_line(&links, line, sizeof(line))) {
        line[strcspn(line, "\r")] = 0;
        if (strcmp(line, url))
            fprintf(out, "%s\n", line);
    }
    bool ok = out && !ferror(in) && !fflush(out) && !ferror(out) && !fsync(fileno(out));
    if (in)
        fclose(in);
    if (out)
        ok = !fclose(out) && ok;
    ok = ok && (!links.damaged || bird_keep_damaged(path)) && !rename(tmp, path);
    if (!ok) {
        unlink(tmp);
        return false;
    }
    cache_path(path, sizeof(path), "list", url);
    unlink(path);
    return true;
}

static const char *source_label(void *data, int row)
{
    (void)data;
    return sources[row].name;
}

static const char *source_value(void *data, int row)
{
    (void)data;
    return row == current ? "IN USE" : NULL;
}

static bool source_list(void)
{
    struct kit_list rows = { .label = source_label, .value = source_value };
    bool redraw = true;
    rows.selected = current < 0 ? 0 : current;
    for (;;) {
        if (redraw) {
            kit_page("TV / PLAYLISTS");
            rows.count = source_count;
            if (rows.selected >= source_count)
                rows.selected = source_count ? source_count - 1 : 0;
            kit_list_draw(&rows);
            kit_help("A SELECT   Y REMOVE LINK   B BACK");
            redraw = false;
        }
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT)
            return false;
        if (e.type == KIT_PRESS && e.code == KIT_B)
            return true;
        if (kit_list_event(&rows, e) || e.type != KIT_PRESS || !source_count)
            continue;
        if (e.code == KIT_A) {
            use_source(rows.selected);
            return true;
        }
        if (e.code == KIT_Y && sources[rows.selected].typed &&
            kit_confirm("REMOVE THIS LINK?", sources[rows.selected].name, "REMOVE", "KEEP")) {
            char gone[TV_URL], used[TV_URL] = "";
            snprintf(gone, sizeof(gone), "%s", sources[rows.selected].key);
            if (current >= 0)
                snprintf(used, sizeof(used), "%s", sources[current].key);
            job_end(&listing, W_LIST, true);
            job_end(&guiding, W_GUIDE, true);
            if (!remove_link(gone))
                kit_message("NOT SAVED", "COULDN'T WRITE TO THE CARD.");
            read_sources();
            current = -1;
            list_close();
            for (int i = 0; i < source_count; i++)
                if (i == 0 || !strcmp(sources[i].key, used))
                    current = i;
            if (current >= 0)
                use_source(current);
            redraw = true;
        }
    }
}

/* ---- Home ---- */

enum row { R_LAST, R_FAVORITES, R_ALL, R_GROUPS, R_SEARCH, R_LISTS, R_ADD, R_SLEEP, R_QUALITY };

static struct tv_list last;
static char last_name[160];

static void read_last(void)
{
    char path[600];
    snprintf(path, sizeof(path), "%s/last.m3u", home);
    tv_list_close(&last);
    last_name[0] = 0;
    if (tv_list_open(&last, path)) {
        if (last.channels == 1)
            tv_copy(&last, last.channel[0].name, last_name, sizeof(last_name));
        else
            tv_list_close(&last);
    }
}

/* The last channel, inside its list when it is there, so L1 and R1 work. */
static bool watch_last(void)
{
    char want[TV_URL], url[TV_URL];
    if (have_list && tv_url(&last, &last.channel[0], want, sizeof(want))) {
        for (int i = 0; i < list.channels; i++)
            if (tv_url(&list, &list.channel[i], url, sizeof(url)) && !strcmp(url, want))
                return watch(&list, NULL, list.channels, i);
    }
    return watch(&last, NULL, 1, 0);
}

static int home_rows(int *rows)
{
    int n = 0;
    if (*last_name)
        rows[n++] = R_LAST;
    rows[n++] = R_FAVORITES;
    if (have_list) {
        rows[n++] = R_ALL;
        if (list.groups)
            rows[n++] = R_GROUPS;
        rows[n++] = R_SEARCH;
    }
    if (source_count > 1 || (source_count && sources[0].typed))
        rows[n++] = R_LISTS;
    rows[n++] = R_ADD;
    rows[n++] = R_SLEEP;
    rows[n++] = R_QUALITY;
    return n;
}

static int shown[16], shown_count;

static const char *home_label(void *data, int row)
{
    static const char *const names[] = { NULL, "FAVORITES", "ALL CHANNELS", "GROUPS", "SEARCH", "PLAYLISTS",
                                         "ADD PLAYLIST", "SLEEP TIMER", "PICTURE" };
    (void)data;
    return shown[row] == R_LAST ? last_name : names[shown[row]];
}

static const char *home_value(void *data, int row)
{
    static char text[32];
    (void)data;
    switch (shown[row]) {
    case R_LAST:
        return "LAST";
    case R_ALL:
        snprintf(text, sizeof(text), "%d", list.channels);
        return text;
    case R_SLEEP:
        if (!minutes)
            return "OFF";
        snprintf(text, sizeof(text), kit_word("%d MIN"), minutes);
        return text;
    case R_QUALITY:
        return best ? "BEST" : "AUTO";
    }
    return NULL;
}

static void player_options(void)
{
    static const char *options[32];
    int n = 0;
    const char *vo = getenv("BIRD_TV_VO"), *ao = getenv("BIRD_TV_AO");
    static char out[80], sound[80];
    snprintf(out, sizeof(out), "--vo=%s", vo ? vo : "gpu");
    snprintf(sound, sizeof(sound), "--ao=%s", ao ? ao : "pipewire,");
    options[n++] = out;
    if (!vo)
        options[n++] = "--gpu-context=drm";
    options[n++] = sound;
    options[n++] = "--profile=fast";
    /* The video chip, on a system that has its driver (docs/VIDEO_DECODE.md). */
    if (!vo && !access("/sys/module/sunxi_cedrus", F_OK)) {
        options[n++] = "--hwdec=drm";
        options[n++] = "--hwdec-codecs=h264,hevc,mpeg2video,vp8,vp9";
        options[n++] = "--gpu-hwdec-interop=drmprime-overlay";
    } else
        options[n++] = "--hwdec=auto-safe";
    static const char *const fixed[] = {
        "--force-window=no", "--sid=no", "--osd-level=0", "--input-vo-keyboard=no", "--audio-display=no",
        "--resume-playback=no", "--cache=yes", "--cache-pause-initial=no", "--cache-pause-wait=1",
        "--demuxer-max-bytes=8MiB", "--demuxer-max-back-bytes=0", "--network-timeout=8",
        "--stream-lavf-o=reconnect=1,reconnect_streamed=1,reconnect_delay_max=2",
        "--tls-verify=yes",
    };
    for (size_t i = 0; i < sizeof(fixed) / sizeof(*fixed); i++)
        options[n++] = fixed[i];
    static char authorities[540];
    const char *ca = getenv("BIRD_TV_CA"); /* a test's own authority */
    snprintf(authorities, sizeof(authorities), "--tls-ca-file=%s", ca ? ca : "/etc/ssl/certs/ca-certificates.crt");
    options[n++] = authorities;
    options[n] = NULL;
    player.options = options;
}

static bool start_services(void)
{
    for (int i = 0; i < WATCHED; i++)
        watched[i] = (struct pollfd){ .fd = -1, .events = POLLIN };
    watched[W_TIMER].fd = timerfd_create(CLOCK_BOOTTIME, TFD_NONBLOCK | TFD_CLOEXEC);
    if (watched[W_TIMER].fd < 0)
        return false;
    kit_watch(watched, WATCHED, ready, NULL);
    if (online_start(&wifi))
        watched[W_WIFI].fd = wifi.out;
    else
        net = NET_NO_WIFI;

    const char *r = getenv("BIRD_TV_RUN"), *keep = getenv("BIRD_FILES");
    static char ipc[300], lease[300];
    snprintf(files, sizeof(files), "%s", keep ? keep : home);
    snprintf(favorites_dir, sizeof(favorites_dir), "%s", folder);
    snprintf(run, sizeof(run), "%s", r ? r : "/run/bird");
    snprintf(curl, sizeof(curl), "%s", getenv("BIRD_TV_CURL") ? getenv("BIRD_TV_CURL") : "/usr/bin/curl");
    mkdir(files, 0700);
    snprintf(ipc, sizeof(ipc), "%s/tv.ipc", run);
    snprintf(lease, sizeof(lease), "%s/stay-on", run);
    radio_player_init(&player, getenv("BIRD_TV_MPV") ? getenv("BIRD_TV_MPV") : "/usr/bin/mpv", ipc, lease);
    player.shared_lease = true;
    player.stall_ms = 10000;
    player.heard = heard;
    player_options();
    char measure[600], seconds[16] = "";
    snprintf(measure, sizeof(measure), "%s/measure", files);
    FILE *asked = bird_read(measure);
    if (asked) {
        if (fgets(seconds, sizeof(seconds), asked))
            meter.tour_ms = atoi(seconds) * 1000;
        fclose(asked);
        snprintf(measure, sizeof(measure), "%s/times.txt", files);
        meter.out = fopen(measure, "ae");
    }

    return true;
}

/* A list opened from the menu arrives as a full path (docs/APPS.md, "opens"). */
static bool one_channel(const char *path)
{
    for (int i = 0; i < source_count; i++)
        if (!strcmp(sources[i].key, path))
            return false;  /* already identified as a list */
    if (tv_is_list(path) || !tv_list_open(&single, path))
        return false;
    if (single.channels == 1)
        return true;
    tv_list_close(&single);
    return false;
}

int main(int argc, char **argv)
{
    const char *h = getenv("BIRD_HOME"), *media = getenv("BIRD_MEDIA");
    char quality[16];
    snprintf(home, sizeof(home), "%s", h ? h : ".");
    snprintf(folder, sizeof(folder), "%s/WATCH/TV", media ? media : "/storage/media");
    read_line("quality", quality, sizeof(quality));
    best = !strcmp(quality, "best");
    if (!kit_open(0))
        return 1;
    wifi_ask_on("TV");
    read_sources();
    read_last();

    struct kit_list rows = { .label = home_label, .value = home_value };
    bool redraw = true, warm = false, stay = true;
    while (stay) {
        if (list_newer) {
            list_load();
            guide_fetch();
            redraw = true;
        }
        if (redraw) {
            int selected = rows.count ? shown[rows.selected] : -1;
            shown_count = home_rows(shown);
            rows.count = shown_count;
            rows.selected = 0;
            for (int i = 0; i < shown_count; i++)
                if (shown[i] == selected)
                    rows.selected = i;
            kit_page("WATCH / TV");
            kit_list_draw(&rows);
            if (current < 0)
                kit_text_wrap(24, 300, KIT_W - 48, 2, KIT_QUIET,
                              "Add a link, or copy your channel list (.m3u) to MEDIA/WATCH/TV on the card.");
            kit_status(note ? note : current >= 0 && !have_list ? empty_text() :
                       player_failed ? "Couldn't open it." : "");
            kit_help("A OPEN   B EXIT");
            redraw = false;
        }
        if (!warm) {
            kit_show();
            if (!start_services()) {
                kit_message("TV", "Couldn't load your list");
                kit_close();
                return 1;
            }
            const char *from_menu = argc > 1 && argv[1][0] == '/' ? argv[1] : NULL;
            bool direct = from_menu && one_channel(from_menu);
            if (source_count || *last_name || possible_favorite || from_menu)
                prepare_player();
            if (player_failed)
                redraw = true;
            warm = true;
            char saved[TV_URL];
            read_line("source", saved, sizeof(saved));
            int use = source_count ? 0 : -1;
            for (int i = 0; i < source_count; i++)
                if (!strcmp(sources[i].key, saved))
                    use = i;
            if (from_menu && !direct) {
                add_source(from_menu, "From the menu", false);
                for (int i = 0; i < source_count; i++)
                    if (!strcmp(sources[i].key, from_menu))
                        use = i;
            }
            if (use >= 0) {
                /* A downloaded list is there before Wi-Fi is. */
                use_source(use);
                redraw = true;
            }
            if (direct) {
                stay = watch(&single, NULL, 1, 0);
                tv_list_close(&single);
            }
            continue;
        }
        if (meter.tour_ms && have_list && net == NET_UP && list.channels) {
            stay = watch(&list, NULL, list.channels, 0);
            read_last();
            redraw = true;
            continue;
        }
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            break;
        if (e.type == KIT_POSTED) {
            redraw = true;
            continue;
        }
        note = NULL;
        if (e.type != KIT_PRESS && e.type != KIT_REPEAT)
            continue;
        if (kit_list_event(&rows, e) || e.type != KIT_PRESS || e.code != KIT_A)
            continue;
        switch (shown[rows.selected]) {
        case R_LAST:
            stay = watch_last();
            break;
        case R_FAVORITES:
            stay = favorite_list();
            tv_list_close(&favorites);
            break;
        case R_ALL:
            stay = channel_list("TV / ALL CHANNELS", -1, NULL);
            break;
        case R_GROUPS:
            stay = group_list();
            break;
        case R_SEARCH: {
            static char word[64];
            if (kit_ask("SEARCH", "Part of the channel's name", word, sizeof(word), 0) && *word)
                stay = channel_list("TV / SEARCH", -1, word);
            break;
        }
        case R_LISTS:
            stay = source_list();
            break;
        case R_ADD:
            add_link();
            break;
        case R_SLEEP: {
            static const int steps[] = { 0, 15, 30, 60, 90 };
            int i = 0;
            while (i < 4 && steps[i] != minutes)
                i++;
            minutes = steps[(i + 1) % 5];
            break;
        }
        case R_QUALITY:
            best = !best;
            write_line("quality", best ? "best" : "auto");
            memset(variants, 0, sizeof(variants));
            break;
        }
        read_last();
        redraw = true;
    }
    job_end(&listing, W_LIST, true);
    job_end(&guiding, W_GUIDE, true);
    job_end(&probe, W_PROBE, true);
    radio_stop(&player);
    /* Closing its input is how bird-phone is told to turn Wi-Fi off. */
    if (wifi.pid > 0) {
        close(wifi.hold);
        waitpid(wifi.pid, NULL, 0);
    }
    kit_close();
    return 0;
}
