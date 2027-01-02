// SPDX-License-Identifier: GPL-3.0-or-later
/* birdOS's own small game player for the light systems (README.md). It runs the same
 * cores as RetroArch, keeps the same saves, and is started the same way:
 *
 *   bird-play --bird-session PLATFORM CORE GAME SAVES STATES
 *
 * Off: bird-scope starts it only while Bird/dev/small-player is on the card. Whatever it
 * can't do as RetroArch would, it leaves to RetroArch before anything was opened or
 * written: it becomes RetroArch, with the same arguments.
 *
 *   bird-play --fit PLATFORM CORE GAME SAVES STATES     only says whether, and why not
 */
#include <arpa/inet.h>
#include <linux/netlink.h>
#include <signal.h>
#include <sys/socket.h>
#include <time.h>
#define MENU_HOST
#include "bird-game-menu.h"

static volatile sig_atomic_t ended;
static bool play_talks;
#include "play-saves.h"
#include "play-fit.h"
#include "play-pad.h"
#include "play-screen.h"
#include "play-sound.h"

#define PLAY_LOCK PLAY_STATE "lock"
#ifndef PLAY_WORD
#define PLAY_WORD PLAY_ROOT "/storage/bird-data/Bird/dev/small-player"
#endif
#ifndef PLAY_OTHER
#define PLAY_OTHER "/usr/bin/retroarch"
#endif

static struct {
    char **args;
    bool hidden;                /* pictures nobody should see: before the resumed state */
    bool drew;                  /* this turn had a picture */
    bool asked;                 /* the core looked at the buttons this turn */
    bool sound;                 /* this turn is heard */
    bool leave;                 /* to RetroArch, with everything */
    int menu;                   /* 1 the game's, 2 the guide */
    int socket;
    int news;                   /* what the kernel says about things that come and go */
    int64_t look_at;            /* something came: look then */
    int64_t quit_until;
    unsigned turns;
} play = { .socket = -1, .news = -1 };

static void on_signal(int signal) { (void)signal; ended = 1; }

static double uptime(void) { return now_ns(CLOCK_BOOTTIME) / 1e9; }

/* ---- RetroArch instead ---- */

/* It may start before the sound service, as we do. RetroArch may not: bird-scope let
 * this program go first and RetroArch needs the service within its own first second. */
static void sound_service(void)
{
#ifndef PLAY_GUEST
    /* The same socket bird-init waits for. The native and Pulse sockets live
     * in different directories, and the Pulse server comes up last. */
    for (int i = 0; i < 150 && !ended && access("/var/run/0-runtime-dir/pulse/native", F_OK); i++)
        usleep(20000);
#endif
}

static int other(void)
{
    char *args[] = { (char *)PLAY_OTHER, play.args[1], play.args[2], play.args[3], play.args[4], play.args[5], play.args[6], NULL };
    if (*bird_pending)
        rmdir(bird_pending);    /* ours, and still empty. RetroArch makes its own */
    sound_service();
    fflush(NULL);
    /* A request to end that came meanwhile, or comes until RetroArch listens, ends it. */
    signal(SIGTERM, SIG_DFL);
    signal(SIGINT, SIG_DFL);
    signal(SIGHUP, SIG_DFL);
    if (ended)
        return 0;
    execv(PLAY_OTHER, args);
    perror(PLAY_OTHER);
    return 1;
}

/* Only while opening the core. The save claim is still empty and there
 * is no game to save. Start with a fresh process image before waiting for
 * sound or using stdio. A fault may have interrupted a library lock. */
static void on_failure(int number)
{
    char **a = play.args;
    char *args[] = { a[0], "--bird-fallback", a[2], a[3], a[4], a[5], a[6], NULL };
    sigset_t none;
    if (*bird_pending && rmdir(bird_pending))
        _exit(74);
    sigemptyset(&none);
    sigprocmask(SIG_SETMASK, &none, NULL);
    if (!ended)
        execv("/proc/self/exe", args);
    _exit(128 + number);
}

