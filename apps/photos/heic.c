/* The pictures of iPhones and other phones. A program of its own, so the viewer never
 * loads these libraries for other pictures (apps/photos/README.md).
 *
 * photos-heic MEMORY OFFSET BYTES WIDTH HEIGHT TURN SMALL TELL < picture */
#include <libheif/heif.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#include "decode.h"

static int tell_fd;

static void tell(void)
{
    (void)!write(tell_fd, "p", 1);
}

static int show(struct heif_image_handle *handle, const struct job *job, int *full_w, int *full_h)
{
    struct heif_image *image = NULL;
    struct heif_decoding_options *options = heif_decoding_options_alloc();
    options->convert_hdr_to_8bit = 1;
    struct heif_error error = heif_decode_image(handle, &image, heif_colorspace_RGB, heif_chroma_interleaved_RGB, options);
    heif_decoding_options_free(options);
    if (error.code)
        return error.code == heif_error_Memory_allocation_error ? TOO_BIG :
               error.code == heif_error_Unsupported_feature || error.code == heif_error_Unsupported_filetype ? UNKNOWN : DAMAGED;
    int stride, w = heif_image_get_width(image, heif_channel_interleaved);
    int h = heif_image_get_height(image, heif_channel_interleaved);
    const uint8_t *rgb = heif_image_get_plane_readonly(image, heif_channel_interleaved, &stride);
    struct scaler scaler;
    /* The library has already turned it upright. */
    if (!rgb || !scaler_open(&scaler, job, w, h, w, h, 1))
        return TOO_BIG;
    for (int y = 0; y < h; y++)
        scaler_row(&scaler, rgb + (size_t)y * (size_t)stride);
    if (*full_w && (job->turn & 1)) {
        job->out->full_w = *full_h;
        job->out->full_h = *full_w;
    } else if (*full_w) {
        job->out->full_w = *full_w;
        job->out->full_h = *full_h;
    }
    scaler_close(&scaler);
    heif_image_release(image);
    return DONE;
}

int main(int argc, char **argv)
{
    if (argc != 9)
        return 2;
    struct stat st;
    off_t offset = atol(argv[2]);
    size_t bytes = (size_t)atol(argv[3]);
    tell_fd = atoi(argv[8]);
    struct picture *out = mmap(NULL, bytes, PROT_READ | PROT_WRITE, MAP_SHARED, atoi(argv[1]), offset);
    if (out == MAP_FAILED || fstat(0, &st) || st.st_size <= 0)
        return 1;
    const void *data = mmap(NULL, (size_t)st.st_size, PROT_READ, MAP_PRIVATE, 0, 0);
    if (data == MAP_FAILED)
        return 1;
    struct job job = { out, atoi(argv[4]), atoi(argv[5]), atoi(argv[6]), atoi(argv[7]), tell };
    struct heif_context *context = heif_context_alloc();
    struct heif_image_handle *handle = NULL, *small = NULL;
    heif_context_set_max_decoding_threads(context, job.small ? 1 : 4);
    int state = DAMAGED;
    if (!heif_context_read_from_memory_without_copy(context, data, (size_t)st.st_size, NULL).code &&
        !heif_context_get_primary_image_handle(context, &handle).code) {
        int w = heif_image_handle_get_width(handle), h = heif_image_handle_get_height(handle);
        heif_item_id id;
        /* Cameras put a small one beside it. It is there in a moment, the big one takes a while. */
        if (heif_image_handle_get_list_of_thumbnail_IDs(handle, &id, 1) == 1 &&
            !heif_image_handle_get_thumbnail(handle, id, &small).code && show(small, &job, &w, &h) == DONE) {
            if (job.small)
                state = DONE;
            else {
                out->state = PREVIEW;
                tell();
            }
        }
        if (state != DONE) {
            int none = 0;
            struct picture *sharp = small ? malloc(bytes) : out;
            job.out = sharp ? sharp : out;
            state = (int64_t)w * h > 100000000 ? TOO_BIG : show(handle, &job, &none, &none);
            if (sharp && sharp != out && state == DONE) {
                out->state = WORKING;
                __sync_synchronize();
                out->w = sharp->w;
                out->h = sharp->h;
                out->full_w = sharp->full_w;
                out->full_h = sharp->full_h;
                for (size_t i = 0, all = (size_t)sharp->w * (size_t)sharp->h; i < all; i++)
                    out->pixel[i] = sharp->pixel[i];
            }
        }
    }
    __sync_synchronize();
    out->state = state;
    tell();
    _exit(0);
}
