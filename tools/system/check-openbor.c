/* Link the pinned engine. Exercise its actual filename, archive and save
 * paths with a throwaway profile, without starting a display or a game. */
#define BIRD_SAVE_RUN "."
#define BIRD_BOR_HOME "profile"
#define BIRD_BOR_DEFAULT "../seed"
#define BIRD_BOR_MAPPER "./mapper"
#include "bird-openbor.c"
#include "openbor.h"
#include "packfile.h"
#include "utils.h"
#include <assert.h>
#include <dirent.h>
#include <sys/wait.h>

extern char packfile[MAX_FILENAME_LEN];
extern void borExit(int);
static int root;

static void put(const char *path, const void *data, size_t size)
{
    FILE *file = fopen(path, "wb");
    assert(file && fwrite(data, 1, size, file) == size && !fclose(file));
}

static void expect(const char *path, const void *data, size_t size)
{
    unsigned char *buf = malloc(size ? size : 1);
    FILE *file = fopen(path, "rb");
    assert(buf && file && fread(buf, 1, size, file) == size &&
           !memcmp(buf, data, size) && fgetc(file) == EOF && !ferror(file) && !fclose(file));
    free(buf);
}

/* Returning an error after the real close covers delayed I/O errors. */
static int syncs;
static int write_fault, sync_fault, close_fault, rename_fault;
extern ssize_t __real_write(int, const void *, size_t);
extern int __real_fsync(int);
extern int __real_close(int);
extern int __real_rename(const char *, const char *);

ssize_t __wrap_write(int fd, const void *data, size_t len)
{
    if (write_fault && !--write_fault) {
        errno = EIO;     /* a full card may give the room that is held (bird-save.h) */
        return -1;
    }
    return __real_write(fd, data, len);
}

int __wrap_fsync(int fd)
{
    ++syncs;
    if (sync_fault && !--sync_fault) {
        errno = EIO;
        return -1;
    }
    return __real_fsync(fd);
}

int __wrap_close(int fd)
{
    int rc = __real_close(fd);
    if (close_fault && !--close_fault) {
        errno = EIO;
        return -1;
    }
    return rc;
}

int __wrap_rename(const char *src, const char *dst)
{
    if (rename_fault && !--rename_fault) {
        errno = ENOSPC;
        return -1;
    }
    return __real_rename(src, dst);
}

extern int num_difficulties, bonus;
static int descriptors(void)
{
    DIR *dir = opendir("/proc/self/fd");
    assert(dir);
    int count = 0;
    while (readdir(dir))
        count++;
    assert(!closedir(dir));
    return count;
}

static void streams(void)
{
    ScriptVariant name = {0}, location = {0}, index = {0};
    ScriptVariant *open_args[] = {&name, &location};
    ScriptVariant *close_args[] = {&index};
    name.vt = VT_STR;
    name.strVal = StrCache_CreateNewFrom("mine.txt");
    location.vt = VT_INTEGER;
    location.lVal = 1;
    assert(!mkdir("Saves/Test", 0755));
    put("Saves/Test/mine.txt", "abc", 3);
    int before = descriptors();
    for (int n = 0; n < 32; n++) {
        ScriptVariant *out = &index;
        assert(loadScriptFile());
        assert(openbor_openfilestream(open_args, &out, 2) == S_OK &&
               out && out->lVal == 0);
        assert(openbor_closefilestream(close_args, &out, 1) == S_OK);
    }
    fprintf(stderr, "OpenBOR descriptors %d -> %d (32 pairs)\n", before, descriptors());
    assert(descriptors() == before);
    ScriptVariant_Clear(&name);
}