static void catch_start_faults(bool enable)
{
    static const int failures[] = { SIGSEGV, SIGBUS, SIGILL, SIGTRAP, SIGFPE, SIGABRT };
    struct sigaction action = { .sa_handler = enable ? on_failure : SIG_DFL, .sa_flags = SA_RESETHAND };
    for (unsigned i = 0; i < sizeof(failures) / sizeof(*failures); i++) {
        struct sigaction current;
        /* Leave a handler installed by the core alone, including one it
         * installed during retro_init. */
        if (!sigaction(failures[i], NULL, &current) &&
            current.sa_handler == (enable ? SIG_DFL : on_failure))
            sigaction(failures[i], &action, NULL);
    }
}

/* ---- What the core calls ---- */

static void video(const void *data, unsigned w, unsigned h, size_t pitch)
{
    if (data && data != (const void *)-1) {
        play_frame = (struct screenshot_task_state){ data, w, h, core.format, pitch };
        play.drew = true;
    } else
        data = NULL;
    if (play.hidden || (core.fast && screen.queued >= 0))
        return;
#ifndef PLAY_TEST
    screen_show(data, w, h, pitch, core.format);
#endif
}

static void audio(int16_t left, int16_t right)
{
    if (play.sound)
        sound_single(left, right);
}

static size_t audio_batch(const int16_t *data, size_t frames)
{
    return play.sound ? sound_batch(data, frames) : frames;
}

static void poll_pad(void)
{
    play.asked = true;
    pad_poll();
}

/* ---- Commands of the rest of birdOS (bird-fixed-controls.c, ring.c) ---- */

