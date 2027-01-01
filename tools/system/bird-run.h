/* One fixed application, from the launch request to the menu.
 *
 * run-content.sh starts every kind of content. These applications need little of
 * it: no network or extraction, and settings that are already in place on
 * almost every launch. This owner does that one job in one process. It
 * declines whatever it does not recognize before it changes anything the
 * script reads, and the script then handles the launch.
 *
 * RetroArch drives the panel itself. Other providers use the kiosk
 * compositor, as a child that the kernel kills if this process dies. This
 * process opens the display socket, so a Wayland program starts beside the
 * compositor and its connection waits in the kernel.
 *
 * The script needs a second service to clean up after its own crash. Here
 * the supervisor does that. The game cannot exec until its scope is on
 * record, so a crashed owner leaves either nothing or one exact scope. */
#include <ctype.h>
#include <dirent.h>
#include <sys/inotify.h>
#include <sys/prctl.h>
#include <sys/sendfile.h>
#include <sys/signalfd.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/wait.h>
#ifdef BIRD_CONTRACT_HEADER
#include BIRD_CONTRACT_HEADER
#endif

#define DECLINED 75
#define TOLD 76     /* it can not start, and the screen has said why. Or it was left, and the
                     * menu comes first (bird-behind.h): nothing to say on the screen either */
#define LET_GO (128 + SIGUSR1) /* `bird-scope exit` closes the port from here on */
#ifndef DATA
#define DATA "/storage/bird-data"
#endif
#define STATE_DIR DATA "/Bird/state"
#define LOGS DATA "/Bird/log"
#define RECORD BIRD_RUN "/content-session.pid"
#define OSD BIRD_RUN "/osd-target"
#define SAVE_PROFILE STATE_DIR "/save-profile"
#define PROFILES "/storage/.config/profile.d"
#define RA_CONFIG "/storage/.config/retroarch/retroarch.cfg"
#ifndef ROMS
#define ROMS "/storage/roms/"
#endif
#define APPLE2_ROMS ROMS "bios/apple2/"
#define MEDIA "/storage/media/"
#define PLAYER "/flash/bird/bird-mpv-player.sh"
#define READER_DIR "/usr/lib/koreader"
#ifndef PROVIDERS
#define PROVIDERS "/usr/lib/libretro/"
#endif
#ifndef DSPERATE
#define DSPERATE "/usr/bin/dsperate"
#endif
#define EXEC_LOG "/var/log/exec.log"
#define KIOSK "/flash/bird/bird-kiosk"
#define KIOSK_READY BIRD_RUN "/kiosk-ready"
#define KIOSK_LOCK BIRD_RUN "/kiosk.lock"
#define MENU_FIRST BIRD_RUN "/menu-first" /* the game in front may close behind the menu */
#define MENU_WAITS DATA "/Bird/dev/menu-waits" /* on this card they never do */
#ifndef DISPLAY_CARD
#define DISPLAY_CARD "/dev/dri/card1"
#endif
#define DISPLAY_SOCKET "/var/run/0-runtime-dir/wayland-1"
#define DRASTIC "/usr/bin/start_drastic.sh"
#define SYSTEM_CFG "/storage/.config/system/configs/system.cfg"
#define PORTS ROMS "ports/"
#define PORT_PROVIDER PORTS "PortMaster/.bird-release-complete"
#define PORTS_READY BIRD_RUN "/ports-ready"
#define PORT_CACHE BIRD_RUN "/portmaster-pycache"
#ifndef GOVERNOR
#define GOVERNOR "/sys/devices/system/cpu/cpufreq/policy0/scaling_governor"
#endif
/* Mesa parses 64 KB of per-application workarounds several times while a
 * context starts. None of them names these programs. */
#define NO_WORKAROUNDS "DRIRC_CONFIGDIR=/dev/null"
/* SDL lists /dev/input itself and inotify reports a new controller. Through libudev it
 * reads some 2,300 files under /sys at every start. PPSSPP's own SDL has no libudev. */
#define SDL_OWN_SEARCH "SDL_JOYSTICK_DISABLE_UDEV=1"

/* The last two are the core's folders under Saves and States. They name no
 * binary, so an update keeps using them (docs/DATA_V1.md). */
static const struct tuple { const char *folder, *platform, *core, *program, *saves, *states; } tuples[] = {
#include "content-tuples.h"
};
/* The cores a person can choose instead for a folder (bird-choice.h). */
static const struct tuple other_tuples[] = {
#if __has_include("content-others.h") /* console.sh writes it */
#include "content-others.h"
#endif
    { "", "", "", "", "", "" },
};

/* What /etc/profile exports on this device, without the emulated-PC and
 * build labels that a native frontend never reads. check-run.py compares. */
static const char *const profile[] = {
    "HOME=/storage", "PATH=/usr/bin:/usr/sbin", "XDG_RUNTIME_DIR=/var/run/0-runtime-dir",
    "TERM=linux", "LANG=C.UTF-8", "USER=root",
    "WAYLAND_DISPLAY=wayland-1", "SWAYSOCK=/var/run/0-runtime-dir/sway-ipc.0.sock",
    "SDL_VIDEODRIVER=wayland", "SDL_AUDIODRIVER=pulseaudio",
    "SDL_GAMECONTROLLERCONFIG_FILE=/storage/.config/SDL-GameControllerDB/gamecontrollerdb.txt",
    "XKB_CONFIG_ROOT=/usr/share/X11/xkb",
    "WLR_DRM_DEVICES=/dev/dri/card1", "WLR_BACKENDS=drm,libinput", "WLR_CON=DSI-1",
#ifdef BIRD_CONTRACT_HEADER
    "QUIRK_DEVICE=" BIRD_DEVICE_MODEL, "HW_DEVICE=H700", "UI_SERVICE=essway.service",
#else
    "QUIRK_DEVICE=Anbernic RG34XX-SP", "HW_DEVICE=H700", "UI_SERVICE=essway.service",
#endif
    "DEVICE_TURBO_MODE=true", "DEVICE_HAS_FAN=false", "DEVICE_HAS_DUAL_SCREEN=false",
    "DEVICE_LED_CONTROL=true", "DEVICE_LED_BRIGHTNESS=false", "DEVICE_LED_CHARGING=false",
    "DEVICE_GPU_OVERCLOCK=true", "DEVICE_FUNC_KEYA_MODIFIER=BTN_MODE",
    "DEVICE_FUNC_KEYB_MODIFIER=BTN_START",
    "DEVICE_TEMP_SENSOR=/sys/devices/virtual/thermal/thermal_zone2/temp",
};
/* The files behind it. Any other file is the owner's own addition. */
static const char *const profile_files[] = {
    "001-device_config", "002-turbo-mode_config", "010-governors", "010-led_control",
    "020-fan_control", "050-modifiers", "080-dual_screen_mode", "090-ui_service",
    "091-ui_shader", "095-sway", "098-controller", "999-export",
};

struct package;
struct game {
    const struct tuple *tuple;
    char name[512], path[4096], provider[130];
    char saves[4096], states[4096], directory[128];
    char song[4096]; /* the file in Listen this game plays (bird-song.h) */
    char boot[37], token[40], unit[64], lease[96], log[128], invocation[33];
    bool join; /* the game starts while the sound server comes up (join_sound) */
    bool left; /* it closes behind the menu, which is somebody else's work */
    int kind, signals, kiosk_fd;
    pid_t kiosk;
    enum { RETROARCH, PSP, DS, PORT, PLAYER_APP, READER, PACKAGE } app;
    const struct package *package; /* an installed app (bird-app-run.h) */
};

static void stage(const char *name)
{
    struct timespec t = {0};
    clock_gettime(CLOCK_BOOTTIME, &t);
    printf("Bird content stage=%s uptime=%lld.%02ld\n", name, (long long)t.tv_sec,
           t.tv_nsec / 10000000);
    fflush(stdout);
}

/* A whole small file as text. Refuse a larger one or an embedded NUL. */
static ssize_t load(const char *path, char *text, size_t size)
{
    size_t used = 0;
    ssize_t n = -1;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return -1;
    while (used < size && (n = read(fd, text + used, size - used)) > 0)
        used += n;
    close(fd);
    if (n || used == size || memchr(text, 0, used))
        return -1;
    text[used] = 0;
    return used;
}

static bool store(const char *path, const char *text)
{
    char tmp[160];
    size_t n = strlen(text);
    snprintf(tmp, sizeof(tmp), "%s.tmp.%d", path, getpid());
    int fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd < 0)
        return false;
    bool ok = write(fd, text, n) == (ssize_t)n;
    if (!close(fd) && ok && !rename(tmp, path))
        return true;
    unlink(tmp);
    return false;
}

static bool present(const char *path)
{
    struct stat st;
    return !lstat(path, &st);
}

static bool filled(const char *path)
{
    struct stat st;
    return !stat(path, &st) && S_ISREG(st.st_mode) && st.st_size;
}

static bool start_ticks(int pid, char *state, unsigned long long *start)
{
    char path[32], text[1024], *tail;
    snprintf(path, sizeof(path), "/proc/%d/stat", pid);
    return load(path, text, sizeof(text)) > 0 && (tail = strrchr(text, ')')) &&
           sscanf(tail, ") %c %*d %*d %*d %*d %*d %*u %*u %*u %*u %*u %*u %*u %*d %*d "
                        "%*d %*d %*d %*d %llu", state, start) == 2;
}

/* No empty, "." or ".." component, and nothing a line or a quote can't hold. */
static bool plain_path(const char *title)
{
    if (strpbrk(title, "\"\\"))
        return false;
    for (const char *c = title; *c; c++)
        if ((unsigned char)*c < 32 || *c == 127)
            return false;
    for (const char *c = title; ; c = strchr(c, '/') + 1) {
        size_t n = strcspn(c, "/");
        if (!n || (n == 1 && *c == '.') || (n == 2 && !strncmp(c, "..", 2)))
            return false;
        if (!c[n])
            return true;
    }
}

/* The runner of a folder below ROMS. The card's list and Recent write "ports",
 * as PortMaster does, and run-content.sh's table "Ports". */
static const struct tuple *folder_tuple(const char *title)
{
    size_t n = strcspn(title, "/");
    if (!strncmp(title, "ports/", 6))
        title = "Ports/";
    for (size_t i = 0; i < sizeof(tuples) / sizeof(*tuples); i++)
        if (title[n] && strlen(tuples[i].folder) == n && !strncmp(tuples[i].folder, title, n))
            return &tuples[i];
    return NULL;
}

#ifndef BIRD_SPLIT
/* What the menu lists under Read: the endings of READ in generate-launcher-catalog.py. */
static bool book_file(const char *title)
{
    static const char ends[][6] = { ".cbr", ".cbt", ".cbz", ".epub", ".fb2", ".mobi", ".pdf" };
    const char *dot = strrchr(title, '.');
    for (unsigned i = 0; dot && i < sizeof(ends) / sizeof(*ends); i++)
        if (!strcasecmp(dot, ends[i]))
            return true;
    return false;
}
#endif

/* A song kept from a game (docs/KEEP_SONG.md) names the game that plays it, and
 * the core. Nothing of its data is read here. */
