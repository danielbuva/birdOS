/* SPDX-License-Identifier: GPL-3.0-or-later
 *
 * The parts of the audio session that need no PipeWire: names, priorities
 * and the saved volume. test-bird-audio.py runs them on the host. */
#ifndef BIRD_AUDIO_H
#define BIRD_AUDIO_H

#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define BIRD_CODEC_CARD "alsa_card.platform-5096000.codec"
#define BIRD_CODEC_PROFILE "bird-codec.conf"    /* audio.sh writes it */
#ifndef BIRD_SETTINGS
#define BIRD_SETTINGS "/storage/.config/system/configs/system.cfg"
#endif
#define BIRD_MAX_DEVICES 64

/* Give a busy device 10.23 seconds in all. Zero leaves only the usual close
 * timer. A successful start or a new stream clears the count. */
#define BIRD_START_RETRIES 10
static inline uint32_t bird_retry_ms(uint32_t *failures)
{
    if (*failures <= BIRD_START_RETRIES)
        (*failures)++;
    return *failures > BIRD_START_RETRIES ? 0 : 10u << (*failures - 1);
}

/* The rules of saved_volume and normalize_volume in bird-volume.sh: the
 * last value of each key, system before local before global, 50 otherwise. */
static int bird_saved_volume(const char *path)
{
    static const char *const keys[] = { "system.audio.volume", "audio.volume", "global.audio.volume" };
    char line[4096], value[3][32] = { "", "", "" };
    FILE *f = fopen(path, "re");
    if (!f)
        return 50;
    while (fgets(line, sizeof(line), f)) {
        char *v = strchr(line, '=');
        if (!v)
            continue;
        *v++ = 0;
        v[strcspn(v, "\n")] = 0;
        for (int i = 0; i < 3; i++)
            if (!strcmp(line, keys[i]))
                snprintf(value[i], sizeof(value[i]), "%s", v);
    }
    fclose(f);
    const char *v = *value[0] ? value[0] : *value[1] ? value[1] : value[2];
    if (!*v || v[strspn(v, "0123456789")] || strlen(v) > 9 || atoi(v) > 100)
        return 50;
    return atoi(v);
}

/* The linear gain of a Pulse percentage, the same integer step pactl and
 * bird-gain use, so the later boot check finds nothing to write. */
static float bird_level(int percent)
{
    double v = (double)((unsigned)percent * 65536u / 100u) / 65536.0;
    return (float)(v * v * v);
}

/* Lua's gsub("([^%w_%-%.])", "_") */
static void bird_clean(char *s)
{
    for (; *s; s++)
        if (!((*s >= 'a' && *s <= 'z') || (*s >= 'A' && *s <= 'Z') || (*s >= '0' && *s <= '9') ||
              *s == '_' || *s == '-' || *s == '.'))
            *s = '_';
}

static void bird_text(char *out, size_t size, const char *s)
{
    snprintf(out, size, "%s", s);
    for (; *out; out++)
        if (*out == ':')
            *out = ' ';
}

static void bird_card_name(char *out, size_t size, const char *bus, int copy)
{
    char base[96];
    snprintf(base, sizeof(base), "%s", bus);
    bird_clean(base);
    if (copy > 1)
        snprintf(out, size, "alsa_card.%s.%d", base, copy);
    else
        snprintf(out, size, "alsa_card.%s", base);
}

static void bird_node_name(char *out, size_t size, bool capture, const char *card, const char *profile)
{
    snprintf(out, size, "%s.%s.%s", capture ? "alsa_input" : "alsa_output",
             strncmp(card, "alsa_card.", 10) ? card : card + 10, profile);
    bird_clean(out);
}

/* WirePlumber's order: a USB headset's analog output beats the speaker. */
static int bird_priority(bool capture, int device, const char *profile)
{
    int p = (device ? 744 : 1000) + (capture ? 1000 : 0) - device * 16;
    if (!strncmp(profile, "pro-", 4))
        return p + 500;
    if (!strncmp(profile, "analog-", 7))
        return p + 9;
    return strncmp(profile, "iec958-", 7) ? p : p + 8;
}

