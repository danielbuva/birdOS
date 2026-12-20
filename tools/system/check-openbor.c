/* Link the pinned engine. Exercise its actual filename, archive and save
 * paths with a throwaway profile, without starting a display or a game. */
#define BIRD_BOR_HOME "profile"
#define BIRD_BOR_DEFAULT "../seed"
#define BIRD_BOR_MAPPER "./mapper"
#include "bird-openbor.c"
#include "packfile.h"
#include "utils.h"
#include <assert.h>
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
    unsigned char buf[4096];
    FILE *file = fopen(path, "rb");
    assert(size <= sizeof(buf) && file && fread(buf, 1, size, file) == size &&
           !memcmp(buf, data, size) && fgetc(file) == EOF && !ferror(file) && !fclose(file));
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
    mapper();
    close(root);
    puts("OpenBOR selection, independent archive offsets and profile paths passed");
    return 0;
}
