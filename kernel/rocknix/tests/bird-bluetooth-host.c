/* bird-bluetooth.h on the host. Run by test-bird-bluetooth.py. */
#define _GNU_SOURCE
#include "bird-bluetooth.h"
#undef NDEBUG
#include <assert.h>
#include <sched.h>

static const char *file(const char *text)
{
    FILE *f = fopen("file", "w");
    assert(f && fputs(text, f) >= 0 && !fclose(f));
    return "file";
}

/* A new network namespace has a loopback that is down. */
static void links(void)
{
    if (unshare(CLONE_NEWUSER | CLONE_NEWNET)) {
        puts("skip - no network namespace for bird_link");
        return;
    }
    assert(bird_link("lo", true) == 1);
    assert(bird_link("lo", true) == 0);
    assert(bird_link("lo", false) == 1);
    assert(bird_link("lo", false) == 0);
    assert(bird_link("wlan0", true) == -1 && errno == ENODEV);
}

int main(void)
{
    links();
    char out[8];
    bird_clean(out, sizeof(out), "a\tb\n\x1b[");
    assert(!strcmp(out, "a b  ["));
    bird_clean(out, sizeof(out), "1234567");
    assert(!strcmp(out, "1234567"));
    bird_clean(out, sizeof(out), "12345678");
    assert(!strcmp(out, "1234567"));
    bird_clean(out, sizeof(out), "12345\xe2\x82\xac");    /* a euro sign that does not fit */
    assert(!strcmp(out, "12345"));
    bird_clean(out, sizeof(out), "1234\xe2\x82\xac" "5");
    assert(!strcmp(out, "1234\xe2\x82\xac"));
    bird_clean(out, sizeof(out), "\x82\x82\x82\x82\x82\x82\x82\x82\x82");
    assert(!*out);

    assert(bird_address("00:aa:BB:01:99:Ff"));
    const char *bad[] = { "", "00", "00:aa:BB:01:99:F", "00:aa:BB:01:99:Fff", "00-aa-BB-01-99-Ff",
                          "00:aa:BB:01:99:Fg", "../../../etc/pass", "audio" };
    for (unsigned i = 0; i < sizeof(bad) / sizeof(*bad); i++)
        assert(!bird_address(bad[i]));

    struct bird_device pad = { .path = "/p", .address = "00:AA:01:01:00:07", .icon = "input-gaming", .seen = true };
    struct bird_device sink = { .path = "/s", .address = "00:AA:01:01:00:08", .icon = "audio-headset", .seen = true };
    struct bird_device phone = { .path = "/t", .address = "00:AA:01:01:00:09", .icon = "phone", .seen = true };
    assert(bird_wanted(&pad, NULL) && !bird_wanted(&sink, NULL) && !bird_wanted(&phone, NULL));
    assert(bird_wanted(&sink, "audio") && !bird_wanted(&pad, "audio"));
    assert(bird_wanted(&phone, "00:aa:01:01:00:09") && !bird_wanted(&phone, pad.address));
    pad.seen = false;       /* known, but not in pairing mode now */
    assert(!bird_wanted(&pad, NULL) && !bird_wanted(&pad, pad.address));
    strcpy(pad.icon, "input-keyboard");
    assert(bird_device_kind(&pad) == BIRD_INPUT && !strcmp(bird_kind_name(bird_device_kind(&sink)), "audio"));

    assert(!bird_enabled("missing"));
    assert(!bird_enabled(file("audio.volume=70\n")));
    assert(bird_enabled(file("a=b\ncontrollers.bluetooth.enabled=1\n")));
    assert(bird_enabled(file("controllers.bluetooth.enabled=1")));
    assert(!bird_enabled(file("controllers.bluetooth.enabled=1\ncontrollers.bluetooth.enabled=0\n")));
    assert(!bird_enabled(file("#controllers.bluetooth.enabled=1\ncontrollers.bluetooth.enabled=10\n")));

    assert(!bird_bond_audio("missing"));
    assert(bird_bond_audio(file("[General]\nServices=00001108-0000-1000-8000-00805f9b34fb;"
                                "0000110B-0000-1000-8000-00805f9b34fb;\n")));
    assert(!bird_bond_audio(file("Name=0000110b-\nServices=00001124-0000-1000-8000-00805f9b34fb;\n")));
    return 0;
}
