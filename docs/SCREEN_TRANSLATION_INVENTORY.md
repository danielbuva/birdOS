# E10 — Translation key inventory

**Analysis, 2026-12-30.** The port comparison reads immutable owner
head `201363135f5c3b61d99ad53264c19f029687a786` without attempting
the unresolved merge. It is not a claim of complete language coverage.
No translation, theme, renderer or production code was changed.

Run `python3 -B kernel/rocknix/tests/audit-screen-translation-keys.py`
on a checkout, or pass `--ref 20136313` for the existing local port
snapshot. The scanner checks the nine TSV key sets, exact common-text
exceptions and declared page phrases. It recognizes direct string
literal arguments (including adjacent C string literals) to known
translation/render calls, skips C comments, and distinguishes menu
and screen dictionaries. This is conservative: format construction,
indirect tables, Python screen calls, generated strings, concatenated
variables and dynamic app titles need separate review. It reports
candidate missing translations and exact-substring absence only; a
key can be intentionally shared, an icon, a demo, or constructed at
runtime. No removal follows from these results.

| Snapshot | Screen key union | Menu key union | Direct literal candidates | Missing-language candidates | No exact source occurrence candidates |
|---|---:|---:|---:|---:|---:|
| Port owner 20136313 | 1412 | 353 | 388 | 30 | 48 |
| Review branch before this doc | 1413 | 361 | 388 | 30 | 48 |

Both snapshots have 174 declared page phrases and 188 common-text
exception lines. Seven screen dictionaries have a 60-key union
difference; Spanish has the complete union and Portuguese lacks one.
This does not mean those English strings should all be translated
without checking the welcome and review context. Menu dictionary
differences may be contextual overrides rather than missing required
generic keys. The generator's existing contract is not weakened.

## Exact union differences at the port head

Grouped by the languages lacking a particular key; includes all
keys in the union, whether or not the source scan reaches them.

### Screen dictionaries

**de, fr, it, ja, ko, ru, zh** (59 entries):

- ' CHARACTER'
- ' CHARACTERS'
- 'A ANSWER  B BACK  SELECT + START SKIP INTRODUCTION'
- 'A DONE  B BACK'
- 'A FEW GAMES FAIL TO RESUME'
- 'A NEXT  B BACK'
- 'A NEXT  B BACK  SELECT + START SKIP INTRODUCTION'
- 'A NEXT  SELECT + START SKIP INTRODUCTION'
- 'BLUETOOTH PADS MAY NOT CONNECT'
- 'BRIGHTNESS'
- 'Card back in, switch me on'
- 'Copy your games to BIRD-DATA/ROMS'
- "Done playing? Just switch me off. I'll remember where you were."
- 'FIND ANY GAME BY NAME'
- 'GAME DID NOT START'
- 'GET NEW VERSIONS OVER WI-FI'
- 'Have fun!'
- "Honestly? I'm fresh out of the egg, so I might restart on you."
- 'I can do music, films and bedtime books, too.'
- 'I do music and films, too.'
- "I don't see any games yet, here's how to add them:"
- 'IT MAY RESTART BY ITSELF'
- 'In a game, Select and Start bring you back to me.'
- 'Is this for a little one? Hold L1 L2 R1 R2 and press Select.'
- 'Its file may be damaged, or be of a kind this system cannot read.'
- 'NETWORK / WI-FI'
- 'NOTHING SHOWS ON A TV YET'
- 'No'
- "No luck this time. It's under %s whenever you like."
- "No worries. It's under %s when you want it."
- "Oh, hi! I'm %s, and this is birdOS."
- "Ooh, you've got games on me already!"
- 'Or send them over Wi-Fi, from'
- 'PLAY YOUR MUSIC AND FILMS'
- 'PUT YOUR PICTURE BEHIND THE MENU'
- "Press (M) for a second. I'll wait."
- 'Put the card in your computer'
- 'RANDOM GAME'
- 'READ BOOKS IN BED'
- 'SAVE IN THE GAME, AND KEEP A COPY'
- 'SEARCH'
- 'SETTINGS'
- 'SETTINGS > NETWORK > FILE SHARING'
- 'SETTINGS > NETWORK > WI-FI'
- 'SHARE IT, EACH WITH THEIR OWN SAVES'
- 'SOME SYSTEMS WERE NEVER TRIED'
- 'STILL BEING TESTED'
- 'SWITCH OFF MID-GAME, GO ON LATER'
- 'See? The quick stuff lives there.'
- 'So save inside your games too, okay?'
- 'Switch me off and take out my card'
- "There's an app store under %s. Apps come over Wi-Fi."
- "There's an app store under %s. Put apps at the top of my games drive."
- 'These work after our chat.'
- 'WHAT YOU CAN DO'
- 'WI-FI IS BARELY TESTED'
- "Want to connect to Wi-Fi? It's still new, so be patient."
- "We're online! Nice one."
- 'Yes'

