/* Host behavioral harness for naming, renaming and deleting a collection
 * (launcher/bird-collection-screen.h). Runs the real screen with scripted
 * button presses over a real folder. With BIRD_SHOTS=DIR it also writes the
 * frame shown before each press as DIR/collection-NNN.ppm. */

#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

enum { HOST_CREATE = O_CREAT | O_TRUNC | O_WRONLY };
#define timespec bird_timespec
#define pollfd bird_pollfd
#define BIRD_HOST_TEST 1
#include "../../../launcher/bird-input-tester.c"
#undef pollfd
#undef timespec

#define FD_INPUT 1000
#define FD_FRAMEBUFFER 1001

static char root[256];
static u16 presses[1024]; /* RELEASED: the button goes up */
#define RELEASED 0x8000U
static int press_count;
static int press_next;
static int shot_count;
static u8 *screen_pixels;
static const char *unreadable;
static int add_rival;
static int rival_after_move;

static void put(const char *name, const char *text);

static const char *host_path(const char *path) {
    static char out[4][1024];
    static int next;
    char *to = out[next++ & 3];
    const char *name = strrchr(path, '/');
    if (!strncmp(path, PERSON_FOLDERS, strlen(PERSON_FOLDERS))) {
        snprintf(to, sizeof(out[0]), "%s/players/%s", root, path + strlen(PERSON_FOLDERS));
        return to;
    }
    if (!strncmp(path, COLLECTION_DIRECTORY, strlen(COLLECTION_DIRECTORY)))
        snprintf(to, sizeof(out[0]), "%s/collections%s", root,
                 path + strlen(COLLECTION_DIRECTORY));
    else
        snprintf(to, sizeof(out[0]), "%s%s", root, name);
    return to;
}

static void shot(void) {
    const char *directory = getenv("BIRD_SHOTS");
    char path[1024];
    FILE *file;
    if (!directory) return;
    snprintf(path, sizeof(path), "%s/collection-%03d.ppm", directory, shot_count++);
    file = fopen(path, "wb");
    if (!file) return;
    fprintf(file, "P6 720 480 255\n");
    for (int i = 0; i < 720 * 480; i++) {
        u32 p;
        memcpy(&p, screen_pixels + i * 4, 4);
        fputc(p >> 16 & 255, file);
        fputc(p >> 8 & 255, file);
        fputc(p & 255, file);
    }
    fclose(file);
}

static long result(long value) {
    return value < 0 ? -errno : value;
}

long bird_test_syscall6(long number, long a0, long a1, long a2, long a3, long a4,
                        long a5) {
    (void)a5;
    switch (number) {
    case 56:
        if (!strcmp((const char *)a1, BIRD_DEVICE_INPUT_NODE)) return FD_INPUT;
        if (!strcmp((const char *)a1, BIRD_DEVICE_FRAMEBUFFER_NODE)) return FD_FRAMEBUFFER;
        if (unreadable && strstr((const char *)a1, unreadable)) return -EIO;
        return result(open(host_path((const char *)a1), (a2 & O_CREAT) ? HOST_CREATE : O_RDONLY, (mode_t)a3));
    case 57:
        return a0 >= FD_INPUT ? 0 : result(close((int)a0));
    case 63:
        if (a0 == FD_INPUT) {
            struct input_event *event = (struct input_event *)a1;
            if (press_next >= press_count) return 0;
            memset(event, 0, sizeof(*event));
            event->type = EV_KEY;
            event->code = presses[press_next] & (u16)~RELEASED;
            event->value = !(presses[press_next++] & RELEASED);
            return sizeof(*event);
        }
        return result(read((int)a0, (void *)a1, (size_t)a2));
    case 64:
        return result(write((int)a0, (const void *)a1, (size_t)a2));
    case 73: {
        struct bird_pollfd *fds = (struct bird_pollfd *)a0;
        shot();
        /* Out of presses: the gamepad is gone, and the screen ends. */
        fds->revents = press_next < press_count ? POLLIN : 0;
        return press_next < press_count;
    }
    case 82:
        return result(fsync((int)a0));
    case 34:
        return result(mkdir(host_path((const char *)a1), (mode_t)a2));
    case 35:
        if (unreadable && strstr((const char *)a1, unreadable)) return -EIO;
        return result(unlink(host_path((const char *)a1)));
    case 38:
    case 276:
        if (rival_after_move && !--rival_after_move)
            put("collections/PAIR.txt", "GB/rival.gb\n");
        if (strlen(strrchr((const char *)a3, '/') + 1) > COLLECTION_NAME_LIMIT + 4)
            return -ENAMETOOLONG;
        if (add_rival) {
            add_rival = 0;
            put("collections/other.txt", "GB/other.gb\n");
        }
        if (number == 276) {
            if (a4 != 1) return -EINVAL;
#ifdef __APPLE__
            return result(renamex_np(host_path((const char *)a1), host_path((const char *)a3), RENAME_EXCL));
#else
            return result(renameat2(AT_FDCWD, host_path((const char *)a1),
                                    AT_FDCWD, host_path((const char *)a3), RENAME_NOREPLACE));
#endif
        }
        return result(rename(host_path((const char *)a1), host_path((const char *)a3)));
    case 222:
        return (long)screen_pixels;
    case 215:
        return 0;
    default:
        fprintf(stderr, "unexpected syscall %ld\n", number);
        exit(1);
    }
}

