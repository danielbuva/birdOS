/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * A PSP game's save of several files as PPSSPP writes it with
 * tools/system/bird-psp.h. psp.c has the card and the cases. */
#define BIRD_NOTE_PATIENCE 0
#include "bird-psp.h"

/* All files of one save hold the same byte, `mark`. */
extern "C" int psp_saves(const char *saves, int mark)
{
    static const struct { const char *name; size_t size; } files[] = {
        { "PARAM.SFO", 700 }, { "ICON0.PNG", 5000 }, { "DATA.BIN", 3000 }, { "EMPTY", 0 } };
    BirdSaveFiles save(saves, "GAME01");
    for (auto &file : files) {
        const std::string data(file.size, (char)mark);
        save.Add(file.name, (const uint8_t *)data.data(), data.size());
    }
    return save.Publish();
}

extern "C" int psp_starts(const char *saves) { return BirdFinishSave(saves); }
