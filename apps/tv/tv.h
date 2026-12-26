/* TV: the owner's channel lists, their program guide, and the choice among a
 * stream's sizes. No drawing and no player here. SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef BIRD_TV_H
#define BIRD_TV_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <time.h>

#define TV_URL 2048

/* A piece of the list's own text, so a list of 100,000 channels costs 40 bytes
 * a channel and the rest stays in the page cache. */
struct tv_text { uint32_t at; uint16_t n; };
struct tv_channel {
    struct tv_text name, url, id, agent, referrer;
    uint16_t group;           /* into groups, 0 is none */
};
struct tv_group { struct tv_text name; int channels; };

struct tv_list {
    const char *text;
    size_t size;
    bool mapped, owned;
    struct tv_channel *channel;
    int channels, room;
    struct tv_group *group;
    int groups, group_room;
    char guide[TV_URL];       /* the list's own program guide, or empty */
    bool stream;              /* the text is a stream's playlist, not a channel list */
};

/* text stays the caller's, unless owned: then tv_list_close frees it. */
bool tv_list_parse(struct tv_list *l, const char *text, size_t size);
bool tv_list_open(struct tv_list *l, const char *path);
void tv_list_close(struct tv_list *l);
/* Copies a piece out, cut to fit. */
const char *tv_copy(const struct tv_list *l, struct tv_text t, char *out, size_t size);
/* The channel's address as a player takes it: http or https only. */
bool tv_url(const struct tv_list *l, const struct tv_channel *c, char *out, size_t size);
bool tv_web(const char *url);
/* Is word in the name? Letters A to Z match either way. */
bool tv_match(const struct tv_list *l, const struct tv_channel *c, const char *word);
/* A film or an episode: it has an end, and can be paused and wound. */
bool tv_is_file(const char *url);
/* A link someone saved in a text file: the first line that is one. */
bool tv_link_read(const char *path, char *out, size_t size);

/* A favorite is a one-channel list, TV's and the menu's Watch page alike. */
bool tv_favorite(const char *dir, const struct tv_list *l, const struct tv_channel *c, bool keep);
bool tv_is_favorite(const char *dir, const struct tv_list *l, const struct tv_channel *c);
/* Writes one channel to path, whole or not at all. */
bool tv_channel_write(const char *path, const struct tv_list *l, const struct tv_channel *c);
/* More than one channel: a list. Reads only the start of a big file. */
bool tv_is_list(const char *path);

/* master: the text at base. 1: out is the variant to play instead. 0: not a
 * master playlist. -1: a master that must be played as it is (its sound is
 * apart, or nothing fits). best takes the biggest instead of the smallest
 * that fills the screen. */
int tv_variant(const char *master, const char *base, bool best, char *out, size_t size);
/* rel as seen from base. */
bool tv_resolve(const char *base, const char *rel, char *out, size_t size);

/* The program guide: XMLTV in, our lines out, only for the list's channels and
 * the hours around now. Memory does not grow with the file. */
struct tv_ids;
struct tv_ids *tv_ids(const struct tv_list *l);
void tv_ids_free(struct tv_ids *ids);
/* -1: the input is gzip (ask again through gzip). Else the programs kept. */
long tv_guide_filter(int in, const struct tv_ids *ids, time_t now, FILE *out);
struct tv_guide;
struct tv_guide *tv_guide_open(const char *path);
void tv_guide_close(struct tv_guide *g);
/* Titles running and coming; either may come back empty. */
void tv_guide_at(const struct tv_guide *g, const char *id, time_t now, const char **on, const char **next);

#endif
