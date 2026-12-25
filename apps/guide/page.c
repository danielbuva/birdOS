/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* bird-page FILE: draws the pages of a PDF, EPUB or picture for bird-guide,
 * with MuPDF (AGPL-3.0, so this program is too, and it is a program of its own
 * so that nothing else has to be). Lines in on stdin, answers on stdout:
 *
 *   count               count N
 *   show PAGE WIDTH     page W H, then W*H pixels of XRGB8888
 *   find PAGE WORDS     at PAGE Y (Y at a width of 720), or none
 *   outline             entry PAGE NAME ... end
 */
#include <mupdf/fitz.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MEMORY (32 << 20)      /* what MuPDF may keep between pages */
#define TALL 4096

static void outline(fz_context *ctx, fz_document *doc, fz_outline *o, int depth)
{
    for (; o; o = o->next) {
        int page = fz_page_number_from_location(ctx, doc, o->page);
        char name[72];
        snprintf(name, sizeof(name), "%*s%s", depth * 2, "", o->title ? o->title : "");
        for (char *s = name; *s; s++)
            if ((unsigned char)*s < 32)
                *s = ' ';
        if (page >= 0)
            printf("entry %d %s\n", page, name);
        if (depth < 1)
            outline(ctx, doc, o->down, depth + 1);
    }
}

static void show(fz_context *ctx, fz_document *doc, int number, int width)
{
    fz_page *page = NULL;
    fz_pixmap *pix = NULL;
    fz_device *dev = NULL;
    fz_var(page);
    fz_var(pix);
    fz_var(dev);
    fz_try(ctx) {
        page = fz_load_page(ctx, doc, number);
        fz_rect box = fz_bound_page(ctx, page);
        float scale = width / (box.x1 - box.x0 > 1 ? box.x1 - box.x0 : 1);
        fz_matrix matrix = fz_pre_scale(fz_translate(-box.x0 * scale, -box.y0 * scale), scale, scale);
        float tall = (box.y1 - box.y0) * scale;
        fz_irect area = {0, 0, width, tall > TALL ? TALL : tall < 1 ? 1 : (int)(tall + 0.5f)};
        pix = fz_new_pixmap_with_bbox(ctx, fz_device_bgr(ctx), area, NULL, 1);
        fz_clear_pixmap_with_value(ctx, pix, 255);
        dev = fz_new_draw_device(ctx, fz_identity, pix);
        fz_run_page(ctx, page, dev, matrix, NULL);
        fz_close_device(ctx, dev);
        printf("page %d %d\n", area.x1, area.y1);
        for (int y = 0; y < area.y1; y++)
            fwrite(fz_pixmap_samples(ctx, pix) + (size_t)y * (size_t)fz_pixmap_stride(ctx, pix), 4,
                   (size_t)area.x1, stdout);
    }
    fz_always(ctx) {
        fz_drop_device(ctx, dev);
        fz_drop_pixmap(ctx, pix);
        fz_drop_page(ctx, page);
    }
    fz_catch(ctx)
        puts("error");
}

/* Where the words are on a page, at a width of 720. -1: not on it. */
static int hit_on(fz_context *ctx, fz_document *doc, int number, const char *words)
{
    fz_page *page = NULL;
    int y = -1;
    fz_var(page);
    fz_var(y);
    fz_try(ctx) {
        fz_quad quad;
        int mark;
        page = fz_load_page(ctx, doc, number);
        fz_rect box = fz_bound_page(ctx, page);
        if (fz_search_page(ctx, page, words, &mark, &quad, 1) > 0)
            y = (int)((quad.ul.y - box.y0) * 720 / (box.x1 - box.x0));
    }
    fz_always(ctx)
        fz_drop_page(ctx, page);
    fz_catch(ctx)
        y = -1;
    return y;
}

static void find(fz_context *ctx, fz_document *doc, int count, int from, const char *words)
{
    for (int n = 0; n < count; n++) {
        int number = (from + n) % count, y = hit_on(ctx, doc, number, words);
        if (y >= 0) {
            printf("at %d %d\n", number, y);
            return;
        }
    }
    puts("none");
}

int main(int argc, char **argv)
{
    if (argc != 2)
        return 2;
    fz_context *ctx = fz_new_context(NULL, NULL, MEMORY);
    if (!ctx)
        return 1;
    fz_document *doc = NULL;
    int count = 0;
    fz_var(doc);
    fz_try(ctx) {
        fz_register_document_handlers(ctx);
        doc = fz_open_document(ctx, argv[1]);
        /* a book without pages of its own is set for the panel */
        if (fz_is_document_reflowable(ctx, doc))
            fz_layout_document(ctx, doc, 360, 480, 11);
        count = fz_count_pages(ctx, doc);
    }
    fz_catch(ctx)
        return 1;
    char line[256];
    while (fgets(line, sizeof(line), stdin)) {
        int page, width, at = 0;
        line[strcspn(line, "\n")] = 0;
        if (!strcmp(line, "count"))
            printf("count %d\n", count);
        else if (sscanf(line, "show %d %d", &page, &width) == 2 && page >= 0 && page < count && width >= 64 && width <= 2048)
            show(ctx, doc, page, width);
        else if (sscanf(line, "find %d %n", &page, &at) == 1 && at && page >= 0 && page < count)
            find(ctx, doc, count, page, line + at);
        else if (!strcmp(line, "outline")) {
            fz_try(ctx) {
                fz_outline *o = fz_load_outline(ctx, doc);
                outline(ctx, doc, o, 0);
                fz_drop_outline(ctx, o);
            }
            fz_catch(ctx) {
            }
            puts("end");
        } else
            puts("error");
        fflush(stdout);
    }
    fz_drop_document(ctx, doc);
    fz_drop_context(ctx);
    return 0;
}
