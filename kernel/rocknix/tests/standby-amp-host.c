/* bird-amp.h against a pretend codec: what it switches, and when it doesn't. */
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

#define RUN "."
#define AMP_CHOICE "./standby-amp"
#define AMP_CARD "./card"
static long speaker, jack;
static int reads, writes;
static bool broken;

static int codec(int fd, unsigned long request, ...);
#define ioctl codec

static bool exists(const char *path)
{
    return access(path, F_OK) == 0;
}

static bool touch(const char *path)
{
    int fd = open(path, O_CREAT | O_WRONLY, 0600);
    return fd >= 0 && !close(fd);
}

#include "bird-amp.h"

static int codec(int fd, unsigned long request, ...)
{
    va_list args;
    va_start(args, request);
    struct snd_ctl_elem_value *v = va_arg(args, struct snd_ctl_elem_value *);
    va_end(args);
    assert(fd >= 0);
    bool amp = !strcmp((char *)v->id.name, "Speaker Switch") && v->id.iface == SNDRV_CTL_ELEM_IFACE_MIXER;
    assert(amp || (!strcmp((char *)v->id.name, "Headphone Jack") && v->id.iface == SNDRV_CTL_ELEM_IFACE_CARD));
    if (broken) {
        errno = ENOENT;
        return -1;
    }
    if (request == SNDRV_CTL_IOCTL_ELEM_READ) {
        reads++;
        v->value.integer.value[0] = amp ? speaker : jack;
    } else {
        assert(request == SNDRV_CTL_IOCTL_ELEM_WRITE && amp);
        writes++;
        speaker = v->value.integer.value[0];
    }
    return 0;
}

static void expect(long on, bool record)
{
    assert(speaker == on && exists("standby.amp") == record);
}

int main(void)
{
    speaker = 1;
    amp_off();
    amp_back();
    assert(!reads && !writes); /* a card without the choice */
    assert(touch(AMP_CHOICE));
    amp_off();
    amp_back();
    assert(!reads && !writes); /* no codec */
    assert(touch(AMP_CARD));

    amp_off();
    expect(0, true);
    amp_off(); /* parked again after a shutdown that was refused */
    expect(0, true);
    amp_back();
    expect(1, false);
    writes = 0;
    amp_back();
    assert(!writes);

    speaker = 0, jack = 1; /* headphones in all along */
    amp_off();
    expect(0, false);
    amp_back();
    assert(!writes);

    speaker = 1, jack = 0; /* put in while asleep */
    amp_off();
    jack = 1;
    amp_back();
    expect(0, false);

    speaker = 1, jack = 0; /* taken out while asleep: bird-audio did it */
    amp_off();
    speaker = 1;
    amp_back();
    expect(1, false);

    amp_off(); /* the choice went away, the worker too */
    assert(!unlink(AMP_CHOICE));
    amp_back();
    expect(1, false);

    assert(touch(AMP_CHOICE));
    broken = true;
    amp_off();
    amp_back();
    expect(1, false);
    puts("PASS speaker amplifier in standby");
    return 0;
}
