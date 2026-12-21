/* Guest checks only. Gives snd-dummy the mixer and jack of the RG34XX-SP's
 * codec as user controls, with the names and ranges of sun4i-codec.
 * Usage: check-controls create | get NAME | set NAME LEFT RIGHT | jack 0|1 */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sound/asound.h>
#include <sound/tlv.h>

static int fd;

static int fail(const char *what)
{
    perror(what);
    exit(1);
}

static void add(const char *name, int iface, int count, int max)
{
    struct snd_ctl_elem_info info = {
        .id.iface = iface, .count = count, .value.integer.max = max, .owner = 1,
        .type = max > 1 ? SNDRV_CTL_ELEM_TYPE_INTEGER : SNDRV_CTL_ELEM_TYPE_BOOLEAN,
        .access = SNDRV_CTL_ELEM_ACCESS_READWRITE |
                  (max > 1 ? SNDRV_CTL_ELEM_ACCESS_TLV_READWRITE : 0),
    };
    strcpy((char *)info.id.name, name);
    if (ioctl(fd, SNDRV_CTL_IOCTL_ELEM_ADD, &info) < 0)
        fail(name);
    if (max > 1) {
        /* Steps 0 and 1 are silent. 2 to 31 rise from -43.5 dB by 1.5. */
        const unsigned range[] = {
            SNDRV_CTL_TLVT_DB_RANGE, 48,
            0, 1, SNDRV_CTL_TLVT_DB_SCALE, 8, (unsigned)-4500, 0x10000,
            2, 31, SNDRV_CTL_TLVT_DB_SCALE, 8, (unsigned)-4350, 150,
        };
        unsigned tlv[2 + sizeof(range) / sizeof(*range)] = { info.id.numid, sizeof(range) };
        memcpy(tlv + 2, range, sizeof(range));
        if (ioctl(fd, SNDRV_CTL_IOCTL_TLV_WRITE, tlv) < 0)
            fail("volume range");
    }
}

int main(int argc, char **argv)
{
    struct snd_ctl_elem_value v = { 0 };
    if ((fd = open("/dev/snd/controlC0", O_RDWR)) < 0)
        fail("control device");
    if (argc == 2 && !strcmp(argv[1], "create")) {
        add("DAC Playback Switch", SNDRV_CTL_ELEM_IFACE_MIXER, 2, 1);
        add("Line Out Playback Volume", SNDRV_CTL_ELEM_IFACE_MIXER, 1, 31);
        add("Line Out Playback Switch", SNDRV_CTL_ELEM_IFACE_MIXER, 2, 1);
        add("Speaker Switch", SNDRV_CTL_ELEM_IFACE_MIXER, 1, 1);
        add("Headphone Jack", SNDRV_CTL_ELEM_IFACE_CARD, 1, 1);
        return 0;
    }
    if (argc < 3)
        return 2;
    int jack = !strcmp(argv[1], "jack");
    v.id.iface = jack ? SNDRV_CTL_ELEM_IFACE_CARD : SNDRV_CTL_ELEM_IFACE_MIXER;
    snprintf((char *)v.id.name, sizeof(v.id.name), "%s", jack ? "Headphone Jack" : argv[2]);
    if (!strcmp(argv[1], "get")) {
        if (ioctl(fd, SNDRV_CTL_IOCTL_ELEM_READ, &v) < 0)
            fail(argv[2]);
        printf("%ld %ld\n", v.value.integer.value[0], v.value.integer.value[1]);
        return 0;
    }
    v.value.integer.value[0] = atoi(argv[jack ? 2 : 3]);
    v.value.integer.value[1] = atoi(argv[argc - 1]);
    if (ioctl(fd, SNDRV_CTL_IOCTL_ELEM_WRITE, &v) < 0)
        fail(argv[2]);
    return 0;
}
