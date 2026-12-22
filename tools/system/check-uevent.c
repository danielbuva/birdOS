/* The audio guest's stand-in for the kernel's HDMI hotplug event: one drm
 * "change" uevent on the kernel's multicast group (needs CAP_NET_ADMIN).
 * The audio session only rereads the connector on it, so the guest writes
 * the status file first (tools/system/check-audio.sh, docs/HDMI.md). */
#include <linux/netlink.h>
#include <stdio.h>
#include <sys/socket.h>
#include <unistd.h>

int main(void)
{
    static const char event[] = "change@/devices/platform/display-engine/drm/card1\0"
                                "ACTION=change\0DEVPATH=/devices/platform/display-engine/drm/card1\0"
                                "SUBSYSTEM=drm\0HOTPLUG=1\0";
    struct sockaddr_nl to = { .nl_family = AF_NETLINK, .nl_groups = 1 };
    int fd = socket(AF_NETLINK, SOCK_DGRAM | SOCK_CLOEXEC, NETLINK_KOBJECT_UEVENT);
    if (fd < 0) {
        perror("check-uevent: socket");
        return 1;
    }
    /* The copy for the kernel itself may be refused after the group has it. */
    sendto(fd, event, sizeof(event), 0, (struct sockaddr *)&to, sizeof(to));
    close(fd);
    return 0;
}
