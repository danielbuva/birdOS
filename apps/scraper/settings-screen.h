/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The settings page, and the page of sources behind it. docs/SCRAPER.md#settings
 * Nothing else runs while it is open; the app starts over when it is left. */

enum { ROW_SOURCES, ROW_BOXART, ROW_SHOTS, ROW_ABOUT, ROW_REGION, ROW_REPLACE, ROW_SYSTEM, ROW_AUTO, ROWS };

/* What was looked up is to be looked up again. */
static void forget(void)
{
    unlink(home_file("seen"));
    unlink(home_file("asked"));
}

static const char *setting_label(void *data, int row)
{
    static const char *const labels[ROWS] = { "SOURCES", "BOX ART", "SCREENSHOTS", "DESCRIPTIONS", "REGION",
                                             "REPLACE OLD ART", "SYSTEMS", "GET ART AUTOMATICALLY" };
    (void)data;
    return labels[row];
}

static const char *on_off(bool on) { return on ? "ON" : "OFF"; }

static const char *setting_value(void *data, int row)
{
    static char text[64];
    int n = 0;
    (void)data;
    switch (row) {
    case ROW_SOURCES:
        for (int s = 0; s < SOURCES; s++)
            n += usable(s);
        snprintf(text, sizeof(text), "%d %s >", n, kit_word("ON"));
        return text;
    case ROW_BOXART: return on_off(chosen.boxart);
    case ROW_SHOTS: return on_off(shots_wanted());
    case ROW_ABOUT: return on_off(chosen.about);
    case ROW_REGION: return chosen.region == 1 ? "EUROPE" : chosen.region == 2 ? "JAPAN" : "USA";
    case ROW_REPLACE: return chosen.replace ? "YES" : "NO";
    case ROW_SYSTEM: return *chosen.system ? chosen.system : "ALL";
    default: return on_off(setting() != OFF);
    }
}

/* ---- signing in ---- */

/* The two values from a form on the phone. False: none came. */
static bool from_phone(int s, char value[2][200])
{
    const char *form = env("BIRD_SCRAPER_FORM", "/run/bird/scraper-form");
    const char *const argv[] = { env("BIRD_PHONE", "bird-phone"), "form", form, NULL };
    char line[600], host[48] = "", code[16] = "", kind[8] = "";
    size_t size = 0;
    bool answers = false, draw = true;
    int in = -1, out = -1, status = 0, fields = 0;
    pid_t pid;
    FILE *file = fopen(form, "we");
    if (!file)
        return false;
    fprintf(file, "title\t%s\nnote\t%s\n", sources[s].label,
            s == S_IGDB ? "Create a Client ID and a Client Secret at dev.twitch.tv" : "Your key is in your SteamGridDB preferences");
    if (s == S_IGDB)
        fprintf(file, "text\ta\tClient ID\t\nsecret\tb\tClient Secret\n");
    else
        fprintf(file, "secret\ta\tAPI key\n");
    if (fclose(file) || (pid = online_spawn(argv, &in, &out)) < 0)
        return unlink(form), false;
    for (;;) {
        char c;
        ssize_t n;
        while ((n = read(out, &c, 1)) == 1) {
            if (c != '\n') {
                if (size < sizeof(line) - 1)
                    line[size++] = c;
                continue;
            }
            line[size] = 0, size = 0;
            if (answers && line[0] && line[1] == '\t' && (line[0] == 'a' || line[0] == 'b'))
                snprintf(value[line[0] - 'a'], 200, "%.199s", line + 2), fields++;
            else if (!strcmp(line, "answers"))
                answers = true;
            else if (sscanf(line, "page %47s %15s %7s", host, code, kind) == 3)
                draw = true;
        }
        if (!n)
            break;
        if (draw) {
            if (!*code) {
                kit_page(sources[s].label);
                kit_text(50, 200, 3, KIT_TEXT, "Connecting to Wi-Fi...");
            } else
                online_draw(sources[s].label, host, code, !strcmp(kind, "open"), "Scan this with your phone.");
            kit_help("B BACK");
            draw = false;
        }
        struct kit_event e = kit_wait(150);
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            break;
    }
    explicit_bzero(line, sizeof(line));
    close(in), close(out);              /* this is how it is told to stop */
    while (waitpid(pid, &status, 0) < 0 && errno == EINTR) {}
    unlink(form);
    if (!fields && WIFEXITED(status) && WEXITSTATUS(status))
        online_trouble(sources[s].label, WEXITSTATUS(status));
    return fields > 0;
}

static void account_kept(int s, const char *first, const char *second)
{
    if (account_save(s, first, second))
        set_refused(s, false), forget();
    else
        kit_message("NOT SAVED", "COULDN'T WRITE TO THE CARD.");
}

static void sign_in(int s)
{
    const char *ways[] = { "USE YOUR PHONE", "TYPE IT HERE", "SIGN OUT" };
    char value[2][200] = { "", "" };
    int way = kit_choose(sources[s].label, ways, signed_in(s) ? 3 : 2);
    bool got = false;
    if (way == 2)
        account_kept(s, NULL, NULL);
    else if (way == 0)
        got = from_phone(s, value);
    else if (way == 1)
        got = s == S_IGDB ? kit_ask("CLIENT ID", "From dev.twitch.tv, under your application", value[0], 200, 0) &&
                            kit_ask("CLIENT SECRET", "From the same page", value[1], 200, KIT_SECRET)
                          : kit_ask("API KEY", "From your SteamGridDB preferences", value[0], 200, KIT_SECRET);
    if (got && *value[0] && (s != S_IGDB || *value[1])) {
        account_kept(s, value[0], value[1]);
    }
    explicit_bzero(value, sizeof(value));
}

