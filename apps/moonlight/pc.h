/* Moonlight for birdOS: finding PCs, their files, the Wi-Fi radio and what the
 * numbers of a stream mean. No screen in here (docs/MOONLIGHT.md).
 * SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef BIRD_MOONLIGHT_PC_H
#define BIRD_MOONLIGHT_PC_H
#include <netinet/in.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define PC_PORT 47989           /* Sunshine's and GeForce Experience's */
#define MAX_PCS 16
#define MAX_APPS 128

struct pc_app { int id; bool running; char name[80]; };

struct pc {
    char id[40];                /* its own, stays when the address changes */
    char name[64];
    char address[16];           /* IPv4 */
    int port;
    char mac[18];               /* to wake it; empty when unknown */
    char last[80];              /* the app played last */
    bool known;                 /* paired once */
    bool answers;
    struct pc_app app[MAX_APPS];
    int apps;
};

/* One file for each PC that was paired, apps included, so the list is there at once. */
bool pc_save(const char *folder, const struct pc *pc);
bool pc_load(const char *path, struct pc *pc);
int pc_load_all(const char *folder, struct pc *list, int most);
bool pc_forget(const char *folder, const struct pc *pc);

/* The answer to /serverinfo. False: not a streaming PC. */
bool pc_parse_info(const char *text, struct pc *pc);
/* An mDNS answer about _nvstream._tcp. Its port, or 0 when it isn't one. */
int pc_parse_mdns(const uint8_t *packet, size_t size);
int pc_mdns_question(uint8_t *out);     /* returns its size, under 64 */
bool pc_parse_line(char *line, struct pc *pc);  /* one line of pc_find */
/* Runs until out closes: a line for each PC that answers, "none" when a whole look
 * found nothing. everywhere also asks each address of the network. */
void pc_find(int out, const struct pc *known, int count, bool everywhere);

bool pc_mac(const char *address, char mac[18]);  /* the kernel knows it after talking */
bool pc_wake(const char *mac);

/* The radio. Saving power makes it sleep up to 100 ms between pictures. */
bool wifi_power_save(bool on);
bool wifi_signal(int *dbm, int *mhz);

/* ---- A running stream ---- */

struct second {                 /* what the client says each second */
    unsigned rtt_ms, jitter_ms, packets, repaired, lost, bytes;
    unsigned shown, dropped, host_us, receive_us, wait_us, decode_us, display_us, total_us, worst_us;
};
/* True when the line was the second half of a second. */
bool second_parse(struct second *s, const char *line);

enum verdict { ALL_WELL, WIFI_WEAK, WIFI_CROWDED, WIFI_SLOW, PC_SLOW, DECODER_SLOW };
struct judge { int bad[DECODER_SLOW + 1], good; enum verdict said; };
/* Which part is the problem, once it lasts. Changes slowly on purpose. */
enum verdict judge(struct judge *j, const struct second *s, int dbm, int mhz, int fps);
extern const char *const verdict_text[];

enum controls { BY_LETTER, BY_PLACE, RACING, CONTROLS };
const char *controls_mapping(enum controls c);
#endif