static void progress(void)
{
    const char *game = "./Saves/Test.sav";
    const char *side = "./Saves/Test.s00";
    strcpy(bird_bor_title, "Test");
    assert(!setenv("INVOCATION_ID", "12345678123456781234567812345678", 1));
    num_difficulties = 2;
    size_t bytes = sizeof(*savelevel) * num_difficulties;
    savelevel = calloc(1, bytes);
    s_savelevel *old = calloc(1, bytes);
    assert(savelevel && old);
    savelevel[1].times_completed = 7;
    memcpy(old, savelevel, bytes);
    Script_Global_Init();
    assert(saveScriptFile());
    expect(side, "void main() {\n}\n", 16);
    assert(!bird_bor_status(0) && access(bird_pending, F_OK));
    assert(loadGameFile() && bonus == 7);
    assert(!truncate(game, sizeof(*old)+1));
    assert(!loadGameFile() && !bonus && !savelevel[1].times_completed);
    struct stat st;
    assert(!stat(game, &st) && st.st_size == sizeof(*old)+1);
    old[0].compatibleversion = 1;
    put(game, old, bytes);
    assert(!loadGameFile());
    pid_t rejected = fork();
    assert(rejected >= 0);
    if (!rejected) {
        /* Not the card's fault but the file's: the next one is written, and the old stays. */
        savelevel[1].times_completed = 3;
        int fails = !saveGameFile() || bird_bor_status(0);
        expect(game, savelevel, bytes);
        _exit(fails);
    }
    int status;
    assert(waitpid(rejected, &status, 0) == rejected && WIFEXITED(status) && !WEXITSTATUS(status));
    expect("Saves/Test.sav.damaged", old, bytes);
    expect("Saves/Test.s00.damaged", "void main() {\n}\n", 16);
    assert(loadGameFile() && bonus == 3 && !unlink(game) && !mkdir(game, 0755));
    /* What can't be read at all is left alone. */
    rejected = fork();
    assert(rejected >= 0);
    if (!rejected) {
        unsetenv("INVOCATION_ID");
        _exit(loadGameFile() || saveGameFile() || bird_bor_status(0) != 74);
    }
    assert(waitpid(rejected, &status, 0) == rejected && WIFEXITED(status) && !WEXITSTATUS(status));
    assert(!rmdir(game) && access("Saves/Test.sav.damaged2", F_OK));
    old[0].compatibleversion = CV_SAVED_GAME;
    put(game, old, bytes);
    assert(loadGameFile() && saveGameFile() && bonus == 7);

    int *faults[] = {&write_fault, &sync_fault, &close_fault, &rename_fault};
    for (size_t i = 0; i < sizeof(faults)/sizeof(*faults); ++i) {
        savelevel[1].times_completed = 8;
        *faults[i] = 1;
        assert(!saveGameFile() && bird_bor_status(0) == 74);
        expect(game, old, bytes);
        assert(!loadGameFile() && savelevel[1].times_completed == 8);
        char rescue[96];
        snprintf(rescue, sizeof(rescue), "%s/%u.data", bird_pending, pending->part);
        expect(rescue, savelevel, bytes);
        assert(saveGameFile() && !bird_bor_status(0) && access(bird_pending, F_OK));
        assert(loadGameFile() && bonus == 8);
        savelevel[1].times_completed = 7;
        assert(saveGameFile());
    }
    put(side, "before", 6);
    savelevel[1].times_completed = 9;
    for (int n = 1; n <= 2; n++) {
        rename_fault = n;
        assert(!saveScriptFile() && bird_bor_status(0) == 74);
        expect(game, old, bytes);
        expect(side, "before", 6);
        assert(pending && pending->next && !pending->next->next);
        assert(!saveGameFile());
    }
    /* A directory fsync failure after both renames leaves a matching
     * visible pair, still held until both publications can be confirmed. */
    sync_fault = 4;
    assert(!saveScriptFile() && bird_bor_status(0) == 74);
    expect(game, savelevel, bytes);
    expect(side, "void main() {\n}\n", 16);
    assert(saveScriptFile() && !bird_bor_status(0));
    assert(loadGameFile() && bonus == 9);
    clearHighScore();
    savescore.highsc[2] = 99;
    assert(saveHighScoreFile());
    savescore.highsc[2] = 0;
    assert(loadHighScoreFile() && savescore.highsc[2] == 99);
    assert(!truncate("Saves/Test.hi", 9) && !loadHighScoreFile() && !savescore.highsc[2]);
    savescore.highsc[2] = 98;
    assert(saveHighScoreFile() && !bird_bor_status(0));
    assert(!stat("Saves/Test.hi.damaged", &st) && st.st_size == 9);
    savescore.highsc[2] = 0;
    assert(loadHighScoreFile() && savescore.highsc[2] == 98);
    assert(!symlink("../master.cfg", "Saves/Test.cfg"));
    clearsettings();
    savesettings();
    assert(!bird_bor_status(0));
    expect("master.cfg", &savedata, sizeof(savedata));
    assert(!lstat("Saves/Test.cfg", &st) && S_ISLNK(st.st_mode));
    expect("Saves/Test.controls", "", 0);
    /* Damaged buttons and shared settings: the copy lies beside the real file. */
    put("Saves/Test.controls", "cut", 3);
    put("master.cfg", "cut off", 7);
    loadsettings();
    savesettings();
    assert(!bird_bor_status(0));
    expect("master.cfg", &savedata, sizeof(savedata));
    expect("master.cfg.damaged", "cut off", 7);
    expect("Saves/Test.controls", "", 0);
    expect("Saves/Test.controls.damaged", "cut", 3);
    assert(!lstat("Saves/Test.cfg", &st) && S_ISLNK(st.st_mode) && access("Saves/Test.cfg.damaged", F_OK));
    int before = syncs;
    for (int i = 0; i < 10; i++) {
        savesettings();
        assert(saveHighScoreFile());
    }
    assert(syncs == before);
    savedata.musicvol = 17;
    sync_fault = 2;
    savesettings();
    assert(bird_bor_status(0) == 74);
    expect("master.cfg", &savedata, sizeof(savedata));
    before = syncs;
    savesettings();
    assert(!bird_bor_status(0) && syncs == before + 2);
    loadsettings();
    assert(savedata.musicvol == 17);
    assert(bird_bor_write(BOR_CUSTOM, "Saves/mine.txt", "ok", 2, 1));
    expect("Saves/mine.txt", "ok\r\n", 4);
    assert(!bird_bor_status(0));
    streams();
    Script_Global_Clear();
    free(old);
    free(savelevel);
    savelevel = NULL;
    puts("OpenBOR progress, short reads, recovery, paired rollback and settings passed");
}

