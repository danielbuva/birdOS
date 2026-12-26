/* Made by cards.py from cards.tsv and talk.tsv. Don't edit. */
static const struct card_line can_lines[] = {
    { "", "SWITCH OFF MID-GAME, GO ON LATER" },
    { "", "FIND ANY GAME BY NAME" },
    { "", "PLAY YOUR MUSIC AND FILMS" },
    { "books", "READ BOOKS IN BED" },
    { "", "SHARE IT, EACH WITH THEIR OWN SAVES" },
    { "", "PUT YOUR PICTURE BEHIND THE MENU" },
    { "wifi-update", "GET NEW VERSIONS OVER WI-FI" },
};
static const struct card_line new_lines[] = {
    { "", "IT MAY RESTART BY ITSELF" },
    { "", "SOME SYSTEMS WERE NEVER TRIED" },
    { "", "A FEW GAMES FAIL TO RESUME" },
    { "wifi", "WI-FI IS BARELY TESTED" },
    { "bluetooth", "BLUETOOTH PADS MAY NOT CONNECT" },
    { "", "NOTHING SHOWS ON A TV YET" },
};
static const struct card_line foot_lines[] = {
    { "", "SAVE IN THE GAME, AND KEEP A COPY" },
};
#define TRAIL_WIFI "MANAGE > NETWORK > WI-FI"
#define TRAIL_SHARING "MANAGE > NETWORK > FILE SHARING"
#define TRAIL_STORE "MANAGE > SOFTWARE > APPLICATIONS"
#define SAY_HELLO "Oh, hi! I'm %s, and this is birdOS."
#define SAY_TRY "Press (M) for a second. I'll wait."
#define SAY_SEEN "See? The quick stuff lives there."
#define SAY_HOME "In a game, Select and Start bring you back to me."
#define SAY_OFF "Done playing? Just switch me off. I'll remember where you were."
#define SAY_MEDIA "I do music and films, too."
#define SAY_MEDIA_BOOKS "I can do music, films and bedtime books, too."
#define SAY_WIFI "Want to connect to Wi-Fi? It's still new, so be patient."
#define SAY_YES "Yes"
#define SAY_NO "No"
#define SAY_ONLINE "We're online! Nice one."
#define SAY_OFFLINE "No luck this time. It's under %s whenever you like."
#define SAY_NO_WIFI "No worries. It's under %s when you want it."
#define SAY_PICTURES "Shall I find pictures for new games, whenever Wi-Fi is on?"
#define SAY_STORE_WIFI "There's an app store under %s. Apps come over Wi-Fi."
#define SAY_STORE_CARD "There's an app store under %s. Put apps at the top of my games drive."
#define SAY_EGG "Honestly? I'm fresh out of the egg, so I might restart on you."
#define SAY_SAVE "So save inside your games too, okay?"
#define SAY_CHILD "Is this for a little one? Hold L1 L2 R1 R2 and press Select."
#define SAY_GAMES "Ooh, you've got games on me already!"
#define SAY_NO_GAMES "I don't see any games yet, here's how to add them:"
#define SAY_STEP_OUT "Switch me off and take out my card"
#define SAY_STEP_PUT "Put the card in your computer"
#define SAY_STEP_COPY "Copy your games to BIRD-DATA/ROMS"
#define SAY_STEP_BACK "Card back in, switch me on"
#define SAY_OR_WIFI "Or send them over Wi-Fi, from"
#define SAY_BYE "Have fun!"
