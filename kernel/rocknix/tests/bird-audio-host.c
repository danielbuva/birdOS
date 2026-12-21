/* The audio session's names, priorities and saved volume (bird-audio.h). */
#include <assert.h>
#include <math.h>
#include "bird-audio.h"

static int saved(const char *text)
{
    FILE *f = fopen("system.cfg", "w");
    assert(f && fputs(text, f) >= 0 && !fclose(f));
    return bird_saved_volume("system.cfg");
}

int main(void)
{
    char s[256];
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

    /* name, available, priority against nothing or the best so far */
    assert(!bird_better_profile("pro-audio", true, 1, false, false, 0));
    assert(bird_better_profile("off", true, 0, false, false, 0));
    assert(!bird_better_profile("off", true, 0, true, false, 50));
    assert(bird_better_profile("output:analog-stereo", false, 6500, true, false, -1));
    assert(bird_better_profile("output:hdmi-stereo", true, 5900, true, false, 6500));
    assert(!bird_better_profile("output:hdmi-stereo", false, 9000, true, true, 100));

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
