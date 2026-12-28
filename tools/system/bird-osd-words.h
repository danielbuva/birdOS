// SPDX-License-Identifier: GPL-3.0-or-later
/* The messages over a game that are ours to word, so that each language can
 * have them: tools/words.py reads every text of this file, and
 * launcher/screen-text/<code>.tsv translates it. The RetroArch we build pushes
 * the first ones (bird-message.patch). The others are written where they are
 * sent, in the same words. */
#ifndef BIRD_OSD_WORDS_H
#define BIRD_OSD_WORDS_H
/* A slot's number goes behind the two that end in "slot". */
#define BIRD_SAID_SAVED "State saved"
#define BIRD_SAID_SAVED_SLOT "State saved to slot"
#define BIRD_SAID_LOADED "State loaded"
#define BIRD_SAID_LOADED_SLOT "State loaded from slot"
#define BIRD_SAID_SAVE_FAILED "Couldn't save the state"
#define BIRD_SAID_LOAD_FAILED "Couldn't load the state"
/* The achievement's own name is on the next line. */
#define BIRD_SAID_ACHIEVEMENT "Achievement unlocked"

/* launcher/bird-powerstate.c, command.c, save.c */
#define BIRD_SAID_BATTERY "Battery low. Plug in."
#define BIRD_SAID_CARD_UNREAD "The card couldn't be read. The state wasn't saved."
#define BIRD_SAID_SAVE_UNREAD "The battery save couldn't be read. This session won't be saved."
#endif
