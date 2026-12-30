/* Q1: bounded ordinary plain menu page traversal on a generated card. */
#define _GNU_SOURCE
#include <malloc.h>
#include <dirent.h>
#include <assert.h>
#define FILM_PLAIN 1
#define main film_main
#include "../../../tools/look/film.c"
#undef main

struct sample { unsigned fds; size_t heap; unsigned long rss_kb; };
static struct sample sample(void)
{
    unsigned fds = 0;
    DIR *dir = opendir("/proc/self/fd");
    assert(dir);
    struct dirent *entry;
    while ((entry = readdir(dir)))
        if (entry->d_name[0] != '.') fds++;
    closedir(dir);
    FILE *f = fopen("/proc/self/statm", "r");
    unsigned long pages, resident;
    assert(f && fscanf(f, "%lu %lu", &pages, &resident) == 2);
    fclose(f);
    return (struct sample){fds, mallinfo2().uordblks,
                           resident * (unsigned long)sysconf(_SC_PAGESIZE) / 1024};
}

static void page(unsigned i)
{
    static const u32 nodes[] = {
        MENU_NODE_HOME, MENU_NODE_MANAGE, MENU_NODE_MANAGE_SCREEN,
        MENU_NODE_MANAGE_SCREEN_STEP, MENU_NODE_MANAGE_CONTROLS,
        MENU_NODE_MANAGE_CONTROLS_KEYS, MENU_NODE_MANAGE_GAMES,
        MENU_NODE_MANAGE_BATTERY, MENU_NODE_MANAGE_APPEARANCE,
        MENU_NODE_MANAGE_SYSTEM,
    };
    u32 node = nodes[i % (sizeof nodes / sizeof *nodes)];
    go_to_menu_page(node, node);
    assert(view == VIEW_MENU && menu_page == node && menu_row_count);
    assert(selection < menu_row_count);
    reset_selected_text_scroll();
    draw_interactive_screen();
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    film_root = argv[1];
    fb = film_screen;
    framebuffer_path = FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    storage_ready = catalog_load_result = 1;
    for (unsigned i = 0; i < 1000; i++) page(i);
    struct sample base = sample();
    printf("warm fd=%u heap=%zu rss_kb=%lu\n", base.fds, base.heap, base.rss_kb);
    for (unsigned batch = 0; batch < 10; batch++) {
        for (unsigned i = 0; i < 1000; i++) page(i);
        struct sample now = sample();
        printf("%u fd=%u heap=%zu rss_kb=%lu\n",
               1000 * (batch + 1), now.fds, now.heap, now.rss_kb);
        /* The initial stdio buffer can establish a small retained arena;
         * bound the live allocator bytes, not libc's reserve/high water. */
        assert(now.fds == base.fds);
        assert(now.heap <= base.heap + 16384);
    }
    return 0;
}