**de, fr, it, ja, ko, pt, ru, zh** (1 entries):

- 'MENU'

### Menu dictionaries

**es, ja, ko, pt** (1 entries):

- 'STYLE'

**es, fr, it, ja, ko, pt, zh** (1 entries):

- 'manage.controls.color:COLOR'

**de, fr, it, ru, zh** (1 entries):

- 'manage.controls.style:STYLE'

## Direct/page missing-language candidates (port head)

- '.. > ' (de,es,fr,it,ja,ko,pt,ru,zh): `apps/files/files.c:660`
- '64 notes is the most for one game. Delete one first.' (de,es,fr,it,ja,ko,pt,ru,zh): `apps/notes/notes.c:224`
- '>' (de,es,fr,it,ja,ko,pt,ru,zh): `apps/welcome/welcome.c:157, apps/welcome/welcome.c:542`
- '?' (de,es,fr,it,ja,ko,pt,ru,zh): `apps/photos/photos.c:484`
- 'APP KIT / DEMO' (de,es,fr,it,ja,ko,pt,ru,zh): `apps/kit/demo.c:16`
- 'Add a link, or copy your channel list (.m3u) to MEDIA/WATCH/TV on the card.' (de,es,fr,it,ja,ko,pt,ru,zh): `apps/tv/app.c:1692`
- "Couldn't save the link" (de,es,fr,it,ja,ko,pt,ru,zh): `apps/tv/app.c:1363`
- 'Delete Mario.gb?' (de,es,fr,it,ja,ko,pt,ru,zh): `apps/kit/demo.c:41`
- 'FILE TRANSFER' (de,es,fr,it,ja,ko,pt,ru,zh): `apps/kit/demo.c:47`
- 'Guide' (de,es,fr,it,ja,ko,pt,ru,zh): `apps/guide/guide-find.h:108, apps/guide/guide-find.h:149, apps/guide/guide-find.h:188`
- "Its save stays. This can't be undone." (de,es,fr,it,ja,ko,pt,ru,zh): `apps/kit/demo.c:41`
- 'NEXT: %s' (de,es,fr,it,ja,ko,pt,ru,zh): `apps/tv/app.c:783`
- 'NO SONGS. COPY MUSIC TO LISTEN.' (de,es,fr,it,ja,ko,pt,ru,zh): `apps/warbler-deck/deck.c:720`
- 'NOTHING WAS CHANGED.' (de,es,fr,it,ja,ko,pt,ru,zh): `apps/playtime/code.h:46`
- 'New looks: copy a .wsz skin to LISTEN/Warbler.' (de,es,fr,it,ja,ko,pt,ru,zh): `apps/warbler-deck/deck.c:759`
- 'PRESS 4 BUTTONS   SELECT BACK' (de,es,fr,it,ja,ko,pt,ru,zh): `apps/playtime/code.h:11`
- 'PRESS START TO SEE THE BUTTONS' (de,es,fr,it,ja,ko,pt,ru,zh): `apps/warbler-deck/deck.c:709`
- 'Plays the music in your LISTEN folder.' (de,es,fr,it,ja,ko,pt,ru,zh): `apps/warbler-deck/deck.c:756`
- 'REMOVE THIS LINK?' (de,es,fr,it,ja,ko,pt,ru,zh): `apps/tv/app.c:1488`
- 'TEXT' (de,es,fr,it,ja,ko,pt,ru,zh): `apps/kit/demo.c:55`
- 'THE PLAYER DID NOT START.' (de,es,fr,it,ja,ko,pt,ru,zh): `apps/warbler-deck/deck.c:1066`
- 'THE PLAYER STOPPED.' (de,es,fr,it,ja,ko,pt,ru,zh): `apps/warbler-deck/deck.c:1094`
- "That isn't a web address. It starts with http." (de,es,fr,it,ja,ko,pt,ru,zh): `apps/tv/app.c:1357`
- "This file can't be shown." (de,es,fr,it,ja,ko,pt,ru,zh): `apps/guide/guide-pages.h:219`
- "This page can't be shown." (de,es,fr,it,ja,ko,pt,ru,zh): `apps/guide/guide-pages.h:331`
- 'VULKAN' (de,es,fr,it,ja,ko,pt,ru,zh): `apps/vulkan/page.c:352`
- 'WARBLER DECK' (de,es,fr,it,ja,ko,pt,ru,zh): `apps/warbler-deck/deck.c:1066, apps/warbler-deck/deck.c:1094, apps/warbler-deck/deck.c:755`
- 'WRONG CODE' (de,es,fr,it,ja,ko,pt,ru,zh): `apps/playtime/code.h:46`
- '^' (de,es,fr,it,ja,ko,pt,ru,zh): `apps/game-menu/game-menu.c:484`
- 'v' (de,es,fr,it,ja,ko,pt,ru,zh): `apps/game-menu/game-menu.c:486`