static int select_pak(const char *path)
{
    assert(!fchdir(root));
    return bird_bor_open(path, packfile, sizeof(packfile));
}

static void asset(const char *path)
{
    /* Single entry, ordinary PACK v0. */
    const struct {
        char content[12];
        pnamestruct ref;
        uint32_t start;
    } pak = {"PACK\0\0\0\0play", {sizeof(pnamestruct), 8, 4, "data\\test"}, 12};
    put(path, &pak, sizeof(pak));
}

static void mapper(void)
{
    int status;
    assert(!prctl(PR_SET_CHILD_SUBREAPER, 1));
    assert(!bird_bor_mapper());
    assert(wait(&status) > 0 && WIFEXITED(status) && WEXITSTATUS(status) == 127);
    static const char stub[] = "#!/bin/sh\n[ \"$1\" = openbor ] || exit 2\nexec sleep 30\n";
    put("mapper", stub, sizeof(stub) - 1);
    assert(!chmod("mapper", 0755));
    pid_t owner = fork();
    assert(owner >= 0);
    if (!owner)
        _exit(!bird_bor_mapper());
    assert(waitpid(owner, &status, 0) == owner && WIFEXITED(status) && !WEXITSTATUS(status));
    alarm(5);
    assert(wait(&status) > 0 && WIFSIGNALED(status) && WTERMSIG(status) == SIGTERM);
    alarm(0);
}

int __wrap_main(int argc, char **argv)
{
    if (argc > 1)
        borExit(0);
    char dir[512], path[1024], stem[256], name[256], seed[320] = {1};
    struct stat st;
    root = open(".", O_DIRECTORY);
    assert(root >= 0 && getcwd(dir, sizeof(dir)));
    memset(stem, 'x', 200);
    stem[200] = 0;
    assert(!mkdir(stem, 0755) && !chdir(stem) && !mkdir(stem, 0755) && !chdir(stem));
    assert(getcwd(dir, sizeof(dir)) && strlen(dir) > 256 && !fchdir(root));
    put("seed", seed, sizeof(seed));
    assert(!mkdir("profile", 0755) && !mkdir("profile/Paks", 0755));
    put("profile/Paks/other.pak", "other", 5);
    assert(!mkdir("profile/Paks/folder", 0755) && !symlink("other.pak", "profile/Paks/old"));
    snprintf(path, sizeof(path), "%s/Game • 2.PaK", dir);
    assert(!select_pak("Game.pak") && !select_pak(path));
    put(path, "wrong header", 12);
    assert(!select_pak(path) && access("profile/Saves", F_OK));
    asset(path);
    assert(select_pak(path));
    getPakName(name, -1);
    assert(!strcmp(name, "Game • 2"));
    getPakName(name, 0);
    assert(!strcmp(name, "Game • 2.sav"));
    expect("Saves/Game • 2.cfg", seed, sizeof(seed));
    assert(!lstat("Saves/Game • 2.cfg", &st) && S_ISLNK(st.st_mode));
    assert(!unlink(path));
    put(path, "next", 4);
    packfile_mode(0);
    int a = openpackfile("data/test", packfile);
    int b = openpackfile("data/test", packfile);
    assert(a >= 0 && b >= 0 && a != b);
    assert(readpackfile(a, name, 2) == 2 && readpackfile(b, name + 2, 4) == 4 &&
           readpackfile(a, name + 6, 2) == 2 && !memcmp(name, "plplayay", 8));
    closepackfile(a);
    closepackfile(b);
    asset(path);
    assert(!unlink("Saves/Game • 2.cfg"));
    put("Saves/Game • 2.cfg", "mine", 4);
    assert(select_pak(path));
    expect("Saves/Game • 2.cfg", "mine", 4);
    expect("master.cfg", seed, sizeof(seed));
    assert(!unlink("Saves/Game • 2.cfg") && !symlink("missing", "Saves/Game • 2.cfg"));
    assert(!select_pak(path));
    memset(stem, 'x', BIRD_BOR_STEM + 1);
    stem[BIRD_BOR_STEM + 1] = 0;
    snprintf(path, sizeof(path), "%s/%s.pak", dir, stem);
    asset(path);
    assert(!select_pak(path));
    stem[BIRD_BOR_STEM] = 0;
    snprintf(path, sizeof(path), "%s/%s.pak", dir, stem);
    asset(path);
    assert(select_pak(path));
    getPakName(name, 5);
    assert(strlen(name) == 255 && !memcmp(name, stem, BIRD_BOR_STEM) &&
           !strcmp(name + BIRD_BOR_STEM, ".controls"));
    expect("Paks/old", "other", 5);
    assert(!lstat("Paks/old", &st) && S_ISLNK(st.st_mode) &&
           !stat("Paks/folder", &st) && S_ISDIR(st.st_mode));
    progress();
    mapper();
    close(root);
    puts("OpenBOR selection, independent archive offsets and profile paths passed");
    return 0;
}
