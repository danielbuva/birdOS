/* The audio session's names, priorities and saved volume (bird-audio.h). */
#include <assert.h>
#include <math.h>
#include "bird-audio.h"

/* best_node in bird-audio.c, over the outputs a card and a headset make. */
struct output { const char *name; int priority; bool hdmi, unplugged; };

static const char *pick(const struct output *o, size_t n, bool tv, const char *wanted)
{
    const struct output *best = NULL;
    for (size_t i = 0; i < n; i++) {
        if (!bird_output_usable(o[i].hdmi, tv, o[i].unplugged))
            continue;
        if (wanted && !strcmp(o[i].name, wanted))
            return o[i].name;
        if (bird_output_better(o[i].priority, best != NULL, best ? best->priority : 0))
            best = &o[i];
    }
    return best ? best->name : NULL;
}

static int saved(const char *text)
{
    FILE *f = fopen("system.cfg", "w");
    assert(f && fputs(text, f) >= 0 && !fclose(f));
    return bird_saved_volume("system.cfg");
}

int main(void)
{
    char s[256];
    uint32_t failures = 0;
    for (uint32_t ms = 10; ms <= 5120; ms *= 2)
        assert(bird_retry_ms(&failures) == ms);
    assert(!bird_retry_ms(&failures) && failures > BIRD_START_RETRIES);
    assert(!bird_retry_ms(&failures) && failures == BIRD_START_RETRIES + 1);
    failures = 0;
    assert(bird_retry_ms(&failures) == 10);
    /* bird-volume.sh's precedence, last value per key, and its default. */
    assert(bird_saved_volume("missing") == 50);
    assert(saved("") == 50);
    assert(saved("audio.volume=70\n") == 70);
    assert(saved("audio.volume=70\naudio.volume=35") == 35);
    assert(saved("global.audio.volume=10\naudio.volume=70\nsystem.audio.volume=20\n") == 20);
    assert(saved("global.audio.volume=10\naudio.volume=\n") == 10);
    assert(saved("audio.volume=0\n") == 0 && saved("audio.volume=100\n") == 100);
    assert(saved("audio.volume=007\n") == 7);
    assert(saved("audio.volume=101\n") == 50 && saved("audio.volume=-1\n") == 50);
    assert(saved("audio.volume=loud\n") == 50 && saved("audio.volume=9999999999\n") == 50);
    assert(saved("my.audio.volume=5\n") == 50);

    assert(bird_level(0) == 0 && bird_level(100) == 1);
    for (int p = 1; p <= 100; p++) {
        /* What Pulse reports for the level is exactly pactl's step. */
        long step = lround(cbrt(bird_level(p)) * 65536);
        assert(labs(step - p * 65536L / 100) <= 1 && bird_level(p) > bird_level(p - 1));
    }

    bird_card_name(s, sizeof(s), "platform-5096000.codec", 1);
    assert(!strcmp(s, BIRD_CODEC_CARD));
    bird_node_name(s, sizeof(s), false, BIRD_CODEC_CARD, "stereo-fallback");
    assert(!strcmp(s, "alsa_output.platform-5096000.codec.stereo-fallback"));
    bird_card_name(s, sizeof(s), "usb-Some Maker: DAC-00", 2);
    assert(!strcmp(s, "alsa_card.usb-Some_Maker__DAC-00.2"));
    bird_node_name(s, sizeof(s), true, s, "analog-stereo");
    assert(strstr(s, "alsa_input.") == s);
    bird_text(s, sizeof(s), "USB: Audio");
    assert(!strcmp(s, "USB  Audio"));

    assert(bird_priority(false, 0, "stereo-fallback") == 1000);
    assert(bird_priority(false, 0, "analog-stereo") > bird_priority(false, 0, "stereo-fallback"));
    assert(bird_priority(true, 0, "analog-stereo") == 2009);
    assert(bird_priority(false, 3, "hdmi-stereo") == 696);

    /* An attached TV beats the codec, never a USB or Bluetooth headset (1010). */
    assert(BIRD_HDMI_PRIORITY > bird_priority(false, 0, "stereo-fallback"));
    assert(BIRD_HDMI_PRIORITY < bird_priority(false, 0, "analog-stereo") && BIRD_HDMI_PRIORITY < 1010);
    assert(bird_hdmi_name("alsa_output.platform-hdmi-sound.stereo-fallback"));
    assert(bird_hdmi_name("allwinner,HDMI") && !bird_hdmi_name(BIRD_CODEC_CARD) && !bird_hdmi_name(NULL));
    assert(!bird_hdmi_name("hdm") && !bird_hdmi_name(""));
    assert(bird_hdmi_connected("connected\n", 10) && bird_hdmi_connected("connected", 9));
    assert(!bird_hdmi_connected("disconnected\n", 13) && !bird_hdmi_connected("unknown\n", 8));
    assert(!bird_hdmi_connected("", 0) && !bird_hdmi_connected("connectedx", 10));
    static const char drm[] = "change@/devices/platform/display-engine/drm/card1\0ACTION=change\0SUBSYSTEM=drm\0HOTPLUG=1\0";
    static const char usb[] = "add@/devices/platform/usb\0ACTION=add\0SUBSYSTEM=usb\0SUBSYSTEM=drmx\0";
    static const char cut[] = { 'S','U','B','S','Y','S','T','E','M','=','d','r','m' };
    assert(bird_uevent_drm(drm, sizeof(drm)) && !bird_uevent_drm(usb, sizeof(usb)));
    assert(!bird_uevent_drm(cut, sizeof(cut)) && !bird_uevent_drm("", 0));

    /* name, available, priority against nothing or the best so far */
    assert(!bird_better_profile("pro-audio", true, 1, false, false, 0));
    assert(bird_better_profile("off", true, 0, false, false, 0));
    assert(!bird_better_profile("off", true, 0, true, false, 50));
    assert(bird_better_profile("output:analog-stereo", false, 6500, true, false, -1));
    assert(bird_better_profile("output:hdmi-stereo", true, 5900, true, false, 6500));
    assert(!bird_better_profile("output:hdmi-stereo", false, 9000, true, true, 100));

    /* The HDMI tree: the codec node (speaker or headphones, one node) and
     * the HDMI node, in either order the cards appear. */
    const int codec = bird_priority(false, 0, "stereo-fallback");
    const struct output panel[][2] = {
        { { "codec", codec, false, false }, { "tv", BIRD_HDMI_PRIORITY, true, false } },
        { { "tv", BIRD_HDMI_PRIORITY, true, false }, { "codec", codec, false, false } },
    };
    for (int order = 0; order < 2; order++) {
        const struct output *o = panel[order];
        assert(!strcmp(pick(o, 2, false, NULL), "codec"));    /* no TV, at boot or ever */
        assert(!strcmp(pick(o, 2, true, NULL), "tv"));        /* TV at boot, or plugged in */
        assert(!strcmp(pick(o, 2, false, NULL), "codec"));    /* pulled out */
        assert(!strcmp(pick(o, 2, true, "codec"), "codec"));  /* the user's choice */
        assert(!strcmp(pick(o, 2, false, "tv"), "codec"));    /* a choice that went away */
    }
    /* The old tie: HDMI and codec both 1000, first found won without a TV. */
    const struct output tie[] = { { "tv", 1000, true, false }, { "codec", 1000, false, false } };
    assert(!strcmp(pick(tie, 2, false, NULL), "codec"));
    /* Headsets keep today's order: above the codec, and above a TV. */
    const struct output headsets[] = {
        { "codec", codec, false, false }, { "tv", BIRD_HDMI_PRIORITY, true, false },
        { "usb", bird_priority(false, 0, "analog-stereo"), false, false },
        { "bluetooth", 1010, false, false },
    };
    assert(!strcmp(pick(headsets, 4, true, NULL), "bluetooth"));
    assert(!strcmp(pick(headsets, 3, true, NULL), "usb"));
    assert(!pick(headsets + 1, 1, false, NULL));          /* an unplugged TV alone is nothing */
    /* A USB card whose jack reports unplugged steps aside for the TV. */
    const struct output unplugged[] = { { "codec", codec, false, false }, { "tv", BIRD_HDMI_PRIORITY, true, false },
                                        { "usb", 1009, false, true } };
    assert(!strcmp(pick(unplugged, 3, true, NULL), "tv"));
    assert(!strcmp(pick(unplugged, 3, false, NULL), "codec"));

    assert(bird_kind("Audio/Sink") == 0 && bird_kind("Audio/Source") == 1);
    assert(bird_kind("Stream/Output/Audio") == 2 && bird_kind("Stream/Input/Audio") == 3);
    assert(bird_kind("Stream/Input/Video") == -1 && bird_kind(NULL) == -1);
    assert(bird_kind("Stream/Output/Audio/Internal") == -1);

    assert(bird_json_name("{\"name\":\"a.b-c\"}", s, sizeof(s)) && !strcmp(s, "a.b-c"));
    assert(bird_json_name("{ \"name\": \"x\" }", s, sizeof(s)) && !strcmp(s, "x"));
    assert(!bird_json_name("{\"name\":\"\"}", s, sizeof(s)) && !bird_json_name("null", s, sizeof(s)));
    assert(!bird_json_name("{\"name\":\"a\\\"b\"}", s, sizeof(s)) && !bird_json_name("{\"name\":\"a", s, sizeof(s)));
    assert(!bird_json_name("{\"name\":\"abcdef\"}", s, 6));
    return 0;
}