#define CHECK(condition) do { if (!(condition)) { \
    fprintf(stderr, "failed at line %d: %s\n", __LINE__, #condition); exit(1); } } while (0)

static void hold(u16 code) {
    presses[press_count++] = code;
}

static void press(u16 code) {
    hold(code);
    hold(code | RELEASED);
}

/* Presses that type text from the first key of the first page. */
static void type(const char *text) {
    int page = 0, row = 0, column = 0;
    for (; *text; text++) {
        int to_page = -1, to = 0;
        for (int p = 0; p < 3 && to_page < 0; p++) {
            const char *at = *text == ' ' ? 0 : strchr(keyboard_keys[p], *text);
            if (at) to_page = p, to = (int)(at - keyboard_keys[p]);
        }
        CHECK(to_page >= 0);
        while (page != to_page) press(BIRD_BUTTON_Y), page = (page + 1) % 3;
        while (row != to / 10) press(BTN_DPAD_DOWN), row++;
        while (column < to % 10) press(BTN_DPAD_RIGHT), column++;
        while (column > to % 10) press(BTN_DPAD_LEFT), column--;
        press(BIRD_BUTTON_A);
        /* Back to the top left, so that the next one counts from there. */
        while (row) press(BTN_DPAD_UP), row--;
        while (column) press(BTN_DPAD_LEFT), column--;
    }
}

static void put(const char *name, const char *text) {
    char path[1024];
    FILE *file;
    snprintf(path, sizeof(path), "%s/%s", root, name);
    file = fopen(path, "wb");
    CHECK(file);
    fputs(text, file);
    fclose(file);
}

static const char *get(const char *name) {
    static char text[1024];
    char path[1024];
    FILE *file;
    size_t n;
    snprintf(path, sizeof(path), "%s/%s", root, name);
    file = fopen(path, "rb");
    if (!file) return 0;
    n = fread(text, 1, sizeof(text) - 1, file);
    text[n] = 0;
    fclose(file);
    return text;
}

/* Runs the screen on a request with the presses queued since the last run. */
static void run(const char *request) {
    put("bird-launch-request", request);
    press_next = 0;
    collection_application();
    CHECK(!get("bird-launch-request"));
    while (press_next < press_count && presses[press_next] & RELEASED) press_next++;
    CHECK(press_next == press_count);
    press_count = 0;
    leave_pair = 0;
}

int main(void) {
    char directory[] = "/tmp/bird-collections.XXXXXX";
    char path[1024];
    CHECK(mkdtemp(directory));
    snprintf(root, sizeof(root), "%s", directory);
    screen_pixels = malloc(BIRD_DEVICE_FB_MAPPING_BYTES);
    CHECK(screen_pixels);

    /* The first collection makes the folder. */
    type("rpg");
    press(BTN_START);
    run("new\nSNES/one.sfc\n");
    CHECK(!strcmp(get("collections/rpg.txt"), "SNES/one.sfc\n"));
    CHECK(!get("collections/rpg.tmp"));

    /* A name already there takes the game, once. */
    type("rpg");
    press(BTN_START);
    run("new\nGBA/two.gba\n");
    type("rpg");
    press(BTN_START);
    run("new\nSNES/one.sfc\n");
    CHECK(!strcmp(get("collections/rpg.txt"), "SNES/one.sfc\nGBA/two.gba\n"));

    /* A file with no last newline keeps its last line whole. */
    put("collections/loose.txt", "A/a");
    type("loose");
    press(BTN_START);
    run("new\nB/b\n");
    CHECK(!strcmp(get("collections/loose.txt"), "A/a\nB/b\n"));

    /* No name, a name the card can't hold, then leaving: nothing is made. */
    press(BTN_START);
    type("a/b");
    press(BTN_START);
    press(BTN_SELECT);
    run("new\nSNES/one.sfc\n");
    CHECK(!get("collections/a"));
    press(BIRD_BUTTON_B);
    run("new\nSNES/one.sfc\n");

    /* Rename: the old name is in the field, B deletes. */
    press(BIRD_BUTTON_A);
    press(BIRD_BUTTON_B);
    press(BIRD_BUTTON_B);
    press(BIRD_BUTTON_B);
    type("jrpg");
    press(BTN_START);
    run("edit\nrpg\n");
    CHECK(!get("collections/rpg.txt"));
    CHECK(!strcmp(get("collections/jrpg.txt"), "SNES/one.sfc\nGBA/two.gba\n"));

    /* A name another one has is refused and both stay. SELECT goes back, and B
     * leaves. */
    press(BIRD_BUTTON_A);
    for (int i = 0; i < 4; i++) press(BIRD_BUTTON_B);
    type("loose");
    press(BTN_START);
    press(BTN_SELECT);
    press(BIRD_BUTTON_B);
    run("edit\njrpg\n");
    CHECK(get("collections/jrpg.txt"));
    CHECK(!strcmp(get("collections/loose.txt"), "A/a\nB/b\n"));

    /* Neither an unreadable destination nor a second writer taking a free
     * name at the last moment gives us leave to replace that collection. */
    unreadable = "/loose.txt";
    CHECK(collection_rename("jrpg", "loose") == -1);
    unreadable = 0;
    CHECK(!strcmp(get("collections/loose.txt"), "A/a\nB/b\n"));
    add_rival = 1;
    CHECK(collection_rename("jrpg", "other") == -1);
    CHECK(!add_rival && !strcmp(get("collections/other.txt"), "GB/other.gb\n"));
    CHECK(!strcmp(get("collections/jrpg.txt"), "SNES/one.sfc\nGBA/two.gba\n"));

    /* Only the capitals change. */
    press(BIRD_BUTTON_A);
    for (int i = 0; i < 4; i++) press(BIRD_BUTTON_B);
    type("JRPG");
    press(BTN_START);
    run("edit\njrpg\n");
    CHECK(get("collections/JRPG.txt"));
    CHECK(!get("collections/JRPG.tmp"));

    /* A cut between the two moves must leave a name the menu can show. */
    char longest[COLLECTION_NAME_LIMIT + 1];
    memset(longest, 'A', COLLECTION_NAME_LIMIT);
    longest[COLLECTION_NAME_LIMIT] = 0;
    snprintf(path, sizeof(path), "collections/%s.txt", longest);
    put(path, "GB/long.gb\n");
    char changed[sizeof(longest)];
    strcpy(changed, longest);
    changed[0] = 'a';
    CHECK(collection_rename(longest, changed) == 1);

    /* Someone else took the new name while the old one was out of the way. */
    put("collections/pair.txt", "GB/first.gb\n");
    rival_after_move = 2;
    CHECK(collection_rename("pair", "PAIR") == -1);
    CHECK(!strcmp(get("collections/PAIR.txt"), "GB/rival.gb\n"));
    const char *first = get("collections/PAIR~.txt");
    if (!first) first = get("collections/pair.txt");
    CHECK(first && !strcmp(first, "GB/first.gb\n"));

    /* Delete asks first. */
    struct collection_screen refused = {.view = COLLECTION_ASK, .value = "loose"};
    unreadable = "/loose.txt";
    framebuffer = (void *)screen_pixels;
    CHECK(collection_press(&refused, BIRD_BUTTON_A) && refused.view == COLLECTION_FAILED);
    unreadable = 0;
    CHECK(!strcmp(get("collections/loose.txt"), "A/a\nB/b\n"));
    press(BTN_DPAD_DOWN);
    press(BIRD_BUTTON_A);
    press(BIRD_BUTTON_B);
    press(BIRD_BUTTON_B);
    run("edit\nloose\n");
    CHECK(get("collections/loose.txt"));
    press(BTN_DPAD_DOWN);
    press(BIRD_BUTTON_A);
    press(BIRD_BUTTON_A);
    run("edit\nloose\n");
    CHECK(!get("collections/loose.txt"));

    /* Somebody else's collections are theirs. */
    put("player", "2\n");
    snprintf(path, sizeof(path), "%s/players", directory);
    CHECK(!mkdir(path, 0700));
    snprintf(path, sizeof(path), "%s/players/2", directory);
    CHECK(!mkdir(path, 0700));
    type("kart");
    press(BTN_START);
    run("new\nSNES/one.sfc\n");
    CHECK(get("players/2/collections/kart.txt"));
    CHECK(!get("collections/kart.txt"));

    /* Select and Start leave from any page, and change nothing. */
    hold(BTN_START);
    hold(BTN_SELECT);
    run("new\nSNES/one.sfc\n");
    press(BIRD_BUTTON_A);
    type("no");
    hold(BTN_SELECT);
    hold(BTN_START);
    run("edit\nkart\n");
    CHECK(get("players/2/collections/kart.txt"));

    /* A request that is not whole does nothing. */
    run("new\nSNES/one");
    run("edit\n.hidden\n");
    run("sing\nx\n");

    snprintf(path, sizeof(path), "rm -rf '%s'", directory);
    CHECK(!system(path));
    printf("collection screen: ok\n");
    return 0;
}
