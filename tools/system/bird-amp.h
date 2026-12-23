/* The speaker amplifier in standby (docs/IDLE_POWER.md, "On for nothing").
 *
 * A frozen game keeps its sound output open, and with it the amplifier, until
 * the timed shutdown. Standby has muted it already. This takes the amplifier's
 * power as well and leaves the output open, so nothing has to start again on
 * wake. nuubOS does the same on this chip. The switch is the kernel's own, the
 * one bird-audio sets when headphones go in and out.
 *
 * Off until someone has listened for a pop: it does nothing unless the card has
 * Bird/state/standby-amp. To remove it, delete this file and what the compiler
 * then complains about in bird-standby.c. */
#include <sound/asound.h>

#ifndef AMP_CHOICE
#define AMP_CHOICE "/storage/bird-data/Bird/state/standby-amp"
#define AMP_CARD "/dev/snd/controlC0"
#endif
#define AMP_RECORD RUN "/standby.amp" /* we switched it off, for a new worker too */

static bool amp_control(int fd, int iface, const char *name, bool write, long *on)
{
    struct snd_ctl_elem_value v = { .id.iface = iface };
    snprintf((char *)v.id.name, sizeof(v.id.name), "%s", name);
    v.value.integer.value[0] = *on;
    if (ioctl(fd, write ? SNDRV_CTL_IOCTL_ELEM_WRITE : SNDRV_CTL_IOCTL_ELEM_READ, &v) < 0)
        return false;
    *on = v.value.integer.value[0];
    return true;
}

static void amp_off(void)
{
    if (!exists(AMP_CHOICE))
        return;
    int fd = open(AMP_CARD, O_RDWR | O_CLOEXEC);
    if (fd < 0)
        return;
    long on = 0;
    if (amp_control(fd, SNDRV_CTL_ELEM_IFACE_MIXER, "Speaker Switch", false, &on) && on && touch(AMP_RECORD)) {
        on = 0;
        amp_control(fd, SNDRV_CTL_ELEM_IFACE_MIXER, "Speaker Switch", true, &on);
    }
    close(fd);
}

/* Before the sound is audible again. With headphones put in meanwhile it stays
 * off, and bird-audio switches it on when they leave. */
static void amp_back(void)
{
    if (!exists(AMP_RECORD))
        return;
    int fd = open(AMP_CARD, O_RDWR | O_CLOEXEC);
    if (fd >= 0) {
        long jack = 0, on = 1;
        if (!amp_control(fd, SNDRV_CTL_ELEM_IFACE_CARD, "Headphone Jack", false, &jack) || !jack)
            amp_control(fd, SNDRV_CTL_ELEM_IFACE_MIXER, "Speaker Switch", true, &on);
        close(fd);
    }
    unlink(AMP_RECORD);
}
