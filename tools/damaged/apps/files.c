/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * The one way our programs change the person's files (tools/phone/bird-files.h),
 * stopped at any step by a power cut or a card error, with a journal that is
 * damaged by the time it is needed. Every file that was there stays, as it was
 * or as it was to become, and an old save is never lost. */
#include "card.h"
#include "../../phone/bird-files.h"

#define ROOT "/storage/bird-data"
#define JOURNAL ROOT "/Bird/incoming/journal"
#define FILES 7

/* 244 bytes: set aside it is longer than a name we take from anybody. */
#define LONG "A longer name than most (Europe) (Rev 1)"
static const char *const names[FILES] = {
    "ROMS/GBA/One.gba", "ROMS/GBA/" LONG LONG LONG LONG LONG LONG ".gba", "Saves/mGBA/GBA/One.srm", "Downloads/Notes \xc3\xa9.txt",
    "ROMS/NDS/Two.dsv", "MEDIA/Photos/Me.jpg", "Saves/mGBA/GBA/New.srm" };
static int count;

static void content(char *out, int i, const char *age) { sprintf(out, "%s bytes of %s, %0*d", age, names[i], 100 + i * 700, i); }

static int commit(void *data)
{
    static struct files files;
    struct files_item items[FILES] = {0};
    char text[9000];
    if (!files_open(&files, ROOT))
        return 3;
    for (int i = 0; i < count; i++) {
        struct stat st;
        int fd = files_stage(&files, &items[i].stage);
        items[i].path = strdup(names[i]);
        content(text, i, "new");
        if (fd < 0 || write(fd, text, strlen(text)) != (ssize_t)strlen(text) || close(fd)) {
            items[i].result = FILES_FAILED;
            continue;
        }
        if (!files_stat(files.root, names[i], &st))
            items[i].seen = (struct files_seen){ true, (uint64_t)st.st_size, st.st_mtime };
    }
    files_commit(&files, items, count);
    return 0;
}

static int reopen(void *data)
{
    static struct files files;
    return files_open(&files, ROOT) ? 0 : 3;
}

static bool there(const char *name, const char *age)
{
    char text[9000], path[600];
    int i = 0;
    while (strcmp(names[i], name))
        i++;
    content(text, i, age);
    snprintf(path, sizeof(path), ROOT "/%s", name);
    return card_is(path, text, strlen(text));
}

/* The old bytes, under its own name or beside it. */
static bool old_somewhere(int i)
{
    char text[9000], path[600];
    content(text, i, "old");
    snprintf(path, sizeof(path), ROOT "/%s", names[i]);
    if (card_is(path, text, strlen(text)))
        return true;
    for (int k = 1; k < 6; k++) {
        snprintf(path, sizeof(path), ROOT "/%s.bird-%d", names[i], k);
        if (card_is(path, text, strlen(text)))
            return true;
    }
    return false;
}

static bool was[FILES];
static int fault, at;

/* Some files, and a change to them that is stopped. */
static void stopped_change(bool aside)
{
    char text[9000], path[600];
    card_clear();
    count = 1 + (int)chance(FILES);
    card_put_folder(ROOT);
    card_put_folder("/run/bird");
    int kept = 0, saves = 0;
    for (int i = 0; i < count; i++)
        if ((was[i] = i != 6 && chance(5))) {
            kept++, saves += files_keeps_old(names[i]);
            content(text, i, "old");
            snprintf(path, sizeof(path), ROOT "/%s", names[i]);
            card_put(path, text, strlen(text));
        }
    card.fault = aside || chance(3) ? POWER_CUT : WRITE_FAILS + chance(2);
    /* After the new bytes, most of the time: that is where names change. */
    card.at = 1 + (chance(4) ? 2 * count : 0) + (int)chance(10 + 6 * (uint32_t)count);
    /* Two calls a new file and a copy, the journal's, the settling, then the renames. */
    if (aside)
        card.at = 2 * count + (count > 2) + 2 * saves + 1 + kept + 2 + kept + (int)chance(3 + (uint32_t)count);
    card.on = card.fault != POWER_CUT && chance(2);
    fault = card.fault, at = card.at;
    in_child(commit, NULL);
    card.fault = NO_FAULT;
    doing("%s at call %d of a change to %d files", fault == POWER_CUT ? "power cut" : fault == CARD_FULL ? "card full" :
          "card error", at, count);
}

static bool moved_aside(void)
{
    char path[600];
    if (access(card_path(JOURNAL), F_OK))
        return false;
    for (int i = 0; i < count; i++) {
        snprintf(path, sizeof(path), ROOT "/%s", names[i]);
        if (was[i] && access(card_path(path), F_OK))
            return true;
    }
    return false;
}

