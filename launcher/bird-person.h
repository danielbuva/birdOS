/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Whose lists the menu shows (docs/PLAYERS.md). The first person's favorites
 * and Recent are in Bird/state. Anybody else has files of the same names in
 * Bird/players/ID. The includer brings the three calls. */
#ifndef BIRD_PERSON_H
#define BIRD_PERSON_H

#ifndef CARD_PERSON_PATH
#define CARD_PERSON_PATH "/storage/bird-data/Bird/state/player"
#endif
#ifndef PERSON_FOLDERS
#define PERSON_FOLDERS "/storage/bird-data/Bird/players/"
#endif
#define PERSON_MAX 16U
static long fixed_open(const char *path, int flags);
static long sys_read(int fd, void *buffer, u64 length);
static long sys_close(int fd);
static char person_id[PERSON_MAX + 4U]; /* empty: the first person */

__attribute__((noinline, minsize)) static int person_is_valid(const char *id) {
    u32 i = 0U;
    while (i <= PERSON_MAX && ((id[i] >= 'a' && id[i] <= 'z') ||
                               (id[i] >= '0' && id[i] <= '9'))) i++;
    return i <= PERSON_MAX && !id[i];
}

/* Once the card is there and before anything on it is read or started. A card
 * without other players has no such file. */
static __attribute__((noinline, minsize)) void read_person(void) {
    char text[PERSON_MAX + 2U];
    long count, fd = fixed_open(CARD_PERSON_PATH, O_RDONLY | O_CLOEXEC);
    person_id[0] = 0;
    if (fd < 0) return;
    count = sys_read((int)fd, text, sizeof(text));
    sys_close((int)fd);
    if (count < 2 || text[count - 1] != '\n') return;
    text[count - 1] = 0;
    if (!person_is_valid(text) || (text[0] == '1' && !text[1])) return;
    for (long i = 0; i < count; i++) person_id[i] = text[i];
}

/* The same file for whoever plays. Two answers stay whole at a time, for a rename. */
static __attribute__((noinline, minsize)) const char *person_path(const char *path) {
    static char own[2][sizeof(PERSON_FOLDERS) + PERSON_MAX + 32U];
    static u32 side;
    const char *leaf = path, *from;
    char *to;
    if (!person_id[0]) return path;
    for (from = path; *from; from++)
        if (*from == '/') leaf = from; /* with its slash */
    side ^= 1U;
    to = own[side];
    for (from = PERSON_FOLDERS; *from;) *to++ = *from++;
    for (from = person_id; *from;) *to++ = *from++;
    while (*leaf && to < own[side] + sizeof(own[0]) - 1U) *to++ = *leaf++;
    *to = 0;
    return own[side];
}

#endif
