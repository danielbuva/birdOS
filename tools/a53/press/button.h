/* SPDX-License-Identifier: GPL-2.0-or-later
 * Only for the generated, flat-color button games. Compile frame-clock.c
 * with BIRD_PRESS_CAPTURE and preload record.so in the same process. */
#include <string.h>

extern void bird_press_point(char, uint32_t);
static bool bird_press_read;
static retro_input_state_t bird_press_state;
static retro_environment_t bird_press_env;
static enum retro_pixel_format bird_press_format;

static int16_t bird_press_input(unsigned port, unsigned device, unsigned index, unsigned id)
{
    int16_t value = bird_press_state(port, device, index, id);
    if (current && !bird_press_read && !port && device == RETRO_DEVICE_JOYPAD && !index &&
        (id == RETRO_DEVICE_ID_JOYPAD_A || id == RETRO_DEVICE_ID_JOYPAD_MASK)) {
        bool held = id == RETRO_DEVICE_ID_JOYPAD_MASK ?
            (value & (1 << RETRO_DEVICE_ID_JOYPAD_A)) != 0 : value != 0;
        bird_press_read = true;
        bird_press_point('C', held);
    }
    return value;
}

void retro_set_input_state(retro_input_state_t cb)
{
    bird_press_state = cb;
    REAL(set_input_state)(cb ? bird_press_input : NULL);
}

static bool bird_press_environment(unsigned command, void *data)
{
    bool ok = bird_press_env(command, data);
    if (ok && command == RETRO_ENVIRONMENT_SET_PIXEL_FORMAT && data)
        bird_press_format = *(const enum retro_pixel_format *)data;
    return ok;
}

void retro_set_environment(retro_environment_t cb)
{
    bird_press_env = cb;
    REAL(set_environment)(cb ? bird_press_environment : NULL);
}

static void bird_press_video(const void *data, unsigned width, unsigned height, size_t pitch)
{
    size_t bytes = bird_press_format == RETRO_PIXEL_FORMAT_XRGB8888 ? 4 : 2;
    if (!data || data == RETRO_HW_FRAME_BUFFER_VALID || !width || !height ||
        width > pitch / bytes || pitch > SIZE_MAX / height) {
        bird_press_point('Z', 0);
        return;
    }
    uint32_t pixel = 0;
    const uint8_t *row = (const uint8_t *)data + height / 2 * pitch;
    memcpy(&pixel, row + width / 2 * bytes, bytes);
    bird_press_point('G', pixel & 0xffffff);
}
