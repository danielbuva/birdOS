/* Same translation unit and volatile stores as the launcher. No device opens. */
#define _start unused_launcher_entry
#define BIRD_STATIC_BASE_PATH "/unused"
#include "bird-launcher.c"
#undef _start

__attribute__((visibility("default")))
int render(u8 *buffer, const u8 *base, u32 frames, u32 moves) {
    fb_var.xres = fb_var.xres_virtual = RG34XX_FB_WIDTH;
    fb_var.yres = fb_var.yres_virtual = RG34XX_FB_HEIGHT;
    fb_var.bits_per_pixel = 32;
    fb_var.red.offset = 16;
    fb_var.green.offset = 8;
    fb_var.red.length = fb_var.green.length = fb_var.blue.length = 8;
    fb_fix.type = FB_TYPE_PACKED_PIXELS;
    fb_fix.visual = FB_VISUAL_TRUECOLOR;
    fb_fix.xpanstep = fb_fix.ypanstep = 1;
    fb_fix.line_length = RG34XX_FB_STRIDE;
    fb_fix.smem_len = RG34XX_FB_BYTES;
    fb = buffer;
    static_base = base;
    configure_framebuffer_path();
    if (framebuffer_mismatch_mask) return -1;
    view = VIEW_MAIN;
    selection = 0;
    for (u32 i = 0; i < frames; ++i) {
        draw_screen();
        for (u32 j = 0; j < moves; ++j) move_selection(1, 1);
    }
    return selection;
}
