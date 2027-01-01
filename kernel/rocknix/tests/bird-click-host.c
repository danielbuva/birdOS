// SPDX-License-Identifier: GPL-2.0-or-later
/* bird-click with a card and a clock of our own: what it opens, in what order,
 * what it plays and when it lets go. Also that the kernel structures the two
 * programs write out are the kernel's. */
#include <assert.h>
#include <sound/asound.h>
#include <stdio.h>
#include <stddef.h>
#include <string.h>
#include <sys/ioctl.h>

#include "../stock-root/bird-click.c"

#define SAME(ours, theirs) _Static_assert(sizeof(ours) == sizeof(theirs), #theirs)
SAME(struct mixer_id, struct snd_ctl_elem_id);
SAME(struct mixer_list, struct snd_ctl_elem_list);
SAME(struct mixer_info, struct snd_ctl_elem_info);
SAME(struct mixer_value, struct snd_ctl_elem_value);
SAME(struct hw_params, struct snd_pcm_hw_params);
SAME(struct sw_params, struct snd_pcm_sw_params);
SAME(struct transfer, struct snd_xferi);
SAME(struct card_info, struct snd_ctl_card_info);
#define NUMBER(ours, theirs) _Static_assert(ours == (uint32_t)(theirs), #theirs)
NUMBER(MIXER_LIST, SNDRV_CTL_IOCTL_ELEM_LIST);
NUMBER(MIXER_INFO, SNDRV_CTL_IOCTL_ELEM_INFO);
NUMBER(MIXER_READ, SNDRV_CTL_IOCTL_ELEM_READ);
NUMBER(MIXER_WRITE, SNDRV_CTL_IOCTL_ELEM_WRITE);
NUMBER(CARD_INFO, SNDRV_CTL_IOCTL_CARD_INFO);
NUMBER(PCM_HW_PARAMS, SNDRV_PCM_IOCTL_HW_PARAMS);
NUMBER(PCM_SW_PARAMS, SNDRV_PCM_IOCTL_SW_PARAMS);
NUMBER(PCM_PREPARE, SNDRV_PCM_IOCTL_PREPARE);
NUMBER(PCM_DROP, SNDRV_PCM_IOCTL_DROP);
NUMBER(PCM_WRITE, SNDRV_PCM_IOCTL_WRITEI_FRAMES);
_Static_assert(SNDRV_CTL_ELEM_IFACE_MIXER == 2 && SNDRV_CTL_ELEM_TYPE_ENUMERATED == 3, "mixer words");

/* ---- the card, the folder and the clock ---- */
static char folder[32] = "/birddata/Bird/state";

static const char *sound_setting;
static struct mixer_file stored;
static long stored_bytes;
static unsigned long clock_ms, launch_at;
static struct { unsigned long at; char what; } presses[16];
static unsigned press_count, press_next;
static char order[64];                  /* 'b' bound, 'v' a control set, 'p' PCM open, 'x' PCM closed */
static unsigned loud_periods, periods, sockets, set_values[8], sets, unlinked;
static int busy, waits;                 /* the speaker is somebody else's; writes wait */
static const char *marker = "";         /* what the menu on the screen calls itself */
static struct look_sounds bank;         /* the card's look sounds */
static long bank_bytes;
static int16_t first_sample;
static unsigned long first_loud;

static void note(char what)
{
    size_t n = strlen(order);
    if (n + 1 < sizeof(order) && (!n || order[n - 1] != what))
        order[n] = what;
}

static void press(unsigned long at, char what)
{
    presses[press_count].at = at;
    presses[press_count++].what = what;
}

enum { FOLDER = 3, SETTING_FILE, LEVEL_FILE, SOCKET, CONTROL, PCM_FILE, RUN_FOLDER, MARKER_FILE, BANK_FILE };
static long left[16];