## No exact source occurrence candidates (port head)

These 48 keys need manual ownership/dynamic-template review. They are not a delete list.

- '%d MARKED'
- 'A CHANGE  X NONE  Y RESET  B BACK'
- 'A CHOOSE   '
- 'A CHOOSE   B BACK'
- 'A CHOOSE   B BACK TO THE MENU'
- 'A CHOOSE   X FORGET   B BACK'
- 'A CHOOSE CONSOLE   B BACK'
- 'A DARK GRAY FRAME'
- 'A FORGET   B KEEP'
- "A FRAME IN THE CONSOLE'S COLOR"
- 'A FRAME OR EFFECT FOR ONE GAME'
- 'A OPEN   X MORE   Y MARK   B BACK'
- 'A PLAY   X CHANGE   B BACK'
- 'A RESUME   Y RESET   B BACK'
- 'A SAVE   B CANCEL   ARROWS CHANGE'
- 'A START   ARROWS CHANGE   B BACK'
- 'A START   B BACK'
- 'A ZOOM  ARROWS MOVE  Y ROTATE  X HIDE THIS  B FIT'
- 'A ZOOM  ARROWS NEXT  Y ROTATE  X HIDE THIS  B BACK'
- 'A game is still saving. Try again in a moment.'
- 'ADD IT IN SOFTWARE UPDATE.'
- 'ARROWS MOVE   A TODAY   Y WEEK   B BACK'
- 'AT THE LIMIT'
- 'B TURN OFF'
- 'CLOSE THIS SCREEN AND OPEN IT AGAIN'
- "Couldn't connect to the saved Wi-Fi network. Make sure it's in range and turned on."
- 'HOURS: 0 TO 23'
- 'HOURS: 1 TO 12'
- 'L2 R2 SEEK  Y SWITCH AUDIO  X CLOSE  B BACK'
- 'NETWORK / WI-FI'
- 'NEXT SONG'
- 'NO FRAME'
- 'NOTHING SAVED HERE'
- 'ONE GAME: %s'
- 'RADIO / STYLE'
- 'RINGS WITH LID CLOSED AND WHEN TURNED OFF'
- 'SCREEN LIMITS'
- 'SCREEN TIME A DAY'
- 'SEND FROM YOUR PHONE'
- 'SHOW SPEED'
- 'SOFTWARE UPDATE'
- 'STICK MOVE  DPAD CORNER  L1 R1 SIZE  A PAUSE'
- 'Smaller or larger text'
- 'TEXT SIZE'
- 'The list of games is missing.'
- "They get a place of their own on this handheld, with their saves and save states. Nobody else's change."
- 'WI-FI STAYS ON UNTIL YOU TURN IT OFF'
- 'WRITE A NOTE'

## Review checkout differences

Direct/page key-language candidates and unseen key sets are identical; only source line positions can differ.

**Needs owner review:** canonical port merge, classify semantic strings vs icons/demo/shared names, translate approved keys and measure actual native screens before changing a dictionary. The remaining E6–E9 coverage still needs its canonical audit interface.
