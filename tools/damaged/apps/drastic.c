/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * DraStic's saves (tools/system/drastic-save.c) with a damaged .dsv, a card
 * that fails and power cuts. DraStic itself is what a session does here: it
 * reads the cartridge once, then writes the sectors that changed and the end
 * of the file. */
#include "card.h"
#include <dlfcn.h>
FILE *__wrap_fopen(const char *, const char *);
static size_t plain_fread(void *to, size_t size, size_t count, FILE *file) { return (fread)(to, size, count, file); }
static int plain_fclose(FILE *file) { return (fclose)(file); }
static void *libc_function(void *unused, const char *name)
{
    return !strcmp(name, "fopen") ? (void *)__wrap_fopen : !strcmp(name, "fread") ? (void *)plain_fread :
           !strcmp(name, "fclose") ? (void *)plain_fclose : (dlsym)(RTLD_NEXT, name);
}
#define dlsym libc_function
#define fopen ds_fopen
#define fopen64 ds_fopen64
#define fread ds_fread
#define __fread_chk ds_fread_chk
#define fclose ds_fclose
#define uncompress ds_uncompress
#include "../../system/drastic-save.c"

enum { CART = 8192, WHOLE = CART + FOOTER, CHANGES = 3 };
#define FOLDER "/storage/roms/NDS/backup"
#define SAVE FOLDER "/Game.dsv"

static void footer(uint8_t *to)
{
    memset(to, 7, FOOTER);
    memcpy(to + FOOTER - 16, "|-DESMUME SAVE-|", 16);
}

/* 0: every write was taken, 1: one wasn't, 2: the save could not be read. A save
 * that is shorter than the cartridge is no such one: the game can always save again. */
static int session(void *unused)
{
    static uint8_t cart[CART];
    uint8_t sector[512], end[FOOTER];
    int result = 0;
    setenv("INVOCATION_ID", "0123456789abcdef0123456789abcdef", 1);
    FILE *f = ds_fopen(SAVE, "rb");
    if (f) {
        result = ds_fread(cart, CART, 1, f) == 1 ? 0 : 2;
        ds_fclose(f);
    } else if (!(f = ds_fopen(SAVE, "rb+")) && (f = ds_fopen(SAVE, "wb"))) {
        ds_fclose(f);       /* the way a first save goes */
        if (!(f = ds_fopen(SAVE, "rb+")))
            return 1;
        for (int i = 0; i < CART; i += 512)
            fwrite(cart + i, 512, 1, f);
        footer(end);
        fwrite(end, FOOTER, 1, f);
        if (ds_fclose(f))
            result = 1;
    } else if (f)
        ds_fclose(f);
    footer(end);
    for (int i = 0; i < CHANGES; i++) {
        memset(sector, 0xc0 + i, sizeof(sector));
        if (!(f = ds_fopen(SAVE, "rb+")))
            return 1;
        fseek(f, 512 * (i + 1), SEEK_SET);
        bool ok = fwrite(sector, sizeof(sector), 1, f) == 1;
        fseek(f, CART, SEEK_SET);
        ok = fwrite(end, FOOTER, 1, f) == 1 && ok;
        if (ds_fclose(f) || !ok)
            result = result ? result : 1;
        else if (result == 1)
            result = 0;     /* what was refused goes with the next one */
    }
    return result;
}

static bool somewhere(const uint8_t *bytes, size_t n)
{
    static const char *const names[] = { SAVE, SAVE ".damaged", SAVE ".damaged2", SAVE ".damaged3" };
    for (int i = 0; i < 4; i++)
        if (card_is(names[i], bytes, n))
            return true;
    return false;
}

static void one_case(void)
{
    static uint8_t old[WHOLE];
    for (int i = 0; i < CART; i++)
        old[i] = (uint8_t)(i % 7 ? i >> 5 : chance(256));
    footer(old + CART);
    enum damage how = chance(DAMAGES);
    size_t size, now_size = 0;
    uint8_t *bytes = damaged(old, WHOLE, how, &size);
    bool there = chance(8), earlier = !chance(6);
    /* What a cut leaves on exFAT: the whole length, and zeros from some place on. */
    if (!chance(4)) {
        size_t from = chance(WHOLE);
        free(bytes);
        bytes = damaged(old, WHOLE, INTACT, &size);
        memset(bytes + from, 0, WHOLE - from);
        how = ZERO_BLOCK;
    }
    card_put_folder(FOLDER);
    card_put_folder("/run/bird");
    if (there)
        card_put(SAVE, bytes, size);
    if (earlier)
        card_put_text(SAVE ".damaged", "an earlier one\n");
    if (chance(2)) {
        card.fault = READ_FAILS + chance(5);
        card.at = 1 + (int)chance(30);
        card.on = card.fault != POWER_CUT && chance(2);
    }
    enum fault fault = card.fault;
    doing("%s, %s, fault %d at call %d%s", there ? "a save" : "no save", damage_names[how], card.fault, card.at, card.on ? " and on" : "");
    int result = in_child(session, NULL);
    card.fault = NO_FAULT;
    uint8_t *now = (uint8_t *)card_get(SAVE, &now_size);
    bool good = size >= 16 && !memcmp(bytes + size - 16, "|-DESMUME SAVE-|", 16);
    if (there && !now)
        bad("the save is gone");
    if (now && !(there && now_size == size && !memcmp(now, bytes, size))) {     /* written */
        if (now_size < WHOLE || memcmp(now + CART + FOOTER - 16, "|-DESMUME SAVE-|", 16))
            bad("half a save was written");
        bool ended = size >= WHOLE && !memcmp(bytes + WHOLE - 16, "|-DESMUME SAVE-|", 16);     /* where DraStic has it */
        if (there && !ended && size && !somewhere(bytes, size))
            bad("a damaged save is gone");
    }
    if (there && result == 2 && !(now_size == size && !memcmp(now, bytes, size)))
        bad("a save that couldn't be read was replaced");
    if (!result) {
        for (int i = 0; now && i < CHANGES; i++)
            if (now_size < WHOLE || now[512 * (i + 1)] != 0xc0 + i)
                bad("said saved and is not");
        if (!now)
            bad("said saved and there is none");
        /* What was left of a save goes on, and the rest of the chip is empty. */
        size_t left = good && size >= 512 + FOOTER && size < CART ? size - FOOTER : size;
        bool begun = !there || size < 512;
        for (size_t i = 0; now && now_size >= WHOLE && i < CART; i++)
            if ((i < 512 || i >= 512 * (CHANGES + 1)) && now[i] != (begun ? 0 : i < left ? bytes[i] : 0xff))
                bad("what was left of the save is lost");
    }
    if (result && fault == NO_FAULT)
        bad("refused without a reason");
    if (earlier && !card_is(SAVE ".damaged", "an earlier one\n", 15))
        bad("an earlier damaged save was replaced");
    free(now), free(bytes);
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