long click_call(long n, long a, long b, long c, long d, long e, long f)
{
    (void)d, (void)e, (void)f;
    switch (n) {
    case SYS_openat: {
        const char *path = (const char *)b;
        if (!strcmp(path, folder)) return FOLDER;
        if (!strcmp(path, "menu-sound")) { left[SETTING_FILE] = 1; return sound_setting ? SETTING_FILE : -2; }
        if (!strcmp(path, "click-level")) { left[LEVEL_FILE] = 1; return stored_bytes ? LEVEL_FILE : -2; }
        if (!strcmp(path, "bird/bird-first-frame-ready")) { left[MARKER_FILE] = 1; return MARKER_FILE; }
        if (!strcmp(path, "menu-sounds")) { left[BANK_FILE] = 1; return bank_bytes ? BANK_FILE : -2; }
        int held = BIRD_CLICK_DEVICE && folder[0] != '/';
        if (!strcmp(path, held ? "snd/controlC0" : "/dev/snd/controlC0")) {
            assert(a == (held ? 0 : HERE));
            return CONTROL;
        }
        if (!strcmp(path, held ? "snd/pcmC0D0p" : "/dev/snd/pcmC0D0p")) {
            assert(a == (held ? 0 : HERE));
            assert(c & NO_WAIT);        /* a busy speaker is never waited for */
            if (busy) return -16;
            note('p');
            return PCM_FILE;
        }
        if (!strcmp(path, folder[0] == '/' ? "/run" : ".")) return RUN_FOLDER;
        return -2;
    }
    case SYS_read: {
        long size = 0;
        if (!left[a]) return 0;
        left[a] = 0;
        if (a == SETTING_FILE) { size = (long)strlen(sound_setting); memcpy((void *)b, sound_setting, (size_t)(size < c ? size : c)); }
        else if (a == MARKER_FILE) { size = (long)strlen(marker); memcpy((void *)b, marker, (size_t)size); }
        else if (a == BANK_FILE) { size = bank_bytes; memcpy((void *)b, &bank, (size_t)size); }
        else { size = stored_bytes; memcpy((void *)b, &stored, (size_t)size); }
        return size < c ? size : c;
    }
    case SYS_fcntl: waits = b == SET_FLAGS && !(c & NO_WAIT); return 0;
    case SYS_close: if (a == PCM_FILE) note('x'); return 0;
    case SYS_socket: sockets++; return SOCKET;
    case SYS_bind: note('b'); return 0;
    case SYS_unlinkat: unlinked += !strcmp((const char *)b, "bird-click.pid"); return 0;
    case SYS_faccessat: return launch_at && clock_ms >= launch_at ? 0 : -2;
    case SYS_clock_gettime: ((long *)b)[0] = (long)(clock_ms / 1000); ((long *)b)[1] = (long)(clock_ms % 1000) * 1000000L; return 0;
    case SYS_recvfrom:
        if (press_next < press_count && presses[press_next].at <= clock_ms) {
            *(char *)b = presses[press_next++].what;
            return 1;
        }
        return -11;
    case 29:
        if ((uint32_t)b == CARD_INFO) { strcpy((char *)((struct card_info *)c)->id, "Codec"); return 0; }
        if ((uint32_t)b == MIXER_WRITE) {
            struct mixer_value *v = (void *)c;
            note('v');
            set_values[sets++ % 8] = (unsigned)v->value.integer[0];
            return 0;
        }
        if ((uint32_t)b == PCM_WRITE) {
            const struct transfer *t = (void *)c;
            const int16_t *s = t->samples;
            int loud = 0;
            for (unsigned long i = 0; i < 2 * t->frames; i++) loud |= s[i] != 0;
            if (loud && !loud_periods) { first_loud = periods; first_sample = s[0] ? s[0] : s[2]; }
            loud_periods += (unsigned)loud;
            periods++;
            clock_ms += 5;
            assert(periods < 4000);
        }
        return 0;
    }
    assert(!"an unexpected call");
    return -1;
}

static void run(const char *setting)
{
    char *arguments[] = { (char *)"bird-click", folder, 0 };
    sound_setting = setting;
    press_next = 0;
    order[0] = 0;
    memset(order, 0, sizeof(order));
    loud_periods = periods = sockets = sets = unlinked = 0;
    waits = 0;
    clock_ms = 1000;
    assert(click_main(2, arguments) == 0);
    assert(unlinked == 1);              /* however it ends, the pid file goes */
}

int main(void)
{
    stored.magic = MIXER_MAGIC;
    stored.count = 1;
    stored.saved[0].type = 2;
    stored.saved[0].count = 2;
    stored.saved[0].value[0] = stored.saved[0].value[1] = 21;
    stored_bytes = 16 + (long)sizeof(struct mixer_saved);

    run("music");
    assert(!sockets && !order[0]);      /* clicks not chosen: nothing is taken */
    run(0);
    assert(!sockets);
    stored_bytes -= 4;
    run("clicks");
    assert(!sockets);                   /* a torn level: silent, not guessed */
    stored_bytes += 4;

    /* A press from before the codec was ready sounds in the first period. */
    press(1000, 'm');
    run("clicks");
    assert(!strcmp(order, "bpvx") && waits);   /* socket, speaker, level, and it let go */
    /* The same from /run, for a start in which /run goes on without us. */
    strcpy(folder, "bird-data/Bird/state");
    press(1000, 'm');
    run("clicks");
    assert(!strcmp(order, "bpvx"));
    strcpy(folder, "/birddata/Bird/state");
    press(1000, 'm');
    run("clicks");
    assert(set_values[0] == 21 && loud_periods && first_loud == 0);
    assert(periods == 1600);            /* nobody asked: 8 s and no more */

    /* The sound service got there first: nothing set, nothing played, gone at once. */
    busy = 1;
    run("clicks");
    assert(!periods && !sets);
    busy = 0;

    /* A game: at once. */
    press_count = 0;
    press(1100, 'g');
    run("both");
    assert(periods == 20 && !loud_periods);

    /* A launch the menu published, without a 'g'. */
    press_count = 0;
    launch_at = 2000;
    run("clicks");
    assert(periods < 240);
    launch_at = 0;

    /* Asked to let go while presses go on: waits for half a second of quiet... */
    press_count = 0;
    press(1150, 'm');
    press(1200, 'r');
    press(1400, 'm');
    press(1700, 's');
    run("clicks");
    assert(clock_ms >= 2200 && clock_ms < 2220);
    /* ...but not for ever. */
    press_count = 0;
    press(1050, 'm');
    press(1100, 'r');
    for (unsigned long t = 1200; t < 4600; t += 300)
        press(t, 'm');
    run("clicks");
    assert(clock_ms >= 4100 && clock_ms < 4200);

    /* A look's own move, only while its menu is the one up, never over 8192. */
    memcpy(bank.magic, "BSOUNDS1", 8);
    strcpy(bank.name, "plain");
    bank.count[0] = 300;
    for (int i = 0; i < 300; i++) bank.samples[i] = 30000;
    bank_bytes = (long)offsetof(struct look_sounds, samples) + 600;
    for (int round = 0; round < 3; round++) {
        marker = round == 1 ? "" : round == 2 ? "plainer\n" : "plain\n";
        press_count = 0;
        press(1000, 'm');
        run("clicks");
        assert(loud_periods && (first_sample == LOOK_PEAK) == (round == 0));
        assert(round || loud_periods == 2);
    }
    marker = "plain\n";
    bank_bytes -= 2;                    /* torn: ours */
    run("clicks");
    assert(first_sample != LOOK_PEAK);

    puts("ok - early clicks: level set before the codec, a waiting press heard, let go for a game");
    return 0;
}
