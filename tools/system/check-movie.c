// A PSP game reads past the end of a movie, then queues more. FFmpeg must
// come back from the dry queue and play the next stretch whole. The loop is
// MediaEngine::stepVideo reduced to its reads and decodes. Running dry inside
// a frame may damage that frame, but must neither hang nor stop the movie.
#include <assert.h>
#include <libavcodec/avcodec.h>
#include <libavformat/avformat.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static uint8_t movie[1 << 22];
static int size, total, fed, taken, dry;

static int feed(void *opaque, uint8_t *to, int want) {
    int n = fed - taken;
    if (n > want)
        n = want;
    for (int i = 0; i < n; i++)
        to[i] = movie[(taken + i) % size];
    taken += n;
    if (n <= 0) {
        dry++;
        return EMPTY;
    }
    return n;
}

static int grow(void *opaque, const uint8_t *from, int n) {
    assert(size + n <= (int)sizeof(movie));
    memcpy(movie + size, from, n);
    size += n;
    return n;
}

static void make(int frames) {
    AVFormatContext *out;
    assert(avformat_alloc_output_context2(&out, NULL, "mpeg", NULL) >= 0);
    out->pb = avio_alloc_context(av_malloc(2048), 2048, 1, NULL, NULL, (void *)grow, NULL);
    const AVCodec *codec = avcodec_find_encoder(AV_CODEC_ID_MPEG1VIDEO);
    assert(codec);
    AVCodecContext *enc = avcodec_alloc_context3(codec);
    enc->width = 480, enc->height = 272, enc->pix_fmt = AV_PIX_FMT_YUV420P;
    enc->time_base = (AVRational){1, 30}, enc->framerate = (AVRational){30, 1};
    enc->bit_rate = 1500000, enc->gop_size = 15;
    assert(!avcodec_open2(enc, codec, NULL));
    AVStream *st = avformat_new_stream(out, NULL);
    avcodec_parameters_from_context(st->codecpar, enc);
    st->time_base = enc->time_base;
    assert(avformat_write_header(out, NULL) >= 0);
    AVFrame *f = av_frame_alloc();
    f->format = enc->pix_fmt, f->width = 480, f->height = 272;
    assert(!av_frame_get_buffer(f, 0));
    AVPacket *pkt = av_packet_alloc();
    for (int i = 0; i <= frames; i++) {
        if (i < frames) {
            assert(!av_frame_make_writable(f));
            for (int p = 0; p < 3; p++)
                for (int y = 0; y < (p ? 136 : 272); y++)
                    for (int x = 0; x < f->linesize[p]; x++)
                        f->data[p][y * f->linesize[p] + x] = (x * 7 + y * 3 + i * 11 + rand() % 24) >> (p != 0);
            f->pts = i;
        }
        assert(!avcodec_send_frame(enc, i < frames ? f : NULL));
        while (!avcodec_receive_packet(enc, pkt)) {
            av_packet_rescale_ts(pkt, enc->time_base, st->time_base);
            assert(av_interleaved_write_frame(out, pkt) >= 0);
        }
    }
    assert(!av_write_trailer(out));
}

static int play(int piece, int *empty) {
    fed = taken = dry = 0;
    fed = piece;
    AVFormatContext *in = avformat_alloc_context();
    in->pb = avio_alloc_context(av_malloc(2048), 2048, 0, NULL, feed, NULL, NULL);
    AVDictionary *opt = NULL;
    av_dict_set_int(&opt, "probesize", 2048, 0);
    assert(!avformat_open_input(&in, NULL, av_find_input_format("mpeg"), &opt));
    AVPacket *pkt = av_packet_alloc();
    AVFrame *f = av_frame_alloc();
    AVCodecContext *dec = avcodec_alloc_context3(avcodec_find_decoder(AV_CODEC_ID_MPEG1VIDEO));
    dec->flags |= AV_CODEC_FLAG_LOW_DELAY;
    assert(!avcodec_open2(dec, NULL, NULL));
    int frames = 0;
    for (;;) {
        int end = av_read_frame(in, pkt) < 0;
        if (end)
            av_packet_unref(pkt);
        if (pkt->size)
            avcodec_send_packet(dec, pkt);
        while (!avcodec_receive_frame(dec, f))
            frames += !f->decode_error_flags;
        av_packet_unref(pkt);
        if (end && fed == total)
            break;
        if (end)
            fed = fed + piece < total ? fed + piece : total;
    }
    *empty = dry;
    return frames;
}

int main(void) {
    int empty;
    alarm(20);
    av_log_set_level(AV_LOG_QUIET);
    make(90);
    total = size;
    int once = play(size, &empty);
    total = 4 * size;
    int straight = play(total, &empty), refilled = play(size, &empty);
    int broken = play(65536, &empty);
    printf("frames: once %d, four times %d, refilled %d, pieces %d\n", once, straight, refilled, broken);
    return once < 88 || straight < 4 * once || refilled < straight || broken <= once || empty < 8;
}