static void commands_open(void)
{
    struct sockaddr_in at = { .sin_family = AF_INET, .sin_port = htons(55355), .sin_addr.s_addr = htonl(INADDR_LOOPBACK) };
    play.socket = socket(AF_INET, SOCK_DGRAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
    if (play.socket >= 0 && bind(play.socket, (struct sockaddr *)&at, sizeof(at)))
        perror("bird-play: commands");
}

static void commands(void)
{
    char text[512];
    ssize_t n;
    while (play.socket >= 0 && (n = recv(play.socket, text, sizeof(text) - 1, 0)) > 0) {
        text[n] = 0;
        text[strcspn(text, "\r\n")] = 0;
        if (!strncmp(text, "SHOW_MSG ", 9))
            play_say(text + 9, 3000);
        else if (!strcmp(text, "BIRD_MENU game"))
            play.menu = 1;
        else if (!strcmp(text, "BIRD_MENU guide"))
            play.menu = 2;
        else if (!strncmp(text, "BIRD_ZOOM ", 10))
            bird_zoom_word(&screen.zoom, text + 10);
        else if (!strcmp(text, "BIRD_SOUND_AWAY"))
            sound_away();
        else if (!strcmp(text, "SAVE_STATE"))
            slot_save(play_settings.ints.state_slot);
        else if (!strcmp(text, "LOAD_STATE"))
            slot_load();
    }
}

/* ---- The in-game menu (docs/GAME_MENU.md): the same rows as bird-menu.h ---- */

static bool locked(void) { return !access(PLAY_LOCK, F_OK); }

static bool card_takes_it(void)
{
    if (saves_fit())
        return true;
    play_say("The card took no save. It may be full. The game goes on without that.", 5000);
    return false;
}

/* All of RetroArch's settings are RetroArch's: it goes on from this very moment. */
static void leave(void)
{
    if (locked())
        return;
    if (!fit.resume || !saves_supported() || bird_blocked)
        play_say("Turn on automatic saving to open all settings from here.", 4000);
    else if (bird_resume != BIRD_RESUME_IDLE)       /* saves_close() would leave this moment out */
        play_say("The last automatic save must stay as it is. All settings can't be opened now.", 4000);
    else if (card_takes_it()) {
        setenv("BIRD_ALL_SETTINGS", "1", 1);        /* bird-menu.h opens them */
        play.leave = true;
    }
}

/* The same for something only RetroArch does, without its menu. */
static void go_on_there(const char *otherwise)
{
    if (fit.resume && saves_supported() && !bird_blocked && bird_resume == BIRD_RESUME_IDLE)
        play.leave = card_takes_it();
    else
        play_say(otherwise, 4000);
}

/* ---- A pad, a headset or a TV that comes during a game ---- */

static void news_open(void)
{
    struct sockaddr_nl at = { .nl_family = AF_NETLINK, .nl_groups = 1 };    /* the kernel itself, not udev */
    play.news = socket(AF_NETLINK, SOCK_DGRAM | SOCK_CLOEXEC | SOCK_NONBLOCK, NETLINK_KOBJECT_UEVENT);
    if (play.news >= 0 && bind(play.news, (struct sockaddr *)&at, sizeof(at)))
        perror("bird-play: news of the kernel");
}

/* One message, "add@/devices/..." and then lines that end in 0. */
static bool news_matters(const char *text, size_t length)
{
    if (!memcmp(text, "remove@", length < 7 ? length : 7))
        return false;
    for (size_t i = 0; i < length; i += strnlen(text + i, length - i) + 1)
        if (length - i > 10 && !memcmp(text + i, "SUBSYSTEM=", 10) &&
            one_of(text + i + 10, "input|bluetooth|sound|drm"))
            return true;
    return false;
}

/* Once a picture: one call that finds nothing. What came gets half a second to be whole. */
static void news(void)
{
    char text[4096];
    ssize_t n;
    while (play.news >= 0 && (n = recv(play.news, text, sizeof(text) - 1, 0)) > 0) {
        text[n] = 0;
        if (news_matters(text, (size_t)n))
            play.look_at = now_ns(CLOCK_MONOTONIC) + 500000000LL;
    }
    if (!play.look_at || now_ns(CLOCK_MONOTONIC) < play.look_at)
        return;
    play.look_at = 0;
    fit.why = NULL;
    if (!fit_devices()) {
        fprintf(stderr, "bird-play: RetroArch goes on: %s\n", fit.why);
        go_on_there("Start the game again to use what was connected.");
    }
}

static int menu_save, menu_save_place;     /* which of the in-game saves, the newest first */

static void menu_rows(const struct menu_host *m)
{
    if (saves_supported()) {
        char path[PATH_MAX_LENGTH], slot[16], note[64], old[64];
        struct stat st;
        const int number = play_settings.ints.state_slot;
        const bool fresh = play_settings.bools.savestate_auto_index;
        state_path(path, sizeof(path), number);
        const bool exists = !stat(path, &st) && st.st_size;
        if (number < 0)
            strcpy(slot, "AUTO");
        else
            snprintf(slot, sizeof(slot), "%d", number);
        if (exists) {
            menu_age(note, sizeof(note), "SAVED", st.st_mtime);
            menu_replaces(old, sizeof(old), st.st_mtime);
        }
        if (left_path(path, sizeof(path))) {
            char left[64] = "WHERE YOU LEFT THIS GAME";
            if (!stat(path, &st))
                menu_age(left, sizeof(left), "WHERE YOU WERE", st.st_mtime);
            menu_row(m, "left", "LAST POSITION", "", "k", left);
        }
        menu_row(m, "save", "SAVE STATE", fresh ? "NEW" : slot, fresh ? "k" : "k<",
                 fresh ? "OLDER SAVES ARE KEPT" : exists ? old : "THIS SLOT IS EMPTY");
        menu_row(m, "load", "LOAD STATE", slot, exists ? "k<" : "k<x", exists ? note : "THIS SLOT IS EMPTY");
        strcpy(note, "BACK TO WHERE YOU WERE BEFORE LOADING");
        const bool before = !undo_load.data && unload_path(path, sizeof(path)) && !stat(path, &st);
        if (before)
            menu_age(note, sizeof(note), "BACK TO WHERE YOU WERE", st.st_mtime);
        if (undo_load.data || before)
            menu_row(m, "unload", "UNDO LOAD", "", before ? "k!" : "k", note);
        if (undo_save.fd >= 0)
            menu_row(m, "unsave", "UNDO SAVE", "", "k", "RESTORES THE PREVIOUS SAVE STATE");
    }
    struct bird_game_save saves[BIRD_GAME_SAVES];
    const int count = access(BIRD_KEPT_ROW, F_OK) ? 0 : bird_game_saves(saves);
    if (count) {
        char place[32], note[64];
        menu_save = (menu_save % count + count) % count;
        menu_save_place = saves[menu_save].place;
        snprintf(place, sizeof(place), kit_word("%d OF %d"), menu_save + 1, count);
        menu_age(note, sizeof(note), "SAVED", saves[menu_save].written);
        menu_row(m, "games", "IN-GAME SAVES", place, count > 1 ? "<!" : "!", note);
    }
    menu_row(m, "fast", "FAST FORWARD", core.fast ? "ON" : "OFF", "k", "GAME SHORTCUT: MENU + R2");
    menu_row(m, "stats", "SHOW STATS", bird_stats_names[bird_stats_level(play.args[4])], "<",
             "FPS AND SYSTEM INFO ON SCREEN");
    menu_row(m, "zoom", "ZOOM", bird_zoom_name(&screen.zoom), "<", MENU_ZOOM_NOTE);
    menu_row(m, "reset", "RESTART GAME", "", "!", "UNSAVED PROGRESS WILL BE LOST");
    menu_row(m, "settings", "ALL SETTINGS", "", "", "PICTURE, BUTTONS, CHEATS, DISCS, THIS SYSTEM'S OPTIONS");
    menu_send(m, "go");
}

/* Places 0 to 9 go round. With automatic numbers one walks along all. */
static void menu_turn(int by)
{
    const bool more = play_settings.bools.savestate_auto_index || play_settings.ints.state_slot > 9;
    int slot = play_settings.ints.state_slot + by;
    if (slot < 0)
        slot = more ? 0 : 9;
    else if (slot > (more ? 999 : 9))
        slot = more ? 999 : 0;
    play_settings.ints.state_slot = slot;
}

/* Left and right on a row. bird_menu_turn() of bird-menu.h. */
static void menu_change(const char *id, int by)
{
    if (!strcmp(id, "stats"))
        bird_stats_set(play.args[4], (bird_stats_level(play.args[4]) + by + BIRD_STATS_LEVELS) % BIRD_STATS_LEVELS, true);
    else if (!strcmp(id, "zoom"))
        bird_zoom_word(&screen.zoom, by < 0 ? "back" : "next");
    else if (!strcmp(id, "save") || !strcmp(id, "load"))
        menu_turn(by);
    else if (!strcmp(id, "games"))
        menu_save -= by;
}

static void restart(void)
{
    core.reset();
    play_say("Reset", 2000);
}

static void fast_forward(void)
{
    core.fast = !core.fast;
    play_say(core.fast ? "Fast forward" : "Normal speed", 1000);
    bird_pace_idle(&screen.pace);
}

static void menu_pick(const char *id)
{
    if (!strcmp(id, "save"))
        slot_save(play_settings.ints.state_slot);
    else if (!strcmp(id, "load"))
        slot_load();
    else if (!strcmp(id, "unload"))
        slot_undo_load();
    else if (!strcmp(id, "left"))
        left_load();
    else if (!strcmp(id, "games")) {
        game_save_load(menu_save_place);
        menu_save = 0;
    } else if (!strcmp(id, "unsave"))
        slot_undo_save();
    else if (!strcmp(id, "fast"))
        fast_forward();
    else if (!strcmp(id, "reset"))
        restart();
    else if (!strcmp(id, "settings"))
        leave();
}

/* Commands still arrive while a game is paused. In particular an alarm
 * or standby can need the sound chip while the guide is open. */
static bool menu_input(int fd)
{
    struct pollfd p[] = { { fd, POLLIN, 0 }, { play.socket, POLLIN, 0 } };
    if (poll(p, 2, 500) <= 0)
        return false;
    if (p[1].revents & POLLIN)
        commands();
    return p[0].revents != 0;
}

static bool menu_run(bool guide)
{
    struct menu_host m;
    char text[MENU_MESSAGE], picked[16] = "", *id;
    int file = panel_open();
    bool quit = false, seen = false;
    if (file < 0)
        return false;
    bool ok = menu_start(&m, file);
    close(file);
    if (!ok) {
        panel_close();
        return false;
    }
    slot_finish(true);          /* its time belongs in the rows */
    pad_still();
    sound_pause(true);
    if ((size_t)snprintf(text, sizeof(text), "game\t%s", play_content) < sizeof(text))
        menu_send(&m, text);
    if (guide)
        menu_send(&m, "guide");
    menu_rows(&m);
    struct battery_pause pause = { .due = now_ns(CLOCK_MONOTONIC) + BATTERY_PAUSE * 1000000000LL };
    while (!ended) {
        int part[4];
        battery_menu(&pause, now_ns(CLOCK_MONOTONIC));
        /* The limit is for a signal that comes just before the wait. */
        if (!menu_input(m.socket))
            continue;
        if (!menu_hear(&m, text, sizeof(text), &id))
            break;
        if (!strcmp(text, "show")) {
            if (!seen)
                menu_hold(true);
            if (!menu_part(id, part) || !panel_show(part[0], part[1], part[2], part[3]))
                break;
            seen = true;
        } else if (!strcmp(text, "left") || !strcmp(text, "right")) {
            menu_change(id, *text == 'l' ? -1 : 1);
            menu_rows(&m);
        } else if (!strcmp(text, "pick")) {
            snprintf(picked, sizeof(picked), "%s", id);
            break;
        } else if (!strcmp(text, "quit")) {
            quit = true;
        }
    }
    menu_end(&m);
    menu_hold(false);
    /* As in bird-menu.h: Quit's own request to end is on its way, and a game that ends isn't seen or
     * heard again. The kernel takes the menu away with the display's file, when the launcher's picture is back. */
    for (int i = 0; quit && i < 100 && !ended; i++)
        poll(NULL, 0, 5);
    if (!ended) {
        panel_close();
        sound_pause(false);
    }
    pad_poll();
    pad.pressed = 0;
    bird_pace_idle(&screen.pace);
    screen.sequence = 0;        /* nothing was late meanwhile */
    if (*picked)
        menu_pick(picked);
    /* The display counts what RetroArch does, and the next start of this game goes there too. */
    if (!ended && !play.leave && bird_stats_level(play.args[4]))
        go_on_there("The performance display comes with the next start of this game.");
    return seen;
}

/* ---- The hold button's actions, RetroArch's usual ones ---- */

static void hotkeys(void)
{
    unsigned pressed = pad.pressed;
    pad.pressed = 0;
    if (!pressed || !pad.menu)
        return;
    if (pressed & BIT(R))
        slot_save(play_settings.ints.state_slot);
    if (pressed & BIT(L))
        slot_load();
    if (pressed & BIT(R2))
        fast_forward();
    /* Y is the game's guide, and comes as a command. X is the D-pad's mode
     * (docs/DPAD_STICK.md), the controls' own. */
    if (pressed & BIT(START)) {
        if (now_ns(CLOCK_MONOTONIC) < play.quit_until)
            ended = 1;
        play.quit_until = now_ns(CLOCK_MONOTONIC) + 2000000000LL;
        play_say("Press again to quit...", 2000);
    }
}

/* ---- A game ---- */

static void rates(void)
{
    const double want = core.av.timing.fps, given = core.av.timing.sample_rate;
    screen_rate(want);
    /* As RetroArch: up to 5% the game follows the display and sound follows the game. */
    const double off = want > 0 && screen.hz > 0 ? screen.hz / want : 1;
    sound_rate(given * (fabs(off - 1) <= 0.05 ? off : 1));
}

/* A game slower than the display, before sound is there to hold it back. */
static void slow_down(void)
{
    static int64_t next;
    const int64_t now = now_ns(CLOCK_MONOTONIC), turn = core.av.timing.fps > 0 ? (int64_t)(1e9 / core.av.timing.fps) : 0;
    if (!turn || core.fast || core.av.timing.fps > screen.hz * 0.95 || (atomic_load(&sound.fd) >= 0 && !sound.paused)) {
        next = 0;
        return;
    }
    next = next && next > now - turn ? next + turn : now + turn;
    struct timespec t = { next / 1000000000LL, next % 1000000000LL };
    clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &t, NULL);
}

