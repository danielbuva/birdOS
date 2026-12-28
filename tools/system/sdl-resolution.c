// SPDX-License-Identifier: GPL-2.0-or-later
// sdl_resolution of PortMaster: the screen's size. device_info.txt takes the line with
// "Current" and reads WIDTHxHEIGHT after ": ". Without a line it assumes 640x480.
#include <SDL.h>
#include <stdio.h>

int main(int argc, char **argv) {
    (void)argc, (void)argv;
    if (SDL_Init(SDL_INIT_VIDEO) != 0) {
        fprintf(stderr, "sdl_resolution: %s\n", SDL_GetError());
        return 1;
    }
    SDL_DisplayMode mode;
    int failed = SDL_GetCurrentDisplayMode(0, &mode) != 0;
    if (!failed)
        printf("Current resolution: %dx%d\n", mode.w, mode.h);
    SDL_Quit();
    return failed;
}