static void alias_view(const char *path);
static bool song_game(struct game *g)
{
    char text[4400], *line[4], *p = text;
    strcpy(g->song, g->path);
    int fd = open(g->song, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    ssize_t n = fd < 0 ? -1 : read(fd, text, sizeof(text) - 1);
    if (fd >= 0)
        close(fd);
    if (n <= 0)
        return false;
    text[n] = 0;
    for (int i = 0; i < 3; i++) {
        line[i] = p;
        if (!(p = strchr(p, '\n')))
            return false;
        *p++ = 0;
    }
    if (strcmp(line[0], "BIRDSONG1") || !plain_path(line[1]) || !(g->tuple = folder_tuple(line[1])) ||
        strcmp(g->tuple->program, "retroarch"))
        return false;
    if (strcmp(g->tuple->core, line[2])) { /* kept with a chosen core (bird-choice.h) */
        const char *folder = g->tuple->folder;
        g->tuple = NULL;
        for (size_t i = 0; i < sizeof(other_tuples) / sizeof(*other_tuples); i++)
            if (!strcmp(other_tuples[i].folder, folder) && !strcmp(other_tuples[i].core, line[2]))
                g->tuple = &other_tuples[i];
        if (!g->tuple)
            return false;
    }
    g->app = RETROARCH;
    if ((size_t)snprintf(g->path, sizeof(g->path), ROMS "%s", line[1]) >= sizeof(g->path))
        return false;
    alias_view(g->path);
    return true;
}

/* Same record and limits as load_launch_request. */
static bool package_opens(const char *title);
static void alias_view(const char *path);
static bool filled(const char *path);
#include "bird-choice.h"
static bool requested(struct game *g, const char *request)
{
    char text[8192], *line[5], *p = text;
    if (load(request, text, sizeof(text)) <= 0)
        return false;
    for (int i = 0; i < 4; i++) {
        line[i] = p;
        if (!(p = strchr(p, '\n')))
            return false;
        *p++ = 0;
    }
    if (*p || strlen(line[0]) != 1 || !strchr("1234567", *line[0]) ||
        strlen(line[2]) >= sizeof(g->name) || strlen(line[3]) >= sizeof(g->path))
        return false;
    g->kind = *line[0] - '0';
    strcpy(g->name, line[2]);
    strcpy(g->path, line[3]);
    const char *root = g->kind >= 6 ? MEDIA : ROMS;
    const char *title = g->path + strlen(root);
    if (strncmp(g->path, root, strlen(root)) || !plain_path(title))
        return false;
    size_t n = strcspn(title, "/"), length = strlen(title);
    bool script = length > 3 && !strcmp(title + length - 3, ".sh");
    if (!title[n] || script != (g->kind == 3))
        return false;
    alias_view(g->path);
    if (g->kind == 6 && !strncmp(title, "LISTEN/", 7) && length > 5 && !strcmp(title + length - 5, ".song"))
        return song_game(g);
    if (g->kind >= 6 && package_opens(title)) {
        g->app = PACKAGE;
        return true;
    }
    if (g->kind >= 6) {
#ifdef BIRD_SPLIT
        /* Only the signed option map may authorize a packed player. */
        return false;
#else
        static const struct tuple player = { NULL, "mpv", "mpv", "mpv", NULL, NULL };
        static const struct tuple reader = { NULL, "koreader", "koreader", "luajit", NULL, NULL };
        if (g->kind == 6 && (!strncmp(title, "WATCH/", 6) || !strncmp(title, "LISTEN/", 7))) {
            g->app = PLAYER_APP;
            g->tuple = &player;
        } else if (g->kind == 7 && !strncmp(title, "READ/", 5) && book_file(title)) {
            g->app = READER;
            g->tuple = &reader;
        }
        return g->tuple != NULL;
#endif
    }
    if (!(g->tuple = folder_tuple(title)))
        return false;
    g->app = !strcmp(g->tuple->program, "ppsspp") ? PSP : !strcmp(g->tuple->program, "drastic") ? DS :
             !strcmp(g->tuple->program, "bash") ? PORT : RETROARCH;
    apply_choice(g);
#ifdef BIRD_SPLIT
    if (g->app)
        return false;
#endif
    if ((g->app == PORT) != script)
        return false;
    /* Ports expect PortMaster's own spelling of the folder. The script
     * translates one old launcher. */
    return !script || (!strchr(title + n + 1, '/') && strcmp(title + n + 1, "StardewValley.sh") &&
                       memcpy(g->path, PORTS, sizeof(PORTS) - 1));
}

static bool missing(const char *path)
{
    struct stat st;
    return lstat(path, &st) < 0 && errno == ENOENT;
}

/* A port, a dangling link or an uncertain view of the card gives the
 * script ownership. Check again in the gated child before opening a book. */
static bool reader_available(void)
{
    struct stat lower, upper;
    return !stat(ROMS "ports", &lower) && S_ISDIR(lower.st_mode) &&
           !stat(ROMS "Ports", &upper) && lower.st_dev == upper.st_dev && lower.st_ino == upper.st_ino &&
           missing(PORTS "KOReader.sh") && missing(PORTS "koreader") &&
           !access(READER_DIR "/luajit", X_OK) && filled(READER_DIR "/reader.lua");
}

#include "bird-part.h"
#include "bird-drastic.h"
#ifdef BIRD_SPLIT
#include "bird-pack.h"
#endif

/* A path of SYSTEM that a part holds is a link that leads nowhere until the part
 * is mounted, so then the part's file says whether it is on the card. target is
 * where the link leads. */
enum { NOT_A_PART, PART_HERE, PART_NOT_HERE };
static int leads_to_part(const char *path, char target[256])
{
    char pack[256], release[64];
    struct stat file;
    ssize_t n = readlink(path, target, 255);
    if (n < (ssize_t)sizeof(PART_MOUNTS) || memcmp(target, PART_MOUNTS "/", sizeof(PART_MOUNTS)))
        return NOT_A_PART;
    target[n] = 0;
    const char *name = target + sizeof(PART_MOUNTS), *end = strchr(name, '/');
    if (!end || end - name >= 64 || !part_release(release, sizeof(release)))
        return PART_NOT_HERE;
    snprintf(pack, sizeof(pack), PART_DATA "/Bird/runtime/%s/packs/%.*s.birdpack", release, (int)(end - name), name);
    return !lstat(pack, &file) && S_ISREG(file.st_mode) && file.st_size > 0 ? PART_HERE : PART_NOT_HERE;
}

static bool on_card(const char *path)
{
    char target[256];
    int part = leads_to_part(path, target);
    return part == NOT_A_PART ? filled(path) : part == PART_HERE;
}

#ifndef BIRD_SPLIT
static bool core_there(const char *core)
{
    char path[256];
    snprintf(path, sizeof(path), PROVIDERS "%s_libretro.so", core);
    return on_card(path);
}
#endif

/* The menu offers an emulator whose library or program it can open. So each of a
 * part that is on the card gets an empty file where its link leads, which the
 * mount later covers. Nothing takes it for the emulator: on_card() and
 * part_header() look elsewhere. */
static void show_part(const char *path)
{
    char target[256];
    if (leads_to_part(path, target) != PART_HERE)
        return;
    mkdir(PART_MOUNTS, 0755);
    for (char *slash = strchr(target + sizeof(PART_MOUNTS), '/'); slash; slash = strchr(slash + 1, '/')) {
        *slash = 0;
        mkdir(target, 0755);
        *slash = '/';
    }
    int fd = open(target, O_WRONLY | O_CREAT | O_CLOEXEC, 0644);
    if (fd >= 0)
        close(fd);
}

static void show_parts(void)
{
    DIR *d = opendir(PROVIDERS);
    struct dirent *entry;
    while (d && (entry = readdir(d))) {
        char path[512];
        snprintf(path, sizeof(path), PROVIDERS "%s", entry->d_name);
        show_part(path);
    }
    if (d)
        closedir(d);
    show_part(DSPERATE);
}

/* The part a folder's game needs beside RetroArch, or NULL. */
static const char *tuple_part(const struct tuple *t, char *core, size_t size)
{
    const char *program = t->program;
    return !strcmp(program, "retroarch") ? core_part(t->core, core, size) :
           !strcmp(program, "luajit") ? "koreader" : !strcmp(program, "ppsspp") ? "ppsspp" :
           !strcmp(program, "drastic") ? "ds" : !strcmp(program, "dsperate") ? "dsperate" : !strcmp(program, "mpv") ? "mpv" : NULL;
}

/* The parts one request needs, by where it starts from and what runs it. It
 * is asked before provider() looks for files that a part holds. */
static bool request_parts(const struct game *g)
{
    size_t n = strlen(g->path);
    if (g->kind == 3) {
        if (n > 12 && !strcmp(g->path + n - 12, "/KOReader.sh"))
            part_ready("koreader");
        return ports_ready();
    }
    /* OpenBOR's runner is the script's, so it has no tuple here. */
    if (!g->tuple)
        return strncmp(g->path, ROMS "OPENBOR/", sizeof(ROMS "OPENBOR/") - 1) || part_needed("openbor");
    char core[64];
    const char *name = tuple_part(g->tuple, core, sizeof(core));
    if (!strcmp(g->tuple->program, "retroarch") && !part_needed("retroarch"))
        return false;
    if (name && !part_needed(name))
        return false;
    if (name && !strcmp(g->tuple->program, "drastic") && !drastic_needed())
        return false;
    if (name && !strcmp(name, "scummvm"))
        scummvm_extras();
    return true;
}

/* After apps are ready, beside the read ahead: the part of the game played
 * last, so that the read ahead of that game finds its files and starting it
 * pays no mount. Every other part is mounted at its first game
 * (docs/CHOICES.md): each one mounted costs memory until power off. */
/* As bird-switch.h, which is read later. */
#define PLAYER_NOW BIRD_RUN "/player"
#define PLAYER_ROOT DATA "/Bird/"
#include "bird-player.h"
#include "bird-dsperate.h"

/* As far as apply_choice() asks: these have more than one emulator. */
static int choice_app(const struct tuple *t)
{
    return !strcmp(t->program, "retroarch") ? RETROARCH : !strcmp(t->program, "drastic") ? DS : PORT;
}

static void attach_last(void)
{
    static char recent[8193];   /* newest last, the menu's own limit */
    char path[128], id[PLAYER_ID + 1];
    snprintf(path, sizeof(path), PLAYER_ROOT "state/recent.txt");
    if (player_read(PLAYER_NOW, id))
        snprintf(path, sizeof(path), PLAYER_ROOT "players/%s/recent.txt", id);
    if (load(path, recent, sizeof(recent)) <= 0)
        return;
    size_t end = strlen(recent);
    while (end) {
        while (end && recent[end - 1] == '\n')
            recent[--end] = 0;
        while (end && recent[end - 1] != '\n')
            end--;
        static struct game g;
        const char *line = recent + end;
        if (!strncmp(line, ROMS, sizeof(ROMS) - 1) && strlen(line) < sizeof(g.path) &&
            (g.tuple = folder_tuple(line + sizeof(ROMS) - 1))) {
            strcpy(g.path, line);
            g.app = choice_app(g.tuple);
            apply_choice(&g); /* the core chosen for this game */
            char core[64];
            const char *name = tuple_part(g.tuple, core, sizeof(core));
            int result = name ? part_ready(name) : PART_READY;
            if (result != PART_READY)
                printf("Bird part not attached name=%s reason=%s\n", name,
                       result == PART_ABSENT ? "absent" : "damaged");
            return;
        }
        recent[end] = 0;
    }
}

static int attach_after_start(void)
{
    attach_last();
    show_parts();
    return 0;
}

/* Somebody rests on a console's games (launcher/bird-ahead.h) and the file names
 * one of them. Have its part mounted and its emulator in memory before a game is
 * chosen. bird-ready reads, and it and this stop once the menu has taken the file
 * away. Only with /run/bird/ahead-on (bird-init.h). */
#ifndef BIRD_READY
#define BIRD_READY "/usr/bin/bird-ready"
#endif
static int get_ahead(void)
{
    static struct game g;
    char core[64], library[128] = "", *word;
    sigset_t stop;
    /* A new wish ends this one. Not between a mount and its settings. */
    sigemptyset(&stop);
    sigaddset(&stop, SIGTERM);
    sigprocmask(SIG_BLOCK, &stop, NULL);
    if (load(BIRD_RUN "/ahead", g.path, sizeof(g.path)) <= 0 || strncmp(g.path, ROMS, sizeof(ROMS) - 1) ||
        !(g.tuple = folder_tuple(g.path + sizeof(ROMS) - 1)))
        return 0;
    if ((word = strchr(g.path, '\n')))    /* "game": its file is wanted too */
        *word++ = 0;
    const struct tuple *usual = g.tuple;
    g.app = choice_app(g.tuple);
    apply_choice(&g);
    const char *name = tuple_part(g.tuple, core, sizeof(core));
    int result = name && present(BIRD_RUN "/ahead") ? part_ready(name) : PART_READY;
    if (result != PART_READY) {
        printf("Bird part not attached name=%s reason=%s\n", name, result == PART_ABSENT ? "absent" : "damaged");
        return 0;
    }
    if (g.tuple == &dsperate_tuple)
        snprintf(library, sizeof(library), "%s", DSPERATE);
    else if (g.tuple != usual)
        snprintf(library, sizeof(library), PROVIDERS "%s_libretro.so", g.tuple->core);
    fflush(stdout);
    if (setpriority(PRIO_PROCESS, 0, 19) || syscall(SYS_ioprio_set, 1 /* this process */, 0, 3 << 13 /* idle */))
        perror("Bird ahead priority");
    const char *game = word && !strcmp(word, "game") ? g.path : NULL;
    if (game)
        alias_view(game);
    execl(BIRD_READY, BIRD_READY, "ahead", usual->folder, *library ? library : game ? "-" : (char *)NULL, game, (char *)NULL);
    return 1;
}

static bool plain_title(char *title);
static bool save_paths(struct game *g)
{
    char title[sizeof(g->path)];
    strcpy(title, g->path + sizeof(ROMS) - 1);
    plain_title(title);
    return (size_t)snprintf(g->saves, sizeof(g->saves), DATA "/Saves/%s/%s", g->tuple->saves, title) < 1024 &&
           (size_t)snprintf(g->states, sizeof(g->states), DATA "/States/%s/%s", g->tuple->states, title) < 1024;
}

static pid_t spawn(char *const args[]);
#include "bird-psp-ready.h"

/* Only a managed save profile with a reviewed core identity comes here.
 * PPSSPP and ports have one provider each and keep their own save layout. */
static bool provider(struct game *g)
{
    char text[256];
    const char *core = g->tuple->core;
    const char *const states[] = { "/var/run/0-runtime-dir/sway-ipc.0.sock",
        KIOSK_READY, BIRD_RUN "/sway-owner",
        g->app ? DATA "/Bird/dev/compositor-sway" : "/storage/roms/bezels",
        g->app ? DATA "/Bird/dev/compositor-sway" : DATA "/Bird/dev/retroarch-sway" };
    for (size_t i = 0; i < sizeof(states) / sizeof(*states); i++)
        if (present(states[i]))
            return false;
    if (kiosk(g) && !filled(KIOSK))
        return false;
    if (g->app == READER)
        return filled(g->path) && reader_available();
    if (g->app == PLAYER_APP)
        return filled(g->path) && !access(PLAYER, X_OK) && !access("/usr/bin/mpv", X_OK) &&
               !access("/flash/bird/bird-mpv-controls", X_OK);
    if (g->app == PSP)
        return psp_states();
    if (dsperate(g))
        return filled(g->path) && !access(DSPERATE, X_OK) && filled(DSPERATE_DEFAULTS);
    /* An optional component. Its starter owns the profile and save folders. */
    if (g->app == DS)
        return filled(g->path) && !access(DRASTIC, X_OK) && !access(DRASTIC_COPY "drastic", X_OK) &&
               filled("/usr/lib/libdrastouch.so");
    /* The script copies PortMaster to the card once. The rest is bird-port-ready.h. */
    if (g->app == PORT)
        return filled(g->path) && load(PORT_PROVIDER, text, sizeof(text)) > 0;
    /* fMSX copies its BIOS set first. */
    if (!strcmp(core, "fmsx") ||
        (!strcmp(core, "gambatte") && !filled("/storage/.config/retroarch/config/Gambatte/Gambatte.opt")))
        return false;
    /* Without Apple's ROMs AppleWin runs and shows white, so it never comes
     * back to say why. The script names the files before it starts a core. */
    if (!strcmp(core, "applewin") &&
        !(present(APPLE2_ROMS "Apple2e_Enhanced.rom") && present(APPLE2_ROMS "Apple2e_Enhanced_Video.rom") &&
          present(APPLE2_ROMS "DISK2.rom")))
        return false;
    if (load(SAVE_PROFILE, text, sizeof(text)) < 0 || strcmp(text, "bird-saves-v1\n"))
        return false;
#ifdef BIRD_SPLIT
    /* Resolve only the requested game and only after its profile is stable. */
    return true;
#else
    char path[256];
    snprintf(path, sizeof(path), PROVIDERS "%s_libretro.so", core);
    if (!filled(path))
        return false;
    snprintf(path, sizeof(path), PROVIDERS "%s_libretro.info", core);
    if (!filled(path))
        return false;
    snprintf(path, sizeof(path), "/usr/lib/bird/core-id/%s", core);
    if (load(path, text, sizeof(text)) != 130 || text[129] != '\n')
        return false;
    memcpy(g->provider, text, 129);
    if (strspn(g->provider, "0123456789abcdef") != 64 ||
        g->provider[64] != '_' || strspn(g->provider + 65, "0123456789abcdef") != 64)
        return false;
    strcpy(g->directory, "/usr/lib/libretro");
    return save_paths(g);
#endif
}

static bool contract(const char *name, const char *revision)
{
    char text[128], expected[80], *p;
    if (load(name, text, sizeof(text)) < 0)
        return false;
    int n = snprintf(expected, sizeof(expected), "contract_revision=%s\npublished_uptime=", revision);
    if (strncmp(text, expected, n))
        return false;
    p = text + n;
    n = strspn(p, "0123456789");
    if (!n || p[n] != '.')
        return false;
    p += n + 1;
    n = strspn(p, "0123456789");
    return n && !strcmp(p + n, "\n");
}

static bool contracts(const struct game *g)
{
    if ((!g->app || g->app == PLAYER_APP || g->app == READER) &&
        contract(BIRD_RUN "/profile-contract-ready", "bird-profiles-v1")) {
        if (!g->app)
            return true;
        /* The kiosk never reads Sway's config. The player sources the
         * profile, so require the exact outputs the late writers retain. */
        char text[256];
        static const char link[] = "/etc/profile.d/999-export";
        if (readlink(PROFILES "/999-export", text, sizeof(text)) == (ssize_t)sizeof(link) - 1 &&
            !memcmp(text, link, sizeof(link) - 1) &&
            load(PROFILES "/095-sway", text, sizeof(text)) > 0 &&
            !strcmp(text, "WLR_DRM_DEVICES=/dev/dri/card1\nWLR_BACKENDS=drm,libinput\nWLR_CON=DSI-1\n"))
            return true;
    }
    return contract(BIRD_RUN "/application-contract-ready", "bird-application-v1");
}

static void append_log(void);
static bool closes_behind(const char *prefix);

static int interrupted(const struct game *g, int timeout)
{
    struct signalfd_siginfo info;
    struct pollfd p = { .fd = g->signals, .events = POLLIN };
    if (poll(&p, 1, timeout) == 1 && read(g->signals, &info, sizeof(info)) == sizeof(info))
        return 128 + info.ssi_signo;
    return 0;
}

/* Applications are announced beside bird-mounts, which makes RetroArch's
 * views. Only RetroArch opens them: it waits until bird-mounts has ended. If
 * that failed, the game may still work. */
static int wait_views(struct game *g)
{
    int64_t end = now_us() + 30 * SECOND, now;
    int result = 0;
    char state[64];
    while (native && g->app == RETROARCH && !result &&
           (!native_ask("state", "bird-mounts", state, sizeof(state)) ||
            !strncmp(state, "waiting", 7) || !strncmp(state, "running", 7)))
        result = (now = now_us()) < 0 || now >= end ? 1 : interrupted(g, 5);
    return result;
}

/* A game chosen in the early menu arrives before the profile writers finish.
 * Ask for that job and sleep until a contract file is renamed into place. */
static int wait_contract(struct game *g, struct scope *s)
{
    char event[4096];
    int result = 0;
    if (contracts(g))
        return wait_views(g);
    int fd = inotify_init1(IN_CLOEXEC | IN_NONBLOCK);
    char reply[64];
    if (fd < 0 || inotify_add_watch(fd, BIRD_RUN, IN_MOVED_TO | IN_CLOSE_WRITE) < 0 ||
        (native ? !native_ask("start", "rocknix-autostart", reply, sizeof(reply)) :
         sd_bus_call_method(s->bus, SERVICE, ROOT, MANAGER, "StartUnit", NULL, NULL, "ss",
                            "rocknix-autostart.service", "replace") < 0))
        result = DECLINED;
    int64_t end = now_us() + 30 * SECOND, now;
    while (!result && !contracts(g)) {
        struct pollfd p[] = { { .fd = fd, .events = POLLIN }, { .fd = g->signals, .events = POLLIN } };
        if ((now = now_us()) < 0 || now >= end)
            result = 1;
        else if (poll(p, 2, (end - now) / 1000 + 1) < 0)
            result = DECLINED;
        else if (p[1].revents)
            result = interrupted(g, 0);
        else
            while (read(fd, event, sizeof(event)) > 0)
                ;
    }
    if (fd >= 0)
        close(fd);
    return result ? result : wait_views(g);
}

/* The script repairs these four keys and copies the settings for a player's
 * own binds, layered files or save-on-exit. Leave both to it. */
static bool settings_ready(void)
{
    static char text[1 << 20];
    static const char *const exact[] = {
        "video_fullscreen_x = \"0\"", "video_fullscreen_y = \"0\"",
        "network_cmd_enable = \"true\"", "network_cmd_port = \"55355\"",
        "config_save_on_exit = \"false\"",
    };
    unsigned seen = 0;
    if (load(RA_CONFIG, text, sizeof(text)) < 0 || strstr(text, "#include") ||
        strstr(text, "#reference"))
        return false;
    for (char *line = strtok(text, "\n"); line; line = strtok(NULL, "\n")) {
        const char *key = line + strspn(line, " \t");
        for (unsigned i = 0; i < 5; i++)
            if (!strcmp(line, exact[i])) {
                if (i == 4 && seen & 16)
                    return false;
                seen |= 1 << i;
                key = "";
            }
        if (!strncmp(key, "config_save_on_exit", 19) ||
            (!strncmp(key, "input_player", 12) && isdigit((unsigned char)key[12])))
            return false;
    }
    return seen == 31;
}

/* The wrapper applies these settings around a game. They are normally absent. */
static bool default_settings(const char *platform)
{
    static char text[1 << 18];
    static const char *const names[] = {
        "gpuperf", "display_mode", "forcepack", "threads", "cpugovernor", "cores",
        "rocknix.mangohud.enabled", "auto_frame_skip", "show_fps", "internal_resolution",
        "graphics_backend", "skip_buffer_effects", "vsync", "clock_speed", "controller_layout",
    };
    static const char *const enabled[] = {
        "global.retroachievements=1", "cloud.backup=1",
    };
    const char *const scopes[] = { platform, "global", "system" };
    size_t n = strlen(platform);
    if (load(SYSTEM_CFG, text, sizeof(text)) < 0)
        return false;
    for (char *line = strtok(text, "\n"); line; line = strtok(NULL, "\n")) {
        char *value = strchr(line, '=');
        if (!strncmp(line, platform, n) && line[n] == '[')
            return false;
        for (size_t i = 0; i < sizeof(enabled) / sizeof(*enabled); i++)
            if (!strcmp(line, enabled[i]))
                return false;
        if (!value || !value[1])
            continue;
        *value = 0;
        for (size_t i = 0; i < sizeof(scopes) / sizeof(*scopes); i++) {
            size_t length = strlen(scopes[i]);
            if (!strncmp(line, scopes[i], length) && line[length] == '.') {
                line += length + 1;
                break;
            }
        }
        for (size_t i = 0; i < sizeof(names) / sizeof(*names); i++)
            if (!strcmp(line, names[i]))
                return false;
    }
    return true;
}

static bool known_profile(void)
{
    DIR *dir = opendir(PROFILES);
    struct dirent *e;
    bool known = dir;
    while (known && (e = readdir(dir))) {
        known = *e->d_name == '.';  /* the shell's glob skips these */
        for (size_t i = 0; !known && i < sizeof(profile_files) / sizeof(*profile_files); i++)
            known = !strcmp(e->d_name, profile_files[i]);
    }
    if (dir)
        closedir(dir);
    return known;
}

/* Built-in KOReader opens SDL video, events and controllers. A book
 * neither consumes an audio route nor authorizes a change to its mute. */
static bool package_sound(const struct package *p);
/* Our own player for the light consoles (apps/player/README.md), off without its file and
 * where a person chose OPENS: WITH ALL EXTRAS (generate-launcher-emulators.py reads the list). It
 * takes RetroArch's arguments, and becomes RetroArch where it can't do what RetroArch would. */
#define SMALL_PLAYER "/usr/bin/bird-play"
/* A game that starts beside the sound server (sound_late, join_sound). */
#define SOUND_LATE DATA "/Bird/dev/sound-late"
#define SOUND_GATE BIRD_RUN "/sound-gate"
static bool small_player(const struct game *g)
{
    if (!native || g->app || *g->song)
        return false;
    const char *core = g->tuple->core;
    bool light;
    switch (*core) {
    case 'g':
        light = !strcmp(core, "gambatte") || !strcmp(core, "genesis_plus_gx") ||
                !strcmp(core, "gearsystem");
        break;
    case 'm': light = !strcmp(core, "mgba"); break;
    case 'n': light = !strcmp(core, "nestopia"); break;
    case 's': light = !strcmp(core, "snes9x"); break;
    default: light = false; break;
    }
    return light && !all_extras && !access(DATA "/Bird/dev/small-player", F_OK) &&
           !access(SMALL_PLAYER, X_OK);
}

static bool needs_audio(const struct game *g)
{
    return g->app == PACKAGE ? package_sound(g->package) : g->app != READER;
}

/* Being on the bus proves D-Bus. Start the audio service if it is missing
 * and let each finished job prompt another look at the real state. One
 * process carries all audio (docs/AUDIO_SESSION.md). */
static bool audio_ready(struct scope *s, int cancel)
{
    static const char *const units[] = { "pipewire.service" };
    const int count = (int)(sizeof(units) / sizeof(*units));
    int64_t end = now_us() + 3 * SECOND;
    bool asked = false;
    for (;;) {
        bool ready = true;
        for (int i = 0; native && i < count; i++) {
            char state[64];
            bool known = native_ask("state", units[i], state, sizeof(state));
            bool active = known && !strncmp(state, "running", 7);
            if (!known || (asked && (!strncmp(state, "failed", 6) || !strncmp(state, "skipped", 7))))
                return false;
            ready &= active;
        }
        for (int i = 0; !native && i < count; i++) {
            char *path = NULL, *state = NULL;
            bool known = sd_bus_path_encode(ROOT "/unit", units[i], &path) >= 0 &&
                         sd_bus_get_property_string(s->bus, SERVICE, path, UNIT, "ActiveState",
                                                    NULL, &state) >= 0;
            bool active = known && (!strcmp(state, "active") || !strcmp(state, "reloading"));
            bool failed = !known || (asked && !strcmp(state, "failed"));
            free(state);
            free(path);
            if (failed)
                return false;
            ready &= active;
        }
        if (ready)
            return true;
        if (!asked) {
            s->any = asked = true;
            if (!subscribe(s, "JobRemoved"))
                return false;
            char reply[64];
            for (int i = 0; i < count; i++)
                if (native ? !native_ask("start", units[i], reply, sizeof(reply)) :
                    sd_bus_call_method(s->bus, SERVICE, ROOT, MANAGER, "StartUnit", NULL, NULL,
                                       "ss", units[i], "replace") < 0)
                    return false;
            continue;
        }
        if (now_us() >= end || !wait_change(s, end, cancel))
            return false;
    }
}

/* Ports, PSP and DS games and RetroArch's close behind the menu (bird-behind.h), unless the card says no. */
static void menu_may_come_first(const struct game *g)
{
    char text[sizeof("panel\n\n") + sizeof(g->path)] = "";
    bool may = (g->app == PORT || g->app == PSP || g->app == DS || (!g->app && !*g->song && !small_player(g))) &&
               access(MENU_WAITS, F_OK);
    if (may && !kiosk(g))
        snprintf(text, sizeof(text), "panel\n%s\n", g->path);
    if (!may || !store(MENU_FIRST, text))
        unlink(MENU_FIRST);
}

/* The compositor for one application. It holds the lock for as long as it
 * lives, and the kernel kills it with its owner. */
static bool kiosk_start(struct game *g)
{
    char listening[32], game[sizeof("BIRD_GAME=") + sizeof(g->path)];
    char perf_word[sizeof("BIRD_PERF_CHOICE=") + 16];
    const char *const env[] = {
        "HOME=/storage", "PATH=/usr/bin:/usr/sbin", "XDG_RUNTIME_DIR=/var/run/0-runtime-dir",
        "WLR_DRM_DEVICES=/dev/dri/card1", "WLR_BACKENDS=drm,libinput",
        "WLR_LIBINPUT_NO_DEVICES=1", "XKB_CONFIG_ROOT=/usr/share/X11/xkb", NO_WORKAROUNDS,
        listening,
        /* The in-game menu is for these three (docs/GAME_MENU.md). */
        g->app == PSP ? "BIRD_GAME_KIND=psp" : g->app == DS ? "BIRD_GAME_KIND=ds" :
        g->app == PORT ? "BIRD_GAME_KIND=port" : NULL,
        game, perf_word, NULL,
    };
    const struct sockaddr_un address = { AF_UNIX, DISPLAY_SOCKET };
    pid_t owner = getpid();
    int display = -1, lock = open(KIOSK_LOCK, O_RDWR | O_CREAT | O_CLOEXEC, 0600);
    if (lock < 0 || flock(lock, LOCK_EX | LOCK_NB))
        goto fail;
    /* A dead compositor's socket may remain. The lock proves it is dead. */
    unlink(DISPLAY_SOCKET);
    unlink(KIOSK_READY);
    unlink(BIRD_RUN "/menu-pick");
    menu_may_come_first(g);
    snprintf(game, sizeof(game), "BIRD_GAME=%s", g->path);
    snprintf(perf_word, sizeof(perf_word), "BIRD_PERF_CHOICE=%s", perf_override ? perf_override : "");
    display = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
    if (display < 0 || bind(display, (const struct sockaddr *)&address, sizeof(address)) ||
        listen(display, 128))
        goto fail;
    snprintf(listening, sizeof(listening), "BIRD_KIOSK_LISTEN=%d", display);
    fflush(stdout);
    if (!(g->kiosk = fork())) {
        sigset_t none;
        sigemptyset(&none);
        sigprocmask(SIG_SETMASK, &none, NULL);
        if (prctl(PR_SET_PDEATHSIG, SIGKILL) || getppid() != owner || fcntl(lock, F_SETFD, 0) ||
            fcntl(display, F_SETFD, 0))
            _exit(125);
        execve(KIOSK, (char *const[]){ KIOSK, NULL }, (char **)env);
        _exit(127);
    }
    if (g->kiosk > 0)
        g->kiosk_fd = pidfd_open(g->kiosk, 0);
fail:
    /* From here only the compositor can accept. If it dies, the kernel
     * refuses its waiting clients too. */
    if (display >= 0)
        close(display);
    if (lock >= 0)
        close(lock);
    return g->kiosk > 0 && g->kiosk_fd >= 0;
}

static bool kiosk_wait(const struct game *g)
{
    char event[4096];
    int64_t end = now_us() + 5 * SECOND, now;
    bool ready = false;
    int fd = inotify_init1(IN_CLOEXEC | IN_NONBLOCK);
    if (fd >= 0 && inotify_add_watch(fd, BIRD_RUN, IN_MOVED_TO) >= 0)
        while (!(ready = present(KIOSK_READY)) && (now = now_us()) >= 0 && now < end) {
            struct pollfd p[] = { { .fd = fd, .events = POLLIN },
                { .fd = g->kiosk_fd, .events = POLLIN }, { .fd = g->signals, .events = POLLIN } };
            if (poll(p, 3, (end - now) / 1000 + 1) < 0 || p[1].revents || p[2].revents)
                break;
            while (read(fd, event, sizeof(event)) > 0)
                ;
        }
    if (fd >= 0)
        close(fd);
    return ready;
}

static void kiosk_stop(struct game *g)
{
    if (g->kiosk <= 0)
        return;
    struct pollfd p = { .fd = g->kiosk_fd, .events = POLLIN };
    kill(g->kiosk, SIGTERM);
    if (g->kiosk_fd < 0 || poll(&p, 1, 2000) != 1)
        kill(g->kiosk, SIGKILL);
    waitpid(g->kiosk, NULL, 0);
    /* A killed kiosk cannot remove this itself. The socket is ours. */
    unlink(KIOSK_READY);
    unlink(DISPLAY_SOCKET);
}

/* No link may lead a managed save into another provider's folder. */
static bool folders(char *path)
{
    struct stat st;
    for (char *p = path + sizeof(DATA); ; p++) {
        char end = *p;
        if (end && end != '/')
            continue;
        *p = 0;
        bool ok = (!mkdir(path, 0755) || errno == EEXIST) && !lstat(path, &st) && S_ISDIR(st.st_mode);
        *p = end;
        if (!ok || !end)
            return ok;
    }
}

#include "bird-music.h"

/* What the card shows now, for music that plays on its own (docs/MUSIC.md).
 * Nothing playing: one datagram nobody takes. */
static void music_off(void)
{
    bird_music_tell("content off");
}

static void music_content(const char *what)
{
    static bool told;
    if (bird_music_tell(what) && !told)
        told = !atexit(music_off);
}

#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-function"
#define BIRD_SAVE_RAW
#include "bird-save.h"
#pragma GCC diagnostic pop
#include "bird-adopt.h"

static int session_lock(void)
{
    int fd = open(BIRD_RUN "/content-session.lock", O_RDWR | O_CREAT | O_CLOEXEC, 0644);
    if (fd >= 0 && !flock(fd, LOCK_EX))
        return fd;
    if (fd >= 0)
        close(fd);
    return -1;
}

static void session_unlock(int fd)
{
    /* The gated child still holds a copy of this description. */
    flock(fd, LOCK_UN);
    close(fd);
}

static pid_t spawn(char *const args[])
{
    fflush(stdout);
    pid_t pid = fork();
    if (!pid) {
        sigset_t none;
        sigemptyset(&none);
        sigprocmask(SIG_SETMASK, &none, NULL);
        execv(args[0], args);
        _exit(127);
    }
    return pid;
}

#include "bird-port-ready.h"
#include "bird-save-queue.h"
#include "bird-perf.h"
#include "bird-app-run.h"
#include "bird-owner.h"
#include "bird-carry.h"
#ifdef BIRD_DEVICE_NO_STICKS
#define BIRD_DPAD_ARROWS BIRD_RUN "/dpad-arrows"
#endif
#include "bird-dpad.h"

#ifdef BIRD_DEVICE_NO_STICKS
/* The kiosk carries readers and the media player as well as games.
 * They need arrows, even when the person changes the global setting.
 * An ordinary game using direct scanout needs no extra marker. */
static void dpad_kiosk(bool arrows)
{
    if (arrows) {
        if (!store(BIRD_DPAD_ARROWS, "1\n"))
            puts("Bird D-pad navigation marker unavailable");
    } else
        unlink(BIRD_DPAD_ARROWS);
}

/* run-content.sh hands off through bird-scope launch, also for linked
 * games. No extra process or script lookup on the main launch path. */
static void dpad_script(char **args)
{
    bool arrows = !strcmp(args[0], PLAYER) || !strcmp(args[0], "/usr/bin/bird-ask") ||
        (!strcmp(args[0], "env") && args[1] &&
         ((!strcmp(args[1], "-C") && args[2] && !strcmp(args[2], READER_DIR)) ||
          !strncmp(args[1], "BIRD_EBOOK_PATH=", sizeof("BIRD_EBOOK_PATH=") - 1)));
    dpad_kiosk(arrows);
    if (!arrows && pad_choice() == PAD_STICK)
        dpad_set(1);
}
#endif

/* Use the same client as the exit control, with its save grace, its
 * standby lock and its proof of absence. Uncertainty is never an exit. */
static void stop_scope(const char *unit, const char *id)
{
    char *const args[] = { "/proc/self/exe", "stop", (char *)unit, (char *)id, NULL };
    for (;;) {
        int status = 0;
        pid_t pid = spawn(args);
        if (pid > 0 && waitpid(pid, &status, 0) == pid && WIFEXITED(status) &&
            WEXITSTATUS(status) == GONE)
            return;
        usleep(250000);
    }
}

static void forget(const char *unit)
{
    char text[512], line[80];
    int lock;
    while ((lock = session_lock()) < 0)
        usleep(250000);
    snprintf(line, sizeof(line), "\nunit=%s\n", unit);
    if (load(RECORD, text, sizeof(text)) > 0 && strstr(text, line))
        while (unlink(RECORD) && errno != ENOENT)
            usleep(250000);
    /* Nobody else collects the group of a program that ended by itself. This
     * refuses while anything is left in it. */
    char path[160];
    if (native && native_path(unit, NULL, path, sizeof(path)))
        rmdir(path);
    session_unlock(lock);
}

/* RetroArch takes this folder at its start and gives it back as it closes. One
 * that crashed or was killed can't, and would hold up every power off. Nothing
 * is lost here: a folder with anything in it stays. Its game has gone. */
static void drop_claim(const char *id)
{
    char path[96];
    snprintf(path, sizeof(path), BIRD_RUN "/unsaved-%.32s", id);
    if (!rmdir(path))
        printf("Bird game left no save behind id=%.32s\n", id);
}

static int group_file(const char *unit, const char *file)
{
    struct stat st;
    char link[32], path[128];
    int fd = freezer(unit, &st);
    if (fd < 0)
        return -1;
    snprintf(link, sizeof(link), "/proc/self/fd/%d", fd);
    ssize_t n = readlink(link, path, sizeof(path) - 1);
    close(fd);
    if (n <= 0)
        return -1;
    path[n] = 0;
    char *name = strrchr(path, '/');
    if (!name || name + 1 + strlen(file) >= path + sizeof(path))
        return -1;
    strcpy(name + 1, file);
    return open(path, O_RDONLY | O_CLOEXEC);
}

/* gptokeyb turns the pad into keys for a port. When it ends it sleeps for a
 * second, or for three when it saw Select + Start and ended the game itself.
 * PortMaster kills it, so once only gptokeyb is left, do the same. Returns
 * another process that is still there, to wait for, or -1. */
static int drop_mapper(int procs)
{
    char text[256], path[64], name[32];
    int fds[4], count = 0;
    ssize_t n = pread(procs, text, sizeof(text) - 1, 0);
    if (n <= 0 || n == sizeof(text) - 1)
        return -1;
    text[n] = 0;
    bool only = true;
    for (char *p = strtok(text, "\n"); p && only; p = strtok(NULL, "\n")) {
        only = count < 4 && (fds[count] = pidfd_open(atoi(p), 0)) >= 0;
        if (!only)
            break;
        count++;
        snprintf(path, sizeof(path), "/proc/%s/comm", p);
        only = load(path, name, sizeof(name)) > 0 && (!strcmp(name, "gptokeyb\n") || !strcmp(name, "gptokeyb2\n"));
    }
    int other = only || !count ? -1 : fds[--count];
    while (count--) {
        if (only)
            pidfd_send_signal(fds[count], SIGKILL, NULL, 0);
        close(fds[count]);
    }
    return other;
}

/* The kernel knows when the last process has left, including one that
 * outlived RetroArch. The open file stays bound to this exact group. */
static int wait_empty(const struct game *g, int events)
{
    char text[128];
    int procs = g->app == PORT ? group_file(g->unit, "cgroup.procs") : -1, result = 0;
    for (;;) {
        ssize_t n = pread(events, text, sizeof(text) - 1, 0);
        if (n < 0 && errno == ENODEV)
            break;
        if (n > 0) {
            text[n] = 0;
            if (strstr(text, "populated 0"))
                break;
        }
        int other = procs >= 0 ? drop_mapper(procs) : -1;
        struct pollfd p[] = { { .fd = events, .events = POLLPRI }, { .fd = g->signals, .events = POLLIN },
                              { .fd = other, .events = POLLIN } };
        if (n <= 0)
            p[0].fd = -1;
        poll(p, 3, procs >= 0 ? 20 : 250);
        if (other >= 0)
            close(other);
        if (p[1].revents) {
            result = interrupted(g, 0);
            break;
        }
    }
    if (procs >= 0)
        close(procs);
    return result;
}

/* An app is its first program. Others often end a moment after it. */
static bool left_behind(int events)
{
    char text[128];
    for (int i = 0; i < 2; i++) {
        ssize_t n = pread(events, text, sizeof(text) - 1, 0);
        if (n <= 0)
            return false;
        text[n] = 0;
        if (!strstr(text, "populated 1"))
            return false;
        struct pollfd p = { .fd = events, .events = POLLPRI };
        if (!i)
            poll(&p, 1, 100);
    }
    return true;
}

static void child(struct game *g, int gate)
{
    const size_t fixed = sizeof(profile) / sizeof(*profile);
    const char *env[sizeof(profile) / sizeof(*profile) + 15] = {0};
    char id[33], program[64], perf_word[sizeof("BIRD_PERF_CHOICE=") + 16], extra[7][4200], song[4200], vulkan[VULKAN_ENV][256];
    size_t used = 0;
    /* While the compositor starts */
    int vulkans = g->app == PORT ? package_vulkan(vulkan) : 0;
    for (ssize_t n; used < sizeof(id); used += n)
        if ((n = read(gate, id + used, sizeof(id) - used)) <= 0)
            _exit(125);
    if (id[32] != 'A')
        _exit(125);
    id[32] = 0;
    oom_score(OOM_GAME);
    if (g->app == PACKAGE) {
        sigset_t none;
        int log = open(EXEC_LOG, O_WRONLY | O_APPEND | O_CLOEXEC);
        if (log < 0 || dup2(log, 1) < 0 || dup2(log, 2) < 0)
            _exit(125);
        sigemptyset(&none);
        sigprocmask(SIG_SETMASK, &none, NULL);
        package_exec(g->package, g->package->program, *g->path ? g->path : g->package->word, id);
    }
    snprintf(extra[0], sizeof(*extra), "INVOCATION_ID=%s", id);
    snprintf(extra[1], sizeof(*extra), "BIRD_PROVIDER_ID=%s", g->provider);
    snprintf(extra[2], sizeof(*extra), "BIRD_PROVIDER_DIR=%s", g->directory);
    snprintf(extra[3], sizeof(*extra), "BIRD_PROVIDER_CORE=%s", g->tuple->core);
    snprintf(extra[4], sizeof(*extra), "BIRD_PROVIDER_SAVES=%s", g->saves);
    snprintf(extra[5], sizeof(*extra), "BIRD_PROVIDER_STATES=%s", g->states);
    snprintf(extra[6], sizeof(*extra), "LIBRETRO_DIRECTORY=%s", g->directory);
    snprintf(song, sizeof(song), "BIRD_SONG=%s", g->song);
    snprintf(perf_word, sizeof(perf_word), "BIRD_PERF_CHOICE=%s", perf_override ? perf_override : "");
    memcpy(env, profile, sizeof(profile));
    const char **more = env + fixed; /* no gap: the first NULL ends it */
    *more++ = extra[0];
    if (g->app == PORT) {
        /* Ports bring engines that the workaround file may name. */
        *more++ = "PYTHONPYCACHEPREFIX=" PORT_CACHE;
        *more++ = "PYTHONDONTWRITEBYTECODE=1";
        for (int i = 0; i < vulkans; i++)
            *more++ = vulkan[i];
    } else if (g->app == READER) {
        *more++ = "KO_HOME=/storage/.config/koreader";
        *more++ = "KO_MULTIUSER=1";
        *more++ = "SDL_FULLSCREEN=1";
        *more++ = "SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS=1";
    } else if (g->app == PLAYER_APP) {
        /* This table already is the profile's result. */
        *more++ = "BIRD_PROFILE_PATH=/dev/null";
    } else {
        *more++ = NO_WORKAROUNDS;
        if (g->app == DS && !dsperate(g))
            *more++ = "J_CONF=" SYSTEM_CFG;
    }
    if (g->app == PORT || g->app == DS || g->app == READER)
        *more++ = SDL_OWN_SEARCH;
    for (int i = 1; !g->app && i < 7; i++)
        *more++ = extra[i];
    *more++ = perf_word; /* the in-game menu's POWER MODE row */
    if (g->app == PSP) /* its own SDL (sdl3-pipewire.patch); SDL3 asks this name before SDL_AUDIODRIVER */
        *more++ = "SDL_AUDIO_DRIVER=pipewire,pulseaudio";
    /* start_saves() will finish what it leaves in its claim. */
    if ((!g->app || g->app == PSP) && native)
        *more++ = *g->song ? song : "BIRD_SAVE_WRITER=1"; /* a song leaves nothing */
    if (g->join)
        *more++ = "BIRD_SOUND_GATE=" SOUND_GATE;
    snprintf(program, sizeof(program), "/usr/bin/%s", g->tuple->program);
    if (small_player(g))
        strcpy(program, SMALL_PLAYER);
    char *const args[] = { program, "--bird-session", (char *)g->tuple->platform,
        (char *)g->tuple->core, g->path, g->saves, g->states, NULL };
    if (!g->app)
        alias_write(g->path);
    sigset_t none;
    sigemptyset(&none);
    sigprocmask(SIG_SETMASK, &none, NULL);
    if (g->app) {
        int log = open(EXEC_LOG, O_WRONLY | O_APPEND | O_CLOEXEC);
        if (log < 0 || dup2(log, 1) < 0 || dup2(log, 2) < 0)
            _exit(125);
    }
    if (g->app == PLAYER_APP) {
        /* Keep the single controls owner and MPV position adapter. */
        execve(PLAYER, (char *const[]){ PLAYER, g->path, "kiosk", NULL }, (char **)env);
        _exit(127);
    }
    if (g->app == READER) {
        if (!reader_available() || chdir(READER_DIR))
            _exit(125);
        execve("./luajit", (char *const[]){ "./luajit", "reader.lua", g->path, NULL }, (char **)env);
        _exit(127);
    }
    if (dsperate(g))
        dsperate_exec(g, env);
    if (g->app == DS) {
        execve(DRASTIC, (char *const[]){ DRASTIC, g->path, NULL }, (char **)env);
        _exit(127);
    }
    execve(program, g->app == PSP ? (char *const[]){ program, "--pause-menu-exit", g->path, NULL } :
                    g->app == PORT ? (char *const[]){ program, g->path, NULL } : args, (char **)env);
    perror(program);
    _exit(127);
}

static void append_log(void)
{
    struct stat st;
    int fd = open(EXEC_LOG, O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return;
    if (!fstat(fd, &st) && st.st_size) {
        off_t at = st.st_size > 262144 ? st.st_size - 262144 : 0;
        puts("--- ROCKNIX application log (private raw, last 256 KiB) ---");
        fflush(stdout);
        while (at < st.st_size && sendfile(1, fd, &at, st.st_size - at) > 0)
            ;
        puts("--- end ROCKNIX application log ---");
    }
    close(fd);
}

/* The last 30 seconds of a game, for whoever turned that on (docs/CLIPS.md).
 * Off costs one look for a file, after the game may start. */
/* A first game may load and draw while the sound server is still coming up, off
 * without its file (docs/AUDIO_SESSION.md, "A game that starts beside the sound
 * server"). Only RetroArch waits for the gate, and only a server that isn't
 * running yet is worth it. */
static bool sound_late(const struct game *g)
{
    char state[64], reply[64];
    if (!native || g->app || small_player(g) || access(SOUND_LATE, F_OK) ||
        !native_ask("state", "pipewire.service", state, sizeof(state)) || !strncmp(state, "running", 7))
        return false;
    unlink(SOUND_GATE);
    return native_ask("start", "pipewire.service", reply, sizeof(reply));
}

/* Clear a persisted mute and reapply the saved volume. bird-gain looks, and goes on as
 * bird-volume.sh under timeout when something has to change. */
static pid_t restore_volume(const struct game *g)
{
    return spawn((char *const[]){ "/usr/bin/bird-gain", "restore", (char *)g->token, NULL });
}

/* Whether the start still reads ahead what the first game and the menu use
 * (bird-readahead). Not known counts as no. */
static bool still_reading(void)
{
    char state[64];
    return native && native_ask("state", "bird-readahead", state, sizeof(state)) &&
           (!strncmp(state, "waiting", 7) || !strncmp(state, "starting", 8) || !strncmp(state, "running", 7));
}

/* The same for a game that opens while the start still reads. The worker, its Pulse
 * libraries and the script's tools are up to 2 MB more from a card that the game waits
 * for, and the audio session has just put the saved level, the speaker and no mute on a
 * fresh codec by itself (bird-audio.c). So the worker looks after that, 4 s later at most.
 * Ending the game ends the wait too. */
static pid_t restore_volume_later(const struct game *g)
{
    if (!still_reading())
        return restore_volume(g);
    fflush(stdout);
    pid_t owner = getpid(), pid = fork();
    if (pid)
        return pid;
    /* While it waits it is a copy of us, with the compositor's lock among what it holds.
     * So it never outlives us. */
    if (prctl(PR_SET_PDEATHSIG, SIGKILL) || getppid() != owner)
        _exit(1);
    sigset_t none;
    sigemptyset(&none);
    sigprocmask(SIG_SETMASK, &none, NULL);
    for (int64_t end = now_us() + 4 * SECOND; now_us() < end && still_reading();)
        usleep(50000);
    /* The check is the game's to end, with all it started (volume_stop). */
    prctl(PR_SET_PDEATHSIG, 0);
    execl("/usr/bin/bird-gain", "bird-gain", "restore", g->token, NULL);
    _exit(127);
}

/* Ends what remains of the check, and collects it. While the script runs, its timeout
 * passes the signal on to the whole group. Before a game is let go, too: a worker that
 * still waits holds what the next game needs. */
static void volume_stop(pid_t volume)
{
    int status;
    if (volume > 0 && waitpid(volume, &status, WNOHANG) == 0) {
        kill(volume, SIGTERM);
        waitpid(volume, &status, 0);
    }
}

/* Lets a game that runs beside the sound server's start into it: once the
 * server answers and the volume is back, or after 3 s, when the game plays
 * without sound and is not refused. A game that ends or a stop ends the wait.
 * Returns the volume worker if it still runs, or -1. */
static pid_t join_sound(const struct game *g, int game)
{
    struct pollfd p[] = { { .fd = game, .events = POLLIN }, { .fd = g->signals, .events = POLLIN } };
    int64_t end = now_us() + 3 * SECOND;
    pid_t volume = -1;
    int status;
    while (now_us() < end) {
        if (volume < 0) {
            char state[64];
            if (!native_ask("state", "pipewire.service", state, sizeof(state)) ||
                !strncmp(state, "failed", 6) || !strncmp(state, "skipped", 7))
                break;
            if (!strncmp(state, "running", 7) && (volume = restore_volume(g)) < 0)
                break;
        } else if (waitpid(volume, &status, WNOHANG)) {
            volume = -1;
            break;
        }
        if (poll(p, 2, 5) > 0)
            break;
    }
    int fd = open(SOUND_GATE, O_WRONLY | O_CREAT | O_CLOEXEC, 0600);
    if (fd >= 0)
        close(fd);
    return volume;
}

#ifndef CLIP
#define CLIP "/usr/bin/bird-clip"
#endif
#define CLIP_STUCK BIRD_RUN "/clip-stuck" /* until a restart: no more clips */
static pid_t clip_start(const struct game *g)
{
    if (access(STATE_DIR "/clips", F_OK) || !access(CLIP_STUCK, F_OK) ||
        (g->app && g->app != DS && g->app != PSP && g->app != PORT))
        return -1;
    return spawn((char *const[]){ CLIP, (char *)g->path, NULL });
}

static bool clip_gone(pid_t pid)
{
    for (int i = 0; i < 100; i++) {
        if (waitpid(pid, NULL, WNOHANG))
            return true;
        usleep(2000);
    }
    return false;
}

/* It holds the display open, and the menu's picture comes back when the last
 * one lets go of it. So this waits, 0.4 s at most: a process stuck in the
 * encoder's driver doesn't even die from KILL, and neither the menu nor a power
 * off may wait for that. It is left behind and nobody uses the encoder again. */
static void clip_stop(pid_t pid)
{
    if (pid <= 0 || clip_gone(pid))
        return;
    kill(pid, SIGKILL);
    if (clip_gone(pid))
        return;
    int fd = open(CLIP_STUCK, O_WRONLY | O_CREAT | O_CLOEXEC, 0600);
    if (fd >= 0)
        close(fd);
    unlink(BIRD_RUN "/clip/ring");
    puts("Bird clip recorder stuck, off until a restart");
}

/* The port, its compositor and its record belong to `bird-scope exit` now. The
 * recorder of the last seconds is ours and holds the display. */
static void let_go(struct game *g, pid_t clip)
{
    g->left = true;
    if (clip > 0) {
        kill(clip, SIGTERM);
        clip_stop(clip);
    }
}

/* A core that hangs in a game restarts the handheld (docs/HANG_GUARD.md): from
 * ten seconds after it has settled, which its start doesn't pay for, until it
 * ends. A kernel without the guard has no such file. */
#define HANG_GUARD BIRD_PERF_ROOT "/sys/kernel/bird_hang/game"
#define HANG_AFTER_MS 10000

static int hang_guard = -1;

static void hang_guard_on(void)
{
    hang_guard = open(HANG_GUARD, O_WRONLY | O_CLOEXEC);
    if (hang_guard >= 0 && write(hang_guard, "1\n", 2) != 2)
        puts("Bird hang guard unavailable");
}

static void hang_guard_off(void)
{
    if (hang_guard < 0)
        return;
    if (pwrite(hang_guard, "0\n", 2, 0) != 2)
        puts("Bird hang guard stays on");
    close(hang_guard);
    hang_guard = -1;
}

static int play(struct game *g, struct scope *s)
{
    char hex[SD_ID128_STRING_MAX], *group = NULL, text[512];
    int gate[2], status, result = 1, events = -1, pid_fd = -1;
    int lock = session_lock();
    if (lock < 0)
        return 1;
    if (pipe2(gate, O_CLOEXEC)) {
        session_unlock(lock);
        return 1;
    }
    fflush(stdout);
    pid_t pid = fork();
    if (!pid) {
        close(gate[1]);
        child(g, gate[0]);
    }
    close(gate[0]);
    s->name = g->unit;
    s->any = s->notified = false;
    bool ready = pid > 0 && (pid_fd = pidfd_open(pid, 0)) >= 0 &&
                 enclose(s, pid_fd, hex, &group) == ACTIVE &&
                 (events = group_file(g->unit, "cgroup.events")) >= 0;
    if (ready) {
        snprintf(text, sizeof(text), "version=2\nboundary=systemd-scope\nstate=active\n"
                 "session_token=%s\nboot_id=%s\nunit=%s\ninvocation_id=%s\ncontrol_group=%s\n",
                 g->token, g->boot, g->unit, hex, group);
        ready = store(RECORD, text);
    }
    session_unlock(lock);
    /* The manager would otherwise queue its signals here all game long. */
    s->bus = sd_bus_flush_close_unref(s->bus);
    /* Ports may bring X11 or their own display probes. The other programs only
     * speak Wayland, so their start overlaps the compositor's. */
    bool early = kiosk(g) && g->app != PORT && (g->app != PACKAGE || g->package->window);
    if (ready && g->app == PORT && (ready = kiosk_wait(g)))
        stage("kiosk-ready");
    /* A job or kiosk notification can coincide with cancellation.
     * Check once more before granting the child permission to exec. */
    int stopped = interrupted(g, 0);
    if (stopped) {
        result = stopped;
        ready = false;
    }
    if (ready) {
        memcpy(text, hex, 32);
        text[32] = 'A';
        ready = write(gate[1], text, 33) == 33;
    }
    close(gate[1]);
    if (!ready) {
        if (!stopped)
            printf("Bird content boundary unavailable unit=%s\n", g->unit);
        if (pid > 0)
            waitpid(pid, &status, 0);
        forget(g->unit);
        goto out;
    }
    printf("Bird managed application scope=%s invocation=%s\n", g->unit, hex);
    snprintf(g->invocation, sizeof(g->invocation), "%.32s", hex);
    /* Clear a persisted mute and reapply the saved volume. RetroArch opens
     * audio later than this takes, and a failure never refuses a game. */
    pid_t volume = -1;
    if (g->join)
        volume = join_sound(g, pid_fd);
    else if (needs_audio(g))
        volume = restore_volume_later(g);
    pid_t clip = clip_start(g);
    if (!kiosk(g))
        menu_may_come_first(g);
    bool shown = !early || kiosk_wait(g);
    if (early && shown)
        stage("kiosk-ready");
    struct pollfd p[] = { { .fd = pid_fd, .events = POLLIN }, { .fd = g->signals, .events = POLLIN } };
    /* A power mode's CPU cap waits until the game has started, and so does the look at the
     * card, whose first answer may take 40 ms of reading. The hang guard comes ten seconds later. */
    int wait = shown ? PERF_SETTLE_MS : 0, guard = shown && !g->app ? HANG_AFTER_MS : -1, ready_fds;
    while ((ready_fds = poll(p, 2, wait < 0 ? guard : wait)) <= 0) {
        if (ready_fds < 0 && errno == EINTR)
            continue;
        if (ready_fds || !wait)
            break;
        if (wait > 0) {
            bird_perf_settle();
            room_for_game(SAVE_DATA);
            wait = -1;
        } else {
            hang_guard_on();
            guard = -1;
        }
    }
    hang_guard_off();
    stopped = p[1].revents ? interrupted(g, 0) : 0;
    if (stopped == LET_GO) {
        volume_stop(volume);
        let_go(g, clip);
        result = TOLD;
        goto out;
    }
    if (!shown && !stopped)
        puts("Bird compositor did not start");
    if (!shown || stopped)
        stop_scope(g->unit, hex);
    result = waitpid(pid, &status, 0) != pid ? 1 :
             WIFSIGNALED(status) ? 128 + WTERMSIG(status) : WEXITSTATUS(status);
    if (clip > 0)
        kill(clip, SIGTERM);
    /* Before the controls go back to the menu. */
    volume_stop(volume);
    if (result > 128 && result <= 192) {
        snprintf(text, sizeof(text), result == 143 ? "sigterm" : result == 137 ? "sigkill" :
                 "signal-%d", result - 128);
    } else {
        snprintf(text, sizeof(text), result ? "exit-%d" : "success", result);
    }
    struct timespec t = {0};
    clock_gettime(CLOCK_BOOTTIME, &t);
    printf("Bird managed scope return status=%d class=%s uptime=%lld.%02ld\n", result, text,
           (long long)t.tv_sec, t.tv_nsec / 10000000);
    if (!stopped && g->app == PACKAGE && left_behind(events))
        stop_scope(g->unit, hex);
    if (!stopped && (stopped = wait_empty(g, events)) == LET_GO) {
        /* The check was stopped above. */
        let_go(g, clip);
        result = TOLD;
        goto out;
    }
    if (stopped)
        stop_scope(g->unit, hex);
    clip_stop(clip);
    /* Nothing is left to show. The compositor closes beside the paperwork;
     * kiosk_stop waits for it. */
    if (g->kiosk > 0)
        kill(g->kiosk, SIGTERM);
    if (stopped)
        result = stopped;
    else if (!shown)
        result = 1;
    /* Before the record goes: standby and power off look for it next. */
    drop_claim(hex);
    forget(g->unit);
out:
    if (events >= 0)
        close(events);
    if (pid_fd >= 0)
        close(pid_fd);
    free(group);
    return result;
}

/* The last one to close the display makes the kernel set the menu's picture up
 * again, and that waits for a refresh. Held open here, a game that ended well
 * leaves the wait to the process that writes its saves behind the menu. Off
 * unless the file is there, as RetroArch's own part (bird-leave.patch). */
static int hold_display(void)
{
    if (access(BIRD_RUN "/quick-close", F_OK))
        return -1;
    int fd = open(DISPLAY_CARD, O_RDWR | O_CLOEXEC);
    /* The first to open it owns it. That has to be the game. */
    if (fd >= 0 && ioctl(fd, _IO('d', 0x1f) /* DRM_IOCTL_DROP_MASTER */)) {
        close(fd);
        fd = -1;
    }
    return fd;
}

static int session(struct game *g, struct scope *s, const char *request)
{
    int result;
    if (!native && (sd_bus_open_system(&s->bus) < 0 || sd_bus_set_method_call_timeout(s->bus, SECOND) < 0))
        return DECLINED;
    if ((result = wait_contract(g, s))) {
        if (result == 1)  /* 30 s without an answer: bird-port-notice.py says so. */
            store(BIRD_RUN "/port-notice", "unready\n");
        if (result != DECLINED)
            unlink(request);
        return result;
    }
    stage("contract-ready");
    /* DSperate reads nothing of that file. */
    if (kiosk(g) && !default_settings(g->tuple->platform))
        return DECLINED;
    if ((g->app == PSP && !psp_ready()) || (!g->app && !settings_ready()) || !known_profile())
        return DECLINED;
#ifdef BIRD_SPLIT
    if (!g->app) {
        if ((result = prepare_pack(g)) || !save_paths(g)) {
            if (result == DECLINED)
                return DECLINED;
            unlink(request);
            puts("Bird selected game pack unavailable");
            return 1;
        }
    }
#endif
    unlink(request);
    puts(kiosk(g) ? "display_path=kiosk" : "display_path=kms");
    if (g->app) {
        int fd = open(GOVERNOR, O_WRONLY | O_CLOEXEC);
        if (fd < 0 || write(fd, "performance\n", 12) != 12)
            puts("Bird CPU governor unavailable");
        close(fd);
    }
    music_content(g->app == PLAYER_APP ? !strncmp(g->path, MEDIA "LISTEN/", sizeof(MEDIA "LISTEN/") - 1) ?
                        "content listen" : "content watch" :
                    g->app == READER ? "content off" : "content game");
    if (kiosk(g)) {
        stage("kiosk-start");
        if (!kiosk_start(g))
            return 1;
    } else {
        stage("kms-direct");
    }
    if (!store(OSD, g->app ? "kiosk\n" : "retroarch\n"))
        puts("Bird OSD commands unavailable");
    pid_t ports = g->app == PORT ? ports_prepare() : 0;
    stage("services-start");
    /* The small player opens the sound chip itself, once the service has set the volume. */
    if (small_player(g)) {
        char reply[64];
        native_ask("start", "pipewire.service", reply, sizeof(reply));
    } else if (needs_audio(g) && !(g->join = sound_late(g)) && !audio_ready(s, g->signals))
        return 1;
    if (!ports_prepared(ports))
        return 1;
    stage("services-ready");
    int fd = open(EXEC_LOG, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd >= 0)
        close(fd);
    bird_perf_begin(g->tuple->core, g->app == READER);
    stage("provider-start");
    /* What follows the core's own folder is the title. */
    saves_quiet();
    if (!g->app)
        room_for_folders(SAVE_DATA, g->saves, g->states);
    size_t owner = sizeof(DATA "/Saves/") + (g->app ? 0 : strlen(g->tuple->saves)); /* a book or a film has none */
    if ((!g->app && !adopted(g->tuple, g->saves + owner) && !without_older(g->signals)) || !owned_saves(g))
        result = TOLD;
    else if (!g->app && !*g->song && !carried(g->tuple, g->saves + owner, g->path, g->signals))
        result = TOLD;
    else {
        limit_stop();
        result = limit_ran_out ? TOLD :
                 g->app || (folders(g->saves) && folders(g->states)) ? play(g, s) : 1;
    }
    stage(g->left ? "provider-left" : "provider-returned");
    if (!g->left)
        append_log();
    /* The game is over. Its own status must not start it again. */
    return result == DECLINED ? 1 : result;
}

/* This run's exact names. */
static bool named(struct game *g, struct timespec *t)
{
    char text[64], state;
    unsigned long long start;
    if (load("/proc/sys/kernel/random/boot_id", text, sizeof(text)) != 37 ||
        !start_ticks(getpid(), &state, &start) || clock_gettime(CLOCK_BOOTTIME, t))
        return false;
    snprintf(g->boot, sizeof(g->boot), "%.36s", text);
    snprintf(g->token, sizeof(g->token), "%.8s-%d-%llu", g->boot, getpid(), start);
    snprintf(g->unit, sizeof(g->unit), "bird-content-%.8s-%d-%llu.scope", g->boot, getpid(),
             t->tv_sec * 100ULL + t->tv_nsec / 10000000);
    snprintf(g->lease, sizeof(g->lease), BIRD_RUN "/content-runner-%s.state", g->token);
    return true;
}

/* Blocked here, collected by the owner between two steps. */
static int own_signals(void)
{
    sigset_t set;
    sigemptyset(&set);
    sigaddset(&set, SIGTERM);
    sigaddset(&set, SIGINT);
    sigaddset(&set, SIGHUP);
    sigaddset(&set, SIGUSR1);
    return sigprocmask(SIG_BLOCK, &set, NULL) ? -1 : signalfd(-1, &set, SFD_CLOEXEC | SFD_NONBLOCK);
}

#include "bird-switch.h"

static int run_package(const char *id, const char *word, const char *path);

/* Its game is gone, or another core runs it now. */
static int song_refused(const char *request)
{
    unlink(request);
    pid_t pid = spawn((char *const[]){ PART_SCREEN, "--notice", "CAN'T PLAY THIS SONG",
                                       "IT NEEDS ITS GAME, AND THE SAME\nEMULATOR AS WHEN YOU KEPT IT.", NULL });
    if (pid > 0)
        waitpid(pid, NULL, 0);
    return TOLD;
}

static void keep_latest(int log)
{
    int latest = open(LOGS "/stock-root-content-latest.log", O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (latest < 0)
        return;
    off_t at = 0;
    while (sendfile(latest, log, &at, 1 << 20) > 0)
        ;
    close(latest);
}

static int run_game(const char *request)
{
    static struct game g;
    struct scope s = {0};
    char text[256];
    struct timespec t;
    bool wanted = requested(&g, request);
    /* Read once for every start, also one that ends before its game. */
    bool black = limit_wanted();
    if (wanted && !second_ready(g.path)) {
        unlink(request);
        return TOLD;
    }
    /* No other runner knows songs, so from here on nothing is declined. */
    if (*g.song && !(wanted && filled(g.path)))
        return song_refused(request);
    if (g.app == PACKAGE) {
        unlink(request);
        return run_package(package_opener, NULL, g.path);
    }
    if (!request_parts(&g)) {
        unlink(request);
        return TOLD;
    }
    if (!wanted || !provider(&g) || !named(&g, &t))
        return *g.song ? song_refused(request) : DECLINED;
    snprintf(g.log, sizeof(g.log), LOGS "/stock-root-content-%.8s-%llu-kind%d.log",
             g.boot, t.tv_sec * 100ULL + t.tv_nsec / 10000000, g.kind);
    if ((g.signals = own_signals()) < 0)
        return DECLINED;
    /* Boot work and the library scan yield to this file, and the supervisor
     * keeps the panel away from the menu until it is gone. */
    snprintf(text, sizeof(text), "version=3\nsession_token=%s\n", g.token);
    if (!store(g.lease, text))
        return DECLINED;
    int in = open("/dev/null", O_RDONLY | O_CLOEXEC);
    int log = open(g.log, O_RDWR | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (in < 0 || log < 0 || dup2(in, 0) < 0 || dup2(log, 1) < 0 || dup2(log, 2) < 0) {
        unlink(g.lease);
        return DECLINED;
    }
    printf("Bird session log shareability=private-raw path=%s\n", g.log);
    stage("session-start");
    stage("guard-ready");
    printf("session_mode=content\nkind=%d core=%s name=%s host=%s content=%s\n",
           g.kind, g.tuple->core, g.name, g.path, g.path);
    /* Still black, with no menu drawn: nobody else would end a wait. */
    if (black)
        limit_start();
    int display = g.app ? -1 : hold_display();
#ifdef BIRD_DEVICE_NO_STICKS
    bool arrows = g.app == PLAYER_APP || g.app == READER;
    if (g.app)
        dpad_kiosk(arrows);
    if (!arrows)
#endif
    dpad_begin(g.path);
    int result = session(&g, &s, request);
#ifdef BIRD_DEVICE_NO_STICKS
    if (arrows)
        dpad_kiosk(false);
    else
#endif
    dpad_end(g.path);
    bird_perf_end();
    /* One that failed may have left its own picture up. */
    if (display >= 0 && result)
        close(display);
    sd_bus_flush_close_unref(s.bus);
    int stopped = interrupted(&g, 0);
    /* It came as the port was ending, or just before it began. */
    if (stopped == LET_GO)
        stopped = 0;
    if (result == LET_GO)
        result = TOLD;
    if (stopped) {
        if (result == DECLINED)
            unlink(request);
        result = stopped;
    }
    limit_stop();
    if (limit_ran_out) {
        /* The menu keeps RESUME GAME: LAST from trying this game again. */
        puts("Bird black start: the game did not start in time");
        if (!store(BIRD_RUN "/bird-black-timeout", "1\n"))
            puts("Bird black start limit not noted");
        unlink(request);
        result = TOLD;
    }
    if (result == DECLINED) {
        unlink(g.log);
        unlink(g.lease);
        return *g.song ? song_refused(request) : DECLINED;
    }
    stage("cleanup-start");
    /* A frontend that saves ends with 0. The others end however TERM ends
     * them, and only one that had to be killed counts as a failure. */
    if (!g.left) {
        confirm_switch(g.invocation, !stopped && (g.app && g.app != PSP ? result != 137 : !result));
        start_saves(true);
    }
    unlink(OSD);
    if (!g.left)
        kiosk_stop(&g);
    stage("cleanup-complete");
    time_t began = t.tv_sec; /* when the run was named */
    clock_gettime(CLOCK_BOOTTIME, &t);
    if (g.app == PORT && !stopped && !g.left)
        port_ended(g.path, (long)(t.tv_sec - began));
    printf("Bird ROCKNIX session result=%d uptime=%lld.%02ld\n", result, (long long)t.tv_sec,
           t.tv_nsec / 10000000);
    fflush(stdout);
    if (!g.left)
        keep_latest(log);
    while (unlink(g.lease) && errno != ENOENT)
        usleep(250000);
    return result;
}

/* Between the lease and its removal. */
static int package_session(struct game *g, struct scope *s)
{
    const struct package *p = g->package;
    int result;
    if (!native && (sd_bus_open_system(&s->bus) < 0 || sd_bus_set_method_call_timeout(s->bus, SECOND) < 0))
        return 1;
    /* A bare program needs nothing that is still starting after boot. */
    if ((p->window || p->sound) && (result = wait_contract(g, s)))
        return result == DECLINED ? 1 : result;
    if (p->window) {
        if (!store(OSD, "kiosk\n"))
            puts("Bird OSD commands unavailable");
        if (!kiosk_start(g))
            return 1;
    }
    if (p->sound && !audio_ready(s, g->signals))
        return 1;
    int fd = open(EXEC_LOG, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd >= 0)
        close(fd);
    if (p->sound) {
        char word[64];
        snprintf(word, sizeof(word), "content app %s", p->id);
        music_content(word);
    }
    stage("app-start");
#ifdef BIRD_DEVICE_NO_STICKS
    /* Windowed apps use the gamepad through the kiosk. The native
     * menu and text screens still get ordinary directional buttons. */
    if (p->window) {
        dpad_kiosk(false);
        if (pad_choice() == PAD_STICK)
            dpad_set(1);
    }
#endif
    result = play(g, s);
#ifdef BIRD_DEVICE_NO_STICKS
    if (p->window)
        dpad_set(0);
#endif
    stage("app-returned");
    append_log();
    return result == DECLINED ? 1 : result;
}

enum { PACKAGE_IS_MENU = 24 }; /* no exit status of an app's or a signal's */

/* word: the menu row's, "" for the plain one. Without a word it opens path. */
static int run_package(const char *id, const char *word, const char *path)
{
    static struct game g = { .app = PACKAGE, .kiosk_fd = -1 };
    static struct package p;
    struct scope s = {0};
    char text[256];
    struct timespec t;
    int why = package_open(&p, id, word);
    if (why != PACKAGE_READY) {
        package_say(&p, why == PACKAGE_ABSENT ? "%s ISN'T ON THIS CARD" : why == PACKAGE_PART ?
                    "%s NEEDS AN ADD-ON" : "%s IS DAMAGED", why == PACKAGE_PART ?
                    "ADD IT IN UPDATER." : "ADD IT AGAIN FROM THE APP STORE.");
        return 1;
    }
    /* Opening a theme's row means choosing it: the supervisor asks. */
    if (package_menu(&p))
        return PACKAGE_IS_MENU;
    if (!package_whole(&p)) {
        package_say(&p, "%s IS NOT COMPLETE", "ITS DOWNLOADS ARE MISSING.\nFINISH THEM IN THE APP STORE.");
        return 1;
    }
    g.package = &p;
    snprintf(g.path, sizeof(g.path), "%s", path ? path : "");
    if (!package_folders(&p) || !named(&g, &t) || (g.signals = own_signals()) < 0) {
        package_say(&p, "%s CAN'T START", "COULDN'T WRITE TO THE CARD.");
        return 1;
    }
    snprintf(g.log, sizeof(g.log), LOGS "/app-%s.log", p.id);
    snprintf(text, sizeof(text), "version=3\nsession_token=%s\n", g.token);
    if (!store(g.lease, text))
        return 1;
    int in = open("/dev/null", O_RDONLY | O_CLOEXEC);
    int log = open(g.log, O_RDWR | O_CREAT | O_TRUNC | O_CLOEXEC, 0644), old = dup(1);
    if (in >= 0 && log >= 0) {
        dup2(in, 0);
        dup2(log, 1);
        dup2(log, 2);
    }
    printf("app=%s word=%s mount=%s kind=%s\n", p.id, p.word, p.dir, p.window ? "window" : "screen");
    hook_quiet(p.id);
    /* It wants the air for itself, or it is the app whose job runs: never two. */
    if (p.wifi || job_of(p.id))
        hook_stop("jobs");
    unlink(APP_CHANGED);
    store(APP_OPEN, p.id);
    int result = package_session(&g, &s);
    sd_bus_flush_close_unref(s.bus);
    int stopped = interrupted(&g, 0);
    start_saves(true);
    unlink(APP_OPEN);
    if (p.window)
        unlink(OSD);
    kiosk_stop(&g);
    /* It may have left Wi-Fi on. This ends once nobody holds it, and the menu
     * does not wait for that. */
    if (present(BIRD_RUN "/network-request") && !access(APP_PHONE, X_OK))
        spawn((char *const[]){ APP_PHONE, "off", NULL });
    hook_waiting(p.id);
    clock_gettime(CLOCK_BOOTTIME, &t);
    printf("Bird app result=%d uptime=%lld.%02ld\n", stopped ? stopped : result, (long long)t.tv_sec,
           t.tv_nsec / 10000000);
    fflush(stdout);
    if (old >= 0) {
        dup2(old, 1);
        dup2(old, 2);
    }
    /* The exit chord, a shutdown and standby's own end are no crash. A program
     * that ignored the chord for four seconds ends with 137. */
    if (stopped)
        result = stopped;
    else if (result && result != 129 && result != 130 && result != 137 && result != 143)
        package_say(&p, "%s STOPPED WORKING", "IT ENDED BY ITSELF. WHAT YOU\nSAVED IN IT IS STILL THERE.");
    while (unlink(g.lease) && errno != ENOENT)
        usleep(250000);
    return result == PACKAGE_IS_MENU ? 1 : result;
}

/* bird-scope app REQUEST: one line, the address of a menu row. */
static int run_app(const char *request)
{
    char text[64];
    ssize_t n = load(request, text, sizeof(text));
    unlink(request);
    if (n < 2 || text[n - 1] != '\n')
        return 2;
    text[n - 1] = 0;
    char *word = strchr(text, '/');
    if (word)
        *word++ = 0;
    if (!app_id_ok(text) || (word && !app_word(word, strlen(word))))
        return 2;
    return run_package(text, word ? word : "", NULL);
}

static bool package_sound(const struct package *p)
{
    return p->sound;
}

/* Finish for an owner that died. The supervisor calls this before it lets
 * the menu back, and its unit does when it stops. */
static int recover(void)
{
    DIR *dir = opendir(BIRD_RUN);
    struct dirent *e;
    bool died = false;
    while (dir && (e = readdir(dir))) {
        char path[320], text[256], boot[9], state, prefix[64], id[33];
        unsigned long long start, current;
        int pid, used = 0;
        struct scope s = {0};
        struct lease l = {0};
        if (strncmp(e->d_name, "content-runner-", 15))
            continue;
        snprintf(path, sizeof(path), BIRD_RUN "/%s", e->d_name);
        ssize_t n = load(path, text, sizeof(text));
        if (n <= 0 || sscanf(text, "version=3 session_token=%8[0-9a-f]-%d-%llu%*1[\n]%n",
                             boot, &pid, &start, &used) != 3 || used != n)
            continue;
        if (start_ticks(pid, &state, &current) && current == start && state != 'Z')
            continue;
        int lock = session_lock();
        if (lock < 0)
            return UNKNOWN;
        snprintf(prefix, sizeof(prefix), "bird-content-%s-%d-", boot, pid);
        if (closes_behind(prefix)) { /* neither its group nor its display is free */
            session_unlock(lock);
            unlink(path);
            continue;
        }
        bool running = foreground(&s, &l) && !strncmp(l.unit, prefix, strlen(prefix));
        session_unlock(lock);
        free(s.path);
        if (running) {
            snprintf(id, sizeof(id), "%s", l.invocation);
            stop_scope(l.unit, id);
            drop_claim(id);
            forget(l.unit);
        } else {
            /* The owner may have died between asking for the scope and
             * recording it. If the gated child exits as it is attached,
             * the group is never populated, the manager gets no empty
             * event and the unit stays active. No game can be in it. */
            char unit[80];
            if (native) {
                /* Kill and collect every directory of that dead owner. */
                DIR *slice = opendir(CGROUP_SLICE);
                struct dirent *g;
                while (slice && (g = readdir(slice))) {
                    struct scope dead = { .name = g->d_name };
                    char path[160];
                    if (strncmp(g->d_name, prefix, strlen(prefix)) || !scope_name(g->d_name) ||
                        !native_path(g->d_name, NULL, path, sizeof(path)))
                        continue;
                    struct stat st;
                    bool seen = !stat(path, &st), gone;
                    native_signal(&dead, SIGKILL);
                    for (int t = 0; !(gone = !rmdir(path)) && errno == EBUSY && t < 200; t++)
                        usleep(10000);
                    snprintf(id, sizeof(id), "%016llx%016llx", (unsigned long long)st.st_ino,
                             (unsigned long long)st.st_ino);
                    if (seen && gone)
                        drop_claim(id);
                }
                if (slice)
                    closedir(slice);
            } else {
                char *const args[] = { "/usr/bin/systemctl", "--no-block", "--quiet", "stop", unit, NULL };
                snprintf(unit, sizeof(unit), "%s*.scope", prefix);
                pid_t child = spawn(args);
                if (child > 0)
                    waitpid(child, NULL, 0);
            }
        }
        unlink(OSD);
        /* The kernel has already killed a dead owner's compositor. Wait until
         * it has let go of the panel. */
        if ((lock = open(KIOSK_LOCK, O_RDWR | O_CLOEXEC)) >= 0) {
            if (!flock(lock, LOCK_EX)) {
                unlink(KIOSK_READY);
                unlink(DISPLAY_SOCKET);
            }
            close(lock);
        }
        bird_perf_end();
        hang_guard = open(HANG_GUARD, O_WRONLY | O_CLOEXEC);
        hang_guard_off();
        unlink(APP_OPEN);
        unlink(path);
        died = true;
        printf("Bird content owner recovered pid=%d scope=%s\n", pid, running ? l.unit : "none");
    }
    if (dir)
        closedir(dir);
    start_saves(died);
    return ACTIVE;
}