static void turn(void)
{
    play.drew = play.asked = false;
    core.run();
    /* Some cores look only when the game does. The hold button works all the same. */
    if (!play.asked)
        pad_poll();
    sound_flush();
}

/* The first pictures go nowhere: a resumed game must not flash its title, and a state
 * needs a core that has run. The state's file is read meanwhile. */
static void warm_up(void)
{
    enum { FIRST = 2 };         /* bird-resume.h: RetroArch applies it at the same place */
    if (fit.resume)
        resume_begin();
    if (bird_resume != BIRD_RESUME_READING)
        return;
    play.hidden = true;
    for (int i = 0; i < FIRST && !ended; i++)
        turn();
    resume_join();
    if (bird_resume_waiting())
        bird_resume_apply();
    core.options_changed = true;        /* a state can bring old options back */
    play.hidden = false;
}

static void loop(void)
{
#ifndef PLAY_TEST
    screen_turn(fit.late && !core.fast);
#endif
    commands();
    news();
    hotkeys();
    if (play.menu) {
        const bool guide = play.menu == 2;
        play.menu = 0;
        core.fast = false;
        if (!menu_run(guide) && !ended)
            leave();
    }
    if (ended || play.leave)
        return;
    slow_down();
    turn();
    if (core.shape_changed) {
        core.shape_changed = false;
        rates();
    }
    slot_finish(false);
    battery_step();
    sound_step();
    /* Behind the first pictures: which place the next state gets. */
    if (++play.turns == 30)
        slots_find();
}

