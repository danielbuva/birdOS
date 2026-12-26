/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Every line about pictures that come by themselves, in one place. Placeholders:
 * dani writes the final words closer to the release. Change them here only.
 * Buttons stand as "A YES   B NO", three spaces apart. */
#ifndef BIRD_AUTO_WORDS_H
#define BIRD_AUTO_WORDS_H

/* Tangi's question in the welcome (apps/welcome). Yes and No are its own. */
#define SAY_PICTURES "Shall I find pictures for new games, whenever Wi-Fi is on?"

/* The question for who was not asked there. */
#define ASK_TITLE "PICTURES FOR YOUR GAMES"
#define ASK_LINE_1 "Get pictures for new"
#define ASK_LINE_2 "games by themselves?"
#define ASK_NOTE_1 "Only while Wi-Fi is on anyway."
#define ASK_NOTE_2 "Never while you play."
#define ASK_BUTTONS "A YES   B NO"

/* The setting, on the Scraper's screen: each help line whole, because a line is
 * translated as one text (tools/words.py). */
#define HELP_ON "Y AUTO PICTURES: ON   B BACK"
#define HELP_OFF "Y AUTO PICTURES: OFF   B BACK"
#define HELP_SHOW_ON "X SHOW THEM   Y AUTO PICTURES: ON   B BACK"
#define HELP_SHOW_OFF "X SHOW THEM   Y AUTO PICTURES: OFF   B BACK"
#define HELP_STOP_ON "Y AUTO PICTURES: ON   B STOP, KEEPS WHAT IS DONE"
#define HELP_STOP_OFF "Y AUTO PICTURES: OFF   B STOP, KEEPS WHAT IS DONE"
#define AUTO_NEW_GAMES "New games get theirs while Wi-Fi is on."

/* A second picture for each game, on its page (Select on the game). */
#define SHOTS_ON "SELECT SCREENSHOTS: ON"
#define SHOTS_OFF "SELECT SCREENSHOTS: OFF"
#endif
