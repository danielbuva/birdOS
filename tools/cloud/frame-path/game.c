/* An SDL2 game in miniature: one GLES2 picture a refresh, vsync on. Marks each
 * step in the kernel trace, so the guest log says what became of a picture.
 *
 *   game FRAMES [OSD]    also raise the kiosk's volume bar at frame OSD */
#include <SDL2/SDL.h>
#include <SDL2/SDL_opengles2.h>
#include <fcntl.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

static int trace = -1;
static void mark(const char *what, int frame)
{
    char line[64];
    if (write(trace, line, snprintf(line, sizeof(line), "BIRD game %s %d\n", what, frame)) < 0)
        trace = -1;
}

static void osd(void)
{
    static const char name[] = "bird-kiosk-osd", text[] = "Volume 40";
    struct sockaddr_un to = { .sun_family = AF_UNIX };
    memcpy(to.sun_path + 1, name, sizeof(name) - 1);
    int fd = socket(AF_UNIX, SOCK_DGRAM, 0);
    if (sendto(fd, text, sizeof(text) - 1, 0, (void *)&to,
               offsetof(struct sockaddr_un, sun_path) + sizeof(name)) < 0)
        perror("osd");
    close(fd);
}

int main(int argc, char **argv)
{
    int frames = argc > 1 ? atoi(argv[1]) : 120, bar = argc > 2 ? atoi(argv[2]) : -1, w, h;
    trace = open("/sys/kernel/tracing/trace_marker", O_WRONLY);
    if (SDL_Init(SDL_INIT_VIDEO))
        return fprintf(stderr, "SDL: %s\n", SDL_GetError()), 1;
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_ES);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 2);
    SDL_Window *window = SDL_CreateWindow("game", 0, 0, 720, 480,
        SDL_WINDOW_OPENGL | SDL_WINDOW_FULLSCREEN_DESKTOP);
    SDL_GLContext context = window ? SDL_GL_CreateContext(window) : NULL;
    if (!context)
        return fprintf(stderr, "SDL: %s\n", SDL_GetError()), 1;
    SDL_GL_SetSwapInterval(1);
    SDL_GL_GetDrawableSize(window, &w, &h);
    printf("game: %s, %s, %s, %dx%d\n", SDL_GetCurrentVideoDriver(),
           glGetString(GL_VERSION), glGetString(GL_RENDERER), w, h);
    fflush(stdout);
    for (int i = 0; i < frames; i++) {
        SDL_Event event;
        while (SDL_PollEvent(&event))
            ;
        if (i == bar)
            osd();
        mark("draw", i);
        glClearColor(i % 3 == 0, i % 3 == 1, i % 3 == 2, 1);
        glClear(GL_COLOR_BUFFER_BIT);
        SDL_GL_SwapWindow(window);
        mark("swapped", i);
    }
    SDL_GL_DeleteContext(context);
    SDL_DestroyWindow(window);
    SDL_Quit();
    return 0;
}