/* HDMI (docs/HDMI.md). A TV that is attached outranks the built-in codec,
 * whose single node carries both the speaker and the headphone routes
 * (1000). It stays below a USB headset's analog output (1009) and a
 * Bluetooth headset (1010, WirePlumber's bluez monitor), so those still
 * take sound from the TV as they take it from the speaker. */
#define BIRD_HDMI_PRIORITY 1005
/* "connected" while a TV that takes sound shows the picture. The kernel's
 * bird-tv module answers it, and only a card with the TV part has that. */
#define BIRD_HDMI_STATUS "/sys/module/bird_tv/parameters/sound"

/* The test ROCKNIX's hdmi_sense made on sink names, without regard to case. */
static bool bird_hdmi_name(const char *s)
{
    for (; s && *s; s++)
        if ((s[0] | 32) == 'h' && (s[1] | 32) == 'd' && (s[2] | 32) == 'm' && (s[3] | 32) == 'i')
            return true;
    return false;
}

/* The module's answer. "disconnected" and anything else is not a TV. */
static bool bird_hdmi_connected(const char *text, size_t length)
{
    if (length && text[length - 1] == '\n')
        length--;
    return length == 9 && !memcmp(text, "connected", 9);
}

/* A kernel uevent: "action@path" then NUL-separated KEY=value fields. */
static bool bird_uevent_drm(const char *buffer, size_t length)
{
    for (size_t i = 0; i < length; i += strnlen(buffer + i, length - i) + 1)
        if (length - i >= 14 && !memcmp(buffer + i, "SUBSYSTEM=drm", 14))
            return true;
    return false;
}

/* Whether an output may be the default. The HDMI codec reports no jack, so
 * an HDMI output counts only while a TV that takes sound is attached. Any other
 * counts unless its route reports it unplugged. */
static bool bird_output_usable(bool hdmi, bool tv, bool unplugged)
{
    return hdmi ? tv : !unplugged;
}

/* After the user's choice, the highest priority wins, the first on a tie. */
static bool bird_output_better(int priority, bool have, int best)
{
    return !have || priority > best;
}

/* An available profile beats an unknown one, then the priority decides.
 * "off" is the last resort and raw channels ("pro-audio") never win. */
static bool bird_better_profile(const char *name, bool yes, int priority,
                                bool have, bool best_yes, int best_priority)
{
    if (!strcmp(name, "pro-audio"))
        return false;
    if (!strcmp(name, "off")) {
        yes = false;
        priority = -1;
    }
    return !have || yes > best_yes || (yes == best_yes && priority > best_priority);
}

/* SINK, SOURCE, PLAYBACK, CAPTURE or -1, as in bird-audio.c. */
static int bird_kind(const char *media_class)
{
    if (!media_class)
        return -1;
    if (!strcmp(media_class, "Audio/Sink") || !strcmp(media_class, "Audio/Duplex"))
        return 0;
    if (!strcmp(media_class, "Audio/Source") || !strcmp(media_class, "Audio/Source/Virtual"))
        return 1;
    if (!strcmp(media_class, "Stream/Output/Audio"))
        return 2;
    if (!strcmp(media_class, "Stream/Input/Audio"))
        return 3;
    return -1;
}

/* {"name":"..."} as PipeWire's own tools write it. */
static bool bird_json_name(const char *json, char *out, size_t size)
{
    const char *s = strstr(json, "\"name\"");
    if (!s || !(s = strchr(s + 6, ':')) || s[1 + strspn(s + 1, " \t")] != '"')
        return false;
    s += 2 + strspn(s + 1, " \t");
    size_t n = strcspn(s, "\"\\");
    if (s[n] != '"' || !n || n >= size)
        return false;
    memcpy(out, s, n);
    out[n] = 0;
    return true;
}
#endif