/* The first line that says something to a person who reads the log. */
static void report(void)
{
    fprintf(stderr, "bird-play: first picture %.3f, first sound %.3f, pictures %llu, late %llu, sound breaks %llu, "
            "display %.3f Hz, game %.3f\n", screen.first_ns / 1e9, sound.first_ns / 1e9,
            (unsigned long long)screen.shown, (unsigned long long)screen.late, (unsigned long long)sound.breaks,
            screen.hz, core.av.timing.fps);
}

#ifdef PLAY_TEST
static void test_play(void);
#endif

int main(int argc, char **argv)
{
    static char game_folder[1024], stem[1024], path[4300];
    const bool ask = argc == 7 && !strcmp(argv[1], "--fit");
    struct sigaction action = { .sa_handler = on_signal };
    const char *dir = getenv("BIRD_PROVIDER_DIR"), *slash;
    char *word;
    int64_t size;
    play.args = argv;
    if (argc == 7 && !strcmp(argv[1], "--bird-fallback")) {
        fprintf(stderr, "bird-play: the emulator failed at the game's start, RetroArch plays this\n");
        argv[1] = (char *)"--bird-session";
        return other();
    }
    /* In a trial this program lies over RetroArch, whose other jobs stay its own. */
    if (argc != 7 || (!ask && strcmp(argv[1], "--bird-session"))) {
        execv(PLAY_OTHER, argv);
        return 2;
    }
    sigaction(SIGTERM, &action, NULL);
    sigaction(SIGINT, &action, NULL);
    sigaction(SIGHUP, &action, NULL);
    signal(SIGPIPE, SIG_IGN);
    const double started = uptime();
    if ((word = (char *)read_file(PLAY_WORD, &size))) {
        fit.late = strstr(word, "late") != NULL;
        play_talks = strstr(word, "log") != NULL;
        free(word);
    }

    /* 1. Is this ours? */
    if (!fit_settings(argv) || !fit_devices())
        goto unfit;
    core.saves = argv[5];
    core.language = fit_language();
    snprintf(path, sizeof(path), "%s/%s_libretro.so", dir && *dir ? dir : "/usr/lib/libretro", argv[3]);
    /* A library constructor or the core's first two queries can fail before
     * retro_init. A --fit probe must never start another program. */
    if (!ask)
        catch_start_faults(true);
    bool opened = core_open(path);
    if (!ask)
        catch_start_faults(false);
    if (!opened) {
        nothing("the core");
        goto unfit;
    }
    slash = strrchr(argv[4], '/');
    if (!slash || (size_t)snprintf(stem, sizeof(stem), "%s", slash + 1) >= sizeof(stem) ||
        (size_t)snprintf(game_folder, sizeof(game_folder), "%.*s", (int)(slash - argv[4]), argv[4]) >= sizeof(game_folder)) {
        nothing("the game's name");
        goto unfit;
    }
    if (strrchr(stem, '.') && strrchr(stem, '.') > stem)
        *strrchr(stem, '.') = 0;
    const char *folder = strrchr(game_folder, '/') ? strrchr(game_folder, '/') + 1 : game_folder;
    if (!fit_files(folder, stem))
        goto unfit;
    if (ask) {
        puts("bird-play plays this");
        return 0;
    }
#ifndef PLAY_TEST
    /* GBA's slow frames need a picture ahead at times. The others fit in one refresh. */
    if (!screen_open(!strcmp(argv[3], "mgba") ? 3 : 2)) {
        nothing("this display");
        goto unfit;
    }
    screen.ratio = fit.ratio;
    if (!pad_open()) {
        nothing("the buttons");
        goto unfit;
    }
#endif
    pad.stick = fit.stick;

    /* 2. The game. Up to here nothing was written, and up to its refusal nothing is. */
    if (!bird_save_start())
        return 1;
    options_find(fit.config, folder, stem);
    catch_start_faults(true);
    core.set_environment(environment);
    core.set_video_refresh(video);
    core.set_audio_sample(audio);
    core.set_audio_sample_batch(audio_batch);
    core.set_input_poll(poll_pad);
    core.set_input_state(pad_input);
    core.init();
    if (!core_load(argv[4])) {
        nothing("this game");
        core.deinit();
        dlclose(core.lib);
        goto unfit;
    }
    core.get_system_av_info(&core.av);
    core.set_controller_port_device(0, RETRO_DEVICE_JOYPAD);
    catch_start_faults(false);
    core.shape_changed = false;
    play_settings.bools.savestate_auto_index = fit.keep;
    play_settings.uints.savestate_max_keep = (unsigned)fit.most_kept;
    if (!saves_open(argv[4], argv[5], argv[6]))
        return bird_save_finish() ? 1 : 74;
    /* The game is ours. Let the service release the codec while we
     * read the cartridge save and set up the command sockets. */
    sound_start();
    rates();
    battery_load();
    commands_open();
    news_open();
    warm_up();
    /* The cartridge as the state left it, or as the card has it. */
    bird_autosave_resume();
    play.sound = true;

    /* 3. Play. */
#ifdef PLAY_TEST
    test_play();
#else
    while (!ended && !play.leave && !core.closed)
        loop();
#endif

    /* 4. The end, or RetroArch from here on. */
    bird_save_closing();    /* first: from here on bird-scope gives it more than four seconds */
    pad_still();
    if (play.leave)
        unsetenv("BIRD_SAVE_WRITER");   /* to the card, now: it is read again in a moment */
    sound_end();
    if (play.socket >= 0)
        close(play.socket);
    if (play.news >= 0)
        close(play.news);
    bool saved = saves_close(fit.resume);
    screen_close();
    fprintf(stderr, "bird-play: started %.3f, left %.3f\n", started, uptime());
    report();
    if (!saved)
        return 74;
    if (play.leave && !ended) {
        setenv("BIRD_SAVE_WRITER", "1", 1);
        *bird_pending = 0;
        return other();
    }
    return 0;
unfit:
    if (ask) {
        printf("RetroArch plays this: %s\n", fit.why);
        return 3;
    }
    fprintf(stderr, "bird-play: RetroArch plays this: %s\n", fit.why);
    return other();
}
#ifdef PLAY_TEST
#include "play-test.h"
#endif
