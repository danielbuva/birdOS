/* A trial port: SDL2 and OpenGL ES 2 for some seconds, then the numbers. GPL-2.0-or-later. */
#include <SDL2/SDL.h>
#include <SDL2/SDL_opengles2.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void lines(const char *file, const char *const *wanted)
{
    char line[512], last[512] = "";
    FILE *f = fopen(file, "r");
    while (f && fgets(line, sizeof(line), f))
        for (const char *const *w = wanted; *w; w++)
            if (strstr(line, *w)) {
                const char *path = strchr(line, '/');
                if (path && !strcmp(path, last))
                    break;
                snprintf(last, sizeof(last), "%s", path ? path : "");
                printf("  %s", path ? path : line);
                break;
            }
    if (f)
        fclose(f);
}

static GLuint shader(GLenum kind, const char *text)
{
    GLuint s = glCreateShader(kind);
    glShaderSource(s, 1, &text, NULL);
    glCompileShader(s);
    return s;
}

int main(int argc, char **argv)
{
    int seconds = argc > 1 ? atoi(argv[1]) : 10, w, h, frames = 0, slow = 0, ok;
    Uint64 begin = SDL_GetPerformanceCounter(), hz = SDL_GetPerformanceFrequency();
    if (SDL_Init(SDL_INIT_VIDEO | SDL_INIT_AUDIO | SDL_INIT_GAMECONTROLLER)) {
        printf("FAIL %s\n", SDL_GetError());
        return 1;
    }
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_ES);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 2);
    SDL_Window *window = SDL_CreateWindow("GL trial", 0, 0, 720, 480, SDL_WINDOW_OPENGL | SDL_WINDOW_FULLSCREEN_DESKTOP);
    SDL_GLContext context = window ? SDL_GL_CreateContext(window) : NULL;
    if (!context) {
        printf("FAIL %s\n", SDL_GetError());
        return 1;
    }
    SDL_GL_SetSwapInterval(1);
    SDL_GL_GetDrawableSize(window, &w, &h);
    SDL_AudioSpec want = {.freq = 48000, .format = AUDIO_S16SYS, .channels = 2, .samples = 1024}, got;
    SDL_AudioDeviceID audio = SDL_OpenAudioDevice(NULL, 0, &want, &got, 0);
    GLuint program = glCreateProgram();
    glAttachShader(program, shader(GL_VERTEX_SHADER, "attribute vec2 p; uniform float t; varying vec2 v;"
        "void main() { v = p; gl_Position = vec4(p.x * cos(t) - p.y * sin(t), p.x * sin(t) + p.y * cos(t), 0.0, 1.0); }"));
    glAttachShader(program, shader(GL_FRAGMENT_SHADER, "precision mediump float; varying vec2 v;"
        "void main() { gl_FragColor = vec4(v * 0.5 + 0.5, 0.6, 1.0); }"));
    glBindAttribLocation(program, 0, "p");
    glLinkProgram(program);
    glGetProgramiv(program, GL_LINK_STATUS, &ok);
    glUseProgram(program);
    static const float corner[] = {-0.7f, -0.6f, 0.7f, -0.6f, 0.0f, 0.8f};
    glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 0, corner);
    glEnableVertexAttribArray(0);
    Uint64 first = 0, before = 0;
    for (Uint64 now = SDL_GetPerformanceCounter(); !first || now - first < seconds * hz; now = SDL_GetPerformanceCounter()) {
        SDL_Event e;
        while (SDL_PollEvent(&e))
            ;
        glViewport(0, 0, w, h);
        glClearColor(0.1f, 0.1f, 0.15f, 1);
        glClear(GL_COLOR_BUFFER_BIT);
        glUniform1f(glGetUniformLocation(program, "t"), frames * 0.02f);
        glDrawArrays(GL_TRIANGLES, 0, 3);
        SDL_GL_SwapWindow(window);
        Uint64 shown = SDL_GetPerformanceCounter();
        if (!first)
            first = shown;
        else
            slow += (shown - before) * 1000 / hz > 20;
        before = shown;
        frames++;
    }
    printf("shader %s, error %d, %s\n", ok ? "ok" : "FAIL", glGetError(), glGetString(GL_VERSION));
    printf("window %d x %d on %s, sound %s\n", w, h, SDL_GetCurrentVideoDriver(), audio ? SDL_GetCurrentAudioDriver() : SDL_GetError());
    printf("first picture %.1f ms, then %.1f pictures a second, %d over 20 ms\n", (first - begin) * 1e3 / hz,
           (frames - 1) * (double)hz / (before - first), slow);
    printf("pads: %d, the first is %s\n", SDL_NumJoysticks(), SDL_IsGameController(0) ? SDL_GameControllerNameForIndex(0) : "none");
    lines("/proc/self/smaps_rollup", (const char *const[]){"Pss:", "Private_Dirty:", NULL});
    lines("/proc/self/maps", (const char *const[]){"SDL2", "EGL", "GLES", "gallium", "vulkan", "dri", NULL});
    fflush(stdout);
    SDL_Quit();
    return 0;
}
