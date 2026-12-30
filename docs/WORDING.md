# Wording

How we write everything a person reads: screens, the menu, the website and the
public pages. The owner approved the tone on December 26, 2026, and the texts on
the screens, the menu and the website were rewritten to match.

**The test:** a friend holds the handheld and asks "what does this do?". Write
your answer. Resume game, set to the last game: "Opens your last game when you
turn the handheld on."

Nothing playful and nothing clever. A line that tries to charm reads as a riddle.

## Rules

**First, use the established name for every label.** Take the name that phones,
consoles, computers (Windows, macOS, Linux desktops) and RetroArch already use
for the thing, and never a variant of our own. Lay settings out the way they do.

1. **Use whole, ordinary sentences.** Drop words only where a person would in
   speech. "B stop, keeps what is done" is not speech.
2. **Use the words other handhelds and consoles use.** Save, quit, snooze,
   slideshow, box art, stats. Don't invent a phrase for a thing that has a name.
3. **One idea per line.** A note under a setting says what the setting does, or
   what it will cost. Not both squeezed in with a comma.
4. **A button hint is the button, then a verb phrase:** `B SAVE AND QUIT`,
   `A USE IT`, `X STOP`.
5. **Say what happens to the person, not how it works inside.** "Some games may
   stutter", not "games may drop pictures".
6. **No riddles or poetry.** "The door is shut" means "turned off".
7. **A question says what a yes will do,** and the answers name the action.
8. **Say "you" and "your".** No handheld screen names the system.

## Pairs from our own texts

| Before | After |
| --- | --- |
| B STOP, KEEPS WHAT IS DONE | B STOP, SAVE AND QUIT |
| PLUGGING IN SWITCHES IT ON | TURNS ON WHEN YOU PLUG IT IN |
| THE IDLE MENU SLEEPS, NO CABLE | SLEEPS IF LEFT UNPLUGGED |
| HEAVY GAMES MAY DROP PICTURES | SOME GAMES MAY STUTTER |
| THIS PLACE IS FREE | THIS SLOT IS EMPTY |
| START ALL IN TURN | START SLIDESHOW |
| NEXT SONG | NEXT TRACK |
| LEFT RIGHT PICK  UP DOWN CHANGE  B GO BACK | LEFT RIGHT SELECT  UP DOWN GAIN  X RESET  B BACK |
| LEFT RIGHT PICK  UP DOWN CHANGE  B GO BACK (EQ switch) | LEFT RIGHT SELECT  A ON/OFF  X RESET  B BACK |
| NOT NOW (game cannot start) | COULD NOT START GAME |
| Somebody typed five wrong passwords, so the door is shut. | Turned off after five wrong passwords. |

## The website

The landing page's first screen is the model: a normal heading, then one or two
full sentences that say what you get.

1. **A heading names the topic:** Themes, Apps, Saves. Use a question only
   where a visitor would ask it in those words.
2. **Every sentence has a subject and a verb.** Step labels may be short
   commands, such as "Turn off your handheld".
3. **No teasers and no jokes,** and no line that needs the next one to make
   sense.
4. **Use normal words:** transfer, copy, keep, install, back up, preset,
   supported, coming soon.
5. **The device is a "handheld".** A "console" is a system it plays games from.
6. **Read each line aloud.** If you wouldn't say it to a friend who has never
   heard of birdOS, rewrite it.
7. **Facts, numbers and warnings stay as true as they were.** If the new
   sentence doesn't fit, change the layout first.

| Before | After |
| --- | --- |
| We convert your card | Switch without losing your games |
| Whatever system is on it, your games and saves come along. | The installer transfers your games, saves, favorites, box art and music to birdOS. |
| How do you like it? | Home screen, buttons and language |
| Yours | Summary |
| Two buttons keep it. | Press two buttons to save the last 30 seconds of your game as a video. |
| Updates without starting over. | Updates you can undo. |

## American English

Everything people read is in American English: color, favorite, gray, center,
license, catalog, customize, canceled, toward. Dates put the month first:
December 26, 2026, and DEC 26 on the handheld. This covers screens, apps,
themes, pages, the installer, public docs and captions.

Names in code, file names, saved files and settings keys stay as they are, so
nothing saved breaks. So do names that their owners spell the British way.

`python3 -B tools/american.py` lists British spellings and `--fix` rewrites
them. A host test runs it. A name it must leave alone goes in its `NAMES`.

## Room

A menu row holds 18 columns. The note under the list takes two
lines of 30 (`generate-launcher-menu.py` refuses more). An app's help line holds 51 letters.
When a sentence does not fit, change the layout: give it two lines or more
room. Don't clip it or change what it says.

## Changing a text

Other languages are found by the English text, so a changed one shows in English
until its lines are redone: see [LANGUAGES](LANGUAGES.md#adding-a-text).
The welcome's own lines and the box art question are written by hand by their
author; ask before touching them.
