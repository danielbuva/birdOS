/* The routing decision of bird-hdmi, kept free of Pulse so the host test
 * can include it. See docs/HDMI.md. */
#ifndef BIRD_HDMI_H
#define BIRD_HDMI_H

#include <stdbool.h>
#include <stddef.h>
#include <string.h>

/* The display engine is card1 on the RG34XX-SP (bird-dev-table). The
 * connector exists only with the HDMI display tree. */
#define BIRD_HDMI_STATUS "/sys/class/drm/card1-HDMI-A-1/status"

enum bird_hdmi_state { BIRD_HDMI_UNKNOWN, BIRD_HDMI_CONNECTED, BIRD_HDMI_DISCONNECTED };

/* The connector's status attribute: "connected", "disconnected" or
 * "unknown", with a newline. Anything else is unknown and leaves the
 * route alone. */
static inline enum bird_hdmi_state bird_hdmi_state(const char *text, size_t length)
{
    if (length && text[length - 1] == '\n')
        length--;
    if (length == 9 && !memcmp(text, "connected", 9))
        return BIRD_HDMI_CONNECTED;
    if (length == 12 && !memcmp(text, "disconnected", 12))
        return BIRD_HDMI_DISCONNECTED;
    return BIRD_HDMI_UNKNOWN;
}

/* The same test ROCKNIX's hdmi_sense made on `pactl list short sinks`. */
static inline bool bird_hdmi_sink(const char *name)
{
    return name && strstr(name, "hdmi");
}

/* The sink to make default, as an index into names, or -1 to change
 * nothing. A connected TV takes the first HDMI sink. Without a TV, only a
 * default left on an HDMI sink (a server that remembered the last boot)
 * moves to the first other real sink. */
static inline int bird_hdmi_pick(enum bird_hdmi_state state, const char *const names[],
                                 size_t count, const char *current)
{
    bool want_hdmi = state == BIRD_HDMI_CONNECTED;
    if (state == BIRD_HDMI_UNKNOWN || (current && bird_hdmi_sink(current) == want_hdmi))
        return -1;
    if (!want_hdmi && !current)
        return -1;
    for (size_t i = 0; i < count; i++)
        if (names[i] && *names[i] && strcmp(names[i], "auto_null") &&
            bird_hdmi_sink(names[i]) == want_hdmi)
            return (int)i;
    return -1;
}

#endif
