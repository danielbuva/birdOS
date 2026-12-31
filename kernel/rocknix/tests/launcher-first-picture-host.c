/* V3: isolated first full Home paint after ordinary fixture initialization.
 * No OS startup, real card, device or framebuffer access. */
#define main original_launcher_fixture
#include "launcher-runtime-host.c"
#undef main
#include <assert.h>
#include "guest-peak-rss.h"

__attribute__((noinline,used)) void measure_begin(void) {__asm__ volatile("" ::: "memory");}
__attribute__((noinline,used)) void measure_end(void) {__asm__ volatile("" ::: "memory");}

int main(int argc,char **argv)
{
    assert(argc==2);
    setup_test_framebuffer(1U,fake_framebuffer);
    memset(fake_framebuffer,0x5a,RG34XX_FB_BYTES);
    setup_main_view();
    storage_ready=1;favorites_loaded=1;
    clear_favorites();
    runtime_dir_fd=storage_dir_fd=config_dir_fd=FAKE_FD;
    reset_fake_file(FAKE_FD,0,0);
#ifdef BIRD_PROFILE
    bird_profile_reset();
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
#endif
    measure_begin();
    draw_screen();
    measure_end();
    guest_peak_rss();
    assert(view==VIEW_MENU && menu_page==MENU_NODE_HOME && selection==0U);
#ifdef BIRD_PROFILE
    const struct bird_profile_render_totals *r=&bird_profile.render[PROFILE_RENDER_STARTUP_FULL];
    assert(r->commits==1U && r->physical_bytes%4U==0 && r->visible_bytes%4U==0);
    printf("pixels=%lu visible=%lu physical=%lu commits=%lu\n",
           (unsigned long)r->logical_pixels,(unsigned long)(r->visible_bytes/4U),
           (unsigned long)(r->physical_bytes/4U),(unsigned long)r->commits);
#endif
    assert(dirty_framebuffer_matches_full(1U,"first picture differs from full redraw"));
    FILE *fp=fopen(argv[1],"wb");assert(fp);
    assert(fwrite(fake_framebuffer,1,RG34XX_FB_BYTES,fp)==RG34XX_FB_BYTES);
    assert(!fclose(fp));
    return 0;
}
