// Offline test of the pinned PipeWire private codec ABI. No radio or audio device.
#include <assert.h>
#include <dlfcn.h>
#include <stdio.h>
#include <time.h>
#include "media-codecs.h"

static uint64_t now(void)
{
    struct timespec t;
    assert(!clock_gettime(CLOCK_MONOTONIC, &t));
    return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

static void encode(const struct media_codec *c, unsigned rate, unsigned format)
{
    uint8_t caps[A2DP_MAX_CAPS_SIZE], config[A2DP_MAX_CAPS_SIZE], dst[1000];
    struct media_codec_audio_info pref = { .rate = rate, .channels = 2 };
    struct spa_audio_info pcm = {
        .media_type = SPA_MEDIA_TYPE_audio, .media_subtype = SPA_MEDIA_SUBTYPE_raw,
        .info.raw = { .format = format, .rate = rate, .channels = 2 },
    };
    void *extra = NULL;
    int size = c->fill_caps(c, 0, NULL, caps);
    assert(size > 0);
    size = c->select_config(c, 0, caps, size, &pref, NULL, config, &extra);
    assert(size > 0);
    void *props = c->init_props ? c->init_props(c, 0, NULL) : NULL;
    void *state = c->init(c, 0, config, size, &pcm, props, sizeof(dst));
    assert(state);
    int block = c->get_block_size(state);
    assert(block > 0 && block <= 65536);
    uint8_t *samples = malloc(block);
    assert(samples);
    for (int i = 0; i < block; ++i) samples[i] = (i * 17 + i / 11) & 255;
    size_t total = 0;
    unsigned frames = 0;
    uint32_t hash = 2166136261u;
    uint64_t start = now();
    for (int packet = 0; packet < 32; ++packet) {
        int header = c->start_encode(state, dst, sizeof(dst), packet, frames);
        assert(header >= 0 && header < (int)sizeof(dst));
        size_t pos = header;
        int flush = 0;
        for (int n = 0; n < 1024 && !flush; ++n) {
            size_t written = 0;
            int used = c->encode(state, samples, block, dst + pos, sizeof(dst) - pos, &written, &flush);
            assert(used == block && written <= sizeof(dst) - pos);
            pos += written;
            frames += used / (format == SPA_AUDIO_FORMAT_S24 ? 6 : 4);
        }
        assert(flush == NEED_FLUSH_ALL && pos > (size_t)header);
        for (size_t i = header; i < pos; ++i) hash = (hash ^ dst[i]) * 16777619u;
        total += pos;
    }
    printf("%s %u %u %zu %08x %llu\n", c->name, rate, frames, total, hash,
           (unsigned long long)(now() - start));
    free(samples);
    c->deinit(state);
    if (props) c->clear_props(props);
    if (extra) c->free_config_data(c, extra);
}

int main(int argc, char **argv)
{
    assert(argc == 3);
    void *lib = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!lib) { fprintf(stderr, "%s\n", dlerror()); return 1; }
    spa_handle_factory_enum_func_t enumerate = dlsym(lib, "spa_handle_factory_enum");
    const struct spa_handle_factory *factory;
    uint32_t idx = 0;
    assert(enumerate && enumerate(&factory, &idx) == 1);
    struct spa_handle *handle = calloc(1, spa_handle_factory_get_size(factory, NULL));
    assert(handle && !spa_handle_factory_init(factory, handle, NULL, NULL, 0));
    void *iface;
    assert(!spa_handle_get_interface(handle, SPA_TYPE_INTERFACE_Bluez5CodecMedia, &iface));
    const struct spa_bluez5_codec_a2dp *api = iface;
    assert(api->iface.version == SPA_VERSION_BLUEZ5_CODEC_MEDIA);
    const struct media_codec *const *codec = api->codecs;
    while (*codec && strcmp((*codec)->name, argv[2])) ++codec;
    assert(*codec);
    unsigned format = strcmp(argv[2], "aptx") ? SPA_AUDIO_FORMAT_S16 : SPA_AUDIO_FORMAT_S24;
    encode(*codec, 48000, format);
    encode(*codec, 44100, format);
    spa_handle_clear(handle);
    free(handle);
    dlclose(lib);
}