/* ---- the sources, in the order they are asked ---- */

static int moving = -1;                 /* the row being carried, or none */

static const char *source_label(void *data, int row)
{
    static char text[48];
    (void)data;
    snprintf(text, sizeof(text), "%s%d  %s", row == moving ? "* " : "", row + 1, sources[chosen.order[row]].label);
    return text;
}

static const char *source_value(void *data, int row)
{
    int s = chosen.order[row];
    (void)data;
    return sources[s].not_yet ? "NOT YET" : !signed_in(s) ? "SIGN IN" : refused(s) ? "SIGN IN AGAIN"
           : on_off(chosen.on[s]);
}

static bool sources_page(void)
{
    struct kit_list l = { .count = SOURCES, .label = source_label, .value = source_value, .rows = SOURCES, .scale = 3 };
    int before[SOURCES], from = 0;
    moving = -1;
    for (bool fresh = true;;) {
        int s = chosen.order[l.selected];
        if (fresh)
            kit_page("SOURCES");
        fresh = false;
        kit_list_draw(&l);
        kit_status(sources[s].not_yet ? "This source isn't available yet." :
                   s == S_ARCADE ? "Arcade games only. By motoschifo, adb.arcadeitalia.net" : "Sources are searched from top to bottom.");
        kit_help(moving >= 0 ? "A PLACE HERE   B CANCEL" : sources[s].not_yet ? "X MOVE   B BACK"
                 : sources[s].key[0] ? "A SIGN IN   X MOVE   Y ON/OFF   B BACK" : "A MOVE   Y ON/OFF   B BACK");
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT)
            return true;
        int code = e.type == KIT_PRESS || e.type == KIT_REPEAT ? e.code : 0;
        if (moving >= 0) {
            int to = moving + (code == KIT_DOWN) - (code == KIT_UP);
            if (to != moving && to >= 0 && to < SOURCES) {
                int held = chosen.order[moving];
                chosen.order[moving] = chosen.order[to], chosen.order[to] = held;
                l.selected = moving = to;
            } else if (e.type == KIT_PRESS && (code == KIT_A || code == KIT_X)) {
                if (moving != from)
                    settings_save(), forget();
                moving = -1;
            } else if (e.type == KIT_PRESS && code == KIT_B) {
                memcpy(chosen.order, before, sizeof(before));
                l.selected = from, moving = -1;
            }
            continue;
        }
        if (e.type == KIT_PRESS && code == KIT_B)
            return false;
        if (e.type == KIT_PRESS && code == KIT_A && sources[s].key[0]) {
            sign_in(s);
            fresh = true;
        } else if (e.type == KIT_PRESS && (code == KIT_X || (code == KIT_A && !sources[s].not_yet))) {
            memcpy(before, chosen.order, sizeof(before));
            from = moving = l.selected;
        } else if (e.type == KIT_PRESS && code == KIT_Y && !sources[s].not_yet) {
            chosen.on[s] = !chosen.on[s];
            settings_save(), forget();
        } else
            kit_list_event(&l, e);
    }
}

static void pick_system(void)
{
    const char *names[65] = { "ALL" };
    for (int i = 0; i < every_count; i++)
        names[i + 1] = every[i];
    int at = kit_choose("SYSTEMS", names, every_count + 1);
    if (at >= 0) {
        snprintf(chosen.system, sizeof(chosen.system), "%s", at ? names[at] : "");
        settings_save(), forget();
    }
}

/* True when the app was asked to leave. */
static bool settings_page(void)
{
    struct kit_list l = { .count = ROWS, .label = setting_label, .value = setting_value, .y = 70, .rows = ROWS,
                          .scale = 3 };
    for (bool fresh = true;;) {
        if (fresh)
            kit_page("SCRAPER SETTINGS");
        fresh = false;
        kit_list_draw(&l);
        kit_help("A CHANGE   B BACK");
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT)
            return true;
        if (e.type == KIT_PRESS && (e.code == KIT_B || e.code == KIT_START))
            return false;
        if (e.type != KIT_PRESS || e.code != KIT_A) {
            kit_list_event(&l, e);
            continue;
        }
        switch (l.selected) {
        case ROW_SOURCES:
            if (sources_page())
                return true;
            fresh = true;
            continue;
        case ROW_SYSTEM:
            pick_system();
            fresh = true;
            continue;
        case ROW_AUTO:
            home_write("auto", setting() == OFF ? "on\n" : "off\n");
            continue;
        case ROW_SHOTS:
            home_write("shots", shots_wanted() ? "off\n" : "on\n");
            break;
        case ROW_BOXART: chosen.boxart = !chosen.boxart; break;
        case ROW_ABOUT: chosen.about = !chosen.about; break;
        case ROW_REGION: chosen.region = (chosen.region + 1) % 3; break;
        case ROW_REPLACE: chosen.replace = !chosen.replace; break;
        }
        settings_save(), forget();
    }
}
