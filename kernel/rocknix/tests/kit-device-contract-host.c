/* Ordinary generated device facts: no physical panel, input or sysfs access. */
#include "../../../apps/kit/bird-kit.c"
#include <assert.h>
#include <stdarg.h>

static int wanted, name_event, probes;
static int opened;

int __wrap_open(const char *path, int flags, ...)
{
    int event, used=0;
    if (sscanf(path, "/sys/class/input/event%d/device/name%n", &event, &used)==1 &&
        used && !path[used]) {
        assert(flags==(O_RDONLY|O_CLOEXEC));
        name_event=event;probes++;
        return 101;
    }
    used=0;
    assert(sscanf(path, "/dev/input/event%d%n", &event, &used)==1 && used && !path[used]);
    assert(flags==(O_RDONLY|O_NONBLOCK|O_CLOEXEC));
    assert(event==wanted);
    opened=event;
    return 102;
}

ssize_t __wrap_read(int fd, void *buf, size_t len)
{
    assert(fd==101);
    const char *name=name_event==wanted ? BIRD_DEVICE_INPUT_NAME : "Original Other Controller";
    size_t n=strlen(name);
    assert(n+1<=len);
    memcpy(buf,name,n);((char *)buf)[n]='\n';
    return (ssize_t)n+1;
}

int __wrap_close(int fd)
{
    assert(fd==101 || fd==102);
    return 0;
}

int main(void)
{
    unsetenv("KIT_PAD");unsetenv("KIT_FB");
    assert(!strcmp(KIT_FB,BIRD_DEVICE_FRAMEBUFFER_NODE));
    assert(PAD_EVENT==(int)BIRD_DEVICE_INPUT_PREFERRED_EVENT);
    assert(PAD_SCAN_COUNT==(int)BIRD_DEVICE_INPUT_SCAN_COUNT);
    wanted=PAD_EVENT;opened=-1;probes=0;
    assert(open_pad()==102 && opened==wanted && probes==1);
    wanted=PAD_SCAN_COUNT-1;assert(wanted!=PAD_EVENT);
    opened=-1;probes=0;
    assert(open_pad()==102 && opened==wanted && probes==PAD_SCAN_COUNT+1);
    puts("PASS fixed preferred event, normal name-verified fallback, framebuffer fact");
    return 0;
}
