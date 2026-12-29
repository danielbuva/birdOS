/* What a person chose for one game or one system: its emulator core, its power
 * mode and how it opens (docs/MENU.md, Emulator and power). The menu writes the
 * file, one line each: address, a tab, the core or "-", a tab, the mode or "-",
 * and where it was chosen a tab and "extras", "fastest" or "-", and another tab and "title" or "resume",
 * where the game starts (bird-kept.h reads that itself). The address is the game's path or "system:" and its folder. A launch without
 * the file costs one failed open. Part of bird-run.h. */
#define PLAY_CHOICES DATA "/Bird/state/play-choices"

/* The mode chosen for this game (bird-perf.h). */
static const char *perf_override;
/* Every extra is wanted for this game, so not our small player (small_player). */
static bool all_extras;

/* load() for a list of lines: damage costs the lines that it hit. A zero byte ends one,
 * and what has no room stays out. */
static ssize_t load_lines(const char *path, char *text, size_t size)
{
    size_t used = 0;
    ssize_t n = -1;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return -1;
    while (used + 1 < size && (n = read(fd, text + used, size - 1 - used)) > 0)
        used += n;
    close(fd);
    if (n < 0)
        return -1;
    for (char *zero = text; (zero = memchr(zero, 0, text + used - zero));)
        *zero = '\n';
    if (n)      /* more than fits: whole lines only */
        while (used && text[used - 1] != '\n')
            used--;
    text[used] = 0;
    return used;
}

/* The game's own line counts, then its system's, field by field. */
static void read_choice(const char *path, const char *folder, char *core, char *mode)
{
    static char text[65536];
    char system[96], *line, *next;
    snprintf(system, sizeof(system), "system:%s", folder);
    core[0] = mode[0] = 0;
    char system_core[32] = "", system_mode[16] = "";
    int extras = -1, system_extras = 0;
    all_extras = false;
    if (load_lines(PLAY_CHOICES, text, sizeof(text)) <= 0)
        return;
    for (line = text; *line; line = next) {
        next = line + strcspn(line, "\n");
        if (*next)
            *next++ = 0;
        char *c = strchr(line, '\t'), *m, *x;
        if (!c)
            continue;
        *c++ = 0;
        if (!(m = strchr(c, '\t')))
            continue;
        *m++ = 0;
        if ((x = strchr(m, '\t'))) {
            *x++ = 0;
            x[strcspn(x, "\t")] = 0;
        }
        bool game = !strcmp(line, path);
        if (!game && strcmp(line, system))
            continue;
        if (strcmp(c, "-") && strlen(c) < 32)
            strcpy(game ? core : system_core, c);
        if (strcmp(m, "-") && strlen(m) < 16)
            strcpy(game ? mode : system_mode, m);
        if (x && (!strcmp(x, "extras") || !strcmp(x, "fastest")))
            *(game ? &extras : &system_extras) = *x == 'e';
    }
    if (!core[0])
        strcpy(core, system_core);
    if (!mode[0])
        strcpy(mode, system_mode);
    all_extras = extras < 0 ? system_extras : extras;
}

/* Another core has saves and states of its own, so it never reads what the
 * first one wrote. That holds only for managed saves, and only an installed
 * core is taken: otherwise the game starts as usual. */
#ifndef BIRD_SPLIT
static bool core_there(const char *core); /* bird-part.h */
#endif

static bool dsperate_wanted(const char *core); /* bird-dsperate.h */
static const struct tuple dsperate_tuple;

static void apply_choice(struct game *g)
{
    static char mode[16];
    char core[32], text[64];
    const char *folder = g->tuple->folder;
    read_choice(g->path, folder, core, mode);
    perf_override = mode[0] ? mode : NULL;
    if (g->app == DS && dsperate_wanted(core))
        g->tuple = &dsperate_tuple;
    if (!core[0] || g->app != RETROARCH || !strcmp(core, g->tuple->core) ||
        load(SAVE_PROFILE, text, sizeof(text)) < 0 || strcmp(text, "bird-saves-v1\n"))
        return;
    for (size_t i = 0; i < sizeof(other_tuples) / sizeof(*other_tuples); i++) {
        const struct tuple *t = &other_tuples[i];
        if (strcmp(t->folder, folder) || strcmp(t->core, core))
            continue;
#ifndef BIRD_SPLIT
        if (!core_there(core))
            return;
#endif
        g->tuple = t;
        return;
    }
}