/* Whether something has saves, asked on a card that can't be read. */
static const struct { const char *path, *to; bool saves; } questions[] = {
    { "ROMS/SNES/Shelf/Game.sfc", "ROMS/SNES/Game.sfc", true }, { "ROMS/SNES/Shelf", "ROMS/SNES/Other", true },
    { "ROMS/SNES/None.sfc", "ROMS/SNES/New.sfc", false }, { "ROMS/NDS/Two.nds", "ROMS/NDS/Three.nds", true },
    { "ROMS/MD/Player.md", "ROMS/MD/X.md", true },
    { "Saves/snes9x/SNES/Shelf", NULL, true }, { "Saves", NULL, true }, { "MEDIA/Photos", NULL, false },
};

static int asking(void *which)
{
    int i = *(int *)which, root = open(ROOT, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (root < 0)
        return 9;
    return questions[i].to ? files_leaves_saves(root, questions[i].path, questions[i].to) : files_holds_save(root, questions[i].path);
}

static void question_case(void)
{
    int which = (int)chance(sizeof(questions) / sizeof(*questions));
    card_put_text(ROOT "/Saves/snes9x/SNES/Shelf/Game.sfc/Game.srm", "a save");
    card_put_text(ROOT "/Saves/mGBA/GBA/One.gba/One.srm", "a save");
    card_put_text(ROOT "/States/snes9x/SNES/x", "");
    card_put_text(ROOT "/ROMS/NDS/Two.dsv", "a save");
    card_put_text(ROOT "/Bird/players/Ann/Saves/pico/MD/Player.md/Player.srm", "a save");
    card_put_text(ROOT "/MEDIA/Photos/Me.jpg", "a picture");
    if (!chance(4)) {
        card.fault = READ_FAILS + chance(2);
        card.at = 1 + (int)chance(20);
        card.on = chance(2);
    }
    doing("%s of %s, fault %d at call %d%s", questions[which].to ? "new name" : "removal", questions[which].path, card.fault, card.at, card.on ? " and on" : "");
    bool fails = card.fault;
    int said = in_child(asking, &which);
    if (said != 9 && (questions[which].saves ? !said : said && !fails))
        bad("says that there are %s saves", said ? "some" : "no");
}

static void one_case(void)
{
    char text[9000], path[600];
    enum { STOPPED, JOURNAL_DAMAGED, RECOVERY_STOPPED, QUESTION, KINDS } kind = kind_of(KINDS);
    if (kind == QUESTION) {
        question_case();
        return;
    }
    stopped_change(kind != STOPPED);
    for (int tries = 20; kind != STOPPED && tries-- && !moved_aside();)
        stopped_change(true);

    size_t size = 0;
    uint8_t *journal = NULL;
    char *whole = card_get(JOURNAL, &size);
    if (whole && kind == JOURNAL_DAMAGED) {
        enum damage how = chance(DAMAGES);
        journal = damaged(whole, size, how, &size);
        card_put(JOURNAL, journal, size);
        doing("journal: %s, after %s at call %d", damage_names[how], fault == POWER_CUT ? "a power cut" : "an error", at);
    } else if (kind == RECOVERY_STOPPED) {
        for (int n = 1 + (int)chance(2); n--;) {
            card.fault = READ_FAILS + chance(POWER_CUT);
            card.at = 1 + (int)chance(card.fault < WRITE_FAILS ? 4 : 30);
            card.on = card.fault != POWER_CUT && chance(2);
            card.only = card.fault < WRITE_FAILS && chance(2) ? "/journal" : NULL;
            doing("fault %d at call %d%s of the recovery, after fault %d at call %d", card.fault, card.at,
                  card.on ? " and on" : "", fault, at);
            in_child(reopen, NULL);
            card.fault = NO_FAULT;
        }
    }
    int status = in_child(reopen, NULL);
    if (status > 0)
        bad("does not open again");
    in_child(reopen, NULL);
    for (int i = 0; i < count; i++) {
        bool old = there(names[i], "old"), new = there(names[i], "new");
        snprintf(path, sizeof(path), ROOT "/%s", names[i]);
        if (old || new) {
            if (was[i] && new && files_keeps_old(names[i]) && !old_somewhere(i))
                bad("%s: the old save is gone", names[i]);
            continue;
        }
        if (!access(card_path(path), F_OK))
            bad("%s holds something else", names[i]);
        else if (was[i]) {
            /* A name that the journal lost is still beside its place. */
            snprintf(text, sizeof(text), "\t%s.bird-1\n", names[i]);
            if (!old_somewhere(i))
                bad("%s is gone", names[i]);
            else if (!journal || (size >= strlen(text) && memmem(journal, size, text, strlen(text))))
                bad("%s was not put back", names[i]);
        }
    }
    free(journal);
    free(whole);
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
