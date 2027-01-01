// SPDX-License-Identifier: GPL-2.0-or-later
// Lab build only. Include in SDLMain.cpp. Use ordinary quit so that both
// threads have stopped before writing. Only the four face buttons are kept.
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <thread>
#include <time.h>

namespace {
struct Observation {
    uint64_t ns;
    char kind;
    unsigned arg;
};
Observation points[131072];
std::atomic<unsigned> pointCount{0};
std::atomic<bool> closing{false};
}

void BirdPress(char kind, unsigned arg) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    const unsigned i = pointCount.fetch_add(1, std::memory_order_relaxed);
    if (i < sizeof(points) / sizeof(*points))
        points[i] = {t.tv_sec * 1000000000ULL + t.tv_nsec, kind, arg};
}

static void BirdPressFinish() {
    FILE *out = fopen("/run/bird-lab/psp", "wx");
    if (!out)
        return;
    unsigned n = pointCount.load();
    if (n <= sizeof(points) / sizeof(*points))
        for (unsigned i = 0; i < n; i++)
            fprintf(out, "%c %llu %u\n", points[i].kind, (unsigned long long)points[i].ns, points[i].arg);
    fprintf(out, "end %u\n", n);
    fclose(out);
}

// Feed only the generated game. An SDL event here starts at the event
// queue. It misses the Linux driver and SDL's hardware polling interval.
class BirdPressKeys {
public:
    BirdPressKeys(int argc, char **argv) {
        const char *request = getenv("BIRD_LAB_PAIRS");
        if (!request)
            return;
        char *end = nullptr;
        const long n = strtol(request, &end, 10);
        if (*end || n < 1 || n > 120)
            return;
        for (int i = 1; i < argc; ++i) {
            const char *name = strrchr(argv[i], '/');
            if (!strcmp(name ? name + 1 : argv[i], "ZZPRESS-button.iso")) {
                worker = std::thread(inject, (unsigned)n);
                break;
            }
        }
    }
    ~BirdPressKeys() {
        closing.store(true);
        if (worker.joinable())
            worker.join();
    }
private:
    std::thread worker;
    static void inject(unsigned pairs) {
        using namespace std::chrono;
        auto at = steady_clock::now() + seconds(3);
        for (unsigned i = 0; i <= pairs * 2; ++i) {
            std::this_thread::sleep_until(at);
            if (closing.load())
                return;
            SDL_Event e{};
            if (i == pairs * 2) {
                e.type = SDL_EVENT_QUIT;
            } else {
                e.type = i & 1 ? SDL_EVENT_KEY_UP : SDL_EVENT_KEY_DOWN;
                e.key.down = !(i & 1);
                e.key.scancode = SDL_SCANCODE_Z;
                e.key.key = SDLK_Z;
                BirdPress('I', e.key.down);
            }
            if (!SDL_PushEvent(&e)) {
                BirdPress('!', i);
                return;
            }
            at += milliseconds(217) + microseconds(113 * (i % 19));
        }
    }
};
