/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Writes a page that the menu shows as its own (bird-page.h): the programs behind
 * Wi-Fi, Bluetooth, Profiles and Multiplayer include this after bird-words.h. Plain
 * C without a library. Text is English or a name in UTF-8; it goes out in the
 * person's language and in the menu's letters, which are capitals. */
#ifndef BIRD_PAGE_OUT_H
#define BIRD_PAGE_OUT_H

#define PAGE_OUT_FILE "/run/bird/page"
#define PAGE_OUT_TEMP PAGE_OUT_FILE ".new"
#define PAGE_OUT_SOCKET "bird-page-"         /* and the page's name: its presses come here */
#define PAGE_OUT_MENU "bird-menu-level"      /* "Page" goes there */
#include "bird-page-radio.h"
#define PAGE_OUT_BYTES 12287U
#define PAGE_OUT_ROWS 48
#define PAGE_OUT_WIDE 18U                    /* letters a row holds */

enum { PAGE_HEADING = 1, PAGE_MUTED = 2, PAGE_CHANGES = 4, PAGE_SMALL = 8, PAGE_SELECT = 16 };

struct page_out {
    unsigned length;
    int rows;
    char text[PAGE_OUT_BYTES + 1];
};

static void page_out_byte(struct page_out *page, char c) {
    if (page->length < PAGE_OUT_BYTES) page->text[page->length++] = c;
}

static u32 page_out_capital(u32 c) {
    if ((c >= 'a' && c <= 'z') || (c >= 0xe0U && c < 0xffU && c != 0xf7U) ||
        (c >= 0x430U && c < 0x450U)) return c - 0x20U;
    return c == 0x451U ? 0x401U : c;
}

/* One character in the menu's letters: generate-launcher-menu.py, ACCENTED and
 * menu_block(). */
static void page_out_letter(struct page_out *page, u32 c) {
    static const unsigned short marked[] = {
        0xc1, 0xc0, 0xc2, 0xc3, 0xc9, 0xca, 0xcd, 0xd3, 0xd4, 0xd5, 0xda, 0xd1, 0xc7,
        0xc8, 0xcc, 0xd2, 0xd9, 0xc4, 0xd6, 0xdc, 0xcb, 0xce, 0xcf, 0xdb};
    static const unsigned short like[] = {0x410, 0x412, 0x415, 0x41a, 0x41c, 0x41d,
                                          0x41e, 0x420, 0x421, 0x422, 0x425};
    static const char letters[] = "MENU LETTERS";
    const char *all;
    u32 narrow = 0U, wide = 0U;
    c = page_out_capital(c);
    if (c >= 0x20U && c < 0x60U) {
        page_out_byte(page, (char)c);
        return;
    }
    for (u32 i = 0U; i < sizeof(marked) / sizeof(marked[0]); i++)
        if (marked[i] == c) {
            page_out_byte(page, (char)('a' + i));
            return;
        }
    for (u32 i = 0U; i < sizeof(like) / sizeof(like[0]); i++)
        if (like[i] == c) {
            page_out_byte(page, "ABEKMHOPCTX"[i]);
            return;
        }
    /* The letters this language's menu brought, in the order of their codes. */
    all = words_of(letters);
    if (all != letters)
        while (*all) {
            u32 own = words_decode(&all);
            if (own >= 0x3000U) {
                if (own == c) {
                    page_out_byte(page, (char)(narrow + 1U + wide / 128U));
                    page_out_byte(page, (char)(0x80U + wide % 128U));
                    return;
                }
                wide++;
            } else {
                narrow++;
                if (own == c) {
                    page_out_byte(page, (char)narrow);
                    return;
                }
            }
        }
    if (c >= 0xc0U && c < 0x100U) c = (u32)words_base[c - 0xc0U];
    else c = words_plain(c);
    page_out_byte(page, (char)page_out_capital(c));
}

/* As it is, without looking for a translation: a name. */
static void page_out_name(struct page_out *page, const char *text) {
    while (*text) page_out_letter(page, words_decode(&text));
}

static void page_out_text(struct page_out *page, const char *text) {
    if (text && *text) page_out_name(page, words_of(text));
}

static void page_out_plain(struct page_out *page, const char *text) {
    while (*text) page_out_byte(page, *text++);
}

static void page_out_end(struct page_out *page) { page_out_byte(page, 0); }

/* flags: b, B is this program's; e, it wants its screen; q, it has ended. */
static __attribute__((unused)) void page_out_start(struct page_out *page, const char *name,
                                                   const char *flags, const char *note) {
    page->length = 0U;
    page->rows = 0;
    page_out_plain(page, name);
    page_out_end(page);
    page_out_plain(page, flags);
    page_out_end(page);
    page_out_text(page, note);
    page_out_end(page);
}

/* id comes back with a press on this row: up to 15 letters. A label that is a
 * name (own) is not looked up. a and x: what the buttons do, or 0. */
static __attribute__((unused)) void page_out_row(struct page_out *page, int flags, int bars,
                                                 const char *id, const char *label, int own,
                                                 const char *value, const char *a, const char *x,
                                                 const char *note) {
    unsigned at, end;
    if (page->rows == PAGE_OUT_ROWS || page->length > PAGE_OUT_BYTES - 1024U) return;
    page->rows++;
    page_out_byte(page, (char)('@' + flags));
    page_out_byte(page, (char)('0' + bars));
    page_out_plain(page, id);
    page_out_end(page);
    at = page->length;
    if (own) page_out_name(page, label);
    else page_out_text(page, label);
    end = page->length;
    if (value && *value) {
        page_out_plain(page, "  ");
        page_out_text(page, value);
    }
    page_out_end(page);
    while (at < end) page_out_byte(page, page->text[at++]);
    page_out_end(page);
    page_out_text(page, a);
    page_out_end(page);
    page_out_text(page, x);
    page_out_end(page);
    page_out_text(page, note);
    page_out_end(page);
}

/* Letters of a text that one line of small print holds, up to a space. */
#define PAGE_OUT_LINE 28

/* Text as rows of small print the highlight passes. */
static __attribute__((unused)) void page_out_lines(struct page_out *page, const char *english) {
    const char *at = words_of(english);
    while (*at) {
        const char *from = at, *cut = 0, *next = at;
        char line[4 * PAGE_OUT_LINE + 4];
        int cells = 0, length = 0;
        while (*next) {
            const char *before = next;
            u32 c = words_decode(&next);
            cells += words_columns(c);
            if (cells > PAGE_OUT_LINE) {
                next = before;
                break;
            }
            /* After a space, or between wide characters. */
            if (c == ' ') cut = before;
            else if (words_columns(c) == 2) cut = next;
        }
        if (!*next || !cut) cut = next;
        while (from < cut && length < (int)sizeof(line) - 1) line[length++] = *from++;
        line[length] = 0;
        page_out_row(page, PAGE_HEADING, 0, "", line, 1, 0, 0, 0, 0);
        at = cut;
        while (*at == ' ') at++;
    }
}
#endif
