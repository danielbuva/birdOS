/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A stand-in for an emulator, for the test and for counting what a frame costs.
 *
 *   play HOME ROM [earn N | frames N | bench N]...
 *
 * It uses the real rcheevos and bird-cheevos.h the way RetroArch and PPSSPP do. */
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <rc_client.h>
#define BIRD_CHEEVOS_BODY
#include "bird-cheevos.h"

static uint8_t memory[65536];
static volatile int loaded, result;
static unsigned reads;

static uint32_t read_memory(uint32_t address, uint8_t *out, uint32_t size, rc_client_t *client)
{
    (void)client;
    reads++;
    if (address >= sizeof(memory) || size > sizeof(memory) - address)
        return 0;
    memcpy(out, memory + address, size);
    return size;
}

static void call(const rc_api_request_t *request, rc_client_server_callback_t callback,
                 void *data, rc_client_t *client)
{
    (void)client;
    bird_cheevos_call(request, "Play/1.0 (Linux) test_core/1.2", callback, data);
}

static void event(const rc_client_event_t *e, rc_client_t *client)
{
    (void)client;
    if (e->type == RC_CLIENT_EVENT_ACHIEVEMENT_TRIGGERED)
        printf("earned %u\n", e->achievement->id);
    else if (e->type == RC_CLIENT_EVENT_GAME_COMPLETED)
        printf("completed\n");
    else if (e->type == RC_CLIENT_EVENT_SERVER_ERROR)
        printf("problem %s\n", e->server_error->error_message);
    else if (e->type == RC_CLIENT_EVENT_DISCONNECTED)
        printf("disconnected\n");
}

static void done(int code, const char *message, rc_client_t *client, void *data)
{
    (void)client, (void)data;
    if (code != RC_OK)
        printf("not loaded: %s\n", message);
    result = code;
    loaded = 1;
}

static void signed_in(int code, const char *message, rc_client_t *client, void *data)
{
    (void)client, (void)data;
    if (code != RC_OK)
        printf("not signed in: %s\n", message);
}

static void settle(void)
{
    struct timespec t = { 0, 1000000 };
    bird_cheevos_finish();
    nanosleep(&t, NULL);
}

int main(int argc, char **argv)
{
    static char installed[4096];
    if (argc < 3)
        return 64;
    bc_home = argv[1];
    snprintf(installed, sizeof(installed), "%s/../installed.tsv", argv[1]);
    bc_installed = installed;
    if (!bird_cheevos_on()) {
        puts("off");
        return 0;
    }
    rc_client_t *client = rc_client_create(read_memory, call);
    rc_client_set_event_handler(client, event);
    rc_client_set_hardcore_enabled(client, 0);
    rc_client_begin_login_with_token(client, bc.user, BC_TOKEN, signed_in, NULL);
    bird_cheevos_game(argv[2]);
    rc_client_begin_load_game(client, BC_HASH, done, NULL);
    while (!loaded)
        settle();
    if (result == RC_OK) {
        rc_client_user_game_summary_t s;
        rc_client_get_user_game_summary(client, &s);
        printf("loaded %u of %u\n", s.num_unlocked_achievements, s.num_core_achievements);
    }
    for (int i = 0; i < 3; i++)
        rc_client_do_frame(client);
    for (int i = 3; i + 1 < argc; i += 2) {
        unsigned n = strtoul(argv[i + 1], NULL, 10);
        if (!strcmp(argv[i], "earn")) {
            memory[n & 0xffff] = 1;
            rc_client_do_frame(client);
            settle();
            rc_client_do_frame(client);
        } else if (!strcmp(argv[i], "frames")) {
            while (n--)
                rc_client_do_frame(client);
        } else if (!strcmp(argv[i], "bench")) {
            struct timespec a, b;
            reads = 0;
            clock_gettime(CLOCK_MONOTONIC, &a);
            for (unsigned f = 0; f < n; f++) {
                /* A game changes some of its memory all the time. */
                for (unsigned m = 0; m < 64; m++)
                    memory[0x4000 + (f * 37 + m * 101) % 0x4000]++;
                rc_client_do_frame(client);
            }
            clock_gettime(CLOCK_MONOTONIC, &b);
            printf("frame %.0f ns, %u reads\n",
                   ((b.tv_sec - a.tv_sec) * 1e9 + (b.tv_nsec - a.tv_nsec)) / n, reads / n);
        }
    }
    /* What a frontend does before it closes a game. */
    bird_cheevos_finish();
    rc_client_unload_game(client);
    bird_cheevos_finish();
    rc_client_destroy(client);
    return 0;
}
